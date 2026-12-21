# -*- coding: utf-8 -*-
"""The program's entry point: header, navigation and screen dispatch.

It knows nothing about models or stores; it asks the asistente package for
everything. The only thing decided here is which screen is drawn and which
academic context is active, because all of them share that.
"""
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asistente import almacen          # noqa: E402
from interfaz import estilo            # noqa: E402

SECCIONES = ["Panel", "Materias", "Consultar", "Incorporar", "Conexiones"]

# The screens that are not in the bar hang off one that is, so
# that when they are opened the bar still points to where you are.
PADRE = {"Materia": "Materias", "Fuente": "Materias"}


def _al_cambiar_seccion():
    st.session_state["pantalla"] = st.session_state["seccion"]


def cabecera():
    """The top bar. It always says which term is being worked on.

    That piece of data is at the top and not hidden in a menu because it is what
    changes the meaning of everything else: "four courses" means different
    things in one term and in another.
    """
    estilo.poner_hoja()
    periodo = almacen.periodo_activo()
    trozo = ('<span class="periodo">%s</span>' % periodo["nombre"]) if periodo else ""
    st.markdown(
        '<div class="cab"><div class="marca">Asistente de estudio'
        '<small>Instituto Tecnológico de Las Américas</small></div>'
        '<div class="dcha">%s<span class="local"><span class="punto"></span>'
        'Todo se procesa aquí</span></div></div>' % trozo,
        unsafe_allow_html=True)


def barra(activa):
    """The navigation. It keeps its state under its own key.

    Without a key, Streamlit creates it again on every repaint with the index it
    is given and the selection is lost: you click a section and the screen does
    not change.
    """
    cabecera()
    activa = PADRE.get(activa, activa)
    destino = st.session_state.pop("forzar_seccion", None)
    if destino or "seccion" not in st.session_state:
        st.session_state["seccion"] = destino or (
            activa if activa in SECCIONES else "Panel")
    st.radio("Secciones", SECCIONES, key="seccion", horizontal=True,
             label_visibility="collapsed", on_change=_al_cambiar_seccion)


def ir(pantalla, **extra):
    """Changes screen. The bar syncs on the next repaint,
    because Streamlit does not allow touching the key of a control already drawn.
    """
    st.session_state["pantalla"] = pantalla
    st.session_state["forzar_seccion"] = PADRE.get(pantalla, pantalla)
    st.session_state.update(extra)
    # scope="app" because this is also called from inside a fragment, and
    # there a normal rerun would repaint only the fragment and would not change
    # the screen.
    st.rerun(scope="app")


def reloj(segundos):
    return estilo.reloj(segundos)


@st.cache_resource(show_spinner=False)
def _calentar():
    """Loads the vector model right on opening, in the background.

    Setting it up takes more than a minute the first time in a new process. If it
    is left for the first question, that question takes well over a minute and
    the system seems not to answer; doing it at startup, the wait falls while the
    user is still looking at the dashboard.
    """
    import threading

    from asistente.indice import codificador
    hilo = threading.Thread(target=codificador, args=(almacen.MODELOS,), daemon=True)
    hilo.start()
    return hilo


@st.cache_resource(show_spinner=False)
def _migrar_una_vez():
    """The old database is moved to the academic model on first start."""
    try:
        return almacen.migrar()
    except Exception as e:
        almacen.anotar("migracion fallida al arrancar: %s: %s"
                       % (type(e).__name__, e))
        return False


def principal():
    st.set_page_config(page_title="Asistente de estudio · ITLA",
                       page_icon="🎓", layout="wide")
    almacen.preparar()
    _migrar_una_vez()
    _calentar()

    pantalla = st.session_state.get("pantalla", "Panel")
    if pantalla == "Incorporar":
        from interfaz import incorporar
        incorporar.pintar()
    elif pantalla == "Consultar":
        from interfaz import consultar
        consultar.pintar()
    elif pantalla == "Conexiones":
        from interfaz import conexiones
        conexiones.pintar()
    elif pantalla == "Materia":
        from interfaz import materia
        materia.pintar_materia()
    elif pantalla == "Fuente":
        from interfaz import materia
        materia.pintar_fuente()
    elif pantalla == "Materias":
        from interfaz import materia
        materia.pintar_listado()
    else:
        from interfaz import panel
        panel.pintar()


if __name__ == "__main__":
    principal()
