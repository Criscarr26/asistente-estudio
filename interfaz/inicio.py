# -*- coding: utf-8 -*-
"""La entrada del programa: cabecera, navegacion y reparto de pantallas.

No sabe nada de modelos ni de almacenes; todo lo pide al paquete asistente.
Lo unico que decide aqui es que pantalla se pinta y que contexto academico
esta activo, porque eso lo comparten todas.
"""
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from asistente import almacen          # noqa: E402
from interfaz import estilo            # noqa: E402

SECCIONES = ["Panel", "Materias", "Consultar", "Incorporar", "Conexiones"]

# Las pantallas que no estan en la barra cuelgan de una que si lo esta, para
# que al abrirlas la barra siga senalando donde esta uno.
PADRE = {"Materia": "Materias", "Fuente": "Materias"}


def _al_cambiar_seccion():
    st.session_state["pantalla"] = st.session_state["seccion"]


def cabecera():
    """La barra superior. Dice siempre en que periodo se esta trabajando.

    Ese dato esta arriba y no escondido en un menu porque es el que cambia el
    significado de todo lo demas: «cuatro materias» quiere decir cosas
    distintas en un cuatrimestre y en otro.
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
    """La navegacion. Guarda su estado bajo una clave propia.

    Sin clave, Streamlit la vuelve a crear en cada repintado con el indice que
    se le pase y la seleccion se pierde: se pulsa una seccion y la pantalla no
    cambia.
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
    """Cambia de pantalla. La barra se sincroniza en el repintado siguiente,
    porque Streamlit no deja tocar la clave de un control ya dibujado."""
    st.session_state["pantalla"] = pantalla
    st.session_state["forzar_seccion"] = PADRE.get(pantalla, pantalla)
    st.session_state.update(extra)
    # scope="app" porque esto se llama tambien desde dentro de un fragmento, y
    # alli un rerun normal repintaria solo el fragmento y no cambiaria de
    # pantalla.
    st.rerun(scope="app")


def reloj(segundos):
    return estilo.reloj(segundos)


@st.cache_resource(show_spinner=False)
def _calentar():
    """Carga el modelo de vectores nada mas abrir, en segundo plano.

    Montarlo lleva mas de un minuto la primera vez en un proceso nuevo. Si se
    deja para la primera pregunta, esa pregunta tarda un minuto largo y parece
    que el sistema no responde; haciendolo al arrancar, la espera cae donde el
    usuario todavia esta mirando el panel.
    """
    import threading

    from asistente.indice import codificador
    hilo = threading.Thread(target=codificador, args=(almacen.MODELOS,), daemon=True)
    hilo.start()
    return hilo


@st.cache_resource(show_spinner=False)
def _migrar_una_vez():
    """La base vieja se sube al modelo academico al primer arranque."""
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
