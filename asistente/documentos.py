# -*- coding: utf-8 -*-
"""Extraer texto de los materiales de clase para poder indizarlos.

Una grabacion se mide en segundos y se cita por el minuto. Un documento no:
se cita por la pagina, la diapositiva o el parrafo. Para que el resto del
sistema no tenga que distinguirlos, aqui se produce la misma pieza que
produce la transcripcion, un Fragmento con «inicio» y «fin», solo que esos
numeros significan otra cosa segun el tipo de fuente. Quien formatea la cita
es el unico que necesita saberlo.

No se usa OCR. Un PDF escaneado sin capa de texto se rechaza diciendolo, en
vez de indizar paginas vacias que luego nadie entiende por que no responden.
"""
import os
import re

from .errores import ArchivoIlegible, FormatoNoAdmitido, SinTextoLegible
from .indice import Fragmento

ADMITIDOS = (".pdf", ".docx", ".pptx", ".txt", ".md", ".html", ".htm")

# En que se cita cada formato. Un PDF tiene paginas de verdad; un .docx no, de
# modo que lo que se numera ahi son apartados y asi se dice.
UNIDAD = {".pdf": "pagina", ".pptx": "diapositiva", ".docx": "apartado",
          ".txt": "parrafo", ".md": "parrafo", ".html": "parrafo",
          ".htm": "parrafo"}

CARACTERES = 900        # tope de un fragmento de documento
MINIMO = 120            # por debajo de esto, un fragmento no se sostiene solo


def _limpiar(texto):
    texto = (texto or "").replace("\u00a0", " ")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    return texto.strip()


# --- un extractor por formato ---------------------------------------------
def _de_pdf(ruta):
    from pypdf import PdfReader
    lector = PdfReader(ruta)
    for n, pagina in enumerate(lector.pages, start=1):
        yield n, _limpiar(pagina.extract_text() or "")


def _de_docx(ruta):
    import docx
    doc = docx.Document(ruta)
    # Los parrafos se agrupan bajo el ultimo titulo visto: asi la cita dice
    # «apartado 3» y no «parrafo 147», que no le sirve a nadie.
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
    """Numera el texto plano en bloques, para que la cita diga cual.

    Sin esto todo caeria en el «parrafo 1» y la cita no distinguiria el
    principio del documento del final, que es justo lo que una cita sirve.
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
    """En que unidad se cita este archivo."""
    return UNIDAD.get(os.path.splitext(ruta)[1].lower(), "parrafo")


def extraer(ruta):
    """Devuelve [(marca, texto)] con la marca de pagina, lamina o apartado."""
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
    """Agrupa las piezas en fragmentos del tamano que el indice recupera bien.

    Se respeta el limite de la pieza: un fragmento no cruza de una pagina a
    otra, porque entonces la cita diria una pagina y el texto vendria de dos.
    Los restos muy cortos se pegan al fragmento anterior de la misma pieza.
    """
    fragmentos = []
    for marca, texto in piezas:
        trozos, actual = [], ""
        for parrafo in re.split(r"\n{2,}|(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", texto):
            parrafo = parrafo.strip()
            if not parrafo:
                continue
            # Un parrafo solo puede pasarse del tope por si mismo: una tabla
            # larga, una enumeracion sin puntos. Antes entraba entero porque la
            # comprobacion exigia que el acumulador no estuviera vacio.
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
    """Para lo que no viene de un archivo: un mensaje, un anuncio pegado."""
    texto = _limpiar(texto)
    if len(texto) < 20:
        raise SinTextoLegible("el texto pegado")
    return fragmentar([(marca, texto)])
