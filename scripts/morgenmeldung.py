#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ein Lebenszeichen jeden Werktagmorgen, auch wenn alles in Ordnung ist.

Angelegt am 25.11.2026, weil Peter eine Woche nicht am Rechner ist und sich
darauf verlassen koennen muss, dass die Newsletter hinausgehen.

**Der Unterschied zu allem, was es schon gibt:** Laufwache, Sammelbericht und
Versandkontrolle melden sich nur, wenn etwas auffaellt. Das ist im Alltag
richtig, taugt aber nicht fuer eine Abwesenheit. Wer eine Woche lang nichts
hoert, weiss nicht, ob alles gut ging oder ob die Wache selbst still steht.
Diese Meldung kommt deshalb JEDEN Werktag, und ihr Ausbleiben ist dann selbst
das Alarmzeichen. Siehe das Gedaechtnis unter vermerk-bezeugt-anwesenheit.

Geprueft wird nichts Neues. Das Skript ruft die vorhandenen Pruefungen
auf und fasst sie zusammen. Die ersten beiden laufen trocken, die dritte
nicht mehr: Seit dem 03.12.2026 zieht sie zurueckliegende Klone nach,
statt denselben Handgriff jeden Morgen zu verlangen. Was sie geholt hat,
steht im Text der Mail, und in den Betreff kommt nur, was das Holen
ueberlebt hat.

    laufwache.py --trocken --ohne-mail   Ist heute jeder der 20 Hubs gelaufen?
    versand_bericht.py --trocken         Was wurde terminiert, was gestoppt?
    klon_wache.py --still --nachziehen   Klone holen, Rest melden
    ../vf-landkarte/dachband_taeglich.py  Dach-Band bauen und ausliefern

Die Kernaussage steht im BETREFF, nicht im Text. Peter liest sie unterwegs
am Telefon, und dort sieht er oft nur die Betreffzeile.

Aufruf:
    py scripts/morgenmeldung.py              # pruefen und melden
    py scripts/morgenmeldung.py --ohne-mail  # nur ausgeben, nichts senden

Geplante Aufgabe: "MVF Morgenmeldung", werktags 08:00 Ortszeit. Das ist nach
dem Lauf (05:20) und nach der Kontrolle (07:00), und es bleiben zwei Stunden
bis zum Versand um 10:00, um noch einzugreifen.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HIER = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

TZ = ZoneInfo("Europe/Berlin")
# Dieselbe Adresse wie die Laufwache, aus ihr geholt statt hier wiederholt.
from laufwache import MELDEADRESSE, melden  # noqa: E402

GRENZE = 600  # Sekunden je Pruefung, danach gilt sie als haengend


def pruefung(name: str, befehl: list[str]) -> tuple[str, bool]:
    """Eine Pruefung laufen lassen. Rueckgabe: Ausgabe und ob sie durchkam.

    Eine Pruefung, die abstuerzt oder haengt, darf die Meldung nicht
    verhindern. Sonst faellt genau in dem Moment die Nachricht aus, in dem
    etwas nicht stimmt.
    """
    try:
        r = subprocess.run([sys.executable, *befehl], capture_output=True,
                           text=True, encoding="utf-8", errors="replace",
                           cwd=str(HIER.parent), timeout=GRENZE)
        text = (r.stdout or "") + (r.stderr or "")
        return text.strip(), r.returncode == 0
    except subprocess.TimeoutExpired:
        return f"{name}: nach {GRENZE // 60} Minuten noch nicht fertig.", False
    except Exception as e:  # noqa: BLE001
        return f"{name}: liess sich nicht ausfuehren ({e}).", False


def zaehlen(bericht: str) -> tuple[int, int, int]:
    """Terminiert, gestoppt und ohne Statusdatei - aus dem Sammelbericht.

    Gezaehlt werden die Zeichen, die der Bericht selbst setzt. Die Zahlen aus
    seiner Kopfzeile noch einmal zu lesen waere eine zweite Stelle, an der sich
    dieselbe Angabe aendern kann.
    """
    return (len(re.findall(r"^- ✅ ", bericht, re.M)),
            len(re.findall(r"^- ⛔ ", bericht, re.M)),
            len(re.findall(r"^- \? ", bericht, re.M)))


def main() -> int:
    ohne_mail = "--ohne-mail" in sys.argv
    jetzt = dt.datetime.now(TZ)
    tag = jetzt.strftime("%d.%m.")

    wache, wache_ok = pruefung("Laufwache",
                               ["scripts/laufwache.py", "--trocken", "--ohne-mail"])
    bericht, bericht_ok = pruefung("Sammelbericht",
                                   ["scripts/versand_bericht.py", "--trocken"])
    # Dritte Pruefung seit 01.12.2026: Haengen die Portal-Klone auf diesem
    # Rechner hinter dem ausgelieferten Stand? Am 01.12. lagen siebzehn von
    # zwanzig sechzehn Laeufe zurueck, eine Woche lang, ohne dass es auffiel.
    # Der Code war in Ordnung, es sah nur niemand hin. Diese Zeile ist die
    # Reparatur, nicht das Aufraeumen von damals.
    # Seit dem 03.12.2026 mit --nachziehen. Der Rueckstand kam taeglich
    # wieder, weil die Laeufe auf GitHub arbeiten und hier niemand holt,
    # und eine Warnung, die jeden Morgen denselben Handgriff verlangt,
    # wird nach einer Woche ueberlesen. Gezogen wird nur, wo nichts zu
    # verlieren ist, siehe nachziehen() in klon_wache.py.
    klone, klone_ok = pruefung("Klon-Wache",
                               ["scripts/klon_wache.py", "--still",
                                "--nachziehen"])

    # Vierte Pruefung seit 05.12.2026, und die einzige, die etwas
    # VEROEFFENTLICHT. Zehn der dreizehn Zahlen im Dach-Band auf
    # wissen.m-vf.de kommen aus Bestaenden, die es nur auf diesem Rechner
    # gibt. Sie alterten, bis jemand die Kette von Hand aufrief, und am
    # 03.12.2026 stand dort der Stand vom 2. November.
    #
    # ⚠ MUSS NACH DER KLON-WACHE LAUFEN. Die Kette liest die Hub-Klone,
    # und die zieht die Wache eine Zeile hoeher nach. Umgekehrt baute sie
    # das Band aus dem Stand von gestern.
    #
    # Gepusht wird nur, wenn der Fingerabdruck belegt, dass ausserhalb der
    # Bandmarken kein Byte anders ist. Sonst bleibt alles liegen und
    # dieser Schritt gibt 1 zurueck.
    band, band_ok = pruefung("Dach-Band",
                             ["../vf-landkarte/dachband_taeglich.py"])

    terminiert, gestoppt, ohne = zaehlen(bericht)
    # Was die Laufwache als auffaellig markiert, steht in ihren Zeilen mit !!
    # oder mit "KEIN Lauf". Beide Formen stammen aus pruefen() in laufwache.py.
    fehlend = len(re.findall(r"^(!!|\?) ", wache, re.M))

    # Der Betreff traegt die Entscheidung. Alles, was nicht glatt ist, kommt
    # nach vorn, damit es auf einem Telefonbildschirm nicht abgeschnitten wird.
    warnungen = []
    if not wache_ok:
        warnungen.append("Laufwache gestoert")
    if not bericht_ok:
        warnungen.append("Sammelbericht gestoert")
    # Die Wache gibt 1 zurueck, wenn ein Klon abweicht, und 2, wenn sie
    # studien.json nicht erreicht. Beides gehoert in den Betreff, aber als
    # verschiedene Saetze: Ein Rueckstand ist ein Befund, ein nicht
    # erreichbarer Server ist keine Aussage.
    if not klone_ok:
        warnungen.append("Klone weichen ab"
                         if "ACHTUNG" in klone else "Klon-Wache ohne Aussage")
    if not band_ok:
        # Das Band steht dann auf dem Stand des letzten geglueckten Laufs,
        # und sein sichtbares Standdatum sagt das auch. Gefaehrlich ist
        # nicht der alte Stand, sondern dass niemand davon erfaehrt.
        warnungen.append("Dach-Band nicht gebaut")
    if fehlend:
        warnungen.append(f"{fehlend} Lauf/Laeufe fehlen")
    if ohne:
        warnungen.append(f"{ohne} ohne Statusdatei")
    if not terminiert and jetzt.weekday() < 5:
        warnungen.append("KEINE Ausgabe terminiert")

    if warnungen:
        betreff = f"ACHTUNG Hubs {tag}: " + ", ".join(warnungen)
    else:
        betreff = f"Hubs {tag}: {terminiert} terminiert, alles planmaessig"
        if gestoppt:
            betreff += f", {gestoppt} angehalten"

    kopf = [betreff, "",
            f"Stand {jetzt:%d.%m.%Y %H:%M} Uhr. Versand ist um 10:00 Uhr.", ""]
    if not warnungen:
        kopf += ["Es ist nichts zu tun. Diese Meldung kommt jeden Werktag,",
                 "auch wenn alles in Ordnung ist. Bleibt sie aus, stimmt",
                 "etwas nicht mit dem Rechner oder mit dieser Aufgabe.", ""]
    else:
        kopf += ["Absagen geht bis zur letzten Minute: Kampagnenlink oeffnen",
                 "und in Mailchimp auf Unschedule druecken.", ""]

    text = "\n".join(kopf + ["== Laufwache ==", wache, "",
                             "== Was heute terminiert ist ==", bericht, "",
                             "== Portal-Klone auf diesem Rechner ==", klone,
                             "", "== Dach-Band auf wissen.m-vf.de ==", band])
    print(text)

    if ohne_mail:
        print("\n(--ohne-mail: nichts gesendet)")
        return 1 if warnungen else 0

    if melden(betreff, text):
        print(f"\nGemeldet an {MELDEADRESSE}.")
    else:
        # Ohne Outlook bleibt die Meldung liegen. Das ist der eine Fall, in
        # dem das Schweigen nicht am Betrieb liegt, sondern an dieser Aufgabe.
        print("\nMeldung NICHT gesendet, Outlook war nicht erreichbar.")
        return 2
    return 1 if warnungen else 0


if __name__ == "__main__":
    raise SystemExit(main())
