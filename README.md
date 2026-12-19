# ITLA study assistant

Turns class material (recordings, course documents, pasted chats) into something you can **search,
summarize and ask**, with answers that cite the exact minute or page. Processing happens on your own
computer: recordings, documents and questions are never sent to an external service.

Final degree project (TIA-800), Artificial Intelligence, ITLA, 2026. Author: Cristian Carrera. The
interface, code and [architecture document](ARQUITECTURA.md) are in Spanish.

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
The student signs in as usual and clicks a bookmarklet, which sends the course list to a server on their
own computer (`127.0.0.1`). No password is stored. Syncing twice does not duplicate anything.

**Microsoft Teams.** Reading channel messages needs `ChannelMessage.Read.All`, which requires an ITLA
administrator. The client is written (MSAL, public client without a secret) but **has not been tested
against the real service**. Meanwhile, an exported conversation can be pasted; it is marked as a student
conversation, never as class material.

**Speaker identification.** Measured on two real classes, voice separation gives a silhouette of **0.355
and 0.348**; below 0.50 there is no structure worth trusting. The system therefore does not attribute
quotes to people: a wrong name reads as a fact.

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
| The query does not answer | Ollama is not running, or `ollama pull qwen2.5:7b` is missing |
| The bookmarklet says it sent the data and nothing arrives | Load the downloaded `.json` by hand; usually a browser network policy |
| No free port for the bridge | Another instance is open |
| Very slow | Use the `tiny` model |
| Certificate error on install | An antivirus is inspecting TLS: add its root certificate to a copy of certifi's `cacert.pem` and point `SSL_CERT_FILE` to it |

`ASISTENTE_DATOS` and `ASISTENTE_MODELOS` change where data and models are stored.

## License

MIT, see [LICENSE](LICENSE). Downloaded models keep their own: Whisper (MIT), the multilingual embeddings
(Apache 2.0) and Qwen2.5 (Apache 2.0).
