# Check catalogue

Source: `../Challenge_A_Requirements_EN_AR.pages`, section “Check catalogue”. All 24 check definitions and the finding structure are retained. Functional and non-functional requirements are in [requirements.md](requirements.md).

The check catalogue is the technical core of the application and holds 24 checks in three groups. Each check has a fixed ID so that findings, tests and the report can refer to it.

### Formal checks by rule set

| No. | Check |
| --- | --- |
| R01 | Quantity is missing, zero or negative |
| R02 | Unit is missing or unknown; inconsistent spellings (m2, m², qm) |
| R03 | Item number assigned twice, or a gap in the numbering |
| R04 | Total price differs from quantity times unit price; title total differs from the sum of its items |
| R05 | Long text is missing or conspicuously short |
| R06 | Unit does not fit the work (e.g. concrete in m², reinforcing steel in m³) |
| R07 | Duplicate: nearly identical text in several items with a different unit or quantity |
| R08 | Quantity outlier compared with similar items in the same BoQ (factor 10 or more) |
| R09 | Unit price is zero, negative or an outlier compared with similar items |
| R10 | Lump sum (quantity 1) for an item with a high share of value |

### Content checks by language model

| No. | Check |
| --- | --- |
| L01 | Undefined scope: wording such as “nach Erfordernis” (as required), “nach Angabe der Bauleitung” (as instructed by site management), “soweit erforderlich” (where necessary) |
| L02 | Contradiction between short text and long text, between item and preliminary remark, or between related items (e.g. differing concrete grade) |
| L03 | Typing error in technically decisive data: standards, grades, dimensions, nominal diameters |
| L04 | Missing information needed for pricing: soil zone (Homogenbereich), haul distance, layer thickness, exposure class, disposal route |
| L05 | Missing item in a chain of work: excavation without removal, concrete without formwork or reinforcement, excavation pit without shoring or dewatering |
| L06 | Quantities do not match across items: excavation against backfill and removal, formwork area against concrete volume, areas of base, binder and surface course |

### Risk and change-order potential

| No. | Check |
| --- | --- |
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

- ID of the check and source (rule or language model)

- Category: error, risk or change-order potential

- Severity: high, medium, low

- Item numbers affected

- Literal quote of the text passage

- Reasoning in one or two sentences

- Financial weight: the item's share of value, where prices are available

- Action: bidder question, notice of concern, risk markup, change-order note or no action needed

- Confidence of the assessment for findings from the language model

The chains of work for L05 and the keyword lists for R06 and N01 are kept as configuration files per trade. They can be extended without changing the program as soon as the trades of the sample BoQs are known. The keyword lists stay in German because the BoQs are in German.
