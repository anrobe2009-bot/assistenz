#!/bin/sh
# Startet die Assistenz von Hand mit der virtuellen Umgebung.
# Das Gegenstueck zu assistenz.bat unter Windows.
# Laeuft schon eine Assistenz, beendet sich der zweite Start still
# (Einzelinstanz in assi.py).
cd "$(dirname "$0")" || exit 1
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-wayland;xcb}"
exec ./.venv/bin/python -u assi.py "$@"
