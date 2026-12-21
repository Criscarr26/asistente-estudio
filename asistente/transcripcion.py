# -*- coding: utf-8 -*-
"""Stage 2: turn the signal into text with timestamps.

Whisper through faster-whisper, which is the same encoder-decoder
architecture described in chapter 2 but run with CTranslate2, several times
faster on a processor than the original implementation. The model is
downloaded the first time and stays in the modelos/ folder.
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
    """Loads the model only once per process: it is heavy and slow to set up."""
    if nombre in _cargados:
        return _cargados[nombre]
    try:
        from faster_whisper import WhisperModel
        # int8 on the processor: it is what makes a laptop without a graphics card viable.
        m = WhisperModel(MODELOS[nombre], device="cpu", compute_type="int8",
                         download_root=carpeta)
    except Exception as e:
        raise ModeloNoDisponible("whisper-" + nombre, type(e).__name__)
    _cargados[nombre] = m
    return m


def transcribir(senal, carpeta_modelos, idioma="es", tamano=POR_DEFECTO,
                avance=None, cancelado=None):
    """Returns the list of segments with their text and their minute.

    `avance` receives the seconds already transcribed and the total; `cancelado`
    is a function that, if it returns true, stops while keeping what was done up
    to that point, which is what the "Detener y conservar lo transcrito" (stop
    and keep the transcript) button asks for.
    """
    os.makedirs(carpeta_modelos, exist_ok=True)
    modelo = _modelo(tamano, carpeta_modelos)
    duracion = len(senal) / 16000.0

    try:
        trozos, info = modelo.transcribe(
            senal, language=idioma, beam_size=1,
            vad_filter=True,                     # drops long silences
            vad_parameters={"min_silence_duration_ms": 700},
            condition_on_previous_text=False)    # keeps it from getting stuck repeating itself
    except Exception as e:
        raise ModeloNoDisponible("whisper-" + tamano, type(e).__name__)

    segmentos = []
    for t in trozos:
        texto = t.text.strip()
        nuevo = None
        if texto:
            nuevo = Segmento(float(t.start), float(t.end), texto)
            segmentos.append(nuevo)
        # The segment goes in the call: the screen shows the latest sentences
        # as they come out, not at the end, when they no longer serve as proof that
        # the system is making progress.
        if avance:
            avance(float(t.end), duracion, nuevo)
        if cancelado and cancelado():
            break

    if not segmentos:
        raise SinVoz("la grabación")
    return segmentos
