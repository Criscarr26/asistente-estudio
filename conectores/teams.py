# -*- coding: utf-8 -*-
"""Microsoft Teams por Microsoft Graph.

Lo que se comprobo, y en que estado queda
-----------------------------------------
El dominio itla.edu.do es un inquilino de Entra ID gestionado (no federado),
con identificador 9156d3bf-d39d-42cb-abf6-b7deca4a0892. Comprobado el
14/11/2026 contra el documento de descubrimiento OpenID del propio inquilino.
Hasta ahi, todo correcto: la autenticacion es la estandar de Microsoft y este
modulo la implementa entera.

El obstaculo esta despues, en los permisos, y no es de programacion:

  - Leer los mensajes de un canal de equipo necesita el permiso delegado
    ChannelMessage.Read.All, que exige consentimiento de un administrador del
    inquilino. Un estudiante no puede concederselo a si mismo.
  - Ademas hace falta registrar una aplicacion en el inquilino del ITLA. El
    registro de aplicaciones suele estar restringido a los administradores en
    los inquilinos educativos.

De modo que la integracion no se puede dar por funcionando: no esta probada
contra el servicio real porque no hay forma de probarla sin que el ITLA
registre la aplicacion y apruebe los permisos. Lo que hay aqui es el cliente
completo y correcto, listo para el dia que exista ese registro, y un camino
alternativo que si funciona hoy sin pedirle nada a nadie.

Lo que hace falta para activarlo (para quien administre el inquilino)
---------------------------------------------------------------------
1. Registrar una aplicacion en Entra ID como cliente publico (sin secreto),
   con el URI de redireccion http://localhost para el flujo de escritorio.
2. Concederle estos permisos DELEGADOS, de menor a mayor alcance, y nada mas:
       User.Read                 el perfil del propio estudiante
       Team.ReadBasic.All        a que equipos pertenece
       Channel.ReadBasic.All     que canales tienen esos equipos
       ChannelMessage.Read.All   los mensajes de esos canales
       Chat.Read                 sus conversaciones
3. Dar el consentimiento de administrador.
4. Poner el identificador de la aplicacion en la variable de entorno
   ASISTENTE_TEAMS_APP, o escribirlo en la pantalla de Conexiones.

Ni aqui ni en ningun otro sitio del proyecto hay un secreto de cliente: es un
cliente publico, que es lo que corresponde a una aplicacion de escritorio, y
los secretos no se pueden guardar en algo que se instala en el equipo del
usuario. Lo unico que se conserva es el token, y va al llavero del sistema
operativo.

El camino que si funciona hoy
-----------------------------
Mientras no haya registro, el estudiante puede exportar una conversacion de
Teams y cargarla. Lo que entra por ahi se marca como autoridad «estudiante» o
«docente» segun quien escribiera, nunca como «oficial», porque un mensaje de
chat no es material de clase y la respuesta tiene que poder distinguirlo.
"""
import datetime
import json
import os
import re

from asistente import almacen

INQUILINO = "9156d3bf-d39d-42cb-abf6-b7deca4a0892"
AUTORIDAD = "https://login.microsoftonline.com/" + INQUILINO
GRAFO = "https://graph.microsoft.com/v1.0"

# Lo minimo para lo que el asistente hace. Pedir mas seria pedir de mas.
PERMISOS = ["User.Read", "Team.ReadBasic.All", "Channel.ReadBasic.All",
            "ChannelMessage.Read.All", "Chat.Read"]

# Los que exigen consentimiento de administrador, para poder decirlo claro en
# la pantalla en vez de soltar un error de Microsoft sin traducir.
NECESITAN_ADMIN = ("ChannelMessage.Read.All", "Chat.Read")

LLAVERO = ("asistente-estudio", "teams")


class TeamsNoConfigurado(Exception):
    """No hay aplicacion registrada todavia."""


class TeamsSinPermiso(Exception):
    """El inquilino no ha aprobado los permisos."""


def id_aplicacion():
    return (os.environ.get("ASISTENTE_TEAMS_APP") or "").strip() or None


def configurado():
    return bool(id_aplicacion())


# --- llavero ---------------------------------------------------------------
def _guardar_token(dato):
    """El token al llavero del sistema. Nunca a la base ni a un archivo."""
    try:
        import keyring
        keyring.set_password(LLAVERO[0], LLAVERO[1], dato)
        return True
    except Exception as e:
        almacen.anotar("teams: sin llavero disponible (%s); la sesion no se "
                       "conserva entre arranques" % type(e).__name__)
        return False


def _leer_token():
    try:
        import keyring
        return keyring.get_password(LLAVERO[0], LLAVERO[1])
    except Exception:
        return None


def olvidar():
    """Cierra la sesion: borra el token del llavero y el estado guardado."""
    try:
        import keyring
        keyring.delete_password(LLAVERO[0], LLAVERO[1])
    except Exception:
        pass
    almacen.fijar_conexion("teams", "sin_conectar", detalle=None)


# --- autenticacion ---------------------------------------------------------
def _cliente():
    try:
        import msal
    except ImportError:
        raise TeamsNoConfigurado(
            "Falta la biblioteca msal. Instálela con «pip install msal keyring».")
    app_id = id_aplicacion()
    if not app_id:
        raise TeamsNoConfigurado(
            "No hay ninguna aplicación registrada. Lea la cabecera de "
            "conectores/teams.py: hace falta que el ITLA registre una y apruebe "
            "los permisos.")

    cache = msal.SerializableTokenCache()
    guardado = _leer_token()
    if guardado:
        try:
            cache.deserialize(guardado)
        except Exception:
            pass
    return msal.PublicClientApplication(app_id, authority=AUTORIDAD,
                                        token_cache=cache), cache


def iniciar_sesion(mostrar_codigo):
    """Arranca el flujo de codigo de dispositivo.

    Se usa este y no el de navegador porque es el unico que no necesita abrir
    un servidor de redireccion ni depender de que el navegador pueda volver a
    la aplicacion. «mostrar_codigo» recibe el mensaje que hay que ensenar al
    estudiante: el nunca escribe su contrasena aqui dentro, la escribe en la
    pagina de Microsoft.
    """
    app, cache = _cliente()
    flujo = app.initiate_device_flow(scopes=PERMISOS)
    if "user_code" not in flujo:
        raise TeamsSinPermiso(
            "Microsoft no dejó empezar la sesión: %s. Lo más probable es que la "
            "aplicación no tenga aprobados los permisos que necesita."
            % flujo.get("error_description", "sin detalle"))
    mostrar_codigo(flujo["message"])
    r = app.acquire_token_by_device_flow(flujo)
    return _tras_entrar(r, cache)


def _tras_entrar(r, cache):
    if "access_token" not in r:
        error = r.get("error_description") or r.get("error") or "sin detalle"
        if "consent" in error.lower() or "AADSTS65001" in error:
            almacen.fijar_conexion("teams", "sin_permiso", detalle=error[:200])
            raise TeamsSinPermiso(
                "El inquilino del ITLA no ha aprobado los permisos que esta "
                "aplicación necesita (%s). Hace falta que un administrador los "
                "conceda." % ", ".join(NECESITAN_ADMIN))
        almacen.fijar_conexion("teams", "error", detalle=error[:200])
        raise TeamsSinPermiso("No se pudo iniciar sesión: %s" % error)

    if cache.has_state_changed:
        _guardar_token(cache.serialize())
    quien = (r.get("id_token_claims") or {}).get("preferred_username")
    almacen.fijar_conexion("teams", "conectado", cuenta=quien,
                           detalle="permisos: " + ", ".join(PERMISOS))
    return quien


def _token():
    """El token de acceso, renovado en silencio si hace falta."""
    app, cache = _cliente()
    cuentas = app.get_accounts()
    if not cuentas:
        raise TeamsSinPermiso("No hay ninguna sesión iniciada con Microsoft.")
    r = app.acquire_token_silent(PERMISOS, account=cuentas[0])
    if not r or "access_token" not in r:
        almacen.fijar_conexion("teams", "caducado",
                               detalle="hay que volver a iniciar sesión")
        raise TeamsSinPermiso("La sesión de Microsoft caducó. Vuelva a entrar.")
    if cache.has_state_changed:
        _guardar_token(cache.serialize())
    return r["access_token"]


# --- lectura ---------------------------------------------------------------
def _pedir(ruta, parametros=None):
    import urllib.error
    import urllib.parse
    import urllib.request

    url = GRAFO + ruta
    if parametros:
        url += "?" + urllib.parse.urlencode(parametros)
    pet = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + _token(),
        "Accept": "application/json"})
    try:
        with urllib.request.urlopen(pet, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "replace")[:300]
        if e.code in (401, 403):
            almacen.fijar_conexion("teams", "sin_permiso", detalle=cuerpo)
            raise TeamsSinPermiso(
                "Microsoft Graph respondió %d: no hay permiso para leer eso. "
                "Casi siempre significa que falta el consentimiento de "
                "administrador para %s." % (e.code, ", ".join(NECESITAN_ADMIN)))
        raise


def equipos():
    """Los equipos a los que pertenece el estudiante."""
    return [{"id": t["id"], "nombre": t.get("displayName") or ""}
            for t in _pedir("/me/joinedTeams").get("value", [])]


def canales(equipo_id):
    return [{"id": c["id"], "nombre": c.get("displayName") or ""}
            for c in _pedir("/teams/%s/channels" % equipo_id).get("value", [])]


def mensajes(equipo_id, canal_id, cuantos=50):
    """Los mensajes de un canal, ya limpios de HTML."""
    datos = _pedir("/teams/%s/channels/%s/messages" % (equipo_id, canal_id),
                   {"$top": min(cuantos, 50)})
    return [_mensaje(m) for m in datos.get("value", []) if _mensaje(m)]


def _mensaje(m):
    cuerpo = ((m.get("body") or {}).get("content") or "")
    texto = re.sub(r"<[^>]+>", " ", cuerpo)
    import html
    texto = re.sub(r"\s+", " ", html.unescape(texto)).strip()
    if not texto:
        return None
    de = ((m.get("from") or {}).get("user") or {})
    return {"id": m.get("id"),
            "autor": de.get("displayName") or "",
            "fecha": (m.get("createdDateTime") or "")[:19].replace("T", " "),
            "texto": texto,
            "url": m.get("webUrl")}


# --- lo que entra al corpus ------------------------------------------------
def a_fuente(asignatura_id, titulo, mensajes_, docentes=()):
    """Convierte una conversacion en texto indizable, sin inventar nada.

    Cada mensaje conserva quien lo escribio y cuando, porque eso es lo que
    permite a la respuesta decir «lo dijo la profesora el 7 de noviembre» en
    vez de dar por buena la version de un companero. Un mensaje escrito por
    alguien de la lista de docentes vale como «docente»; el resto, como
    «estudiante». Nunca como «oficial»: lo oficial es el aula, no el chat.
    """
    docentes = {d.strip().lower() for d in docentes if d and d.strip()}
    de_docente = any((m.get("autor") or "").lower() in docentes for m in mensajes_)
    cuerpo = "\n".join(
        "[%s] %s: %s" % (m.get("fecha") or "sin fecha", m.get("autor") or "alguien",
                         m["texto"])
        for m in mensajes_ if m.get("texto"))
    return {"titulo": titulo,
            "tipo": "mensaje",
            "autoridad": "docente" if de_docente else "estudiante",
            "texto": cuerpo,
            "fecha": (mensajes_[-1].get("fecha") if mensajes_ else None),
            "asignatura_id": asignatura_id}


# --- camino alternativo: una exportacion cargada a mano --------------------
def leer_exportacion(texto):
    """Interpreta una conversacion de Teams copiada o exportada.

    Admite el JSON que devuelve Graph y tambien el texto pegado tal cual desde
    la ventana de Teams, que es lo que un estudiante puede conseguir hoy sin
    pedirle permisos a nadie. No adivina: lo que no encaje se descarta, porque
    un mensaje mal atribuido es peor que un mensaje que falta.
    """
    texto = (texto or "").strip()
    if not texto:
        return []

    if texto.startswith("{") or texto.startswith("["):
        try:
            datos = json.loads(texto)
        except ValueError:
            return []
        crudos = datos.get("value", []) if isinstance(datos, dict) else datos
        return [m for m in (_mensaje(x) for x in crudos if isinstance(x, dict)) if m]

    # Texto pegado. Teams lo da como «Nombre  10:32» y debajo el mensaje.
    cabecera = re.compile(
        r"^(?P<autor>[^\d\n][^\n]{1,60}?)\s{2,}"
        r"(?P<fecha>(?:\d{1,2}/\d{1,2}/\d{2,4}\s+)?\d{1,2}:\d{2}(?:\s*[ap]\.?\s?m\.?)?)\s*$",
        re.I)
    salida, actual = [], None
    for linea in texto.splitlines():
        m = cabecera.match(linea.strip())
        if m:
            if actual and actual["texto"]:
                salida.append(actual)
            actual = {"autor": m.group("autor").strip(), "fecha": m.group("fecha"),
                      "texto": "", "id": None, "url": None}
        elif actual is not None and linea.strip():
            actual["texto"] = (actual["texto"] + " " + linea.strip()).strip()
    if actual and actual["texto"]:
        salida.append(actual)
    return salida


def estado():
    """Lo que la pantalla de Conexiones necesita saber, sin llamar a Microsoft."""
    guardado = almacen.estado_conexion("teams")
    return {"configurado": configurado(),
            "inquilino": INQUILINO,
            "permisos": PERMISOS,
            "necesitan_admin": list(NECESITAN_ADMIN),
            "estado": guardado.get("estado", "sin_conectar"),
            "cuenta": guardado.get("cuenta"),
            "detalle": guardado.get("detalle"),
            "sincronizado": guardado.get("sincronizado"),
            "hay_sesion": bool(_leer_token())}
