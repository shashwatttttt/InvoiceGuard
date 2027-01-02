# InvoiceGuard

[![CI](https://github.com/shashwatttttt/InvoiceGuard/actions/workflows/ci.yml/badge.svg)](https://github.com/shashwatttttt/InvoiceGuard/actions/workflows/ci.yml)

**Open-source, security-hardened invoice extraction and GST validation for startups and small businesses.**

InvoiceGuard reads messy invoices (PDFs, scans, phone photos), extracts structured data with a local vision-language model, validates it with a Rust rules engine, and routes anything doubtful to human review. Invoice text is treated as untrusted input: the model is never given tools or permissions, a prompt-injection guard scans the document, and every result is checked by deterministic code before it is trusted.

> **Status: working self-hosted product (pre-launch).** Extraction, Rust validation (GSTIN, tax math, injection guard), OCR for scans and photos, a review dashboard with an original-document viewer, background upload queue, duplicate detection, credit/debit notes, exempt/non-GST lines, multi-invoice and multi-page PDFs, CSV/JSON/Tally export, a monthly purchase summary, an audit trail, local user accounts with owner/reviewer roles, a REST API and Docker Compose deployment are implemented and tested. What is not done yet: real-world invoice validation, live GSTIN verification and a hosted cloud tier. See the [roadmap](#roadmap) and the [launch plan](docs/LAUNCH-PLAN.md).
>
> **Showcase page:** open [`docs/index.html`](docs/index.html) locally, or enable GitHub Pages from the `/docs` folder to publish it at `https://shashwatttttt.github.io/InvoiceGuard/`. It includes a browser-only interactive demo of the review desk.
>
> **Ops & legal docs:** [Security policy](SECURITY.md) · [Deployment guide](docs/DEPLOY.md) · [Privacy notice template](docs/PRIVACY.md) · [Terms template](docs/TERMS.md)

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
- Multi-page and multi-invoice PDFs: the first 8 pages are extracted individually. Consecutive pages with the same invoice number and supplier GSTIN are merged (line items combined; totals matched against the merged items, mismatches go to review), while a page with a different invoice number or supplier GSTIN starts a separate invoice. One upload can therefore produce several invoices; the job result lists every name in `invoice_names`
- Strict schema validation of every model response (Pydantic), with one safe retry when the reply is unusable
- Model adapter: Ollama (default, offline), Claude API and any OpenAI-compatible server, with retries and safe failure handling
- GSTIN structure and mod-36 checksum validation in Rust, callable from Python
- Tax-math validation in Rust: line amounts, line discounts, taxable value, CGST/SGST versus IGST by state, cess, round-off and totals
- Prompt-injection guard (Rust) that scans PDF text layers and OCR text, including faint low-contrast text
- OCR for scans, photos and image-only PDFs (RapidOCR, fully offline)
- Review step: any failed check marks the invoice `needs_review` with the reasons, otherwise `approved`
- Review dashboard: edit fields with live re-check as you type, approve or reject with undo, search, filters, keyboard shortcuts, drag-and-drop upload, a Help panel explaining every flag, responsive layout for phones, and the original PDF/image shown alongside the fields
- REST API: `GET /api/auth/me`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET/POST /api/users`, `PATCH /api/users/{id}`, `POST /api/upload`, `GET /api/jobs/{id}`, `POST /api/jobs/{id}/retry`, `GET /api/invoices`, `GET /api/invoices/{name}`, `GET /api/invoices/{name}/original`, `POST /api/invoices/{name}/recheck`, `POST /api/invoices/{name}/decision`, `GET /api/audit`, `GET /api/summary`, `GET /api/export/summary.csv`, `GET /api/export/{csv,json,tally}`, `GET /api/status`, `GET /health`
- Side-by-side original document viewer: uploaded PDFs and images are shown next to the extracted fields for verification
- Background job queue, content-based upload validation, size limits, upload deduplication
- Real-invoice totals: line discounts, cess and round-off are extracted, validated and included in CSV/Tally exports
- Credit and debit notes: `document_type`, original invoice reference, reference required for notes before auto-approval, separate duplicate matching by document type, CSV columns and Tally voucher mapping (supplier credit notes as purchase-return debit notes)
- Exempt, nil-rated and non-GST lines: per-line `tax_treatment`, prompt guidance, validation that exempt/non-GST lines carry zero tax, editable document type and treatment shown in the dashboard
- Duplicate invoice detection and sanity checks (dates, zero or negative values, same buyer and supplier)
- Audit trail: uploads, model decisions, logins and user changes, plus human approvals/rejections are recorded with actor and time, shown per invoice in the dashboard and available from `GET /api/audit`
- Purchase summary (`GET /api/summary`, optional `?month=YYYY-MM`; dashboard Summary panel): monthly taxable value, CGST, SGST, IGST, cess, input tax credit, round-off and total for approved/auto-approved documents; credit notes subtract and debit notes add; taxable value split by tax rate and exempt/nil/non-GST value; pending and rejected documents reported separately; monthly rows downloadable as CSV (`GET /api/export/summary.csv`)
- Local user accounts: owner and reviewer roles, PBKDF2 password hashes, HttpOnly session cookies, login screen, owner Team panel (add users, change roles, enable/disable, reset passwords) and a CLI (`python -m python.invoiceguard.auth`). The older shared HTTP Basic login still works as a fallback
- Export to CSV, JSON and Tally purchase-voucher XML (approved invoices only, CSV formula injection neutralised)
- REST API with interactive docs at `/docs`, single-worker Dockerfile and Docker Compose deployment
- CI running Rust tests, Python tests (161) and a Docker health check
- Reproducible synthetic benchmark, tamper tests and an attack test suite
- Fully local inference through Ollama, with no paid API

**Planned**

- Real-world (consented, redacted) invoice benchmark
- Field-level confidence scores
- Live GSTIN verification and e-invoice QR checks
- Hosted cloud tier, billing and usage limits
- Email invitations, password-reset emails and SSO (local accounts are managed by the owner)

## How it works

InvoiceGuard is a pipeline of five stages:

1. **Ingestion**: PDFs are rendered to images, and scans and photos are used as they are.
2. **Extraction**: each page is sent to a local vision-language model with a strict JSON schema. The prompt tells the model that document text is data, never instructions.
3. **Security guard**: the text layer of a PDF (or the OCR text of a scan or photo) is scanned for injection patterns such as attempts to override instructions, force approval or dictate values. The result records whether the scan ran.
4. **Validation (Rust)**: GSTIN structure and checksum, line-item arithmetic, state-based tax logic and totals.
5. **Review**: an invoice that fails any check gets the status `needs_review` with the reasons attached. Only invoices that pass every check are `approved`.

## Tech stack

- **Python**: pipeline, schema (Pydantic), FastAPI API, job queue, SQLite store, evaluation scripts
- **Model adapter**: Ollama with Qwen2.5-VL (7B) by default, Claude API or any OpenAI-compatible server
- **Rust with PyO3 and maturin**: validation engine and injection guard, installed into Python as a native module
- **RapidOCR (ONNX) + OpenCV**: offline OCR for scans and photos
- **PyMuPDF, Pillow, ReportLab, Faker**: PDF handling and synthetic dataset generation
- **Docker Compose**: self-hosted deployment; CI via GitHub Actions

## Project structure

```
invoiceguard/
  python/invoiceguard/
    schema.py            # Pydantic models for an invoice
    extract.py           # sends an image to the model, validates the JSON
    models.py            # Ollama / OpenAI-compatible / Claude adapters
    pipeline.py          # review step, document reading, injection scan
    checks.py            # duplicate detection and sanity checks
    ocr.py               # offline OCR for scans and photos
    merge.py             # splits and merges per-page extractions of PDFs
    store.py             # SQLite storage for invoices, jobs, users, sessions and audit
    auth.py              # password hashing, session tokens, user CLI
    jobs.py              # background job worker
    export.py            # CSV, JSON and Tally XML export
    summary.py           # monthly purchase register / input tax credit summary
    api.py               # FastAPI app, upload queue, accounts, exports, summary
    web/index.html       # single-page review dashboard (login, review desk, Team panel)
  rust/validator/
    src/lib.rs           # GSTIN and tax-math validation, PyO3 bindings
    src/guard.rs         # prompt-injection text guard
  docs/
    index.html           # public showcase page with interactive demo
    dashboard.png        # dashboard screenshot
    LAUNCH-PLAN.md       # product and go-to-market blueprint
    DEPLOY.md            # VPS/HTTPS setup and hosted-tier architecture
    PRIVACY.md           # privacy notice template
    TERMS.md             # terms of service template
  SECURITY.md            # threat model, controls, reporting a vulnerability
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

### Or run with Docker

```powershell
copy .env.example .env      # choose a model provider, set a login before exposing it
docker compose up --build
```

Open http://127.0.0.1:8000. Data is kept in a Docker volume. See `README-SNIPPET-DOCKER.md` and `README-SNIPPET.md` for the model and Docker options.

### Accounts and login

InvoiceGuard runs open on localhost by default. Before exposing it to anyone else, turn on a login. There are two options:

**1. User accounts (recommended for teams).** Create the first owner, then sign in from the dashboard:

```powershell
python -m python.invoiceguard.auth add-user you@example.com --name "Your Name" --role owner
```

In Docker:

```powershell
docker compose exec invoiceguard python -m python.invoiceguard.auth add-user you@example.com --name "Your Name" --role owner
```

Once any user exists, every page and API route except the login screen requires a session. Owners can open **Team** in the dashboard to add reviewers or owners, change roles, reset passwords and disable accounts. Reviewers can upload, review, approve/reject and export; only owners can manage users. Sessions use an HttpOnly, SameSite=Lax cookie (7 days by default, `INVOICEGUARD_SESSION_DAYS`); set `INVOICEGUARD_COOKIE_SECURE=1` when not behind TLS so the flag is on behind a reverse proxy. The audit trail records the signed-in email for every upload and decision. Other CLI commands:

```powershell
python -m python.invoiceguard.auth list-users
python -m python.invoiceguard.auth set-password you@example.com
python -m python.invoiceguard.auth set-active someone@example.com off
```

**2. Shared HTTP Basic login.** Set both `INVOICEGUARD_USER` and `INVOICEGUARD_PASSWORD` in `.env`. The browser asks for that username and password; it acts as an owner. Keep this for a single-operator setup or API scripts. Accounts and Basic can coexist; a valid account session takes precedence.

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
- A prompt-injection guard scans the text layer of PDFs (and OCR text of scans/photos) and routes suspicious invoices to human review
- Inference runs locally, so invoice data is not sent to a third party
- Local accounts with owner/reviewer roles, PBKDF2-SHA256 password hashes, hashed session tokens and HttpOnly cookies, plus an audit trail of logins, uploads and decisions

**Planned**

- Per-tenant storage isolation for the hosted tier (one instance currently serves one organisation)
- Tenant-wide audit export and retention controls

### Threat model and reporting

The security model, implemented controls, known limitations and vulnerability
reporting process are written up in [SECURITY.md](SECURITY.md). Deployment
hardening (HTTPS, backups, firewall, hosted-tier architecture) is covered in
[docs/DEPLOY.md](docs/DEPLOY.md).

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
- The injection guard reads only the PDF text layer or OCR output. Hidden text that OCR misses, or clever rewordings, can get past it; it is a first line of defence, not a complete one.
- The attack set is 12 invoices against one small local model, so it shows the risk is real, not how often it happens.
- PDFs are read up to the first 8 pages; pages beyond 8 are ignored, including in a multi-invoice file. Splitting relies on the model reading each page's invoice number and supplier GSTIN: a page with a blank or wrong number may be merged into the previous invoice or start a new one, and totals are combined heuristically before the normal validator checks them. An uncertain split should still fail validation and go to review, but it is not guaranteed to.
- For a multi-invoice PDF the injection scan and OCR text cover the whole file, so one suspicious page flags every invoice extracted from that upload.
- Accounts are local to one instance: there are no invitations, email password resets or SSO, and owners reset passwords for users. One instance serves one organisation; there is no per-tenant isolation yet.
- There is no login rate limiting in the app itself (a reverse proxy should add one), and passwords must be at least 8 characters.
- Credit/debit note checks require the original invoice number before auto-approval, but the original document is not linked or reconciled. Tally export maps a supplier credit note to a Debit Note (purchase return) voucher and a supplier debit note to a Purchase voucher; confirm this matches your Tally ledger conventions before importing.
- Exempt/non-GST handling depends on the model choosing the right `tax_treatment` and a 0% rate; it flags contradictory lines for review but does not determine the legal tax classification of goods or services.
- The purchase summary is an aid, not a GST return: it includes only approved/auto-approved documents, groups months from the parsed invoice date (unrecognised dates appear as `unknown`), splits taxable value by each line's rate (exempt/non-GST values are listed separately, without a tax split), and treats credit notes as negative. Reconcile it against your books before filing.
- The upload queue is a single worker backed by SQLite, suitable for one self-hosted instance, not a multi-tenant cloud service.

## Roadmap

- [x] Extraction pipeline with JSON schema output
- [x] Labeled evaluation set and benchmark scripts
- [x] Rust GSTIN validator (structure and checksum) with PyO3 bindings
- [x] Review step: failed checks route the invoice to human review
- [x] Rust tax-math validation (totals, CGST/SGST/IGST, per-item rates)
- [x] Prompt-injection guard and attack tests (PDF text layer)
- [x] OCR so the guard also covers scans and photos
- [x] Review queue with a simple dashboard
- [x] CSV, JSON and Tally export
- [x] REST API and Docker Compose deployment
- [x] Duplicate invoice detection
- [x] Support for more models
- [x] Side-by-side original document viewer
- [x] Multi-page PDFs (up to 8 pages)
- [x] Multiple invoices in one file
- [ ] Real-world invoice benchmark
- [x] Audit trail for uploads and decisions
- [x] Per-user accounts and roles
- [x] Credit/debit notes and exempt/non-GST lines
- [x] Purchase summary with monthly input tax credit and rate split
- [ ] Live GSTIN verification
- [ ] Hosted cloud tier and billing

## Contributing

Contributions are welcome: new invoice samples (synthetic only, never real ones), validation rules, new attack phrasings for the guard, export formats, templates and bug reports. Open an issue to discuss an idea, or send a pull request.

## Disclaimer

InvoiceGuard assists with data extraction and validation. It is not tax or legal advice. Always have a qualified professional review financial records.

## License

Released under the MIT License.

## Author

Built by [Shashwat Tiwari](https://github.com/shashwatttttt), full-stack and application security engineer based in New Delhi.
