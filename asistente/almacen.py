# -*- coding: utf-8 -*-
"""El unico modulo que toca los almacenes D1 y D2.

D1 es una base SQLite con la estructura academica (periodos, asignaturas) y el
corpus (fuentes, segmentos, fragmentos); D2 es la coleccion de vectores en
ChromaDB. Nadie mas los abre: asi el formato puede cambiar sin tocar el resto,
que es la regla que fija el capitulo 4.

Sobre el modelo academico
-------------------------
La primera version guardaba la asignatura como una columna de texto libre
dentro de la tabla «clases». Eso ataba el asistente a las materias que alguien
hubiera escrito a mano y a un solo cuatrimestre: no habia forma de saber que
materias estan activas, quien las imparte, ni de separar lo de este periodo de
lo del anterior. Aqui la estructura es explicita:

    periodo  1--N  asignatura  1--N  fuente  1--N  fragmento

Una «fuente» es cualquier cosa de la que se pueda responder: una clase grabada,
un documento del aula, un anuncio del docente, el enunciado de una tarea o un
mensaje de Teams. Todas se indizan igual y todas se citan igual, pero no todas
valen lo mismo, y por eso cada una lleva su «autoridad».
"""
import os
import sqlite3
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _donde_guardar():
    """Decide donde van los datos y los modelos.

    Por omision, dentro de la carpeta del programa: asi desinstalar es borrarla.
    Pero si el programa vive en una carpeta que se sincroniza con la nube, eso
    significaria subir mas de un gigabyte de modelos y las grabaciones enteras
    a OneDrive, cosa que nadie pidio. En ese caso se apartan a la carpeta local
    del usuario, que no se sincroniza.
    """
    propia = os.environ.get("ASISTENTE_DATOS")
    if propia:
        return propia
    partes = RAIZ.replace("\\", "/").lower().split("/")
    sincronizada = any(p.startswith(("onedrive", "dropbox", "google drive", "icloud"))
                       for p in partes)
    if sincronizada:
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(local, "asistente-estudio")
    return RAIZ


CASA = _donde_guardar()
DATOS = os.path.join(CASA, "datos")
BASE = os.path.join(DATOS, "corpus.sqlite")
VECTORES = os.path.join(DATOS, "indice")
GRABACIONES = os.path.join(DATOS, "grabaciones")
MATERIALES = os.path.join(DATOS, "materiales")
# Los modelos pueden vivir aparte de los datos: ocupan mas de medio giga y no
# tiene sentido duplicarlos si se quiere probar con otro juego de datos, ni
# volver a descargarlos por mover la carpeta del programa.
MODELOS = os.environ.get("ASISTENTE_MODELOS") or os.path.join(CASA, "modelos")
REGISTRO = os.path.join(CASA, "registro")

# Los tipos de fuente y lo que vale cada uno. El orden de AUTORIDADES es el
# orden de preferencia cuando dos fuentes se contradicen: lo que el docente
# escribio en el aula pesa mas que lo que un companero recuerda en un chat.
TIPOS = ("clase", "documento", "anuncio", "tarea", "mensaje")
AUTORIDADES = ("oficial", "docente", "estudiante")

# En que se mide la posicion dentro de una fuente, que es lo que la cita tiene
# que decir. Una grabacion va por minutos y un PDF por paginas, pero un .docx
# no tiene paginas fijas: lo que se extrae de el son apartados, y llamarlos
# paginas seria dar una referencia que no se puede comprobar.
UNIDADES = ("minuto", "pagina", "diapositiva", "apartado", "parrafo", "fecha")

TABLAS = """
CREATE TABLE IF NOT EXISTS periodos (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  codigo  TEXT UNIQUE NOT NULL,
  nombre  TEXT NOT NULL,
  inicio  TEXT,
  fin     TEXT,
  activo  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS asignaturas (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  periodo_id INTEGER NOT NULL REFERENCES periodos(id) ON DELETE CASCADE,
  codigo     TEXT,
  nombre     TEXT NOT NULL,
  docente    TEXT,
  seccion    TEXT,
  origen     TEXT NOT NULL DEFAULT 'manual',
  campus_id  TEXT,
  url        TEXT,
  estado     TEXT NOT NULL DEFAULT 'activa',
  creada     TEXT NOT NULL,
  vista      TEXT
);
CREATE TABLE IF NOT EXISTS fuentes (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  asignatura_id INTEGER REFERENCES asignaturas(id) ON DELETE CASCADE,
  tipo          TEXT NOT NULL DEFAULT 'clase',
  autoridad     TEXT NOT NULL DEFAULT 'oficial',
  unidad        TEXT NOT NULL DEFAULT 'minuto',
  titulo        TEXT NOT NULL,
  fecha         TEXT,
  autor         TEXT,
  url           TEXT,
  archivo       TEXT,
  duracion      REAL NOT NULL DEFAULT 0,
  hablantes     INTEGER NOT NULL DEFAULT 0,
  huella        TEXT UNIQUE NOT NULL,
  estado        TEXT NOT NULL DEFAULT 'pendiente',
  avance        REAL NOT NULL DEFAULT 0,
  temas         TEXT,
  creada        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS segmentos (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  fuente_id INTEGER NOT NULL REFERENCES fuentes(id) ON DELETE CASCADE,
  inicio    REAL NOT NULL,
  fin       REAL NOT NULL,
  hablante  TEXT,
  texto     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fragmentos (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  fuente_id INTEGER NOT NULL REFERENCES fuentes(id) ON DELETE CASCADE,
  inicio    REAL NOT NULL,
  fin       REAL NOT NULL,
  hablantes TEXT,
  texto     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS entregas (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  asignatura_id INTEGER NOT NULL REFERENCES asignaturas(id) ON DELETE CASCADE,
  campus_id     TEXT,
  titulo        TEXT NOT NULL,
  vence         TEXT,
  estado        TEXT,
  nota          TEXT,
  url           TEXT,
  visto         TEXT
);
CREATE TABLE IF NOT EXISTS conexiones (
  servicio     TEXT PRIMARY KEY,
  estado       TEXT NOT NULL DEFAULT 'sin_conectar',
  cuenta       TEXT,
  detalle      TEXT,
  sincronizado TEXT
);
"""

# Los indices van aparte de las tablas porque no se pueden crear sobre una base
# que todavia esta en el modelo viejo: nombran fuente_id, que alli no existe.
# Se aplican cuando la migracion ya reconstruyo segmentos y fragmentos.
INDICES = """
CREATE INDEX IF NOT EXISTS i_seg_fuente ON segmentos(fuente_id, inicio);
CREATE INDEX IF NOT EXISTS i_fra_fuente ON fragmentos(fuente_id, inicio);
CREATE INDEX IF NOT EXISTS i_asig_periodo ON asignaturas(periodo_id, estado);
CREATE INDEX IF NOT EXISTS i_fuente_asig ON fuentes(asignatura_id, tipo);
CREATE UNIQUE INDEX IF NOT EXISTS i_asig_campus
  ON asignaturas(campus_id) WHERE campus_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS i_asig_nombre
  ON asignaturas(periodo_id, nombre) WHERE campus_id IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS i_entrega_campus
  ON entregas(campus_id) WHERE campus_id IS NOT NULL;
"""
# Los dos indices parciales de arriba son la regla contra los duplicados: la
# identidad de una asignatura del aula virtual es su id de curso, y la de una
# creada a mano, su nombre dentro del periodo. Sincronizar dos veces seguidas
# deja exactamente las mismas materias.

_coleccion = None
_listo = False


def preparar():
    for d in (DATOS, VECTORES, GRABACIONES, MATERIALES, MODELOS, REGISTRO):
        os.makedirs(d, exist_ok=True)


def _cruda():
    """Conexion sin esquema, para la propia migracion."""
    preparar()
    cx = sqlite3.connect(BASE, timeout=30)
    cx.row_factory = sqlite3.Row
    cx.execute("PRAGMA foreign_keys = ON")
    return cx


def conexion():
    """La conexion que usa todo el mundo. Migra una vez por proceso.

    La bandera se levanta antes de migrar y no despues: la migracion abre sus
    propias conexiones para resellar D2, y sin eso se llamaria a si misma.
    """
    global _listo
    if not _listo:
        _listo = True
        try:
            migrar()
        except Exception:
            _listo = False
            raise
    cx = _cruda()
    cx.executescript(TABLAS)
    cx.executescript(INDICES)
    return cx


def coleccion():
    """D2. Se abre una sola vez: Chroma tarda en arrancar."""
    global _coleccion
    if _coleccion is None:
        preparar()
        import chromadb
        cliente = chromadb.PersistentClient(path=VECTORES)
        _coleccion = cliente.get_or_create_collection(
            name="fragmentos", metadata={"hnsw:space": "cosine"})
    return _coleccion


def anotar(que):
    """Bitacora: una linea por paso, que es lo que permite reconstruir un
    procesamiento fallido."""
    preparar()
    ruta = os.path.join(REGISTRO, time.strftime("%Y-%m") + ".log")
    with open(ruta, "a", encoding="utf-8") as f:
        f.write("%s  %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), que))


def ahora():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# --- migracion desde la primera version -----------------------------------
def migrar():
    """Sube los datos de la tabla «clases» al modelo academico.

    La primera version tenia una sola tabla con la asignatura escrita a mano.
    Aqui cada valor distinto de esa columna se convierte en una asignatura de
    un periodo «sin clasificar», y cada clase en una fuente de tipo «clase».

    Lo importante es que los identificadores de fragmento no cambian: el id de
    cada fragmento es el que nombra su vector en D2 (por ejemplo «f17»), de
    modo que conservarlos evita volver a calcular los vectores, que son minutos
    de CPU. Solo se reescribe la metadata de cada vector para que lleve la
    asignatura y el periodo nuevos.
    """
    cx = _cruda()
    try:
        hubo = _migrar_en(cx)
        cx.executescript(TABLAS)
        cx.executescript(INDICES)
        cx.commit()
    finally:
        cx.close()
    if hubo:
        _resellar_vectores()
    return hubo


def _migrar_en(cx):
    """El trabajo real, sobre una conexion sin esquema aplicado."""
    try:
        tablas = {f["name"] for f in cx.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "clases" not in tablas:
            return False
        cx.executescript(TABLAS)
        if cx.execute("SELECT COUNT(*) c FROM fuentes").fetchone()["c"]:
            return False
        viejas = [dict(f) for f in cx.execute("SELECT * FROM clases")]
        if not viejas:
            cx.executescript("DROP TABLE IF EXISTS clases")
            cx.commit()
            return False

        cx.execute("INSERT OR IGNORE INTO periodos (codigo, nombre, activo) "
                   "VALUES ('sin-clasificar', 'Periodo sin clasificar', 1)")
        periodo = cx.execute("SELECT id FROM periodos WHERE codigo = "
                             "'sin-clasificar'").fetchone()["id"]

        materias = {}
        for v in viejas:
            nombre = (v.get("asignatura") or "Sin asignatura").strip()
            if nombre not in materias:
                cx.execute("INSERT OR IGNORE INTO asignaturas "
                           "(periodo_id, nombre, origen, estado, creada) "
                           "VALUES (?,?,'manual','activa',?)",
                           (periodo, nombre, ahora()))
                materias[nombre] = cx.execute(
                    "SELECT id FROM asignaturas WHERE periodo_id = ? AND nombre = ?",
                    (periodo, nombre)).fetchone()["id"]

        for v in viejas:
            nombre = (v.get("asignatura") or "Sin asignatura").strip()
            cx.execute(
                "INSERT INTO fuentes (id, asignatura_id, tipo, autoridad, unidad, "
                "titulo, fecha, archivo, duracion, hablantes, huella, estado, "
                "avance, temas, creada) "
                "VALUES (?,?,'clase','oficial','minuto',?,?,?,?,?,?,?,?,?,?)",
                (v["id"], materias[nombre], v["titulo"], v.get("fecha"),
                 v.get("archivo"), v.get("duracion") or 0, v.get("hablantes") or 0,
                 v["resumen"], v.get("estado") or "lista", v.get("avance") or 0,
                 v.get("temas"), v.get("creada") or ahora()))

        # Los segmentos y fragmentos conservan su id; solo cambia el nombre de
        # la columna que apunta al padre.
        for tabla, extra in (("segmentos", "hablante"), ("fragmentos", "hablantes")):
            cx.executescript("ALTER TABLE %s RENAME TO %s_viejo" % (tabla, tabla))
            cx.executescript(TABLAS)
            cx.execute("INSERT INTO %s (id, fuente_id, inicio, fin, %s, texto) "
                       "SELECT id, clase_id, inicio, fin, %s, texto FROM %s_viejo"
                       % (tabla, extra, extra, tabla))
            cx.executescript("DROP TABLE %s_viejo" % tabla)

        cx.executescript("DROP TABLE clases")
        cx.commit()
    except Exception:
        cx.rollback()
        raise
    anotar("migracion: %d clases pasadas al modelo academico" % len(viejas))
    return True


def _resellar_vectores():
    """Reescribe la metadata de D2 sin recalcular un solo vector.

    No vale con update: Chroma fusiona las claves que se le pasan con las que
    ya habia, de modo que la clase_id del modelo viejo sobreviviria al
    resellado y quedaria metadata muerta en el indice. Hay que borrar y volver
    a insertar. Lo que no se toca son los vectores: se leen ya calculados y se
    reinsertan tal cual, que es lo que ahorra los minutos de CPU.
    """
    try:
        col = coleccion()
        if col.count() == 0:
            return
        todo = col.get(include=["metadatas", "documents", "embeddings"])
    except Exception as e:
        anotar("migracion: no se pudo resellar D2 (%s)" % type(e).__name__)
        return

    ids, metas, docs, vecs = [], [], [], []
    with conexion() as cx:
        for i, ident in enumerate(todo["ids"]):
            if not str(ident).startswith("f"):
                continue
            fila = cx.execute(
                "SELECT f.fuente_id, u.titulo, u.tipo, u.autoridad, u.fecha, u.unidad, "
                "       a.id aid, a.nombre asignatura, p.codigo periodo "
                "FROM fragmentos f JOIN fuentes u ON u.id = f.fuente_id "
                "LEFT JOIN asignaturas a ON a.id = u.asignatura_id "
                "LEFT JOIN periodos p ON p.id = a.periodo_id WHERE f.id = ?",
                (int(str(ident)[1:]),)).fetchone()
            if not fila:
                continue
            meta = todo["metadatas"][i] or {}
            ids.append(ident)
            metas.append(_sello(fila, meta.get("inicio", 0.0), meta.get("fin", 0.0),
                                meta.get("hablantes", "")))
            docs.append(todo["documents"][i])
            vecs.append(list(todo["embeddings"][i]))

    if not ids:
        return
    col = coleccion()
    col.delete(ids=ids)
    col.add(ids=ids, embeddings=vecs, documents=docs, metadatas=metas)
    anotar("migracion: %d vectores resellados" % len(ids))


def _sello(fila, inicio, fin, hablantes):
    """La metadata que acompana a cada vector en D2.

    Es lo que permite filtrar por materia, periodo o tipo de documento sin
    tocar SQLite durante la busqueda, y lo que la respuesta usa para citar.
    """
    try:
        unidad = fila["unidad"] or "minuto"
    except (IndexError, KeyError):
        unidad = "minuto"
    return {"fuente_id": int(fila["fuente_id"]),
            "unidad": unidad,
            "asignatura_id": int(fila["aid"] or 0),
            "asignatura": fila["asignatura"] or "",
            "periodo": fila["periodo"] or "",
            "tipo": fila["tipo"] or "clase",
            "autoridad": fila["autoridad"] or "oficial",
            "titulo": fila["titulo"] or "",
            "fecha": fila["fecha"] or "",
            "inicio": float(inicio or 0.0),
            "fin": float(fin or 0.0),
            "hablantes": hablantes or ""}


# --- periodos --------------------------------------------------------------
def crear_periodo(codigo, nombre, inicio=None, fin=None, activo=False):
    with conexion() as cx:
        cx.execute("INSERT OR IGNORE INTO periodos (codigo, nombre, inicio, fin) "
                   "VALUES (?,?,?,?)", (codigo, nombre, inicio, fin))
        cx.execute("UPDATE periodos SET nombre = ?, inicio = COALESCE(?, inicio), "
                   "fin = COALESCE(?, fin) WHERE codigo = ?",
                   (nombre, inicio, fin, codigo))
        fila = cx.execute("SELECT id FROM periodos WHERE codigo = ?",
                          (codigo,)).fetchone()
        if activo:
            cx.execute("UPDATE periodos SET activo = 0")
            cx.execute("UPDATE periodos SET activo = 1 WHERE id = ?", (fila["id"],))
    return fila["id"]


def activar_periodo(periodo_id):
    with conexion() as cx:
        cx.execute("UPDATE periodos SET activo = 0")
        cx.execute("UPDATE periodos SET activo = 1 WHERE id = ?", (periodo_id,))


def periodo_activo():
    with conexion() as cx:
        fila = cx.execute("SELECT * FROM periodos WHERE activo = 1").fetchone()
        if fila is None:
            fila = cx.execute("SELECT * FROM periodos ORDER BY "
                              "COALESCE(inicio,'') DESC, id DESC").fetchone()
    return dict(fila) if fila else None


def listar_periodos():
    with conexion() as cx:
        return [dict(f) for f in cx.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM asignaturas a WHERE a.periodo_id = p.id)"
            " materias FROM periodos p ORDER BY COALESCE(p.inicio,'') DESC, p.id DESC")]


# --- asignaturas -----------------------------------------------------------
def guardar_asignatura(periodo_id, nombre, codigo=None, docente=None, seccion=None,
                       origen="manual", campus_id=None, url=None, estado="activa"):
    """Crea la asignatura o actualiza la que ya existe. Nunca duplica."""
    campus_id = str(campus_id) if campus_id not in (None, "") else None
    with conexion() as cx:
        fila = None
        if campus_id:
            fila = cx.execute("SELECT id FROM asignaturas WHERE campus_id = ?",
                              (campus_id,)).fetchone()
        if fila is None:
            fila = cx.execute(
                "SELECT id FROM asignaturas WHERE periodo_id = ? AND nombre = ?",
                (periodo_id, nombre)).fetchone()
        if fila:
            cx.execute(
                "UPDATE asignaturas SET periodo_id = ?, nombre = ?, "
                "codigo = COALESCE(?, codigo), docente = COALESCE(?, docente), "
                "seccion = COALESCE(?, seccion), origen = ?, "
                "campus_id = COALESCE(?, campus_id), url = COALESCE(?, url), "
                "estado = ?, vista = ? WHERE id = ?",
                (periodo_id, nombre, codigo, docente, seccion, origen, campus_id,
                 url, estado, ahora(), fila["id"]))
            return fila["id"]
        cur = cx.execute(
            "INSERT INTO asignaturas (periodo_id, codigo, nombre, docente, seccion, "
            "origen, campus_id, url, estado, creada, vista) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (periodo_id, codigo, nombre, docente, seccion, origen, campus_id, url,
             estado, ahora(), ahora()))
        return cur.lastrowid


def listar_asignaturas(periodo_id=None, estado=None):
    donde, valores = [], []
    if periodo_id is not None:
        donde.append("a.periodo_id = ?")
        valores.append(periodo_id)
    if estado:
        donde.append("a.estado = ?")
        valores.append(estado)
    filtro = ("WHERE " + " AND ".join(donde)) if donde else ""
    with conexion() as cx:
        return [dict(f) for f in cx.execute(
            "SELECT a.*, p.codigo periodo, p.nombre periodo_nombre, "
            "p.activo periodo_activo, "
            "(SELECT COUNT(*) FROM fuentes u WHERE u.asignatura_id = a.id) fuentes, "
            "(SELECT COUNT(*) FROM fuentes u WHERE u.asignatura_id = a.id "
            "  AND u.estado = 'lista') listas, "
            "(SELECT COUNT(*) FROM entregas e WHERE e.asignatura_id = a.id "
            "  AND COALESCE(e.estado,'') != 'entregada') pendientes "
            "FROM asignaturas a JOIN periodos p ON p.id = a.periodo_id %s "
            "ORDER BY p.activo DESC, a.estado, a.nombre" % filtro, valores)]


def leer_asignatura(asignatura_id):
    with conexion() as cx:
        fila = cx.execute(
            "SELECT a.*, p.codigo periodo, p.nombre periodo_nombre "
            "FROM asignaturas a JOIN periodos p ON p.id = a.periodo_id "
            "WHERE a.id = ?", (asignatura_id,)).fetchone()
    return dict(fila) if fila else None


def concluir_ausentes(periodo_id, vistas):
    """Marca como concluida la materia del periodo que el aula ya no lista.

    No se borra: el requisito es conservar el historico y distinguir lo activo
    de lo que ya paso, no perder lo que se indizo de un cuatrimestre anterior.
    """
    vistas = [str(v) for v in vistas if v]
    with conexion() as cx:
        if vistas:
            marcas = ",".join("?" * len(vistas))
            cx.execute(
                "UPDATE asignaturas SET estado = 'concluida' WHERE periodo_id = ? "
                "AND origen = 'campus' AND COALESCE(campus_id,'') NOT IN (%s)"
                % marcas, [periodo_id] + vistas)
        else:
            cx.execute("UPDATE asignaturas SET estado = 'concluida' "
                       "WHERE periodo_id = ? AND origen = 'campus'", (periodo_id,))


# --- fuentes ---------------------------------------------------------------
def existe_fuente(huella):
    with conexion() as cx:
        fila = cx.execute("SELECT id, titulo FROM fuentes WHERE huella = ?",
                          (huella,)).fetchone()
    return (fila["id"], fila["titulo"]) if fila else None


def estado_de(fuente_id):
    with conexion() as cx:
        fila = cx.execute("SELECT estado FROM fuentes WHERE id = ?",
                          (fuente_id,)).fetchone()
    return fila["estado"] if fila else None


def crear_fuente(titulo, asignatura_id, huella, tipo="clase", autoridad="oficial",
                 fecha=None, autor=None, url=None, archivo=None, duracion=0,
                 estado="procesando", unidad="minuto"):
    with conexion() as cx:
        cur = cx.execute(
            "INSERT INTO fuentes (asignatura_id, tipo, autoridad, unidad, titulo, "
            "fecha, autor, url, archivo, duracion, huella, estado, creada) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (asignatura_id, tipo, autoridad, unidad, titulo, fecha, autor, url,
             archivo, duracion or 0, huella, estado, ahora()))
        return cur.lastrowid


def marcar(fuente_id, estado=None, avance=None, hablantes=None, temas=None,
           duracion=None):
    campos, valores = [], []
    for nombre, valor in (("estado", estado), ("avance", avance),
                          ("hablantes", hablantes), ("temas", temas),
                          ("duracion", duracion)):
        if valor is not None:
            campos.append("%s = ?" % nombre)
            valores.append(valor)
    if not campos:
        return
    valores.append(fuente_id)
    with conexion() as cx:
        cx.execute("UPDATE fuentes SET %s WHERE id = ?" % ", ".join(campos), valores)


def listar_fuentes(asignatura_id=None, tipo=None, periodo_id=None):
    donde, valores = [], []
    if asignatura_id is not None:
        donde.append("u.asignatura_id = ?")
        valores.append(asignatura_id)
    if tipo:
        donde.append("u.tipo = ?")
        valores.append(tipo)
    if periodo_id is not None:
        donde.append("a.periodo_id = ?")
        valores.append(periodo_id)
    filtro = ("WHERE " + " AND ".join(donde)) if donde else ""
    with conexion() as cx:
        return [dict(f) for f in cx.execute(
            "SELECT u.*, a.nombre asignatura, a.docente, p.codigo periodo "
            "FROM fuentes u LEFT JOIN asignaturas a ON a.id = u.asignatura_id "
            "LEFT JOIN periodos p ON p.id = a.periodo_id %s "
            "ORDER BY COALESCE(u.fecha, u.creada) DESC, u.id DESC" % filtro, valores)]


def leer_fuente(fuente_id):
    with conexion() as cx:
        fuente = cx.execute(
            "SELECT u.*, a.nombre asignatura, a.docente, a.id asignatura_id, "
            "p.codigo periodo FROM fuentes u "
            "LEFT JOIN asignaturas a ON a.id = u.asignatura_id "
            "LEFT JOIN periodos p ON p.id = a.periodo_id WHERE u.id = ?",
            (fuente_id,)).fetchone()
        if fuente is None:
            return None, []
        segs = cx.execute(
            "SELECT inicio, fin, hablante, texto FROM segmentos WHERE fuente_id = ? "
            "ORDER BY inicio", (fuente_id,)).fetchall()
    return dict(fuente), [dict(s) for s in segs]


def borrar_fuente(fuente_id):
    with conexion() as cx:
        cx.execute("DELETE FROM fuentes WHERE id = ?", (fuente_id,))
    try:
        coleccion().delete(where={"fuente_id": int(fuente_id)})
    except Exception:
        pass


# --- escritura del canal de procesamiento ---------------------------------
def guardar_analisis(fuente_id, segmentos, fragmentos, vectores):
    """Escribe de una vez en D1 y en D2."""
    with conexion() as cx:
        cx.execute("DELETE FROM segmentos WHERE fuente_id = ?", (fuente_id,))
        cx.execute("DELETE FROM fragmentos WHERE fuente_id = ?", (fuente_id,))
        cx.executemany(
            "INSERT INTO segmentos (fuente_id, inicio, fin, hablante, texto) "
            "VALUES (?,?,?,?,?)",
            [(fuente_id, s.inicio, s.fin, s.hablante, s.texto) for s in segmentos])
        cx.executemany(
            "INSERT INTO fragmentos (fuente_id, inicio, fin, hablantes, texto) "
            "VALUES (?,?,?,?,?)",
            [(fuente_id, f.inicio, f.fin, f.hablantes, f.texto) for f in fragmentos])
        filas = cx.execute("SELECT id FROM fragmentos WHERE fuente_id = ? ORDER BY id",
                           (fuente_id,)).fetchall()
        cabecera = cx.execute(
            "SELECT u.id fuente_id, u.titulo, u.tipo, u.autoridad, u.fecha, u.unidad, "
            "a.id aid, a.nombre asignatura, p.codigo periodo FROM fuentes u "
            "LEFT JOIN asignaturas a ON a.id = u.asignatura_id "
            "LEFT JOIN periodos p ON p.id = a.periodo_id WHERE u.id = ?",
            (fuente_id,)).fetchone()

    col = coleccion()
    try:
        col.delete(where={"fuente_id": int(fuente_id)})
    except Exception:
        pass
    col.add(
        ids=["f%d" % f["id"] for f in filas],
        embeddings=vectores,
        documents=[f.texto for f in fragmentos],
        metadatas=[_sello(cabecera, f.inicio, f.fin, f.hablantes)
                   for f in fragmentos])
    anotar("fuente %d guardada: %d segmentos, %d fragmentos"
           % (fuente_id, len(segmentos), len(fragmentos)))


# --- lectura del canal de consulta ----------------------------------------
def buscar(vector, cuantos=6, fuente_id=None, asignatura_id=None, periodo=None,
           tipos=None, autoridades=None):
    """Los fragmentos mas proximos, con su distancia y su procedencia.

    Los filtros son el motivo de que la metadata viaje con el vector: se puede
    pedir «solo esta materia, solo documentos oficiales» sin traer medio corpus
    a memoria para descartarlo despues.
    """
    clausulas = []
    if fuente_id is not None:
        clausulas.append({"fuente_id": int(fuente_id)})
    if asignatura_id is not None:
        clausulas.append({"asignatura_id": int(asignatura_id)})
    if periodo:
        clausulas.append({"periodo": periodo})
    if tipos:
        clausulas.append({"tipo": {"$in": list(tipos)}})
    if autoridades:
        clausulas.append({"autoridad": {"$in": list(autoridades)}})

    filtro = None
    if len(clausulas) == 1:
        filtro = clausulas[0]
    elif clausulas:
        filtro = {"$and": clausulas}

    col = coleccion()
    if col.count() == 0:
        return []
    r = col.query(query_embeddings=[vector], n_results=min(cuantos, col.count()),
                  where=filtro, include=["documents", "metadatas", "distances"])
    salida = []
    for texto, meta, dist in zip(r["documents"][0], r["metadatas"][0],
                                 r["distances"][0]):
        salida.append({"texto": texto, "distancia": float(dist), **meta})
    return salida


# --- entregas y plazos -----------------------------------------------------
def guardar_entregas(asignatura_id, entregas):
    """Vuelca las tareas de una materia. Idempotente por id del aula."""
    with conexion() as cx:
        for e in entregas:
            campus_id = str(e.get("campus_id") or "") or None
            fila = None
            if campus_id:
                fila = cx.execute("SELECT id FROM entregas WHERE campus_id = ?",
                                  (campus_id,)).fetchone()
            if fila is None:
                fila = cx.execute(
                    "SELECT id FROM entregas WHERE asignatura_id = ? AND titulo = ?",
                    (asignatura_id, e["titulo"])).fetchone()
            if fila:
                cx.execute(
                    "UPDATE entregas SET titulo = ?, vence = ?, estado = ?, "
                    "nota = ?, url = COALESCE(?, url), visto = ? WHERE id = ?",
                    (e["titulo"], e.get("vence"), e.get("estado"), e.get("nota"),
                     e.get("url"), ahora(), fila["id"]))
            else:
                cx.execute(
                    "INSERT INTO entregas (asignatura_id, campus_id, titulo, vence, "
                    "estado, nota, url, visto) VALUES (?,?,?,?,?,?,?,?)",
                    (asignatura_id, campus_id, e["titulo"], e.get("vence"),
                     e.get("estado"), e.get("nota"), e.get("url"), ahora()))


def listar_entregas(asignatura_id=None, periodo_id=None, pendientes=False):
    donde, valores = [], []
    if asignatura_id is not None:
        donde.append("e.asignatura_id = ?")
        valores.append(asignatura_id)
    if periodo_id is not None:
        donde.append("a.periodo_id = ?")
        valores.append(periodo_id)
    if pendientes:
        donde.append("COALESCE(e.estado,'') != 'entregada'")
    filtro = ("WHERE " + " AND ".join(donde)) if donde else ""
    with conexion() as cx:
        return [dict(f) for f in cx.execute(
            "SELECT e.*, a.nombre asignatura, a.id aid FROM entregas e "
            "JOIN asignaturas a ON a.id = e.asignatura_id %s "
            "ORDER BY COALESCE(e.vence, '9999') ASC" % filtro, valores)]


# --- estado de las conexiones ---------------------------------------------
def fijar_conexion(servicio, estado, cuenta=None, detalle=None, sincronizado=False):
    """Guarda el estado de un conector. Nunca guarda credenciales: los tokens
    viven en el llavero del sistema operativo, no en la base."""
    sello = ahora() if sincronizado else None
    with conexion() as cx:
        cx.execute(
            "INSERT INTO conexiones (servicio, estado, cuenta, detalle, sincronizado) "
            "VALUES (?,?,?,?,?) ON CONFLICT(servicio) DO UPDATE SET estado = ?, "
            "cuenta = COALESCE(?, cuenta), detalle = ?, "
            "sincronizado = COALESCE(?, sincronizado)",
            (servicio, estado, cuenta, detalle, sello,
             estado, cuenta, detalle, sello))


def estado_conexion(servicio=None):
    with conexion() as cx:
        if servicio:
            fila = cx.execute("SELECT * FROM conexiones WHERE servicio = ?",
                              (servicio,)).fetchone()
            return dict(fila) if fila else {"servicio": servicio,
                                            "estado": "sin_conectar"}
        return {f["servicio"]: dict(f) for f in cx.execute("SELECT * FROM conexiones")}


# --- resumen para el panel -------------------------------------------------
def panorama():
    """Los numeros que abren el panel, en una sola pasada."""
    periodo = periodo_activo()
    pid = periodo["id"] if periodo else None
    with conexion() as cx:
        materias = cx.execute(
            "SELECT COUNT(*) c FROM asignaturas WHERE estado='activa'"
            + (" AND periodo_id = ?" if pid else ""),
            (pid,) if pid else ()).fetchone()["c"]
        fuentes = cx.execute("SELECT COUNT(*) c FROM fuentes "
                             "WHERE estado='lista'").fetchone()["c"]
        horas = cx.execute("SELECT COALESCE(SUM(duracion),0) s FROM fuentes "
                           "WHERE estado='lista'").fetchone()["s"]
        procesando = cx.execute("SELECT COUNT(*) c FROM fuentes "
                                "WHERE estado='procesando'").fetchone()["c"]
    return {"periodo": periodo, "materias": materias, "fuentes": fuentes,
            "horas": (horas or 0) / 3600.0, "procesando": procesando,
            "fragmentos": _cuantos_vectores()}


def _cuantos_vectores():
    try:
        return coleccion().count()
    except Exception:
        return 0
