# -*- coding: utf-8 -*-
"""The connectors to the services the assistant takes information from.

Every connector has the same shape: it brings data in from outside,
normalizes it and hands it to the "asistente" package, which is the only one
that knows how to store it. A connector never opens the database or the
index.

    conectores/campus.py      ITLA virtual classroom (Moodle)
    conectores/puente.py      the local bridge that receives what the browser collects
    conectores/teams.py       Microsoft Teams through Microsoft Graph

What none of them does, by explicit decision:

  - Store the student's password. It is never asked for or written down.
  - Get around an authentication step, a CAPTCHA or an anti-bot control.
  - Pose as a browser to sneak in where the server does not want
    automated clients.

The credentials that have to be kept (only Microsoft's) go to the operating
system's keyring, never to the database or to a project file.
"""

VERSION = "1.0"
