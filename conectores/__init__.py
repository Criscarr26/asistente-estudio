# -*- coding: utf-8 -*-
"""Los conectores con los servicios de los que el asistente toma informacion.

Cada conector tiene la misma forma: trae datos de fuera, los normaliza y se
los entrega al paquete «asistente», que es el unico que sabe guardarlos. Un
conector nunca abre la base ni el indice.

    conectores/campus.py      Aula Virtual del ITLA (Moodle)
    conectores/puente.py      el puente local que recibe lo que recoge el navegador
    conectores/teams.py       Microsoft Teams por Microsoft Graph

Lo que ninguno hace, por decision explicita:

  - Guardar la contrasena del estudiante. Nunca se pide ni se escribe.
  - Saltarse una autenticacion, un CAPTCHA o un control antirrobot.
  - Hacerse pasar por un navegador para colarse donde el servidor no quiere
    clientes automaticos.

Las credenciales que hay que conservar (solo las de Microsoft) van al llavero
del sistema operativo, nunca a la base ni a un archivo del proyecto.
"""

VERSION = "1.0"
