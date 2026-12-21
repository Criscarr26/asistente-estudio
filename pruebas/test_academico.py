# -*- coding: utf-8 -*-
"""The academic model: terms, courses, sources and filters.

What is protected here is above all that courses are not duplicated and that
the history is not lost, because those are the two things the requirement
asks for and the two a careless change breaks without anything going off.
"""
import random

import pytest

from asistente import almacen


def vector_cualquiera(semilla=7):
    random.seed(semilla)
    v = [random.random() for _ in range(384)]
    norma = sum(x * x for x in v) ** 0.5
    return [x / norma for x in v]


# --- terms -----------------------------------------------------------------
def test_solo_un_periodo_activo_a_la_vez(limpio):
    a = limpio.crear_periodo("2026-C2", "Mayo - Agosto 2026", activo=True)
    b = limpio.crear_periodo("2026-C3", "Septiembre - Diciembre 2026", activo=True)
    assert limpio.periodo_activo()["id"] == b
    limpio.activar_periodo(a)
    assert limpio.periodo_activo()["id"] == a
    assert sum(p["activo"] for p in limpio.listar_periodos()) == 1


def test_crear_el_mismo_periodo_dos_veces_no_lo_duplica(limpio):
    a = limpio.crear_periodo("2026-C3", "Septiembre - Diciembre 2026")
    b = limpio.crear_periodo("2026-C3", "Septiembre - Diciembre 2026")
    assert a == b and len(limpio.listar_periodos()) == 1


def test_sin_ningun_periodo_activo_se_toma_el_mas_reciente(limpio):
    limpio.crear_periodo("2025-C1", "Enero - Abril 2025", inicio="2025-01-08")
    nuevo = limpio.crear_periodo("2026-C3", "Septiembre 2026", inicio="2026-09-01")
    assert limpio.periodo_activo()["id"] == nuevo


# --- courses ---------------------------------------------------------------
def test_el_curso_del_aula_se_identifica_por_su_id_no_por_su_nombre(materia):
    pid, _ = materia
    a = almacen.guardar_asignatura(pid, "Nombre viejo", campus_id="4242",
                                   origen="campus")
    b = almacen.guardar_asignatura(pid, "Nombre nuevo", campus_id="4242",
                                   origen="campus")
    assert a == b
    assert almacen.leer_asignatura(a)["nombre"] == "Nombre nuevo"


def test_la_materia_a_mano_se_identifica_por_su_nombre(materia):
    pid, _ = materia
    a = almacen.guardar_asignatura(pid, "Cálculo III")
    b = almacen.guardar_asignatura(pid, "Cálculo III")
    assert a == b


def test_el_mismo_nombre_en_otro_periodo_es_otra_materia(limpio):
    uno = limpio.crear_periodo("2026-C2", "Mayo - Agosto 2026")
    dos = limpio.crear_periodo("2026-C3", "Septiembre - Diciembre 2026")
    assert limpio.guardar_asignatura(uno, "Seminario II") != \
           limpio.guardar_asignatura(dos, "Seminario II")


def test_lo_que_el_aula_deja_de_listar_se_concluye_pero_no_se_borra(materia):
    pid, _ = materia
    viva = almacen.guardar_asignatura(pid, "Sigue", campus_id="1", origen="campus")
    ida = almacen.guardar_asignatura(pid, "Ya no", campus_id="2", origen="campus")
    a_mano = almacen.guardar_asignatura(pid, "Creada a mano")

    almacen.concluir_ausentes(pid, vistas=["1"])

    assert almacen.leer_asignatura(viva)["estado"] == "activa"
    assert almacen.leer_asignatura(ida)["estado"] == "concluida"
    assert almacen.leer_asignatura(ida) is not None, "no se puede borrar el histórico"
    assert almacen.leer_asignatura(a_mano)["estado"] == "activa", \
        "una materia creada a mano no la toca la sincronización"


def test_actualizar_una_materia_no_borra_lo_que_no_se_pasa(materia):
    pid, mid = materia
    almacen.guardar_asignatura(pid, "Proyecto Final TIA")
    assert almacen.leer_asignatura(mid)["docente"] == "Rina María Familia"


# --- sources ---------------------------------------------------------------
def _fuente(mid, titulo, huella, **kw):
    fid = almacen.crear_fuente(titulo, mid, huella, **kw)
    almacen.marcar(fid, estado="lista")
    return fid


def test_la_huella_impide_meter_dos_veces_lo_mismo(materia):
    _, mid = materia
    _fuente(mid, "Clase 1", "huella-unica")
    assert almacen.existe_fuente("huella-unica")[1] == "Clase 1"
    with pytest.raises(Exception):
        almacen.crear_fuente("Otro título", mid, "huella-unica")


def test_borrar_una_materia_se_lleva_sus_fuentes(materia):
    pid, mid = materia
    _fuente(mid, "Clase", "h1")
    with almacen.conexion() as cx:
        cx.execute("DELETE FROM asignaturas WHERE id = ?", (mid,))
    assert almacen.listar_fuentes(asignatura_id=mid) == []


# --- filtered search -------------------------------------------------------
def test_los_filtros_del_indice_aislan_de_verdad(materia):
    pid, mid = materia
    otra = almacen.guardar_asignatura(pid, "Seminario II")

    from asistente.indice import Fragmento
    v = vector_cualquiera()
    for destino, titulo, tipo, autoridad in (
            (mid, "Clase de TIA", "clase", "oficial"),
            (mid, "Guía de TIA", "documento", "oficial"),
            (mid, "Chat de TIA", "mensaje", "estudiante"),
            (otra, "Clase de Seminario", "clase", "oficial")):
        fid = almacen.crear_fuente(titulo, destino, "h-" + titulo, tipo=tipo,
                                   autoridad=autoridad)
        almacen.guardar_analisis(
            fid, [], [Fragmento(inicio=0, fin=10, texto="texto de " + titulo)], [v])
        almacen.marcar(fid, estado="lista")

    assert len(almacen.buscar(v, cuantos=10)) == 4
    assert {p["titulo"] for p in almacen.buscar(v, cuantos=10, asignatura_id=mid)} == \
        {"Clase de TIA", "Guía de TIA", "Chat de TIA"}
    assert {p["titulo"] for p in almacen.buscar(v, cuantos=10, tipos=["documento"])} == \
        {"Guía de TIA"}
    assert {p["titulo"] for p in
            almacen.buscar(v, cuantos=10, autoridades=["estudiante"])} == \
        {"Chat de TIA"}
    assert almacen.buscar(v, cuantos=10, asignatura_id=mid,
                          tipos=["clase"], autoridades=["estudiante"]) == []
    assert almacen.buscar(v, cuantos=10, periodo="2026-C3")


def test_borrar_una_fuente_se_lleva_sus_vectores(materia):
    from asistente.indice import Fragmento
    _, mid = materia
    v = vector_cualquiera()
    fid = almacen.crear_fuente("Se va", mid, "h-se-va")
    almacen.guardar_analisis(fid, [], [Fragmento(0, 10, "algo")], [v])
    assert almacen.buscar(v, cuantos=5)
    almacen.borrar_fuente(fid)
    assert almacen.buscar(v, cuantos=5) == []


# --- connections -----------------------------------------------------------
def test_el_estado_de_una_conexion_nunca_guarda_credenciales(limpio):
    limpio.fijar_conexion("teams", "conectado", cuenta="alguien@itla.edu.do",
                          detalle="permisos: User.Read", sincronizado=True)
    guardado = limpio.estado_conexion("teams")
    assert guardado["estado"] == "conectado"
    assert guardado["sincronizado"]
    with limpio.conexion() as cx:
        columnas = [d[1] for d in cx.execute("pragma table_info(conexiones)")]
    for prohibida in ("token", "clave", "password", "secreto", "contrasena"):
        assert prohibida not in columnas


def test_una_conexion_sin_estrenar_no_falla(limpio):
    assert limpio.estado_conexion("campus")["estado"] == "sin_conectar"
