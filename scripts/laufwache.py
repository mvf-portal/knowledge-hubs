#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Taeglicher Blick um 09:00: Sind die naechtlichen Laeufe wirklich gelaufen?

Am 27.08.2026 hat GitHub die geplanten Laeufe ALLER dreizehn Repos nicht
gestartet - zeitgleich mit einer Stoerung der Billing-Dienste, waehrend die
Statusseite fuer Actions "operational" meldete. Manuelles Starten funktionierte
die ganze Zeit; nur der Scheduler schwieg. Es kam kein einziger Newsletter, und
gemerkt hat es niemand, weil ein AUSGEBLIEBENER Lauf nichts meldet: keine
fehlgeschlagene Aktion, keine Mail, kein Eintrag - nur Stille.

Diese Wache laeuft deshalb ausserhalb von GitHub, auf diesem Rechner. Sie sieht
nach, ob es fuer heute einen erfolgreichen Lauf gibt, stoesst fehlende an und
meldet sich per Outlook. Um 09:00 bleibt eine Stunde bis zum Versand um 10:00 -
genug fuer den Lauf (ein bis zwei Minuten) und fuer einen Blick von Hand.

Innerhalb von GitHub greift bereits ein zweiter Zeitplan um 05:30 UTC. Diese
Wache ist die Stufe darunter: Sie faengt den Fall, dass GitHub ueberhaupt keinen
Zeitplan ausfuehrt.

Aufruf:
    py scripts/laufwache.py                # pruefen, fehlende anstossen, melden
    py scripts/laufwache.py --trocken      # nur pruefen und berichten
    py scripts/laufwache.py --ohne-mail    # ohne Outlook, nur Protokoll
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TZ = ZoneInfo("Europe/Berlin")
WURZEL = pathlib.Path(__file__).resolve().parent.parent
PROTOKOLL = WURZEL / "laufwache.log"
MELDEADRESSE = "stegmaier@m-vf.de"

# ACHTUNG: Diese Liste wird NICHT von portale_pflegen.py erzeugt, anders als
# PORTALE in versand_bericht.py, studien_sammeln.py und abfrage_wache.py. Sie
# steht bewusst daneben - die Wache prueft nur, was der Dirigent auch weckt,
# und der weckt nur, was versenden soll. Ein neuer Hub gehoert deshalb von Hand
# hierher UND in dirigent.yml; portale.json allein genuegt nicht.
#
LAEUFE = [
    ("Versorgungsforschung", "mvf-portal/versorgungsforschung-portal", "update-studies.yml"),
    ("Hitze, Klima & Gesundheit", "mvf-portal/klima-gesundheit-portal", "update-studies.yml"),
    ("Digitalisierung, KI & Gesundheit", "mvf-portal/ki-gesundheit-portal", "update-studies.yml"),
    ("Pflege & Langzeitversorgung", "mvf-portal/pflege-portal", "update-studies.yml"),
    ("Gesundes Altern & Longevity", "mvf-portal/longevity-portal", "update-studies.yml"),
    ("Gesundheitskompetenz", "mvf-portal/healthliteracy-portal", "update-studies.yml"),
    ("Impfen & Praevention", "mvf-portal/impfen-portal", "update-studies.yml"),
    ("NCD/Chronische Krankheiten", "mvf-portal/ncd-portal", "update-studies.yml"),
    ("Geschlechtersensible Medizin", "mvf-portal/gender-portal", "update-studies.yml"),
    ("Adipositas", "mvf-portal/adipositas-portal", "update-studies.yml"),
    ("Patientensicherheit", "mvf-portal/safety-portal", "update-studies.yml"),
    ("Psychische Gesundheit", "mvf-portal/mental-portal", "update-studies.yml"),
    # Nachgetragen am 25.12.2026: Der Hub stand in portale.json und im
    # Sammelbericht, aber weder hier noch in dirigent.yml. Er wurde deshalb
    # nie geweckt, hatte seit dem 21.12.2026 keinen Lauf, und der Bericht
    # meldete das nicht, weil ein Hub ohne Statusdatei von heute und ohne
    # WARTEND-Eintrag dort gar nicht erst auftaucht.
    ("Schlafmedizin", "mvf-portal/schlaf-portal", "update-studies.yml"),
    ("Onkologie", "mvf-portal/onkologie-portal", "update-studies.yml"),
    ("Kardiologie", "mvf-portal/kardio-portal", "update-studies.yml"),
    ("Diabetes", "mvf-portal/diabetes-portal", "update-studies.yml"),
    # Seit 13.11.2026 (neue Hubs der Hub-Sitzung):
    ("Augenheilkunde", "mvf-portal/auge-portal", "update-studies.yml"),
    ("Muskuloskelettale Erkrankungen", "mvf-portal/muskel-portal", "update-studies.yml"),
    ("Kinder- und Jugendmedizin", "mvf-portal/kinder-portal", "update-studies.yml"),
    ("Neurologie", "mvf-portal/neuro-portal", "update-studies.yml"),
    ("Genommedizin & Seltene Erkrankungen", "mvf-portal/genom-portal", "update-studies.yml"),
    # Seit 01.01.2027 scharf: Anmeldekette auf dem MVF-Server steht
    ("Regionale Versorgung", "mvf-portal/regio-portal", "update-studies.yml"),
    ("Notfall- & Akutversorgung", "mvf-portal/notfall-portal", "update-studies.yml"),
    ("Öffentlicher Gesundheitsdienst", "mvf-portal/oegd-portal", "update-studies.yml"),
    ("Dermatologie", "mvf-portal/derma-portal", "update-studies.yml"),
    ("Rehabilitation & Teilhabe", "mvf-portal/reha-portal", "update-studies.yml"),
]

# Hubs, die Studien holen, aber noch NICHT versenden, und mit eigenem Takt.
#
# Sie stehen nicht in LAEUFE, weil die Begruendung dieser Liste zwei Teile hat
# ("die Wache prueft nur, was der Dirigent weckt, und der weckt nur, was
# versenden soll") und bei diesen Hubs nur der erste gilt. Der Dirigent weckt
# sie in einem eigenen Schritt mit nur_studien=true.
#
# ⚠ EIN TAKT, ZWEI STELLEN. Dieselbe Rechnung steht im Dirigenten als Shell
# (.github/workflows/dirigent.yml, Schritt "Hubs mit eigenem Takt"). Das ist
# derselbe bewusste Preis wie bei spuren_von_heute() daneben, und dagegen hilft
# dasselbe: `py scripts/takt_probe.py` vergleicht beide Fassungen ueber ein
# ganzes Jahr, Tag fuer Tag.
#
# ⚠ NICHT ueber die Kalenderwoche gerade/ungerade rechnen. 2026 hat eine KW 53,
# und dann liegen zwischen dem 21.12.2026 (KW 52) und dem 11.01.2027 (KW 2)
# DREI Wochen statt zwei. Gezaehlt wird in Tagen seit dem Anker, modulo Takt.
# Der Anker ist der erste Lauf, Montag der 07.12.2026.
ANKER_TAKT = dt.date(2026, 12, 7)
LAEUFE_STUDIEN: list[tuple[str, str, str, int]] = [
    # Name, Repo, Workflow, Takt in Tagen
    #
    # LEER SEIT 10.12.2026. Landmark-Studien stand hier vom 05.12. an mit
    # Takt 14. Peter hatte das Portal am 05.12.2026 zurueckgestellt, der
    # Eintrag ist deshalb heraus. Dieselbe Entscheidung wie HUBS_TAKT im
    # Dirigenten, und beide muessen gleich bleiben. Das prueft takt_probe.py.
]


def takt_faellig(d: dt.date, takt: int) -> bool:
    """Ist heute ein Lauftag? Tage seit dem Anker, teilbar durch den Takt."""
    return (d - ANKER_TAKT).days % takt == 0


def naechster_takttag(d: dt.date, takt: int) -> dt.date:
    """Der naechste Lauftag nach d, d selbst nicht mitgerechnet."""
    rest = (d - ANKER_TAKT).days % takt
    return d + dt.timedelta(days=takt - rest if rest else takt)

# Der Sammelbericht wird mitgeprueft - faellt er aus, faellt die einzige
# taegliche Rueckmeldung ueber alle Hubs aus -, aber NICHT in derselben Runde
# wie die Hubs. Er steht deshalb hier und nicht in LAEUFE.
#
# Bis zum 21.09.2026 war er der sechzehnte Eintrag der Liste, und die Schleife
# stiess ihn im selben Durchgang an wie die fuenfzehn Hubs. An jedem Morgen, an
# dem GitHubs Cron ausfiel, weckte die Wache also den Berichterstatter
# gleichzeitig mit denen, ueber die er berichten sollte: Er las den Stand von
# vorgestern und meldete "Heute ist keine Ausgabe terminiert" - waehrend die
# Hubs nebenan gerade terminierten. Am 21.09.2026 (Montag, Versandtag) stand
# das fuer alle fuenfzehn Hubs in der Mail, obwohl alle fuenfzehn Ausgaben
# sauber fuer 10:00 Uhr standen.
#
# Eine falsche Entwarnung ist schlimmer als gar keine Meldung: Beim naechsten
# Mal haelt man eine echte Stoerung fuer denselben Fehlalarm.
SAMMELBERICHT = ("Sammelbericht", "mvf-portal/knowledge-hubs", "versand-bericht.yml")

# --- Die Spuren: Wochen- und Monatsausgabe --------------------------------
#
# Eingerichtet am 14.11.2026, erstmals gelaufen am Freitag, 20.11.2026. An
# jenem Morgen liefen alle zwanzig Wochenausgaben sauber durch, fuenf wurden
# terminiert und fuenfzehn vom Torwaechter wegen leerem Empfaengersegment
# gestoppt - und KEINE EINZIGE DAVON STAND UNTER BEOBACHTUNG. Diese Wache sah
# bis dahin ausschliesslich auf `update-studies.yml`. Ein roter Lauf der
# Wochenausgabe waere lautlos geblieben, genau der Fall, gegen den diese Wache
# ueberhaupt gebaut wurde.
#
# Der Kalender steht hier ZUM DRITTEN MAL: einmal als Shell im Dirigenten
# (.github/workflows/dirigent.yml, Schritt "Welche Ausgabe ist heute faellig"),
# einmal als `spur_faellig()` in mailchimp_entwurf.py, und jetzt hier. Das ist
# bewusst und nicht aus Versehen: Diese Wache soll NICHT von hub-scripts
# abhaengen - sie laeuft auch auf dem Redaktionsrechner, wo ein anderer Stand
# jenes Repos liegt, und eine Wache, die mit dem Ueberwachten zusammen
# ausfaellt, ist keine. Der Preis ist, dass die drei auseinanderlaufen koennen.
# Dagegen hilft nur Nachmessen: `py scripts/spur_kalender_probe.py` vergleicht
# diese Fassung ueber ein ganzes Jahr mit der Regel des Dirigenten.
SPUR_WORKFLOW = "newsletter-spur.yml"
SPUR_NAME = {"woche": "Wochenausgabe", "monat": "Monatsausgabe"}


def spuren_von_heute(d: dt.date) -> list[str]:
    """Welche Spuren heute faellig sind - dieselbe Regel wie im Dirigenten.

    woche: jeden Freitag.
    monat: der erste WERKTAG des Monats. Faellt der Erste auf einen Samstag,
    ist es der dritte (Montag), faellt er auf einen Sonntag, der zweite.
    Beides zugleich gibt es, wenn der Monatserste ein Freitag ist.
    """
    tag = d.weekday() + 1          # 1 = Montag ... 7 = Sonntag
    num = d.day
    aus = []
    if tag == 5:
        aus.append("woche")
    if tag <= 5 and (num == 1 or (num in (2, 3) and tag == 1)):
        aus.append("monat")
    return aus


GH = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"


def gh_ruf(*args: str) -> subprocess.CompletedProcess:
    """gh mit abgeschaltetem Pager - sonst wartet die Aufgabe auf eine Taste.

    CREATE_NO_WINDOW: Die Aufgabe laeuft unter pyw.exe ohne Konsole; jedes
    gh.exe bekaeme sonst ein eigenes schwarzes Fenster (Beschwerde 10.10.2026).
    """
    return subprocess.run([GH, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120,
                          env={**__import__("os").environ, "GH_PAGER": "cat", "PAGER": "cat"},
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


# Ein einzelner Fehlschlag der Abfrage ist kein Befund, sondern meist ein
# Aussetzer. Am 11.09.2026 um 09:00 kam `gh run list` fuer das Safety-Portal
# mit einem Fehlercode zurueck - 23 Minuten zuvor und unmittelbar danach lief
# dieselbe Abfrage einwandfrei. Nachgestellt werden konnte nichts: kein Rate
# Limit (4997 von 5000 frei), keine Zeitueberschreitung, dreimal sauber
# wiederholt.
#
# Das Wiederholen ist hier unbedenklich, weil nur GELESEN wird. Fuer
# anstossen() gilt das ausdruecklich NICHT - ein zweiter Versuch waere dort ein
# zweiter Lauf und damit womoeglich ein zweiter Newsletter.
ABFRAGE_VERSUCHE = 3
ABFRAGE_PAUSE = 5


def laeufe_von_heute(repo: str, workflow: str, heute: str) -> list[dict]:
    """Die heutigen Laeufe dieses Workflows, neueste zuerst.

    Gefiltert wird in Python und nicht ueber --created: Die Suchsyntax von gh
    rechnet in UTC, und ein Lauf um 05:30 UTC gehoert zum deutschen Heute.
    """
    for versuch in range(1, ABFRAGE_VERSUCHE + 1):
        r = gh_ruf("run", "list", "-R", repo, "--workflow", workflow, "--limit", "20",
                   "--json", "status,conclusion,createdAt,databaseId,event")
        if r.returncode == 0:
            break
        if versuch < ABFRAGE_VERSUCHE:
            time.sleep(ABFRAGE_PAUSE)
    else:
        # Alles protokollieren, was der Prozess hergibt. Bis zum 11.09.2026
        # stand hier nur stderr - und weil gh an diesem Morgen mit leerer
        # Fehlerausgabe zurueckkam, lautete die Meldung "gh run list
        # fehlgeschlagen: " und sagte nichts. Ein Fehler, der sich nicht
        # beschreiben laesst, ist beim naechsten Mal nicht zu finden.
        raise RuntimeError(
            f"gh run list fehlgeschlagen nach {ABFRAGE_VERSUCHE} Versuchen: "
            f"Rueckgabewert {r.returncode}, "
            f"Fehlerausgabe {r.stderr.strip()[:200] or '(leer)'}, "
            f"Ausgabe {r.stdout.strip()[:200] or '(leer)'}")
    aus = []
    for j in json.loads(r.stdout or "[]"):
        wann = dt.datetime.fromisoformat(j["createdAt"].replace("Z", "+00:00")).astimezone(TZ)
        if wann.date().isoformat() == heute:
            aus.append({**j, "wann": wann})
    return aus


# Der Dirigent weckt dieselben Repos wie diese Wache. Laeuft er noch, ist er
# zustaendig - und die Wache haelt still.
#
# Am 13.09.2026 tat sie es nicht: GitHub liess den um 04:20 Uhr angelegten
# Dirigenten-Lauf zwei Stunden und zehn Minuten auf einen Runner warten. Um
# 08:30 Uhr sah die Wache fuer die ersten drei Portale "KEIN Lauf heute" und
# stiess sie an - fuenf Sekunden bevor der Dirigent dasselbe tat. Beide Laeufe
# holten die Studien, beide wollten pushen, der zweite bekam
# "! [rejected] main -> main". Ab dem vierten Portal waren die Anstoesse des
# Dirigenten sichtbar, deshalb traf es genau die ersten drei.
DIRIGENT_REPO = "mvf-portal/knowledge-hubs"
DIRIGENT_WORKFLOW = "dirigent.yml"

# Wann der Dirigent den Tag anstoesst. Der MVF-Server ruft ihn um 04:20 UTC;
# gemessen am 20.12.2026 ueber zwoelf Tage begann jeder Lauf zwischen
# 04:20:04 und 04:20:14 UTC. Das Wecken der zwanzig Hubs zieht sich danach
# bis 04:27, die Wochen- und Monatsausgabe startet er gegen 04:55.
#
# Die Wache auf dem Redaktionsrechner laeuft um 05:00 und 08:00 Ortszeit,
# die erste Runde also ZWANZIG MINUTEN VOR dem Dirigenten. Sie findet dann
# zwangslaeufig "KEIN Lauf heute" vor - nicht weil etwas fehlt, sondern weil
# der Tag noch nicht angefangen hat. Anstossen soll sie trotzdem, denn genau
# dafuer ist sie da. Melden soll sie es nicht: Am 20.12.2026 scheiterte der
# von ihr angestossene neuro-Lauf um 05:12 an der PMID-Schwelle, der
# Dirigent weckte ihn um 05:26 noch einmal, und der Lauf gelang. Die Mail
# "1 Lauf/Laeufe heute frueh gescheitert" ging um 05:13 hinaus, also
# dreizehn Minuten bevor sich die Sache von selbst erledigte.
#
# Stummgestellt wird damit nichts. Die Runde um 08:00 laeuft NACH dem
# Dirigenten und gilt wegen AUSLOESER_BIS = 8 als Kontrolle, die jede
# Luecke meldet. Was um 05:00 nur im Protokoll steht, geht um 08:00 als
# Mail hinaus, falls es dann noch offen ist.
DIRIGENT_START_UTC = dt.time(4, 20)


def dirigent_kommt_noch(jetzt: dt.datetime) -> bool:
    """Steht der Dirigentenlauf von heute noch bevor?

    Gerechnet wird in UTC, weil der Weckruf in UTC steht: In der Winterzeit
    liegt er auf 05:20 Ortszeit, in der Sommerzeit auf 06:20. Eine Schwelle
    in Ortszeit waere im Maerz und Oktober eine Stunde falsch.
    """
    return jetzt.astimezone(dt.timezone.utc).time() < DIRIGENT_START_UTC


def dirigent_unterwegs(heute: str) -> dict | None:
    """Ein Dirigenten-Lauf von heute, der noch nicht durch ist - oder nichts.

    Ohne Altersgrenze: Ein Lauf, der seit Stunden auf einen Runner wartet,
    weckt die Hubs trotzdem, sobald er einen bekommt. Genau daran ist der
    13.09.2026 gescheitert.

    Laesst sich die Frage nicht beantworten, gilt der Dirigent als nicht
    unterwegs: Eine Wache, die bei jeder Stoerung der Abfrage schweigt, ist
    keine.
    """
    try:
        for lauf in laeufe_von_heute(DIRIGENT_REPO, DIRIGENT_WORKFLOW, heute):
            if lauf["status"] != "completed":
                return lauf
    except Exception:  # noqa: BLE001
        return None
    return None


def anstossen(repo: str, workflow: str, zusatz: tuple[str, ...] = ()) -> str:
    """Einen Lauf starten. `zusatz` traegt Eingaben, etwa -f spur=woche.

    newsletter-spur.yml verlangt die Eingabe `spur`; ohne sie weist GitHub
    den Start ab. Deshalb der Zusatz statt eines zweiten Anstossers.
    """
    r = gh_ruf("workflow", "run", workflow, "-R", repo, *zusatz)
    return "angestossen" if r.returncode == 0 else f"START FEHLGESCHLAGEN: {r.stderr.strip()[:120]}"


# Wie lange die Wache auf die Hub-Laeufe wartet, bevor sie den Sammelbericht
# trotzdem anstoesst. Ein Hub-Lauf braucht ein bis zwei Minuten; zwanzig
# Minuten decken auch den Fall ab, dass GitHub die Runner nur zoegerlich
# zuteilt. Laenger zu warten hilft nicht: Um 06:00 liegen vier Stunden bis zum
# Versand, aber ein Bericht, der erst um 06:40 kommt, wird nicht mehr gelesen.
# Reicht es nicht, geht der Bericht trotzdem raus - mit einem Hinweis, dass er
# unvollstaendig sein kann.
WARTEFRIST = 20 * 60
WARTETAKT = 45


def warten_bis_durch(offen: list[tuple[str, str, str]], heute: str) -> tuple[list[str], int]:
    """Wartet, bis die geweckten Hub-Laeufe durch sind.

    Zurueck kommen die Namen, die nach Ablauf der Frist immer noch nicht fertig
    waren, und die verstrichenen Sekunden.

    Gefragt wird nur nach den Repos, auf die tatsaechlich gewartet wird, und
    ein fertiges faellt sofort aus der Runde - sonst summierten sich bei
    fuenfzehn Hubs ueber zwanzig Minuten mehrere hundert Abfragen.

    Ein frisch angestossener Lauf taucht in der Abfrage nicht sofort auf.
    Solange von einem Repo noch gar kein heutiger Lauf zu sehen ist, gilt er
    deshalb als ausstehend und nicht als fertig - sonst waere das Warten genau
    in dem Moment vorbei, in dem es anfangen muesste.
    """
    beginn = time.monotonic()
    wartend = list(offen)
    while wartend and time.monotonic() - beginn < WARTEFRIST:
        time.sleep(WARTETAKT)
        noch = []
        for eintrag in wartend:
            name, repo, workflow = eintrag
            try:
                heutige = laeufe_von_heute(repo, workflow, heute)
            except Exception:  # noqa: BLE001 - eine stockende Abfrage ist kein Grund,
                noch.append(eintrag)  # den Lauf fuer fertig zu erklaeren
                continue
            if heutige and all(j["status"] == "completed" for j in heutige):
                continue
            noch.append(eintrag)
        wartend = noch
    return [n for n, _, _ in wartend], int(time.monotonic() - beginn)


def pruefen(name: str, repo: str, workflow: str, heute: str,
            trocken: bool, wartend: dict | None,
            zusatz: tuple[str, ...] = ()) -> tuple[str, bool, bool]:
    """Ein Eintrag: Zeile fuers Protokoll, auffaellig?, laeuft jetzt?

    "laeuft jetzt" meint beides - eben angestossen oder schon unterwegs. Auf
    beides muss der Sammelbericht warten.
    """
    try:
        heutige = laeufe_von_heute(repo, workflow, heute)
    except Exception as e:  # noqa: BLE001
        return f"?  {name}: nicht abfragbar ({e})", True, False
    erfolgreich = [j for j in heutige if j["conclusion"] == "success"]
    laufend = [j for j in heutige if j["status"] != "completed"]
    if erfolgreich:
        return f"OK {name}: {erfolgreich[0]['wann']:%H:%M} Uhr gelaufen.", False, False
    if laufend:
        return f"…  {name}: laeuft gerade ({laufend[0]['wann']:%H:%M} Uhr).", False, True
    grund = "fehlgeschlagen" if heutige else "KEIN Lauf heute"
    if trocken:
        tat = "nicht angestossen (--trocken)"
    elif wartend:
        tat = "nicht angestossen (Dirigent ist noch unterwegs)"
    else:
        # MIT zusatz. Bis zum 20.12.2026 stand hier anstossen(repo, workflow):
        # Die Signatur nahm den Zusatz entgegen, der Aufrufer baute ihn, und
        # hier fiel er auf den Boden. newsletter-spur.yml verlangt die Eingabe
        # `spur`, also antwortete GitHub mit HTTP 422 'Required input spur not
        # provided' - fuenfmal seit dem 20.11.2026, jedes Mal fuer alle zwanzig
        # Hubs, und jedes Mal stand im Betreff der Meldung '20 Lauf/Laeufe
        # heute frueh gescheitert'.
        #
        # Dieser Fehler allein behoben waere ein Rueckschritt gewesen: Die
        # Wochenausgabe startet der Dirigent selbst gegen 05:55, die Wache sah
        # um 05:00 nach. Ein gelungener Anstoss haette die Ausgabe freitags
        # zweimal an die Leserschaft geschickt. Der 422 hat das verhindert.
        # Deshalb prueft die Wache die Spuren seit heute erst, wenn der
        # Dirigent durch ist - siehe unten bei den Spuren.
        tat = anstossen(repo, workflow, zusatz)
    return f"!! {name}: {grund} - {tat}", True, tat == "angestossen"


def melden(betreff: str, text: str) -> bool:
    """Meldung ueber das laufende Outlook - derselbe Weg wie bei den Pressemeldungen."""
    try:
        import win32com.client
        outlook = win32com.client.Dispatch("Outlook.Application")
        mail = outlook.CreateItem(0)
        mail.To = MELDEADRESSE
        mail.Subject = betreff
        mail.Body = text
        mail.Send()
        return True
    except Exception as e:  # noqa: BLE001 - eine fehlende Meldung darf den Lauf nicht kippen
        print(f"Outlook-Meldung nicht moeglich ({e})")
        return False


def melden_issue(betreff: str, text: str) -> bool:
    """Meldung als GitHub-Issue - der Weg, wenn die Wache bei GitHub laeuft.

    Seit dem 21.10.2026 laeuft diese Wache auch als Workflow "Kontrolle" in
    knowledge-hubs, ausgeloest vom MVF-Server um 08:00 - ohne Redaktionsrechner
    und ohne Outlook. GitHub schickt zu jeder neuen Issue eine Mail, also
    kommt die Meldung trotzdem an.

    Angelegt wird mit ISSUE_TOKEN (dem GITHUB_TOKEN des Workflows, Issues:
    write); das DIRIGENT_TOKEN darf Laeufe starten, aber keine Issues.
    """
    import os
    token = os.environ.get("ISSUE_TOKEN", "")
    r = subprocess.run(
        [GH, "issue", "create", "-R", "mvf-portal/knowledge-hubs",
         "--title", betreff, "--body", "```\n" + text + "\n```"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=120,
        env={**os.environ, "GH_PAGER": "cat", **({"GH_TOKEN": token} if token else {})})
    if r.returncode != 0:
        print(f"Issue nicht angelegt: {r.stderr.strip()[:200]}")
        return False
    print(f"Issue angelegt: {r.stdout.strip()}")
    return True


# Die Runde um 06:00 ist der Ausloeser, nicht die Kontrolle.
#
# GitHubs Cron startet die Hubs seit Wochen praktisch nie, der Weckruf vom
# Server kommt erst um 06:20. Um 06:00 hat also noch kein Hub gelaufen, und
# die Wache stiess jeden Morgen alle fuenfzehn an - und meldete das als
# "16 Lauf/Laeufe fehlten heute frueh". Seit mindestens dem 04.10.2026
# taeglich, ohne dass etwas kaputt war. Eine Warnung, die jeden Tag kommt,
# wird nicht mehr gelesen; der Tag mit einem echten Ausfall waere darin
# untergegangen.
#
# Seit dem 11.10.2026: In der Ausloeserrunde ist Anstossen die Aufgabe und
# keine Stoerung. Gemeldet wird nur, was danach scheitert oder nicht
# durchkommt. Im Protokoll steht weiter jede Zeile. Die Runde um 09:00
# meldet wie bisher jede Luecke.
#
# Unterschieden wird an der Uhrzeit, weil beide Runden dieselbe Aufgabe mit
# demselben Aufruf sind. Holt Windows die 06:00-Runde spaeter nach
# (StartWhenAvailable), gilt sie ab 08:00 als Kontrolle - lieber eine Mail
# zu viel als eine zu wenig.
AUSLOESER_BIS = 8


def angestossen_erfolgreich(repo: str, workflow: str, heute: str) -> bool:
    """Ist heute mindestens ein Lauf erfolgreich durch? Im Zweifel: nein."""
    try:
        return any(j["conclusion"] == "success"
                   for j in laeufe_von_heute(repo, workflow, heute))
    except Exception:  # noqa: BLE001 - nicht abfragbar heisst: melden
        return False


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--trocken", action="store_true", help="nichts anstossen, nur berichten")
    p.add_argument("--ohne-mail", action="store_true", help="keine Outlook-Meldung")
    p.add_argument("--issue", action="store_true",
                   help="per GitHub-Issue melden statt per Outlook (Workflow Kontrolle)")
    p.add_argument("--modus", choices=("auto", "ausloeser", "kontrolle"), default="auto",
                   help="auto: vor 08:00 Ausloeser, danach Kontrolle. Der Workflow "
                        "Kontrolle laeuft als 'ausloeser': anstossen, abwarten, "
                        "nur melden, was danach noch scheitert.")
    a = p.parse_args()

    jetzt = dt.datetime.now(TZ)
    heute = jetzt.date().isoformat()
    zeilen, auffaellig = [], []
    ausloeser = (jetzt.hour < AUSLOESER_BIS if a.modus == "auto"
                 else a.modus == "ausloeser")
    # In der Ausloeserrunde: eben angestossene Hubs, deren Ergebnis erst
    # nach dem Warten feststeht. Gemeldet werden sie nur, wenn sie scheitern.
    nachweisen: list[tuple[str, str, str]] = []

    # Erst den Dirigenten fragen, dann die Hubs: Sonst wecken beide.
    wartend = dirigent_unterwegs(heute)
    kommt_noch = dirigent_kommt_noch(jetzt)
    if wartend:
        zeilen.append(f"!! Dirigent: seit {wartend['wann']:%H:%M} Uhr noch nicht "
                      f"durch ({wartend['status']}) - diese Runde stoesst "
                      f"nichts an, er ist zustaendig.")
        # Trotzdem melden: Haengt der Dirigent wirklich fest, darf die Wache
        # nicht auch noch schweigen.
        auffaellig.append("Dirigent")

    # Erst die Hubs, dann der Sammelbericht - und dazwischen wird gewartet.
    offen: list[tuple[str, str, str]] = []
    # Hubs mit eigenem Takt kommen nur an ihren Tagen dazu. An den uebrigen
    # sagt die Wache, warum sie schweigt: Eine Wache, die einen Hub einfach
    # nicht nennt, ist nicht davon zu unterscheiden, dass sie ihn vergessen
    # hat.
    laeufe = list(LAEUFE)
    for name, repo, workflow, takt in LAEUFE_STUDIEN:
        if takt_faellig(jetzt.date(), takt):
            laeufe.append((name, repo, workflow))
        else:
            zeilen.append(
                f"-- {name}: heute nicht faellig (alle {takt} Tage, "
                f"naechster Lauf "
                f"{naechster_takttag(jetzt.date(), takt):%d.%m.%Y}).")
    for name, repo, workflow in laeufe:
        zeile, ist_auffaellig, laeuft = pruefen(name, repo, workflow, heute,
                                                a.trocken, wartend)
        zeilen.append(zeile)
        if ist_auffaellig and laeuft and ausloeser:
            nachweisen.append((name, repo, workflow))
        elif ist_auffaellig:
            auffaellig.append(name)
        if laeuft:
            offen.append((name, repo, workflow))

    # Gewartet wird nur, wenn danach auch etwas passiert. Im Trockenlauf und
    # solange der Dirigent zustaendig ist, wird der Bericht ohnehin nicht
    # angestossen - dann waeren zwanzig Minuten Warten reine Verzoegerung.
    if offen and (a.trocken or wartend):
        zeilen.append(f"-- {len(offen)} Hub-Lauf/Laeufe noch offen; nicht "
                      f"abgewartet, es wird nichts angestossen.")
    elif offen:
        zeilen.append(f"-- Warte auf {len(offen)} Hub-Lauf/Laeufe, bevor der "
                      f"Sammelbericht angestossen wird.")
        haengen, dauer = warten_bis_durch(offen, heute)
        if haengen:
            zeilen.append(f"-- Nach {dauer // 60} Minuten noch nicht durch: "
                          f"{', '.join(haengen)}. Der Sammelbericht geht "
                          f"trotzdem raus und kann diese Hubs zu alt zeigen.")
            auffaellig.extend(haengen)
        else:
            zeilen.append(f"-- Alle Hub-Laeufe durch nach {dauer // 60}:"
                          f"{dauer % 60:02d} Minuten.")
        # Durch heisst nicht erfolgreich: Jetzt zaehlt das Ergebnis.
        for name, repo, workflow in nachweisen:
            if name in haengen:
                continue  # steht schon in auffaellig
            if angestossen_erfolgreich(repo, workflow, heute):
                continue
            if kommt_noch:
                # Der Dirigent weckt diesen Hub gleich noch einmal. Erst
                # wenn auch das misslingt, ist es eine Stoerung - und das
                # sieht die Kontrollrunde um 08:00.
                zeilen.append(f"-- {name}: angestossener Lauf ist "
                              f"gescheitert; der Dirigent weckt ihn gleich "
                              f"noch einmal, die Runde um 08:00 sieht nach.")
                continue
            zeilen.append(f"!! {name}: angestossener Lauf ist gescheitert")
            auffaellig.append(name)
    if nachweisen and (a.trocken or wartend):
        # Nicht abgewartet, also nicht nachgewiesen: dann wie bisher melden.
        auffaellig.extend(n for n, _, _ in nachweisen)
    if ausloeser:
        zeilen.append("-- Ausloeserrunde: Anstossen ist hier die Aufgabe; "
                      "gemeldet wird nur, was danach scheitert.")

    name, repo, workflow = SAMMELBERICHT
    if offen and not a.trocken and not wartend:
        # Hier wird ohne Ruecksicht darauf angestossen, ob heute schon ein
        # Bericht lief: Lief er, dann VOR den Hub-Laeufen, die diese Runde
        # eben geweckt hat - und damit auf dem Stand von gestern. Der
        # GitHub-eigene Zeitplan um 03:45 UTC ist genau dieser Fall, wenn die
        # Hub-Zeitplaene ausfallen und seiner nicht.
        #
        # Der Preis ist an solchen Morgen ein zweiter Bericht. Der zweite ist
        # der richtige, und zwei Berichte sind besser als ein falscher.
        tat = anstossen(repo, workflow)
        zeilen.append(f"!! {name}: nach den Hub-Laeufen neu {tat}")
        # Ob er durchkommt, sieht die Runde um 09:00. Melden muss die
        # Ausloeserrunde nur, wenn schon der Start scheitert.
        if not ausloeser or tat != "angestossen":
            auffaellig.append(name)
    else:
        zeile, ist_auffaellig, _ = pruefen(name, repo, workflow, heute,
                                           a.trocken, wartend)
        zeilen.append(zeile)
        if ist_auffaellig:
            auffaellig.append(name)

    # --- Die Spuren, zum Schluss und bewusst abseits ----------------------
    #
    # NICHT in `offen`: Der Sammelbericht berichtet ueber die Tagesausgabe.
    # Ein angestossener Wochenlauf darf ihn nicht noch einmal wecken, denn
    # versand-bericht.yml verschickt dabei auch die Tagesnews - die ginge
    # dann ein zweites Mal hinaus.
    #
    # Hier wird auch NICHT gewartet. Ein Spurlauf braucht ein bis zwei
    # Minuten, und die naechste Runde sieht nach, ob er durchkam; um 09:00
    # bleibt bis zum Versand um 10:00 noch eine Stunde. Zwanzig Minuten
    # zusaetzliches Warten brachten dagegen die Kontrolle (timeout-minutes:
    # 40) nahe an ihre Grenze.
    #
    # An Tagen ohne faellige Spur steht hier keine einzige Zeile. Das ist
    # der Punkt: Eine Wache, die an sechs von sieben Tagen "kein Lauf"
    # meldet, wird am siebten nicht mehr gelesen.
    # Die Spuren startet der Dirigent selbst, und zwar erst am Ende seines
    # Laufs: gemessen am 20.12.2026 ueber sechs Spurtage zwischen 04:51 und
    # 04:57 UTC, also gegen 05:55 Ortszeit. Die Runde um 05:00 sah also
    # jeden Freitag eine Ausgabe nach, die noch gar nicht faellig war, hielt
    # das fuer ein Versaeumnis und wollte nachhelfen.
    #
    # Gelungen ist ihr das nie, weil der Zusatz -f spur=... unterwegs
    # verlorenging (siehe anstossen() weiter oben). Deshalb blieb es bei
    # einer Mail mit zwanzig Fehlerzeilen, waehrend eine Stunde spaeter
    # alle zwanzig Wochenausgaben sauber durchliefen. Mit behobenem Zusatz
    # waere daraus ein doppelter Versand an die Leserschaft geworden.
    #
    # Darum diese Wache: Solange der Dirigent heute noch kommt oder noch
    # laeuft, sagt die Runde nur, dass sie wartet. Die Runde um 08:00 ist
    # nach ihm dran und prueft die Spuren wie bisher.
    if spuren_von_heute(jetzt.date()) and (kommt_noch or wartend):
        welche = ", ".join(SPUR_NAME[s] for s in spuren_von_heute(jetzt.date()))
        grund = ("der Dirigent steht noch aus" if kommt_noch
                 else "der Dirigent ist noch unterwegs")
        zeilen.append(f"-- {welche}: noch nicht geprueft, {grund}. Er startet "
                      f"sie selbst gegen 05:55 Uhr; die Runde um 08:00 sieht nach.")
        spuren_heute: list[str] = []
    else:
        spuren_heute = spuren_von_heute(jetzt.date())

    for spur in spuren_heute:
        bez = SPUR_NAME[spur]
        zusatz = ("-f", f"spur={spur}")
        schlecht = 0
        for name, repo, _ in LAEUFE:
            zeile, ist_auffaellig, laeuft = pruefen(
                f"{name} ({bez})", repo, SPUR_WORKFLOW, heute,
                a.trocken, wartend, zusatz)
            zeilen.append(zeile)
            if not ist_auffaellig:
                continue
            schlecht += 1
            if laeuft and ausloeser:
                continue      # eben angestossen - die naechste Runde prueft nach
            auffaellig.append(f"{name} ({bez})")
        if not schlecht:
            zeilen.append(f"-- {bez}: alle {len(LAEUFE)} Hubs gelaufen.")

    kopf = f"Laufwache {jetzt:%d.%m.%Y %H:%M}"
    text = kopf + "\n" + "\n".join(zeilen)
    print(text)
    with open(PROTOKOLL, "a", encoding="utf-8") as f:
        f.write(text + "\n\n")

    if auffaellig and not a.ohne_mail:
        if wartend:
            nachsatz = ("\n\nAngestoßen wurde nichts: Der Dirigent steht noch aus "
                        "und weckt die Hubs selbst, sobald GitHub ihm einen Runner "
                        "gibt. Zwei Wecker zugleich hatten am 13.09.2026 zu "
                        "abgelehnten Pushes geführt. Die nächste Runde dieser Wache "
                        "sieht nach, ob es gereicht hat:"
                        "\nhttps://github.com/mvf-portal\n")
        else:
            nachsatz = ("\n\nDie fehlenden Läufe sind angestoßen worden, sofern "
                        "GitHub erreichbar war. Bis zum Versand um 10:00 Uhr bleibt "
                        "Zeit, das Ergebnis anzusehen:"
                        "\nhttps://github.com/mvf-portal\n")
        betreff = (f"Knowledge-Hubs: {len(auffaellig)} Lauf/Laeufe heute früh gescheitert"
                   if ausloeser else
                   f"Knowledge-Hubs: {len(auffaellig)} Lauf/Laeufe fehlten heute früh")
        (melden_issue if a.issue else melden)(betreff, text + nachsatz)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
