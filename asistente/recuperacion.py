# -*- coding: utf-8 -*-
"""Etapa 5: encontrar los pasajes que hablan de lo que se pregunta.

La pregunta se lleva al mismo espacio vectorial que los fragmentos y se piden
los mas proximos. El umbral es la pieza delicada: sin el, el sistema siempre
devuelve algo, y «lo mas parecido» de un corpus que no trata el tema sigue sin
tratar el tema.

Lo que se anade aqui sobre la primera version es que el corpus ya no es
homogeneo. Antes todo eran clases grabadas y todas valian lo mismo. Ahora
conviven la grabacion, el documento que colgo la profesora, el enunciado de
una tarea y un mensaje de un companero, y de varios cuatrimestres. Dos cosas
se siguen de ahi:

  - La pertinencia y la credibilidad son distintas. Un mensaje de un
    companero puede tratar exactamente el tema que se pregunta; eso lo hace
    pertinente, no fiable. Por eso el umbral se aplica a la distancia cruda y
    la autoridad solo reordena lo que ya paso el umbral: lo del docente sube,
    lo del chat baja, pero nada se oculta.
  - Lo viejo puede estar desfasado. Lo de un periodo anterior se penaliza un
    poco, sin descartarlo, porque a veces es justo lo que se busca.
"""
from .almacen import MODELOS, buscar, periodo_activo
from .errores import SinPasajesPertinentes
from .indice import vectorizar

# Distancia coseno. Por encima de esto los pasajes ya no hablan del asunto;
# el valor sale de probar preguntas con respuesta conocida y preguntas sobre
# temas que nunca se trataron en las clases del periodo.
UMBRAL = 0.62
CUANTOS = 6

# Lo que se le suma a la distancia de un pasaje segun de donde venga. No es
# una probabilidad, es un desempate: a igualdad de pertinencia, manda lo que
# dijo quien imparte la materia.
PESO_AUTORIDAD = {"oficial": 0.00, "docente": 0.02, "estudiante": 0.08}
PESO_PERIODO_VIEJO = 0.05

NOMBRE_TIPO = {"clase": "clase", "documento": "documento", "anuncio": "anuncio",
               "tarea": "tarea", "mensaje": "mensaje de Teams"}


def recuperar(pregunta, fuente_id=None, asignatura_id=None, periodo=None,
              tipos=None, cuantos=CUANTOS, umbral=UMBRAL):
    """Devuelve los pasajes pertinentes o explica que no los hay."""
    pregunta = (pregunta or "").strip()
    if len(pregunta) < 3:
        raise SinPasajesPertinentes("una pregunta tan corta")

    vector = vectorizar([pregunta], MODELOS)[0]
    # Se piden mas de los que se van a usar: el reordenado por autoridad solo
    # sirve si hay de donde elegir.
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
    """El texto del «no se dijo nada sobre eso», con el alcance que se uso."""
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
    """La marca que se muestra al lado de cada afirmacion.

    Cambia con el tipo de fuente porque la unidad de referencia cambia: una
    grabacion se cita por el minuto y un documento por la pagina. Citar una
    pagina como si fuera un minuto seria una referencia que no se puede
    comprobar, que es lo contrario de lo que una cita sirve.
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
    """De donde sale un pasaje, en una linea, para ponerlo bajo la respuesta.

    Lleva el tipo, la materia y la fecha a proposito: el requisito no es solo
    citar, es que se pueda ver si lo que se cita es material de clase o la
    conversacion de un grupo, y de cuando.
    """
    partes = [NOMBRE_TIPO.get(pasaje.get("tipo") or "clase", "fuente")]
    if pasaje.get("asignatura"):
        partes.append(pasaje["asignatura"])
    if pasaje.get("fecha"):
        partes.append(str(pasaje["fecha"])[:10])
    if (pasaje.get("autoridad") or "oficial") == "estudiante":
        partes.append("conversación entre estudiantes, no material de clase")
    return " · ".join(partes)
