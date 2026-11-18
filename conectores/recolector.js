/* Recolector del Aula Virtual.
 *
 * Corre dentro de la pagina del aula que el estudiante ya tiene abierta, con
 * la sesion que el ya inicio, y pide exactamente lo que la propia interfaz de
 * Moodle pide para pintar la lista de materias y el bloque de proximas
 * entregas. No hay credencial de por medio, no se elude ningun control y no
 * se accede a nada que el estudiante no vea pulsando por su cuenta.
 *
 * El resultado va al puente local del asistente. Si la politica de red del
 * navegador no deja hablar con 127.0.0.1 desde una pagina https, se ofrece
 * descargar el mismo contenido como archivo, que es el camino de respaldo.
 *
 * __PUERTO__ y __FICHA__ los sustituye puente.py al servirlo.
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

  // El mismo servicio AJAX que usa la interfaz de Moodle para pintarse.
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

  // 1. Las materias matriculadas, en todas sus clasificaciones.
  try {
    var d = await llamar("core_course_get_enrolled_courses_by_timeline_classification",
                         { classification: "all", limit: 0, offset: 0,
                           sort: "fullname" });
    cursos = (d && d.courses) || [];
    diagnostico.push("timeline: " + cursos.length + " cursos");
  } catch (e) {
    diagnostico.push("timeline fallo: " + e.message);
  }

  // 2. Respaldo: leer las tarjetas de /my/courses.php tal como estan pintadas.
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

  // 3. Las proximas entregas, del mismo bloque que Moodle pinta en el inicio.
  var porCurso = {};
  try {
    var desde = Math.floor(Date.now() / 1000) - 60 * 60 * 24 * 60;
    // El parametro se llama limitnum, no limit: con el nombre mal, Moodle
    // responde «Detectado valor de parametro no valido» y nos quedamos sin
    // plazos sin saber por que.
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

  // 4. Al puente. Content-Type de texto plano a proposito: asi la peticion es
  // «simple» y no arrastra la negociacion previa de CORS.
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

  // 5. Respaldo que siempre funciona: descargar y cargar a mano.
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
