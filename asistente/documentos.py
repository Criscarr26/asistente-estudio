# -*- coding: utf-8 -*-
"""Extract text from class materials so they can be indexed.

A recording is measured in seconds and cited by the minute. A document is
not: it is cited by the page, the slide or the paragraph. So that the rest of
the system does not have to tell them apart, this module produces the same
piece the transcription produces, a Fragmento with "inicio" and "fin", only
those numbers mean something else depending on the source type. Whoever
formats the citation is the only one who needs to know.

No OCR is used. A scanned PDF with no text layer is rejected with a message,
instead of indexing empty pages that nobody later understands why they never
answer.
"""
import os
import re

from .errores import ArchivoIlegible, FormatoNoAdmitido, SinTextoLegible
from .indice import Fragmento

ADMITIDOS = (".pdf", ".docx", ".pptx", ".txt", ".md", ".html", ".htm")

# What each format is cited by. A PDF has real pages; a .docx does not, so
# what gets numbered there are sections, and it says so.
UNIDAD = {".pdf": "pagina", ".pptx": "diapositiva", ".docx": "apartado",
          ".txt": "parrafo", ".md": "parrafo", ".html": "parrafo",
          ".htm": "parrafo"}

CARACTERES = 900        # cap for a document fragment
MINIMO = 120            # below this, a fragment does not stand on its own


def _limpiar(texto):
    texto = (texto or "").replace("\u00a0", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


# --- one extractor per format ---------------------------------------------
def _de_pdf(ruta):
    from pypdf import PdfReader
    lector = PdfReader(ruta)
    for n, pagina in enumerate(lector.pages, start=1):
        yield n, _limpiar(pagina.extract_text() or "")


def _de_docx(ruta):
    import docx
    doc = docx.Document(ruta)
    # Paragraphs are grouped under the last heading seen: that way the citation says
    # "section 3" and not "paragraph 147", which is no use to anyone.
    seccion, suelto = 0, []
    for p in doc.paragraphs:
        texto = _limpiar(p.text)
        if not texto:
            continue
        if (p.style and p.style.name or "").lower().startswith(("heading", "título",
                                                                "titulo")):
            if suelto:
                yield seccion, "\n".join(suelto)
                suelto = []
            seccion += 1
            suelto.append(texto)
        else:
            suelto.append(texto)
    if suelto:
        yield seccion, "\n".join(suelto)
    for t, tabla in enumerate(doc.tables, start=1):
        filas = [" | ".join(_limpiar(c.text) for c in fila.cells)
                 for fila in tabla.rows]
        filas = [f for f in filas if f.replace("|", "").strip()]
        if filas:
            yield seccion, "Tabla %d:\n%s" % (t, "\n".join(filas))


def _de_pptx(ruta):
    from pptx import Presentation
    for n, diapositiva in enumerate(Presentation(ruta).slides, start=1):
        partes = []
        for forma in diapositiva.shapes:
            if forma.has_text_frame:
                texto = _limpiar(forma.text_frame.text)
                if texto:
                    partes.append(texto)
        if partes:
            yield n, "\n".join(partes)


def _bloques(texto):
    """Numbers plain text in blocks, so the citation says which one.

    Without this everything would fall into "paragraph 1" and the citation would
    not tell the start of the document from the end, which is exactly what a
    citation is for.
    """
    actual, n = "", 1
    for parrafo in re.split(r"\n{2,}", texto):
        parrafo = parrafo.strip()
        if not parrafo:
            continue
        if actual and len(actual) + len(parrafo) > CARACTERES:
            yield n, actual
            n, actual = n + 1, parrafo
        else:
            actual = (actual + "\n\n" + parrafo).strip()
    if actual:
        yield n, actual


def _de_html(ruta):
    from bs4 import BeautifulSoup
    with open(ruta, encoding="utf-8", errors="replace") as f:
        sopa = BeautifulSoup(f.read(), "html.parser")
    for basura in sopa(["script", "style", "nav", "footer"]):
        basura.decompose()
    for n, t in _bloques(_limpiar(sopa.get_text("\n"))):
        yield n, t


def _de_texto(ruta):
    with open(ruta, encoding="utf-8", errors="replace") as f:
        for n, t in _bloques(_limpiar(f.read())):
            yield n, t


EXTRACTORES = {".pdf": _de_pdf, ".docx": _de_docx, ".pptx": _de_pptx,
               ".html": _de_html, ".htm": _de_html, ".txt": _de_texto,
               ".md": _de_texto}


def unidad_de(ruta):
    """The unit this file is cited by."""
    return UNIDAD.get(os.path.splitext(ruta)[1].lower(), "parrafo")


def extraer(ruta):
    """Returns [(marker, text)] with the page, slide or section marker."""
    extension = os.path.splitext(ruta)[1].lower()
    if extension not in EXTRACTORES:
        raise FormatoNoAdmitido(extension, ADMITIDOS)
    try:
        piezas = [(m, t) for m, t in EXTRACTORES[extension](ruta) if t]
    except (FormatoNoAdmitido, SinTextoLegible):
        raise
    except Exception as e:
        raise ArchivoIlegible(os.path.basename(ruta), type(e).__name__)

    if not piezas or sum(len(t) for _, t in piezas) < 40:
        raise SinTextoLegible(os.path.basename(ruta))
    return piezas


def fragmentar(piezas):
    """Groups the pieces into fragments of the size the index retrieves well.

    The piece boundary is respected: a fragment does not cross from one page to
    another, because then the citation would name one page and the text would
    come from two. Very short leftovers are attached to the previous fragment of
    the same piece.
    """
    fragmentos = []
    for marca, texto in piezas:
        trozos, actual = [], ""
        for parrafo in re.split(r"\n{2,}|(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", texto):
            parrafo = parrafo.strip()
            if not parrafo:
                continue
            # A single paragraph can only go over the cap by itself: a long
            # table, a list without full stops. It used to go in whole because the
            # check required the accumulator not to be empty.
            while len(parrafo) > CARACTERES:
                corte = parrafo.rfind(" ", 0, CARACTERES) or CARACTERES
                if actual:
                    trozos.append(actual)
                    actual = ""
                trozos.append(parrafo[:corte].strip())
                parrafo = parrafo[corte:].strip()
            if not parrafo:
                continue
            if actual and len(actual) + len(parrafo) + 1 > CARACTERES:
                trozos.append(actual)
                actual = parrafo
            else:
                actual = (actual + " " + parrafo).strip()
        if actual:
            trozos.append(actual)

        for t in trozos:
            if fragmentos and len(t) < MINIMO and fragmentos[-1].inicio == marca:
                fragmentos[-1].texto = (fragmentos[-1].texto + " " + t).strip()
            else:
                fragmentos.append(Fragmento(inicio=float(marca), fin=float(marca),
                                            texto=t, hablantes=""))
    return fragmentos


def de_texto_suelto(texto, marca=1):
    """For what does not come from a file: a message, a pasted announcement."""
    texto = _limpiar(texto)
    if len(texto) < 20:
        raise SinTextoLegible("el texto pegado")
    return fragmentar([(marca, texto)])
