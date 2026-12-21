# -*- coding: utf-8 -*-
"""Stage 3: say who is speaking in each segment.

Report 4 planned on pyannote.audio. It was dropped during the build, and it is
worth recording why: its models sit behind an account and a license
acceptance on Hugging Face, so the system would stop working without signing
up, and one of the project's conditions is that everything runs on the
computer with no accounts or third-party services.

Instead, a homemade and more modest diarization is done: a spectral signature
is extracted from each segment, the signatures are clustered and the group
that speaks the longest is taken to be the teacher. It tells two separate
voices apart well and gets it wrong when they overlap; it is a stated
simplification, not an oversight.
"""
import numpy as np
import torch
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import silhouette_score

TASA = 16000
MELS = 40
MINIMO = 1.2          # seconds: below this the signature is pure noise
MAX_VOCES = 5


def _banco_mel(n_fft, mels, tasa):
    """Triangular mel-scale filters, built by hand so as not to
    pull in torchaudio just for this.
    """
    def a_mel(f):
        return 2595.0 * np.log10(1.0 + f / 700.0)

    def a_hz(m):
        return 700.0 * (10.0 ** (m / 2595.0) - 1.0)

    bordes = a_hz(np.linspace(a_mel(60), a_mel(tasa / 2), mels + 2))
    puntos = np.floor((n_fft + 1) * bordes / tasa).astype(int)
    banco = np.zeros((mels, n_fft // 2 + 1), dtype=np.float32)
    for i in range(mels):
        izq, centro, der = puntos[i], puntos[i + 1], puntos[i + 2]
        if centro == izq:
            centro = izq + 1
        if der == centro:
            der = centro + 1
        banco[i, izq:centro] = np.linspace(0, 1, centro - izq, endpoint=False)
        banco[i, centro:der] = np.linspace(1, 0, der - centro, endpoint=False)
    return banco


_BANCO = _banco_mel(512, MELS, TASA)


def _firma(trozo):
    """Mean and deviation of the log-mel: eighty numbers that describe the voice."""
    if len(trozo) < 512:
        return None
    x = torch.from_numpy(np.ascontiguousarray(trozo))
    espectro = torch.stft(x, n_fft=512, hop_length=160, win_length=400,
                          window=torch.hann_window(400), return_complex=True)
    potencia = (espectro.abs() ** 2).numpy()
    mel = np.log(_BANCO @ potencia + 1e-8)
    return np.concatenate([mel.mean(axis=1), mel.std(axis=1)])


# Minimum silhouette to trust the separation. Below 0.50 it is accepted
# that the groups are not voices: measured on two real classes, these signatures give
# 0.355 and 0.348, so what they group is the recording level or the background
# noise, not who is speaking. The system says so instead of inventing names.
FIABLE = 0.50


def _cuantas_voces(X):
    """Returns the number of groups and how well separated they are."""
    if len(X) < 4:
        return 1, 0.0
    mejor, cuantas = -1.0, 1
    for k in range(2, min(MAX_VOCES, len(X) - 1) + 1):
        etiquetas = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(X)
        if len(set(etiquetas)) < 2:
            continue
        s = silhouette_score(X, etiquetas)
        if s > mejor:
            mejor, cuantas = s, k
    return cuantas, max(0.0, mejor)


def _suavizar(etiquetas, ventana=2):
    """Removes speaker changes that last a single segment.

    In a class nobody takes turns sentence by sentence: whoever takes the floor
    keeps it. An isolated change between two stretches of the same speaker is
    almost always a clustering error, and it is corrected by neighborhood
    majority.
    """
    salida = etiquetas.copy()
    for i in range(len(etiquetas)):
        a, b = max(0, i - ventana), min(len(etiquetas), i + ventana + 1)
        vecinos = list(etiquetas[a:b])
        salida[i] = max(set(vecinos), key=vecinos.count)
    return salida


def atribuir(senal, segmentos, avance=None):
    """Gives each segment its speaker label, on the same object."""
    largos = [s for s in segmentos if (s.fin - s.inicio) >= MINIMO]
    firmas, utiles = [], []
    for i, s in enumerate(largos):
        f = _firma(senal[int(s.inicio * TASA):int(s.fin * TASA)])
        if f is not None:
            firmas.append(f)
            utiles.append(s)
        if avance:
            avance(i + 1, len(largos))

    def sin_separar():
        """It could not tell who is speaking: nothing is attributed to anyone."""
        for s in segmentos:
            s.hablante = ""
        return segmentos

    if len(firmas) < 2:
        return sin_separar()

    X = np.vstack(firmas)
    X = (X - X.mean(axis=0)) / (X.std(axis=0) + 1e-6)
    k, separacion = _cuantas_voces(X)

    if k == 1 or separacion < FIABLE:
        return sin_separar()

    etiquetas = AgglomerativeClustering(n_clusters=k, linkage="ward").fit_predict(X)
    etiquetas = _suavizar(etiquetas)

    # A group that barely speaks is almost always clustering noise, not a
    # person: it is absorbed into the majority one before anyone is given a name.
    total = len(etiquetas)
    conteo = {e: int((etiquetas == e).sum()) for e in set(etiquetas)}
    mayor = max(conteo, key=conteo.get)
    etiquetas = np.array([mayor if conteo[e] / total < 0.12 else e for e in etiquetas])
    if len(set(etiquetas)) < 2:
        return sin_separar()

    # Whoever speaks the longest in a class is the teacher; the rest are students
    # numbered by the order in which they speak.
    tiempo = {}
    primera = {}
    for s, e in zip(utiles, etiquetas):
        tiempo[e] = tiempo.get(e, 0.0) + (s.fin - s.inicio)
        primera.setdefault(e, s.inicio)
    docente = max(tiempo, key=tiempo.get)
    otros = sorted([e for e in tiempo if e != docente], key=lambda e: primera[e])
    nombre = {docente: "Docente"}
    for n, e in enumerate(otros, start=1):
        nombre[e] = "Estudiante %d" % n

    for s, e in zip(utiles, etiquetas):
        s.hablante = nombre[e]

    # Short segments inherit the label of the closest long one in time.
    puestos = [s for s in segmentos if s.hablante]
    for s in segmentos:
        if not s.hablante and puestos:
            vecino = min(puestos, key=lambda p: abs(p.inicio - s.inicio))
            s.hablante = vecino.hablante
    return segmentos
