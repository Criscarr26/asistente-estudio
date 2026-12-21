# ITLA study assistant

Turns class material (recordings, course documents, pasted chats) into something you can **search,
summarize and ask**, with answers that cite the exact minute or page. Processing happens on your own
computer: recordings, documents and questions are never sent to an external service.

Final degree project (TIA-800), Artificial Intelligence, ITLA, 2026. Author: Cristian Carrera. The
interface is in Spanish for ITLA students and the code uses Spanish identifiers; code comments, docstrings
and the [architecture decisions](ARCHITECTURE.md) are in English.

It is free, needs no account and has no limit of minutes.

**The problem.** ITLA classes are recorded in Teams but stay as video, without transcript or index, and
course material is scattered across PDFs. Finding a three-minute instruction means replaying half an hour.

## What it does

| Feature | Status |
|---|---|
| Transcribes recordings with timestamps | Yes |
| Indexes PDF, Word, PowerPoint and HTML | Yes |
| Organizes courses by term and detects the active one | Yes |
| Answers citing source, exact point and date | Yes |
| Separates class material from student conversations | Yes |
| Works offline after the first run | Yes |
| Imports courses and assignments from the virtual campus | With one click from the student |
| Identifies who is speaking | No: not reliable (see below) |
| Reads Microsoft Teams | No: needs administrator consent |

## Installation

1. **Python 3.11+**
2. **[Ollama](https://ollama.com)**, then once: `ollama pull qwen2.5:7b`
3. About 6 GB of free disk and 8 GB of RAM. No GPU and no FFmpeg needed.

Download the folder and double-click **`Asistente.bat`**. The first run creates its own environment in
`%LOCALAPPDATA%\asistente-estudio`, installs dependencies and downloads the models. From the second run on
it starts in under a minute and works offline. It opens at `http://localhost:8501`.

The environment is created outside the program folder because it is several gigabytes of files that can be
generated again. If you already have one in `.venv` or `%USERPROFILE%\.venvs\asistente`, it is reused.

## Usage

- **Panel**: what is due, the courses of the term and the latest material added.
- **Materias** (courses): everything you have taken, term by term, with its material and assignments.
- **Consultar** (ask): write the question in your own words. The answer uses only the indexed material, every
  statement carries its source, and a click on the mark opens the source at that point.
- **Incorporar** (add): a recording, which takes minutes, or a document, which takes seconds.
- **Conexiones** (connections): the virtual campus and Teams.

**Speed.** On a laptop without a GPU, the `base` model transcribes a half-hour class in a few minutes, and
an answer takes **75 to 90 seconds**, which is what `qwen2.5:7b` costs on a CPU. If nothing in the material
answers the question, the assistant says so: an answer that cites no passage is not shown.

## How it is built

```
Interface (Streamlit)       Connectors
   |                           |  campus.py  (virtual campus, through a local bridge)
   |                           |  teams.py   (Microsoft Graph)
   |                           v
   |-- processing channel ----> D1 corpus  --+
   |   audio -> transcription ->  D2 index  --+
   |   documents -> indexing                  |
   |                                          v
   +-- query channel <---------- retrieval -> answer
```

| File | What it does |
|---|---|
| `asistente/audio.py` | Extracts the audio track and resamples it to 16 kHz (PyAV) |
| `asistente/transcripcion.py` | Whisper through faster-whisper, with timestamps |
| `asistente/hablantes.py` | Speaker separation, and when to refuse to attribute |
| `asistente/documentos.py` | Text of PDF, Word, PowerPoint and HTML |
| `asistente/indice.py` | Groups the text in fragments and turns them into vectors |
| `asistente/almacen.py` | The only one that touches SQLite and ChromaDB |
| `asistente/recuperacion.py` | Searches, filters by course and orders by authority |
| `asistente/respuesta.py` | Writes the answer with the local model and validates the citations |
| `conectores/puente.py` | Local server that receives the data from the browser |
| `conectores/recolector.js` | What runs in the page of the virtual campus |
| `interfaz/estilo.py` | Design system: colors, pieces and rules |

| Stage | Technique |
|---|---|
| Speech recognition | Whisper through faster-whisper |
| Indexing | Multilingual text embeddings stored in ChromaDB |
| Retrieval | Nearest neighbors by cosine similarity |
| Ranking | Re-ordering by source authority and recency |
| Answer | Retrieval-augmented generation with mandatory citations |
| Speaker separation | Spectral signature per turn and hierarchical clustering (kept only as an experiment) |

Only `almacen.py` touches the stores (SQLite and ChromaDB), and `interfaz/` imports from `asistente/`,
never the other way around.

## Integrations and their limits

**Virtual campus.** The campus blocks automated access, and bypassing that protection is not an option.
Checked on November 14, 2026: the Moodle API, scraping and browser automation receive a 403 from Cloudflare,
even with a signed-in session. So the student does it:

1. In **Conexiones**, drag the button to the bookmarks bar (only once).
2. Open the virtual campus and sign in as usual.
3. In **Mis cursos**, click the bookmark. It sends the course list to a server on your own computer (`127.0.0.1`).
4. Go back to the assistant: the courses are there, with the term deduced from the dates of each one.

No password is stored, and nothing is requested that the student cannot see by clicking. If the browser does not
let a page talk to the computer, the bookmark downloads a `.json` that can be loaded by hand. Syncing twice does
not duplicate anything; a course that the campus no longer lists is marked as finished, not deleted.

**Microsoft Teams.** Reading channel messages needs `ChannelMessage.Read.All`, which requires an ITLA
administrator. The client is written (MSAL, public client without a secret) but **has not been tested
against the real service**, because a student cannot register an application in the ITLA tenant. What has to be
requested is on the connections screen and in the header of `conectores/teams.py`. Meanwhile, an exported conversation can be pasted; it is marked as a student
conversation, never as class material.

**Speaker identification.** Measured on two real classes, voice separation gives a silhouette of **0.355
and 0.348**; below 0.50 there is no structure worth trusting. The system therefore does not attribute
quotes to people: a wrong name reads as a fact. What those signatures group is the recording level and the
background noise. Solving it would need voice representations trained for the task (ECAPA, x-vectors) or
pyannote, which requires an account.

**No OCR.** A scanned PDF without a text layer is rejected with a message.

**Network use.** The internet is used to install dependencies and download models on the first run, and by
the Teams connector if it is ever configured.

## Tests

```
pip install -r requirements-dev.txt
pytest pruebas -q
```

62 tests, without network access or the campus (one is skipped unless `ASISTENTE_REPORTE_PRUEBA` points
to a real Word document): the academic model, course deduplication, index filters,
bridge security, document extraction and citation units per format.

## Troubleshooting

| Symptom | Cause |
|---|---|
| "Falta el modelo y no se pudo descargar" | The first run needs an internet connection |
| "Esa grabación ya está incorporada" | The system compares a fingerprint and does not duplicate |
| "Unrecognized model … `model_type`" | The model files are broken links: delete `modelos/` and let it download again |
| The query does not answer | Ollama is not running, or `ollama pull qwen2.5:7b` is missing |
| The bookmarklet says it sent the data and nothing arrives | Load the downloaded `.json` by hand; usually a browser network policy |
| No free port for the bridge | Another instance is open |
| Very slow | Use the `tiny` model |
| Certificate error on install | An antivirus is inspecting TLS: add its root certificate to a copy of certifi's `cacert.pem` and point `SSL_CERT_FILE` to it |

**Where it stores things.** By default, inside the program folder. If that folder is synchronized with OneDrive,
Dropbox, Google Drive or iCloud, data and models go to `%LOCALAPPDATA%\asistente-estudio`, so that whole recordings
and a gigabyte of models are not uploaded to the cloud. `ASISTENTE_DATOS` changes the location of the data, and
`ASISTENTE_MODELOS` shares the models between installations.

## Why it is not hosted on a server

It is not a matter of resources. The promise of the system is that no recording leaves the computer, and the campus
bridge sends to `127.0.0.1`, where a server would have nothing listening. Hosting it would mean changing three
things: the language model for an API, the synchronization for an integration authorized by ITLA, and the privacy
promise for another one that was true.

## License

MIT, see [LICENSE](LICENSE). Downloaded models keep their own: Whisper (MIT), the multilingual embeddings
(Apache 2.0) and Qwen2.5 (Apache 2.0).
