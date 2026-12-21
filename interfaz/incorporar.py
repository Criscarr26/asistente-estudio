# -*- coding: utf-8 -*-
"""Incorporate material and follow the processing.

Two very different things come in through the same door: a recording, which
takes minutes and goes through four stages, and a document, which takes
seconds. They are split into two tabs instead of two screens because for the
person using it it is the same task, "add something to this course".

It is the screen that keeps the user waiting the longest, so it is the one
that has the most to tell: stage, percentage, time and the latest recognized
sentences, which are the proof that the system is making progress.
"""
import os
import threading
import time

import streamlit as st

import asistente
from asistente import almacen
from asistente.errores import ErrorDelAsistente
from interfaz import estilo
from interfaz.inicio import barra, ir

AUDIO = ["mp4", "mkv", "mov", "avi", "webm", "mp3", "wav", "m4a", "ogg", "flac"]
TEXTO = ["pdf", "docx", "pptx", "txt", "md", "html", "htm"]


def _materias():
    activas = almacen.listar_asignaturas(estado="activa")
    return activas or almacen.listar_asignaturas()


def _elegir_materia(materias, clave):
    preferida = st.session_state.get("materia_elegida")
    indices = [m["id"] for m in materias]
    indice = indices.index(preferida) if preferida in indices else 0
    return st.selectbox(
        "Materia", materias, index=indice, key=clave,
        format_func=lambda m: ("%s · %s" % (m["codigo"], m["nombre"])
                               if m.get("codigo") else m["nombre"]))


def _lanzar(fn, *args, **kw):
    progreso = asistente.Progreso()
    st.session_state["progreso"] = progreso
    st.session_state["trabajo"] = os.path.basename(str(args[0]))
    kw["progreso"] = progreso

    def tarea():
        try:
            fn(*args, **kw)
        except Exception:
            pass        # the progress object already keeps the error; nobody is watching here

    threading.Thread(target=tarea, daemon=True).start()


def _guardar_subido(subido, carpeta):
    almacen.preparar()
    destino = os.path.join(carpeta, subido.name)
    with open(destino, "wb") as f:
        f.write(subido.getbuffer())
    return destino


def _formulario():
    estilo.titulo("Incorporar material",
                  "Nada sale de este equipo: se copia a la carpeta de datos y se "
                  "procesa aquí.")

    materias = _materias()
    if not materias:
        estilo.vacio("Primero hace falta una materia",
                     "Sincroniza el Aula Virtual, o crea una materia a mano, y "
                     "podrás incorporar material dentro de ella.")
        if st.button("Ir a Conexiones", type="primary"):
            ir("Conexiones")
        return

    grabacion, documento = st.tabs(["Grabación de clase", "Documento del aula"])

    with grabacion:
        subido = st.file_uploader("Grabación", type=AUDIO, key="sub_audio")
        a, b = st.columns(2)
        with a:
            materia = _elegir_materia(materias, "mat_audio")
        tamano = b.selectbox(
            "Modelo de reconocimiento", ["tiny", "base", "small"], index=1,
            help="base es el equilibrio razonable en un equipo sin tarjeta "
                 "gráfica; small es más preciso y mucho más lento.")
        if st.button("Transcribir", type="primary", disabled=subido is None):
            _lanzar(asistente.incorporar, _guardar_subido(subido, almacen.GRABACIONES),
                    materia["id"], tamano_modelo=tamano)
            st.rerun()

        st.divider()
        st.caption("También puedes escribir la ruta de un archivo que ya esté en "
                   "el equipo, sin copiarlo dos veces.")
        ruta = st.text_input("Ruta en el disco", placeholder=r"C:\...\Clase.mp4",
                             key="ruta_audio")
        if st.button("Transcribir ese archivo", disabled=not ruta.strip()):
            if not os.path.isfile(ruta.strip()):
                st.error("No encuentro ese archivo.")
            else:
                _lanzar(asistente.incorporar, ruta.strip(), materia["id"],
                        tamano_modelo=tamano)
                st.rerun()

    with documento:
        st.caption("Presentaciones, guías, enunciados, el programa de la "
                   "asignatura. Se indizan y se citan por su página o apartado.")
        doc = st.file_uploader("Documento", type=TEXTO, key="sub_doc")
        a, b = st.columns(2)
        with a:
            materia_doc = _elegir_materia(materias, "mat_doc")
        clase_doc = b.selectbox(
            "Qué es", ["documento", "anuncio", "tarea"], key="tipo_doc",
            help="Cambia cómo se cita y cuánto pesa frente a otras fuentes.")
        c, d = st.columns(2)
        titulo = c.text_input("Título", key="tit_doc",
                              placeholder="se toma del nombre del archivo")
        fecha = d.text_input("Fecha", key="fec_doc", placeholder="2026-11-14")
        if st.button("Incorporar documento", type="primary", disabled=doc is None):
            try:
                ruta = _guardar_subido(doc, almacen.MATERIALES)
                with st.spinner("Leyendo e indizando…"):
                    fid = asistente.incorporar_documento(
                        ruta, materia_doc["id"], tipo=clase_doc,
                        titulo=titulo.strip() or None, fecha=fecha.strip() or None)
                st.success("Listo.")
                ir("Fuente", fuente=fid)
            except ErrorDelAsistente as e:
                st.error(str(e))


@st.fragment(run_every=2)
def _seguimiento(progreso):
    """Repaints itself every two seconds.

    This used to be a loop with a wait and a repaint of the whole page, and
    Streamlit left the leftovers of the previous form visible, in gray, because
    the script never got to finish. As a fragment only this piece is repainted
    and the rest of the page stays still.
    """
    foto = progreso.foto()
    etapa = foto["etapa"]

    if foto["error"]:
        st.error(foto["error"])
        if st.button("Volver"):
            st.session_state.pop("progreso", None)
            ir("Panel")
        return

    if foto["terminado"]:
        st.success("Listo. Ya se puede consultar.")
        a, b = st.columns(2)
        if a.button("Abrir", type="primary"):
            fid = foto["fuente_id"]
            st.session_state.pop("progreso", None)
            ir("Fuente", fuente=fid)
        if b.button("Incorporar otra cosa"):
            st.session_state.pop("progreso", None)
            st.rerun()
        return

    estilo.titulo("Incorporando", st.session_state.get("trabajo", ""))

    # The overall progress splits the real weight: transcribing is what takes time.
    pesos = (0.08, 0.72, 0.10, 0.10)
    hecho = sum(pesos[:etapa]) + pesos[etapa] * foto["fraccion"]

    with st.container(border=True):
        a, b = st.columns([4, 1])
        a.markdown("**%s** &nbsp; <span style='color:#5d6b82'>etapa %d de 4</span>"
                   % (asistente.ETAPAS[etapa], etapa + 1), unsafe_allow_html=True)
        b.markdown("<div style='text-align:right;font-size:25px;font-weight:680;"
                   "color:#1e4c8f'>%d %%</div>" % round(hecho * 100),
                   unsafe_allow_html=True)
        st.progress(hecho)
        st.caption("%s · lleva %s en marcha"
                   % (foto["detalle"] or "trabajando",
                      time.strftime("%M:%S", time.gmtime(foto["transcurrido"]))))

    izq, der = st.columns(2)
    with izq:
        with st.container(border=True):
            st.markdown("###### Etapas")
            for i, e in enumerate(asistente.ETAPAS):
                marca = "✔" if i < etapa else ("◐" if i == etapa else "○")
                color = "#14213a" if i <= etapa else "#9aa3ad"
                st.markdown("<div style='color:%s;padding:3px 0'>%s &nbsp; %s</div>"
                            % (color, marca, e), unsafe_allow_html=True)
    with der:
        with st.container(border=True):
            st.markdown("###### Últimas frases reconocidas")
            if foto["ultimas"]:
                for f in foto["ultimas"]:
                    st.markdown("<span class='minuto'>%s</span> &nbsp; %s"
                                % (f["minuto"], f["texto"]), unsafe_allow_html=True)
            else:
                st.caption("todavía ninguna")
            if st.button("Detener y conservar lo transcrito"):
                progreso.cancelar = True
                st.info("Deteniendo al terminar la ventana en curso…")

    st.caption("Puedes cerrar esta pestaña: el trabajo continúa.")


def pintar():
    barra("Incorporar")
    if st.session_state.pop("materia_elegida_nueva", None):
        pass
    progreso = st.session_state.get("progreso")
    if progreso is None:
        _formulario()
    else:
        _seguimiento(progreso)
