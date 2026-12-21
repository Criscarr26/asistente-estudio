/* Virtual classroom collector.
 *
 * It runs inside the virtual classroom page the student already has open,
 * with the session they already started, and asks for exactly what Moodle's
 * own interface asks for to draw the course list and the upcoming
 * assignments block. No credential is involved, no control is bypassed and
 * nothing is accessed that the student would not see by clicking around.
 *
 * The result goes to the assistant's local bridge. If the browser's network
 * policy does not allow talking to 127.0.0.1 from an https page, it offers
 * to download the same content as a file, which is the fallback path.
 *
 * puente.py replaces __PUERTO__ and __FICHA__ when it serves this file.
 */
(async function () {
  var PUENTE = "http://127.0.0.1:__PUERTO__/sincronizar?t=__FICHA__";

  function avisar(texto, malo) {
    var caja = document.createElement("div");
    caja.style.cssText =
      "position:fixed;z-index:2147483647;right:18px;bottom:18px;max-width:380px;" +
      "padding:16px 18px;border-radius:12px;font:14px/1.5 system-ui,sans-serif;" +
      "box-shadow:0 10px 30px rgba(0,0,0,.25);white-space:pre-line;" +
      (malo ? "background:#fbe3e3;color:#7d1f1f" : "background:#13334f;color:#fff");
    caja.textContent = texto;
    document.body.appendChild(caja);
    setTimeout(function () { caja.remove(); }, 12000);
  }

  var cfg = window.M && window.M.cfg;
  if (!cfg || !cfg.sesskey) {
    avisar("No parece que estes dentro del Aula Virtual.\n" +
           "Abre campusvirtual.itla.edu.do, inicia sesion y vuelve a pulsar.", true);
    return;
  }

  // The same AJAX service the Moodle interface uses to draw itself.
  async function llamar(metodo, args) {
    var r = await fetch(cfg.wwwroot + "/lib/ajax/service.php?sesskey=" +
                        encodeURIComponent(cfg.sesskey) + "&info=" + metodo, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify([{ index: 0, methodname: metodo, args: args }])
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    var j = await r.json();
    var uno = j && j[0];
    if (!uno || uno.error) {
      throw new Error((uno && uno.exception && uno.exception.message) || "error");
    }
    return uno.data;
  }

  var diagnostico = [];
  var cursos = [];

  // 1. The enrolled courses, in all their classifications.
  try {
    var d = await llamar("core_course_get_enrolled_courses_by_timeline_classification",
                         { classification: "all", limit: 0, offset: 0,
                           sort: "fullname" });
    cursos = (d && d.courses) || [];
    diagnostico.push("timeline: " + cursos.length + " cursos");
  } catch (e) {
    diagnostico.push("timeline fallo: " + e.message);
  }

  // 2. Fallback: read the cards on /my/courses.php as they are drawn.
  if (!cursos.length) {
    var vistos = {};
    document.querySelectorAll('a[href*="/course/view.php?id="]').forEach(function (a) {
      var m = a.href.match(/[?&]id=(\d+)/);
      var nombre = (a.textContent || "").trim();
      if (!m || !nombre || nombre.length < 3 || vistos[m[1]]) return;
      vistos[m[1]] = 1;
      cursos.push({ id: m[1], fullname: nombre, viewurl: a.href });
    });
    diagnostico.push("respaldo DOM: " + cursos.length + " cursos");
  }

  if (!cursos.length) {
    avisar("No encontre ninguna materia en esta pagina.\n" +
           "Prueba desde campusvirtual.itla.edu.do/my/courses.php\n\n" +
           diagnostico.join("\n"), true);
    return;
  }

  // 3. The upcoming assignments, from the same block Moodle draws on the home page.
  var porCurso = {};
  try {
    var desde = Math.floor(Date.now() / 1000) - 60 * 60 * 24 * 60;
    // The parameter is called limitnum, not limit: with the wrong name, Moodle
    // answers «Detectado valor de parametro no valido» (invalid parameter value)
    // and we are left with no deadlines without knowing why.
    var ev = await llamar("core_calendar_get_action_events_by_timesort",
                          { limitnum: 50, timesortfrom: desde,
                            limittononsuspendedevents: true });
    ((ev && ev.events) || []).forEach(function (e) {
      var cid = e.course && e.course.id;
      if (!cid) return;
      (porCurso[cid] = porCurso[cid] || []).push({
        id: e.id,
        name: e.name,
        timesort: e.timesort,
        url: e.url || (e.action && e.action.url),
        entregada: !!(e.action && e.action.actionable === false)
      });
    });
    diagnostico.push("entregas: " + Object.keys(porCurso).length + " materias");
  } catch (e) {
    diagnostico.push("entregas no disponibles: " + e.message);
  }

  cursos.forEach(function (c) { c.tareas = porCurso[c.id] || []; });

  var nombre = document.querySelector(".usermenu .usertext, .usermenu-title");
  var carga = {
    sitio: cfg.wwwroot,
    usuario: nombre ? nombre.textContent.trim() : String(cfg.userId || ""),
    cursos: cursos,
    recogido: new Date().toISOString(),
    diagnostico: diagnostico
  };

  // 4. To the bridge. Plain-text Content-Type on purpose: that way the request
  // is "simple" and does not trigger a CORS preflight.
  try {
    var r = await fetch(PUENTE, {
      method: "POST",
      headers: { "Content-Type": "text/plain;charset=UTF-8" },
      body: JSON.stringify(carga)
    });
    if (!r.ok) throw new Error("HTTP " + r.status);
    avisar("Listo: " + cursos.length + " materias enviadas al asistente.\n" +
           "Vuelve a la pestana del asistente.");
    return;
  } catch (e) {
    diagnostico.push("puente: " + e.message);
  }

  // 5. Fallback that always works: download it and load it by hand.
  var blob = new Blob([JSON.stringify(carga, null, 1)],
                      { type: "application/json" });
  var a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "aula-virtual.json";
  document.body.appendChild(a);
  a.click();
  a.remove();
  avisar("El asistente no respondio en 127.0.0.1, asi que descargue el archivo\n" +
         "«aula-virtual.json».\n\nCargalo en el asistente, en Conexiones.");
})();
