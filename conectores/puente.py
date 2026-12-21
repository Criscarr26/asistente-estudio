# -*- coding: utf-8 -*-
"""The local bridge that receives what the student collects from the virtual classroom.

It is a minimal server that only listens on 127.0.0.1 and only understands two
things: serving the collector and receiving a delivery. It does not talk to
the internet, saves nothing to disk and dies with the program.

The measures that hold it up, and why each one:

  - It only listens on 127.0.0.1. Nothing outside this computer can reach it.
  - It asks for a random token that is different on every start. Without it
    it does not accept a delivery, so any page open in the browser cannot
    push data to the assistant even if it guesses the port.
  - It only answers requests whose origin is the virtual classroom. That is
    what stops another site from reading the response.
  - It limits the body size. A JSON of courses is kilobytes.
  - It does not write the content to the log, only how many courses arrived.
"""
import json
import os
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ORIGEN = "https://aulavirtual.itla.edu.do"
PUERTO = 8777
PUERTOS = range(PUERTO, PUERTO + 10)
TOPE = 4 * 1024 * 1024          # 4 MB: plenty for any list of courses

_servidor = None
_hilo = None
_ficha = None
_puerto = None
_buzon = []                      # the last thing received, waiting for the
_cerrojo = threading.Lock()      # screen to pick it up


def _recolector():
    """The collector, with the port and the token already filled in."""
    ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recolector.js")
    with open(ruta, encoding="utf-8") as f:
        codigo = f.read()
    return (codigo.replace("__PUERTO__", str(_puerto or PUERTO))
                  .replace("__FICHA__", _ficha or ""))


def marcador():
    """The "javascript:" the student drags to their bookmarks bar.

    It goes whole inside the bookmark instead of being loaded from the bridge
    because Moodle's content policy may refuse to run a script brought from
    another origin, and then there would be no way for it to run. This way it
    depends on nothing.
    """
    codigo = _recolector()
    # Strip comments and indentation: the bookmark has to fit on one line.
    codigo = re.sub(r"/\*.*?\*/", "", codigo, flags=re.S)
    codigo = re.sub(r"^\s*//.*$", "", codigo, flags=re.M)
    codigo = re.sub(r"\n\s*", " ", codigo)
    codigo = re.sub(r"\s{2,}", " ", codigo).strip()
    from urllib.parse import quote
    return "javascript:" + quote(codigo, safe="")


class _Servidor(ThreadingHTTPServer):
    # Without this, on Windows a port that is already listening can be bound: the
    # server starts happily and receives nothing, because the requests go to
    # whoever bound it first. Better to fail and try the next one.
    allow_reuse_address = False
    daemon_threads = True


class _Manos(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        """Quiet: what matters stays in the assistant's log."""

    # --- helpers ---
    def _cors(self):
        origen = self.headers.get("Origin") or ""
        if origen == ORIGEN:
            self.send_header("Access-Control-Allow-Origin", ORIGEN)
            # Chrome requires this to let a public page talk to a
            # private address like 127.0.0.1.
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

    # --- routes ---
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
        # The body is read first, even before looking at the route or the
        # token. If the request is rejected without consuming it, unread bytes
        # are left in the socket and closing sends an RST: the client sees "connection
        # reset" instead of the 403 that had been written.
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
        # With a plain-text Content-Type the request is "simple": the browser
        # sends it with no preflight and only prevents reading the response. That
        # is why the origin is also checked here and not only in the headers.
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
    """Starts the bridge if it was not running. Returns (port, token).

    It tries several ports in a row because another assistant may be open. If
    none is free the exception is raised: keeping quiet about it would leave a
    bridge that seems to be there and receives nothing.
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
    """Takes the last thing that arrived out of the mailbox, or None. Empties the mailbox."""
    with _cerrojo:
        if not _buzon:
            return None
        ultimo = _buzon[-1]
        _buzon.clear()
    return ultimo
