# -*- coding: utf-8 -*-
"""Documents: extraction, splitting and the unit each thing is cited by.

The citation unit has its own test because it is easy to break without
noticing and the damage is silent: a citation that says "página 7" of a .docx
points to a place that does not exist, and nobody finds out until they try
to check it.
"""
import os

import pytest

from asistente import documentos
from asistente.errores import FormatoNoAdmitido, SinTextoLegible
from asistente.recuperacion import cita, procedencia
from asistente.respuesta import _donde, instrucciones_para


def escribir(tmp_path, nombre, texto):
    ruta = tmp_path / nombre
    ruta.write_text(texto, encoding="utf-8")
    return str(ruta)


# --- formats ---------------------------------------------------------------
def test_una_extension_desconocida_se_rechaza(tmp_path):
    with pytest.raises(FormatoNoAdmitido):
        documentos.extraer(escribir(tmp_path, "cosa.xyz", "contenido"))


def test_un_archivo_sin_texto_util_se_rechaza(tmp_path):
    with pytest.raises(SinTextoLegible):
        documentos.extraer(escribir(tmp_path, "casi.txt", "hola"))


def test_cada_formato_declara_su_unidad():
    assert documentos.unidad_de("x.pdf") == "pagina"
    assert documentos.unidad_de("x.pptx") == "diapositiva"
    assert documentos.unidad_de("x.docx") == "apartado"
    assert documentos.unidad_de("x.md") == "parrafo"


def test_el_texto_plano_se_numera_en_bloques(tmp_path):
    cuerpo = "\n\n".join("Párrafo número %d. %s" % (i, "palabra " * 60)
                         for i in range(1, 6))
    piezas = documentos.extraer(escribir(tmp_path, "largo.txt", cuerpo))
    assert len(piezas) > 1, "si todo cae en el bloque 1, la cita no distingue nada"
    assert [m for m, _ in piezas] == sorted(m for m, _ in piezas)


def test_el_html_pierde_scripts_y_estilos(tmp_path):
    crudo = ("<html><head><style>p{color:red}</style></head><body>"
             "<script>alert(1)</script><p>%s</p></body></html>" % ("texto real " * 20))
    piezas = documentos.extraer(escribir(tmp_path, "pagina.html", crudo))
    todo = " ".join(t for _, t in piezas)
    assert "texto real" in todo
    assert "alert" not in todo and "color:red" not in todo


# --- splitting -------------------------------------------------------------
def test_ningun_fragmento_se_desborda(tmp_path):
    """A paragraph longer than the cap still has to be split: tables and
    lists without full stops always cause it.
    """
    cuerpo = "palabra " * 900
    piezas = documentos.extraer(escribir(tmp_path, "denso.txt", cuerpo))
    for f in documentos.fragmentar(piezas):
        assert len(f.texto) <= documentos.CARACTERES + 200


def test_un_fragmento_no_cruza_de_una_pieza_a_otra():
    piezas = [(1, "Contenido de la primera página. " * 10),
              (2, "Contenido de la segunda página. " * 10)]
    for f in documentos.fragmentar(piezas):
        assert f.inicio == f.fin
        assert ("primera" in f.texto) != ("segunda" in f.texto), \
            "si un fragmento mezcla dos páginas, su cita señala solo a una"


def test_el_texto_pegado_demasiado_corto_se_rechaza():
    with pytest.raises(SinTextoLegible):
        documentos.de_texto_suelto("muy corto")


# --- citations -------------------------------------------------------------
@pytest.mark.parametrize("unidad,inicio,esperado", [
    ("minuto", 125, "· 02:05"),
    ("pagina", 7, "· p. 7"),
    ("diapositiva", 3, "· lámina 3"),
    ("apartado", 4, "· apartado 4"),
    ("parrafo", 2, "· párrafo 2"),
])
def test_cada_unidad_se_cita_como_toca(unidad, inicio, esperado):
    pasaje = {"titulo": "Material", "unidad": unidad, "inicio": inicio,
              "tipo": "documento"}
    assert cita(pasaje).endswith(esperado)


def test_un_mensaje_se_cita_por_su_fecha():
    pasaje = {"titulo": "Canal TIA", "tipo": "mensaje", "unidad": "fecha",
              "fecha": "2026-11-07 14:00", "inicio": 0}
    assert cita(pasaje) == "Canal TIA · 2026-11-07"


def test_la_unidad_manda_sobre_el_tipo():
    """It is what keeps a .docx indexed as a "documento" from being cited by
    pages it does not have.
    """
    pasaje = {"titulo": "X", "tipo": "documento", "unidad": "apartado", "inicio": 3}
    assert "apartado 3" in cita(pasaje)


def test_la_procedencia_dice_de_que_clase_de_fuente_se_trata():
    oficial = {"titulo": "Guía", "tipo": "documento", "autoridad": "oficial",
               "asignatura": "Proyecto Final TIA", "fecha": "2026-11-12"}
    texto = procedencia(oficial)
    assert "documento" in texto and "Proyecto Final TIA" in texto and "2026-11-12" in texto
    assert "conversación" not in texto

    chat = dict(oficial, tipo="mensaje", autoridad="estudiante")
    assert "no material de clase" in procedencia(chat)


def test_el_contexto_avisa_al_modelo_de_lo_que_es_un_chat():
    chat = {"titulo": "Grupo", "tipo": "mensaje", "autoridad": "estudiante",
            "texto": "algo", "inicio": 0}
    assert "CONVERSACIÓN ENTRE ESTUDIANTES" in _donde(chat)

    clase = {"titulo": "Clase", "tipo": "clase", "autoridad": "oficial",
             "inicio": 65, "hablantes": ""}
    cabecera = _donde(clase)
    assert "01:05" in cabecera and "CONVERSACIÓN" not in cabecera
    assert "sin identificar" in cabecera, \
        "sin diarización fiable hay que decirlo, no inventar un nombre"


def test_la_regla_del_chat_solo_se_manda_si_hay_chat():
    """Without this, the model warns about a chat that does not exist.

    It happened against the real corpus: with only classes and documents
    indexed, the answer ended with "this comes from a chat, not from the class
    material" while talking about a class recording. The rule suggested a
    distinction that did not exist in that context, and a false warning about
    where a citation comes from does exactly the damage the warning was meant to
    prevent.
    """
    clase = {"titulo": "Clase", "tipo": "clase", "autoridad": "oficial"}
    doc = {"titulo": "Guía", "tipo": "documento", "autoridad": "oficial"}
    chat = {"titulo": "Grupo", "tipo": "mensaje", "autoridad": "estudiante"}

    limpio = instrucciones_para([clase, doc])
    assert "chat" not in limpio and "ESTUDIANTES" not in limpio
    assert "ÚNICAMENTE" in limpio, "las reglas de siempre siguen estando"

    mixto = instrucciones_para([clase, chat])
    assert "no del material de la clase" in mixto and "ESTUDIANTES" in mixto


# --- real document ---------------------------------------------------------
# Optional: a real Word file to test with. Without the variable, the test is skipped.
REPORTE = os.environ.get("ASISTENTE_REPORTE_PRUEBA", "")


@pytest.mark.skipif(not os.path.isfile(REPORTE),
                    reason="el documento real no está en esta máquina")
def test_un_docx_real_de_45_paginas_entra_entero():
    piezas = documentos.extraer(REPORTE)
    assert sum(len(t) for _, t in piezas) > 20000
    assert any("Tabla" in t for _, t in piezas), "las tablas también se extraen"
    fragmentos = documentos.fragmentar(piezas)
    assert len(fragmentos) > 20
    assert max(len(f.texto) for f in fragmentos) <= documentos.CARACTERES + 200
