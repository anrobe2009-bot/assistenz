"""Fuellt das eigene Telefonbuch.

Zwei Quellen:

1. Die Fritzbox. Laeuft ohne Zutun, interne Geraete bleiben
   draussen.

2. Eine Kontaktdatei aus Google Kontakte, als CSV oder vCard.
   Das Skript sucht sie selbst im Downloads-Ordner - eine
   Dateiauswahl waere fuer den Benutzer der muehsamste Teil.

Der Weg zur Google-Datei, einmalig:
   contacts.google.com oeffnen, links Exportieren waehlen, Alle
   Kontakte, Format Google CSV oder vCard, herunterladen. Die
   Datei landet in Downloads und wird hier gefunden.

Doppelte werden nicht doppelt angelegt: Eine Nummer, die unter
demselben Namen schon steht, wird uebersprungen.

Aufruf:
    python telefonbuch_einlesen.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import assi_telefonbuch as BUCH


DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")

# Woran eine Kontaktdatei zu erkennen ist. Google nennt sie
# contacts.csv oder contacts.vcf, auf Deutsch auch kontakte.
KENNZEICHEN = ("contact", "kontakt")


def kontaktdateien():
    """Sucht Kontaktdateien im Downloads-Ordner, neueste zuerst."""
    if not os.path.isdir(DOWNLOADS):
        return []
    gefunden = []
    for name in os.listdir(DOWNLOADS):
        klein = name.lower()
        if not klein.endswith((".csv", ".vcf")):
            continue
        if not any(k in klein for k in KENNZEICHEN):
            continue
        pfad = os.path.join(DOWNLOADS, name)
        gefunden.append((os.path.getmtime(pfad), pfad))
    gefunden.sort(reverse=True)
    return [pfad for _, pfad in gefunden]


def main():
    print("Telefonbuch vorher:", BUCH.anzahl(), "Eintraege")
    print()

    # ---- Fritzbox
    print("Fritzbox ...")
    neu, weg = BUCH.aus_fritzbox()
    print("  %d uebernommen, %d uebersprungen" % (neu, weg))
    print()

    # ---- Google
    dateien = kontaktdateien()
    if not dateien:
        print("Keine Kontaktdatei in Downloads gefunden.")
        print()
        print("So kommt sie dorthin:")
        print("  contacts.google.com oeffnen")
        print("  links Exportieren waehlen")
        print("  Alle Kontakte, Format Google CSV oder vCard")
        print("  herunterladen, dann dieses Skript noch einmal")
    else:
        for pfad in dateien[:1]:
            print("Kontaktdatei:", os.path.basename(pfad))
            if pfad.lower().endswith(".vcf"):
                neu, weg, fehler = BUCH.aus_vcard(pfad)
            else:
                neu, weg, fehler = BUCH.aus_google_csv(pfad)
            if fehler:
                print("  FEHLER:", fehler)
            print("  %d uebernommen, %d uebersprungen" % (neu, weg))
        if len(dateien) > 1:
            print()
            print("Es lagen %d Kontaktdateien da. Genommen wurde die "
                  "neueste." % len(dateien))

    print()
    print("Telefonbuch jetzt:", BUCH.anzahl(), "Eintraege")
    print()
    for eintrag in BUCH.alle()[:30]:
        nummern = ", ".join(n.get("nummer", "")
                            for n in eintrag.get("nummern") or [])
        print("  %-24s %s" % (eintrag.get("name"), nummern))
    if BUCH.anzahl() > 30:
        print("  ... und %d weitere" % (BUCH.anzahl() - 30))


if __name__ == "__main__":
    main()
