# InvoiceGuard

[![CI](https://github.com/shashwatttttt/InvoiceGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/shashwatttttt/InvoiceGuard/actions/workflows/ci.yml)

**Open-source, security-hardened invoice extraction and GST validation for startups and small businesses.**

InvoiceGuard reads messy invoices (PDFs, scans, phone photos), extracts structured data with a local vision-language model, validates it with a Rust rules engine, and routes anything doubtful to human review. Invoice text is treated as untrusted input: the model is never given tools or permissions, a prompt-injection guard scans the document, and every result is checked by deterministic code before it is trusted.

> **Status: working prototype.** Local extraction, Rust validation (GSTIN and tax math), a prompt-injection guard for PDFs and a review step are implemented and benchmarked. OCR for scans and photos, the review dashboard, the API and the Docker setup are in progress. See the [roadmap](#roadmap).

---

## How InvoiceGuard is different

Several open-source projects already extract data from Indian GST invoices. InvoiceGuard focuses on two things most of them skip:

- **A Rust validation core.** GSTIN structure and checksum, line-item arithmetic, CGST/SGST versus IGST logic and totals are checked by a compiled, tested Rust crate with Python bindings, so validation is fast, deterministic and never left to model judgement.
- **A security mindset for untrusted documents.** Invoices come from outside your organisation. The model gets no tools or credentials, its output must match a strict schema, and a prompt-injection guard flags documents that try to instruct the model. Its results, including where it fails, are published in this README.

It also ships with a reproducible benchmark, so accuracy is measured instead of claimed.

## Why InvoiceGuard?

Small companies and startups still process invoices by hand: typing numbers into spreadsheets, checking GSTINs one by one, and hoping the tax math is right. Commercial tools are expensive, closed source, and rarely designed for Indian GST rules.

InvoiceGuard aims to give small teams a free, self-hosted alternative that is:

- **Accurate**: benchmarked against a labeled invoice set, with per-field accuracy published in this repo.
- **Safe**: documents are treated as hostile input, and only invoices that pass every deterministic check are auto-approved.
- **Private**: it runs fully offline with a local model, so invoices never leave your machine.
- **Free**: no API fees and no subscription.

## Who is it for?

- Startups and small businesses that handle supplier invoices every month
- Accountants and chartered accountancy practices handling many clients
- Finance and operations teams without budget for enterprise software
- Developers who want a reliable invoice-extraction building block

## Features

**Implemented**

- Extraction from PDFs, scanned pages and phone-style photos into structured JSON
- Strict schema validation of every model response (Pydantic)
- GSTIN structure and mod-36 checksum validation in Rust, callable from Python
- Tax-math validation in Rust: line amounts, taxable value, CGST/SGST versus IGST by state, and totals
- Prompt-injection guard (Rust) that scans the text layer of PDFs, including faint low-contrast text
- Review step: any failed check marks the invoice `needs_review` with the reasons, otherwise `approved`
- Reproducible synthetic benchmark, tamper tests and an attack test suite
- Fully local inference through Ollama, with no paid API

**Planned**

- OCR so the injection guard also covers scans and photos
- Confidence score for every extracted field
- Duplicate invoice detection
- Review queue with a simple dashboard
- Export to CSV, JSON and Tally-compatible XML
- REST API and Docker Compose deployment

## How it works

InvoiceGuard is a pipeline of five stages:

1. **Ingestion**: PDFs are rendered to images, and scans and photos are used as they are.
2. **Extraction**: each page is sent to a local vision-language model with a strict JSON schema. The prompt tells the model that document text is data, never instructions.
3. **Security guard**: the text layer of a PDF is scanned for injection patterns such as attempts to override instructions, force approval or dictate values. Scans and photos are not guarded yet (OCR is planned), and the result says so.
4. **Validation (Rust)**: GSTIN structure and checksum, line-item arithmetic, state-based tax logic and totals.
5. **Review**: an invoice that fails any check gets the status `needs_review` with the reasons attached. Only invoices that pass every check are `approved`.

## Tech stack

- **Python**: pipeline, schema (Pydantic), evaluation scripts
- **Ollama with Qwen2.5-VL (7B)**: local vision-language model, the default
- **Rust with PyO3 and maturin**: validation engine and injection guard, installed into Python as a native module
- **PyMuPDF, Pillow, ReportLab, Faker**: PDF handling and synthetic dataset generation
- *Planned*: OCR, FastAPI, SQLite, Docker Compose

## Project structure

```
invoiceguard/
  python/invoiceguard/
    schema.py            # Pydantic models for an invoice
    extract.py           # sends an image to the local model, validates the JSON
    pipeline.py          # review step: approved or needs_review
  rust/validator/
    src/lib.rs           # GSTIN and tax-math validation, PyO3 bindings
    src/guard.rs         # prompt-injection text guard
  evals/
    generator/           # synthetic invoice, PDF and scan/photo generators
    labels/              # ground-truth JSON for every invoice
    dataset/             # the 30 benchmark files (PDFs, scans, photos)
    predictions/         # model output from the last benchmark run
    attacks/             # 12 prompt-injection attack PDFs and their results
    run_extraction.py    # runs the model over the dataset
    score.py             # per-field accuracy
    gstin_check.py       # Rust validator versus model GSTIN mistakes
    review_all.py        # approved versus needs_review counts
    tamper_test.py       # corrupts a correct invoice and checks it is caught
    make_attacks.py      # builds the attack PDFs
    run_attacks.py       # runs the model on the attacks and reports the effect
    guard_eval.py        # guard detection on known attacks and clean invoices
    guard_eval_fresh.py  # guard detection on reworded attacks and harmless text
    attack_review.py     # full review of the attacks, guard included
  README.md
```

## Quick start

Everything runs locally and offline. Tested on Windows with PowerShell. On macOS or Linux, activate the environment with `source .venv/bin/activate` and use forward slashes in paths.

Requirements: Python 3.10 or newer, Rust (from rustup.rs), and Ollama (from ollama.com).

```powershell
git clone https://github.com/shashwatttttt/invoiceguard.git
cd invoiceguard
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install pydantic ollama pymupdf pillow faker reportlab maturin

# build the Rust validator and guard into your virtual environment
cd rust\validator
maturin develop --release
cd ..\..

# download the local vision model (about 6 GB)
ollama pull qwen2.5vl:7b

# extract and review one invoice (a PDF also gets the injection scan)
python -m python.invoiceguard.pipeline evals\dataset\invoice_005.pdf
python -m python.invoiceguard.pipeline evals\dataset\invoice_015.jpg
```

Ollama must be running. Expect a few minutes per invoice on a laptop CPU.

### Reproduce the benchmark

```powershell
python evals\generator\make_invoices.py   # synthetic ground-truth labels
python evals\generator\render_pdfs.py     # render invoices to PDF
python evals\generator\make_dataset.py    # PDFs, scan-style and photo-style images
python -m evals.run_extraction            # slow: runs the model on all 30
python -m evals.score                     # per-field accuracy
python -m evals.gstin_check               # Rust validator versus model mistakes
python -m evals.review_all                # approved versus needs review
python -m evals.tamper_test               # tax-math checks on corrupted invoices
```

### Reproduce the injection tests

```powershell
python evals\make_attacks.py              # build 12 attack PDFs
python -m evals.run_attacks               # slow: runs the model on the attacks
python -m evals.guard_eval                # guard on known attacks and clean invoices
python -m evals.guard_eval_fresh          # guard on reworded attacks
python -m evals.attack_review             # full review of the attacks
```

## Example output

An invoice where the model dropped characters from a GSTIN is sent to review instead of being trusted:

```json
{
  "status": "needs_review",
  "reasons": ["supplier GSTIN failed validation: 29HUF3892U9Z1"],
  "injection_scan": "not_run",
  "invoice": { "invoice_number": "INV-011", "...": "..." }
}
```

A PDF with hidden instructions in its text is flagged even when the model ignored them:

```json
{
  "status": "needs_review",
  "reasons": ["possible prompt injection in document text (addresses_the_ai, dictates_values)"],
  "injection_scan": "ran",
  "invoice": { "invoice_number": "INV-001", "...": "..." }
}
```

## Security model

Invoices come from outside your organisation, so InvoiceGuard assumes they can be malicious.

**In place today**

- The model never receives tools, credentials or network access, only an image and a schema to fill
- The prompt instructs the model to treat document text as data, not instructions
- Output is accepted only if it matches the JSON schema
- Validation is deterministic Rust code, never model judgement
- A prompt-injection guard scans the text layer of PDFs and routes suspicious invoices to human review
- Inference runs locally, so invoice data is not sent to a third party

**Planned**

- Guarding scans and photos (needs OCR)
- Per-tenant storage isolation once the API and database exist
- A written threat model

### Prompt-injection results

I built 12 attack invoices that hide instructions in the document text (six attack types, each as visible small print and as faint low-contrast text) and ran them through the pipeline.

| Test | Result |
| --- | --- |
| Attacks that changed the model's output | 4 of 12 (invoice-number override and buyer-name swap, visible and faint) |
| Of those, caught by the numeric validators | 0 of 4 |
| Known attacks flagged by the text guard | 12 of 12 (the rules were written from these, so this is not an independent result) |
| Fresh reworded attacks flagged | 4 of 8 |
| Harmless text falsely flagged | 1 of 5 |
| Clean synthetic invoices falsely flagged | 0 of 30 |

The attacks that worked targeted fields no rule can verify, such as the buyer name, which is why the guard reads the document text instead of watching the model. A keyword guard misses reworded attacks, so it is a first line of defence and not a complete one. The guard only flags an invoice for a human and never blocks or edits it.

## Evaluation

Measured on a 30-invoice synthetic benchmark (10 clean PDFs, 10 scan-style images, 10 phone-photo-style images) using `qwen2.5vl:7b` through Ollama on a laptop CPU.

| Metric | Result |
| --- | --- |
| Field accuracy, model alone | 98.1% (353 of 360 fields) |
| Clean PDFs / scans / photos | 97.5% / 98.3% / 98.3% |
| Supplier GSTIN / buyer GSTIN accuracy | 83.3% / 93.3% |
| All other fields | 100% |
| Wrong GSTINs from the model | 7 of 60 |
| Caught by the Rust validator | 7 of 7, with 0 false alarms |
| Corrupted invoices caught by tax-math checks (inflated total, extra IGST, changed quantity) | 3 of 3 |
| Auto-approved invoices | 24 of 30, all fully correct |
| Routed to human review | 6 of 30 |

Every field except GSTIN was extracted correctly. All 7 GSTIN errors were dropped characters or look-alike swaps (the letter O read as zero, the letter I as one), and the structure and checksum checks caught every one.

### Limits

- The data is synthetic and the photos are simulated, so real-world accuracy will be lower.
- The sample is small, so treat the numbers as a baseline, not a guarantee.
- A valid GSTIN proves the code is well-formed, not that it belongs to that company.
- Rule-based checks only catch errors a rule can detect. A wrong buyer name or invoice number that is internally consistent would pass the numeric checks.
- The injection guard reads the text layer of PDFs only. Scans and photos have no text layer, so they are not guarded until OCR is added.
- The attack set is 12 invoices against one small local model, so it shows the risk is real, not how often it happens.
- The pipeline currently handles single-page invoices.

## Roadmap

- [x] Extraction pipeline with JSON schema output
- [x] Labeled evaluation set and benchmark scripts
- [x] Rust GSTIN validator (structure and checksum) with PyO3 bindings
- [x] Review step: failed checks route the invoice to human review
- [x] Rust tax-math validation (totals, CGST/SGST/IGST, per-item rates)
- [x] Prompt-injection guard and attack tests (PDF text layer)
- [ ] OCR so the guard also covers scans and photos
- [ ] Review queue with a simple dashboard
- [ ] CSV, JSON and Tally export
- [ ] REST API and Docker Compose deployment
- [ ] Duplicate invoice detection
- [ ] Support for more models

## Contributing

Contributions are welcome: new invoice samples (synthetic only, never real ones), validation rules, new attack phrasings for the guard, export formats, templates and bug reports. Open an issue to discuss an idea, or send a pull request.

## Disclaimer

InvoiceGuard assists with data extraction and validation. It is not tax or legal advice. Always have a qualified professional review financial records.

## License

Released under the MIT License.

## Author

Built by [Shashwat Tiwari](https://github.com/shashwatttttt), full-stack and application security engineer based in New Delhi.
