# -*- coding: utf-8 -*-
"""Stage 4: group the transcript into fragments and turn them into vectors.

A Whisper segment lasts a few seconds and on its own says nothing: "and so
that is what has to be handed in" cannot be retrieved or understood without
what came before. That is why they are grouped into fragments of up to a
minute, which is the unit that is indexed, retrieved and cited.
"""
import os
from dataclasses import dataclass, field

from .errores import ModeloNoDisponible

MODELO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SEGUNDOS = 55          # maximum length of a fragment
CARACTERES = 700       # and a text cap, whichever comes first

_codificador = None


@dataclass
class Fragmento:
    inicio: float
    fin: float
    texto: str
    hablantes: str = ""

    def reloj(self):
        return "%02d:%02d" % (int(self.inicio) // 60, int(self.inicio) % 60)


def agrupar(segmentos):
    """Joins consecutive segments; cuts by time and length, not by speaker."""
    fragmentos, actual = [], []

    def cerrar():
        if not actual:
            return
        voces = []
        for s in actual:
            if s.hablante and s.hablante not in voces:
                voces.append(s.hablante)
        fragmentos.append(Fragmento(
            inicio=actual[0].inicio,
            fin=actual[-1].fin,
            texto=" ".join(s.texto for s in actual).strip(),
            hablantes=", ".join(voces)))
        actual.clear()

    # The cut is decided by time and length, never by a change of speaker.
    # Cutting by speaker seemed natural, but it leaves the index at the mercy of
    # diarization: as soon as it wavers, the corpus turns into a list of
    # five-second fragments that mean nothing on their own and cannot be
    # retrieved. The fragment is a unit of topic, not a turn.
    for s in segmentos:
        if actual:
            largo = sum(len(x.texto) + 1 for x in actual)
            if (s.fin - actual[0].inicio) > SEGUNDOS or largo > CARACTERES:
                cerrar()
        actual.append(s)
    cerrar()
    return fragmentos


def codificador(carpeta_modelos):
    """The vector representation model, loaded once per process."""
    global _codificador
    if _codificador is None:
        os.makedirs(carpeta_modelos, exist_ok=True)
        try:
            from sentence_transformers import SentenceTransformer
            _codificador = SentenceTransformer(MODELO, cache_folder=carpeta_modelos,
                                               device="cpu")
        except Exception as e:
            raise ModeloNoDisponible(MODELO, type(e).__name__)
    return _codificador


def vectorizar(textos, carpeta_modelos, avance=None):
    """Returns one normalized vector per text."""
    modelo = codificador(carpeta_modelos)
    if avance:
        avance(0, len(textos))
    vectores = modelo.encode(textos, normalize_embeddings=True,
                             batch_size=16, show_progress_bar=False)
    if avance:
        avance(len(textos), len(textos))
    return [v.tolist() for v in vectores]


def indizar(segmentos, carpeta_modelos, avance=None):
    """From the attributed segments to the fragments with their vector."""
    fragmentos = agrupar(segmentos)
    vectores = vectorizar([f.texto for f in fragmentos], carpeta_modelos, avance)
    return fragmentos, vectores
