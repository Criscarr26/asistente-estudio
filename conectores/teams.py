# -*- coding: utf-8 -*-
"""Microsoft Teams through Microsoft Graph.

What was checked, and the state it is left in
---------------------------------------------
The itla.edu.do domain is a managed (not federated) Entra ID tenant, with
identifier 9156d3bf-d39d-42cb-abf6-b7deca4a0892. Checked on 11/14/2026
against the tenant's own OpenID discovery document. Up to that point,
everything is fine: authentication is Microsoft's standard one and this
module implements it in full.

The obstacle comes later, in the permissions, and it is not a programming one:

  - Reading the messages of a team channel needs the delegated permission
    ChannelMessage.Read.All, which requires consent from a tenant
    administrator. A student cannot grant it to themselves.
  - An application also has to be registered in ITLA's tenant. App
    registration is usually restricted to administrators in education
    tenants.

So the integration cannot be considered working: it has not been tested
against the real service because there is no way to test it without ITLA
registering the application and approving the permissions. What is here is
the complete and correct client, ready for the day that registration exists,
and an alternative path that does work today without asking anyone for
anything.

What is needed to turn it on (for whoever administers the tenant)
-----------------------------------------------------------------
1. Register an application in Entra ID as a public client (no secret), with
   the redirect URI http://localhost for the desktop flow.
2. Grant it these DELEGATED permissions, from narrowest to widest scope, and
   nothing else:
       User.Read                 the student's own profile
       Team.ReadBasic.All        which teams they belong to
       Channel.ReadBasic.All     which channels those teams have
       ChannelMessage.Read.All   the messages in those channels
       Chat.Read                 their conversations
3. Give administrator consent.
4. Put the application identifier in the ASISTENTE_TEAMS_APP environment
   variable, or type it on the Connections screen.

Neither here nor anywhere else in the project is there a client secret: it
is a public client, which is what fits a desktop application, and secrets
cannot be kept in something installed on the user's computer. The only thing
kept is the token, and it goes to the operating system's keyring.

The path that does work today
-----------------------------
Until there is a registration, the student can export a Teams conversation
and load it. What comes in that way is marked with authority "estudiante" or
"docente" depending on who wrote it, never "oficial", because a chat message
is not class material and the answer has to be able to tell them apart.
"""
import datetime
import json
import os
import re

from asistente import almacen

INQUILINO = "9156d3bf-d39d-42cb-abf6-b7deca4a0892"
AUTORIDAD = "https://login.microsoftonline.com/" + INQUILINO
GRAFO = "https://graph.microsoft.com/v1.0"

# The minimum for what the assistant does. Asking for more would be asking too much.
PERMISOS = ["User.Read", "Team.ReadBasic.All", "Channel.ReadBasic.All",
            "ChannelMessage.Read.All", "Chat.Read"]

# The ones that require administrator consent, so it can be said clearly on
# the screen instead of dumping an untranslated Microsoft error.
NECESITAN_ADMIN = ("ChannelMessage.Read.All", "Chat.Read")

LLAVERO = ("asistente-estudio", "teams")


class TeamsNoConfigurado(Exception):
    """No application is registered yet."""


class TeamsSinPermiso(Exception):
    """The tenant has not approved the permissions."""


def id_aplicacion():
    return (os.environ.get("ASISTENTE_TEAMS_APP") or "").strip() or None


def configurado():
    return bool(id_aplicacion())


# --- keyring ---------------------------------------------------------------
def _guardar_token(dato):
    """The token goes to the system keyring. Never to the database or a file."""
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
    """Signs out: deletes the token from the keyring and the saved status."""
    try:
        import keyring
        keyring.delete_password(LLAVERO[0], LLAVERO[1])
    except Exception:
        pass
    almacen.fijar_conexion("teams", "sin_conectar", detalle=None)


# --- authentication --------------------------------------------------------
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
    """Starts the device code flow.

    This one is used and not the browser flow because it is the only one that
    does not need to open a redirect server or depend on the browser being able
    to return to the application. "mostrar_codigo" receives the message that
    has to be shown to the student: they never type their password in here,
    they type it on Microsoft's page.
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
    """The access token, silently renewed if needed."""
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


# --- reading ---------------------------------------------------------------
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
    """The teams the student belongs to."""
    return [{"id": t["id"], "nombre": t.get("displayName") or ""}
            for t in _pedir("/me/joinedTeams").get("value", [])]


def canales(equipo_id):
    return [{"id": c["id"], "nombre": c.get("displayName") or ""}
            for c in _pedir("/teams/%s/channels" % equipo_id).get("value", [])]


def mensajes(equipo_id, canal_id, cuantos=50):
    """A channel's messages, already cleaned of HTML."""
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


# --- what goes into the corpus ---------------------------------------------
def a_fuente(asignatura_id, titulo, mensajes_, docentes=()):
    """Turns a conversation into indexable text, without inventing anything.

    Each message keeps who wrote it and when, because that is what lets the
    answer say "the teacher said it on November 7" instead of taking a
    classmate's version as good. A message written by someone on the teacher
    list counts as "docente"; the rest as "estudiante". Never as "oficial":
    what is official is the virtual classroom, not the chat.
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


# --- alternative path: an export loaded by hand ----------------------------
def leer_exportacion(texto):
    """Reads a copied or exported Teams conversation.

    It accepts the JSON Graph returns and also the text pasted as-is from the
    Teams window, which is what a student can get today without asking anyone
    for permissions. It does not guess: whatever does not fit is discarded,
    because a misattributed message is worse than a missing one.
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

    # Pasted text. Teams gives it as «Name  10:32» with the message underneath.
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
    """What the Connections screen needs to know, without calling Microsoft."""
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
