# -*- coding: utf-8 -*-
"""Preparativos comunes de las pruebas.

Lo importante aqui es el orden: almacen.py decide donde viven los datos al
importarse, de modo que la variable tiene que estar puesta antes de que
cualquier prueba lo importe. conftest.py se ejecuta antes que los modulos de
prueba, que es justo lo que hace falta.

Los modelos no se apartan a la carpeta temporal: pesan mas de medio giga y
volver a descargarlos en cada prueba seria absurdo. Se reutilizan los que ya
estan instalados, que es para lo que existe ASISTENTE_MODELOS.
"""
import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

_CASA = tempfile.mkdtemp(prefix="asistente-pruebas-")
os.environ["ASISTENTE_DATOS"] = _CASA
os.environ.setdefault(
    "ASISTENTE_MODELOS",
    os.path.join(os.environ.get("LOCALAPPDATA", _CASA), "asistente-estudio",
                 "modelos"))
# Que una prueba no herede una aplicacion de Teams configurada en la maquina.
os.environ.pop("ASISTENTE_TEAMS_APP", None)

import pytest  # noqa: E402

from asistente import almacen  # noqa: E402


@pytest.fixture
def limpio():
    """Una base vacia para cada prueba que la pida."""
    with almacen.conexion() as cx:
        for tabla in ("fragmentos", "segmentos", "fuentes", "entregas",
                      "asignaturas", "periodos", "conexiones"):
            cx.execute("DELETE FROM %s" % tabla)
    try:
        col = almacen.coleccion()
        if col.count():
            col.delete(ids=col.get()["ids"])
    except Exception:
        pass
    return almacen


@pytest.fixture
def materia(limpio):
    """Un periodo activo con una materia dentro, que es lo minimo util."""
    pid = limpio.crear_periodo("2026-C3", "Septiembre - Diciembre 2026", activo=True)
    return pid, limpio.guardar_asignatura(pid, "Proyecto Final TIA",
                                          codigo="TIA-800",
                                          docente="Rina María Familia")
