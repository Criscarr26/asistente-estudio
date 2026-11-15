# -*- coding: utf-8 -*-
"""El puente local que recibe lo que el estudiante recoge del Aula Virtual.

Es un servidor minimo que solo escucha en 127.0.0.1 y solo entiende dos cosas:
servir el recolector y recibir una entrega. No habla con internet, no guarda
nada en disco y muere con el programa.

Las medidas que lo sostienen, y por que cada una:

  - Escucha solo en 127.0.0.1. Nada fuera de este equipo puede alcanzarlo.
  - Pide una ficha aleatoria distinta en cada arranque. Sin ella no acepta una
    entrega, de modo que una pagina cualquiera abierta en el navegador no
    puede empujar datos al asistente aunque adivine el puerto.
  - Solo responde a peticiones cuyo origen sea el aula. Es lo que impide que
    otro sitio lea la respuesta.
  - Limita el tamano del cuerpo. Un JSON de materias son kilobytes.
  - No escribe el contenido en la bitacora, solo cuantas materias llegaron.
"""
import json
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ORIGEN = "https://campusvirtual.itla.edu.do"
PUERTO = 8777
PUERTOS = range(PUERTO, PUERTO + 10)
TOPE = 4 * 1024 * 1024          # 4 MB: de sobra para cualquier lista de materias

_servidor = None
_hilo = None
_ficha = None
_puerto = None
_buzon = []                      # lo ultimo recibido, a la espera de que la
_cerrojo = threading.Lock()      # pantalla lo recoja


def _recolector():
    """El recolector, con el puerto y la ficha ya puestos."""
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recolector.js")
    with open(ruta, encoding="utf-8") as f:
        codigo = f.read()
    return (codigo.replace("__PUERTO__", str(_puerto or PUERTO))
                  .replace("__FICHA__", _ficha or ""))


def marcador():
    """El «javascript:» que el estudiante arrastra a su barra de favoritos.

    Va entero dentro del marcador en vez de cargarse desde el puente porque la
    politica de contenido de Moodle puede negarse a ejecutar un script traido
    de otro origen, y entonces no habria manera de que corriera. Asi no depende
    de nada.
    """
    codigo = _recolector()
    # Fuera comentarios y sangria: el marcador tiene que caber en una linea.
    codigo = re.sub(r"/\*.*?\*/", "", codigo, flags=re.S)
    codigo = re.sub(r"^\s*//.*$", "", codigo, flags=re.M)
    codigo = re.sub(r"\n\s*", " ", codigo)
    codigo = re.sub(r"\s{2,}", " ", codigo).strip()
    from urllib.parse import quote
    return "javascript:" + quote(codigo, safe="")


class _Servidor(ThreadingHTTPServer):
    # Sin esto, en Windows se puede atar un puerto que ya esta escuchando: el
    # servidor arranca contento y no recibe nada, porque las peticiones se las
    # queda el primero que lo ato. Mejor que falle y se pruebe el siguiente.
    allow_reuse_address = False
    daemon_threads = True


class _Manos(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        """Silencio: lo que importa queda en la bitacora del asistente."""

    # --- utilidades ---
    def _cors(self):
        origen = self.headers.get("Origin") or ""
        if origen == ORIGEN:
            self.send_header("Access-Control-Allow-Origin", ORIGEN)
            # Chrome exige esto para dejar que una pagina publica hable con una
            # direccion privada como 127.0.0.1.
            if self.headers.get("Access-Control-Request-Private-Network"):
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Max-Age", "600")

    def _responder(self, codigo, cuerpo=b"", tipo="text/plain; charset=utf-8"):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self._cors()
        self.end_headers()
        if cuerpo:
            self.wfile.write(cuerpo)

    def _ficha_valida(self):
        from urllib.parse import parse_qs, urlparse
        dada = (parse_qs(urlparse(self.path).query).get("t") or [""])[0]
        return bool(_ficha) and secrets.compare_digest(dada, _ficha)

    # --- rutas ---
    def do_OPTIONS(self):
        self._responder(204)

    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta == "/salud":
            self._responder(200, b"en marcha")
        elif ruta == "/recolector.js":
            if not self._ficha_valida():
                self._responder(403, b"ficha no valida")
                return
            self._responder(200, _recolector().encode("utf-8"),
                            "application/javascript; charset=utf-8")
        else:
            self._responder(404, b"no hay nada aqui")

    def do_POST(self):
        # El cuerpo se lee lo primero, antes incluso de mirar la ruta o la
        # ficha. Si se rechaza la peticion sin consumirlo, quedan bytes sin
        # leer en el socket y al cerrar sale un RST: el cliente ve «connection
        # reset» en lugar del 403 que si se habia escrito.
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if largo < 0 or largo > TOPE:
            self.send_response(413)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self._cors()
            self.end_headers()
            self.close_connection = True
            return
        crudo = self.rfile.read(largo) if largo else b""

        if self.path.split("?")[0] != "/sincronizar":
            self._responder(404, b"no hay nada aqui")
            return
        # Con Content-Type de texto plano la peticion es «simple»: el navegador
        # la manda sin negociacion previa y solo impide leer la respuesta. Por
        # eso el origen se comprueba tambien aqui y no solo en las cabeceras.
        origen = self.headers.get("Origin")
        if origen and origen != ORIGEN:
            self._responder(403, b"origen no permitido")
            return
        if not self._ficha_valida():
            self._responder(403, b"ficha no valida")
            return
        if not crudo:
            self._responder(400, b"cuerpo vacio")
            return
        try:
            carga = json.loads(crudo.decode("utf-8"))
        except Exception:
            self._responder(400, b"eso no es JSON")
            return

        with _cerrojo:
            _buzon.append(carga)
        cuantos = len(carga.get("cursos") or []) if isinstance(carga, dict) else 0
        self._responder(200, json.dumps({"recibido": cuantos}).encode("utf-8"),
                        "application/json; charset=utf-8")


def arrancar():
    """Levanta el puente si no estaba. Devuelve (puerto, ficha).

    Prueba varios puertos seguidos porque puede haber otro asistente abierto.
    Si ninguno esta libre se lanza la excepcion: callarselo dejaria un puente
    que parece estar y no recibe nada.
    """
    global _servidor, _hilo, _ficha, _puerto
    if _servidor is not None:
        return _puerto, _ficha

    ultimo = None
    for puerto in PUERTOS:
        try:
            _servidor = _Servidor(("127.0.0.1", puerto), _Manos)
        except OSError as e:
            ultimo = e
            continue
        _puerto = puerto
        break
    else:
        raise OSError("No hay ningún puerto libre entre %d y %d para el puente "
                      "local (%s)." % (PUERTOS[0], PUERTOS[-1], ultimo))

    _ficha = secrets.token_urlsafe(24)
    _hilo = threading.Thread(target=_servidor.serve_forever, daemon=True)
    _hilo.start()
    return _puerto, _ficha


def parar():
    global _servidor, _hilo, _ficha, _puerto
    if _servidor is not None:
        _servidor.shutdown()
        _servidor.server_close()
    _servidor, _hilo, _ficha, _puerto = None, None, None, None


def en_marcha():
    return _servidor is not None


def puerto():
    return _puerto


def recoger():
    """Saca del buzon lo ultimo que llego, o None. Vacia el buzon."""
    with _cerrojo:
        if not _buzon:
            return None
        ultimo = _buzon[-1]
        _buzon.clear()
    return ultimo
