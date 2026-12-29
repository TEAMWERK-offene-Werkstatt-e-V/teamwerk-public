#!/usr/bin/env python3
"""Prüfung und Index für das Vereinswissen.

Aufruf:
  python scripts/vereinswissen.py index            # index.md neu schreiben
  python scripts/vereinswissen.py pruefen          # Regeln prüfen (Ausgabe als Warnungen)
  python scripts/vereinswissen.py abgelaufen       # Seiten mit überschrittenem Ablauf auflisten

Die Stufe des Repos kommt aus der Umgebungsvariable STUFE (public, mitglieder, vorstand).
Nur Python-Standardbibliothek.
"""
import datetime
import os
import re
import sys

STUFE = os.environ.get("STUFE", "mitglieder")
ORG = "TEAMWERK-offene-Werkstatt-e-V"
# Repos, auf die aus der jeweiligen Stufe nicht verlinkt werden darf (Regel: kein Link auf Gesperrtes).
VERBOTENE_ZIELE = {
    "public": None,  # None = alle Repos der Organisation außer teamwerk-public
    "mitglieder": {"teamwerk-vorstand", "org-admin"},
    "vorstand": set(),
}
OHNE_KOPFZEILE = {"README.md", "AGENTS.md", "CLAUDE.md", "index.md"}
ERLAUBTE_ADRESSEN = re.compile(r"^(vorstand|it|info|kontakt|wissen|presse)@teamwerk-verein\.de$", re.I)

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
TELEFON = re.compile(r"(?<![\w/.-])(?:\+49|0049|0)[1-9]\d{1,4}[ /-]?\d{3,}(?:[ -]?\d+)*(?![\w/.-])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?\d{4}){4}(?:[ ]?\d{1,4})?\b")
GEHEIM = re.compile(r"(passwort|password|token|api[_-]?key|secret)\s*[:=]\s*\S{6,}", re.I)
LINK = re.compile(r"github\.com/" + re.escape(ORG) + r"/([\w.-]+)", re.I)
KOPF = re.compile(r"^>\s*\*\*Stand vom:\*\*")
FELD = lambda name: re.compile(r"\*\*" + name + r":\*\*\s*([^·\n]+)")


def seiten():
    for wurzel, ordner, dateien in os.walk("."):
        ordner[:] = [o for o in ordner if not o.startswith(".")]
        for name in sorted(dateien):
            if name.endswith(".md"):
                yield os.path.relpath(os.path.join(wurzel, name), ".").replace(os.sep, "/")


def kopfzeile(text):
    for zeile in text.splitlines()[:8]:
        if KOPF.match(zeile):
            return zeile
    return None


def titel(text, pfad):
    for zeile in text.splitlines():
        if zeile.startswith("# "):
            return zeile[2:].strip()
    return pfad


def index_text():
    gruppen = {}
    for pfad in seiten():
        if pfad in ("index.md", "AGENTS.md", "CLAUDE.md"):
            continue
        with open(pfad, encoding="utf-8") as f:
            text = f.read()
        ordner = os.path.dirname(pfad) or "Startseite"
        gruppen.setdefault(ordner, []).append(f"- [{titel(text, pfad)}]({pfad})")
    zeilen = ["# Index", "", "Eine Zeile pro Seite, automatisch erzeugt (`python scripts/vereinswissen.py index`).", ""]
    for ordner in sorted(gruppen, key=lambda o: (o != "Startseite", o)):
        zeilen += [f"## {ordner}", ""] + gruppen[ordner] + [""]
    return "\n".join(zeilen)


def pruefen():
    befunde = []
    verboten = VERBOTENE_ZIELE.get(STUFE, set())
    for pfad in seiten():
        if pfad.startswith("vorlagen/"):
            continue
        with open(pfad, encoding="utf-8") as f:
            text = f.read()
        name = os.path.basename(pfad)
        if name not in OHNE_KOPFZEILE:
            kopf = kopfzeile(text)
            if not kopf:
                befunde.append((pfad, 1, "Kopfzeile fehlt (siehe vorlagen/seite.md)"))
            else:
                sicht = FELD("Sichtbarkeit").search(kopf)
                if sicht and sicht.group(1).strip().lower() != STUFE:
                    befunde.append((pfad, 1, f"Sichtbarkeit „{sicht.group(1).strip()}“ passt nicht zur Stufe {STUFE}"))
                for feld in ("Stand vom", "Ablauf"):
                    if not FELD(feld).search(kopf):
                        befunde.append((pfad, 1, f"Feld „{feld}“ fehlt in der Kopfzeile"))
        for nr, zeile in enumerate(text.splitlines(), 1):
            for treffer in EMAIL.findall(zeile):
                if not ERLAUBTE_ADRESSEN.match(treffer):
                    befunde.append((pfad, nr, "E-Mail-Adresse gefunden (Rollen statt Personen)"))
            if TELEFON.search(zeile):
                befunde.append((pfad, nr, "mögliche Telefonnummer gefunden"))
            if IBAN.search(zeile):
                befunde.append((pfad, nr, "mögliche IBAN gefunden"))
            if GEHEIM.search(zeile):
                befunde.append((pfad, nr, "mögliche Zugangsdaten gefunden"))
            for ziel in LINK.findall(zeile):
                ziel_l = ziel.lower()
                if verboten is None and ziel_l != "teamwerk-public":
                    befunde.append((pfad, nr, f"Link auf {ziel} aus der öffentlichen Stufe"))
                elif verboten and ziel_l in {v.lower() for v in verboten}:
                    befunde.append((pfad, nr, f"Link auf {ziel} aus der Stufe {STUFE} (engere Stufe)"))
    if os.path.exists("index.md"):
        with open("index.md", encoding="utf-8") as f:
            if f.read().strip() != index_text().strip():
                befunde.append(("index.md", 1, "index.md ist nicht aktuell"))
    else:
        befunde.append(("index.md", 1, "index.md fehlt"))
    return befunde


def abgelaufen():
    heute = datetime.date.today()
    liste = []
    for pfad in seiten():
        with open(pfad, encoding="utf-8") as f:
            kopf = kopfzeile(f.read())
        treffer = kopf and FELD("Ablauf").search(kopf)
        if treffer:
            try:
                datum = datetime.date.fromisoformat(treffer.group(1).strip())
            except ValueError:
                continue
            if datum <= heute:
                liste.append((pfad, datum))
    return liste


def main():
    befehl = sys.argv[1] if len(sys.argv) > 1 else "pruefen"
    if befehl == "index":
        with open("index.md", "w", encoding="utf-8") as f:
            f.write(index_text() + "\n")
    elif befehl == "pruefen":
        befunde = pruefen()
        for pfad, nr, meldung in befunde:
            # GitHub zeigt ::warning direkt an der Zeile im Pull Request an
            print(f"::warning file={pfad},line={nr}::{meldung}")
        print(f"{len(befunde)} Hinweis(e) für Stufe {STUFE}.")
        if befunde and os.environ.get("STRENG") == "1":
            sys.exit(1)
    elif befehl == "abgelaufen":
        for pfad, datum in abgelaufen():
            print(f"- [ ] [{pfad}]({pfad}) (Ablauf {datum:%d.%m.%Y})")
    else:
        sys.exit(f"Unbekannter Befehl: {befehl}")


if __name__ == "__main__":
    main()
