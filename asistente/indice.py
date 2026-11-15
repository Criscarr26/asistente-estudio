# -*- coding: utf-8 -*-
"""Etapa 4: agrupar la transcripcion en fragmentos y convertirlos en vectores.

Un segmento de Whisper dura unos pocos segundos y aislado no dice nada: «y
entonces eso es lo que hay que entregar» no se puede recuperar ni entender sin
lo que vino antes. Por eso se agrupan en fragmentos de hasta un minuto, que es
la unidad que se indiza, se recupera y se cita.
"""
import os
from dataclasses import dataclass, field

from .errores import ModeloNoDisponible

MODELO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
SEGUNDOS = 55          # duracion maxima de un fragmento
CARACTERES = 700       # y tope de texto, lo que llegue antes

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
    """Junta segmentos consecutivos; corta al cambiar de hablante."""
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

    # El corte lo manda el tiempo y la longitud, nunca el cambio de hablante.
    # Cortar por hablante parecia natural, pero deja el indice a merced de la
    # diarizacion: en cuanto esta oscila, el corpus se vuelve una lista de
    # fragmentos de cinco segundos que, sueltos, no significan nada y no hay
    # manera de recuperar. El fragmento es una unidad de tema, no un turno.
    for s in segmentos:
        if actual:
            largo = sum(len(x.texto) + 1 for x in actual)
            if (s.fin - actual[0].inicio) > SEGUNDOS or largo > CARACTERES:
                cerrar()
        actual.append(s)
    cerrar()
    return fragmentos


def codificador(carpeta_modelos):
    """El modelo de representacion vectorial, cargado una vez por proceso."""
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
    """Devuelve un vector normalizado por texto."""
    modelo = codificador(carpeta_modelos)
    if avance:
        avance(0, len(textos))
    vectores = modelo.encode(textos, normalize_embeddings=True,
                             batch_size=16, show_progress_bar=False)
    if avance:
        avance(len(textos), len(textos))
    return [v.tolist() for v in vectores]


def indizar(segmentos, carpeta_modelos, avance=None):
    """De los segmentos atribuidos a los fragmentos con su vector."""
    fragmentos = agrupar(segmentos)
    vectores = vectorizar([f.texto for f in fragmentos], carpeta_modelos, avance)
    return fragmentos, vectores
