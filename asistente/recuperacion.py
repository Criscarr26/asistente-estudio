# -*- coding: utf-8 -*-
"""Stage 5: find the passages that talk about what is being asked.

The question is taken to the same vector space as the fragments and the
closest ones are requested. The threshold is the delicate piece: without it,
the system always returns something, and "the closest match" from a corpus
that does not cover the topic still does not cover the topic.

What is added here over the first version is that the corpus is no longer
uniform. Before, everything was recorded classes and they were all worth the
same. Now the recording, the document the teacher posted, an assignment
statement and a classmate's message live side by side, and from several
terms. Two things follow from that:

  - Relevance and credibility are different. A classmate's message can be
    about exactly the topic being asked; that makes it relevant, not
    reliable. That is why the threshold is applied to the raw distance and
    authority only reorders what already passed the threshold: the
    teacher's material goes up, the chat goes down, but nothing is hidden.
  - Old material may be out of date. Material from a previous term is
    penalized a little, without discarding it, because sometimes it is
    exactly what is being looked for.
"""
from .almacen import MODELOS, buscar, periodo_activo
from .errores import SinPasajesPertinentes
from .indice import vectorizar

# Cosine distance. Above this the passages are no longer about the subject;
# the value comes from trying questions with a known answer and questions about
# topics that were never covered in the term's classes.
UMBRAL = 0.62
CUANTOS = 6

# What is added to a passage's distance depending on where it comes from. It is not
# a probability, it is a tie-breaker: with equal relevance, what the person
# teaching the course said wins.
PESO_AUTORIDAD = {"oficial": 0.00, "docente": 0.02, "estudiante": 0.08}
PESO_PERIODO_VIEJO = 0.05

NOMBRE_TIPO = {"clase": "clase", "documento": "documento", "anuncio": "anuncio",
               "tarea": "tarea", "mensaje": "mensaje de Teams"}


def recuperar(pregunta, fuente_id=None, asignatura_id=None, periodo=None,
              tipos=None, cuantos=CUANTOS, umbral=UMBRAL):
    """Returns the relevant passages or explains that there are none."""
    pregunta = (pregunta or "").strip()
    if len(pregunta) < 3:
        raise SinPasajesPertinentes("una pregunta tan corta")

    vector = vectorizar([pregunta], MODELOS)[0]
    # More are requested than will be used: reordering by authority only
    # helps if there is something to choose from.
    candidatos = buscar(vector, cuantos=max(cuantos * 3, 12), fuente_id=fuente_id,
                        asignatura_id=asignatura_id, periodo=periodo, tipos=tipos)

    pasajes = [p for p in candidatos if p["distancia"] <= umbral]
    if not pasajes:
        raise SinPasajesPertinentes(_alcance(fuente_id, asignatura_id, periodo,
                                             candidatos))

    activo = periodo_activo()
    codigo_activo = activo["codigo"] if activo else None
    for p in pasajes:
        castigo = PESO_AUTORIDAD.get(p.get("autoridad") or "oficial", 0.08)
        if codigo_activo and p.get("periodo") and p["periodo"] != codigo_activo:
            castigo += PESO_PERIODO_VIEJO
        p["puntuacion"] = p["distancia"] + castigo
    pasajes.sort(key=lambda p: p["puntuacion"])
    return pasajes[:cuantos]


def _alcance(fuente_id, asignatura_id, periodo, candidatos):
    """The text for "nothing was said about that", with the scope that was used."""
    if fuente_id:
        return "esta clase"
    if asignatura_id and candidatos:
        return "las fuentes de %s" % (candidatos[0].get("asignatura") or "esa materia")
    if asignatura_id:
        return "esa materia"
    if periodo:
        return "las materias de ese periodo"
    return "lo que hay indizado"


def cita(pasaje):
    """The marker shown next to each statement.

    It changes with the source type because the unit of reference changes: a
    recording is cited by the minute and a document by the page. Citing a page
    as if it were a minute would be a reference that cannot be checked, which is
    the opposite of what a citation is for.
    """
    titulo = pasaje.get("titulo") or "sin título"
    unidad = pasaje.get("unidad") or (
        "minuto" if (pasaje.get("tipo") or "clase") == "clase" else "parrafo")
    donde = int(pasaje.get("inicio") or 0)

    if unidad == "minuto":
        return "%s · %02d:%02d" % (titulo, donde // 60, donde % 60)
    if unidad == "fecha" or (pasaje.get("tipo") == "mensaje" and pasaje.get("fecha")):
        fecha = (pasaje.get("fecha") or "")[:10]
        return "%s · %s" % (titulo, fecha) if fecha else titulo
    etiqueta = {"pagina": "p.", "diapositiva": "lámina", "apartado": "apartado",
                "parrafo": "párrafo"}.get(unidad, "")
    return "%s · %s %d" % (titulo, etiqueta, max(1, donde))


def procedencia(pasaje):
    """Where a passage comes from, in one line, to put under the answer.

    It carries the type, the course and the date on purpose: the requirement is
    not only to cite, but to make it possible to see whether what is cited is
    class material or a group's conversation, and from when.
    """
    partes = [NOMBRE_TIPO.get(pasaje.get("tipo") or "clase", "fuente")]
    if pasaje.get("asignatura"):
        partes.append(pasaje["asignatura"])
    if pasaje.get("fecha"):
        partes.append(str(pasaje["fecha"])[:10])
    if (pasaje.get("autoridad") or "oficial") == "estudiante":
        partes.append("conversación entre estudiantes, no material de clase")
    return " · ".join(partes)
