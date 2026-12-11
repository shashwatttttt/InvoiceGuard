# InvoiceGuard

**Open-source, security-hardened invoice extraction and GST validation for startups and small businesses.**

InvoiceGuard reads messy invoices (PDFs, scans, phone photos), extracts structured data with a local vision-language model, validates it with a Rust rules engine, and routes anything doubtful to human review. Invoice text is treated as untrusted input, so the model is never given tools or permissions, and every result is checked by deterministic code before it is trusted.

> **Status: working prototype.** Local extraction, Rust GSTIN validation and a review step are implemented and benchmarked. Tax-math checks, the prompt-injection guard, the API and the Docker setup are in progress. See the [roadmap](#roadmap).

---

## How InvoiceGuard is different

Several open-source projects already extract data from Indian GST invoices. InvoiceGuard focuses on two things most of them skip:

- **A Rust validation core.** GSTIN structure and checksum checks run in a compiled, tested Rust crate with Python bindings, so validation is fast, deterministic and never left to model judgement. Tax-math and duplicate checks are next.
- **A security mindset for untrusted documents.** Invoices come from outside your organisation. The model gets no tools or credentials, its output must match a strict schema, and a prompt-injection guard with published detection results is on the roadmap.

It also ships with a reproducible benchmark, so accuracy is measured instead of claimed.

## Why InvoiceGuard?

Small companies and startups still process invoices by hand: typing numbers into spreadsheets, checking GSTINs one by one, and hoping the tax math is right. Commercial tools are expensive, closed source, and rarely designed for Indian GST rules.

InvoiceGuard aims to give small teams a free, self-hosted alternative that is:

- **Accurate**: benchmarked against a labeled invoice set, with per-field accuracy published in this repo.
- **Safe**: documents are treated as hostile input, and only invoices that pass deterministic checks are auto-approved.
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
- Review step: invoices with an invalid GSTIN are marked `needs_review`, the rest `approved`
- Reproducible synthetic benchmark with labels, scoring and error analysis scripts
- Fully local inference through Ollama, with no paid API

**Planned**

- Tax-math validation in Rust (totals, CGST/SGST versus IGST, per-item rates)
- Prompt-injection detection with attack tests and published results
- Confidence score for every extracted field
- Duplicate invoice detection
- Review queue with a simple dashboard
- Export to CSV, JSON and Tally-compatible XML
- REST API and Docker Compose deployment

## How it works

InvoiceGuard is a pipeline of five stages:

1. **Ingestion**: PDFs are rendered to images, and scans and photos are used as they are.
2. **Extraction**: each page is sent to a local vision-language model with a strict JSON schema. The prompt tells the model that document text is data, never instructions.
3. **Security guard** *(planned)*: scans document text for injection attempts and flags them.
4. **Validation (Rust)**: checks GSTIN structure and checksum today. Tax math and duplicates are next.
5. **Review**: an invoice that fails any check gets the status `needs_review` with the reasons attached. Only invoices that pass every check are `approved`.

## Tech stack

- **Python**: pipeline, schema (Pydantic), evaluation scripts
- **Ollama with Qwen2.5-VL (7B)**: local vision-language model, the default
- **Rust with PyO3 and maturin**: validation engine, installed into Python as a native module
- **PyMuPDF, Pillow, ReportLab, Faker**: PDF handling and synthetic dataset generation
- *Planned*: FastAPI, SQLite, Docker Compose

## Project structure

```
invoiceguard/
  python/invoiceguard/
    schema.py            # Pydantic models for an invoice
    extract.py           # sends an image to the local model, validates the JSON
    pipeline.py          # review step: approved or needs_review
  rust/validator/        # Rust crate with PyO3 bindings (GSTIN validation)
  evals/
    generator/           # synthetic invoice, PDF and scan/photo generators
    labels/              # ground-truth JSON for every invoice
    dataset/             # the 30 benchmark files (PDFs, scans, photos)
    predictions/         # model output from the last benchmark run
    run_extraction.py    # runs the model over the dataset
    score.py             # per-field accuracy
    gstin_check.py       # Rust validator versus model GSTIN mistakes
    review_all.py        # approved versus needs_review counts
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

# build the Rust validator into your virtual environment
cd rust\validator
maturin develop --release
cd ..\..

# download the local vision model (about 6 GB)
ollama pull qwen2.5vl:7b

# extract and review one invoice image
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
```

## Example output

An invoice where the model dropped characters from a GSTIN is sent to review instead of being trusted:

```json
{
  "status": "needs_review",
  "reasons": ["supplier GSTIN failed validation: 29HUF3892U9Z1"],
  "invoice": { "invoice_number": "INV-011", "...": "..." }
}
```

## Security model

Invoices come from outside your organisation, so InvoiceGuard assumes they can be malicious.

**In place today**

- The model never receives tools, credentials or network access, only an image and a schema to fill
- The prompt instructs the model to treat document text as data, not instructions
- Output is accepted only if it matches the JSON schema
- Validation is deterministic code, never model judgement
- Inference runs locally, so invoice data is not sent to a third party

**Planned**

- Prompt-injection detection on document text, with a labeled attack set and a published detection rate
- Per-tenant storage isolation once the API and database exist
- A written threat model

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
| Auto-approved invoices | 24 of 30, all fully correct |
| Routed to human review | 6 of 30 |

Every field except GSTIN was extracted correctly. All 7 GSTIN errors were dropped characters or look-alike swaps (the letter O read as zero, the letter I as one), and the structure and checksum checks caught every one.

### Limits

- The data is synthetic and the photos are simulated, so real-world accuracy will be lower.
- The sample is small, so treat the numbers as a baseline, not a guarantee.
- A valid GSTIN proves the code is well-formed, not that it belongs to that company.
- Rule-based checks only catch errors a rule can detect. A wrong amount that still adds up would pass, which is why tax-math validation is next.
- The pipeline currently handles single-page invoices, and the command-line tool takes images (the benchmark runner converts PDFs for you).

## Roadmap

- [x] Extraction pipeline with JSON schema output
- [x] Labeled evaluation set and benchmark scripts
- [x] Rust GSTIN validator (structure and checksum) with PyO3 bindings
- [x] Review step: invalid GSTINs route the invoice to human review
- [ ] Rust tax-math validation (totals, CGST/SGST/IGST, per-item rates)
- [ ] Prompt-injection guard and attack tests
- [ ] Review queue with a simple dashboard
- [ ] CSV, JSON and Tally export
- [ ] REST API and Docker Compose deployment
- [ ] Duplicate invoice detection
- [ ] Support for more models

## Contributing

Contributions are welcome: new invoice samples (synthetic only, never real ones), validation rules, export formats, templates and bug reports. Open an issue to discuss an idea, or send a pull request.

## Disclaimer

InvoiceGuard assists with data extraction and validation. It is not tax or legal advice. Always have a qualified professional review financial records.

## License

Released under the MIT License.

## Author

Built by [Shashwat Tiwari](https://github.com/shashwatttttt), full-stack and application security engineer based in New Delhi.
