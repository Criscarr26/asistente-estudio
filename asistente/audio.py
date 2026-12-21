# -*- coding: utf-8 -*-
"""Stage 1: get an audio signal out of the video that the recognizer can read.

FFmpeg does not need to be installed separately: PyAV ships the FFmpeg
libraries inside its own package, so the system decodes without depending on
anything the student has to install by hand.
"""
import hashlib
import os
import shutil

import av
import numpy as np

from .errores import (ArchivoIlegible, EspacioInsuficiente, FormatoNoAdmitido,
                      SinPistaDeAudio)

TASA = 16000                      # the one speech models expect
ADMITIDOS = (".mp4", ".mkv", ".mov", ".avi", ".webm",
             ".mp3", ".wav", ".m4a", ".ogg", ".flac")


def validar(ruta):
    """Checks what can be checked before touching the file."""
    extension = os.path.splitext(ruta)[1].lower()
    if extension not in ADMITIDOS:
        raise FormatoNoAdmitido(extension, ADMITIDOS)
    if not os.path.isfile(ruta):
        raise ArchivoIlegible(os.path.basename(ruta), "no existe")
    return extension


def resumen(ruta, trozo=1 << 20):
    """File fingerprint, so the same recording is not incorporated twice.

    The start, the end and the size are summarized instead of the whole file: on
    a half-gigabyte video the difference is minutes versus milliseconds, and two
    different recordings do not match on all three at once.
    """
    tam = os.path.getsize(ruta)
    h = hashlib.sha256(str(tam).encode())
    with open(ruta, "rb") as f:
        h.update(f.read(trozo))
        if tam > trozo * 2:
            f.seek(-trozo, os.SEEK_END)
            h.update(f.read(trozo))
    return h.hexdigest()


def espacio_suficiente(ruta, destino, holgura=2.5):
    """The corpus and the index take much less space than the video, but not zero."""
    necesario = os.path.getsize(ruta) * holgura
    libre = shutil.disk_usage(destino).free
    if libre < necesario:
        raise EspacioInsuficiente(int((necesario - libre) / (1 << 20)))


def extraer_audio(ruta, avance=None):
    """Returns the signal in mono at 16 kHz and the real duration in seconds.

    `avance` receives the seconds already decoded and the estimated total, which
    is what feeds the bar on the incorporation screen.
    """
    validar(ruta)
    nombre = os.path.basename(ruta)
    try:
        contenedor = av.open(ruta)
    except Exception as e:                       # av raises all kinds of things
        raise ArchivoIlegible(nombre, type(e).__name__)

    with contenedor:
        pistas = contenedor.streams.audio
        if not pistas:
            raise SinPistaDeAudio(nombre)
        pista = pistas[0]
        total = float(contenedor.duration / av.time_base) if contenedor.duration else 0.0

        remuestreador = av.AudioResampler(format="s16", layout="mono", rate=TASA)
        trozos = []
        try:
            for marco in contenedor.decode(pista):
                for salida in remuestreador.resample(marco):
                    trozos.append(salida.to_ndarray().reshape(-1))
                if avance and trozos:
                    avance(sum(len(t) for t in trozos) / TASA, total)
            # The resampler holds half-converted samples; it has to be flushed.
            for salida in remuestreador.resample(None):
                trozos.append(salida.to_ndarray().reshape(-1))
        except Exception as e:
            raise ArchivoIlegible(nombre, type(e).__name__)

    if not trozos:
        raise SinPistaDeAudio(nombre)

    senal = np.concatenate(trozos).astype(np.float32) / 32768.0
    return senal, len(senal) / TASA
