# Challenge A: Requirements and approach for the BoQ analysis assistant

## Starting point

The judges see a demo with an upload function and a risk report, plus a pitch from an estimator's point of view. The challenge explicitly names error detection as the first priority. That sets the weighting: Milestones 1 to 3 must work completely and reliably, Milestone 4 is optional, and a simple version of Milestone 5 is enough.

Two terms are kept from the German original: an LV (Leistungsverzeichnis) is a bill of quantities (BoQ), and a Nachtrag is a change order, meaning a claim for additional payment.

Two operating modes need to be distinguished because they allow different checks:

* Unpriced BoQ from the client (e.g. GAEB X83): the tool checks texts, quantities, units, completeness and contract risks.

* Priced BoQ, meaning the contractor's own estimate (e.g. GAEB X84): in addition, arithmetic checks, price outliers, ABC analysis and what-if scenarios.

The challenge description says nothing about duration, team size or judging criteria. These points are listed as open questions in the last section.

## Approach

Seven basic decisions shape the implementation. Each one comes with its reason, so it does not have to be renegotiated within the team or with Claude Code.

1. Rules before language model. Arithmetic errors, missing quantities, units, duplicate item numbers and deviating totals are checked by program code. Reason: these checks have a clear yes-or-no answer, run in seconds and return the same result on every run. A language model can miscalculate, code cannot.

2. Language model only for judging text. Unclear wording, contradictions, missing work items and change-order potential cannot be captured in fixed rules. This is where the model is the right tool.

3. No finding without evidence. Every finding names the item number, the literal text passage, the check, the reasoning and the recommended action. Reason: an estimator only accepts what he can verify himself within seconds. A finding without a source creates checking effort instead of saving it.

4. Formats in the order GAEB DA XML, Excel, PDF. Reason: the challenge prefers GAEB. XML is already structured and can be read in within a few hours. PDF is the format with the highest effort and the highest error rate on import.

5. Own demo BoQ with built-in errors. Reason: type and quality of the data provided are unknown in advance. A BoQ with documented errors makes the hit rate measurable and the demo repeatable.

6. End-to-end slice first. After the first third of the time, the chain upload, finding, report runs once completely, even if narrow. Reason: every further feature is then added to a working state. The risk of ending up without a presentable application disappears.

7. The result is a work list, not a chat. Findings are sorted by financial weight and lead to a list of bidder questions and a risk report. Reason: the required result format is a risk report. During the bidding phase, bidder questions, notices of concern and risk markups are the actions that follow from checking a BoQ.

## Functional requirements

The requirements follow the five milestones of the challenge. Must requirements form the scope without which the demo does not hold up.

### Milestone 1: Import and structure

| No. | Requirement | Rank |
| :---- | :---- | :---- |
| F1.1 | Upload of GAEB DA XML (exchange phases X81, X83, X84, X86) | Must |
| F1.2 | Upload of Excel with automatic column detection and manual correction of the mapping | Must |
| F1.3 | Upload of PDF with a text layer; structuring by the language model; result marked as uncertain | Should |
| F1.4 | Older GAEB formats (GAEB 90, GAEB 2000\) | Could |
| F1.5 | One data model for all formats: hierarchy of lot, title, subtitle; per item the item number, short text, long text, quantity, unit, unit price, total price, item type | Must |
| F1.6 | Preliminary remarks and note texts are read in and assigned to their titles | Must |
| F1.7 | Import log: number of titles and items, BoQ total, passages that could not be read | Must |
| F1.8 | BoQ view as tree and table with search and filter | Must |

### Milestone 2: Error detection and plausibility

| No. | Requirement | Rank |
| :---- | :---- | :---- |
| F2.1 | Formal checks by rule set as listed in the check catalogue; result within a few seconds | Must |
| F2.2 | Content checks by language model as listed in the check catalogue; progress display during analysis | Must |
| F2.3 | List of findings with filters for category, severity, title and source | Must |
| F2.4 | Jump from a finding to the item with the text passage highlighted | Must |
| F2.5 | Confirm, reject or comment on a finding; rejected findings do not appear in the report | Should |

### Milestone 3: Risk scoring and change-order detection

| No. | Requirement | Rank |
| :---- | :---- | :---- |
| F3.1 | Risk score per item (0 to 100\) from the severity of its findings and the item's share of value | Must |
| F3.2 | Aggregation per title and for the whole BoQ | Must |
| F3.3 | Change-order potential per item, classified as quantity deviation, changed work or additional work (§ 2 paras. 3, 5, 6 VOB/B) | Must |
| F3.4 | Risk report with summary, the ten most important findings and a list per title; export as PDF and Excel | Must |
| F3.5 | List of bidder questions: questions to the client worded from confirmed findings, each with its item number | Should |
| F3.6 | ABC analysis of items by share of value for a priced BoQ | Should |

### Milestone 4: Historical project data

| No. | Requirement | Rank |
| :---- | :---- | :---- |
| F4.1 | Import of a price reference (text, unit, unit price, project, year) | Could |
| F4.2 | Price range per item from similar reference items: median, minimum, maximum, number of comparison values | Could |
| F4.3 | Flagging of unit prices outside the range | Could |

### Milestone 5: What-if analyses

| No. | Requirement | Rank |
| :---- | :---- | :---- |
| F5.1 | Assignment of items to cost drivers (steel, concrete, asphalt, diesel, labour) | Should |
| F5.2 | Price scenario: change of one cost driver in percent, effect on the bid total | Should |
| F5.3 | Quantity scenario: change of an item quantity, effect on the total, notice from 10 % deviation (§ 2 para. 3 VOB/B) | Should |
| F5.4 | Switch alternative and contingency items on and off | Could |

Milestone 5 requires prices. For an unpriced BoQ, the scenario calculates with reference prices from Milestone 4 or with unit prices entered by hand.

## Check catalogue

The check catalogue is the technical core of the application and holds 24 checks in three groups. Each check has a fixed ID so that findings, tests and the report can refer to it.

### Formal checks by rule set

| No. | Check |
| :---- | :---- |
| R01 | Quantity is missing, zero or negative |
| R02 | Unit is missing or unknown; inconsistent spellings (m2, m², qm) |
| R03 | Item number assigned twice, or a gap in the numbering |
| R04 | Total price differs from quantity times unit price; title total differs from the sum of its items |
| R05 | Long text is missing or conspicuously short |
| R06 | Unit does not fit the work (e.g. concrete in m², reinforcing steel in m³) |
| R07 | Duplicate: nearly identical text in several items with a different unit or quantity |
| R08 | Quantity outlier compared with similar items in the same BoQ (factor 10 or more) |
| R09 | Unit price is zero, negative or an outlier compared with similar items |
| R10 | Lump sum (quantity 1\) for an item with a high share of value |

### Content checks by language model

| No. | Check |
| :---- | :---- |
| L01 | Undefined scope: wording such as “nach Erfordernis” (as required), “nach Angabe der Bauleitung” (as instructed by site management), “soweit erforderlich” (where necessary) |
| L02 | Contradiction between short text and long text, between item and preliminary remark, or between related items (e.g. differing concrete grade) |
| L03 | Typing error in technically decisive data: standards, grades, dimensions, nominal diameters |
| L04 | Missing information needed for pricing: soil zone (Homogenbereich), haul distance, layer thickness, exposure class, disposal route |
| L05 | Missing item in a chain of work: excavation without removal, concrete without formwork or reinforcement, excavation pit without shoring or dewatering |
| L06 | Quantities do not match across items: excavation against backfill and removal, formwork area against concrete volume, areas of base, binder and surface course |

### Risk and change-order potential

| No. | Check |
| :---- | :---- |
| N01 | Risk shifted to the contractor: “einschließlich aller Nebenarbeiten” (including all ancillary work), “ohne besondere Vergütung” (without separate payment), “ist einzukalkulieren” (to be included in the price) |
| N02 | Special service under VOB/C (section 4.2 of the respective ATV) without an item of its own |
| N03 | Ground and disposal risk: no reference to a ground investigation report, disposal without material class or classification value |
| N04 | Quantity risk: item with a high share of value and a visibly estimated quantity |
| N05 | Schedule risk in the preliminary remarks: contractual penalty, interim deadlines, work under live traffic, winter construction |
| N06 | Interface to other trades or to work provided by the client is not delimited |
| N07 | Specified brand without the addition “oder gleichwertig” (or equivalent) |
| N08 | High share of contingency and alternative items in the BoQ total |

### Structure of a finding

Every finding has the same fields, whether it comes from a rule or from the language model:

* ID of the check and source (rule or language model)

* Category: error, risk or change-order potential

* Severity: high, medium, low

* Item numbers affected

* Literal quote of the text passage

* Reasoning in one or two sentences

* Financial weight: the item's share of value, where prices are available

* Action: bidder question, notice of concern, risk markup, change-order note or no action needed

* Confidence of the assessment for findings from the language model

The chains of work for L05 and the keyword lists for R06 and N01 are kept as configuration files per trade. They can be extended without changing the program as soon as the trades of the sample BoQs are known. The keyword lists stay in German because the BoQs are in German.

## Architecture and technology

The application is a web app with a processing chain of six steps. After step 2 all formats end up in the same data model, so checks and user interface are built only once.

1. Upload and format detection

2. Import per format and conversion into the common data model

3. Rule check (immediately, without language model)

4. Check by the language model (title by title, in parallel, with a cache)

5. Scoring: risk score, share of value, aggregation

6. Output: list of findings, risk report, bidder questions, scenarios

### Building blocks

| Building block | Proposal | Reason |
| :---- | :---- | :---- |
| Backend | Python with FastAPI | Mature libraries for XML, Excel and PDF in one language |
| Import | lxml for GAEB, openpyxl for Excel, pdfplumber for PDF | GAEB DA XML is regular XML and needs no special library |
| Data storage | SQLite | No installation, one file, sufficient for a prototype |
| User interface | React with TypeScript | Large tables with filters and a jump to the text passage are standard there |
| Language model | One encapsulated module with JSON output following a fixed schema | Provider and model stay exchangeable; invalid answers are rejected instead of displayed |
| Export | PDF from an HTML template, Excel via openpyxl | The report uses the same data as the user interface |

### Data model

Six tables are enough: project, BoQ node (lot, title, subtitle), item, finding, price reference and scenario. The item also holds the reference to its location in the source file, so every finding can be traced back.

### Use of the language model

* Processing title by title: one call contains the items of one title and the related preliminary remarks. Reason: contradictions and missing work items only show in context; one call per item would not detect them.

* Several titles run at the same time. Reason: with several thousand items, sequential processing would be too slow for a live presentation.

* Answers are cached by the content of the title and the state of the check instruction. A second run of the same BoQ works without a network.

* Every quote in a model answer is checked against the original text. If the passage is not found literally, the finding is discarded.

* The model is not allowed to calculate. Totals, shares and scenarios are computed by program code only.

### GAEB

GAEB DA XML exists in several versions with different namespaces. The parser therefore works independently of the namespace. The decisive elements (among others BoQCtgy for hierarchy levels, Item for items, Qty, QU, UP and IT for quantity, unit, unit price and total amount) are to be verified against the sample files and the published schema before further fields are read.

## Non-functional requirements

These requirements decide whether the application runs through in front of an audience and whether an estimator trusts it.

| Topic | Requirement |
| :---- | :---- |
| Runtime | BoQ with 2,000 items: rule findings in under 5 seconds, full analysis in under 3 minutes |
| Repeatability | The same BoQ leads to the same findings; a second run comes from the cache |
| Traceability | Every finding leads by one click to the item and the quoted text passage |
| Robustness | A faulty file leads to an understandable message; partial results stay visible |
| Usability | German user interface, German number format; from upload to report in at most three steps |
| Data protection | No BoQ content in logs or in the repository; keys only via environment file; project and upload can be deleted |
| Data leaving the system | The user interface states which content is transmitted to a language model |
| Start-up | Start with one command; instructions in the repository |
| Tests | Automated tests for the parser and every rule; evaluation of the hit rate against the demo BoQ |

The requirement on data leaving the system follows from the note in the challenge that the data is provided under NDA and with technical protection measures.

## Test data and acceptance

Development is based on an own demo BoQ with known errors. It exists in three formats so that every import path can be tested.

* Demo BoQ with around 150 items from a trade with clear chains of work, such as earthworks and sewer construction or structural work

* The same BoQ as GAEB DA XML, as Excel and as PDF

* 25 built-in errors across the check catalogue, documented in a solution file with item number and check ID

* A load BoQ with at least 2,000 items for measuring runtime

The solution file allows three measures: errors found, errors missed and findings reported wrongly. These figures are printed after every work package and named in the pitch.

### Acceptance criteria

* All three formats of the demo BoQ are imported; number of items and BoQ total match

* At least 20 of the 25 built-in errors are found

* Among findings of severity “high”, at most one in five is unjustified

* Every finding shows item number, quote, reasoning and action

* The risk report can be exported as PDF and Excel

* A price scenario changes the bid total in a traceable way

* The load BoQ meets the runtime targets

* The presentation runs without a network connection from the cache

## Briefing for Claude Code

Claude Code needs four things: a goal with an order of priority, fixed rules, verifiable acceptance criteria and test data it can measure itself against. If one of them is missing, the result is code that looks good but fails on real files.

### How to use it

1. Save the following text as the file CLAUDE.md in the project folder. Claude Code reads this file at the start of every session, so the instructions do not have to be repeated.

2. Save the check catalogue and the requirements from this document as files in the folder docs, and the sample BoQs and the solution file in the folder data.

3. Assign one work package per session and ask for a plan first. Reason: a plan can be corrected in two minutes, finished code in the wrong direction costs an hour.

4. Accept a completion message only if tests and an own trial run of the application are documented.

### Text for CLAUDE.md

\# BoQ analysis assistant (Construction Hackathon, Challenge A)  
   
\#\# Goal  
Web app that imports German bills of quantities (Leistungsverzeichnis,  
LV), checks them for errors, risks and change-order potential (Nachtrag)  
and outputs a risk report. The user is an estimator (Kalkulator) in a  
construction company preparing a bid.  
Benchmark: at the end the application runs without errors in front of  
an audience.  
   
\#\# Documents  
\- docs/requirements.md      requirements F1.1 to F5.4  
\- docs/check\_catalogue.md   checks R01-R10, L01-L06, N01-N08  
\- data/demo\_lv.\*            demo BoQ as GAEB XML, Excel, PDF  
\- data/ground\_truth.json    built-in errors with item number and check ID  
\- data/load\_lv.xml          BoQ with 2,000+ items for runtime measurement  
   
\#\# Order of work (binding)  
1\. End-to-end slice: upload GAEB XML \-\> data model \-\> rules R01-R04  
   \-\> list of findings in the browser  
2\. Rules R01-R10 complete, with tests against the demo BoQ  
3\. Excel import with column mapping  
4\. Checks L01-L06 and N01-N08 by language model: title by title,  
   in parallel, with cache  
5\. Risk score, aggregation, risk report (PDF, Excel), bidder questions  
6\. What-if scenarios  
7\. PDF import, price reference  
No step starts before the previous one runs and is tested.  
   
\#\# Technology  
\- Backend: Python, FastAPI, SQLite, lxml, openpyxl, pdfplumber, Pydantic  
\- Frontend: React, TypeScript, Vite  
\- Start with one command (make dev), instructions in README.md  
\- Keys only via .env, never in code or in the repository  
   
\#\# Fixed rules  
\- No hard-coded sample findings and no placeholder data in the user  
  interface. Only what comes from the uploaded file is displayed.  
\- Calculation happens in code only. The language model delivers no  
  totals, shares or prices.  
\- Answers of the language model are JSON following a Pydantic schema.  
  Invalid answer: one retry, then discard and log.  
\- Every finding from the language model contains a literal quote. If the  
  quote cannot be found in the original text, the finding is discarded.  
\- Every rule is its own function with an ID, entered in a registry, with  
  one test for a hit and one for a non-hit.  
\- GAEB parser independent of the namespace. Verify element names against  
  the files in data/, do not assume them from memory.  
\- Faulty files lead to an understandable message, not to a crash.  
  Partial results stay visible.  
\- No BoQ content in logs. Cache and uploads are listed in .gitignore.  
\- User interface and report in German, numbers in the format 1.234,56,  
  amounts in euros. The BoQ texts are German; prompts must handle that.  
\- German terms used in the UI: Ordnungszahl (OZ, item number), Kurztext  
  (short text), Langtext (long text), Einheitspreis (EP, unit price),  
  Gesamtpreis (GP, total price), Los (lot), Titel (title), Vorbemerkung  
  (preliminary remark), Bedarfsposition (contingency item),  
  Wahlposition (alternative item).  
\- If something is unclear on the construction side, ask instead of  
  assuming.  
   
\#\# Finding schema  
check\_id, source (rule\|model), category (error\|risk\|change\_order),  
severity (high\|medium\|low), item\_numbers, quote, reasoning, value\_share,  
action (bidder\_question\|notice\_of\_concern\|risk\_markup\|change\_order\_note\|  
none), confidence  
   
\#\# Way of working  
\- Present a short plan before every work package and wait for approval.  
\- After every work package: run the tests, start the application, play  
  through the flow from upload to list of findings yourself, then commit.  
\- Done means: tests green and application checked in a trial run.  
\- After every package print the hit rate against ground\_truth.json:  
  found, missed, reported wrongly.  
\- Build nothing that is not in docs/requirements.md.  
   
\#\# Acceptance  
\- At least 20 of 25 errors from ground\_truth.json found  
\- Load BoQ: rule findings under 5 seconds, full analysis under 3 minutes  
\- Second run of the same BoQ completely from the cache  
\- Risk report exportable as PDF and Excel

### Why these instructions

| Instruction | Reason |
| :---- | :---- |
| Binding order of work | Without an order of priority an agent works in breadth. Then seven features are half finished and none can be presented. |
| Ban on placeholder data | Under time pressure, user interfaces with sample values appear that look like results. In a presentation with an unknown file this becomes visible. |
| Solution file with hit rate | The agent can only check its work against a measurable target. “Detect errors” is not measurable, “20 of 25” is. |
| Quote check | It is the only automatic control against invented findings from the language model. |
| Verify element names against files | GAEB files differ by version and by the software that produced them. Assumptions from memory lead to parsers that find nothing in the real file. |
| Trial run before completion message | Green tests prove individual functions, not the flow in the browser. |

## Order of work during the hackathon

Time is given in shares because the duration of the event is not known. The last 15 % are reserved for presentation and pitch and are not used for new features.

| Share of time | Work | Result at the end of the phase |
| :---- | :---- | :---- |
| 0 to 10 % | Review the data provided, clarify the operating mode, set up project and CLAUDE.md | Sample BoQs are in the project, formats and trades are known |
| 10 to 30 % | End-to-end slice with GAEB XML and four rules | An upload leads to a list of findings in the browser |
| 30 to 55 % | All rules, Excel import, checks by language model | Error detection complete, hit rate measured |
| 55 to 75 % | Risk score, change-order potential, risk report, bidder questions | Milestones 1 to 3 completed |
| 75 to 85 % | Price and quantity scenario; price reference only if data is available | Milestone 5 in a simple form |
| 85 to 100 % | Feature freeze, trial runs, filling the cache, recording of the presentation, pitch | Presentation played through three times without errors |

The feature freeze has a practical reason: changes shortly before the presentation can no longer be tested completely. An error in this phase also endangers the parts that already work.

### Preparation before the event

As far as the rules allow, four things are prepared in advance: demo BoQ with solution file, check catalogue as a file, empty project with CLAUDE.md and a tested access to the language model. The event then starts with the subject-matter work and not with setup.

## Demo and pitch

The pitch answers the question asked in the challenge: how does the prototype change the bidding process from an estimator's point of view? The presentation therefore follows a workflow and not the list of features.

1. Initial situation: a BoQ with several thousand items arrives, the bid deadline is running.

2. Upload: after a few seconds the import log and the formal findings are available.

3. Three findings in detail, one per category: a quantity outlier with its amount as an error, a shift of risk in a preliminary remark as a risk, a missing disposal item as change-order potential.

4. Result: list of bidder questions and risk report as an export.

5. Scenario: steel price plus 15 %, effect on the bid total.

6. Measured values: hit rate on the demo BoQ, runtime on the load BoQ, share of unjustified findings.

Three points belong in the pitch because a jury with construction expertise will ask about them:

* The application delivers hints, the estimator makes the decision. Every finding can be rejected.

* The hit rate is measured, not estimated. The measurement is based on the demo BoQ with documented errors.

* It is disclosed which data leaves the company. For tender documents this is a precondition for use in a company.

As a fallback, a recording of the presentation and a filled cache are ready. The presentation then depends neither on the network nor on the response time of the language model.

## To clarify before the start

Six questions are open in the challenge description. The answers change scope or technology and should be available before the first line of code.

| Question | Effect |
| :---- | :---- |
| How long does the event last, how large is the team? | Decides whether Milestone 4 and the PDF import stay in scope |
| By which criteria does the jury judge? | Decides the weight of technology, subject matter and pitch |
| May the BoQ texts provided be transmitted to an external language model? | If not, a locally operated model or an upstream anonymisation step is needed |
| Are the sample BoQs priced or unpriced? | Decides whether arithmetic check, ABC analysis and scenarios can be shown on real data |
| Which trades do the sample BoQs come from? | Decides which chains of work and keyword lists have to be prepared |
| Is preparation before the event allowed, and which model access is provided? | Decides whether demo BoQ and project skeleton may be created in advance |

The question on data transmission has the greatest consequences. According to the description the data is under NDA, and the entire content check depends on the language model.

\# BoQ analysis assistant (Construction Hackathon, Challenge A)  
   
\#\# Goal  
Web app that imports German bills of quantities (Leistungsverzeichnis,  
LV), checks them for errors, risks and change-order potential (Nachtrag)  
and outputs a risk report. The user is an estimator (Kalkulator) in a  
construction company preparing a bid.  
Benchmark: at the end the application runs without errors in front of  
an audience.  
   
\#\# Documents  
\- docs/requirements.md      requirements F1.1 to F5.4  
\- docs/check\_catalogue.md   checks R01-R10, L01-L06, N01-N08  
\- data/demo\_lv.\*            demo BoQ as GAEB XML, Excel, PDF  
\- data/ground\_truth.json    built-in errors with item number and check ID  
\- data/load\_lv.xml          BoQ with 2,000+ items for runtime measurement  
   
\#\# Order of work (binding)  
1\. End-to-end slice: upload GAEB XML \-\> data model \-\> rules R01-R04  
   \-\> list of findings in the browser  
2\. Rules R01-R10 complete, with tests against the demo BoQ  
3\. Excel import with column mapping  
4\. Checks L01-L06 and N01-N08 by language model: title by title,  
   in parallel, with cache  
5\. Risk score, aggregation, risk report (PDF, Excel), bidder questions  
6\. What-if scenarios  
7\. PDF import, price reference  
No step starts before the previous one runs and is tested.  
   
\#\# Technology  
\- Backend: Python, FastAPI, SQLite, lxml, openpyxl, pdfplumber, Pydantic  
\- Frontend: React, TypeScript, Vite  
\- Start with one command (make dev), instructions in README.md  
\- Keys only via .env, never in code or in the repository  
   
\#\# Fixed rules  
\- No hard-coded sample findings and no placeholder data in the user  
  interface. Only what comes from the uploaded file is displayed.  
\- Calculation happens in code only. The language model delivers no  
  totals, shares or prices.  
\- Answers of the language model are JSON following a Pydantic schema.  
  Invalid answer: one retry, then discard and log.  
\- Every finding from the language model contains a literal quote. If the  
  quote cannot be found in the original text, the finding is discarded.  
\- Every rule is its own function with an ID, entered in a registry, with  
  one test for a hit and one for a non-hit.  
\- GAEB parser independent of the namespace. Verify element names against  
  the files in data/, do not assume them from memory.  
\- Faulty files lead to an understandable message, not to a crash.  
  Partial results stay visible.  
\- No BoQ content in logs. Cache and uploads are listed in .gitignore.  
\- User interface and report in German, numbers in the format 1.234,56,  
  amounts in euros. The BoQ texts are German; prompts must handle that.  
\- German terms used in the UI: Ordnungszahl (OZ, item number), Kurztext  
  (short text), Langtext (long text), Einheitspreis (EP, unit price),  
  Gesamtpreis (GP, total price), Los (lot), Titel (title), Vorbemerkung  
  (preliminary remark), Bedarfsposition (contingency item),  
  Wahlposition (alternative item).  
\- If something is unclear on the construction side, ask instead of  
  assuming.  
   
\#\# Finding schema  
check\_id, source (rule\|model), category (error\|risk\|change\_order),  
severity (high\|medium\|low), item\_numbers, quote, reasoning, value\_share,  
action (bidder\_question\|notice\_of\_concern\|risk\_markup\|change\_order\_note\|  
none), confidence  
   
\#\# Way of working  
\- Present a short plan before every work package and wait for approval.  
\- After every work package: run the tests, start the application, play  
  through the flow from upload to list of findings yourself, then commit.  
\- Done means: tests green and application checked in a trial run.  
\- After every package print the hit rate against ground\_truth.json:  
  found, missed, reported wrongly.  
\- Build nothing that is not in docs/requirements.md.  
   
\#\# Acceptance  
\- At least 20 of 25 errors from ground\_truth.json found  
\- Load BoQ: rule findings under 5 seconds, full analysis under 3 minutes  
\- Second run of the same BoQ completely from the cache  
\- Risk report exportable as PDF and Excel

