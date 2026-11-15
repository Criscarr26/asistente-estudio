# -*- coding: utf-8 -*-
"""Etapa 2: convertir la senal en texto con marcas de tiempo.

Whisper a traves de faster-whisper, que es la misma arquitectura codificador
decodificador descrita en el capitulo 2 pero ejecutada con CTranslate2, varias
veces mas rapida en procesador que la implementacion original. El modelo se
descarga la primera vez y queda en la carpeta modelos/.
"""
import os
from dataclasses import dataclass, field

from .errores import ModeloNoDisponible, SinVoz

MODELOS = {"tiny": "tiny", "base": "base", "small": "small", "medium": "medium"}
POR_DEFECTO = "base"

_cargados = {}


@dataclass
class Segmento:
    inicio: float
    fin: float
    texto: str
    hablante: str = ""

    def reloj(self):
        return "%02d:%02d" % (int(self.inicio) // 60, int(self.inicio) % 60)


def _modelo(nombre, carpeta):
    """Carga el modelo una sola vez por proceso: pesa y tarda en montarse."""
    if nombre in _cargados:
        return _cargados[nombre]
    try:
        from faster_whisper import WhisperModel
        # int8 en procesador: es lo que hace viable una portatil sin grafica.
        m = WhisperModel(MODELOS[nombre], device="cpu", compute_type="int8",
                         download_root=carpeta)
    except Exception as e:
        raise ModeloNoDisponible("whisper-" + nombre, type(e).__name__)
    _cargados[nombre] = m
    return m


def transcribir(senal, carpeta_modelos, idioma="es", tamano=POR_DEFECTO,
                avance=None, cancelado=None):
    """Devuelve la lista de segmentos con su texto y su minuto.

    `avance` recibe los segundos ya transcritos y el total; `cancelado` es una
    funcion que, si devuelve verdadero, interrumpe conservando lo hecho hasta
    ese punto, que es lo que pide el boton «Detener y conservar lo transcrito».
    """
    os.makedirs(carpeta_modelos, exist_ok=True)
    modelo = _modelo(tamano, carpeta_modelos)
    duracion = len(senal) / 16000.0

    try:
        trozos, info = modelo.transcribe(
            senal, language=idioma, beam_size=1,
            vad_filter=True,                     # descarta los silencios largos
            vad_parameters={"min_silence_duration_ms": 700},
            condition_on_previous_text=False)    # evita que se enganche repitiendo
    except Exception as e:
        raise ModeloNoDisponible("whisper-" + tamano, type(e).__name__)

    segmentos = []
    for t in trozos:
        texto = t.text.strip()
        nuevo = None
        if texto:
            nuevo = Segmento(float(t.start), float(t.end), texto)
            segmentos.append(nuevo)
        # El segmento va en la llamada: la pantalla enseña las ultimas frases
        # segun salen, no al final, que es cuando ya no sirven de prueba de que
        # el sistema avanza.
        if avance:
            avance(float(t.end), duracion, nuevo)
        if cancelado and cancelado():
            break

    if not segmentos:
        raise SinVoz("la grabación")
    return segmentos
