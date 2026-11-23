# Asistente de estudio del ITLA

Convierte el material de tus clases (las grabaciones, los documentos del aula,
lo que se dijo en un chat) en algo que puedes **buscar, resumir y preguntar**,
con la respuesta citando el minuto o la página exactos.
Todo ocurre en tu computadora: **nada sale del equipo**.

Proyecto Final TIA (TIA-800) · ITLA · Cristian Carrera, [removed]

---

## Qué hace

| | |
|---|---|
| Transcribe una grabación con marcas de tiempo | ✅ |
| Indiza documentos del aula: PDF, Word, PowerPoint | ✅ |
| Organiza tus materias por cuatrimestre, con su docente | ✅ |
| Reconoce solo cuál es el cuatrimestre activo | ✅ |
| Trae tus materias y entregas del Aula Virtual | ⚠️ con un clic tuyo, [ver abajo](#el-aula-virtual) |
| Responde citando la fuente, el punto exacto y la fecha | ✅ |
| Distingue el material de clase de la conversación de un grupo | ✅ |
| Distingue quién habla | ❌ [no de forma fiable](#lo-que-no-hace) |
| Lee Microsoft Teams | ❌ [bloqueado por permisos](#microsoft-teams) |
| Funciona sin conexión después de la primera vez | ✅ |
| Gratis, sin cuentas y sin límite de minutos | ✅ |

**El problema que resuelve.** Las clases del ITLA se graban en Teams, pero
quedan como un vídeo sin transcripción ni índice. El material del aula queda
repartido en PDF sueltos. Encontrar una instrucción de tres minutos obliga a
volver a reproducir media hora. Esto lo vuelve consultable.

---

## Instalación

**Antes de empezar:**

1. **Python 3.11 o posterior** — <https://www.python.org>
2. **Ollama** — <https://ollama.com>, y después, una sola vez:
   ```
   ollama pull qwen2.5:7b
   ```
3. **Espacio**: unos 6 GB libres (modelos incluidos) y 8 GB de memoria.

No hace falta instalar FFmpeg: el decodificador viene dentro del paquete.
No hace falta tarjeta gráfica.

**Luego:** descarga la carpeta y haz doble clic en **`Asistente.bat`**.

La primera vez crea su propio entorno, instala las dependencias y descarga los
modelos. Tarda unos minutos y necesita conexión. A partir de la segunda vez
arranca en menos de un minuto y funciona sin internet.

El entorno **no** se crea dentro de esta carpeta, sino en
`%LOCALAPPDATA%\asistente-estudio\entorno`, por el mismo motivo que los datos y
los modelos: son varios gigabytes de archivos que se regeneran solos, y una
carpeta sincronizada con la nube no es sitio para ellos. Si ya tenías un entorno
en `.venv` o en `%USERPROFILE%\.venvs\asistente`, lo reutiliza.

---

## Uso

El navegador se abre solo en `http://localhost:8501`.

- **Panel** — lo que vence, las materias del cuatrimestre y lo último
  incorporado.
- **Materias** — todo lo que has cursado, periodo a periodo. Dentro de cada
  una, su material y sus entregas.
- **Consultar** — escribe la pregunta como se te ocurra. La respuesta se
  redacta solo con lo que hay indizado, y cada afirmación lleva su fuente.
  Pulsa la marca y se abre por ese punto.
- **Incorporar** — una grabación (tarda minutos) o un documento (tarda
  segundos).
- **Conexiones** — el Aula Virtual y Teams.

**Cuánto tarda.** En una portátil sin tarjeta gráfica, el modelo `base`
transcribe una clase de media hora en unos pocos minutos. Un documento entra en
segundos. **Una respuesta tarda entre 75 y 90 segundos**, que es lo que cuesta
`qwen2.5:7b` en CPU.

**Si no hay nada sobre lo que preguntas**, el asistente lo dice. No inventa: una
respuesta que no cite ningún pasaje no se muestra.

---

## El Aula Virtual

El aula está protegida por Cloudflare con una regla que **bloquea el acceso
automático**. Comprobado el 14 de noviembre de 2026: la API de Moodle, el
scraping y la automatización del navegador reciben 403, incluso con la sesión
ya iniciada. Saltarse esa protección no es una opción.

Así que lo hace el estudiante, con un clic:

1. En **Conexiones**, arrastra el botón a tu barra de favoritos. Una sola vez.
2. Abre el Aula Virtual e inicia sesión como siempre.
3. En **Mis cursos**, pulsa ese marcador.
4. Vuelve al asistente: las materias están ahí, con su cuatrimestre deducido de
   las fechas de cada curso.

No se guarda ninguna contraseña, no se elude ningún control y no se pide nada
que no puedas ver pulsando por tu cuenta. Si tu navegador no deja que una
página hable con tu propio equipo, el marcador te descarga un `.json` y lo
cargas a mano: es exactamente lo mismo.

Sincronizar dos veces no duplica nada. Una materia que el aula deja de listar
pasa a «concluida»; no se borra.

---

## Microsoft Teams

**No se puede activar todavía, y no es cosa del programa.** Leer los mensajes
de un canal necesita el permiso `ChannelMessage.Read.All`, que exige el
consentimiento de un administrador del ITLA, y además hay que registrar una
aplicación en el inquilino `itla.edu.do`, que un estudiante no puede hacer.

El cliente está escrito y completo (MSAL, cliente público sin secreto, permisos
mínimos, token en el llavero del sistema), pero **no está probado contra el
servicio real**, porque sin ese registro no hay forma de probarlo.

Lo que haría falta pedirle a quien administre el inquilino está en la pantalla
de Conexiones y en la cabecera de `conectores/teams.py`.

**Mientras tanto** puedes pegar una conversación exportada. Entra marcada como
conversación entre estudiantes, nunca como material de clase.

---

## Lo que no hace

**No sabe quién habla.** Medida sobre dos clases reales, la separación de voces
da una silueta de **0,355 y 0,348**, cuando por debajo de 0,50 no hay
estructura en la que confiar: lo que esas firmas agrupan es el nivel de
grabación y el ruido de fondo, no las personas. El sistema **no atribuye**: la
transcripción sale con sus minutos y sin nombres, y la clase aparece como
«voces sin separar». Un nombre equivocado se lee como un hecho.

Para resolverlo harían falta representaciones de voz entrenadas para ello
(ECAPA, x-vectors) o aceptar la dependencia con cuenta de pyannote.

**No hace reconocimiento óptico.** Un PDF escaneado sin capa de texto se
rechaza diciéndolo.

**No responde en segundos.** Entre 75 y 90, en CPU.

---

## Cómo está hecho

```
Interfaz (Streamlit)        Conectores
   │                           │  campus.py  (aula virtual, por el puente)
   │                           │  teams.py   (Microsoft Graph)
   │                           ▼
   ├── canal de procesamiento ──► D1 corpus  ──┐
   │   audio → transcripción →      D2 índice ─┤
   │   hablantes → indización                  │
   │   documentos → indización                 ▼
   └── canal de consulta ◄────────── recuperación → respuesta
```

| Archivo | Qué hace |
|---|---|
| `asistente/audio.py` | Extrae la pista y la remuestrea a 16 kHz (PyAV) |
| `asistente/transcripcion.py` | Whisper vía faster-whisper, con marcas de tiempo |
| `asistente/hablantes.py` | Diarización, y cuándo negarse a atribuir |
| `asistente/documentos.py` | Texto de PDF, Word, PowerPoint y HTML |
| `asistente/indice.py` | Agrupa en fragmentos y los vectoriza |
| `asistente/almacen.py` | **El único** que toca D1 (SQLite) y D2 (ChromaDB) |
| `asistente/recuperacion.py` | Busca, filtra por materia y ordena por autoridad |
| `asistente/respuesta.py` | Redacta con el modelo local y valida las citas |
| `conectores/puente.py` | El servidor local que recibe lo del navegador |
| `conectores/recolector.js` | Lo que corre en la página del aula |
| `interfaz/estilo.py` | El sistema de diseño: colores, piezas, reglas |

**Regla que no se rompe:** `interfaz/` importa de `asistente/`, nunca al revés;
`conectores/` también, y nunca de `interfaz/`. Nadie abre los almacenes salvo
`almacen.py`.

Las decisiones de diseño y por qué se tomaron están en
[ARQUITECTURA.md](ARQUITECTURA.md).

### Técnicas de IA empleadas

| Etapa | Técnica |
|---|---|
| Reconocimiento del habla | Modelo profundo codificador-decodificador (Whisper) |
| Separación de hablantes | Firma espectral por turno y agrupamiento jerárquico |
| Indización | Representación vectorial del texto (embeddings multilingües) |
| Recuperación | Búsqueda por similitud, vecinos más próximos en coseno |
| Ordenación | Reordenado por autoridad y vigencia de la fuente |
| Respuesta | Generación aumentada por recuperación (RAG) con cita obligatoria |

---

## Pruebas

```
pip install -r requirements-dev.txt
pytest pruebas -q
```

59 pruebas, sin red y sin aula: el modelo académico, la deduplicación de
materias, el histórico, los filtros del índice, la seguridad del puente, la
extracción de documentos, la unidad con la que se cita cada formato y qué
reglas recibe el modelo según lo que haya en el contexto.

---

## Problemas frecuentes

| Síntoma | Qué pasa |
|---|---|
| «Falta el modelo y no se pudo descargar» | La primera vez necesitas conexión |
| La consulta no responde | Ollama no está en marcha, o falta `ollama pull qwen2.5:7b` |
| «Esa grabación ya está incorporada» | El sistema compara una huella y no duplica |
| El marcador dice que envió y aquí no llega nada | Usa el `.json` que te descarga. Suele ser la política de red del navegador |
| «No hay ningún puerto libre para el puente» | Tienes otro asistente abierto |
| Va muy lento | Usa el modelo `tiny`, o deja la transcripción corriendo y vuelve luego |
| Error de certificado al instalar | Un antivirus está inspeccionando el TLS. Exporta su certificado raíz, añádelo a una copia del `cacert.pem` de `certifi` y apunta ahí `SSL_CERT_FILE` y `REQUESTS_CA_BUNDLE` |
| «Unrecognized model … `model_type`» | Los archivos del modelo son enlaces colgando. Borra `modelos/` y deja que se descargue |

**Dónde guarda las cosas.** Por omisión, dentro de la carpeta del programa.
Pero si el programa vive en una carpeta sincronizada con OneDrive, Dropbox,
Google Drive o iCloud, los datos y los modelos se apartan a
`%LOCALAPPDATA%\asistente-estudio`, porque nadie quiere subir a la nube un
gigabyte de modelos y las grabaciones enteras.

Para forzar otra ubicación: `ASISTENTE_DATOS`. Para compartir los modelos entre
instalaciones: `ASISTENTE_MODELOS`.

---

## Sobre alojarlo en un servidor

No se hace, y no es por recursos. La promesa del sistema es que ninguna
grabación sale del equipo, y el puente del Aula Virtual envía a `127.0.0.1`:
en un servidor no habría nada escuchando ahí y la sincronización dejaría de
existir. Además, `qwen2.5:7b` son unos 5 GB de memoria.

Si aun así hubiera que alojarlo, habría que cambiar tres cosas: el modelo de
lenguaje por una API, la sincronización por una integración autorizada por el
ITLA, y la promesa de privacidad por otra que fuera cierta.

---

## Licencia

MIT. Los modelos que descarga conservan la suya: Whisper (MIT), los embeddings
multilingües (Apache 2.0) y Qwen2.5 (Apache 2.0).
