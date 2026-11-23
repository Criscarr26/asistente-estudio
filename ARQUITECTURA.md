# Decisiones de arquitectura

Lo que hay aquí no es una descripción del sistema (para eso está el README),
sino el registro de las decisiones que costaron algo y el motivo de cada una.
Está en orden de importancia, no cronológico.

---

## 1. La asignatura deja de ser una columna de texto

**Antes.** Una sola tabla `clases` con una columna `asignatura` de texto libre,
escrita a mano al incorporar cada grabación.

**El problema.** Ataba el asistente a lo que alguien hubiera tecleado y a un
único cuatrimestre. No había forma de saber qué materias están activas, quién
las imparte, ni de separar lo de este periodo de lo del anterior. Dos
grabaciones de la misma materia con el nombre escrito distinto eran dos
materias.

**Ahora.**

```
periodo  1--N  asignatura  1--N  fuente  1--N  fragmento
```

Una **fuente** es cualquier cosa de la que se pueda responder: una clase
grabada, un documento del aula, un anuncio, el enunciado de una tarea o un
mensaje. Todas se indizan y se citan igual. Lo que las distingue son dos
campos:

- `tipo` — qué es (`clase`, `documento`, `anuncio`, `tarea`, `mensaje`).
- `autoridad` — cuánto vale (`oficial`, `docente`, `estudiante`).

**Sobre no duplicar.** La identidad de una materia es su id de curso en el aula
cuando lo hay, y su nombre dentro del periodo cuando no. Son dos índices
únicos parciales en SQLite, no una comprobación en Python, porque la regla
tiene que valer aunque alguien llame a la función desde otro sitio.

**Sobre el histórico.** Una materia que el aula deja de listar pasa a
`concluida`; nunca se borra. Se puede seguir consultando, pero la recuperación
la pone por detrás de lo del periodo activo.

**La migración.** Los identificadores de fragmento se conservan, porque el id
de cada fragmento es el que nombra su vector en ChromaDB (`f17`). Conservarlos
evita recalcular los vectores, que son minutos de CPU. Solo se reescribe la
metadata.

> Al resellar esa metadata apareció un detalle que no es evidente: `update` de
> Chroma **fusiona** las claves que se le pasan con las que ya había, en vez de
> sustituirlas. El `clase_id` del modelo viejo sobrevivía al resellado. Hay que
> borrar y volver a insertar, leyendo los vectores ya calculados.

---

## 2. Campus Virtual: no hay integración automática posible

Esta es la decisión más importante del trabajo, y es una renuncia.

**Lo que se comprobó**, el 14 de noviembre de 2026:

| Vía | Resultado |
|---|---|
| `login/token.php` (servicio móvil de Moodle) | 403, challenge de Cloudflare |
| `webservice/rest/server.php` | 403, challenge de Cloudflare |
| Navegador real conducido por un programa, con sesión ya iniciada | 403, «Sorry, you have been blocked» |

No es un challenge que se resuelva esperando: es una regla del cortafuegos que
bloquea el acceso automático. Deja fuera la API, el scraping y la
automatización del navegador a la vez.

**Lo que no se hizo, y por qué.** Saltarse esa protección es exactamente lo que
el ITLA ha decidido impedir. Un trabajo académico que consistiera en rodear el
control de seguridad de la propia institución no sería un trabajo mejor, sería
otro trabajo.

**La solución: darle la vuelta a quién hace la petición.** El estudiante ya
está dentro del aula con su sesión. Lo que falta no es acceso, es un camino
para que lo que él ya ve llegue al asistente.

```
Navegador del estudiante                    Asistente (este equipo)
  aulavirtual.itla.edu.do                   127.0.0.1:8777
  │                                             │
  │ el estudiante pulsa el marcador             │
  ├─ lib/ajax/service.php  (su sesión) ─────────┤
  │  core_course_get_enrolled_courses…          │
  │  core_calendar_get_action_events…           │
  │                                             │
  └──── POST /sincronizar?t=<ficha> ───────────►│  conectores/campus.py
                                                │  deduce el cuatrimestre
         (si el navegador lo impide:            │  y vuelca sin duplicar
          descarga un .json y se carga a mano)  │
```

No hay credencial que guardar, no se elude ningún control y no se pide al
servidor nada que el estudiante no pueda pedir pulsando por la interfaz. Es lo
mismo que hace cualquier extensión de navegador para Moodle.

**Lo que esto sigue sin resolver.** Requiere un gesto del estudiante cada vez
que quiera sincronizar. No hay forma de hacerlo automático sin que el ITLA
autorice el acceso, y eso es una conversación, no código.

### Seguridad del puente

| Medida | Qué impide |
|---|---|
| Escucha solo en `127.0.0.1` | Que lo alcance algo de fuera del equipo |
| Ficha aleatoria por arranque | Que otra página adivine el puerto y empuje datos |
| Se comprueba el `Origin` en el servidor | Lo que CORS **no** impide (ver abajo) |
| Tope de 4 MB en el cuerpo | Que llenen la memoria |
| El cuerpo se lee siempre antes de rechazar | Un RST que el cliente lee como «conexión perdida» |
| Varios puertos, sin reutilizar dirección | Un puente fantasma que no recibe nada |

> **CORS no es un control de acceso.** Con `Content-Type: text/plain` la
> petición es «simple»: el navegador la envía igual y solo impide **leer la
> respuesta**. Una página cualquiera con la ficha correcta habría podido
> escribir en el buzón. Lo descubrió una prueba, y por eso el origen se
> comprueba también en el servidor.

---

## 3. Teams: escrito, no probado, y se dice

**El obstáculo no es de programación.** Leer los mensajes de un canal necesita
el permiso delegado `ChannelMessage.Read.All`, que exige consentimiento de un
administrador del inquilino, y además registrar una aplicación en
`itla.edu.do` (inquilino `9156d3bf-d39d-42cb-abf6-b7deca4a0892`, verificado
contra su documento de descubrimiento OpenID). Un estudiante no puede hacer
ninguna de las dos cosas.

**Qué hay.** El cliente completo: flujo de código de dispositivo con MSAL,
cliente público sin secreto, permisos mínimos, token en el llavero del sistema
operativo, y mensajes de error que explican el problema en lugar de soltar el
texto de Microsoft.

**Qué no hay.** Una sola prueba contra el servicio real, porque no se puede
hacer sin ese registro. La pantalla de Conexiones lo dice con esas palabras.

**El camino que sí funciona hoy.** Pegar una conversación exportada. Entra
marcada como `estudiante` o `docente`, nunca como `oficial`.

---

## 4. La pertinencia y la credibilidad no son lo mismo

Cuando el corpus eran solo clases grabadas, todo valía igual. Ahora conviven la
grabación, el documento que colgó la profesora y el chat del grupo.

Un mensaje de un compañero puede tratar exactamente el tema que se pregunta.
Eso lo hace **pertinente**, no **fiable**. De ahí la regla:

- El **umbral** se aplica a la distancia cruda. Decide si un pasaje habla del
  tema.
- La **autoridad** solo reordena lo que ya pasó el umbral. Decide a quién se
  hace caso primero.

Nada se oculta: un pasaje de chat pertinente aparece, pero por debajo, y
marcado. El contexto que recibe el modelo lleva `CONVERSACIÓN ENTRE
ESTUDIANTES, no material de clase`, y las instrucciones le obligan a decirlo si
es lo único que sostiene su respuesta.

Un periodo que no es el activo suma otra penalización pequeña, porque lo de
hace dos cuatrimestres puede estar desfasado. Pequeña, no eliminatoria: a veces
es justo lo que se busca.

> **Las reglas del chat solo se mandan si hay chat.** Al probar contra el corpus
> real, con solo clases y documentos indizados, una respuesta terminó diciendo
> «esto sale de un chat, no del material de la clase» sobre una grabación de
> clase. La regla estaba siempre en el mensaje de sistema y le sugería al modelo
> una distinción que en ese contexto no existía. Ahora las dos reglas de corpus
> mixto se añaden solo cuando algún pasaje viene marcado como `estudiante`. Una
> advertencia falsa sobre el origen de una cita hace exactamente el daño que la
> advertencia quería evitar.

---

## 5. Cada fuente declara en qué unidad se cita

Una grabación se cita por el minuto. Un PDF, por la página. Pero **un `.docx`
no tiene páginas fijas**: lo que se extrae de él son apartados, y citar
«página 7» de un Word es dar una referencia que no se puede comprobar, que es
lo contrario de para lo que sirve una cita.

Por eso cada fuente lleva una `unidad` (`minuto`, `pagina`, `diapositiva`,
`apartado`, `parrafo`, `fecha`) y la cita usa esa, no el tipo. Hay una prueba
dedicada a esto porque es fácil de romper sin darse cuenta y el daño es
silencioso.

---

## 6. Lo que no se tocó, y por qué

**La diarización sigue sin atribuir voces.** Medida sobre dos clases reales, la
silueta da 0,355 y 0,348, cuando por debajo de 0,50 no hay estructura en la que
confiar. Lo que esas firmas agrupan es el nivel de grabación y el ruido de
fondo, no quién habla. El sistema no atribuye: la transcripción sale con sus
minutos y sin nombres. Un nombre equivocado se lee como un hecho, y esa
etiqueta viajaría hasta la respuesta.

**La regla de capas.** `interfaz/` importa de `asistente/`, nunca al revés.
`conectores/` también importa de `asistente/`, nunca de `interfaz/`. Nadie
abre los almacenes salvo `almacen.py`. Por eso se pudo cambiar entero el modelo
de datos sin tocar la transcripción ni la diarización.

**El canal de procesamiento.** `audio.py`, `transcripcion.py` y `hablantes.py`
no se han modificado. Funcionaban y no había razón.

---

## 7. Despliegue: por qué esto no va a un servidor

No es una limitación de recursos, es la arquitectura:

- La promesa del sistema es que **ninguna grabación sale del equipo**. Subirlas
  a un servidor la rompe, y esa promesa es el motivo de que se eligiera Whisper
  local y no una API de transcripción.
- El modelo de lenguaje es `qwen2.5:7b` en Ollama, unos 5 GB de memoria. No
  entra en ningún plan gratuito.
- **El puente deja de tener sentido.** El marcador envía a `127.0.0.1`. Si el
  asistente vive en un servidor, no hay nada en `127.0.0.1` que lo reciba, y la
  única vía de sincronización desaparece.

Lo que sí corresponde es que la instalación local sea reproducible, y eso es lo
que hay: `Asistente.bat` monta el entorno, instala las dependencias y descarga
los modelos la primera vez.

Si alguna vez hubiera que alojarlo, lo que habría que cambiar está en el README.
