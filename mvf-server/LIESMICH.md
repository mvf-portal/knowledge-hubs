# Der Wecker auf dem MVF-Server

Ein PHP-Skript, das jeden Morgen einen einzigen Aufruf an GitHub schickt. Der
löst dort den Workflow „Dirigent" aus, und der stößt die zwölf Portale und den
Sammelbericht an.

Kein Node, kein wrangler, kein fremder Dienst — der Schlüssel bleibt auf Ihrem
Server.

## Warum es das gibt

GitHubs Cron ist ausdrücklich *best effort*. Am 24.08.2026 kam der nächtliche
Lauf zwei Stunden zu spät, am 26.08. wieder — und am **27. und 28.08. gar
nicht**, zwei Nächte hintereinander, in allen dreizehn Repositories. Kein
fehlgeschlagener Lauf, sondern gar keiner. Die **Ausführung** bei GitHub ist
verlässlich, die **Auslösung** nicht.

Die Aufgabenplanung auf dem Redaktionsrechner („MVF Laufwache") deckt das ab,
solange dieser Rechner läuft. Auf Reisen tut er das nicht. Der Server läuft
durch.

## Die Kette

```
MVF-Server (Cron)  --repository_dispatch-->  knowledge-hubs
                                                  │  Workflow "Dirigent"
                                                  └--workflow_dispatch--> 12 Portale
                                                                          └-> Sammelbericht
```

## Ein Token für beide Stellen

Entschieden am 28.08.2026: **ein** fein granuliertes Token, das an beiden
Stellen liegt.

| | |
|---|---|
| **Repository access** | **alle Repositories** des Kontos mvf-portal (Stand 13.11.2026: zwanzig Portale und `knowledge-hubs`). Neue Hubs sind damit ohne Änderung am Token erreichbar. |
| **Contents** | Read and write — für `repository_dispatch` in knowledge-hubs |
| **Actions** | Read and write — zum Starten der Workflows in den zwölf Portalen |
| **Liegt** | auf dem MVF-Server in `wecker-zugang.php` **und** als GitHub-Secret `DIRIGENT_TOKEN` |

Beide Berechtigungen sind nötig, weil es zwei verschiedene Aufrufe sind:
`repository_dispatch` verlangt **Contents**, `workflow_dispatch` verlangt
**Actions**. Fehlt eine, bricht die Kette an genau der Stelle ab — und GitHub
antwortet auf fehlende Rechte mit **403** oder **404**, nicht mit einer
sprechenden Meldung.

Der Preis gegenüber zwei getrennten Token: Das Token auf dem Webserver kann
mehr, als es dort bräuchte — es könnte in allen zwölf Portalen Läufe starten.
Wer das später enger ziehen will, legt ein zweites Token an (Contents: Read and
write, nur `knowledge-hubs`), trägt es in `wecker-zugang.php` ein und nimmt dem
ersten die Contents-Berechtigung. Das ist eine Minute Arbeit und ändert an der
Kette nichts.

## Einrichten

### 1. Dateien hochladen

Per FTP nach `/wecker/` im Web-Verzeichnis (dieselbe Ebene wie `/zaehler/`):

* `wecker.php`
* `wecker-zugang.php` — aus `wecker-zugang-muster.php` erzeugt und ausgefüllt

**`wecker-zugang.php` muss `.php` heißen.** MVF läuft auf nginx, `.htaccess`
wird dort nicht gelesen; eine `.json` oder `.txt` wäre unter ihrer Adresse
abrufbar — mitsamt Token. Dieselbe Lehre wie beim Zähler.

Aus demselben Grund heißt das Protokoll **`wecker.log.php`** und beginnt mit
`<?php exit; ?>`. Eine frühere Fassung schrieb nach `wecker.log` — die Datei
war unter ihrer Adresse lesbar. Liegt sie noch auf dem Server: löschen.

### 2. Token eintragen

In `wecker-zugang.php` das fein granulierte GitHub-Token einsetzen — dasselbe,
das auch als Secret `DIRIGENT_TOKEN` bei GitHub liegt (Contents *und* Actions
je Read and write, alle Repos des Kontos).

`schluessel` bleibt leer, wenn der Hoster Cron kann — dann ist der Aufruf über
das Netz gesperrt und das Skript nur von der Kommandozeile erreichbar.

### 3. Cron einrichten

Im Panel des Hosters ein täglicher Auftrag, 06:20 Uhr:

```
php /pfad/zum/webverzeichnis/wecker/wecker.php
```

Seit dem 21.10.2026 eine **zweite** Zeile, täglich 08:00 Uhr — die Kontrolle
vor dem Versand (Workflow `kontrolle.yml`: stößt gescheiterte oder fehlende
Hub-Läufe neu an, meldet per Issue nur, was danach noch scheitert):

```
php /pfad/zum/webverzeichnis/wecker/wecker.php kontrolle
```

Ohne Argument weckt das Skript den Morgenlauf wie bisher; erlaubt sind nur
`morgenlauf` und `kontrolle`. Im Protokoll steht das Ereignis in eckigen
Klammern.

Den genauen PHP-Pfad nennt das Panel; bei manchen Hostern heißt er
`/usr/bin/php8.2` oder ähnlich. Die Zeit ist bewusst gewählt: GitHub hätte bis
dahin seinen eigenen Zeitplan gehabt (03:03–03:47 UTC), und bis zum Versand um
10:00 bleiben über drei Stunden.

### 3b. Falls der Hoster keinen Cron kann

Dann `schluessel` in `wecker-zugang.php` auf 24 Zufallszeichen setzen und das
Skript von außen aufrufen lassen — etwa durch einen kostenlosen Ping-Dienst
oder einen anderen Rechner, der ohnehin läuft:

```
https://www.monitor-versorgungsforschung.de/wecker/wecker.php?schluessel=…
```

Ohne den richtigen Schlüssel antwortet das Skript mit 404 und tut nichts.

### 4. Prüfen

Auf der Kommandozeile des Servers:

```
php /pfad/.../wecker/wecker.php
```

Erwartet: `Weckruf abgesetzt.` — und danach läuft in knowledge-hubs der
Dirigent. Protokoll: `wecker.log.php` neben dem Skript, eine Zeile je Lauf.

Den Dirigenten allein prüfen, ganz ohne Server:

```
gh workflow run dirigent.yml -R mvf-portal/knowledge-hubs -f nur_studien=true
```

## Wenn etwas klemmt

| Bild | Ursache und Abhilfe |
|---|---|
| `GitHub antwortete 401` | Token falsch kopiert oder abgelaufen — neu erzeugen, in `wecker-zugang.php` eintragen. |
| `GitHub antwortete 404` | Das Token sieht das Repo nicht. Repository-Auswahl prüfen: `knowledge-hubs` ausgewählt, Contents auf *Read and write*. GitHub antwortet auf fehlende Rechte bewusst mit 404. |
| `GitHub antwortete 422` | `ereignis` passt nicht zu `types: [morgenlauf]` in `dirigent.yml`. |
| `Netzfehler: …` | Der Server darf nicht nach außen. Beim Hoster ausgehende HTTPS-Verbindungen freischalten lassen. |
| Dirigent läuft, Portale nicht | Dem Token fehlt *Actions: write* oder ein Portal fehlt in der Repository-Auswahl. Das Protokoll des Workflows nennt jedes Repo einzeln. |

## Im Betrieb

Doppelte Weckrufe kosten nichts: `update_studies.py` bricht ab, sobald für den
Tag Studien im Archiv stehen — ohne PubMed-Abruf, ohne Modellanfrage. Es ist
also gleichgültig, ob an einem Morgen GitHubs Cron, der Server und die
Laufwache alle drei anspringen.

Für die **Meldung** gilt das nicht. Die Laufwache läuft um 05:00 und 08:00
Ortszeit, der Server ruft den Dirigenten um 04:20 UTC — die Frührunde kommt
ihm also zwanzig Minuten zuvor und findet zwangsläufig „KEIN Lauf heute“.
Anstoßen soll sie trotzdem, dafür ist sie da. Seit dem 20.12.2026 meldet sie
einen gescheiterten Lauf aus dieser Runde aber nicht mehr sofort, sondern
schreibt ihn nur ins Protokoll: Der Dirigent weckt denselben Hub gleich noch
einmal, und meist gelingt es dann. Erst die Runde um 08:00 meldet, was dann
noch offen ist. Dasselbe gilt für die Wochen- und Monatsausgabe, die der
Dirigent erst gegen 05:55 startet.

Der Anlass: Am 20.12.2026 scheiterte der von der Frührunde angestoßene Lauf
von neuro-portal um 05:12 an der PMID-Schwelle, um 05:13 ging die Mail „1
Lauf/Laeufe heute früh gescheitert“ hinaus, und um 05:26 lief der Hub. Und
freitags meldete die Frührunde fünfmal in einem Monat zwanzig versäumte
Wochenausgaben, die eine Stunde später alle sauber durchliefen.

Das Token hat ein Ablaufdatum. Der Ausfall wäre nicht still — er steht in
`wecker.log.php` und fällt spätestens in der 08-Uhr-Meldung der Laufwache auf —,
aber das Datum gehört trotzdem in den Kalender.
