#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Meldet die Wache erst, wenn der Dirigent seine Chance hatte?

    py scripts/meldeschwelle_probe.py

DER FALL VOM 20.12.2026
-----------------------
Die Wache laeuft auf dem Redaktionsrechner um 05:00 und 08:00 Ortszeit. Der
Dirigent wird um 04:20 UTC gerufen, in der Winterzeit also um 05:20. Die
erste Runde kommt ihm damit zwanzig Minuten zuvor und findet jeden Morgen
"KEIN Lauf heute" - nicht weil etwas fehlt, sondern weil der Tag noch nicht
angefangen hat.

Am 20.12.2026 stiess sie neuro-portal an, der Lauf scheiterte um 05:12 an
der PMID-Schwelle, und um 05:13 ging die Mail "1 Lauf/Laeufe heute frueh
gescheitert" hinaus. Um 05:26 weckte der Dirigent denselben Hub noch einmal,
und der Lauf gelang. Die Meldung war dreizehn Minuten alt, als sich die
Sache von selbst erledigte.

Dasselbe freitags mit der Wochenausgabe, nur groesser: Die startet der
Dirigent gegen 05:55, die Wache sah um 05:00 nach und meldete zwanzig
Versaeumnisse.

WAS HIER GEPRUEFT WIRD
----------------------
Teil A    die Schwelle selbst - an welchen Zeitpunkten gilt "der Dirigent
          kommt noch", und zwar in Winter- UND Sommerzeit.
Teil B    dass sie wirkt - ein gescheiterter Lauf vor dem Dirigenten geht
          nur ins Protokoll, nach ihm in die Mail.
Teil C    dass nichts stummgestellt ist - die Runde um 08:00 ist wegen
          AUSLOESER_BIS eine Kontrolle und meldet weiter jede Luecke.

Teil B stellt `gh_ruf` nach; es wird also kein Lauf angestossen und keine
Mail versendet. Eine Probe, die echte Hub-Laeufe startet, waere keine.
"""
from __future__ import annotations

import datetime as dt
import io
import contextlib
import pathlib
import sys
import types

HIER = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

import laufwache as L  # noqa: E402

abweichungen: list[str] = []


def merken(was: str) -> None:
    abweichungen.append(was)


# ---------------------------------------------------------------- Teil A
def teil_a() -> None:
    print("Teil A  die Schwelle")
    winter = dt.timezone(dt.timedelta(hours=1))      # MEZ
    sommer = dt.timezone(dt.timedelta(hours=2))      # MESZ
    faelle = [
        # Ortszeit, Zone, erwartet "kommt noch"
        (dt.datetime(2026, 12, 20, 5, 0, tzinfo=winter), True,
         "Winter 05:00, die Fruehrunde - der Dirigent kommt 05:20"),
        (dt.datetime(2026, 12, 20, 5, 19, tzinfo=winter), True,
         "Winter 05:19, eine Minute davor"),
        (dt.datetime(2026, 12, 20, 5, 20, tzinfo=winter), False,
         "Winter 05:20, der Dirigent ist dran"),
        (dt.datetime(2026, 12, 20, 8, 0, tzinfo=winter), False,
         "Winter 08:00, die Kontrollrunde"),
        # Im Sommer liegt derselbe UTC-Weckruf eine Stunde spaeter in der
        # Ortszeit. Eine Schwelle in Ortszeit waere hier eine Stunde falsch.
        (dt.datetime(2026, 7, 10, 5, 0, tzinfo=sommer), True,
         "Sommer 05:00, der Dirigent kommt erst 06:20"),
        (dt.datetime(2026, 7, 10, 6, 19, tzinfo=sommer), True,
         "Sommer 06:19, eine Minute davor"),
        (dt.datetime(2026, 7, 10, 6, 20, tzinfo=sommer), False,
         "Sommer 06:20, der Dirigent ist dran"),
        (dt.datetime(2026, 7, 10, 8, 0, tzinfo=sommer), False,
         "Sommer 08:00, die Kontrollrunde"),
    ]
    for wann, soll, was in faelle:
        ist = L.dirigent_kommt_noch(wann)
        zeichen = "ok  " if ist is soll else "FEHL"
        print(f"  {zeichen} {was:52s} kommt_noch={ist}")
        if ist is not soll:
            merken(f"Teil A ({was}): kommt_noch={ist}, erwartet {soll}")


# ---------------------------------------------------------------- Teil B
# Ein Hub, dessen Lauf von heute fehlgeschlagen ist. Die Wache stoesst ihn
# an, wartet, und der angestossene Lauf scheitert ebenfalls - genau die Lage
# vom 20.12.2026 um 05:12.
def gh_nachstellung(heute: str):
    def ruf(*args: str):
        if args[:2] == ("run", "list"):
            # Ein abgeschlossener, fehlgeschlagener Lauf von heute. Damit
            # gilt der Hub als "fehlgeschlagen", nicht als "KEIN Lauf", und
            # warten_bis_durch() ist sofort fertig.
            return types.SimpleNamespace(returncode=0, stderr="", stdout=(
                '[{"status":"completed","conclusion":"failure",'
                f'"createdAt":"{heute}T04:00:55Z","databaseId":1}}]'))
        if args[:2] == ("workflow", "run"):
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        return types.SimpleNamespace(returncode=0, stdout="[]", stderr="")
    return ruf


def lauf(kommt_noch: bool) -> tuple[str, list[str]]:
    """Eine Ausloeserrunde durchspielen. Zurueck: Protokolltext, Betreffe."""
    gemeldet: list[str] = []
    alt = (L.gh_ruf, L.melden, L.melden_issue, L.dirigent_kommt_noch,
           L.dirigent_unterwegs, L.PROTOKOLL, L.WARTETAKT, sys.argv)
    heute = dt.datetime.now(L.TZ).date().isoformat()
    try:
        L.gh_ruf = gh_nachstellung(heute)
        L.melden = lambda b, t: gemeldet.append(b) or True
        L.melden_issue = lambda b, t: gemeldet.append(b) or True
        L.dirigent_kommt_noch = lambda _j: kommt_noch
        L.dirigent_unterwegs = lambda _h: None
        # Nicht ins echte Protokoll schreiben.
        L.PROTOKOLL = pathlib.Path(
            __file__).resolve().parent.parent / "laufwache-probe.log"
        L.WARTETAKT = 0
        sys.argv = ["laufwache.py", "--modus", "ausloeser"]
        fang = io.StringIO()
        with contextlib.redirect_stdout(fang):
            L.main()
        return fang.getvalue(), gemeldet
    finally:
        (L.gh_ruf, L.melden, L.melden_issue, L.dirigent_kommt_noch,
         L.dirigent_unterwegs, L.PROTOKOLL, L.WARTETAKT, sys.argv) = alt
        spur = pathlib.Path(__file__).resolve().parent.parent / "laufwache-probe.log"
        if spur.exists():
            spur.unlink()


def teil_b() -> None:
    print("\nTeil B  wirkt sie")

    text, gemeldet = lauf(kommt_noch=True)
    if gemeldet:
        merken(f"Teil B: vor dem Dirigenten ging eine Mail hinaus: {gemeldet}")
        print(f"  FEHL vor dem Dirigenten: Mail {gemeldet}")
    else:
        print("  ok   vor dem Dirigenten: keine Mail")
    if "der Dirigent weckt ihn gleich noch einmal" not in text:
        merken("Teil B: der Hinweis auf den zweiten Weckruf fehlt im Protokoll")
        print("  FEHL der Hinweis fehlt im Protokoll")
    else:
        print("  ok   das Protokoll nennt den zweiten Weckruf")
    if "!! Versorgungsforschung: angestossener Lauf ist gescheitert" in text:
        merken("Teil B: vor dem Dirigenten steht trotzdem die Alarmzeile da")

    text, gemeldet = lauf(kommt_noch=False)
    # DIE GEGENPROBE, und die wichtigere Haelfte: Nach dem Dirigenten MUSS
    # derselbe Fall eine Mail ausloesen. Ohne sie koennte die Entwarnung von
    # oben jeden Alarm verschlucken.
    if not gemeldet:
        merken("Teil B: nach dem Dirigenten ging KEINE Mail hinaus - "
               "die Schwelle verschluckt den echten Alarm")
        print("  FEHL nach dem Dirigenten: keine Mail")
    else:
        print(f"  ok   nach dem Dirigenten: {gemeldet[0]}")
    if "angestossener Lauf ist gescheitert" not in text:
        merken("Teil B: nach dem Dirigenten fehlt die Alarmzeile")


# ---------------------------------------------------------------- Teil C
def teil_c() -> None:
    print("\nTeil C  nichts stummgestellt")
    # Die Runde um 08:00 muss Kontrolle sein, sonst meldet niemand mehr, was
    # die Fruehrunde ins Protokoll geschoben hat.
    if L.AUSLOESER_BIS > 8:
        merken(f"Teil C: AUSLOESER_BIS steht auf {L.AUSLOESER_BIS}; die "
               f"Runde um 08:00 waere dann auch nur Ausloeser und meldete "
               f"nichts mehr nach")
        print(f"  FEHL AUSLOESER_BIS = {L.AUSLOESER_BIS}")
    else:
        print(f"  ok   AUSLOESER_BIS = {L.AUSLOESER_BIS}, 08:00 ist Kontrolle")

    quelle = (HIER / "laufwache.py").read_text(encoding="utf-8")
    for muss, wozu in (
            ("kommt_noch = dirigent_kommt_noch(jetzt)",
             "main() bestimmt kommt_noch"),
            ("if spuren_von_heute(jetzt.date()) and (kommt_noch or wartend):",
             "die Spuren warten auf den Dirigenten")):
        if muss not in quelle:
            merken(f"Teil C: fehlt im Werk - {wozu}")
            print(f"  FEHL {wozu}")
        else:
            print(f"  ok   {wozu}")

    # Der Aufruf OHNE Zusatz ist nicht an sich falsch: Beim Sammelbericht
    # steht er zu Recht, dort gibt es keine Eingabe. Falsch war er nur in
    # pruefen(). Die erste Fassung dieser Probe suchte ihn in der ganzen
    # Datei und schlug deshalb an, obwohl das Werk richtig lag - genau der
    # Fehler, den eine zu woertliche Pruefung macht. Gelesen wird darum nur
    # der Rumpf von pruefen(), und zwar ueber den Syntaxbaum: ein Kommentar,
    # der die alte Zeile zitiert, gehoert nicht dazu.
    import ast
    baum = ast.parse(quelle)
    rumpf = next((k for k in baum.body
                  if isinstance(k, ast.FunctionDef) and k.name == "pruefen"),
                 None)
    if rumpf is None:
        merken("Teil C: pruefen() gibt es nicht mehr")
        print("  FEHL pruefen() nicht gefunden")
    else:
        rufe = [k for k in ast.walk(rumpf)
                if isinstance(k, ast.Call)
                and isinstance(k.func, ast.Name)
                and k.func.id == "anstossen"]
        if not rufe:
            merken("Teil C: pruefen() stoesst gar nichts mehr an")
            print("  FEHL pruefen() stößt nichts an")
        elif any(len(r.args) < 3 for r in rufe):
            merken("Teil C: pruefen() ruft anstossen() ohne Zusatz - "
                   "genau der Fehler vom 20.11. bis 20.12.2026")
            print("  FEHL pruefen() ruft anstossen() ohne Zusatz")
        else:
            print(f"  ok   pruefen() gibt den Zusatz weiter "
                  f"({len(rufe)} Aufruf/Aufrufe, alle mit drei Argumenten)")


def main() -> int:
    teil_a()
    teil_b()
    teil_c()
    print()
    for z in abweichungen:
        print(f"  ABWEICHUNG {z}")
    print(f"{len(abweichungen)} Abweichung(en).")
    return 1 if abweichungen else 0


if __name__ == "__main__":
    raise SystemExit(main())
