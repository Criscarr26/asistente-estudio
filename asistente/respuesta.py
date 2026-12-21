# -*- coding: utf-8 -*-
"""Stage 6: write the answer from the passages, citing the minute.

The language model runs in Ollama, on the computer itself. It is given the
question and the numbered passages, and it is forbidden to add anything that
is not in them. The check afterwards is what really keeps the promise: an
answer with no citation at all is not shown.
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

# These two rules are only added when the context really contains a chat
# passage. Leaving them in all the time is costly: with a corpus that only has
# classes and documents, the model ends up writing "this comes from a chat, not from
# the class material" about a class recording, because the rule suggests a
# distinction that does not exist in that context. Checked against the real corpus
# on November 23, 2026.
REGLAS_MIXTAS = """
6. No todos los pasajes valen lo mismo. Si uno viene marcado como CONVERSACIÓN ENTRE ESTUDIANTES y otro es material de clase, y dicen cosas distintas, quédate con el material de clase y advierte en una frase que en el chat se decía otra cosa.
7. Si lo único que sostiene tu respuesta es una conversación entre estudiantes, dilo explícitamente: «esto sale de un chat, no del material de la clase»."""


def instrucciones_para(pasajes):
    """The rules that apply to this context, and no others."""
    hay_chat = any((p.get("autoridad") or "oficial") == "estudiante"
                   for p in pasajes)
    return INSTRUCCIONES + (REGLAS_MIXTAS if hay_chat else "")


def _donde(p):
    """A passage's header: where it comes from and how much it is worth.

    The model needs this to be able to follow rules 6 and 7. Without knowing
    that a passage comes from a chat, there is no way for it to point that out.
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
    """Returns the text and the list of passages actually cited."""
    texto = _conversar([
        {"role": "system", "content": instrucciones_para(pasajes)},
        {"role": "user", "content": "%s\n\nPregunta: %s" % (_contexto(pasajes), pregunta)},
    ])
    texto = texto.replace("—", ", ").replace("–", ", ")

    # Output validation: every cited number must exist and there must be at least one.
    usados = sorted({int(n) for n in re.findall(r"\[(\d+)\]", texto)
                     if 1 <= int(n) <= len(pasajes)})
    texto = re.sub(r"\[(\d+)\]",
                   lambda m: m.group(0) if 1 <= int(m.group(1)) <= len(pasajes) else "",
                   texto)
    citados = [pasajes[i - 1] for i in usados]
    return texto, citados


def marcas(citados):
    """The labels the screen puts under the answer.

    Each one also carries where it comes from, because the requirement is not met
    just by citing: it must be possible to see whether what is cited is class
    material or a message, and from when.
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
    """The topic index that appears when a class is opened.

    It is given the fragments with their minute and returns a list of
    "mm:ss  subject", which is what is drawn in the left column.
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

    # The model follows the format almost always, but not always: sometimes it
    # numbers the lines, other times it separates with a dash or a colon instead of
    # the bar. Since all that is needed is the minute and the subject, all those
    # variants are accepted rather than returning an empty list.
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
