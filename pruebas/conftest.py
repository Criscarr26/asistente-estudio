# -*- coding: utf-8 -*-
"""Shared test setup.

What matters here is the order: almacen.py decides where the data lives when
it is imported, so the variable has to be set before any test imports it.
conftest.py runs before the test modules, which is exactly what is needed.

The models are not moved to the temporary folder: they weigh more than half a
gigabyte and downloading them again for every test would be absurd. The ones
already installed are reused, which is what ASISTENTE_MODELOS exists for.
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
# So a test does not inherit a Teams application configured on the machine.
os.environ.pop("ASISTENTE_TEAMS_APP", None)

import pytest  # noqa: E402

from asistente import almacen  # noqa: E402


@pytest.fixture
def limpio():
    """An empty database for each test that asks for one."""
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
    """An active term with a course inside, which is the minimum that is useful."""
    pid = limpio.crear_periodo("2026-C3", "Septiembre - Diciembre 2026", activo=True)
    return pid, limpio.guardar_asignatura(pid, "Proyecto Final TIA",
                                          codigo="TIA-800",
                                          docente="Rina María Familia")
