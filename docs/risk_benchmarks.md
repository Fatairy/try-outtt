# Public risk-assessment benchmarks: fit for Challenge A

Checked on 21 November 2026. The search covered construction contract-risk research, public BoQ/GAEB data, and original legal-dataset releases. **No openly downloadable, expert-labelled German GAEB/BoQ benchmark matching the app's 24 checks and high/medium/low risk assessments was verified.** This is a search result, not a claim that no such data exists.

There are useful adjacent datasets with genuine labels. They should evaluate particular language/evidence capabilities separately from the primary reviewed subset of the supplied BoQs.

## Verified candidates

| Dataset | Original labels | Access and fit |
| --- | --- | --- |
| CUAD v1 | Lawyer-supervised clause types and answer spans | Public CC BY 4.0 release; useful for finding important clauses and literal evidence. It does not label whether each clause is risky, severity, BoQ arithmetic or change-order potential. |
| ContractNLI | Entailment / Contradiction / NotMentioned plus evidence spans | Public CC BY 4.0 release; useful for contract-context reasoning and evidence checking. It is English NDA material, not contradictory BoQ items or construction risk severity. |
| Dikmen et al., 2025 construction risk/responsibility corpus | Manually labelled sentence type and responsible party | Closest domain fit found, but publisher says data is available on request; no public labelled download verified. |
| Safety Risk Library v1 | Expert-reviewed safety scenarios linked to mitigation treatments | Public CC BY 4.0 dataset metadata verified. Construction-specific, but health/safety knowledge rather than contractual/financial BoQ risk judgments. |

### CUAD

[The original publisher](https://www.atticusprojectai.org/cuad/) describes 510 commercial contracts, more than 13,000 labels and 41 clause types. The [official repository](https://github.com/The-Atticus-Project/cuad) provides the release archive. Its official split contains 408 training contracts and 102 test contracts. The canonical JSON has full contract context, questions, answer offsets and absence flags.

Downloaded samples retain two complete training contracts and two complete official-test contracts, with 82 questions per sample. Training membership was checked against the publisher's training file; the canonical full-contract records preserve the original labels. Test records come directly from `test.json`. All selected answer offsets resolve to the published text. Attribution and source hashes are retained. The CC BY statement is the publisher's; underlying contract rights were not independently reassessed.

### ContractNLI

[The Stanford/Hitachi project page](https://stanfordnlp.github.io/contract-nli/) and [paper](https://aclanthology.org/2021.findings-emnlp.164/) document 607 NDAs with 17 fixed hypotheses. The downloaded archive has 423 training, 61 development and 123 test documents. Each judgment has a three-way choice; supporting evidence is indexed into the original document spans.

Two complete training documents and two official-development documents are retained, with 34 judgments per sample. Document text, hypothesis definitions, labels and evidence indices are unchanged. Span bounds and evidence references were verified. The original archive's LICENSE and TERMS are included. These examples evaluate reasoning against specific hypotheses, not a general numeric risk score.

### Closest construction-contract research

[Dikmen, Eken, Erol and Birgonul, 2025](https://www.sciencedirect.com/science/article/pii/S0166361525000168), DOI `10.1016/j.compind.2025.104251`, reports 2,268 training sentences from FIDIC books and 1,217 test sentences from a real construction contract. Labels distinguish heading, definition, obligation, risk and right, with contractor/employer/shared responsibilities. The publication's data-availability statement says **data will be made available on request**. This corpus is not included here, and no contact request was sent. Even if obtained, it would require a separate taxonomy and language adaptation before comparison with German BoQs.

### Construction Safety Risk Library

[The original dataset](https://data.mendeley.com/datasets/bmhzshjt9m/1), DOI `10.17632/bmhzshjt9m.1`, and [its data paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10294101/) describe construction safety scenarios, six scenario attributes and mitigation treatments. Experts, industry workshops and pilot projects informed the library. Its metadata lists CC BY 4.0. It could support safety-risk retrieval or mitigation evaluation, but it has no equivalent of the app's contractual/price checks. Only metadata was verified; data files were not cached. Do not count it as a downloaded risk-scoring benchmark.

## Downloaded integration/evaluation samples

| Local file under `data/external/risk_benchmarks/` | Purpose |
| --- | --- |
| `samples/cuad_train_2_contracts.json` | Two original training contracts, 82 clause questions; prompt/adapter smoke tests. |
| `samples/cuad_test_2_contracts.json` | Two original test contracts, 82 questions; small evaluation smoke test only. |
| `samples/contractnli_train_2_documents.json` | Two original training NDAs, 34 judgments; prompt/adapter smoke tests. |
| `samples/contractnli_dev_2_documents.json` | Two original development NDAs, 34 judgments; small evaluation smoke test only. |
| `sample_manifest.json` | Original archive URL/member, source split, selected IDs, hashes and verification results. |
| `dataset_catalogue.json` | Candidate tasks, licensing, relevance and access status. |
| `CONTRACTNLI_LICENSE`, `CONTRACTNLI_TERMS` | Original release notices; CUAD attribution is in the accompanying README. |

Selection is the first two records in each source split, not a random or representative benchmark. Training and evaluation sample documents are disjoint. No model was run, and no accuracy was measured. The full original archives remain research cache; only the small selected files are intended for installation. If an evaluation sample is used to develop prompts, it ceases to be held out for that purpose.

These are JSON language-task datasets. They are not files accepted by the current GAEB/Excel upload endpoint. Use a separate text-model evaluation adapter after that capability exists. Packaging contract text into XML would not make its labels into valid BoQ risk labels.

## Practical evaluation workflow

1. Continue using the real-data BoQ subset as the main benchmark once its labels are reviewed. Leave `data/ground_truth.json` and the 91-item subset untouched by these downloads.
2. For CUAD, ask the language component to return clause evidence for the original question and score extracted spans with the publisher's task/metrics. Keep category presence separate from whether a clause is defective.
3. For ContractNLI, predict the original three-way labels and evidence spans. Report classification and evidence scores separately. Do not rename its `Contradiction` class as app check L02: the task is hypothesis-versus-contract entailment.
4. Keep official contract-level splits. Use training examples for adaptation; use development for threshold selection. A small smoke sample establishes adapter correctness, not performance on the full benchmark. Report full held-out results only after running the complete appropriate split.
5. Keep all results labelled by language, domain, task and label taxonomy. English legal-task results do not establish German BoQ risk accuracy, calibrated severity, financial impact, or coverage of R01–R10/L01–L06/N01–N08.

## Screened-out substitutes

- A [FIDIC thesis-style GitHub implementation](https://github.com/harishsatyala/FIDIC-Thesis-Contract-Risk-Analyzer) explicitly says its labels were automatically generated and its original construction-contract dataset is not included. It is not the research authors' reviewed gold corpus.
- A [court-derived contract-risk project](https://github.com/ye-sylvette-sun/contract-risk/blob/main/docs/DATASET.md) uses litigation/construed-clause status as its binary target and treats other clauses as negative. Some taxonomy choices involve a model. That proxy is not “all unlitigated clauses are safe”; licensing and independent expert validation were not established here, so it was not bundled as trusted gold.
- Generated synthetic risk labels, general risk lists and unlabeled tender downloads do not supply independent ground truth. No inferred R/L/N mapping has been added to the publisher labels in the downloaded samples.
