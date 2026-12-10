#!/bin/sh
# Installiert die Assistenz fuer den aktuellen Benutzer, ohne Administratorrechte.
# Aufruf: ./installieren.sh [Zielordner] [--ohne-pip]
# Standard-Zielordner: ~/assistenz. Die Assistenz legt ihre Daten neben dem
# Programm ab, darum muss der Zielordner dem Benutzer gehoeren.
set -eu
ZIEL="$HOME/assistenz"
OHNE_PIP=0
for a in "$@"; do
  case "$a" in
    --ohne-pip) OHNE_PIP=1 ;;
    *) ZIEL="$a" ;;
  esac
done
QUELLE="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3.12}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Python 3.12 fehlt ($PY). Bitte installieren oder PYTHON=... setzen." >&2
  exit 1
fi
mkdir -p "$ZIEL"
ZIEL="$(cd "$ZIEL" && pwd)"
if [ "$ZIEL" != "$QUELLE" ]; then
  if [ -n "$(ls -A "$ZIEL" 2>/dev/null)" ]; then
    echo "Zielordner $ZIEL ist nicht leer. Abbruch, nichts veraendert." >&2
    exit 1
  fi
  cp -a "$QUELLE"/. "$ZIEL"/
fi
chmod +x "$ZIEL/assistenz.sh"
if [ "$OHNE_PIP" = 0 ]; then
  "$PY" -m venv "$ZIEL/.venv"
  grep -v '^openwakeword' "$ZIEL/requirements.txt" > "$ZIEL/.requirements_ohne_oww.txt"
  "$ZIEL/.venv/bin/pip" install -r "$ZIEL/.requirements_ohne_oww.txt"
  "$ZIEL/.venv/bin/pip" install --no-deps openwakeword==0.6.0
  rm -f "$ZIEL/.requirements_ohne_oww.txt"
fi
DATEN="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$DATEN"
sed "s|@INSTALLVERZEICHNIS@|$ZIEL|g" "$ZIEL/linux/Assistenz.desktop" > "$DATEN/Assistenz.desktop"
DIENST="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
mkdir -p "$DIENST"
sed "s|@INSTALLVERZEICHNIS@|$ZIEL|g" "$ZIEL/linux/assistenz.service" > "$DIENST/assistenz.service"
echo "Fertig. Start: $ZIEL/assistenz.sh oder ueber das Anwendungsmenue (Assistenz)."
echo "Automatischer Start nach der Anmeldung (optional): systemctl --user enable --now assistenz.service"
echo "Falls kein Ton: Systempaket fuer PortAudio installieren (Debian/Ubuntu: libportaudio2)."
echo "Das Weckwort-Modell ist nicht enthalten, siehe README."
