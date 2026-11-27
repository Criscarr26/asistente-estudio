# -*- coding: utf-8 -*-
"""Conexiones: el Aula Virtual y Microsoft Teams.

Esta pantalla tiene que hacer algo que no es habitual: explicar por que una
de las dos conexiones funciona de una manera rara y la otra no funciona
todavia. Se hace aqui, con todas las letras, porque la alternativa es un
boton que falla sin decir por que.
"""
import html
import json

import streamlit as st
import streamlit.components.v1 as componentes

from asistente import almacen
from conectores import campus, puente, teams
from interfaz import estilo
from interfaz.inicio import barra, ir


def _resumen(nombre, estado, detalle, cuando):
    st.markdown(
        '<div class="tarjeta"><div style="display:flex;align-items:center;gap:10px">'
        '<div class="nom" style="margin:0">%s</div>%s</div>'
        '<div class="det" style="margin-top:6px">%s</div>'
        '<div class="fuentecilla" style="margin-top:4px">%s</div></div>'
        % (nombre, estilo.cinta(estado), detalle or "",
           ("Última sincronización: %s" % cuando) if cuando else ""),
        unsafe_allow_html=True)


# --- Aula Virtual ----------------------------------------------------------
def _aula():
    guardado = almacen.estado_conexion("campus")
    _resumen("Aula Virtual del ITLA", guardado.get("estado", "sin_conectar"),
             guardado.get("detalle") or "Las materias y las entregas salen de aquí.",
             guardado.get("sincronizado"))

    with st.expander("Por qué hace falta un paso manual", expanded=False):
        st.markdown(
            "El Aula Virtual (`aulavirtual.itla.edu.do`, al que se llega desde el "
            "portal) está protegida por Cloudflare con una regla que **bloquea el "
            "acceso automático**. Comprobado el 14 y el 17 de noviembre de 2026: "
            "tanto `login/token.php` como `webservice/rest/server.php` devuelven "
            "403, y lo mismo pasa con un navegador de verdad cuando lo conduce un "
            "programa, incluso con la sesión ya iniciada.\n\n"
            "Eso deja fuera la API, el scraping y la automatización del "
            "navegador. Y saltarse esa protección no es una opción: es el control "
            "que el ITLA ha puesto.\n\n"
            "Lo que sí se puede hacer es darle la vuelta a quién hace la "
            "petición. Tú ya estás dentro del aula con tu sesión; lo que falta no "
            "es acceso, es un camino para que lo que ya ves llegue hasta aquí. "
            "Eso es lo que hace el marcador: lo pulsas tú, en tu página, y usa el "
            "mismo servicio que usa Moodle para pintarse. No se guarda ninguna "
            "contraseña y no se pide nada que no puedas ver pulsando por tu "
            "cuenta.")

    try:
        puerto, ficha = puente.arrancar()
    except OSError as e:
        st.error("%s Cierra el otro asistente y vuelve a intentarlo." % e)
        return
    estilo.apartado("Cómo se hace, una sola vez")
    estilo.pasos([
        "Arrastra el botón de abajo a tu barra de favoritos del navegador. "
        "Si no la ves, pulsa Ctrl+Mayús+B.",
        "Entra en <b>campusvirtual.itla.edu.do</b> y pulsa <b>Aula Virtual</b>: te lleva a <b>aulavirtual.itla.edu.do</b>, que es donde están los cursos.",
        "Ve a <b>Mis cursos</b> y pulsa el marcador que acabas de guardar.",
        "Vuelve aquí: las materias aparecen solas."])

    # El marcador NO puede salir por st.markdown. Streamlit limpia el HTML que
    # se le pasa y le arranca el «javascript:» del href, dejando un «#». El
    # boton se veia igual de bien, se arrastraba igual de bien, y el favorito
    # que quedaba no hacia absolutamente nada. Dentro de un componente va en su
    # propio documento y llega intacto.
    enlace = puente.marcador()
    componentes.html(
        '<!doctype html><meta charset="utf-8">'
        '<style>body{margin:0;background:transparent;'
        'font-family:system-ui,"Segoe UI",sans-serif}</style>'
        '<a href="%s" draggable="true" onclick="return false" '
        'style="display:inline-block;background:linear-gradient(100deg,#0f2b5b,'
        '#1e4c8f);color:#fff;padding:11px 22px;border-radius:10px;'
        'text-decoration:none;font-weight:600;font-size:14px;'
        'box-shadow:0 4px 14px rgba(15,43,91,.22)">'
        '⬇ Traer mis materias del ITLA</a>' % html.escape(enlace, quote=True),
        height=62)
    st.markdown(
        '<div class="fuentecilla">Arrástralo, no lo pulses aquí. Vale solo '
        'mientras el asistente esté abierto: la ficha cambia en cada arranque.'
        '</div>', unsafe_allow_html=True)

    with st.expander("Si tu navegador no te deja arrastrarlo"):
        st.caption(
            "Crea el favorito a mano: clic derecho en la barra de favoritos, "
            "«Añadir página», pon el nombre que quieras y pega esto en la "
            "dirección. Pegar aquí sí funciona; escribirlo en la barra de "
            "direcciones no, porque el navegador borra el «javascript:».")
        st.code(enlace, language=None)

    # Lo que haya llegado por el puente.
    carga = puente.recoger()
    if carga:
        st.session_state["carga_aula"] = carga

    pendiente = st.session_state.get("carga_aula")
    if pendiente:
        cuantos = len(pendiente.get("cursos") or [])
        st.success("Recibidas %s del aula. Revisa y confirma."
                   % estilo.plural(cuantos, "materia", "materias"))
        a, b = st.columns([1, 3])
        if a.button("Sincronizar", type="primary", use_container_width=True):
            _sincronizar(pendiente)
        if b.button("Descartar"):
            st.session_state.pop("carga_aula", None)
            st.rerun()

    estilo.apartado("Si el marcador no consigue hablar con el asistente")
    st.caption("Algunos navegadores no dejan que una página https hable con tu "
               "propio equipo. En ese caso el marcador te descarga un archivo "
               "«aula-virtual.json»: cárgalo aquí y es exactamente lo mismo.")
    subido = st.file_uploader("Archivo del aula", type=["json"],
                              label_visibility="collapsed")
    if subido is not None and st.button("Cargar ese archivo"):
        try:
            _sincronizar(json.loads(subido.getvalue().decode("utf-8")))
        except ValueError:
            st.error("Ese archivo no es un JSON válido.")

    if st.button("Añadir una materia a mano"):
        st.session_state["materia_a_mano"] = True
    if st.session_state.get("materia_a_mano"):
        _a_mano()


def _sincronizar(carga):
    try:
        r = campus.sincronizar(carga)
    except campus.CargaInvalida as e:
        st.error("Lo recibido no tiene la forma esperada: %s" % e)
        return
    except Exception as e:
        almacen.anotar("campus: fallo al sincronizar (%s: %s)"
                       % (type(e).__name__, e))
        st.error("No se pudo sincronizar: %s" % e)
        return
    st.session_state.pop("carga_aula", None)
    partes = [estilo.plural(r["materias"], "materia", "materias"),
              estilo.plural(r["periodos"], "periodo", "periodos")]
    if r["nuevas"]:
        partes.append("%d nuevas" % r["nuevas"])
    if r["entregas"]:
        partes.append(estilo.plural(r["entregas"], "entrega", "entregas"))
    if r["concluidas"]:
        partes.append("%d pasaron a concluidas" % r["concluidas"])
    st.success("Sincronizado: %s. Periodo activo: %s."
               % (", ".join(partes), r["activo"]))
    ir("Materias")


def _a_mano():
    """El camino que no depende de nada: crear la materia uno mismo."""
    with st.form("materia_a_mano"):
        st.markdown("###### Materia nueva")
        a, b = st.columns(2)
        nombre = a.text_input("Nombre", placeholder="Proyecto Final TIA")
        codigo = b.text_input("Código", placeholder="TIA-800")
        c, d = st.columns(2)
        docente = c.text_input("Docente")
        periodos = almacen.listar_periodos()
        activo = almacen.periodo_activo()
        opciones = [p["codigo"] for p in periodos] or ["2026-C3"]
        indice = opciones.index(activo["codigo"]) if activo and activo["codigo"] in opciones else 0
        periodo = d.selectbox("Periodo", opciones, index=indice)
        if st.form_submit_button("Crear", type="primary") and nombre.strip():
            pid = almacen.crear_periodo(periodo, periodo, activo=not periodos)
            almacen.guardar_asignatura(pid, nombre.strip(),
                                       codigo=codigo.strip() or None,
                                       docente=docente.strip() or None)
            st.session_state.pop("materia_a_mano", None)
            st.success("Materia creada.")
            ir("Materias")


# --- Teams -----------------------------------------------------------------
def _teams():
    est = teams.estado()
    _resumen("Microsoft Teams", est["estado"],
             est.get("detalle") or "Para buscar lo que el docente dijo en un chat "
             "o en un canal.", est.get("sincronizado"))

    if not est["configurado"]:
        st.warning(
            "**No se puede activar todavía, y no es cosa del programa.** Leer los "
            "mensajes de un canal necesita el permiso `ChannelMessage.Read.All`, "
            "que exige el consentimiento de un administrador del ITLA, y además "
            "hay que registrar una aplicación en el inquilino "
            "`itla.edu.do`, que un estudiante no puede hacer por su cuenta.\n\n"
            "El cliente está escrito y completo, pero **no está probado contra el "
            "servicio real**, porque sin ese registro no hay forma de probarlo.")
        with st.expander("Lo que haría falta pedirle a quien administre el inquilino"):
            st.markdown(
                "1. Registrar una aplicación en Entra ID como **cliente público** "
                "(sin secreto), con redirección a `http://localhost`.\n"
                "2. Concederle estos permisos **delegados**, y ninguno más:\n"
                + "\n".join("   - `%s`%s" % (p, "  ← necesita administrador"
                                             if p in est["necesitan_admin"] else "")
                            for p in est["permisos"]) +
                "\n3. Dar el consentimiento de administrador.\n"
                "4. Pasarte el identificador de la aplicación.\n\n"
                "Inquilino comprobado: `%s`" % est["inquilino"])

        app = st.text_input("Identificador de la aplicación, cuando lo tengas",
                            placeholder="00000000-0000-0000-0000-000000000000")
        if st.button("Guardar") and app.strip():
            st.info("Define la variable de entorno `ASISTENTE_TEAMS_APP=%s` y "
                    "reinicia el asistente. No se guarda en la base a propósito: "
                    "la configuración de una aplicación no es un dato del "
                    "estudiante." % app.strip())
    else:
        a, b = st.columns([1, 3])
        if a.button("Iniciar sesión", type="primary", use_container_width=True):
            try:
                hueco = st.empty()
                quien = teams.iniciar_sesion(lambda m: hueco.info(m))
                st.success("Sesión iniciada como %s." % quien)
            except (teams.TeamsNoConfigurado, teams.TeamsSinPermiso) as e:
                st.error(str(e))
        if est["hay_sesion"] and b.button("Cerrar sesión"):
            teams.olvidar()
            st.rerun()

    estilo.apartado("Mientras tanto: cargar una conversación a mano")
    st.caption("Copia la conversación desde Teams y pégala aquí. Se indiza como "
               "«conversación entre estudiantes», nunca como material de clase, "
               "salvo que marques que la escribió el docente.")
    materias = almacen.listar_asignaturas(estado="activa")
    if not materias:
        st.caption("Primero hace falta al menos una materia.")
        return
    with st.form("pegar_chat"):
        a, b = st.columns([2, 1])
        cual = a.selectbox("Materia", materias,
                           format_func=lambda m: m["nombre"])
        titulo = b.text_input("Título", placeholder="Canal de TIA-800")
        texto = st.text_area("Conversación", height=160,
                             placeholder="Keisy  10:32\nLa profe dijo que…")
        del_docente = st.checkbox("La escribió el docente")
        if st.form_submit_button("Incorporar", type="primary") and texto.strip():
            import asistente
            try:
                asistente.incorporar_texto(
                    texto, cual["id"], titulo.strip() or "Conversación de Teams",
                    tipo="mensaje",
                    autoridad="docente" if del_docente else "estudiante")
                st.success("Incorporada. Ya se puede consultar.")
            except Exception as e:
                st.error(str(e))


def pintar():
    barra("Conexiones")
    estilo.titulo("Conexiones",
                  "De dónde saca el asistente tus materias y el contexto de lo "
                  "que preguntas.")
    izq, der = st.columns(2)
    with izq:
        _aula()
    with der:
        _teams()
