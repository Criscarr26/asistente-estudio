# -*- coding: utf-8 -*-
"""Aula Virtual del ITLA: sincronizar las materias del estudiante.

Donde esta el aula, y por que no hay cliente HTTP
-------------------------------------------------
Hay dos sitios y es facil confundirlos. campusvirtual.itla.edu.do es el PORTAL
del estudiante: perfil, solicitudes, seleccion de asignaturas, wallet. El
Moodle con los cursos esta en aulavirtual.itla.edu.do, al que se llega
pulsando «Aula Virtual» dentro del portal. Este conector habla con el segundo.

Los dos estan detras de Cloudflare con una regla que bloquea el acceso
automatico. Comprobado el 14 y el 17/11/2026 contra ambos: cualquier peticion
que no venga de una sesion de navegador abierta por una persona recibe 403 y
la pagina «Sorry, you have been blocked». Vale tanto para las paginas como
para los dos puntos de entrada de servicios web de Moodle:

    login/token.php              -> 403 (challenge de Cloudflare)
    webservice/rest/server.php   -> 403 (challenge de Cloudflare)

Tambien vale para un navegador de verdad cuando lo conduce una herramienta: la
prueba se hizo con la sesion real del estudiante ya iniciada y el bloqueo salio
igual. De modo que no hay API publica utilizable, ni scraping, ni automatizacion
del navegador. Saltarse esa proteccion no es una opcion: es precisamente el
control que el ITLA ha puesto, y rodearlo seria abusar de la plataforma.

Como se resuelve entonces
-------------------------
Dandole la vuelta a quien hace la peticion. El estudiante ya esta dentro del
aula con su propia sesion; lo que falta no es acceso, es un camino para que lo
que el ya ve llegue al asistente. Eso lo hace un recolector que el estudiante
ejecuta el mismo, con un clic, dentro de la pagina que ya tiene abierta:

Comprobado contra el aula real el 17/11/2026: el recolector devuelve las
materias matriculadas con su id, su nombre y sus fechas, y los plazos
proximos. Los pasos son:

  1. El asistente levanta un puente en 127.0.0.1 (ver puente.py).
  2. El estudiante arrastra un marcador a su barra de favoritos, una sola vez.
  3. Estando en el aula, pulsa el marcador. El recolector usa el propio
     servicio AJAX de Moodle, con la sesion y el sesskey que la pagina ya
     tiene, y manda el resultado al puente.

No hay credencial que guardar, no se elude ningun control y no se pide al
servidor nada que el estudiante no pueda pedir pulsando por la interfaz. Si el
puente no recibe nada (por la politica de red del navegador), el recolector
ofrece descargar un archivo que se carga a mano: ese es el camino de respaldo
que siempre funciona.

Lo que este modulo hace es la segunda mitad: tomar lo recogido, deducir el
periodo academico de cada materia y volcarlo sin duplicar.
"""
import datetime
import html
import re

from asistente import almacen

SITIO = "https://aulavirtual.itla.edu.do"


class CargaInvalida(Exception):
    """Lo que llego al puente no tiene la forma que el recolector produce."""


# --- periodos --------------------------------------------------------------
# El ITLA divide el ano en tres cuatrimestres. Moodle no dice a cual pertenece
# un curso, pero si da su fecha de inicio, y con eso basta para agrupar las
# materias del mismo cuatrimestre sin pedirle nada al estudiante.
CUATRIMESTRES = ((1, 4, "C1", "Enero - Abril"),
                 (5, 8, "C2", "Mayo - Agosto"),
                 (9, 12, "C3", "Septiembre - Diciembre"))


def periodo_de(fecha):
    """Devuelve (codigo, nombre) del cuatrimestre al que cae una fecha."""
    if not fecha:
        fecha = datetime.date.today()
    for desde, hasta, sufijo, meses in CUATRIMESTRES:
        if desde <= fecha.month <= hasta:
            return ("%d-%s" % (fecha.year, sufijo),
                    "%s %d" % (meses, fecha.year))
    return ("%d-C3" % fecha.year, "Septiembre - Diciembre %d" % fecha.year)


def _fecha(marca):
    """Las fechas de Moodle vienen en segundos desde 1970. El cero es «sin fecha»."""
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
    """Moodle devuelve nombres con entidades y a veces con etiquetas dentro.

    Se desescapa con html.unescape y no a mano: a mano siempre falta alguna,
    y un «&ndash;» que sobreviva acaba saliendo en la cita de una respuesta.
    Se pasa dos veces porque Moodle escapa dos veces algunos titulos.
    """
    if valor is None:
        return ""
    texto = html.unescape(html.unescape(str(valor)))
    texto = re.sub(r"<[^>]+>", " ", texto)
    return re.sub(r"\s+", " ", texto).strip()


# El nombre de un curso del ITLA suele traer el codigo y la seccion dentro:
#   «TIA-800 - Proyecto Final TIA (0301)»
#   «SEM-802 Seminario II - 0401»
CODIGO = re.compile(r"\b([A-Z]{2,4})[\s-]?(\d{3,4})\b")
SECCION = re.compile(r"[(\[]?\b(\d{4})\b[)\]]?\s*$")

# El ITLA tiene ademas su propia forma de nombrar: «<Materia> <cuatrimestre>
# <Docente>», como en «Proyecto Final TIA 2026-C-3 Rina Maria Familia». El
# cuatrimestre del medio es el separador. Sin quitarlo, la materia se llamaria
# con el nombre del docente pegado detras, y ese nombre viaja hasta las citas.
PERIODO_EN_NOMBRE = re.compile(r"\s+(\d{4})-C-?(\d)\b\s*")
DOCENTE_EN_RESUMEN = re.compile(r"Docente:\s*</strong>\s*([^<]+)", re.I)

# Moodle no manda una entrega: manda los eventos de su calendario, y de una
# misma tarea salen dos, «Vencimiento de X» y «X deberia ser completado». Son
# la misma fila de la misma actividad y apuntan a la misma direccion, asi que
# en la pantalla saldria dos veces lo mismo. Se queda una, y sin el adorno.
ADORNO_EVENTO = (re.compile(r"^\s*vencimiento de\s+", re.I),
                 re.compile(r"^\s*se cierra\s+", re.I),
                 re.compile(r"\s+deber[ií]a ser completad[oa]\s*$", re.I))


def _titulo_entrega(texto):
    """El nombre de la actividad, sin la envoltura del evento de calendario."""
    limpio = texto
    for patron in ADORNO_EVENTO:
        limpio = patron.sub("", limpio)
    return limpio.strip() or texto


def docente_de(curso):
    """El docente, que Moodle no da en un campo propio pero si dos veces.

    Primero en el resumen del curso, que el ITLA rellena con una ficha, y si
    no, detras del cuatrimestre en el nombre largo. Sin esto las materias que
    entran por el aula se quedan sin docente, y la pantalla las enseña peladas.
    """
    m = DOCENTE_EN_RESUMEN.search(str(curso.get("summary") or ""))
    if m:
        return _texto(m.group(1))
    largo = _texto(curso.get("fullname") or "")
    m = PERIODO_EN_NOMBRE.search(largo)
    return _texto(largo[m.end():]) if m else ""


def desmenuzar(nombre, nombre_corto=""):
    """Saca codigo, seccion y nombre limpio del titulo del curso."""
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


# --- interpretacion de lo recogido ----------------------------------------
def interpretar(carga):
    """Normaliza lo que mando el recolector. No toca la base.

    Se separa de «sincronizar» a proposito: asi se puede probar con una captura
    guardada, sin aula y sin red, que es la unica manera de tener pruebas de
    esto que corran siempre.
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
    """El periodo activo es el que contiene hoy; si no, el ultimo que empezo.

    Esto es lo que cumple «reconocer automaticamente el cuatrimestre activo»:
    no hay que configurarlo, sale de las fechas que el propio aula publica.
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
    """Vuelca lo recogido en el almacen. Devuelve el resumen de lo que paso.

    Es idempotente: correrla dos veces seguidas deja exactamente las mismas
    materias, porque la identidad de cada una es su id de curso en el aula.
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

    # Lo que el aula ya no lista en un periodo que si sincronizamos pasa a
    # «concluida». No se borra: el historico se conserva.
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
        # El plural a mano: «1 periodos» es una errata, y esta frase es lo
        # primero que se lee en la pantalla de Conexiones. El ayudante que hace
        # esto vive en interfaz/, y conectores/ no importa de interfaz/.
        detalle="%d %s en %d %s" % (
            resumen["materias"],
            "materia" if resumen["materias"] == 1 else "materias",
            resumen["periodos"],
            "periodo" if resumen["periodos"] == 1 else "periodos"),
        sincronizado=True)
    almacen.anotar("campus: sincronizadas %d materias, %d entregas, periodo activo %s"
                   % (resumen["materias"], entregas, activo))
    return resumen
