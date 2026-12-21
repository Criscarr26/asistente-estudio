# -*- coding: utf-8 -*-
"""The query: the question, the answer and where each thing comes from.

Each statement carries next to it the source and the exact point it comes
from, and those markers open the source at that point. If nothing indexed
covers the subject, the system says so instead of making it up.

What changes from the first version is that the corpus is now mixed: the
recording, the virtual-classroom document and a group's conversation live
side by side. That is why each citation carries its origin underneath, and
why a chat passage is flagged as such. Citing without saying what kind of
source is cited would be half a citation.
"""
import re

import streamlit as st

import asistente
from asistente import almacen
from asistente.errores import ErrorDelAsistente, SinPasajesPertinentes
from interfaz import estilo
from interfaz.inicio import barra, ir

EJEMPLOS = ["¿Qué hay que entregar y para cuándo?",
            "¿Qué se explicó en clase sobre el proyecto final?",
            "¿Qué dicen los documentos del aula sobre cómo redactar los objetivos?"]

TIPOS = {"clase": "Clases grabadas", "documento": "Documentos",
         "anuncio": "Anuncios", "tarea": "Enunciados", "mensaje": "Teams y chats"}


def _con_citas(texto, citas):
    """Replaces the model's [n] with the source's label."""
    def sustituir(m):
        i = int(m.group(1)) - 1
        return (" <span class='minuto'>%s</span>" % citas[i]["cita"]) \
            if 0 <= i < len(citas) else ""
    return re.sub(r"\s*\[(\d+)\]", sustituir, texto)


def _alcance():
    """The left column: what is being asked about.

    The scope is in plain view and not hidden because it is what explains an
    empty answer: "nothing was said" means very different things depending on
    whether one course or all of them are being asked.
    """
    estilo.apartado("Buscar en")
    materias = almacen.listar_asignaturas()
    activas = [m for m in materias if m["estado"] == "activa"]

    fijada = st.session_state.pop("alcance_materia", None)
    fuente_fijada = st.session_state.pop("alcance_fuente", None)

    if fuente_fijada:
        fuente, _ = almacen.leer_fuente(fuente_fijada)
        if fuente:
            st.session_state["solo_fuente"] = fuente_fijada
            st.caption("Solo en «%s»" % fuente["titulo"])
            if st.button("Quitar esa restricción"):
                st.session_state.pop("solo_fuente", None)
                st.rerun()
            return {"fuente_id": fuente_fijada}

    if st.session_state.get("solo_fuente"):
        fuente, _ = almacen.leer_fuente(st.session_state["solo_fuente"])
        if fuente:
            st.caption("Solo en «%s»" % fuente["titulo"])
            if st.button("Quitar esa restricción"):
                st.session_state.pop("solo_fuente", None)
                st.rerun()
            return {"fuente_id": st.session_state["solo_fuente"]}

    opciones = [("todo", "Todo lo indizado")]
    opciones += [("m%d" % m["id"], m["nombre"]) for m in activas]
    concluidas = [m for m in materias if m["estado"] == "concluida"]
    if concluidas:
        opciones += [("m%d" % m["id"], "%s (concluida)" % m["nombre"])
                     for m in concluidas]

    claves = [c for c, _ in opciones]
    inicial = claves.index("m%d" % fijada) if fijada and "m%d" % fijada in claves else 0
    elegido = st.radio("Alcance", claves, index=inicial,
                       format_func=lambda c: dict(opciones)[c],
                       label_visibility="collapsed")

    estilo.apartado("Qué fuentes")
    presentes = sorted({f["tipo"] for f in almacen.listar_fuentes()})
    marcados = []
    for t in presentes:
        if st.checkbox(TIPOS.get(t, t), value=True, key="tipo_%s" % t):
            marcados.append(t)

    filtros = {}
    if elegido != "todo":
        filtros["asignatura_id"] = int(elegido[1:])
    if marcados and len(marcados) < len(presentes):
        filtros["tipos"] = marcados
    elif not marcados:
        filtros["tipos"] = ["ninguno"]
    return filtros


def _respuesta(r):
    st.markdown(
        "<div style='text-align:right;margin:10px 0'>"
        "<span style='background:linear-gradient(100deg,#0f2b5b,#1e4c8f);color:#fff;"
        "border-radius:14px 14px 4px 14px;padding:10px 16px;display:inline-block;"
        "max-width:72%%;font-size:14.5px'>%s</span></div>" % r["pregunta"],
        unsafe_allow_html=True)

    if r.get("error"):
        st.error(r["error"])
        return
    if r.get("vacio"):
        st.warning(r["vacio"])
        return

    with st.container(border=True):
        st.markdown(_con_citas(r["texto"], r["citas"]), unsafe_allow_html=True)

        if not r["citas"]:
            st.caption("La respuesta no citó ningún pasaje, así que no se da por "
                       "buena. Prueba a preguntar de otra manera.")
            return

        if any(c["autoridad"] == "estudiante" for c in r["citas"]):
            st.markdown('<div class="aviso-chat">Parte de esto sale de una '
                        'conversación entre estudiantes, no del material de la '
                        'clase. Compruébalo antes de darlo por cierto.</div>',
                        unsafe_allow_html=True)

        st.divider()
        st.caption("De dónde sale")
        for c in r["citas"]:
            a, b = st.columns([2, 3])
            if a.button(c["cita"], key="c%s%s" % (c["fuente_id"], c["inicio"]),
                        use_container_width=True):
                ir("Fuente", fuente=c["fuente_id"], minuto=int(c["inicio"]))
            b.markdown("<div class='fuentecilla' style='padding-top:9px'>%s</div>"
                       % c["procedencia"], unsafe_allow_html=True)


def pintar():
    barra("Consultar")
    hay = [f for f in almacen.listar_fuentes() if f["estado"] == "lista"]

    lateral, panel = st.columns([1, 3])
    with lateral:
        filtros = _alcance()
        if st.session_state.get("historial"):
            estilo.apartado("Recientes")
            for q in st.session_state["historial"][-3:][::-1]:
                st.caption(q)

    with panel:
        estilo.titulo("Consultar",
                      "La respuesta se redacta solo con lo que hay indizado y "
                      "cita de dónde sale cada afirmación.")
        if not hay:
            estilo.vacio("Todavía no hay nada que consultar",
                         "Incorpora una grabación de clase o un documento del "
                         "aula y podrás preguntar sobre ellos.")
            if st.button("Incorporar material", type="primary"):
                ir("Incorporar")
            return

        pregunta = st.chat_input("Escribe tu pregunta…")
        if not pregunta and not st.session_state.get("respuesta"):
            st.caption("Por ejemplo:")
            for e in EJEMPLOS:
                if st.button(e, key="ej" + e[:14]):
                    pregunta = e
                    break

        if pregunta:
            st.session_state.setdefault("historial", []).append(pregunta)
            with st.spinner("Buscando y redactando… puede tardar un minuto en un "
                            "equipo sin tarjeta gráfica."):
                try:
                    st.session_state["respuesta"] = {
                        "pregunta": pregunta,
                        **asistente.preguntar(pregunta, **filtros)}
                except SinPasajesPertinentes as e:
                    st.session_state["respuesta"] = {"pregunta": pregunta,
                                                     "vacio": str(e)}
                except ErrorDelAsistente as e:
                    st.session_state["respuesta"] = {"pregunta": pregunta,
                                                     "error": str(e)}

        r = st.session_state.get("respuesta")
        if r:
            _respuesta(r)
