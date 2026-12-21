# -*- coding: utf-8 -*-
"""The connectors: reading the virtual classroom, syncing without duplicating, and the bridge.

Everything runs with no network and no virtual classroom. The capture
reproduces the shape Moodle's AJAX service returns, with the names as ITLA
writes them, which is the only way to have tests for this that can always
run: the real virtual classroom sits behind Cloudflare and does not let a
program query it, which is precisely why the connector works the way it does.
"""
import datetime
import json
import urllib.error
import urllib.request

import pytest

from asistente import almacen
from conectores import campus, puente, teams

AULA = "https://aulavirtual.itla.edu.do"


def marca(y, m, d):
    return int(datetime.datetime(y, m, d).timestamp())


HOY = datetime.date.today()
AHORA_INI = marca(HOY.year, HOY.month, 1)
AHORA_FIN = marca(HOY.year + (1 if HOY.month == 12 else 0),
                  1 if HOY.month == 12 else HOY.month + 1, 28)


def captura():
    return {
        "sitio": AULA, "usuario": "Cristian Carrera",
        "cursos": [
            {"id": 2589, "fullname": "TIA-800 - Proyecto Final TIA (0301)",
             "shortname": "TIA-800-0301", "startdate": AHORA_INI,
             "enddate": AHORA_FIN, "tareas": [
                 {"id": 246143, "name": "Enlace al Video Publicado",
                  "timesort": marca(2026, 11, 28), "entregada": False},
                 {"id": 246140, "name": "Reporte 5 &ndash; Sistema completo",
                  "timesort": marca(2026, 11, 20), "entregada": True}]},
            {"id": 2601, "fullname": "SEM-802 Seminario II - 0401",
             "shortname": "SEM-802", "startdate": AHORA_INI, "enddate": AHORA_FIN},
            {"id": 2301, "fullname": "BDD-700 - Bases de Datos II (0201)",
             "startdate": marca(2026, 1, 8), "enddate": marca(2026, 4, 25)},
            {"id": 2777, "fullname": "Curso sin fechas"},
            {"id": None, "fullname": "sin id"},
            {"id": 999, "fullname": ""},
            "esto no es un objeto",
        ]}


# --- interpreting ----------------------------------------------------------
@pytest.mark.parametrize("bruto,corto,esperado", [
    ("TIA-800 - Proyecto Final TIA (0301)", "TIA-800-0301",
     ("Proyecto Final TIA", "TIA-800", "0301")),
    ("SEM-802 Seminario II - 0401", "SEM-802", ("Seminario II", "SEM-802", "0401")),
    ("Curso sin fechas", "", ("Curso sin fechas", None, None)),
])
def test_el_nombre_del_curso_se_desmenuza(bruto, corto, esperado):
    assert campus.desmenuzar(bruto, corto) == esperado


@pytest.mark.parametrize("mes,codigo", [(2, "C1"), (6, "C2"), (11, "C3")])
def test_el_cuatrimestre_sale_de_la_fecha(mes, codigo):
    assert campus.periodo_de(datetime.date(2026, mes, 10))[0] == "2026-" + codigo


def test_el_ruido_se_descarta_sin_romper():
    materias = campus.interpretar(captura())
    assert len(materias) == 4
    assert all(m["campus_id"] and m["nombre"] for m in materias)


def test_las_entidades_html_se_limpian():
    materias = campus.interpretar(captura())
    tia = next(m for m in materias if m["campus_id"] == "2589")
    assert "&ndash;" not in tia["tareas"][1]["titulo"]
    assert "–" in tia["tareas"][1]["titulo"] or "-" in tia["tareas"][1]["titulo"]


# --- what ITLA's virtual classroom really sends ---------------------------
# The captures above follow Moodle's general model. ITLA's virtual classroom
# names its courses its own way and sends two events per assignment, and
# that was only seen when syncing against the real virtual classroom, on November 26.
def captura_itla():
    return {
        "sitio": AULA, "usuario": "4034",
        "cursos": [{
            "id": 2589,
            "fullname": "Proyecto Final TIA 2026-C-3 Rina Maria Familia",
            "shortname": "2026-C-3-1772-3244-TIA-800",
            "summary": ("<p><strong>Información del Curso</strong></p><ul>"
                        "<li><strong>Materia:</strong> Proyecto Final Tia</li>"
                        "<li><strong>Código:</strong> TIA-800</li>"
                        "<li><strong>Docente:</strong> Rina Maria Familia</li>"
                        "<li><strong>Período:</strong> 2026-C-3</li></ul>"),
            "startdate": AHORA_INI, "enddate": AHORA_FIN,
            "tareas": [
                {"id": 115331, "name": "Vencimiento de Enlace al Video Publicado",
                 "timesort": marca(2026, 11, 28), "entregada": False,
                 "url": AULA + "/mod/assign/view.php?id=246143"},
                {"id": 115332,
                 "name": "Enlace al Video Publicado debería ser completado",
                 "timesort": marca(2026, 11, 28), "entregada": False,
                 "url": AULA + "/mod/assign/view.php?id=246143"}]}]}


def test_el_cuatrimestre_dentro_del_nombre_no_se_queda_pegado():
    """«Proyecto Final TIA 2026-C-3 Rina Maria Familia» is a name and a teacher.

    Without separating them, the course is named with the teacher's name on the
    end, and that name ends up in every answer's citation.
    """
    nombre, codigo, _ = campus.desmenuzar(
        "Proyecto Final TIA 2026-C-3 Rina Maria Familia",
        "2026-C-3-1772-3244-TIA-800")
    assert nombre == "Proyecto Final TIA"
    assert codigo == "TIA-800"


def test_el_docente_sale_del_resumen_o_del_nombre():
    """Moodle has no field with the teacher, but ITLA writes it twice."""
    assert campus.docente_de(captura_itla()["cursos"][0]) == "Rina Maria Familia"
    assert campus.docente_de(
        {"fullname": "Seminario II 2026-C-3 Gregory Guillermo De La Rosa"}
    ) == "Gregory Guillermo De La Rosa"
    assert campus.docente_de({"fullname": "Curso suelto"}) == ""


def test_los_dos_eventos_de_una_entrega_son_una_sola_entrega():
    """The calendar sends «Vencimiento de X» and «X debería ser completado».

    They are the same activity and point to the same address. If both go in,
    the screen of upcoming deadlines shows the same assignment twice.
    """
    tia = campus.interpretar(captura_itla())[0]
    assert tia["docente"] == "Rina Maria Familia"
    assert len(tia["tareas"]) == 1
    assert tia["tareas"][0]["titulo"] == "Enlace al Video Publicado"


def test_una_carga_sin_cursos_se_rechaza():
    with pytest.raises(campus.CargaInvalida):
        campus.interpretar({"sitio": AULA})
    with pytest.raises(campus.CargaInvalida):
        campus.interpretar("ni siquiera es un objeto")


# --- syncing ---------------------------------------------------------------
def test_sincronizar_deduce_el_periodo_activo_solo(limpio):
    r = campus.sincronizar(captura())
    assert r["materias"] == 4 and r["nuevas"] == 4
    assert r["periodos"] == 2, "el cuatrimestre anterior va aparte"
    assert limpio.periodo_activo()["codigo"] == r["activo"] != "2026-C1"


def test_sincronizar_dos_veces_no_duplica_nada(limpio):
    campus.sincronizar(captura())
    antes = len(limpio.listar_asignaturas()), len(limpio.listar_entregas())
    r = campus.sincronizar(captura())
    assert r["nuevas"] == 0
    assert (len(limpio.listar_asignaturas()), len(limpio.listar_entregas())) == antes


def test_el_cuatrimestre_anterior_se_conserva_como_concluido(limpio):
    campus.sincronizar(captura())
    vieja = next(a for a in limpio.listar_asignaturas() if a["campus_id"] == "2301")
    assert vieja["estado"] == "concluida"
    assert vieja["periodo"] == "2026-C1"


def test_la_materia_que_desaparece_del_aula_no_se_borra(limpio):
    campus.sincronizar(captura())
    menos = captura()
    menos["cursos"] = [c for c in menos["cursos"]
                       if not (isinstance(c, dict) and c.get("id") == 2601)]
    campus.sincronizar(menos)
    sem = next(a for a in limpio.listar_asignaturas() if a["campus_id"] == "2601")
    assert sem["estado"] == "concluida"
    assert len(limpio.listar_asignaturas()) == 4


def test_sincronizar_deja_constancia_de_la_conexion(limpio):
    campus.sincronizar(captura())
    guardado = limpio.estado_conexion("campus")
    assert guardado["estado"] == "conectado" and guardado["sincronizado"]


# --- the bridge ------------------------------------------------------------
@pytest.fixture
def abierto():
    puerto, ficha = puente.arrancar()
    yield puerto, ficha
    puente.parar()


def pedir(puerto, ruta, cuerpo=None, origen=AULA):
    pet = urllib.request.Request("http://127.0.0.1:%d%s" % (puerto, ruta),
                                 data=cuerpo, method="POST" if cuerpo else "GET")
    if origen:
        pet.add_header("Origin", origen)
    if cuerpo:
        pet.add_header("Content-Type", "text/plain;charset=UTF-8")
    try:
        with urllib.request.urlopen(pet, timeout=5) as r:
            return r.status, r.read().decode("utf-8"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8"), dict(e.headers)


def test_el_puente_responde(abierto):
    puerto, _ = abierto
    assert pedir(puerto, "/salud")[0] == 200


def test_sin_la_ficha_no_se_acepta_nada(abierto):
    puerto, _ = abierto
    assert pedir(puerto, "/sincronizar", b'{"cursos":[]}')[0] == 403
    assert pedir(puerto, "/sincronizar?t=inventada", b'{"cursos":[]}')[0] == 403
    assert pedir(puerto, "/recolector.js?t=inventada")[0] == 403


def test_otro_origen_se_rechaza_aunque_traiga_la_ficha(abierto):
    """CORS is not enough: with a plain-text Content-Type the request is "simple",
    the browser sends it anyway and only prevents reading the response.
    """
    puerto, ficha = abierto
    codigo, _, cab = pedir(puerto, "/sincronizar?t=" + ficha, b'{"cursos":[]}',
                           origen="https://sitio-cualquiera.example")
    assert codigo == 403
    assert "Access-Control-Allow-Origin" not in cab


def test_con_la_ficha_buena_entra_y_el_buzon_lo_entrega(abierto):
    puerto, ficha = abierto
    codigo, cuerpo, cab = pedir(puerto, "/sincronizar?t=" + ficha,
                                json.dumps(captura()).encode("utf-8"))
    assert codigo == 200 and json.loads(cuerpo)["recibido"] == 7
    assert cab.get("Access-Control-Allow-Origin") == AULA
    assert len(puente.recoger()["cursos"]) == 7
    assert puente.recoger() is None, "el buzón se vacía al recogerlo"


def test_un_cuerpo_que_no_es_json_se_rechaza(abierto):
    puerto, ficha = abierto
    assert pedir(puerto, "/sincronizar?t=" + ficha, b"esto no es json")[0] == 400


def test_el_marcador_sale_entero_y_en_una_linea(abierto):
    marcador = puente.marcador()
    assert marcador.startswith("javascript:") and len(marcador) > 1500
    assert "__PUERTO__" not in marcador and "__FICHA__" not in marcador
    assert "\n" not in marcador and "%0A" not in marcador


# --- Teams -----------------------------------------------------------------
def test_sin_aplicacion_registrada_lo_dice_claro():
    est = teams.estado()
    assert est["configurado"] is False
    assert est["inquilino"] == "9156d3bf-d39d-42cb-abf6-b7deca4a0892"
    assert "ChannelMessage.Read.All" in est["necesitan_admin"]
    with pytest.raises(teams.TeamsNoConfigurado):
        teams.iniciar_sesion(lambda m: None)


def test_los_permisos_que_se_piden_son_los_minimos():
    """Asking for more than is used is asking too much, and in an education
    tenant it is also the fastest way to get it turned down.
    """
    assert set(teams.PERMISOS) == {"User.Read", "Team.ReadBasic.All",
                                   "Channel.ReadBasic.All",
                                   "ChannelMessage.Read.All", "Chat.Read"}
    assert not any("Write" in p or "ReadWrite" in p for p in teams.PERMISOS)


def test_lee_una_conversacion_pegada():
    chat = ("Keisy  10:32\nLa profe dijo que se entrega el viernes.\n"
            "Cristian  10:35\nYo tengo apuntado el miércoles.\n")
    leidos = teams.leer_exportacion(chat)
    assert len(leidos) == 2
    assert leidos[0]["autor"] == "Keisy" and "viernes" in leidos[0]["texto"]


def test_no_inventa_mensajes_donde_no_los_hay():
    assert teams.leer_exportacion("") == []
    assert teams.leer_exportacion("un texto suelto sin cabeceras") == []
    assert teams.leer_exportacion("{no es json valido") == []


def test_lee_el_json_de_graph_ya_limpio():
    crudo = ('{"value":[{"id":"1","body":{"content":"<p>Hola &amp; adi&oacute;s</p>"},'
             '"from":{"user":{"displayName":"Rina"}},'
             '"createdDateTime":"2026-11-07T14:00:00Z"}]}')
    m = teams.leer_exportacion(crudo)
    assert len(m) == 1 and m[0]["texto"] == "Hola & adiós" and m[0]["autor"] == "Rina"


def test_un_chat_nunca_vale_como_material_oficial(materia):
    _, mid = materia
    mensajes = [{"autor": "Rina", "fecha": "2026-11-07", "texto": "Entreguen el 20"}]
    assert teams.a_fuente(mid, "Canal", mensajes,
                          docentes=["Rina"])["autoridad"] == "docente"
    assert teams.a_fuente(mid, "Canal", mensajes,
                          docentes=["Otra"])["autoridad"] == "estudiante"
    assert all(teams.a_fuente(mid, "C", mensajes, docentes=d)["autoridad"] != "oficial"
               for d in ([], ["Rina"]))
