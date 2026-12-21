# Architecture decisions

This is not a description of the system (the README covers that) but a
record of the decisions that cost something and the reason for each. It is
ordered by importance, not by date.

The code uses Spanish identifiers because the project was built for ITLA
students; they appear here exactly as they are written in the code, with an
English gloss where it helps.

---

## 1. The course stops being a text column

**Before.** A single `clases` (classes) table with a free-text `asignatura`
(course) column, typed by hand when each recording was added.

**The problem.** It tied the assistant to whatever someone had typed and to
a single term. There was no way to know which courses are active or who
teaches them, or to separate this term from the previous one. Two
recordings of the same course with the name spelled differently were two
courses.

**Now.**

```
periodo  1--N  asignatura  1--N  fuente  1--N  fragmento
(term)         (course)          (source)      (chunk)
```

A **source** is anything an answer can come from: a recorded class, a
document from the virtual classroom, an announcement, an assignment brief
or a message. They are all indexed and cited the same way. Two fields set
them apart:

- `tipo` (type) — what it is (`clase`, `documento`, `anuncio`, `tarea`,
  `mensaje`: class, document, announcement, assignment, message).
- `autoridad` (authority) — how much it counts (`oficial`, `docente`,
  `estudiante`: official, teacher, student).

**On avoiding duplicates.** A course's identity is its course id in the
virtual classroom when there is one, and its name within the term when
there is not. These are two partial unique indexes in SQLite, not a check
in Python, because the rule has to hold even if someone calls the function
from somewhere else.

**On history.** A course the virtual classroom stops listing becomes
`concluida` (finished); it is never deleted. It can still be queried, but
retrieval ranks it behind the active term.

**The migration.** Chunk identifiers are kept, because each chunk's id is
the one that names its vector in ChromaDB (`f17`). Keeping them avoids
recomputing the vectors, which takes minutes of CPU. Only the metadata is
rewritten.

> Rewriting that metadata exposed a detail that is not obvious: Chroma's
> `update` **merges** the keys it receives with the existing ones instead of
> replacing them. The old model's `clase_id` survived the rewrite. The fix
> is to delete and reinsert, reading back the vectors already computed.

---

## 2. Campus Virtual: no automatic integration is possible

This is the most important decision of the project, and it is a
renunciation.

**What was checked**, on 14 November 2026:

| Route | Result |
|---|---|
| `login/token.php` (Moodle mobile service) | 403, Cloudflare challenge |
| `webservice/rest/server.php` | 403, Cloudflare challenge |
| A real browser driven by a program, with a session already open | 403, "Sorry, you have been blocked" |

It is not a challenge that clears by waiting: it is a firewall rule that
blocks automated access. It rules out the API, scraping and browser
automation at the same time.

**What was not done, and why.** Getting around that protection is exactly
what ITLA has decided to prevent. An academic project built on bypassing
the institution's own security control would not be a better project; it
would be a different one.

**The solution: change who makes the request.** The student is already
inside the virtual classroom with their own session. What is missing is not
access but a path for what they already see to reach the assistant.

```
Student's browser                           Assistant (this computer)
  aulavirtual.itla.edu.do                   127.0.0.1:8777
  │                                             │
  │ the student clicks the bookmarklet          │
  ├─ lib/ajax/service.php  (their session) ─────┤
  │  core_course_get_enrolled_courses…          │
  │  core_calendar_get_action_events…           │
  │                                             │
  └──── POST /sincronizar?t=<token> ───────────►│  conectores/campus.py
                                                │  infers the term
         (if the browser blocks it:             │  and loads it without
          it downloads a .json to load by hand) │  duplicates
```

No credential is stored, no control is bypassed and nothing is requested
from the server that the student could not request by clicking through the
interface. It is the same thing any Moodle browser extension does.

**What this still does not solve.** It needs an action from the student
every time they want to sync. There is no way to make it automatic unless
ITLA authorizes the access, and that is a conversation, not code.

### Bridge security

| Measure | What it prevents |
|---|---|
| Listens only on `127.0.0.1` | Anything outside the computer reaching it |
| A random token per start | Another page guessing the port and pushing data |
| The `Origin` is checked on the server | What CORS does **not** prevent (see below) |
| A 4 MB cap on the body | Filling up memory |
| The body is always read before rejecting | An RST that the client reads as "connection lost" |
| Several ports, no address reuse | A ghost bridge that receives nothing |

> **CORS is not an access control.** With `Content-Type: text/plain` the
> request is "simple": the browser sends it anyway and only prevents
> **reading the response**. Any page with the right token could have
> written into the mailbox. A test found this, which is why the origin is
> also checked on the server.

---

## 3. Teams: written, not tested, and that is stated

**The obstacle is not programming.** Reading a channel's messages needs the
delegated `ChannelMessage.Read.All` permission, which requires consent from
a tenant administrator, plus registering an application in `itla.edu.do`
(tenant `9156d3bf-d39d-42cb-abf6-b7deca4a0892`, verified against its OpenID
discovery document). A student cannot do either.

**What exists.** The full client: device code flow with MSAL, a public
client with no secret, minimum permissions, the token in the operating
system's keychain, and error messages that explain the problem instead of
dumping Microsoft's text.

**What does not exist.** A single test against the real service, because it
cannot be done without that registration. The Connections screen says so
in those words.

**The path that works today.** Pasting an exported conversation. It comes
in marked as `estudiante` or `docente`, never as `oficial`.

---

## 4. Relevance and credibility are not the same thing

When the corpus was only recorded classes, everything counted the same.
Now the recording, the document the teacher posted and the group chat live
side by side.

A classmate's message can cover exactly the topic being asked about. That
makes it **relevant**, not **reliable**. Hence the rule:

- The **threshold** applies to the raw distance. It decides whether a
  passage is about the topic.
- The **authority** only reorders what already passed the threshold. It
  decides whom to listen to first.

Nothing is hidden: a relevant chat passage appears, but lower down and
marked. The context the model receives carries `CONVERSACIÓN ENTRE
ESTUDIANTES, no material de clase` ("conversation between students, not
class material"), and the instructions require the model to say so if that
is the only thing supporting its answer.

A term that is not the active one adds another small penalty, because
material from two terms ago may be outdated. Small, not disqualifying:
sometimes it is exactly what is being looked for.

> **The chat rules are only sent when there is chat.** In a test against
> the real corpus, with only classes and documents indexed, an answer ended
> up saying "this comes from a chat, not from the class material" about a
> class recording. The rule was always in the system message and suggested
> a distinction to the model that did not exist in that context. Now the
> two mixed-corpus rules are added only when some passage is marked as
> `estudiante`. A false warning about where a citation comes from does
> exactly the harm the warning was meant to prevent.

---

## 5. Each source declares the unit it is cited in

A recording is cited by the minute. A PDF, by the page. But **a `.docx` has
no fixed pages**: what gets extracted from it are sections, and citing
"page 7" of a Word file gives a reference that cannot be checked, which is
the opposite of what a citation is for.

That is why each source carries a `unidad` (unit: `minuto`, `pagina`,
`diapositiva`, `apartado`, `parrafo`, `fecha` = minute, page, slide,
section, paragraph, date) and the citation uses it, not the type. There is
a dedicated test for this, because it is easy to break without noticing
and the damage is silent.

---

## 6. What was not touched, and why

**Diarization still does not attribute voices.** Measured on two real
classes, the silhouette scores are 0.355 and 0.348, while below 0.50 there
is no structure to trust. What those signatures group is the recording
level and the background noise, not who is speaking. The system does not
attribute: the transcript comes out with its minutes and without names. A
wrong name reads as a fact, and that label would travel all the way to the
answer.

**The layering rule.** `interfaz/` (interface) imports from `asistente/`
(assistant), never the other way round. `conectores/` (connectors) also
imports from `asistente/`, never from `interfaz/`. Nobody opens the stores
except `almacen.py`. That is why the whole data model could be changed
without touching transcription or diarization.

**The processing pipeline.** `audio.py`, `transcripcion.py` and
`hablantes.py` were not modified. They worked and there was no reason to.

---

## 7. Deployment: why this does not go to a server

It is not a resource limitation; it is the architecture:

- The system's promise is that **no recording leaves the computer**.
  Uploading them to a server breaks it, and that promise is why local
  Whisper was chosen over a transcription API.
- The language model is `qwen2.5:7b` in Ollama, about 5 GB of memory. It
  does not fit in any free plan.
- **The bridge stops making sense.** The bookmarklet sends to `127.0.0.1`.
  If the assistant lives on a server, there is nothing on `127.0.0.1` to
  receive it, and the only sync path disappears.

What does belong here is a reproducible local installation, and that is
what exists: `Asistente.bat` sets up the environment, installs the
dependencies and downloads the models the first time.

If it ever had to be hosted, the README lists what would have to change.
