# -*- coding: utf-8 -*-
"""Las materias: el listado, el espacio de cada una y una fuente abierta.

Las tres estan en el mismo modulo porque son el mismo recorrido: de todas las
materias, a una, a lo que hay dentro de ella. Separarlas en tres archivos
obligaria a repetir la navegacion de vuelta en los tres.
"""
import json
import os

import streamlit as st

from asistente import almacen
from interfaz import estilo
from interfaz.inicio import barra, ir


def _reloj(s):
    s = int(s or 0)
    return "%02d:%02d" % (s // 60, s % 60)


# --- listado de materias ---------------------------------------------------
def pintar_listado():
    barra("Materias")
    periodos = almacen.listar_periodos()
    activo = almacen.periodo_activo()

    izq, der = st.columns([3, 1])
    with izq:
        estilo.titulo("Materias",
                      "Todo lo que has cursado, cuatrimestre a cuatrimestre. Lo "
                      "anterior se conserva: se distingue, no se borra.")
    with der:
        if st.button("Sincronizar el aula", use_container_width=True):
            ir("Conexiones")

    if not periodos:
        estilo.vacio("Aún no hay ningún periodo",
                     "Sincroniza el Aula Virtual y los cuatrimestres se crearán "
                     "solos a partir de las fechas de cada curso.")
        return

    codigos = [p["codigo"] for p in periodos]
    inicial = codigos.index(activo["codigo"]) if activo and activo["codigo"] in codigos else 0
    elegido = st.selectbox(
        "Periodo", codigos, index=inicial,
        format_func=lambda c: next(
            "%s  ·  %s" % (p["nombre"], estilo.plural(p["materias"], "materia",
                                                      "materias"))
            for p in periodos if p["codigo"] == c))
    periodo = next(p for p in periodos if p["codigo"] == elegido)

    if activo and periodo["codigo"] != activo["codigo"]:
        st.caption("Estás viendo un periodo que no es el activo. Lo que se "
                   "consulte de aquí puede estar desfasado.")

    materias = almacen.listar_asignaturas(periodo_id=periodo["id"])
    if not materias:
        estilo.vacio("Ese periodo no tiene materias", "Prueba con otro.")
        return

    for trio in [materias[i:i + 3] for i in range(0, len(materias), 3)]:
        for col, m in zip(st.columns(3), trio):
            with col:
                detalle = []
                if m.get("docente"):
                    detalle.append(m["docente"])
                if m.get("seccion"):
                    detalle.append("sección %s" % m["seccion"])
                detalle.append(estilo.plural(m["listas"], "fuente", "fuentes"))
                st.markdown(
                    '<div class="tarjeta">%s<div class="nom">%s</div>'
                    '<div class="det">%s</div>'
                    '<div style="margin-top:9px">%s</div></div>'
                    % ('<span class="cod">%s</span>' % m["codigo"]
                       if m.get("codigo") else "",
                       m["nombre"], " · ".join(detalle), estilo.cinta(m["estado"])),
                    unsafe_allow_html=True)
                if st.button("Abrir", key="lm%d" % m["id"], use_container_width=True):
                    ir("Materia", materia=m["id"])


# --- una materia -----------------------------------------------------------
def pintar_materia():
    barra("Materia")
    mid = st.session_state.get("materia")
    m = almacen.leer_asignatura(mid) if mid else None
    if not m:
        st.warning("No encuentro esa materia.")
        if st.button("Volver"):
            ir("Materias")
        return

    izq, der = st.columns([3, 1])
    with izq:
        detalle = [m["periodo_nombre"]]
        if m.get("docente"):
            detalle.append("imparte %s" % m["docente"])
        if m.get("seccion"):
            detalle.append("sección %s" % m["seccion"])
        estilo.titulo(("%s · %s" % (m["codigo"], m["nombre"])) if m.get("codigo")
                      else m["nombre"], " · ".join(detalle))
    with der:
        if st.button("Preguntar sobre esta materia", type="primary",
                     use_container_width=True):
            ir("Consultar", alcance_materia=mid)
        if st.button("Volver a materias", use_container_width=True):
            ir("Materias")

    if m["estado"] == "concluida":
        st.caption("Materia concluida. Se conserva para poder consultarla, pero "
                   "las respuestas la ponen por detrás de lo del periodo activo.")

    fuentes = almacen.listar_fuentes(asignatura_id=mid)
    entregas = almacen.listar_entregas(asignatura_id=mid)

    izq, der = st.columns([2, 1])
    with izq:
        estilo.apartado("Material (%d)" % len(fuentes))
        if not fuentes:
            estilo.vacio("Esta materia todavía no tiene material",
                         "Incorpora una grabación de clase o un documento del "
                         "aula y podrás preguntar sobre ellos.")
            if st.button("Incorporar material", type="primary"):
                ir("Incorporar", materia_elegida=mid)
        for f in fuentes:
            a, b, c = st.columns([7, 2, 1.5])
            with a:
                extra = (estilo.reloj(f["duracion"]) if f["tipo"] == "clase"
                         else f["tipo"])
                if f.get("fecha"):
                    extra += " · %s" % f["fecha"][:10]
                if f.get("autoridad") == "estudiante":
                    extra += " · conversación, no material de clase"
                st.markdown(
                    '<div style="padding:7px 0"><span style="font-size:15px">%s</span>'
                    ' &nbsp;<b style="font-size:14px">%s</b>'
                    '<div class="fuentecilla">%s</div></div>'
                    % (estilo.ICONOS.get(f["tipo"], "📄"), f["titulo"], extra),
                    unsafe_allow_html=True)
            b.markdown('<div style="text-align:right;padding-top:11px">%s</div>'
                       % estilo.cinta(f["estado"]), unsafe_allow_html=True)
            if f["estado"] == "lista":
                if c.button("Abrir", key="mf%d" % f["id"], use_container_width=True):
                    ir("Fuente", fuente=f["id"])

    with der:
        estilo.apartado("Entregas (%d)" % len(entregas))
        if not entregas:
            st.markdown('<div class="tarjeta"><div class="det">Sin entregas '
                        'registradas. Aparecen al sincronizar el aula.</div></div>',
                        unsafe_allow_html=True)
        else:
            filas = []
            for e in entregas:
                filas.append(
                    '<div class="plazo"><div class="cuando">%s</div>'
                    '<div><div class="que">%s</div><div class="cual">%s</div>'
                    '</div></div>'
                    % ((e["vence"] or "sin fecha")[:10], e["titulo"],
                       e.get("estado") or "pendiente"))
            st.markdown('<div class="tarjeta">%s</div>' % "".join(filas),
                        unsafe_allow_html=True)

        if m.get("url"):
            estilo.apartado("En el aula")
            st.markdown("[Abrir esta materia en Campus Virtual](%s)" % m["url"])


# --- una fuente abierta ----------------------------------------------------
def pintar_fuente():
    barra("Fuente")
    fid = st.session_state.get("fuente")
    fuente, segmentos = almacen.leer_fuente(fid) if fid else (None, [])
    if not fuente:
        st.warning("No encuentro esa fuente.")
        if st.button("Volver"):
            ir("Materias")
        return

    es_clase = fuente["tipo"] == "clase"
    izq, der = st.columns([3, 1])
    with izq:
        voces = ("voces sin separar" if not fuente["hablantes"] else
                 estilo.plural(fuente["hablantes"], "hablante", "hablantes"))
        detalle = [fuente.get("asignatura") or "sin materia",
                   estilo.ICONOS.get(fuente["tipo"], "") + " " + fuente["tipo"]]
        if es_clase:
            detalle += [estilo.reloj(fuente["duracion"]), voces]
        if fuente.get("fecha"):
            detalle.append(fuente["fecha"][:10])
        estilo.titulo(fuente["titulo"], " · ".join(detalle))
    with der:
        if fuente.get("asignatura_id"):
            if st.button("Volver a la materia", use_container_width=True):
                ir("Materia", materia=fuente["asignatura_id"])

    if fuente.get("autoridad") == "estudiante":
        st.markdown('<div class="aviso-chat">Esto es una conversación entre '
                    'estudiantes, no material de clase. El asistente la usa, pero '
                    'por detrás de lo que diga el docente.</div>',
                    unsafe_allow_html=True)

    temas = json.loads(fuente["temas"] or "[]")
    if es_clase:
        _clase(fuente, segmentos, temas)
    else:
        _documento(fuente, temas)

    st.divider()
    a, b = st.columns([1, 3])
    if a.button("Preguntar sobre esto"):
        ir("Consultar", alcance_fuente=fid)
    if segmentos:
        cuerpo = "\n".join("[%s]  %s: %s" % (_reloj(s["inicio"]),
                                             s["hablante"] or "?", s["texto"])
                           for s in segmentos)
        b.download_button("Descargar transcripción", cuerpo,
                          file_name="%s - transcripcion.txt" % fuente["titulo"],
                          mime="text/plain")


def _clase(fuente, segmentos, temas):
    video, texto = st.columns([2, 3])
    with video:
        ruta = os.path.join(almacen.GRABACIONES, fuente["archivo"] or "")
        arranque = int(st.session_state.get("minuto", 0) or 0)
        if os.path.isfile(ruta):
            st.video(ruta, start_time=arranque)
        else:
            st.info("La grabación ya no está en la carpeta de datos; queda la "
                    "transcripción.")
        if temas:
            with st.container(border=True):
                st.markdown("###### Temas de la clase")
                for t in temas:
                    a, b = st.columns([1, 4])
                    if a.button(_reloj(t["inicio"]), key="t%d" % t["inicio"],
                                use_container_width=True):
                        st.session_state["minuto"] = t["inicio"]
                        st.rerun()
                    b.markdown("<div style='padding-top:6px'>%s</div>" % t["asunto"],
                               unsafe_allow_html=True)

    with texto:
        busca = st.text_input("Buscar dentro…", label_visibility="collapsed",
                              placeholder="Buscar dentro de esta clase…")
        mostrados = [s for s in segmentos
                     if not busca or busca.lower() in s["texto"].lower()]
        if busca:
            st.caption("%d de %d intervenciones" % (len(mostrados), len(segmentos)))

        with st.container(height=520 if temas else 620, border=False):
            for s in mostrados:
                quien = s["hablante"]
                resaltado = busca and busca.lower() in s["texto"].lower()
                # Sin separacion fiable de voces no se pinta ninguna etiqueta:
                # un nombre equivocado se lee como un hecho.
                rotulo = ("<div style='font-size:11.5px;font-weight:650;"
                          "color:#1e4c8f;text-transform:uppercase;"
                          "letter-spacing:.5px'>%s</div>" % quien) if quien else ""
                st.markdown(
                    "<div style='display:flex;gap:12px;padding:8px 10px;"
                    "background:%s;border-radius:8px;margin-bottom:2px'>"
                    "<span class='minuto'>%s</span><div>%s"
                    "<div style='font-size:14.5px;line-height:1.6'>%s</div>"
                    "</div></div>"
                    % ("#eef3f9" if resaltado else "transparent",
                       _reloj(s["inicio"]), rotulo, s["texto"]),
                    unsafe_allow_html=True)


def _documento(fuente, temas):
    """Un documento no tiene video ni intervenciones: se muestra su contenido
    indizado tal como se recupera, para que se vea exactamente que se cita."""
    with almacen.conexion() as cx:
        trozos = [dict(f) for f in cx.execute(
            "SELECT inicio, texto FROM fragmentos WHERE fuente_id = ? "
            "ORDER BY inicio, id", (fuente["id"],))]

    unidad = fuente.get("unidad") or "parrafo"
    etiqueta = {"pagina": "p.", "diapositiva": "lámina", "apartado": "apartado",
                "parrafo": "párrafo", "fecha": ""}.get(unidad, "")

    busca = st.text_input("Buscar dentro…", label_visibility="collapsed",
                          placeholder="Buscar dentro de este documento…")
    mostrados = [t for t in trozos
                 if not busca or busca.lower() in t["texto"].lower()]
    st.caption("%s indizados%s"
               % (estilo.plural(len(trozos), "pasaje", "pasajes"),
                  ", %d coinciden" % len(mostrados) if busca else ""))

    with st.container(height=560, border=False):
        for t in mostrados:
            st.markdown(
                "<div style='display:flex;gap:12px;padding:9px 10px;"
                "background:%s;border-radius:8px;margin-bottom:3px'>"
                "<span class='minuto'>%s&nbsp;%d</span>"
                "<div style='font-size:14.5px;line-height:1.65'>%s</div></div>"
                % ("#eef3f9" if busca else "transparent", etiqueta,
                   int(t["inicio"]), t["texto"]),
                unsafe_allow_html=True)
