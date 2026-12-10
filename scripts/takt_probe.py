#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vergleicht den Takt der Laufwache mit dem des Dirigenten, Tag fuer Tag.

WARUM ES DIESE PROBE GIBT
-------------------------
Hubs mit eigenem Takt (seit 05.12.2026 der Landmark-Hub, alle 14 Tage) stehen
mit ihrer Fristenrechnung an ZWEI Stellen:

    scripts/laufwache.py                ANKER_TAKT, takt_faellig()   Python
    .github/workflows/dirigent.yml      Schritt "Hubs mit eigenem Takt"  Shell

Das ist bewusst so, aus demselben Grund wie beim Spur-Kalender daneben: Die
Wache darf nicht von dem Workflow abhaengen, den sie ueberwacht. Eine Wache,
die mit dem Ueberwachten zusammen ausfaellt, ist keine. Der Preis ist, dass
die beiden auseinanderlaufen koennen, und dagegen hilft nur Nachmessen.

WAS SIE PRUEFT, UND WAS DAS BESONDERE DARAN IST
-----------------------------------------------
Die Shell-Fassung wird NICHT abgetippt, sondern aus dirigent.yml gelesen und
wirklich ausgefuehrt. Eine Probe, die die Regel nachbaut, prueft ihre eigene
Nachbildung. Wer das yml aendert, aendert damit auch, was hier laeuft.

Gegenprobe gegen die naive Fassung: Dieselbe Probe laeuft zusaetzlich gegen
die Kalenderwochen-Regel (gerade/ungerade), die beim Bauen naheliegt. Sie MUSS
durchfallen, und zwar am Jahreswechsel 2026/27, weil 2026 eine KW 53 hat. Eine
Probe, die beide Fassungen bestehen, prueft nichts.

Aufruf:
    py scripts/takt_probe.py              ein Jahr ab heute
    py scripts/takt_probe.py --tage 800   laengeres Fenster
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import pathlib
import re
import shutil
import subprocess
import sys

HIER = pathlib.Path(__file__).resolve().parent
WURZEL = HIER.parent
YML = WURZEL / ".github" / "workflows" / "dirigent.yml"
WACHE = HIER / "laufwache.py"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def wache_laden():
    """laufwache.py als Modul, ohne es zu starten."""
    spec = importlib.util.spec_from_file_location("laufwache", WACHE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def shell_regel(text: str) -> tuple[str, int]:
    """Anker und Divisor aus dem Dirigenten lesen, nicht raten."""
    m = re.search(r'^\s*ANKER=(\d{4}-\d{2}-\d{2})\s*$', text, re.M)
    if not m:
        raise SystemExit("ABBRUCH: ANKER= steht nicht in dirigent.yml")
    anker = m.group(1)
    if "/ 86400" not in text:
        raise SystemExit("ABBRUCH: die Tagesrechnung /86400 fehlt im yml")
    m2 = re.search(r'HUBS_TAKT:\s*"([^"]*)"', text)
    if not m2:
        raise SystemExit("ABBRUCH: HUBS_TAKT steht nicht in dirigent.yml")
    takte = {e.split(":")[0]: int(e.split(":")[1]) for e in m2.group(1).split()}
    return anker, takte


def shell_tage(anker: str, tage: list[str]) -> list[int]:
    """Die Tagesdifferenz von der ECHTEN Shell rechnen lassen, in einem Lauf.

    Ein bash-Aufruf je Tag dauerte bei 365 Tagen gut eine Minute. Die Rechnung
    ist dieselbe, nur die Schleife liegt innen.
    """
    bash = shutil.which("bash") or r"C:\Program Files\Git\bin\bash.exe"
    if not pathlib.Path(bash).exists():
        raise SystemExit("ABBRUCH: bash nicht gefunden, Probe nicht moeglich")
    skript = (
        'set -u\n'
        'ANKER="$1"; shift\n'
        'A=$(date -u -d "$ANKER" +%s)\n'
        'for HEUTE in "$@"; do\n'
        '  H=$(date -u -d "$HEUTE" +%s)\n'
        '  echo "$(( (H - A) / 86400 ))"\n'
        'done\n')
    r = subprocess.run([bash, "-c", skript, "probe", anker, *tage],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise SystemExit("ABBRUCH: die Shell-Rechnung scheiterte: %s"
                         % (r.stderr or r.stdout).strip()[:200])
    aus = [int(z) for z in r.stdout.split()]
    if len(aus) != len(tage):
        raise SystemExit("ABBRUCH: Shell lieferte %d Werte fuer %d Tage"
                         % (len(aus), len(tage)))
    return aus


def kw_regel(d: dt.date) -> bool:
    """Die naive Fassung: gerade Kalenderwoche. MUSS durchfallen."""
    return d.isocalendar()[1] % 2 == 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tage", type=int, default=365)
    a = ap.parse_args()

    lw = wache_laden()
    text = YML.read_text(encoding="utf-8")
    anker_shell, takte = shell_regel(text)

    print("Takt-Probe, %d Tage" % a.tage)
    print("  Wache    ANKER_TAKT = %s" % lw.ANKER_TAKT.isoformat())
    print("  Dirigent ANKER      = %s" % anker_shell)
    print("  Takte im yml:", ", ".join("%s alle %d Tage" % (k, v)
                                       for k, v in takte.items()))
    if lw.ANKER_TAKT.isoformat() != anker_shell:
        print("\nGESCHEITERT: Die beiden Anker sind verschieden.")
        return 1

    # Die Takte der Wache muessen zu denen des yml passen. Repo-Name aus dem
    # vollen Pfad, denn das yml nennt nur den kurzen.
    wache_takte = {repo.split("/")[-1]: takt
                   for _, repo, _, takt in lw.LAEUFE_STUDIEN}
    if wache_takte != takte:
        print("\nGESCHEITERT: Die Listen weichen ab.")
        print("  Wache:    %s" % wache_takte)
        print("  Dirigent: %s" % takte)
        return 1
    print("  Listen stimmen ueberein.\n")

    # Kein Hub mit eigenem Takt: nichts zu pruefen, und das ist kein Fehler.
    # Der Vergleich darueber hat schon sichergestellt, dass auch die Wache
    # leer ist. Leer darf HUBS_TAKT sein, fehlen darf die Zeile nicht, denn
    # der Dirigent laeuft mit set -u. Seit 10.12.2026 der Normalfall.
    if not takte:
        print("Kein Hub mit eigenem Takt. Beide Listen leer, nichts zu pruefen.")
        return 0

    heute = dt.date.today()
    tage = [heute + dt.timedelta(days=i) for i in range(a.tage)]
    iso = [d.isoformat() for d in tage]
    differenzen = shell_tage(anker_shell, iso)

    fehler = []
    for repo, takt in sorted(takte.items()):
        # Wache gegen Shell
        abweichend = [d for d, diff in zip(tage, differenzen)
                      if lw.takt_faellig(d, takt) != (diff % takt == 0)]
        lauf = [d for d, diff in zip(tage, differenzen) if diff % takt == 0]
        abstaende = sorted({(b - a_).days for a_, b in zip(lauf, lauf[1:])})
        print("  %-18s %3d Lauftage | Abstaende %s | Wache gegen Shell: %s"
              % (repo, len(lauf), abstaende,
                 "gleich" if not abweichend else
                 "%d Tage WEICHEN AB" % len(abweichend)))
        if abweichend:
            for d in abweichend[:5]:
                print("       %s  Wache %s, Shell %s" % (
                    d, lw.takt_faellig(d, takt),
                    [x % takt == 0 for y, x in zip(tage, differenzen)
                     if y == d][0]))
            fehler.append("%s: Wache und Dirigent weichen ab" % repo)
        if abstaende != [takt]:
            fehler.append("%s: Abstaende sind %s, erwartet [%d]"
                          % (repo, abstaende, takt))

    # Gegenprobe: Die naive Kalenderwochen-Regel MUSS durchfallen, sonst
    # prueft diese Probe nichts.
    print()
    kw_lauf = [d for d in tage if kw_regel(d)]
    kw_abstaende = sorted({(b - a_).days for a_, b in zip(kw_lauf, kw_lauf[1:])})
    # Nur Montage vergleichen, die KW-Regel trifft ja jeden Tag der Woche.
    kw_mo = [d for d in kw_lauf if d.weekday() == 0]
    kw_mo_abstaende = sorted({(b - a_).days for a_, b in zip(kw_mo, kw_mo[1:])})
    print("  Gegenprobe Kalenderwoche gerade/ungerade, nur Montage:")
    print("       Abstaende %s" % kw_mo_abstaende)
    if kw_mo_abstaende == [14]:
        print("\nGESCHEITERT: Die naive Regel haelt in diesem Fenster auch "
              "durch. Dann unterscheidet die Probe die beiden nicht, und "
              "sie belegt nichts. Fenster verlaengern.")
        return 1
    drei = [b for a_, b in zip(kw_mo, kw_mo[1:]) if (b - a_).days == 21]
    print("       durchgefallen, wie erwartet: %d mal 21 Tage Abstand%s"
          % (len(drei), (", erstmals am %s" % drei[0]) if drei else ""))

    if fehler:
        print("\nGESCHEITERT:")
        for z in fehler:
            print("  - " + z)
        return 1
    print("\nBeide Fassungen sind auf allen %d Tagen einig." % a.tage)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
