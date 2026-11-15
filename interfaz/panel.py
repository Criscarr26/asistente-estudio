# -*- coding: utf-8 -*-
"""El panel: lo que hay que saber nada mas abrir.

El orden de la pantalla es el orden de urgencia, no el de la base de datos:
primero lo que vence, luego las materias, y al final lo que se ha indizado.
Un panel que empieza por «tienes 42 fragmentos» no le sirve a nadie el lunes
por la manana.
"""
import datetime

import streamlit as st

from asistente import almacen
from interfaz import estilo
from interfaz.inicio import barra, ir


def _dias_hasta(cuando):
    if not cuando:
        return None
    for formato in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return (datetime.datetime.strptime(cuando[:16], formato).date()
                    - datetime.date.today()).days
        except ValueError:
            continue
    return None


def _cuando(dias):
    if dias is None:
        return "sin fecha", False
    if dias < 0:
        return "vencida", True
    if dias == 0:
        return "hoy", True
    if dias == 1:
        return "mañana", True
    if dias < 7:
        return "%d días" % dias, dias <= 3
    return "%d sem" % max(1, round(dias / 7)), False


def _plazos(periodo_id):
    entregas = almacen.listar_entregas(periodo_id=periodo_id, pendientes=True)
    estilo.apartado("Próximas entregas")
    if not entregas:
        st.markdown('<div class="tarjeta"><div class="det">Nada pendiente, o el '
                    'aula virtual todavía no se ha sincronizado.</div></div>',
                    unsafe_allow_html=True)
        return

    filas = []
    for e in entregas[:6]:
        dias = _dias_hasta(e.get("vence"))
        texto, urge = _cuando(dias)
        filas.append(
            '<div class="plazo"><div class="cuando %s">%s</div>'
            '<div><div class="que">%s</div><div class="cual">%s</div></div></div>'
            % ("urge" if urge else "", texto, e["titulo"], e["asignatura"]))
    st.markdown('<div class="tarjeta">%s</div>' % "".join(filas),
                unsafe_allow_html=True)


def _materias(periodo_id):
    materias = almacen.listar_asignaturas(periodo_id=periodo_id, estado="activa")
    estilo.apartado("Materias de este periodo")
    if not materias:
        estilo.vacio("Todavía no hay ninguna materia",
                     "Sincroniza el Aula Virtual desde Conexiones y aparecerán "
                     "solas, con su docente y sus entregas. También puedes "
                     "crear una a mano.")
        a, b = st.columns([1, 4])
        if a.button("Conectar el Aula Virtual", type="primary",
                    use_container_width=True):
            ir("Conexiones")
        return

    for trio in [materias[i:i + 3] for i in range(0, len(materias), 3)]:
        for col, m in zip(st.columns(3), trio):
            with col:
                with st.container(border=False):
                    detalle = []
                    if m.get("docente"):
                        detalle.append(m["docente"])
                    detalle.append(estilo.plural(m["listas"], "fuente", "fuentes"))
                    if m["pendientes"]:
                        detalle.append(estilo.plural(m["pendientes"], "entrega "
                                                     "pendiente", "entregas pendientes"))
                    st.markdown(
                        '<div class="tarjeta">%s<div class="nom">%s</div>'
                        '<div class="det">%s</div></div>'
                        % ('<span class="cod">%s</span>' % m["codigo"]
                           if m.get("codigo") else "",
                           m["nombre"], " · ".join(detalle)),
                        unsafe_allow_html=True)
                    if st.button("Abrir", key="m%d" % m["id"],
                                 use_container_width=True):
                        ir("Materia", materia=m["id"])


def _reciente(periodo_id):
    fuentes = almacen.listar_fuentes(periodo_id=periodo_id)[:5]
    estilo.apartado("Lo último incorporado")
    if not fuentes:
        st.markdown('<div class="tarjeta"><div class="det">Nada todavía. Incorpora '
                    'una grabación o un documento del aula.</div></div>',
                    unsafe_allow_html=True)
        return
    for f in fuentes:
        a, b, c = st.columns([7, 2, 1.5])
        with a:
            st.markdown(
                '<div style="padding:7px 0"><span style="font-size:15px">%s</span> '
                '&nbsp;<b style="font-size:14px">%s</b>'
                '<div class="fuentecilla">%s · %s</div></div>'
                % (estilo.ICONOS.get(f["tipo"], "📄"), f["titulo"],
                   f.get("asignatura") or "sin materia",
                   estilo.reloj(f["duracion"]) if f["tipo"] == "clase"
                   else f["tipo"]),
                unsafe_allow_html=True)
        b.markdown('<div style="text-align:right;padding-top:11px">%s</div>'
                   % estilo.cinta(f["estado"]), unsafe_allow_html=True)
        if f["estado"] == "lista":
            if c.button("Ver", key="f%d" % f["id"], use_container_width=True):
                ir("Fuente", fuente=f["id"])


def pintar():
    barra("Panel")
    panorama = almacen.panorama()
    periodo = panorama["periodo"]
    pid = periodo["id"] if periodo else None

    izq, der = st.columns([3, 1])
    with izq:
        estilo.titulo(
            "Panel",
            "Lo que hay que entregar, las materias en curso y lo que ya puedes "
            "consultar.")
    with der:
        if st.button("＋  Incorporar", use_container_width=True, type="primary"):
            ir("Incorporar")

    a, b, c, d = st.columns(4)
    with a:
        estilo.cifra(panorama["materias"], "materias activas")
    with b:
        estilo.cifra(panorama["fuentes"], "fuentes consultables")
    with c:
        estilo.cifra("%.1f h" % panorama["horas"], "de clase transcrita")
    with d:
        estilo.cifra(panorama["fragmentos"], "pasajes indizados")

    if panorama["procesando"]:
        st.info("Hay %s en proceso ahora mismo."
                % estilo.plural(panorama["procesando"], "fuente", "fuentes"))

    izq, der = st.columns([2, 1])
    with izq:
        _materias(pid)
    with der:
        _plazos(pid)
        _reciente(pid)
