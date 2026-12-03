#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sieht nach, ob die Portal-Klone auf diesem Rechner hinter GitHub liegen.

**Warum es dieses Skript gibt.** Am 01.12.2026 lagen siebzehn der zwanzig
Portal-Klone sechzehn Laeufe zurueck, einer elf, einer fuenfzehn. Lokal
standen 8.581 Studien in den Archiven, ausgeliefert waren 9.389. Der Rueckstand
war eine Woche alt, und gesehen hat ihn niemand, weil niemand nachgesehen hat.
Aufgefallen ist er nur, weil eine Zahl um eins gesunken war, die allein steigen
kann. Daraus die Regel, die diese Wache umsetzt:

    Wer eine Zahl sinken sieht, die nur steigen kann, hat die falsche Quelle.

**Warum nicht einfach `git fetch`.** Weil die Frage nicht ist, ob Commits
fehlen, sondern ob die DATEN hinterherhaengen. Dafuer genuegt ein einziger
Abruf: `studien.json` auf knowledge-hubs.m-vf.de fuehrt je Hub das Feld
`gesamt`, also die Groesse des ausgelieferten Archivs. Dagegen wird die Groesse
des lokalen Archivs gestellt. Zweiundzwanzig `git fetch` kosten eine Minute,
dieser Weg kostet einen Abruf und trifft die Frage genauer.

**Von Hand gepullt wurde bis zum 03.12.2026.** Der Grund war gut: Ein Pull in
einen Arbeitsbaum mit ungesicherten Aenderungen ist genau der Weg, der am
01.12.2026 beinahe sechzehn Laeufe an Aenderungen in `index.html` verloren
haette. Nur kam der Rueckstand taeglich wieder, weil die Laeufe auf GitHub
arbeiten und hier niemand holt, und eine Warnung, die jeden Tag dasselbe
verlangt, wird nach einer Woche ueberlesen. Seit dem 03.12.2026 zieht
`--nachziehen` nach, aber nur dort, wo nichts zu verlieren ist:

    kein Pull, wenn der Arbeitsbaum eine eigene Aenderung an einer
      versionierten Datei traegt (unversionierte Dateien zaehlen nicht,
      davon liegen in jedem Klon welche)
    kein Pull, wenn der Klon VOR dem Live-Stand liegt, denn dort liegt
      Arbeit, die niemand kennt
    nur --ff-only, nie ein Merge und nie mit Gewalt

**Was nachgezogen wurde, steht in der Meldung.** Eine Wache, die aufraeumt
und schweigt, kann nicht mehr sagen, wie es ohne sie stuende. Ein Rueckstand,
der eines Tages aus einem anderen Grund entsteht, faellt sonst nie auf.

Aufruf:
    py scripts/klon_wache.py              # nur pruefen und melden
    py scripts/klon_wache.py --nachziehen # zurueckliegende Klone holen
    py scripts/klon_wache.py --still      # nur Rueckstaende zeigen
    py scripts/klon_wache.py --gegentest  # beweisen, dass nichts verloren geht
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SAMMELDATEI = "https://knowledge-hubs.m-vf.de/studien.json"
# Die Klone liegen neben diesem Repo, nicht darin.
KLONE = pathlib.Path(__file__).resolve().parents[2]


def live() -> dict[str, int]:
    """Je Domain die Zahl der ausgelieferten Studien."""
    req = urllib.request.Request(SAMMELDATEI,
                                 headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as r:
        daten = json.load(r)
    return {h["domain"]: h.get("gesamt", 0) for h in daten.get("hubs", [])}


def lokal() -> dict[str, int]:
    """Je Ordner die Zahl der Studien im lokalen Archiv."""
    aus: dict[str, int] = {}
    for p in sorted(KLONE.glob("*-portal/studien-archiv.json")):
        try:
            aus[p.parent.name] = len(json.loads(p.read_text(encoding="utf-8")))
        except Exception as ex:  # noqa: BLE001
            print(f"  {p.parent.name}: Archiv nicht lesbar ({ex})")
    return aus


def zuordnen(domain: str) -> str:
    """Von der Domain auf den Ordnernamen schliessen.

    Die Namen gehen nicht ueberall glatt auseinander hervor: ki.m-vf.de liegt
    in ki-gesundheit-portal, wissen.m-vf.de in versorgungsforschung-portal.
    Deshalb eine Liste statt einer Regel, und was nicht passt, wird gemeldet
    statt stillschweigend uebersprungen.
    """
    sonderfaelle = {
        "ki.m-vf.de": "ki-gesundheit-portal",
        "wissen.m-vf.de": "versorgungsforschung-portal",
        "klima.m-vf.de": "klima-gesundheit-portal",
        "healthliteracy.m-vf.de": "healthliteracy-portal",
    }
    if domain in sonderfaelle:
        return sonderfaelle[domain]
    return domain.split(".")[0] + "-portal"


def nachziehen(ordner: list[str]) -> list[tuple[str, str, str]]:
    """Holt die genannten Klone, aber nur die, bei denen nichts zu
    verlieren ist.

    Gibt je Klon (Name, was geschah, Begruendung) zurueck. Was uebergangen
    wurde, ist genauso wichtig wie was gelang: Ein Klon mit eigenen
    Aenderungen bleibt zurueck, und das muss in der Meldung stehen,
    sonst sieht es aus wie erledigt.
    """
    aus: list[tuple[str, str, str]] = []
    for name in ordner:
        p = KLONE / name
        try:
            st = subprocess.run(
                ["git", "-C", str(p), "status", "--porcelain"],
                capture_output=True, text=True, timeout=120)
        except Exception as ex:  # noqa: BLE001
            aus.append((name, "gescheitert", "git nicht aufrufbar (%s)" % ex))
            continue
        if st.returncode != 0:
            aus.append((name, "gescheitert", "kein Git-Arbeitsbaum"))
            continue
        # ⚠ NUR VERSIONIERTE DATEIEN ZAEHLEN. In jedem Klon liegen
        # unversionierte Dateien (Zwischenstaende, Schluessel), die ein
        # Pull nicht anfasst. Wer sie mitzaehlt, zieht nie wieder nach.
        eigene = [z for z in st.stdout.splitlines()
                  if z.strip() and not z.startswith("??")]
        if eigene:
            aus.append((name, "uebergangen",
                        "%d eigene Aenderung(en), erst ansehen" % len(eigene)))
            continue
        r = subprocess.run(["git", "-C", str(p), "pull", "--ff-only"],
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            letzte = (r.stderr or r.stdout).strip().splitlines()
            aus.append((name, "gescheitert",
                        letzte[-1][:110] if letzte else "ohne Meldung"))
        else:
            aus.append((name, "nachgezogen", ""))
    return aus


def gegentest() -> int:
    """Beweist an Wegwerf-Repos, dass nachziehen() nichts verliert.

    Vier Pfade, und drei davon koennen Schaden anrichten:

        sauber und zurueck            -> nachgezogen
        eigene Aenderung versioniert  -> uebergangen, nichts verloren
        nur unversionierte Dateien    -> trotzdem nachgezogen
        eigener Commit, divergiert    -> gescheitert, kein Merge

    Der zweite Fall ist der Grund, warum diese Wache bis zum 03.12.2026
    gar nicht gepullt hat. Der dritte ist der Grund, warum es trotzdem
    geht: In jedem echten Klon liegen unversionierte Dateien, und wer
    die mitzaehlt, zieht nie wieder nach.

    Gearbeitet wird in einem Wegwerf-Ordner, nie an den echten Klonen.
    """
    global KLONE
    import shutil
    import tempfile

    echte = KLONE
    wurzel = pathlib.Path(tempfile.mkdtemp(prefix="klonwache-"))
    KLONE = wurzel

    def git(wo, *args):
        return subprocess.run(["git", "-C", str(wo)] + list(args),
                              capture_output=True, text=True, timeout=120)

    def bauen(name):
        ursprung = wurzel / (name + "-ursprung")
        ursprung.mkdir()
        git(ursprung, "init", "-q", "-b", "main")
        git(ursprung, "config", "user.email", "test@example.invalid")
        git(ursprung, "config", "user.name", "Test")
        (ursprung / "studien-archiv.json").write_text("[1]", encoding="utf-8")
        git(ursprung, "add", "studien-archiv.json")
        git(ursprung, "commit", "-q", "-m", "erster")
        klon = wurzel / name
        subprocess.run(["git", "clone", "-q", str(ursprung), str(klon)],
                       capture_output=True, text=True, timeout=120)
        git(klon, "config", "user.email", "test@example.invalid")
        git(klon, "config", "user.name", "Test")
        (ursprung / "studien-archiv.json").write_text("[1,2]", encoding="utf-8")
        git(ursprung, "add", "studien-archiv.json")
        git(ursprung, "commit", "-q", "-m", "zweiter")
        return klon

    faelle = []
    try:
        bauen("eins-portal")
        faelle.append(("sauber und zurueck", "eins-portal",
                       "nachgezogen", "[1,2]"))

        k = bauen("zwei-portal")
        (k / "studien-archiv.json").write_text("[99]", encoding="utf-8")
        faelle.append(("eigene Aenderung", "zwei-portal",
                       "uebergangen", "[99]"))

        k = bauen("drei-portal")
        (k / "zwischenstand.tmp").write_text("egal", encoding="utf-8")
        faelle.append(("nur unversioniert", "drei-portal",
                       "nachgezogen", "[1,2]"))

        k = bauen("vier-portal")
        (k / "studien-archiv.json").write_text("[7]", encoding="utf-8")
        git(k, "add", "studien-archiv.json")
        git(k, "commit", "-q", "-m", "eigener")
        faelle.append(("divergiert", "vier-portal", "gescheitert", "[7]"))

        print("GEGENTEST nachziehen()")
        ok = True
        for titel, name, erwartet, inhalt_soll in faelle:
            _, was, warum = nachziehen([name])[0]
            inhalt = (wurzel / name / "studien-archiv.json").read_text(
                encoding="utf-8")
            gut = (was == erwartet and inhalt == inhalt_soll)
            ok = ok and gut
            print("   %s %-20s -> %-12s Archiv %-6s %s"
                  % ("ok " if gut else "FEHLER", titel, was, inhalt,
                     warum if gut else "(erwartet %s / %s)"
                     % (erwartet, inhalt_soll)))
        print("\n" + ("Gegentest bestanden." if ok
                      else "GEGENTEST GESCHEITERT."))
        return 0 if ok else 1
    finally:
        KLONE = echte
        shutil.rmtree(wurzel, ignore_errors=True)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--still", action="store_true",
                   help="nur Rueckstaende zeigen, nicht die gesunden Hubs")
    p.add_argument("--nachziehen", action="store_true",
                   help="zurueckliegende Klone mit git pull --ff-only holen")
    p.add_argument("--gegentest", action="store_true",
                   help="beweisen, dass das Nachziehen nichts verliert")
    a = p.parse_args()

    if a.gegentest:
        return gegentest()

    try:
        draussen = live()
    except Exception as ex:  # noqa: BLE001
        print(f"studien.json nicht erreichbar ({ex}). Keine Aussage moeglich.")
        return 2
    drinnen = lokal()

    # Erst holen, dann messen. Gemessen wird danach noch einmal, damit die
    # Meldung den Stand NACH dem Nachziehen nennt und nicht den davor.
    geholt: list[tuple[str, str, str]] = []
    if a.nachziehen:
        rueckstand = []
        for domain, gesamt in sorted(draussen.items()):
            o = zuordnen(domain)
            # Nur hinter dem Stand. Wer VOR dem Stand liegt, traegt Arbeit,
            # die niemand kennt, und wird nicht angefasst.
            if o in drinnen and gesamt > drinnen[o]:
                rueckstand.append(o)
        if rueckstand:
            geholt = nachziehen(rueckstand)
            drinnen = lokal()

    if geholt:
        print("Nachgezogen:")
        for name, was, warum in geholt:
            print("  %-4s %-28s %s"
                  % ({"nachgezogen": "ok", "uebergangen": "--",
                      "gescheitert": "!!"}[was], name,
                     was if not warum else "%s, %s" % (was, warum)))
        print("")

    zeilen: list[str] = []
    zurueck = 0
    voraus = 0
    fehlt = 0
    summe_live = 0
    summe_lokal = 0

    for domain, gesamt in sorted(draussen.items()):
        ordner = zuordnen(domain)
        summe_live += gesamt
        if ordner not in drinnen:
            fehlt += 1
            zeilen.append(f"  ?  {domain:<26} kein Klon als {ordner}")
            continue
        hier = drinnen[ordner]
        summe_lokal += hier
        diff = gesamt - hier
        if diff > 0:
            zurueck += 1
            zeilen.append(f"  !! {domain:<26} {hier:>5} lokal, {gesamt:>5} live, "
                          f"{diff} fehlen")
        elif diff < 0:
            # Lokal mehr als live heisst: hier liegt Arbeit, die niemand kennt.
            voraus += 1
            zeilen.append(f"  !! {domain:<26} {hier:>5} lokal, {gesamt:>5} live, "
                          f"{-diff} NICHT GEPUSHT")
        elif not a.still:
            zeilen.append(f"  ok {domain:<26} {hier:>5}")

    print("\n".join(zeilen) if zeilen else "  nichts zu melden")
    print(f"\n{summe_lokal} Studien lokal, {summe_live} live.")

    # Der Gegentest am 01.12.2026 hat hier zwei Fehler gezeigt, beide in der
    # Bewertung und nicht in der Messung. Erstens lief ein fehlender Klon in
    # die Meldung "Alle Klone auf Stand": Ein Hub, den diese Wache gar nicht
    # sieht, ist aber keine Bestaetigung, sondern eine Luecke. Zweitens stand
    # unter jedem Befund der Rat, zu pullen, auch wenn lokal MEHR lag als live.
    # Dort hilft kein Pull, dort liegt Arbeit, die niemand kennt.
    if fehlt:
        print(f"ACHTUNG {fehlt} Hub(s) ohne Klon auf diesem Rechner. "
              f"Diese Wache kann zu ihnen nichts sagen.")
    if zurueck and a.nachziehen:
        # Nach einem Nachziehdurchgang ist ein Rueckstand etwas anderes als
        # davor: Er hat das Holen UEBERLEBT. Entweder lag eine eigene
        # Aenderung im Weg, oder der Pull scheiterte, oder die Auslieferung
        # ist dem Repo voraus, weil der Lauf gerade erst gepusht hat.
        print(f"ACHTUNG {zurueck} Klon(e) noch hinter dem Live-Stand, obwohl "
              f"nachgezogen wurde. Siehe die Zeilen unter 'Nachgezogen'.")
    elif zurueck:
        print(f"ACHTUNG {zurueck} Klon(e) hinter dem Live-Stand. "
              f"Erst die eigenen Aenderungen sichern, dann git pull --ff-only.")
    if voraus:
        print(f"ACHTUNG {voraus} Klon(e) vor dem Live-Stand. Dort liegt Arbeit, "
              f"die nicht ausgeliefert ist. Kein Pull, sondern ansehen.")
    if zurueck or voraus or fehlt:
        return 1
    print("Alle Klone auf Stand.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
