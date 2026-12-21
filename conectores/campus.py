# -*- coding: utf-8 -*-
"""ITLA virtual classroom: sync the student's courses.

Where the virtual classroom is, and why there is no HTTP client
---------------------------------------------------------------
There are two sites and they are easy to mix up. campusvirtual.itla.edu.do is
the student PORTAL: profile, requests, course selection, wallet. The Moodle
with the courses is at aulavirtual.itla.edu.do, which you reach by clicking
"Aula Virtual" inside the portal. This connector talks to the second one.

Both sit behind Cloudflare with a rule that blocks automated access. Checked
on 11/14 and 11/17/2026 against both: any request that does not come from a
browser session opened by a person gets a 403 and the "Sorry, you have been
blocked" page. That applies to the pages and to Moodle's two web service
entry points alike:

    login/token.php              -> 403 (Cloudflare challenge)
    webservice/rest/server.php   -> 403 (Cloudflare challenge)

It also applies to a real browser when a tool drives it: the test was done
with the student's real session already signed in and the block came out the
same. So there is no usable public API, no scraping and no browser
automation. Getting around that protection is not an option: it is precisely
the control ITLA has put in place, and going around it would be abusing the
platform.

So how is it solved
-------------------
By turning around who makes the request. The student is already inside the
virtual classroom with their own session; what is missing is not access but a
path for what they already see to reach the assistant. That is done by a
collector the student runs themselves, with one click, inside the page they
already have open:

Checked against the real virtual classroom on 11/17/2026: the collector
returns the enrolled courses with their id, name and dates, and the upcoming
deadlines. The steps are:

  1. The assistant starts a bridge on 127.0.0.1 (see puente.py).
  2. The student drags a bookmark to their bookmarks bar, only once.
  3. While in the virtual classroom, they click the bookmark. The collector
     uses Moodle's own AJAX service, with the session and the sesskey the
     page already has, and sends the result to the bridge.

There is no credential to store, no control is bypassed and nothing is asked
of the server that the student could not ask for by clicking through the
interface. If the bridge receives nothing (because of the browser's network
policy), the collector offers to download a file that is loaded by hand: that
is the fallback path that always works.

What this module does is the second half: take what was collected, work out
each course's academic term and store it without duplicating.
"""
import datetime
import html
import re

from asistente import almacen

SITIO = "https://aulavirtual.itla.edu.do"


class CargaInvalida(Exception):
    """What reached the bridge does not have the shape the collector produces."""


# --- terms -----------------------------------------------------------------
# ITLA splits the year into three terms. Moodle does not say which one a
# course belongs to, but it does give its start date, and that is enough to group
# the courses of the same term without asking the student for anything.
CUATRIMESTRES = ((1, 4, "C1", "Enero - Abril"),
                 (5, 8, "C2", "Mayo - Agosto"),
                 (9, 12, "C3", "Septiembre - Diciembre"))


def periodo_de(fecha):
    """Returns (code, name) of the term a date falls in."""
    if not fecha:
        fecha = datetime.date.today()
    for desde, hasta, sufijo, meses in CUATRIMESTRES:
        if desde <= fecha.month <= hasta:
            return ("%d-%s" % (fecha.year, sufijo),
                    "%s %d" % (meses, fecha.year))
    return ("%d-C3" % fecha.year, "Septiembre - Diciembre %d" % fecha.year)


def _fecha(marca):
    """Moodle dates come in seconds since 1970. Zero means "no date"."""
    try:
        marca = int(marca or 0)
    except (TypeError, ValueError):
        return None
    if marca <= 0:
        return None
    try:
        return datetime.datetime.fromtimestamp(marca)
    except (OverflowError, OSError, ValueError):
        return None


def _texto(valor):
    """Moodle returns names with entities and sometimes with tags inside.

    It is unescaped with html.unescape and not by hand: by hand one is always
    missed, and an "&ndash;" that survives ends up in an answer's citation. It is
    run twice because Moodle double-escapes some titles.
    """
    if valor is None:
        return ""
    texto = html.unescape(html.unescape(str(valor)))
    texto = re.sub(r"<[^>]+>", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# An ITLA course name usually carries the code and the section inside:
# «TIA-800 - Proyecto Final TIA (0301)»
# «SEM-802 Seminario II - 0401»
CODIGO = re.compile(r"\b([A-Z]{2,4})[\s-]?(\d{3,4})\b")
SECCION = re.compile(r"[(\[]?\b(\d{4})\b[)\]]?\s*$")

# ITLA also has its own naming style: «<Course> <term>
# <Teacher>», as in «Proyecto Final TIA 2026-C-3 Rina Maria Familia». The
# term in the middle is the separator. Without removing it, the course would be named
# with the teacher's name stuck on the end, and that name travels all the way to the citations.
PERIODO_EN_NOMBRE = re.compile(r"\s+(\d{4})-C-?(\d)\b\s*")
DOCENTE_EN_RESUMEN = re.compile(r"Docente:\s*</strong>\s*([^<]+)", re.I)

# Moodle does not send an assignment: it sends its calendar events, and one
# assignment produces two, «Vencimiento de X» and «X deberia ser completado». They are
# the same row of the same activity and point to the same address, so
# the screen would show the same thing twice. One is kept, without the decoration.
ADORNO_EVENTO = (re.compile(r"^\s*vencimiento de\s+", re.I),
                 re.compile(r"^\s*se cierra\s+", re.I),
                 re.compile(r"\s+deber[ií]a ser completad[oa]\s*$", re.I))


def _titulo_entrega(texto):
    """The activity's name, without the calendar event wrapping."""
    limpio = texto
    for patron in ADORNO_EVENTO:
        limpio = patron.sub("", limpio)
    return limpio.strip() or texto


def docente_de(curso):
    """The teacher, which Moodle does not give in a field of its own but does give twice.

    First in the course summary, which ITLA fills in with a profile card, and if
    not, after the term in the long name. Without this the courses that come in
    through the virtual classroom are left with no teacher, and the screen shows
    them bare.
    """
    m = DOCENTE_EN_RESUMEN.search(str(curso.get("summary") or ""))
    if m:
        return _texto(m.group(1))
    largo = _texto(curso.get("fullname") or "")
    m = PERIODO_EN_NOMBRE.search(largo)
    return _texto(largo[m.end():]) if m else ""


def desmenuzar(nombre, nombre_corto=""):
    """Gets the code, the section and a clean name from the course title."""
    crudo = _texto(nombre)
    corte = PERIODO_EN_NOMBRE.search(crudo)
    if corte:
        crudo = crudo[:corte.start()].strip()
    codigo = None
    for candidato in (nombre_corto or "", crudo):
        m = CODIGO.search(_texto(candidato))
        if m:
            codigo = "%s-%s" % (m.group(1), m.group(2))
            break

    limpio = crudo
    seccion = None
    m = SECCION.search(limpio)
    if m:
        seccion = m.group(1)
        limpio = limpio[:m.start()].strip(" -()[]")
    if codigo:
        limpio = re.sub(r"^\s*%s\b[\s:-]*" % re.escape(codigo.replace("-", "")),
                        "", limpio)
        limpio = re.sub(r"^\s*%s\b[\s:-]*" % re.escape(codigo), "", limpio)
        limpio = re.sub(r"^\s*%s\s+%s\b[\s:-]*"
                        % (re.escape(codigo.split("-")[0]),
                           re.escape(codigo.split("-")[1])), "", limpio)
    limpio = limpio.strip(" -:·")
    return limpio or crudo, codigo, seccion


# --- interpreting what was collected --------------------------------------
def interpretar(carga):
    """Normalizes what the collector sent. Does not touch the database.

    It is kept apart from "sincronizar" on purpose: that way it can be tested
    with a saved capture, with no virtual classroom and no network, which is the
    only way to have tests for this that always run.
    """
    if not isinstance(carga, dict):
        raise CargaInvalida("lo recibido no es un objeto")
    cursos = carga.get("cursos")
    if not isinstance(cursos, list):
        raise CargaInvalida("no trae la lista de cursos")

    salida = []
    for c in cursos:
        if not isinstance(c, dict):
            continue
        campus_id = c.get("id")
        bruto = c.get("fullname") or c.get("nombre") or ""
        if campus_id in (None, "") or not _texto(bruto):
            continue

        nombre, codigo, seccion = desmenuzar(bruto, c.get("shortname") or "")
        inicio = _fecha(c.get("startdate"))
        fin = _fecha(c.get("enddate"))
        codigo_periodo, nombre_periodo = periodo_de(inicio.date() if inicio else None)

        tareas, ya_vistas = [], set()
        for t in (c.get("tareas") or []):
            if not isinstance(t, dict) or not _texto(t.get("name") or t.get("titulo")):
                continue
            titulo = _titulo_entrega(_texto(t.get("name") or t.get("titulo")))
            donde = t.get("url") or t.get("viewurl")
            clave = donde or titulo.lower()
            if clave in ya_vistas:
                continue
            ya_vistas.add(clave)
            vence = _fecha(t.get("timesort") or t.get("vence"))
            tareas.append({
                "campus_id": str(t.get("id") or "") or None,
                "titulo": titulo,
                "vence": vence.strftime("%Y-%m-%d %H:%M") if vence else None,
                "estado": "entregada" if t.get("entregada") else "pendiente",
                "url": donde,
            })

        salida.append({
            "campus_id": str(campus_id),
            "nombre": nombre,
            "codigo": codigo,
            "seccion": seccion,
            "docente": _texto(c.get("docente") or "") or docente_de(c),
            "url": c.get("viewurl") or ("%s/course/view.php?id=%s" % (SITIO, campus_id)),
            "inicio": inicio,
            "fin": fin,
            "periodo": codigo_periodo,
            "periodo_nombre": nombre_periodo,
            "oculto": bool(c.get("hidden")),
            "tareas": tareas,
        })
    return salida


def _cual_esta_activo(materias):
    """The active term is the one that contains today; if none, the last one that started.

    This is what fulfills "automatically recognize the active term": nothing has
    to be configured, it comes from the dates the virtual classroom itself
    publishes.
    """
    hoy = datetime.date.today()
    for m in materias:
        if m["inicio"] and m["fin"] and m["inicio"].date() <= hoy <= m["fin"].date():
            return m["periodo"]
    vigente, mejor = None, None
    for m in materias:
        if not m["inicio"]:
            continue
        if mejor is None or m["inicio"] > mejor:
            mejor, vigente = m["inicio"], m["periodo"]
    if vigente:
        return vigente
    return periodo_de(hoy)[0]


def sincronizar(carga):
    """Stores what was collected. Returns the summary of what happened.

    It is idempotent: running it twice in a row leaves exactly the same courses,
    because each one's identity is its course id in the virtual classroom.
    """
    materias = interpretar(carga)
    if not materias:
        return {"materias": 0, "nuevas": 0, "periodos": 0, "entregas": 0,
                "concluidas": 0, "activo": None}

    activo = _cual_esta_activo(materias)

    periodos = {}
    for m in materias:
        if m["periodo"] not in periodos:
            periodos[m["periodo"]] = almacen.crear_periodo(
                m["periodo"], m["periodo_nombre"],
                inicio=m["inicio"].strftime("%Y-%m-%d") if m["inicio"] else None,
                fin=m["fin"].strftime("%Y-%m-%d") if m["fin"] else None,
                activo=(m["periodo"] == activo))

    antes = {a["id"] for a in almacen.listar_asignaturas()}
    entregas = 0
    vistas_por_periodo = {}
    for m in materias:
        pid = periodos[m["periodo"]]
        aid = almacen.guardar_asignatura(
            pid, m["nombre"], codigo=m["codigo"], docente=m["docente"] or None,
            seccion=m["seccion"], origen="campus", campus_id=m["campus_id"],
            url=m["url"], estado="activa" if m["periodo"] == activo else "concluida")
        vistas_por_periodo.setdefault(pid, []).append(m["campus_id"])
        if m["tareas"]:
            almacen.guardar_entregas(aid, m["tareas"])
            entregas += len(m["tareas"])

    # Whatever the virtual classroom no longer lists in a term we do sync becomes
    # «concluida» (finished). It is not deleted: the history is kept.
    concluidas = 0
    for pid, vistas in vistas_por_periodo.items():
        activas = [a for a in almacen.listar_asignaturas(periodo_id=pid,
                                                         estado="activa")]
        almacen.concluir_ausentes(pid, vistas)
        concluidas += sum(
            1 for a in activas
            if almacen.leer_asignatura(a["id"])["estado"] == "concluida")

    despues = almacen.listar_asignaturas()
    resumen = {
        "materias": len(materias),
        "nuevas": len({a["id"] for a in despues} - antes),
        "periodos": len(periodos),
        "entregas": entregas,
        "concluidas": concluidas,
        "activo": activo,
    }
    almacen.fijar_conexion(
        "campus", "conectado", cuenta=_texto(carga.get("usuario") or "") or None,
        # The plural by hand: «1 periodos» is a typo, and this sentence is the
        # first thing read on the Connections screen. The helper that does
        # this lives in interfaz/, and conectores/ does not import from interfaz/.
        detalle="%d %s en %d %s" % (
            resumen["materias"],
            "materia" if resumen["materias"] == 1 else "materias",
            resumen["periodos"],
            "periodo" if resumen["periodos"] == 1 else "periodos"),
        sincronizado=True)
    almacen.anotar("campus: sincronizadas %d materias, %d entregas, periodo activo %s"
                   % (resumen["materias"], entregas, activo))
    return resumen
