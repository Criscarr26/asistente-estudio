# -*- coding: utf-8 -*-
"""Smart study assistant for class material.

This package is the system's logic. The interface calls it and never the
other way around: inside are the stages of the processing pipeline and the two
of the query pipeline, and nothing outside touches a model or a store.

There are two ways into the corpus, not one:

    incorporar()            a recording: audio, speech, speakers, index
    incorporar_documento()  course material: text, index
    incorporar_texto()      something pasted by hand, like a conversation

All three end up in the same place, a "source" with its indexed fragments,
which is why they are answered and cited the same way. What changes is where
they come from and how much they are worth, which is what each one's
"authority" records.
"""
import os
import re
import shutil
import threading
import time


def _certificados():
    """Respects the certificate store the machine already has configured.

    Where an antivirus inspects TLS, the computer usually has
    REQUESTS_CA_BUNDLE set to that inspection's certificate. But the model
    download goes through httpx, which does not read that variable but
    SSL_CERT_FILE, and without this it fails with a certificate error that says
    nothing useful.
    """
    paquete = (os.environ.get("REQUESTS_CA_BUNDLE")
               or os.environ.get("CURL_CA_BUNDLE"))
    if paquete and not os.environ.get("SSL_CERT_FILE") and os.path.isfile(paquete):
        os.environ["SSL_CERT_FILE"] = paquete


def _sin_enlaces():
    """Makes the model cache store real files, not links.

    Hugging Face links each model file to a block store. On Windows, without
    developer mode turned on, those links are created halfway and left dangling:
    the directory lists them but opening them fails, so the model seems to be
    there and is not, and the error that comes out has nothing to do with it.
    Copying takes a bit more disk and does not break.
    """
    if os.name == "nt":
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


_certificados()
_sin_enlaces()

from . import almacen                                                  # noqa: E402
from .audio import TASA, espacio_suficiente, extraer_audio, resumen, validar  # noqa: E402,E501
from .documentos import ADMITIDOS as DOCUMENTOS                        # noqa: E402
from .documentos import (de_texto_suelto, extraer, fragmentar,         # noqa: E402
                          unidad_de)
from .errores import (ErrorDelAsistente, GrabacionDuplicada,           # noqa: E402
                      SinPasajesPertinentes)
from .hablantes import atribuir                                        # noqa: E402
from .indice import indizar, vectorizar                                # noqa: E402
from .recuperacion import cita, procedencia, recuperar                 # noqa: E402
from .respuesta import marcas, redactar, resumir_temas                 # noqa: E402
from .transcripcion import transcribir                                 # noqa: E402

VERSION = "2.0"

ETAPAS = ("Extracción del audio", "Reconocimiento del habla",
          "Separación de hablantes", "Indización semántica")


def _fecha_del_nombre(nombre):
    """Teams recordings carry the date in their own name."""
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", nombre)
    if m:
        return "%s-%s-%s" % m.groups()
    m = re.search(r"(\d{2})[-/](\d{2})[-/](20\d{2})", nombre)
    if m:
        return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1))
    return None


def _titulo_del_nombre(nombre):
    base = os.path.splitext(os.path.basename(nombre))[0]
    base = re.sub(r"-?\d{8}_\d{6}.*$", "", base)
    base = re.sub(r"[-_]+(Meeting Recording|Grabación de la reunión).*$", "", base,
                  flags=re.I)
    return base.strip(" -_") or "Sin título"


class Progreso:
    """What the incorporation screen reads to draw itself.

    It lives in memory and is shared by the thread that processes and the one
    that draws; that is why every write happens under the lock.
    """

    def __init__(self):
        self.cerrojo = threading.Lock()
        self.etapa = 0
        self.fraccion = 0.0
        self.detalle = ""
        self.ultimas = []
        self.terminado = False
        self.error = None
        self.fuente_id = None
        self.cancelar = False
        self.inicio = time.time()

    def poner(self, etapa=None, fraccion=None, detalle=None, frase=None):
        with self.cerrojo:
            if etapa is not None:
                self.etapa = etapa
            if fraccion is not None:
                self.fraccion = max(0.0, min(1.0, fraccion))
            if detalle is not None:
                self.detalle = detalle
            if frase:
                self.ultimas = (self.ultimas + [frase])[-2:]

    def foto(self):
        with self.cerrojo:
            return dict(etapa=self.etapa, fraccion=self.fraccion, detalle=self.detalle,
                        ultimas=list(self.ultimas), terminado=self.terminado,
                        error=self.error, fuente_id=self.fuente_id,
                        transcurrido=time.time() - self.inicio)


def _hueco_para(huella):
    """Decides whether that fingerprint can be used or is already taken.

    A source left half-done must not block the retry: it is discarded and started
    again. Only one that is already complete is rejected.
    """
    ya = almacen.existe_fuente(huella)
    if not ya:
        return
    estado = almacen.estado_de(ya[0])
    if estado in ("fallida", "pendiente"):
        almacen.borrar_fuente(ya[0])
        almacen.anotar("fuente %d descartada para reintentarla" % ya[0])
    else:
        raise GrabacionDuplicada(ya[1], ya[0])


def _temas_al_final(fuente_id, fragmentos):
    """The topic index is requested at the end: it no longer blocks anything.

    You can live without a topic index; not without a transcript. But a failure
    cannot stay silent: it used to vanish without a trace and the class came out
    with zero topics without anyone knowing why.
    """
    try:
        import json
        temas = resumir_temas([{"inicio": f.inicio, "texto": f.texto}
                               for f in fragmentos])
        almacen.marcar(fuente_id, temas=json.dumps(temas, ensure_ascii=False))
        almacen.anotar("fuente %d: %d temas" % (fuente_id, len(temas)))
    except Exception as e:
        almacen.anotar("fuente %d: sin indice de temas (%s: %s)"
                       % (fuente_id, type(e).__name__, str(e)[:120]))


def incorporar(ruta, asignatura_id, progreso=None, tamano_modelo="base"):
    """Chains the four stages of a recording. Returns the source id."""
    progreso = progreso or Progreso()
    almacen.preparar()
    validar(ruta)
    espacio_suficiente(ruta, almacen.DATOS)

    huella = resumen(ruta)
    _hueco_para(huella)

    nombre = os.path.basename(ruta)
    titulo = _titulo_del_nombre(nombre)

    # 1. Audio
    progreso.poner(etapa=0, fraccion=0.0, detalle="abriendo el archivo")
    senal, duracion = extraer_audio(
        ruta, avance=lambda hecho, total: progreso.poner(
            fraccion=(hecho / total) if total else 0.0,
            detalle="%d s de audio extraídos" % hecho))

    guardado = os.path.join(almacen.GRABACIONES, nombre)
    if not os.path.exists(guardado):
        shutil.copy2(ruta, guardado)

    fuente_id = almacen.crear_fuente(
        titulo, asignatura_id, huella, tipo="clase", autoridad="oficial",
        fecha=_fecha_del_nombre(nombre), archivo=nombre, duracion=duracion)
    progreso.fuente_id = fuente_id
    almacen.anotar("fuente %d (%s): audio extraído, %.1f s"
                   % (fuente_id, titulo, duracion))

    try:
        # 2. Speech
        progreso.poner(etapa=1, fraccion=0.0, detalle="cargando el modelo")

        def al_transcribir(hecho, total, segmento):
            progreso.poner(
                fraccion=(hecho / total) if total else 0.0,
                detalle="%02d:%02d de %02d:%02d transcritos"
                        % (hecho // 60, hecho % 60, total // 60, total % 60),
                frase=({"minuto": segmento.reloj(), "texto": segmento.texto}
                       if segmento else None))

        segmentos = transcribir(senal, almacen.MODELOS, tamano=tamano_modelo,
                                avance=al_transcribir,
                                cancelado=lambda: progreso.cancelar)
        almacen.marcar(fuente_id, avance=0.5)
        almacen.anotar("fuente %d: %d segmentos transcritos"
                       % (fuente_id, len(segmentos)))

        # 3. Speakers
        progreso.poner(etapa=2, fraccion=0.0, detalle="comparando voces")
        atribuir(senal, segmentos,
                 avance=lambda hecho, total: progreso.poner(
                     fraccion=(hecho / total) if total else 0.0))
        voces = len({s.hablante for s in segmentos if s.hablante})

        # 4. Index
        progreso.poner(etapa=3, fraccion=0.0, detalle="agrupando y vectorizando")
        fragmentos, vectores = indizar(
            segmentos, almacen.MODELOS,
            avance=lambda hecho, total: progreso.poner(
                fraccion=(hecho / total) if total else 0.0,
                detalle="%d de %d fragmentos" % (hecho, total)))

        almacen.guardar_analisis(fuente_id, segmentos, fragmentos, vectores)
        almacen.marcar(fuente_id, estado="lista", avance=1.0, hablantes=voces)
        _temas_al_final(fuente_id, fragmentos)

        progreso.terminado = True
        return fuente_id

    except Exception as e:
        almacen.marcar(fuente_id, estado="fallida")
        almacen.anotar("fuente %d FALLÓ: %s: %s" % (fuente_id, type(e).__name__, e))
        progreso.error = str(e)
        progreso.terminado = True
        raise


def incorporar_documento(ruta, asignatura_id, tipo="documento", autoridad="oficial",
                         titulo=None, fecha=None, url=None, progreso=None):
    """Indexes course material. Much shorter: there is no audio to process.

    A copy is kept in the materials folder for the same reason the recording is
    kept: so the citation still leads to something that can be opened even if the
    original is moved.
    """
    progreso = progreso or Progreso()
    almacen.preparar()

    huella = resumen(ruta)
    _hueco_para(huella)

    nombre = os.path.basename(ruta)
    titulo = titulo or _titulo_del_nombre(nombre)

    progreso.poner(etapa=0, fraccion=0.1, detalle="leyendo el documento")
    piezas = extraer(ruta)
    fragmentos = fragmentar(piezas)

    guardado = os.path.join(almacen.MATERIALES, nombre)
    if not os.path.exists(guardado):
        shutil.copy2(ruta, guardado)

    fuente_id = almacen.crear_fuente(
        titulo, asignatura_id, huella, tipo=tipo, autoridad=autoridad,
        fecha=fecha or _fecha_del_nombre(nombre), url=url, archivo=nombre,
        unidad=unidad_de(ruta))
    progreso.fuente_id = fuente_id

    try:
        progreso.poner(etapa=3, fraccion=0.4, detalle="vectorizando")
        vectores = vectorizar([f.texto for f in fragmentos], almacen.MODELOS)
        almacen.guardar_analisis(fuente_id, [], fragmentos, vectores)
        almacen.marcar(fuente_id, estado="lista", avance=1.0)
        almacen.anotar("fuente %d (%s): %d páginas, %d fragmentos"
                       % (fuente_id, titulo, len(piezas), len(fragmentos)))
        progreso.terminado = True
        return fuente_id
    except Exception as e:
        almacen.marcar(fuente_id, estado="fallida")
        almacen.anotar("fuente %d FALLÓ: %s: %s" % (fuente_id, type(e).__name__, e))
        progreso.error = str(e)
        progreso.terminado = True
        raise


def incorporar_texto(texto, asignatura_id, titulo, tipo="mensaje",
                     autoridad="estudiante", fecha=None, url=None):
    """Indexes something pasted by hand: an announcement, an exported conversation.

    The fingerprint comes from the text itself, so pasting the same thing twice
    does not create two sources.
    """
    import hashlib

    almacen.preparar()
    huella = hashlib.sha256(texto.strip().encode("utf-8")).hexdigest()
    _hueco_para(huella)

    fragmentos = de_texto_suelto(texto)
    fuente_id = almacen.crear_fuente(titulo, asignatura_id, huella, tipo=tipo,
                                     autoridad=autoridad, fecha=fecha, url=url,
                                     unidad="fecha" if fecha else "parrafo")
    try:
        vectores = vectorizar([f.texto for f in fragmentos], almacen.MODELOS)
        almacen.guardar_analisis(fuente_id, [], fragmentos, vectores)
        almacen.marcar(fuente_id, estado="lista", avance=1.0)
        almacen.anotar("fuente %d (%s): %d fragmentos de texto"
                       % (fuente_id, titulo, len(fragmentos)))
        return fuente_id
    except Exception as e:
        almacen.marcar(fuente_id, estado="fallida")
        almacen.anotar("fuente %d FALLÓ: %s" % (fuente_id, type(e).__name__))
        raise


def preguntar(pregunta, fuente_id=None, asignatura_id=None, periodo=None,
              tipos=None):
    """The two stages of the query pipeline, in one go."""
    pasajes = recuperar(pregunta, fuente_id=fuente_id, asignatura_id=asignatura_id,
                        periodo=periodo, tipos=tipos)
    texto, citados = redactar(pregunta, pasajes)
    return {"texto": texto, "citas": marcas(citados), "pasajes": pasajes}
