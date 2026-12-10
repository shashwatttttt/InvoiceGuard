# InvoiceGuard

**Open-source, security-hardened invoice extraction and GST validation for startups and small businesses.**

InvoiceGuard reads messy invoices (PDFs, scans, phone photos), extracts structured data with a vision-language model, validates it with a fast Rust rules engine, and sends anything doubtful to a human review queue. Invoice text is treated as untrusted input, so malicious content hidden inside a document cannot manipulate the pipeline.

> Status: early development. Star the repo to follow progress.

---

## How InvoiceGuard is different

Several open-source projects already extract data from Indian GST invoices. InvoiceGuard focuses on two things most of them skip:

- **A Rust validation core.** GSTIN checksums, tax math and duplicate detection run in a compiled, tested Rust crate with Python bindings, so validation is fast, deterministic and never left to model judgement.
- **A security layer for untrusted documents.** Invoices come from outside your organisation. InvoiceGuard detects prompt injection inside document text, isolates the model from tools and credentials, and publishes its injection-detection rate alongside its extraction accuracy.

It also ships with a public benchmark, a human review queue and a one-command Docker setup, so a small team can adopt it without building any of that themselves.

## Why InvoiceGuard?

Small companies and startups still process invoices by hand: typing numbers into spreadsheets, checking GSTINs one by one, and hoping the tax math is right. Commercial tools are expensive, closed source, and rarely designed for Indian GST rules.

InvoiceGuard gives small teams a free, self-hosted alternative that is:

- **Accurate**: every release is benchmarked against a labeled invoice set, with per-field accuracy published in the repo.
- **Safe**: documents are treated as hostile. Prompt injection inside an invoice cannot trigger actions or change validation results.
- **Fast and reliable**: validation runs in a Rust core, not in slow, error-prone scripts.
- **Easy to run**: one `docker compose up` and you are processing invoices.

## Who is it for?

- Startups and small businesses that handle supplier invoices every month
- Accountants and chartered accountancy practices handling many clients
- Finance and operations teams without budget for enterprise software
- Developers who want a reliable invoice-extraction building block

## Features

- Extraction from PDFs, scanned pages and photos into structured JSON
- Confidence score for every extracted field
- GSTIN format and checksum validation
- Tax math checks (CGST, SGST, IGST, totals, rounding)
- Duplicate invoice detection
- Prompt-injection detection and isolation of untrusted document text
- Human review queue for low-confidence or flagged invoices
- Export to CSV, JSON and Tally-compatible XML
- REST API and command-line interface
- Built-in evaluation harness with a public benchmark

## How it works

InvoiceGuard is a five-stage pipeline:

1. **Ingestion**: accepts PDFs, images and scans, then cleans, rotates and splits pages.
2. **Extraction**: sends each page to a vision-language model with a strict JSON schema and collects fields with confidence scores.
3. **Security guard**: scans for injection attempts, strips instructions from document text, and ensures the model has no tools or permissions, only a schema to fill.
4. **Validation engine (Rust)**: checks GSTIN structure and checksum, verifies tax calculations, and flags duplicates.
5. **Review queue**: invoices that fail validation or fall below the confidence threshold wait for a human to approve or correct them. Approved data is exported.

## Tech stack

- **Python**: pipeline, API (FastAPI), model integration, evaluation harness
- **Rust**: validation engine, exposed to Python through PyO3
- **SQLite or Postgres**: storage and review queue
- **Docker and Docker Compose**: deployment
- **Claude API**: document understanding (the model layer is pluggable)

## Project structure

```
invoiceguard/
python/invoiceguard/ # pipeline, API, CLI
rust/validator/ # Rust validation crate (PyO3 bindings)
evals/ # labeled invoices and benchmark scripts
docs/ # architecture and security notes
docker-compose.yml
README.md
LICENSE
```

## Quick start

```bash
git clone https://github.com/shashwatttttt/invoiceguard.git
cd invoiceguard
cp .env.example .env # add your API key
docker compose up
```

Then open the review dashboard at `http://localhost:8000` or send an invoice to the API:

```bash
curl -F "file=@invoice.pdf" http://localhost:8000/v1/invoices
```

## Example output

```json
{
"invoice_number": "INV-2026-0142",
"supplier_gstin": { "value": "07AABCU9603R1ZM", "confidence": 0.98, "valid": true },
"total": { "value": 11800.00, "confidence": 0.97 },
"tax_check": "passed",
"security_flags": [],
"status": "approved"
}
```

## Security model

Invoices come from outside your organisation, so InvoiceGuard assumes they can be malicious.

- The model never receives tools, credentials or network access
- Output is accepted only if it matches the JSON schema
- Injection patterns in document text are detected, logged and flagged for review
- Validation is deterministic code, never model judgement
- Documents are stored per tenant with no cross-access

See `docs/security.md` for the full threat model.

## Evaluation

Accuracy is measured, not claimed. The `evals/` folder contains labeled invoices and scripts that report per-field accuracy, review-queue rate and cost per invoice. Current results are published in `docs/benchmarks.md`.

| Metric | Result |
| --- | --- |
| Field accuracy | to be measured |
| Injection detection rate | to be measured |
| Average cost per invoice | to be measured |

## Roadmap

- [ ] Extraction pipeline with JSON schema output
- [ ] Labeled evaluation set and benchmark script
- [ ] Rust validation engine with PyO3 bindings
- [ ] Prompt-injection guard
- [ ] Review queue and dashboard
- [ ] CSV, JSON and Tally export
- [ ] Docker Compose deployment
- [ ] GSTR-2B reconciliation
- [ ] Support for local and open-source models

## Contributing

Contributions are welcome: new invoice samples, validation rules, export formats and bug reports. Read `CONTRIBUTING.md`, pick an issue labeled `good first issue`, and open a pull request.

## Disclaimer

InvoiceGuard assists with data extraction and validation. It is not tax or legal advice. Always have a qualified professional review financial records.

## License

Released under the MIT License.

## Author

Built by Shashwat Tiwari, full-stack and application security engineer based in New Delhi.
````

On GitHub, click Add file, Create new file, name it README.md, paste all of that, and commit. It will render with proper headings, the table, and code blocks.

One thing to know: the commands in the quick start and the benchmark table are placeholders until you build those parts, so don't claim them publicly yet.

its a normal commit changes 
