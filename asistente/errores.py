# -*- coding: utf-8 -*-
"""Las excepciones propias del asistente.

Una por cada situacion de la tabla 6 del reporte. Todas llevan un mensaje ya
redactado para el estudiante, porque quien las captura es la interfaz y no
tiene por que saber explicar el fallo.
"""


class ErrorDelAsistente(Exception):
    """Raiz de todo lo que el sistema sabe que puede salir mal."""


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
    """No es un fallo: es la respuesta correcta cuando la clase no trató el tema."""

    def __init__(self, alcance):
        super().__init__(
            "En %s no hay nada sobre eso. El asistente no responde con lo que no "
            "está en el material que has incorporado." % alcance)


class SinTextoLegible(ErrorDelAsistente):
    """Un PDF escaneado, o un documento vacio.

    Se dice en vez de indizar paginas en blanco: un documento que entra y no
    responde nunca es mas desconcertante que uno que se rechaza explicando
    por que.
    """

    def __init__(self, nombre):
        super().__init__(
            "De «%s» no se pudo sacar texto. Si es un PDF escaneado, no trae "
            "capa de texto y este asistente no hace reconocimiento óptico."
            % nombre)
