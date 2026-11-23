# -*- coding: utf-8 -*-
"""El sistema de diseno: los valores y las piezas que usan todas las pantallas.

Esta en un modulo aparte por la misma razon que almacen.py lo esta: para que
el aspecto se cambie en un sitio y no en seis. Ninguna pantalla escribe un
color ni un tamano a mano; todas piden una pieza de aqui.

De donde sale la identidad
--------------------------
Del portal del ITLA: el azul marino de la cabecera, el cian de «Académico» y
el ambar de «Finanzas». No se copia la pagina, se toma su paleta, porque el
asistente tiene que parecer parte de lo mismo que el aula virtual y no una
aplicacion ajena pegada al lado.

Las reglas que se siguen
------------------------
  - Una sola escala de espaciado, en multiplos de 4.
  - Tres pesos de texto y cuatro tamanos. Mas no hace falta y lo unico que
    consigue es que dos pantallas se parezcan sin ser iguales.
  - El color nunca es el unico portador de informacion: un estado lleva
    siempre su palabra, porque quien no distingue el verde del ambar tiene
    que poder usar esto igual.
  - El movimiento acompana, no entretiene. Nada dura mas de 200 ms y todo
    respeta a quien pide menos movimiento en su sistema.
"""
import streamlit as st

MARINO = "#0f2b5b"
AZUL = "#1e4c8f"
CIAN = "#2ba8e0"
AMBAR = "#e9962a"

ESTADOS = {
    "lista": ("Lista", "bien"),
    "procesando": ("Procesando", "curso"),
    "pendiente": ("En cola", "espera"),
    "fallida": ("No se pudo", "mal"),
    "conectado": ("Conectada", "bien"),
    "sin_conectar": ("Sin conectar", "espera"),
    "caducado": ("Sesión caducada", "curso"),
    "sin_permiso": ("Falta permiso", "mal"),
    "error": ("Error", "mal"),
    "activa": ("Activa", "bien"),
    "concluida": ("Concluida", "espera"),
}

ICONOS = {"clase": "🎧", "documento": "📄", "anuncio": "📣", "tarea": "📌",
          "mensaje": "💬"}

HOJA = """
<style>
  :root {
    --marino:#0f2b5b; --azul:#1e4c8f; --cian:#2ba8e0; --ambar:#e9962a;
    --tinta:#14213a; --tenue:#5d6b82; --linea:#e2e7ef;
    --papel:#ffffff; --fondo:#f6f8fb; --suave:#eef3f9;
    --bien:#1c7a4a; --bien-f:#e4f4ec;
    --curso:#8a5d10; --curso-f:#fdf2dd;
    --mal:#9a2b2b;  --mal-f:#fbe6e6;
    --espera:#5d6b82; --espera-f:#eef1f5;
    --r:12px; --s:8px;
  }
  #MainMenu, footer, header {visibility:hidden;}
  .stApp {background:var(--fondo);}
  .block-container {padding-top:1rem; padding-bottom:3rem; max-width:1240px;}

  /* --- cabecera --- */
  .cab {background:linear-gradient(100deg,var(--marino) 0%,var(--azul) 58%,#2d63a8 100%);
        color:#fff; border-radius:16px; padding:18px 24px; margin-bottom:18px;
        display:flex; align-items:center; gap:16px; flex-wrap:wrap;
        box-shadow:0 6px 22px rgba(15,43,91,.18);}
  .cab .marca {font-size:19px; font-weight:650; letter-spacing:-.2px;}
  .cab .marca small {display:block; font-size:12.5px; font-weight:400; opacity:.78;
        letter-spacing:.3px; text-transform:uppercase; margin-top:2px;}
  .cab .dcha {margin-left:auto; display:flex; align-items:center; gap:18px;
        font-size:13px;}
  .cab .periodo {background:rgba(255,255,255,.14); padding:6px 13px;
        border-radius:20px; font-weight:550;}
  .cab .local {opacity:.9; display:flex; align-items:center; gap:7px;}
  .cab .punto {width:8px; height:8px; border-radius:50%; background:#6fdc8c;
        box-shadow:0 0 0 3px rgba(111,220,140,.25);}

  /* --- titulos --- */
  .tit {font-size:21px; font-weight:650; color:var(--tinta); letter-spacing:-.3px;
        margin:0 0 3px;}
  .sub {font-size:13.5px; color:var(--tenue); margin:0 0 14px;}
  .apartado {font-size:12px; font-weight:650; text-transform:uppercase;
        letter-spacing:.7px; color:var(--tenue); margin:22px 0 10px;}

  /* --- tarjetas --- */
  .tarjeta {background:var(--papel); border:1px solid var(--linea);
        border-radius:var(--r); padding:16px 18px; height:100%;
        transition:border-color .16s ease, box-shadow .16s ease;}
  .tarjeta:hover {border-color:#c9d6e8; box-shadow:0 4px 16px rgba(15,43,91,.07);}
  .tarjeta .nom {font-size:15.5px; font-weight:620; color:var(--tinta);
        margin-bottom:3px; line-height:1.3;}
  .tarjeta .det {font-size:13px; color:var(--tenue); line-height:1.55;}
  .tarjeta .cod {display:inline-block; font:600 11.5px/1 ui-monospace,Consolas,monospace;
        background:var(--suave); color:var(--azul); padding:4px 8px;
        border-radius:5px; margin-bottom:7px; letter-spacing:.4px;}

  /* --- cifras del panel --- */
  .cifra {background:var(--papel); border:1px solid var(--linea);
        border-radius:var(--r); padding:15px 17px;}
  .cifra .n {font-size:27px; font-weight:680; color:var(--marino);
        line-height:1.1; letter-spacing:-.7px;}
  .cifra .q {font-size:12.5px; color:var(--tenue); margin-top:3px;}

  /* --- cintas de estado --- */
  .cinta {font-size:11.5px; font-weight:620; padding:3px 10px; border-radius:20px;
        display:inline-block; white-space:nowrap; letter-spacing:.2px;}
  .bien   {background:var(--bien-f);   color:var(--bien);}
  .curso  {background:var(--curso-f);  color:var(--curso);}
  .mal    {background:var(--mal-f);    color:var(--mal);}
  .espera {background:var(--espera-f); color:var(--espera);}

  /* --- la marca de una cita --- */
  .minuto {font:500 12.5px/1 ui-monospace,Consolas,monospace; background:var(--suave);
        color:var(--azul); padding:3px 8px; border-radius:5px;
        border:1px solid #d3dfee; white-space:nowrap;}
  .fuentecilla {font-size:11.5px; color:var(--tenue);}
  .aviso-chat {background:var(--curso-f); color:var(--curso); font-size:12px;
        padding:7px 11px; border-radius:7px; margin-top:8px;}

  /* --- plazos --- */
  .plazo {display:flex; align-items:center; gap:11px; padding:9px 0;
        border-bottom:1px solid var(--linea);}
  .plazo:last-child {border-bottom:none;}
  .plazo .cuando {font:600 11.5px/1.3 ui-monospace,Consolas,monospace;
        text-align:center; min-width:54px; padding:5px 6px; border-radius:7px;
        background:var(--suave); color:var(--azul);}
  .plazo .urge {background:var(--mal-f); color:var(--mal);}
  .plazo .que {font-size:13.5px; color:var(--tinta); line-height:1.35;}
  .plazo .cual {font-size:11.5px; color:var(--tenue);}

  /* --- vacios --- */
  .vacio {background:var(--papel); border:1px dashed #ccd7e6; border-radius:var(--r);
        padding:34px 24px; text-align:center;}
  .vacio .q {font-size:15px; font-weight:600; color:var(--tinta); margin-bottom:5px;}
  .vacio .p {font-size:13.5px; color:var(--tenue); max-width:430px; margin:0 auto;}

  /* --- paso a paso --- */
  .paso {display:flex; gap:12px; padding:10px 0;}
  .paso .n {flex:0 0 24px; height:24px; border-radius:50%; background:var(--azul);
        color:#fff; font-size:12.5px; font-weight:650; display:flex;
        align-items:center; justify-content:center;}
  .paso .t {font-size:13.5px; color:var(--tinta); line-height:1.55;}

  /* --- controles de Streamlit --- */
  .stButton>button {border-radius:9px; font-weight:560; font-size:13.5px;
        border:1px solid var(--linea); transition:all .14s ease;}
  .stButton>button:hover {border-color:var(--azul); color:var(--azul);}
  div[data-testid="stRadio"]>div {gap:5px;}

  /* --- la navegacion ---
     Es un radio de Streamlit, porque guarda su estado solo y sobrevive a los
     repintados, pero no tiene por que parecerlo: en la pantalla son pestanas.
     Se apunta por aria-label para no tocar los demas radios de la aplicacion,
     como el del alcance de la consulta, que si deben verse como una lista. */
  div[data-testid="stRadioGroup"][aria-label="Secciones"] {gap:7px;}
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-testid="stRadioOption"] {
        padding:8px 17px; border-radius:11px; border:1px solid var(--linea);
        background:var(--papel);
        transition:background .14s ease, border-color .14s ease,
                   box-shadow .14s ease;}
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-testid="stRadioOption"]:hover {
        background:var(--suave); border-color:#ccd7e8;}
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-testid="stRadioOption"]>div>div:first-child {display:none;}
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-testid="stRadioOption"] p {
        font-weight:600; font-size:14px; color:#44506a;}
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-selected="true"],
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-selected="true"]:hover {
        background:linear-gradient(100deg, var(--marino), var(--azul));
        border-color:transparent;
        box-shadow:0 4px 12px rgba(15,43,91,.20);}
  div[data-testid="stRadioGroup"][aria-label="Secciones"]
    label[data-selected="true"] p {color:#fff;}

  /* Streamlit rotula el selector de archivos en ingles y no deja traducirlo
     desde Python. Se sustituye solo la etiqueta del boton; la linea de abajo
     se deja tal cual porque son las extensiones admitidas, que hacen falta. */
  [data-testid="stFileUploaderDropzone"] button
    [data-testid="stMarkdownContainer"] p {font-size:0; line-height:0;}
  [data-testid="stFileUploaderDropzone"] button
    [data-testid="stMarkdownContainer"] p::after {
        content:"Elegir archivo"; font-size:13.5px; line-height:1.4;
        font-weight:560;}

  @media (max-width:640px){
    .block-container {padding-left:16px; padding-right:16px;}
    .cab {padding:15px 17px;} .cab .dcha {width:100%; margin-left:0;}
    .cifra .n {font-size:22px;}
  }
  @media (prefers-reduced-motion:reduce){
    * {transition:none !important; animation:none !important;}
  }
</style>
"""


def poner_hoja():
    st.markdown(HOJA, unsafe_allow_html=True)


# --- piezas ----------------------------------------------------------------
def cinta(estado):
    """La etiqueta de un estado. Lleva siempre la palabra, no solo el color."""
    etiqueta, clase = ESTADOS.get(estado, (estado or "Desconocido", "espera"))
    return '<span class="cinta %s">%s</span>' % (clase, etiqueta)


def titulo(texto, debajo=None):
    st.markdown('<div class="tit">%s</div>%s' % (
        texto, '<div class="sub">%s</div>' % debajo if debajo else ""),
        unsafe_allow_html=True)


def apartado(texto):
    st.markdown('<div class="apartado">%s</div>' % texto, unsafe_allow_html=True)


def cifra(numero, que):
    st.markdown('<div class="cifra"><div class="n">%s</div>'
                '<div class="q">%s</div></div>' % (numero, que),
                unsafe_allow_html=True)


def vacio(que, por_que):
    st.markdown('<div class="vacio"><div class="q">%s</div><div class="p">%s</div>'
                '</div>' % (que, por_que), unsafe_allow_html=True)


def pasos(lista):
    st.markdown("".join(
        '<div class="paso"><div class="n">%d</div><div class="t">%s</div></div>'
        % (i, t) for i, t in enumerate(lista, start=1)), unsafe_allow_html=True)


def reloj(segundos):
    segundos = int(segundos or 0)
    if segundos >= 3600:
        return "%d h %02d min" % (segundos // 3600, (segundos % 3600) // 60)
    if segundos <= 0:
        return "sin duración"
    return "%d min" % max(1, round(segundos / 60))


def plural(cuantos, singular, plural_):
    return "%d %s" % (cuantos, singular if cuantos == 1 else plural_)
