# Challenge A: BoQ analysis assistant

Web app that imports German bills of quantities (Leistungsverzeichnis, LV) in GAEB DA XML, GAEB 90, Excel or PDF (text layer) format, checks them with a formal rule set (R01-R10) and lists the findings in the browser. User interface and messages are German. Milestone 1 covers: upload (X81/X83/X84/X86) -> common data model -> rules R01-R04 -> findings list with filters and jump to the quoted text. Milestone 2 completes the rules R05-R10 and adds the evaluation against approved labels. Milestone 3 adds the Excel import (.xlsx/.xlsm) with automatic column detection and manual correction of the mapping. The GAEB 90 import (F1.4: .d83/.d84/.d86) and a paginated findings list follow in the hardening package. The PDF import (F1.3, text layer only, always marked "unsicher") was added ahead of the CLAUDE.md work order at the user's request ([ADR 0012](docs/claude/adr/0012-f1-3-pdf-import.md)).

## Unterstützte Uploads

| Endung (jede Schreibweise) | Format | Hinweis |
| --- | --- | --- |
| `.x81`, `.x83`, `.x84`, `.x86`, `.xml` | GAEB DA XML | Namespace-unabhängig; beschädigte Dateien werden teilweise importiert |
| `.d83`, `.d84`, `.d86` | GAEB 90 (feste Satzlänge, 80 Zeichen) | siehe „GAEB-90-Import“ |
| `.xlsx`, `.xlsm` | Excel | mit Spaltenzuordnung, siehe „Excel-Import“ |
| `.pdf` | PDF mit Textebene | regelbasiert erkannt, immer „unsicher“, siehe „PDF-Import“ |

**Nicht unterstützt:** GAEB 2000 (`.p81` bis `.p86`, `.p8x`): Im Datensatz gibt es keine Beispieldatei, der Upload wird mit einer deutschen Meldung abgelehnt (bitte als GAEB DA XML oder GAEB 90 exportieren). Ebenso `.xls` und CSV. Eingescannte PDFs ohne Textebene, verschlüsselte und beschädigte PDFs werden mit einer deutschen Meldung abgelehnt.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) (Python 3.11+) and Node.js with npm.

```sh
make install     # uv sync + npm --prefix frontend install
make dev         # backend on :8000, UI on http://127.0.0.1:5173 (proxies /api to the backend)
make test        # backend tests (pytest) and frontend tests (vitest)
make e2e         # browser test (Playwright) with its own backend and frontend
make evaluate    # rule findings against the approved labels of the reviewed subset
make excel-sample  # trial-run Excel file derived from a real X83 (git-ignored cache/samples/)
make pdf-survey  # PDF import over all dataset PDFs: counts per file and agreement with the GAEB files
```

`make` is not installed on every machine (for example on Windows). The same steps without make:

```sh
uv sync
npm --prefix frontend install
uv run python scripts/dev.py            # starts backend and frontend, Ctrl+C stops both
uv run python -m pytest                 # backend tests
npm --prefix frontend test              # frontend tests
npm --prefix frontend run build         # type check and production build
npm --prefix frontend run test:e2e      # browser test, same as make e2e
uv run python scripts/evaluate.py       # evaluation, same as make evaluate
uv run python scripts/make_excel_sample.py   # same as make excel-sample
uv run python scripts/pdf_survey.py     # same as make pdf-survey
```

**Browser test (`make e2e`).** On first use install the browser once: `npx --prefix frontend playwright install chromium`. The test starts its own backend (port 8100, data in the git-ignored `cache/e2e`) and its own frontend (port 5174), so it does not interfere with `make dev`. It uploads real files from `Challenge A Dataset/` (X83, GAEB 90, the LV-Ausdruck PDF and an Excel file derived from the X83 with `scripts/make_excel_sample.py`), checks the import log, the findings, filters, the jump to the quoted text, rating a finding and the German error for a faulty file. Without the dataset folder the tests that need it are skipped with a German reason; the faulty-file test still runs.

`python -m pytest` and `python -m uvicorn` are used on purpose: some Windows policies block the generated `pytest.exe` and `uvicorn.exe` launchers.

Open http://127.0.0.1:5173, choose a GAEB XML, GAEB 90 or Excel file and press "Importieren und prüfen" (Excel: check the column mapping first, see "Excel-Import"). A project and its upload can be deleted again in the UI.

## Data and privacy

- Input data: `Dataset/Challenge A Dataset/` (the 44 original files; also accepted at `Challenge A Dataset/`). Originals are never modified and are ignored by Git. The real-file tests read from there and are skipped with a clear reason if the folder is missing.
- Application data lives in `cache/` (SQLite database and stored uploads). Override with `BOQ_DATA_DIR` in `.env`. `cache/`, `uploads/`, `.env` and `*.sqlite3` are ignored by Git.
- Nothing leaves the machine: no language model is used in this milestone. BoQ content is never written to logs (only IDs, counts and durations); the same holds for the comments on findings.
- Damaged or truncated GAEB XML and GAEB 90 files are imported partially: everything readable stays visible, the import log names the damage under "Nicht lesbare Stellen" and the badge reads "Import unvollständig". Truncation is only claimed when the damage is at the end of the file; damage in the middle is reported as such. Positions that the damage may have cut off are marked "möglicherweise unvollständig" and their findings carry a note. A file without any readable item, or a file that is not GAEB, is rejected with a German message.
- Upload limit: 25 MB (`BOQ_MAX_UPLOAD_BYTES`).

## API (backend, port 8000)

| Method and path | Purpose |
| --- | --- |
| `POST /api/projects` (multipart field `file`, optional field `mapping` = JSON column mapping, Excel only) | Import and check a GAEB XML, GAEB 90 (.d83/.d84/.d86), Excel or PDF (text layer) file; returns the analysis result |
| `POST /api/excel/preview` (multipart field `file`, optional `sheet`, `header_row`) | Sheets, detected header row, columns with samples and proposed mapping of an Excel file; stores nothing |
| `GET /api/projects/{id}` | Stored analysis result, 404 if unknown |
| `PUT /api/projects/{id}/findings/{finding_id}/review` (JSON `{"status": "open"\|"confirmed"\|"rejected", "comment": "…"}`, comment up to 2,000 characters) | Confirm, reject or comment on a finding; stored per project and returned as `reviews` by `GET /api/projects/{id}` |
| `DELETE /api/projects/{id}` | Delete project, analysis, reviews and stored upload |
| `GET /api/health` | Liveness check |

Faulty files return 422 with a German message (413 if too large); a rule that fails is reported as an import warning and the other results stay visible. A damaged GAEB XML file with readable items returns 200 with the readable part and an entry under unreadable passages.

## GAEB-90-Import

`.d83` (LV), `.d84` (Angebot) und `.d86` (Auftrag) sind die älteren GAEB-Dateien mit festen 80-Zeichen-Sätzen. Der Leser (`backend/app/importers/gaeb90.py`) bildet sie auf dasselbe Datenmodell ab wie GAEB XML: Titel und Untertitel aus der Ordnungszahl-Maske des Kopfsatzes (Los nur aus dem Satz 10, den keine Datei des Datensatzes enthält), Ordnungszahl, Kurztext, Langtext, Menge, Einheit, EP (mit Zehntel-Cent), GP, Bedarfs- und Wahlpositionen, Titelsummen, Vorbemerkungen (Vertragstexte T1 als Vorbemerkung zum LV, Notizen am Titel) und Gesamtsumme. Zeichensatz cp850 oder cp1252 (automatisch gewählt), Satzaufbau und Entscheidungen: [ADR 0008](docs/claude/adr/0008-gaeb90-import.md).

- **Beschädigte Dateien:** Zeilen mit falscher Länge oder unlesbarer Satznummer werden übersprungen und mit der Zeilennummer gemeldet; eine Datei ohne Abschlusssatz (99) gilt als abgeschnitten (die letzte Position wird genannt und markiert). Die lesbaren Teile bleiben sichtbar. Eine Datei ohne Kopfsatz 00 oder mit XML-Inhalt wird mit einer deutschen Meldung abgelehnt.
- **Angebotsdateien (D84):** In der Phase 84 sind Kurztext und Langtext nicht enthalten, die Datei `StBALV23040.D84` besteht nur aus Preissätzen (ohne Menge und Einheit). Die Prüfungen, die diese Felder brauchen (R01, R02, R05 bis R10 je nach Feld), werden dann nicht ausgeführt, und das Importprotokoll sagt das einmal auf Deutsch („Die Prüfungen … wurden nicht ausgeführt“). Bitte das zugehörige LV (D83 oder D86) hochladen. Eine D84 wird nicht mit der D86 zusammengeführt. Für X84 (XML) gilt diese Logik noch nicht.
- **Preise:** Die D84- und D86-Dateien sind die ersten bepreisten Daten; EP und GP sind Quellwerte, keine Fehlerlabels. Ein fehlender Preis bleibt unbekannt, nie 0. R09, R10 und der Wertanteil der Befunde arbeiten auf diesen Dateien.

## PDF-Import

PDF-Dateien mit **Textebene** (alle 34 PDFs des Datensatzes haben eine) werden regelbasiert mit pdfplumber gelesen (`backend/app/importers/pdf_text.py`, `pdf.py`); es ist kein Sprachmodell beteiligt, gerechnet wird nur im Code. Das Ergebnis ist **immer als „unsicher“ gekennzeichnet**: Quelle „PDF (unsicher)“, Abzeichen und Hinweis im Importprotokoll, erster Importhinweis („PDF-Import: Die Struktur wurde regelbasiert … ist unsicher“) und ein Abzeichen „unsicher“ auf jedem Befund. Jede Position und jeder Titel trägt die Seite und die Originalzeile („Seite N“ in der LV-Ansicht); der Sprung vom Befund zur Textstelle funktioniert wie bei den anderen Formaten. Die Regeln R01–R10 laufen unverändert.

- **Erkannte Layouts:** AVA-Ausdrucke, in denen die Ordnungszahl (OZ) mit dem Kurztext in einer Zeile steht und eine Mengenzeile die Position abschließt (`35 m3 .... ....`, `1.140,000 m3`, `1psch GP ....`, `1,000 St 26.000,000 26.000,00`), sowie das Angebotslayout mit einer Zeile je Position (`2.1.60 550,000 m³ 28,50 15.675,00`). Leere Preisspalten sind unbekannt, nie 0. „Nur Einh.-Pr.“ gilt als nicht in der Summe.
- **Nicht unterstützt:** Ausdrucke mit relativen Ordnungszahlen (`.2`, `1.2 .. 18`; z. B. `LV_14a`–`LV_14c`). Überwiegen solche Zeilen, wird die Datei mit einer deutschen Meldung abgelehnt, sonst erscheinen sie unter „Nicht lesbare Stellen“ mit Seite und Zeile (`LV_13_ELT`: teilweise).
- **Nicht lesbar:** Ein Scan ohne Textebene („keine Textebene (vermutlich ein Scan)“), ein verschlüsseltes oder passwortgeschütztes, ein beschädigtes PDF und eine Datei, die gar kein PDF ist, werden mit einer deutschen Meldung abgelehnt; das vorherige Ergebnis bleibt sichtbar. Eine einzelne nicht lesbare Seite wird mit ihrer Seitenzahl gemeldet, die übrigen Seiten bleiben erhalten.
- **Laufzeit:** Das Auslesen der Textebene dominiert. Das 136-seitige `HEM2301-2_Gesamt-LV.pdf` braucht über die API rund 7 Sekunden (gemessen 6,8 s, Grenze im Test 15 s); `LV-Ausdruck-[PROJEKT_004].pdf` unter 1 Sekunde.
- **Prüfung gegen die GAEB-Dateien:** Für sechs PDFs gibt es dasselbe LV als GAEB-Datei. Die Tests (`backend/tests/test_pdf_real.py`, überspringen ohne Datensatz) vergleichen OZ, Menge, Einheit und Preis: `LV-Ausdruck-[PROJEKT_004].pdf` und `Angebot AN24-0305.pdf` stimmen vollständig überein (50 bzw. 274 Positionen, übereinstimmende LV-Summen), bei den vier anderen stimmen alle OZ und Mengen in gleicher Reihenfolge überein. Das misst den Leser, nicht die Qualität des LV; **Genauigkeit der Befunde nicht gemessen** (keine freigegebenen Labels).
- **Umfrage über alle PDFs:** `make pdf-survey` (oder `uv run python scripts/pdf_survey.py`) gibt je Datei Seiten, Positionen, Titel, nicht lesbare Zeilen, Warnungen, Sekunden und Status aus und danach den Abgleich der sechs Paare. Nur Zahlen und Dateinamen, nie LV-Text. Die Ergebnisse stehen in [ADR 0012](docs/claude/adr/0012-f1-3-pdf-import.md).
- **Grenzen:** Kein OCR. Die Erkennung ist eine Heuristik: Positionsgrenzen oder Texte können in fremden Layouts falsch zugeordnet sein, deshalb „unsicher“ und der Abgleich mit dem Original. Die Strukturierung durch ein Sprachmodell (Meilenstein 4) ist als Erweiterungspunkt `PdfStructuringFallback` benannt, aber nicht umgesetzt.

## Befunde bewerten

Jede Karte in den Prüfungsergebnissen hat die Schaltflächen **Bestätigen**, **Ablehnen** und **Zurücksetzen** sowie ein Feld **Kommentar** (bis 2.000 Zeichen) mit **Kommentar speichern**. Status und Kommentar werden je Projekt in SQLite gespeichert und bleiben nach einem Neustart erhalten. Abgelehnte Befunde bleiben in der Liste, sind aber deutlich markiert (Abzeichen „Abgelehnt“, abgeblendet, Begründung durchgestrichen). Der Filter **Bewertung** blendet sie aus („Ohne abgelehnte“) oder zeigt nur offene, bestätigte oder abgelehnte Befunde. Abgelehnte Befunde werden in einem späteren Schritt (Risikobericht, Milestone 5) aus dem Bericht ausgenommen; ein Bericht existiert noch nicht. Ein erneuter Import derselben Datei legt ein neues Projekt an, dort sind alle Befunde wieder offen. Das Kommentarfeld meldet unter der Karte, dass Bestätigen und Ablehnen den Kommentar mit speichern; Zurücksetzen verwirft auch einen noch nicht gespeicherten Entwurf.

**Lange Befundlisten.** Die Liste zeigt 50 Befunde pro Seite (Navigation „Zurück“ / „Weiter“, „Seite x von y“). Jede Änderung eines Filters springt auf Seite 1; Filter und der Sprung zur Textstelle funktionieren seitenübergreifend.

## Regeln R01–R10

R01 bis R04 (Milestone 1): R01 Menge fehlt, null oder negativ; R02 Einheit fehlt, unbekannt oder uneinheitlich geschrieben; R03 doppelte Ordnungszahl sowie Lücken und Abweichungen von der üblichen Schrittweite je Titel; R04 Positions-GP gegen Menge × EP und Titel-GP gegen die Summe der Positionen (Bedarfspositionen ohne Gesamtbetrag zählen nicht mit).

R05 bis R10 (Milestone 2), jede Regel eine eigene Funktion in `backend/app/rules/rNN.py` mit Eintrag in der Registry:

| Regel | Prüfung | Schwelle (Konstante im Modul) |
| --- | --- | --- |
| R05 Langtext | Langtext fehlt (mittel) oder ist auffällig kurz (niedrig). Stundenlohn- und „wie vor“-Positionen sind nicht ausgenommen. | `R05_MIN_LONG_TEXT_CHARS = 25` Zeichen (r05.py) |
| R06 Einheit zur Leistung | Die Einheit passt nicht zur Leistung, z. B. Betonstahl in m³/m² oder Ortbeton in m². | Schlagwortliste in `backend/app/rules/config/r06_unit_fit.json` |
| R07 Dublette | Nahezu gleicher Text mit anderer Einheit (mittel) oder anderer Menge (niedrig), im ganzen LV. Ein Befund je Gruppe (Cluster) nahezu gleicher Positionen, nicht je Paar; die Begründung nennt bis zu 10 Ordnungszahlen. | `DUPLICATE_RATIO = 0.95` (similarity.py) |
| R08 Mengenausreißer | Menge weicht um Faktor 10 oder mehr vom Median ähnlicher Positionen ab. | `R08_FACTOR = 10`, `R08_MIN_COMPARISON = 2` (r08.py) |
| R09 Einheitspreis | EP null oder negativ (hoch) oder Ausreißer um Faktor 10 gegen ähnliche Positionen (mittel). Ohne EP (unbepreiste X83) gibt es keinen Befund: ein fehlender Preis ist unbekannt, nicht null. | `R09_FACTOR = 10`, `R09_MIN_COMPARISON = 2` (r09.py) |
| R10 Pauschale | Pauschalposition (`LumpSumItem` = Yes oder Menge 1 in psch/pauschal) mit mindestens 5 % Wertanteil am LV-Gesamtbetrag; Kategorie Risiko, ab 20 % hoch. Nur bei vollständig bepreistem LV. | `R10_SHARE_THRESHOLD_PERCENT = 5`, `R10_HIGH_SHARE_PERCENT = 20` (r10.py) |

„Ähnlich“ (R07, R08, R09) heißt: gleiche Zahlen im Text (so sind DN 100 und DN 150 keine Dubletten), gleiche Einheit und ein Kurztext mit mindestens 90 % Übereinstimmung (`SIMILAR_SHORT_TEXT_RATIO = 0.9`). Der Vergleichswert ist der Median der ähnlichen Gruppe; er wird im Code berechnet. Alle Zahlen stammen aus der hochgeladenen Datei.

**R06 ohne Codeänderung erweitern:** Die Datei `backend/app/rules/config/r06_unit_fit.json` ist eine Liste von Einträgen mit `trade`, `keywords`, `exclude_keywords`, `forbidden_units` und `expected` (deutscher Text für die Begründung). Einen Eintrag ergänzen, Backend neu starten, fertig (die Datei wird beim Start gelesen und gemerkt). Der Eintrag für Betonstahl überspringt Positionen mit Formulierungen wie „inkl. Bewehrung“ oder „ohne Bewehrung“ (`exclude_keywords`), damit Stahlbeton in m³ nicht als Fehler gemeldet wird. Eine fehlende oder fehlerhafte Datei lässt nur R06 ausfallen; das LV und die übrigen Ergebnisse bleiben sichtbar, der Import zeigt eine Warnung.

R09 und R10 zeigen auf den mitgelieferten X83-Dateien keine Befunde (unbepreist). Getestet werden sie mit der klar als synthetisch markierten Datei `backend/tests/fixtures/synthetic_r09_r10_x84.xml`.

## Excel-Import

Unterstützt werden `.xlsx` und `.xlsm` (maximal 25 MB). `.xls` und CSV werden mit einer deutschen Meldung abgelehnt (bitte als `.xlsx` speichern). Im Datensatz gibt es **keine Excel-Beispieldatei**; die Spaltenerkennung beruht auf Kopfzeilen-Synonymen aus den X83-Dateien und üblichen LV-Tabellen ([ADR 0008](docs/claude/adr/0008-excel-import-mapping.md)).

**Ablauf.** Excel-Datei wählen und „Importieren und prüfen“ drücken: Der Server liest die Datei nur zur Vorschau (`POST /api/excel/preview`, es wird nichts gespeichert). Die Oberfläche zeigt das Tabellenblatt, die Kopfzeile, je Feld die erkannte Spalte und die Überschriften mit bis zu drei Beispielwerten. Die Zuordnung kann pro Feld geändert werden; Blatt und Kopfzeile lassen sich wechseln (neue Vorschau). Ordnungszahl (OZ) und Kurztext sind Pflicht; eine Spalte darf nur einem Feld zugeordnet sein. „Importieren und prüfen“ schickt die Datei mit der Zuordnung (`mapping`) an `POST /api/projects`; danach laufen R01–R10 unverändert. „Spaltenzuordnung korrigieren“ im Projektkopf öffnet die Zuordnung mit den gespeicherten Werten erneut und legt beim Import ein **neues Projekt** an; das alte bleibt erhalten.

**Kopfzeile und Synonyme** (Groß-/Kleinschreibung, `. : - _ /`, Zeilenumbrüche und Leerzeichen werden ignoriert; zuerst genauer Treffer, dann Anfang der Überschrift ab 4 Zeichen). Die Kopfzeile ist die Zeile mit den meisten Treffern in den ersten 30 Zeilen (mindestens 2). Bei mehreren Blättern gewinnt das Blatt mit den besten Treffern.

| Feld | Synonyme (`HEADER_SYNONYMS` in `backend/app/importers/excel.py`) |
| --- | --- |
| OZ* | oz, ordnungszahl, pos, pos.-nr., position, positionsnummer, nr, lfd. nr. |
| Kurztext* | kurztext, bezeichnung, leistung, leistungsbeschreibung, text, beschreibung |
| Langtext | langtext, ausführliche beschreibung, beschreibung lang |
| Menge | menge, lv-menge, masse, anzahl, qty |
| Einheit | einheit, me, eh, einh, mengeneinheit |
| EP | ep, einheitspreis, epreis, preis je einheit |
| GP | gp, gesamtpreis, gesamtbetrag, gpreis, betrag |
| Positionsart | art, positionsart, postyp, positionstyp |

**Gliederung aus der OZ.** Eine Zeile, deren OZ (an den Punkten getrennt) der Anfang der OZ einer späteren Zeile ist, ist ein Titel (`01`) oder Untertitel (`01.01`); Positionen gehören zum tiefsten passenden Titel. Führende Nullen zählen beim Vergleich nicht (`1`, `01` und `001` sind derselbe Titel; die angezeigte OZ bleibt unverändert), Buchstaben werden ohne Beachtung der Groß-/Kleinschreibung verglichen. Es gibt kein Los. Findet eine Position in einem Blatt mit Titeln keinen passenden Titel, meldet das Importprotokoll das einmal gesammelt („Positionen ohne zugehörigen Titel“). Eine nummerierte Zeile ohne Menge, Einheit, EP und GP, die weniger OZ-Stufen hat als die tiefste Zeile mit Menge oder Einheit (z. B. ein „02 Außenanlagen“ am Ende des Blatts), wird als Titel ohne Positionen gelesen und mit „Titel 02 enthält keine Positionen.“ gemeldet; Zeilen auf Positionstiefe bleiben Positionen, damit R01 sie prüfen kann. Steht in einer Titelzeile ein Betrag in der GP-Spalte, wird er als Titelsumme übernommen (R04 vergleicht ihn mit der Summe der Positionen). Positionen vor dem ersten Titel haben keinen Titel.

**Vorbemerkungen.** Zeilen ohne OZ mit Text (Kurz- oder Langtext) sind Vorbemerkungen des zuletzt gelesenen Titels, vor dem ersten Titel des gesamten LV. Zeilen ohne OZ mit Menge oder Preisen (z. B. Summenzeilen) werden übersprungen und als Warnung gemeldet.

**Zahlen.** Deutsche Schreibweise `1.234,56`, `12,5`, `12,50 €`; echte Excel-Zahlen werden ohne Gleitkomma-Rundung gelesen. `1.234` ohne Komma gilt als Tausenderpunkt (1234) und erzeugt eine Warnung im Importprotokoll. Eine **leere Zelle ist unbekannt und nie 0**; eine ausdrückliche 0 bleibt 0. Text, der keine Zahl ist (z. B. „ca. 5“), steht mit Zeilennummer unter „Nicht lesbare Stellen“ und wird nicht verwendet; die übrigen Positionen bleiben erhalten. Formeln ohne gespeicherten Wert (Datei nie in Excel geöffnet) gelten als unbekannt und werden gemeldet; die Datei wird dafür nur ein zweites Mal gelesen, wenn sie überhaupt Formeln enthält.

**Positionsart.** Text mit „Bedarf“ oder „Eventual“ ist eine Bedarfsposition (nicht in der LV-Summe), mit „Wahl“ oder „Alternativ“ eine Wahlposition (in der LV-Summe), sonst eine normale Position.

**Hinweise und Grenzen.** Die OZ-Spalte sollte als Text formatiert sein: Excel macht aus `01.10` sonst die Zahl 1,1. Das Importprotokoll warnt gesammelt, wenn OZ-Zellen als Zahl mit Nachkommastellen gespeichert sind (ganze Zahlen wie `1` sind unkritisch). Pro Blatt werden höchstens 50.000 Zeilen gelesen (sonst Warnung). Ein Excel-Feld fasst höchstens 32.767 Zeichen. Eine Position, deren OZ der Anfang einer späteren OZ ist (z. B. `01.0010` und `01.0010.01`), wird als Titel gelesen; dafür gibt es keine Zuordnung.

**Probelauf ohne eigene Excel-Datei.** `make excel-sample` (oder `uv run python scripts/make_excel_sample.py [Pfad-zur-X83]`) schreibt aus `GAEB-[PROJEKT_004].X83` die Datei `cache/samples/GAEB-[PROJEKT_004].xlsx` (Spalten OZ, Kurztext, Langtext, Menge, Einheit, EP, GP, Positionsart, zwei Zeilen vor der Kopfzeile). Der Ordner `cache/` ist von Git ausgeschlossen; die Datei enthält NDA-Daten und wird nie eingecheckt.

**Prüfung gegen den XML-Import.** `backend/tests/test_excel_import.py` exportiert alle vier echten X83-Dateien im Speicher nach Excel und vergleicht den Excel-Import mit dem XML-Import: gleiche Positionen (OZ, Kurztext, Menge, Einheit, Art, in Summe), Langtext, Gliederung, Vorbemerkungen und dieselben Regelbefunde. Bewusst ausgenommen sind nur: `lump_sum` (kein Excel-Feld; nur R10 liest es, und R10 braucht ein vollständig bepreistes LV), die Quellverweise (Blatt und Zeile statt XML-Element) und Texte über 32.767 Zeichen (eine Position der SAS-Datei hat 193.264 Zeichen Langtext; im Test wird bis zur Zellgrenze verglichen). Mengen ab 1.000 stehen im Export als „1.400“ und lösen die Tausender-Warnung aus.

## Auswertung (`make evaluate`)

`make evaluate` (oder `uv run python scripts/evaluate.py`) wertet die Regelbefunde gegen `data/ground_truth.json` aus. Gewertet werden nur freigegebene Labels (`review_status = approved`, Ergebnis `issue_present` oder `issue_absent`) der geprüften Teilmenge `data/evaluation/subset_manifest.json`. Unsichere, nicht anwendbare und offene Labels werden gezählt, aber nicht gewertet; nicht geprüfte Positionen gelten nicht als fehlerfrei. Die Quellen werden über ihren SHA-256 geprüft. Die GAEB-90-Quelle (D86) wird mit dem GAEB-90-Leser eingelesen; ihre 41 ausgewählten Positionen zählen als lesbare Abdeckung (Zuordnung über die Satznummer des Satzes 21).

**Stand: Genauigkeit nicht gemessen.** Es gibt 91 ausgewählte Positionen und 0 freigegebene Labels (kein Prüfer benannt). Erst wenn ein Fachprüfer Labels freigibt und `evaluation_ready` gesetzt ist, gibt das Skript Gefunden, Verpasst und Fälschlich gemeldet aus, und zwar nur innerhalb der geprüften Abdeckung. Recall ohne Positive und Precision ohne bewertete Befunde sind nicht definiert und werden nie als 100 % angezeigt.

## Team-Übergabe für Claude

`docs/claude/README.md` ist der Einstieg für die Claude-Sitzung eines Teammitglieds: aktueller Stand, Entscheidungen (ADRs), Plan und Änderungsprotokoll.

## Read first

- [CLAUDE.md](CLAUDE.md): goal, work order and implementation rules.
- [Requirements](docs/requirements.md): extracted from the supplied Pages document; 26 functional requirements.
- [Check catalogue](docs/check_catalouge.md): all 24 checks. The filename follows the requested spelling; `docs/check_catalogue.md` is a compatibility pointer.
- [Data inventory](docs/data_inventory.md): actual input paths and current gaps.
- [Dataset availability](docs/dataset_availability.md): what was actually delivered against the four promised data categories.
- [Ground-truth plan](docs/ground_truth_plan.md): active plan selecting 91 existing items, with review before scoring.
- [Ground-truth audit](docs/ground_truth_audit.md): full inspection results and how to obtain or create missing labels.
- [Supplementary data](docs/external_data_report.md): extracted price catalogue and reliable public historical, faulty-case and price references.

Original input: `Dataset/Challenge A Dataset/` (44 files). Original requirements: `Challenge_A_Requirements_EN_AR.pages`. Keep both unchanged. The setup adds documentation and ignores local source data, uploads, caches and keys in Git.

Added data: `data/derived/price_catalogue/` (720 local project-price rows), `data/external/historical_costs/` (7 observations), `data/external/faulty_cases/` (5 case seeds) and `data/external/unit_prices/` (21 references). JSON retains provenance; CSV supports table viewing/import. The private catalogue is kept locally. The external cases are not approved accuracy labels for the supplied BoQs.

## Open Kimi

In a terminal where your Tesseracted gateway variables are exported:

```zsh
cd "/Users/omarelfatairy/Desktop/My Computer/D/Mechatum"
opencode --standalone
```

`opencode.json` keeps the existing `tesseracted/coder` model and gateway settings. Its `instructions` array loads CLAUDE.md, the requirements, check catalogue and concise data inventory. The [OpenCode instructions documentation](https://opencode.ai/docs/instructions/) describes this loading mechanism. Start a new session to use this setup.

Required environment variables: `TESSERACT_BASE_URL` (without trailing `/v1`, because the existing configuration appends it) and `TESSERACT_API_KEY`. `.env.example` contains blank placeholders only. No API key was copied or created, and a `.env` file must not be assumed to be automatically loaded into the terminal environment.

Paste this first message into Kimi:

> Follow CLAUDE.md and read docs/requirements.md, docs/check_catalouge.md and docs/data_inventory.md. Follow docs/ground_truth_plan.md for evaluation; the primary ground truth is a reviewed subset of existing data. Work in this Mechatum directory. The real data is in Challenge A Dataset/, and data/ground_truth.json is a draft for the 91-item selection with no approved labels yet. Do not treat unknown items as correct or create a synthetic primary ground truth. Propose the first narrow GAEB upload-to-findings package using GAEB-[PROJEKT_004].X83, with parser checks and focused rule fixtures. State missing prerequisites and how tests will run. Wait for my approval of that package before implementing it.

## Upload-test data and external benchmark research

`data/upload_tests/` now contains 15 XML files and 5 XLSX workbooks: unchanged real aliases, official GAEB examples, clean/priced/error fixtures and a 2,000-item load case. Start with [the upload-test guide](docs/upload_test_data.md). The manual-mapping workbook needs LV/header3/A–H mapping.

[Risk-benchmark research](docs/risk_benchmarks.md) describes the adjacent CUAD/ContractNLI labelled samples under `data/external/risk_benchmarks/`. No exact open German BoQ risk-severity benchmark was verified. Original data and the 91-item ground-truth selection are unchanged.
