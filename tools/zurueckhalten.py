#!/usr/bin/env python3
"""Zehn Prozent der Trainingsfolgen zurueckhalten (Verallgemeinerung messen).

    python3 tools/zurueckhalten.py zurueck/

Nimmt aus jedem der vier Korpora die Datenzeilen, deren SHA-1 (ueber die
Zeile ohne Zeilenende) durch zehn teilbar ist, schreibt sie nach
`zurueck/<gleicher Pfad>` und entfernt sie aus dem Korpus im
ARBEITSVERZEICHNIS.  Das Training sieht sie dann nie; `6-messen` misst mit
`WELT_ZURUECK=zurueck` genau an ihnen.

Nur fuer einen Lauf, der NICHT nach kontor hochlaedt: das Paket nimmt die
Korpora aus dem Arbeitsverzeichnis mit (der Workflow ueberspringt den Upload
mit `zurueckhalten`).

Zurueckgehalten werden nur Beispielzeilen.  Die `recipe`-Zeilen in
items_augmented.txt beschreiben die Rezepte selbst und bleiben in beiden
Dateien, sonst kennte das Training das Rezept eines zurueckgehaltenen
Beutels nicht.  Kopf- und Kommentarzeilen stehen ebenfalls in beiden.
"""
import hashlib
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KORPORA = (
    ("itemgen/data/items_augmented.txt", "sample"),
    ("discovergen/data/discoveries_augmented.txt", "discover"),
    ("data/skill_corpus.txt", "sample"),
    ("data/combat_skill_corpus.txt", "combat"),
)


def zurueck(zeile):
    return int(hashlib.sha1(zeile.encode("utf-8")).hexdigest(), 16) % 10 == 0


def teilen(ziel):
    for pfad, art in KORPORA:
        quelle = os.path.join(ROOT, pfad)
        behalten, weg = [], []
        for roh in open(quelle, encoding="utf-8"):
            zeile = roh.rstrip("\n")
            ist_daten = zeile.split("|", 1)[0].strip() == art and not zeile.startswith("#")
            if ist_daten and zurueck(zeile):
                weg.append(roh)
            elif ist_daten:
                behalten.append(roh)
            else:
                behalten.append(roh)
                weg.append(roh)
        n_weg = sum(1 for r in weg if r.split("|", 1)[0].strip() == art and not r.startswith("#"))
        n_alle = n_weg + sum(1 for r in behalten if r.split("|", 1)[0].strip() == art and not r.startswith("#"))
        aus = os.path.join(ziel, pfad)
        os.makedirs(os.path.dirname(aus), exist_ok=True)
        with open(aus, "w", encoding="utf-8") as f:
            f.writelines(weg)
        with open(quelle, "w", encoding="utf-8") as f:
            f.writelines(behalten)
        print(f"{pfad}: {n_weg} von {n_alle} {art}-Zeilen zurueckgehalten ({100 * n_weg / max(n_alle, 1):.1f} %)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    teilen(sys.argv[1])
