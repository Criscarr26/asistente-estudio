# -*- coding: utf-8 -*-
"""The assistant's own exceptions.

One for each situation in table 6 of the report. They all carry a message
already written for the student, because the one that catches them is the
interface and it has no reason to know how to explain the failure.
"""


class ErrorDelAsistente(Exception):
    """Root of everything the system knows can go wrong."""


class FormatoNoAdmitido(ErrorDelAsistente):
    def __init__(self, extension, admitidos):
        super().__init__(
            "No se puede incorporar un archivo %s. Los formatos admitidos son: %s."
            % (extension or "sin extensión", ", ".join(admitidos)))


class SinPistaDeAudio(ErrorDelAsistente):
    def __init__(self, nombre):
        super().__init__(
            "El archivo «%s» no trae pista de audio, de modo que no hay nada que "
            "transcribir." % nombre)


class ArchivoIlegible(ErrorDelAsistente):
    def __init__(self, nombre, motivo):
        super().__init__(
            "No se pudo leer «%s»: el archivo parece dañado. El motivo técnico quedó "
            "en la bitácora (%s)." % (nombre, motivo))


class GrabacionDuplicada(ErrorDelAsistente):
    def __init__(self, titulo, clase_id):
        self.clase_id = clase_id
        super().__init__(
            "Esa grabación ya está incorporada como «%s». No se duplica." % titulo)


class SinVoz(ErrorDelAsistente):
    def __init__(self, nombre):
        super().__init__(
            "En «%s» no se reconoció voz alguna. Puede que el audio esté en silencio "
            "o que el volumen sea demasiado bajo." % nombre)


class ModeloNoDisponible(ErrorDelAsistente):
    def __init__(self, modelo, detalle):
        super().__init__(
            "Falta el modelo «%s» y no se pudo descargar. Conéctese a internet la "
            "primera vez que use el asistente. (%s)" % (modelo, detalle))


class EspacioInsuficiente(ErrorDelAsistente):
    def __init__(self, faltan_mb):
        super().__init__(
            "No hay espacio en disco suficiente: faltan unos %d MB." % faltan_mb)


class SinPasajesPertinentes(ErrorDelAsistente):
    """Not a failure: it is the right answer when the class did not cover the topic."""

    def __init__(self, alcance):
        super().__init__(
            "En %s no hay nada sobre eso. El asistente no responde con lo que no "
            "está en el material que has incorporado." % alcance)


class SinTextoLegible(ErrorDelAsistente):
    """A scanned PDF, or an empty document.

    It says so instead of indexing blank pages: a document that goes in and never
    answers is more confusing than one that is rejected with an explanation.
    """

    def __init__(self, nombre):
        super().__init__(
            "De «%s» no se pudo sacar texto. Si es un PDF escaneado, no trae "
            "capa de texto y este asistente no hace reconocimiento óptico."
            % nombre)
