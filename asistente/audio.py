# -*- coding: utf-8 -*-
"""Etapa 1: sacar del video una senal de audio que el reconocedor pueda leer.

No hace falta tener FFmpeg instalado aparte: PyAV trae las bibliotecas de
FFmpeg dentro del propio paquete, asi que el sistema decodifica sin depender
de nada que el estudiante tenga que instalar a mano.
"""
import hashlib
import os
import shutil

import av
import numpy as np

from .errores import (ArchivoIlegible, EspacioInsuficiente, FormatoNoAdmitido,
                      SinPistaDeAudio)

TASA = 16000                      # la que esperan los modelos de habla
ADMITIDOS = (".mp4", ".mkv", ".mov", ".avi", ".webm",
             ".mp3", ".wav", ".m4a", ".ogg", ".flac")


def validar(ruta):
    """Comprueba lo que se puede comprobar antes de tocar el archivo."""
    extension = os.path.splitext(ruta)[1].lower()
    if extension not in ADMITIDOS:
        raise FormatoNoAdmitido(extension, ADMITIDOS)
    if not os.path.isfile(ruta):
        raise ArchivoIlegible(os.path.basename(ruta), "no existe")
    return extension


def resumen(ruta, trozo=1 << 20):
    """Huella del archivo para no incorporar dos veces la misma grabacion.

    Se resumen el principio, el final y el tamano en lugar del archivo entero:
    sobre un video de medio giga la diferencia es de minutos a milisegundos, y
    dos grabaciones distintas no coinciden en las tres cosas a la vez.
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
    """El corpus y el indice ocupan bastante menos que el video, pero no cero."""
    necesario = os.path.getsize(ruta) * holgura
    libre = shutil.disk_usage(destino).free
    if libre < necesario:
        raise EspacioInsuficiente(int((necesario - libre) / (1 << 20)))


def extraer_audio(ruta, avance=None):
    """Devuelve la senal en mono a 16 kHz y la duracion real en segundos.

    `avance` recibe los segundos ya decodificados y el total estimado, que es
    lo que alimenta la barra de la pantalla de incorporacion.
    """
    validar(ruta)
    nombre = os.path.basename(ruta)
    try:
        contenedor = av.open(ruta)
    except Exception as e:                       # av lanza de todo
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
            # El remuestreador guarda muestras a medio convertir; hay que vaciarlo.
            for salida in remuestreador.resample(None):
                trozos.append(salida.to_ndarray().reshape(-1))
        except Exception as e:
            raise ArchivoIlegible(nombre, type(e).__name__)

    if not trozos:
        raise SinPistaDeAudio(nombre)

    senal = np.concatenate(trozos).astype(np.float32) / 32768.0
    return senal, len(senal) / TASA
