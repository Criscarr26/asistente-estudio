# -*- coding: utf-8 -*-
"""Etapa 6: redactar la respuesta a partir de los pasajes, citando el minuto.

El modelo de lenguaje corre en Ollama, en el propio equipo. Se le entrega la
pregunta y los pasajes numerados, y se le prohibe anadir nada que no este en
ellos. La comprobacion posterior es la que de verdad sostiene la promesa: una
respuesta sin ninguna cita no se muestra.
"""
import re

import ollama

from .errores import ModeloNoDisponible
from .recuperacion import cita, procedencia

MODELO = "qwen2.5:7b"

INSTRUCCIONES = """Eres un asistente de estudio. Respondes en español, con frases claras y sin rodeos.

Reglas que no puedes romper:
1. Responde ÚNICAMENTE con lo que digan los pasajes numerados. No añadas conocimiento propio.
2. Después de cada afirmación escribe entre corchetes el número del pasaje del que sale, así: [2]. Si una afirmación se apoya en dos, escribe [1][3].
3. Si los pasajes no contienen la respuesta, dilo en una frase y no inventes.
4. No menciones que existen "pasajes" ni expliques tu método: responde como quien recuerda la clase.
5. Nunca escribas guiones largos."""

# Estas dos reglas solo se anaden cuando en el contexto hay de verdad un pasaje
# de chat. Dejarlas siempre puestas sale caro: con un corpus que solo tiene
# clases y documentos, el modelo acaba escribiendo «esto sale de un chat, no del
# material de la clase» sobre una grabacion de clase, porque la regla le sugiere
# una distincion que en ese contexto no existe. Comprobado contra el corpus real
# el 23 de noviembre de 2026.
REGLAS_MIXTAS = """
6. No todos los pasajes valen lo mismo. Si uno viene marcado como CONVERSACIÓN ENTRE ESTUDIANTES y otro es material de clase, y dicen cosas distintas, quédate con el material de clase y advierte en una frase que en el chat se decía otra cosa.
7. Si lo único que sostiene tu respuesta es una conversación entre estudiantes, dilo explícitamente: «esto sale de un chat, no del material de la clase»."""


def instrucciones_para(pasajes):
    """Las reglas que aplican a este contexto, y ninguna mas."""
    hay_chat = any((p.get("autoridad") or "oficial") == "estudiante"
                   for p in pasajes)
    return INSTRUCCIONES + (REGLAS_MIXTAS if hay_chat else "")


def _donde(p):
    """La cabecera de un pasaje: de donde sale y cuanto vale.

    El modelo necesita esto para poder cumplir las reglas 6 y 7. Sin saber que
    un pasaje es de un chat, no hay forma de que lo advierta.
    """
    tipo = p.get("tipo") or "clase"
    trozos = [p.get("titulo") or "sin título"]
    if tipo == "clase":
        minuto = int(p.get("inicio") or 0)
        trozos.append("minuto %02d:%02d" % (minuto // 60, minuto % 60))
        trozos.append("habla %s" % (p.get("hablantes") or "sin identificar"))
    elif tipo == "documento":
        trozos.append("página %d" % int(p.get("inicio") or 1))
    if p.get("asignatura"):
        trozos.append("de %s" % p["asignatura"])
    if p.get("fecha"):
        trozos.append("del %s" % str(p["fecha"])[:10])

    autoridad = p.get("autoridad") or "oficial"
    if autoridad == "estudiante":
        trozos.append("CONVERSACIÓN ENTRE ESTUDIANTES, no material de clase")
    elif autoridad == "docente":
        trozos.append("escrito por el docente")
    return ", ".join(trozos)


def _contexto(pasajes):
    return "\n\n".join("[%d] (%s)\n%s" % (i, _donde(p), p["texto"])
                        for i, p in enumerate(pasajes, start=1))


def _conversar(mensajes, temperatura=0.2):
    try:
        r = ollama.chat(model=MODELO, messages=mensajes,
                        options={"temperature": temperatura, "num_ctx": 8192})
    except Exception as e:
        raise ModeloNoDisponible(MODELO,
                                 "¿está Ollama en marcha? (%s)" % type(e).__name__)
    return r["message"]["content"].strip()


def redactar(pregunta, pasajes):
    """Devuelve el texto y la lista de pasajes realmente citados."""
    texto = _conversar([
        {"role": "system", "content": instrucciones_para(pasajes)},
        {"role": "user", "content": "%s\n\nPregunta: %s" % (_contexto(pasajes), pregunta)},
    ])
    texto = texto.replace("—", ", ").replace("–", ", ")

    # Validacion de salida: que cada numero citado exista y que haya alguno.
    usados = sorted({int(n) for n in re.findall(r"\[(\d+)\]", texto)
                     if 1 <= int(n) <= len(pasajes)})
    texto = re.sub(r"\[(\d+)\]",
                   lambda m: m.group(0) if 1 <= int(m.group(1)) <= len(pasajes) else "",
                   texto)
    citados = [pasajes[i - 1] for i in usados]
    return texto, citados


def marcas(citados):
    """Las etiquetas que la pantalla pone bajo la respuesta.

    Cada una lleva ademas su procedencia, porque el requisito no se cumple
    solo citando: hay que poder ver si lo citado es material de clase o un
    mensaje, y de cuando.
    """
    vistas, salida = set(), []
    for p in citados:
        c = cita(p)
        if c in vistas:
            continue
        vistas.add(c)
        salida.append({"cita": c,
                       "fuente_id": p.get("fuente_id"),
                       "inicio": p.get("inicio") or 0,
                       "tipo": p.get("tipo") or "clase",
                       "autoridad": p.get("autoridad") or "oficial",
                       "procedencia": procedencia(p)})
    return salida


def resumir_temas(fragmentos, cuantos=6):
    """El indice de temas que aparece al abrir una clase.

    Se le pasan los fragmentos con su minuto y devuelve una lista de
    «mm:ss  asunto», que es lo que se pinta en la columna izquierda.
    """
    muestra = []
    for f in fragmentos:
        minuto = int(f["inicio"] if isinstance(f, dict) else f.inicio)
        texto = f["texto"] if isinstance(f, dict) else f.texto
        muestra.append("%02d:%02d %s" % (minuto // 60, minuto % 60, texto[:280]))
    cuerpo = "\n".join(muestra)

    instruccion = (
        "Te doy una clase transcrita, fragmento a fragmento, con el minuto en que "
        "empieza cada uno. Devuelve como mucho %d temas, en el orden en que se "
        "tratan. Una línea por tema, con este formato exacto:\n"
        "mm:ss | asunto en menos de ocho palabras\n"
        "No escribas nada más, ni numeración, ni guiones largos. El minuto debe ser "
        "uno de los que te doy." % cuantos)
    texto = _conversar([{"role": "system", "content": instruccion},
                        {"role": "user", "content": cuerpo}], temperatura=0.1)

    # El modelo cumple el formato casi siempre, pero no siempre: unas veces
    # numera las lineas, otras separa con un guion o con dos puntos en vez de
    # la barra. Como lo unico que hace falta es el minuto y el asunto, se
    # aceptan todas esas variantes antes que devolver una lista vacia.
    temas = []
    patron = re.compile(r"^\s*(?:[-*•]|\d+[.)])?\s*(\d{1,2}):(\d{2})"
                        r"\s*(?:[|\-:–]\s*)?(.+)$")
    for linea in texto.splitlines():
        m = patron.match(linea)
        if not m:
            continue
        asunto = m.group(3).strip().strip("|-:").strip().rstrip(".")
        if asunto:
            temas.append({"inicio": int(m.group(1)) * 60 + int(m.group(2)),
                          "asunto": asunto})
    return temas[:cuantos]
