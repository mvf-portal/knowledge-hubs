#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unterscheidet die Versandkontrolle Planmaessiges von einem Ausfall?

Drei Fehlalarme hat diese Kontrolle hinter sich, und alle drei hatten
dieselbe Form: Ein Zustand, der die Mechanik bei der Arbeit zeigte, wurde
als Versaeumnis gemeldet.

  Wochenende   - Samstag und Sonntag terminiert kein Portal. Ohne
                 WOCHENENDE_AUS meldete sie jedes Wochenende zwoelf
                 fehlende Hubs.
  angehalten   - Am 24. und 25.11.2026 meldete sie abends "1 Hub(s) nicht
                 versendet" fuer genau den Hub, den der Torwaechter
                 morgens selbst angehalten hatte.
  terminiert   - Neunmal in den dreissig Tagen bis zum 20.12.2026 meldete
                 sie morgens "17 Hub(s) nicht versendet", waehrend im
                 Protokoll darunter siebzehnmal "schedule (geplant 10:00
                 Uhr)" stand. Der Versand war auf 10:00 terminiert, die
                 Kontrolle sah um 05:21 nach.

Die wichtigsten Faelle sind nicht die stillgelegten Fehlalarme, sondern die
Gegenproben: Ein Hub, den niemand angehalten hat und der trotzdem nicht
hinausging, MUSS weiter Alarm ausloesen, und eine Ausgabe, deren Sendezeit
verstrichen ist und die immer noch im Entwurf steht, ebenfalls. Ein Patch,
der einen Fehlalarm abstellt und dabei den echten Alarm mit abraeumt, waere
die schlechtere Fassung.

Diese Probe braucht KEIN Netz und keinen Mailchimp-Schluessel. Bis zum
20.12.2026 las sie die echten Statusdateien der Hubs und verlangte darin
den Stand vom 25.11.2026. Die Dateien werden jeden Morgen ueberschrieben,
also scheiterte sie ab dem 26.11.2026 an ihrer eigenen Vorbedingung und
hat seitdem nichts mehr geprueft - gemerkt hat es niemand, weil eine Probe,
die niemand aufruft, auch nicht meldet, dass sie nicht laeuft. Seitdem wird
alles nachgestellt, was von aussen kommt.

Aufruf:
    py scripts/versandkontrolle_probe.py
"""
from __future__ import annotations

import contextlib
import datetime as dt
import io
import os
import pathlib
import sys

HIER = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

import versandkontrolle as vk  # noqa: E402

MUSKEL = "mvf-portal/muskel-portal"
WISSEN = "mvf-portal/versorgungsforschung-portal"
KLIMA = "mvf-portal/klima-gesundheit-portal"
TAG = "2026-11-25"
STEMPEL = "25.11.2026"
PRAEFIX = {MUSKEL: "Muskel", WISSEN: "Wissen", KLIMA: "Klima"}


def kampagne(pre: str, status: str, gesendet: int = 0,
             sendezeit: str | None = None) -> dict:
    """Eine Mailchimp-Kampagne, wie die API sie liefert."""
    if sendezeit is None:
        sendezeit = "2026-11-25T09:00:00+00:00" if status == "sent" else ""
    return {"settings": {"title": f"{pre} {STEMPEL}"},
            "status": status, "emails_sent": gesendet,
            "send_time": sendezeit}


def lauf(portale: list[tuple[str, str]],
         staende: dict[str, tuple],
         gestoppt: tuple[str, ...] = ()) -> str:
    """Die Kontrolle einmal durchspielen und ihre Ausgabe zurueckgeben.

    `gestoppt` nennt die Repos, deren Statusdatei den Torwaechter-Stopp von
    TAG traegt. Nachgestellt wird `hole`, nicht `angehalten` - so laeuft die
    echte Entscheidung samt Datumsvergleich mit.
    """
    alt = (vk.PORTALE, vk.kampagnen, vk.praefix, vk.hole)
    alt_argv = sys.argv
    # Ohne Token legt main() keine Issue an. Eine Probe, die Meldungen in ein
    # oeffentliches Repo schreibt, waere schlimmer als keine Probe.
    alt_umgebung = {k: os.environ.pop(k, None)
                    for k in ("GH_TOKEN", "GITHUB_TOKEN")}
    os.environ["KNOWLEDGEHUBSMC"] = "probe-us6"
    try:
        vk.PORTALE = portale
        vk.praefix = lambda repo: PRAEFIX[repo]
        vk.hole = lambda repo: (
            {"stand": "gestoppt", "datum": TAG,
             "beanstandungen": ["das Empfaengersegment ist leer - niemand "
                                "wuerde die Ausgabe bekommen"]}
            if repo in gestoppt else {"stand": "versendet", "datum": TAG})
        vk.kampagnen = lambda _s: [
            kampagne(PRAEFIX[repo], *stand) for repo, stand in staende.items()]
        sys.argv = ["versandkontrolle.py", "--tag", TAG]
        fang = io.StringIO()
        with contextlib.redirect_stdout(fang):
            vk.main()
        return fang.getvalue()
    finally:
        vk.PORTALE, vk.kampagnen, vk.praefix, vk.hole = alt
        sys.argv = alt_argv
        os.environ.pop("KNOWLEDGEHUBSMC", None)
        for k, v in alt_umgebung.items():
            if v is not None:
                os.environ[k] = v


def main() -> int:
    abweichungen: list[str] = []

    def pruefen(nr: int, was: str, text: str,
                muss: list[str], darf_nie: list[str]) -> None:
        for m in muss:
            if m not in text:
                abweichungen.append(f"Fall {nr} ({was}): fehlt {m!r}")
        for d in darf_nie:
            if d in text:
                abweichungen.append(f"Fall {nr} ({was}): steht da, darf nicht: {d!r}")

    beide = [("Muskuloskelettal", MUSKEL), ("Versorgungsforschung", WISSEN)]

    # 1 Der Fall vom 24.11.2026: angehalten, Entwurf liegt da. Kein Alarm.
    t = lauf(beide, {MUSKEL: ("save", 0), WISSEN: ("sent", 47)},
             gestoppt=(MUSKEL,))
    pruefen(1, "angehalten, nicht versendet", t,
            ["-- Muskuloskelettal", "angehalten: das Empfaengersegment ist leer",
             "1 von 1 versendet.", "1 vom Torwächter angehalten"],
            ["!! Muskuloskelettal", "NICHT versendet"])

    # 2 Angehalten und trotzdem hinausgegangen. Das ist Alarm.
    t = lauf(beide, {MUSKEL: ("sent", 3), WISSEN: ("sent", 47)},
             gestoppt=(MUSKEL,))
    pruefen(2, "angehalten, aber versendet", t,
            ["!! Muskuloskelettal", "war gestoppt, ist aber versendet worden"],
            ["-- Muskuloskelettal"])

    # 3 Die Gegenprobe. Niemand hat angehalten, es ging trotzdem nicht raus.
    t = lauf(beide, {MUSKEL: ("sent", 3), WISSEN: ("save", 0)})
    pruefen(3, "echter Ausfall bleibt Alarm", t,
            ["!! Versorgungsforschung", "NICHT versendet"],
            ["-- Versorgungsforschung"])

    # 4 Alles sauber: keine Sonderzeile, kein Nachsatz.
    sauber = [("Versorgungsforschung", WISSEN), ("Klima", KLIMA)]
    t = lauf(sauber, {WISSEN: ("sent", 47), KLIMA: ("sent", 9)})
    pruefen(4, "alles versendet", t,
            ["2 von 2 versendet."],
            ["angehalten", "!!", "--", "terminiert"])

    # 5 Die Datumswache. Dieselbe Statusdatei, anderer Tag: Der Hub gilt
    #   NICHT als angehalten, denn ueber diesen Tag sagt sie nichts. Ohne
    #   sie ginge ein Hub, dessen Lauf heute gar nicht stattfand, als
    #   "planmaessig angehalten" durch.
    alt_hole = vk.hole
    try:
        vk.hole = lambda _r: {"stand": "gestoppt", "datum": "2026-11-24",
                              "beanstandungen": ["von gestern"]}
        if vk.angehalten(MUSKEL, TAG) is not None:
            abweichungen.append("Fall 5 (Datumswache): Statusdatei von gestern "
                                "wurde fuer heute anerkannt")
        vk.hole = lambda _r: {"stand": "gestoppt", "datum": TAG,
                              "beanstandungen": ["von heute"]}
        if vk.angehalten(MUSKEL, TAG) != "von heute":
            abweichungen.append("Fall 5 (Datumswache): Statusdatei von heute "
                                "wurde nicht anerkannt")
    finally:
        vk.hole = alt_hole

    # 6 Stehen die Regeln auch wirklich im Werk, oder nur hier in der Probe?
    quelle = (HIER / "versandkontrolle.py").read_text(encoding="utf-8")
    if "halt = angehalten(repo, a.tag)" not in quelle:
        abweichungen.append("Fall 6: versandkontrolle.py fragt den "
                            "Torwaechter gar nicht")
    if "von {zahl} versendet" in quelle:
        abweichungen.append("Fall 6: die alte Soll-Rechnung steht noch da")
    if "versaeumt(stand, sendezeit, jetzt)" not in quelle:
        abweichungen.append("Fall 6: versandkontrolle.py fragt nicht, ob der "
                            "Zustand ueberhaupt ein Versaeumnis ist")

    # --- Die terminierte Ausgabe, der Fall vom 20.12.2026 -----------------
    #
    # 7 Morgens terminiert auf 10:00: planmaessig, kein Alarm, und die
    #   Schlusszeile nennt sie, statt sie als Luecke zu zaehlen.
    kuenftig = (dt.datetime.now(vk.TZ) + dt.timedelta(hours=2)).isoformat()
    t = lauf(beide, {MUSKEL: ("schedule", 0, kuenftig),
                     WISSEN: ("schedule", 0, kuenftig)})
    pruefen(7, "terminiert und noch nicht faellig", t,
            ["…  Muskuloskelettal", "terminiert auf",
             "2 terminiert und noch nicht fällig"],
            ["!!", "nicht versendet", "NICHT versendet"])

    # 8 DIE GEGENPROBE ZU 7, und die wichtigere Haelfte: Die Sendezeit ist
    #   verstrichen, die Ausgabe steht immer noch auf schedule. Das ist ein
    #   Versaeumnis und muss Alarm bleiben. Ohne diesen Fall koennte die
    #   Entwarnung aus Fall 7 jeden liegengebliebenen Versand verschlucken.
    vergangen = (dt.datetime.now(vk.TZ) - dt.timedelta(hours=2)).isoformat()
    t = lauf(beide, {MUSKEL: ("schedule", 0, vergangen),
                     WISSEN: ("sent", 47)})
    pruefen(8, "Sendezeit verstrichen, immer noch terminiert", t,
            ["!! Muskuloskelettal", "immer noch nicht hinaus"],
            ["terminiert und noch nicht fällig"])

    # 9 Terminiert ohne Sendezeit: Dann ist nicht festzustellen, ob die
    #   Ausgabe noch kommt. Im Zweifel Alarm - eine Wache, die bei
    #   unklarer Lage schweigt, ist keine.
    t = lauf(beide, {MUSKEL: ("schedule", 0, ""), WISSEN: ("sent", 47)})
    pruefen(9, "terminiert ohne Sendezeit", t,
            ["!! Muskuloskelettal"],
            ["terminiert und noch nicht fällig"])

    # 10 'sending' heisst, Mailchimp verschickt in diesem Augenblick. Die
    #    Sendezeit liegt dann hinter uns, und trotzdem ist das kein
    #    Versaeumnis.
    t = lauf(beide, {MUSKEL: ("sending", 0, vergangen), WISSEN: ("sent", 47)})
    pruefen(10, "wird gerade versendet", t,
            ["…  Muskuloskelettal", "wird gerade versendet"],
            ["!! Muskuloskelettal"])

    # 11 Die Entscheidung einzeln, ohne den ganzen Lauf drumherum.
    jetzt = dt.datetime.now(vk.TZ)
    vorhin = jetzt - dt.timedelta(hours=1)
    gleich = jetzt + dt.timedelta(hours=1)
    for stand, zeit, soll, was in (
            ("schedule", gleich, False, "terminiert, Zeit kommt noch"),
            ("schedule", vorhin, True, "terminiert, Zeit verstrichen"),
            ("schedule", None, True, "terminiert ohne Zeit"),
            ("sending", vorhin, False, "verschickt gerade"),
            ("save", gleich, True, "Entwurf"),
            ("paused", None, True, "angehalten bei Mailchimp")):
        ist = vk.versaeumt(stand, zeit, jetzt)
        if ist is not soll:
            abweichungen.append(f"Fall 11 ({was}): versaeumt() sagt {ist}, "
                                f"erwartet {soll}")

    for z in abweichungen:
        print(f"  ABWEICHUNG {z}")
    print(f"\n{len(abweichungen)} Abweichung(en).")
    return 1 if abweichungen else 0


if __name__ == "__main__":
    raise SystemExit(main())
