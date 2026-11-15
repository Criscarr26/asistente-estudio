# -*- coding: utf-8 -*-
"""Etapa 3: decir quien habla en cada segmento.

El reporte 4 preveia pyannote.audio. Al construirlo se descarto, y conviene
dejar dicho por que: sus modelos estan tras una cuenta y una aceptacion de
licencia en Hugging Face, de modo que el sistema dejaria de funcionar sin
registrarse, y una de las condiciones del proyecto es que todo corra en el
equipo sin cuentas ni servicios de terceros.

En su lugar se hace una diarizacion propia y mas modesta: de cada segmento se
extrae una firma espectral, las firmas se agrupan y el grupo que mas tiempo
habla se toma por el docente. Distingue bien dos voces separadas y se equivoca
cuando se solapan; es una simplificacion declarada, no un descuido.
"""
import numpy as np
import torch
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics import silhouette_score

TASA = 16000
MELS = 40
MINIMO = 1.2          # segundos: por debajo de esto la firma es puro ruido
MAX_VOCES = 5


def _banco_mel(n_fft, mels, tasa):
    """Filtros triangulares en escala mel, construidos a mano para no
    arrastrar torchaudio solo por esto."""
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
    """Media y desviacion del log-mel: ochenta numeros que describen la voz."""
    if len(trozo) < 512:
        return None
    x = torch.from_numpy(np.ascontiguousarray(trozo))
    espectro = torch.stft(x, n_fft=512, hop_length=160, win_length=400,
                          window=torch.hann_window(400), return_complex=True)
    potencia = (espectro.abs() ** 2).numpy()
    mel = np.log(_BANCO @ potencia + 1e-8)
    return np.concatenate([mel.mean(axis=1), mel.std(axis=1)])


# Silueta minima para fiarse de la separacion. Por debajo de 0.50 se acepta
# que los grupos no son voces: medido sobre dos clases reales, estas firmas dan
# 0.355 y 0.348, de modo que lo que agrupan es el nivel de grabacion o el ruido
# de fondo, no quien habla. El sistema lo declara en vez de inventar nombres.
FIABLE = 0.50


def _cuantas_voces(X):
    """Devuelve el numero de grupos y lo bien separados que estan."""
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
    """Quita los cambios de hablante de un solo segmento.

    En una clase nadie se turna frase a frase: quien toma la palabra la
    sostiene. Un cambio aislado entre dos tramos del mismo hablante es casi
    siempre un fallo de la agrupacion, y se corrige por mayoria del vecindario.
    """
    salida = etiquetas.copy()
    for i in range(len(etiquetas)):
        a, b = max(0, i - ventana), min(len(etiquetas), i + ventana + 1)
        vecinos = list(etiquetas[a:b])
        salida[i] = max(set(vecinos), key=vecinos.count)
    return salida


def atribuir(senal, segmentos, avance=None):
    """Pone a cada segmento su etiqueta de hablante, en el mismo objeto."""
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
        """No se pudo distinguir quien habla: no se atribuye a nadie."""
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

    # Un grupo que apenas habla casi siempre es ruido de la agrupacion, no una
    # persona: se absorbe en el mayoritario antes de ponerle nombre a nadie.
    total = len(etiquetas)
    conteo = {e: int((etiquetas == e).sum()) for e in set(etiquetas)}
    mayor = max(conteo, key=conteo.get)
    etiquetas = np.array([mayor if conteo[e] / total < 0.12 else e for e in etiquetas])
    if len(set(etiquetas)) < 2:
        return sin_separar()

    # El que mas tiempo habla en una clase es el docente; el resto, estudiantes
    # numerados por el orden en que intervienen.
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

    # Los segmentos cortos heredan la etiqueta del largo mas proximo en el tiempo.
    puestos = [s for s in segmentos if s.hablante]
    for s in segmentos:
        if not s.hablante and puestos:
            vecino = min(puestos, key=lambda p: abs(p.inicio - s.inicio))
            s.hablante = vecino.hablante
    return segmentos
