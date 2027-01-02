# InvoiceGuard — Launch Plan and Product Blueprint

**Prepared:** January 2027
**Current state:** working, self-hosted pre-launch product (161 tests, Docker, dashboard with original-document viewer, monthly purchase summary with CSV download, live re-check, help panel and login/Team panel, local owner/reviewer accounts, API, Rust validation with discounts/cess/round-off, audit trail, multi-page and multi-invoice PDFs, credit/debit notes, exempt/non-GST lines, OCR, exports, benchmark)
**Goal:** turn it into a tool small businesses and accountants can actually use, and a realistic side-income / indie product.

---

## 1. Verdict first

**Is it worth continuing? Yes — with conditions.**

What is genuinely good:

- **Real technical differentiation.** Most invoice extractors are wrappers around a vision model. The compiled Rust validation core (GSTIN checksum, CGST/SGST vs IGST, line arithmetic, totals), the prompt-injection guard and the measured benchmark are unusual and defensible for a solo builder.
- **A clear trust story.** "Private by default, deterministic validation, treats documents as hostile" is a credible wedge for Indian SMBs, CA firms and privacy-sensitive teams. It is also a strong portfolio piece for a security engineer.
- **Most of the hard engineering is already done.** Extraction, OCR, model adapters, queue, dashboard, exports, API, Docker, CI, tests and a showcase page now exist. What is missing is mostly product polish, real-world proof and distribution — not another six months of coding.

What is not good yet / where the risk is:

- **Only synthetic data has been tested.** 30 generated invoices is a baseline, not proof. Real Indian invoices have round-off, discounts, cess, multiple pages, multi-page tables, credit notes, mixed tax rates, non-GST bills, bad scans. Real-world accuracy is the single biggest unknown.
- **The market is crowded.** Zoho, Tally, Vyapar, myBillBook, Busy, ClearTax, Docsumo, Nanonets, Rossum, Dext, Hubdoc, Veryfi and others are ahead on polish, integrations and distribution. A generic "AI invoice OCR SaaS" will lose.
- **A reviewer cannot verify the extraction without seeing the original document.** The dashboard shows extracted fields only. For a business to trust it, the invoice image/PDF must appear beside the fields.
- **Self-hosting is a feature, not a business model.** Ollama on a laptop CPU takes minutes per invoice. SMBs will not install Rust, Python and Ollama. You need either a hosted tier (fast API model, you pay per invoice) or a managed self-host support package.
- **Local accounts and audit trail exist, but no per-tenant isolation or billing.** One organisation per instance; owners add reviewers in the dashboard. Fine for a single company or a pilot CA firm; not yet a multi-tenant hosted product. Also missing: invitations, email password reset, login rate limiting and SSO.

**Bottom line:** do not quit or build for six months. Run a **4-week validation gate** (Section 6) against real invoices and 10–15 conversations. If the gate passes, build the cloud MVP and launch. If it fails, keep it as an excellent open-source portfolio project and stop spending money on it.

Side-income expectation, set honestly: with consistent part-time effort for 6–12 months, a realistic outcome is **₹10k–₹50k/month (~$120–600)** from 15–40 paying SMBs/firms plus a few global self-host customers. Materially more requires treating it like a real sales job. It will not replace a salary in year one.

---

## 2. Positioning

Pick one narrow wedge; do not market to "everyone with invoices".

**Recommended wedge:** *Open-source, privacy-first GST invoice review for Indian small businesses, accountants and CA firms.*
- Buyer: owner/purchasing person at a 5–50 person business, or a CA/accountant handling 10–100 client books.
- Pain: manual data entry into Tally/spreadsheets, GSTIN typos, wrong tax, duplicate payments, fear of putting client data in foreign clouds.
- Promise: "Drop in invoices. Get validated entries into Tally in minutes, with anything doubtful routed to you — and your data stays yours."

**Alternative wedge (if you want global customers):** *Developer-first validation API* — sell the Rust validator + injection guard as an API/SDK for other invoice-AI builders. Smaller audience, more technical, easier to sell online, natural fit for an open-source project.

You can do both, but the landing page and outreach should lead with **one**. The showcase page currently leads with the Indian GST + privacy wedge.

---

## 3. What exists vs what a small business still needs

### Already shipped
- PDF/image extraction via local Ollama (Qwen2.5-VL) or Claude / OpenAI-compatible API
- Rust GSTIN validator, tax-math checks, prompt-injection guard
- OCR for scans and photos (RapidOCR, offline)
- FastAPI REST API with background job queue, upload validation, deduplication, local accounts (owner/reviewer) with session login and an audit trail, plus optional Basic login
- SQLite storage; CSV / JSON / Tally XML export of approved invoices
- Review dashboard: edit with live re-check, approve/reject, undo, search, filters, keyboard shortcuts, drag-and-drop, how-to-read-a-flag help, mobile layout
- Duplicate detection and sanity checks
- Purchase summary: monthly taxable value and input tax credit, credit/debit note netting, taxable value by rate, pending/rejected amounts (`GET /api/summary`, dashboard Summary panel and `GET /api/export/summary.csv`)
- Dockerfile + Compose, CI, 161 tests, 30-invoice synthetic benchmark, 12 attack PDFs

### P0 — must finish before charging a small business (4–6 weeks part-time)
1. ~~**Original document viewer** beside extracted fields~~ — **done** (`GET /api/invoices/{name}/original`, shown beside the form).
2. **Real-world benchmark:** collect 50–100 genuine invoices with consent and redaction (your own, friends' businesses, a CA contact; never commit real ones). Measure per-field accuracy and routing accuracy. Publish honest numbers. Fix the schema gaps it exposes.
3. **Schema extensions:** ~~round-off, discount, cess~~ **done** (extracted, validated in Rust, editable in the dashboard, included in CSV/Tally exports). ~~Multi-page PDFs~~ **done** (up to 8 pages, extracted per page and merged; `merge.py`). ~~Credit/debit notes, non-GST/exempt lines~~ **done** (document type, original invoice reference required for notes, separate duplicate matching, per-line tax treatment, CSV/Tally mapping, dashboard editing). ~~Multiple invoices per file~~ **done** (pages split by invoice number and supplier GSTIN, each stored as its own invoice, job reports all names). Treat optional fields as optional checks so valid invoices are not falsely flagged.
4. **Reviewer UX polish:** ~~show original alongside, live re-validation chips as fields are edited, how-to-read-a-flag help panel, mobile-friendly layout~~ **done**. Still needed: inline field-level highlights, bulk approve for clean invoices, save supplier defaults.
5. **Accounts + roles:** ~~local accounts with owner/reviewer roles, session login, audit log~~ **done** (PBKDF2 hashes, HttpOnly cookies, dashboard login + Team panel, CLI; uploads, automatic flags, logins, user changes and human decisions are recorded with actor and time). Still needed for the cloud tier: email invitations/magic link or Google SSO, per-tenant organisations and isolation, login rate limiting, password-reset email.
6. **Hosted cloud path:** deploy on a small VPS or PaaS (Hetzner/Fly.io/Render/Railway) with Postgres + object storage (S3/R2) + a proper job runner (Redis + RQ/Celery or a Postgres queue). Use Claude/Gemini Flash-class API models for speed. Keep SQLite for self-host.
7. **Privacy/legal pages:** privacy policy, terms, data deletion, sub-processor list, security page, DPDP Act 2023-aligned consent/notice for India. Publish benchmark limits and disclaimer.
8. **Onboarding:** sample invoice, 3-step tour, clear "how to read a flag" help, and a success email after first batch.

### P1 — product depth that drives retention (next 1–3 months)
- Field-level confidence and configurable auto-approve threshold
- Supplier memory: learn corrections per supplier, auto-fix recurring OCR middotakes (e.g., O/0), suggest GSTIN from supplier name
- ~~Purchase register / monthly summary~~ **done** (approved-only monthly totals including input tax credit, credit/debit note netting, taxable value by rate, exempt value, and pending/rejected amounts; `GET /api/summary`, dashboard Summary panel and monthly CSV download at `GET /api/export/summary.csv`). Still needed: reconcile against filed returns.
- Integrations: better Tally (ledger mapping, ledgers creation), Zoho Books, QuickBooks, Google Sheets, CSV import templates
- Intake channels: email forwarding address, Google Drive folder, WhatsApp Business number (huge for Indian SMBs, more work)
- Live GSTIN verification (third-party API) and e-invoice IRN/QR verification (strong India moat; B2B buyers need it)
- Batch ZIP upload, folder watch, API keys per account

### P2 — scale and moat
- Multi-country tax rulepacks (generic schema + plugins), multi-currency
- Mobile PWA / share-sheet intake
- White-label for accounting firms, client folders
- SOC2-style security page, pen-test summary, self-host enterprise licence
- Public API with usage tiers

---

## 4. Architecture to scale (do not over-build early)

**Stage 1 — what you have (0–50 customers):**
single Docker container, SQLite on a volume, one worker thread, local model or API keys. Good enough for self-host and a tiny beta.

**Stage 2 — hosted beta (50–500 customers):**
```
Browser / API
   -> FastAPI (stateless, 2+ replicas behind Caddy/Nginx, HTTPS)
   -> Postgres (tenants, invoices, jobs, audit log)
   -> Redis + RQ/Celery worker pool (concurrency = provider rate limits)
   -> S3/R2 object storage (originals + derived page images, per-tenant prefixes)
   -> Model provider (Claude/Gemini Flash for hosted; Ollama optional on-prem)
   -> Metabase/Grafana or simple admin page for usage and errors
```
- Keep the Rust validator as a compiled Python wheel or a standalone gRPC/HTTP service; it is cheap.
- Queue per job id, idempotent processing, retries with backoff, dead-letter state; never lose an upload.
- Per-tenant quota counters (invoices/month), usage metering for billing.
- Logs: no invoice content or API keys; error tracking (Sentry); backups with tested restore.
- Deployment: one small VPS (Hetzner CX22 ~€4–6/mo) or Fly.io/Railway (~$5–20/mo) can host the beta; add object storage pennies.

**Stage 3 — if it grows (500+ customers / API traffic):**
separate API and worker autoscaling, read replicas, rate limiting per API key, queue sharding, CDN for dashboard, multi-region model routing by cost. Do not build this before revenue.

**Security baseline for hosted:**
HTTPS only, HSTS, rate limits on auth and upload, signed upload URLs or size caps, malware/content-type checks (already have content sniffing), encrypted secrets manager, least-privilege DB user, per-tenant authorization tests, retention policy (e.g., delete originals after N days on request), audit log immutable.

---

## 5. Pricing and unit economics

**Costs per hosted invoice (estimate, verify with your provider):**
- Vision model API: ~$0.002–0.01 per page for small fast models (Claude Haiku-class / Gemini Flash-class / GPT-4o-mini-class), more for premium models.
- Rust validation, OCR (if server-side), queues, storage: negligible at low volume (<$0.001).
- Infra at beta scale: $5–25/month total.
- So **COGS is roughly ₹0.20–₹1 per invoice**; most cost is your time and model retries on bad scans.

**Recommended launch pricing (India):**
| Plan | Price | Included | Notes |
| --- | --- | --- | --- |
| Community (self-host) | Free, MIT | Unlimited | Distribution + credibility; no support promise |
| Cloud Starter | ₹499/mo | 200 invoices, 1 seat | Anchor for small businesses |
| Practice | ₹1,499/mo | 1,000 invoices, 3 seats, Tally export, priority support | Target CA firms / bookkeeping practices |
| Scale / API | ₹3,999/mo or usage-based | 5,000 invoices, API keys, webhooks | Growing businesses / developers |
| Self-host Pro | $199 one-time or $99/yr | Guided setup, updates, support | Global privacy-sensitive buyers |

**International pricing:** $19/mo (300 invoices), $49/mo (1,000), $99/mo (3,000); API $0.02–0.05/invoice with volume tiers. Sell self-host support separately.

**Payments:** Razorpay/Stripe Payment Links or Paddle/Lemon Squeezy (merchant of record handles global tax) at launch; do not build billing until you have 5+ paying customers. Start with manual invoicing/UPI if needed for the first handful.

**Unit economics target:** price at ≥10× model cost; 80%+ gross margin; CAC near zero via content/community/outreach; the real constraint is your time.

---

## 6. The 4-week validation gate (do this before building more)

**Week 1 — Real invoices.**
Collect 50–100 real, consented, redacted invoices from at least 3 different businesses/CA contacts (variety: PDFs, scans, phone photos, multi-page, credit notes, different states). Run them through the pipeline. Measure:
- field accuracy per field and per document type
- % auto-approved and how many of those are fully correct (false auto-approve is the dangerous metric)
- % routed to review and how many actually had a problem (false-flag rate)
- time per invoice vs manual entry

**Kill/pivot signals:** if false auto-approve > 2% or manual correction time is not clearly lower than typing, fix before charging.

**Week 2 — 10–15 customer interviews.**
Talk to 5 small business owners and 5 accountants (LinkedIn, local networks, CA WhatsApp groups, r/IndiaTax, accountants on X). Ask what they currently do, how many invoices/month, how long it takes, what they pay now, what would stop them from using this. Do not pitch first. Show the demo page and a real flagged invoice.

**Week 3 — Landing page + waitlist.**
Publish `docs/index.html` (GitHub Pages from `/docs`). Add a simple waitlist form (Tally/Google Form/Buttondown) and a "Book a 15-min call" link. Post in 3–5 communities (not spam; share the benchmark and security findings as a write-up).

**Week 4 — Concierge pilot.**
Offer 3–5 businesses a free 4-week pilot where you run their invoices manually through your hosted instance and send back a validated Tally/CSV export. Charge a small pilot fee (e.g., ₹1,000–2,500) from week 2 of the pilot to test willingness to pay. Convert to paid if they would be "very disappointed" without it.

**Gate decision:** ≥3 pilots, ≥2 willing to pay, real-world false auto-approve ≤1–2%, and at least one segment with urgent pain → build the cloud MVP. Otherwise publish as open-source, keep the showcase, and move on.

---

## 7. Go-to-market blueprint (when the gate passes)

**Phase A — Launch (weeks 5–10): cloud MVP + waitlist conversion**
- Ship real-world benchmark, hosted multi-tenant accounts, billing links, privacy/terms pages live (templates are in `docs/`).
- Launch assets: GitHub repo with benchmark, landing page, 2-minute Loom demo, one technical blog post ("We tested prompt injection on GST invoices and published the results"), one practical post for accountants ("5 GST mistakes we caught in 100 invoices").
- Launch channels: Product Hunt (global), Hacker News Show HN (lead with open-source + security results), r/IndiaTax / r/india / CA communities (value-first, follow rules), LinkedIn (Indian SMB/CA audience), X build-in-public thread, relevant Slack/Discord communities.
- Convert waitlist manually; offer founding-member pricing (e.g., 50% off for 6 months, capped 20 customers).

**Phase B — First 20 paying customers (months 3–4)**
- Direct outreach: 10 messages/day to CAs/small firms offering a free 50-invoice batch cleaned in 24h in exchange for feedback. Personal, not mass spam.
- Partnerships: local CA firms, Tally resellers, co-working spaces, small e-commerce seller groups (Shopify/Amazon sellers deal with many purchase invoices).
- Content: one useful post per week — "How to verify a GSTIN offline", "Round-off rules in Tally import", "Which invoice fields actually matter for ITC". Repurpose to LinkedIn/X.
- Onboarding calls (15 min) for every early customer; fix the top friction weekly.

**Phase C — Retention and expansion (months 5–9)**
- Turn on email intake and supplier memory; publish monthly changelog.
- Ask happy customers for referrals (one month free or ₹500 credit).
- Add an annual plan (2 months free) and a CA referral programme (10–15% recurring).
- Publish case study with numbers ("X hours saved per month").

**Side-income math (plausible):**
| Customers | Mix | MRR (₹) |
| --- | --- | --- |
| 10 SMB starters | ₹499 | 5,000 |
| 25 SMB + 5 practices | mix | ~20,000 |
| 40 SMB + 10 practices + 2 self-host Pro/yr | mix | ~45,000–55,000 + one-time |

It compounds slowly; the biggest lever is you doing 30–60 minutes of distribution every day, not more features.

---

## 8. Metrics to track from day one

- **Quality:** field accuracy per field on real set, auto-approve precision (must be ≥98–99%), review rate, correction time.
- **Funnel:** landing visitors → waitlist → pilot → activated (first 10 invoices uploaded) → paid → retained month 2.
- **Product:** invoices processed/week, time to first result, job failure rate, model cost/invoice, p95 latency.
- **Business:** MRR, churn, CAC (mostly time), support hours per customer/week.

**Kill criteria (decide in advance):** after 4 weeks of gate: no real-data accuracy, or no 2 willing-to-pay pilots. After 3 months of paid launch: <5 paying customers despite consistent outreach, or churn >10%/month with no fix. Then stop adding features, keep it open-source, and revisit later.

---

## 9. Legal, privacy and trust (India focus)

- **DPDP Act 2023:** invoices contain business and personal data (names, phone numbers, GSTINs). Keep a privacy policy explaining what is collected, purpose, retention, deletion, grievance officer/contact, and breach handling. Take consent for processing; allow data export and deletion.
- **Data residency:** local/self-host is a selling point. For cloud, host in India (or offer it as a paid option) and state where data is processed; name model sub-processors (Anthropic/OpenAI/Google) explicitly.
- **No tax advice:** keep the disclaimer; outputs must be human-reviewed; never claim "GST compliant" or "100% accurate".
- **Benchmarks:** always label synthetic vs real; publish methodology and limits.
- **Payments:** use a merchant-of-record (Lemon Squeezy/Paddle) for global sales to avoid VAT/GST registration complexity early; for India, Razorpay/Stripe India. Get basic terms of service and refund policy reviewed when revenue starts.
- **Security:** a short `SECURITY.md` with disclosure contact; never log invoice contents or API keys; publish a one-page threat model (the prompt-injection work is already a strong story).

---

## 10. Immediate next actions (this week)

1. Enable GitHub Pages from `/docs` (Settings → Pages → Branch `main`, folder `/docs`). Check `https://shashwatttttt.github.io/InvoiceGuard/` loads with the screenshot and working demo.
2. Collect 20 real invoices from your own network and run them; write down every failure mode in a spreadsheet. This alone will tell you more than a month of coding.
3. Add a waitlist link (Tally form or similar) to the showcase page and GitHub README.
4. Book 3 conversations with accountants or small business owners (not friends who will be nice).
5. Credit/debit notes and multiple-invoices-per-file support come after you have looked at the real failure modes from step 2.
6. Decide the hosted model provider and budget (~$20–50/month max for beta) and pick one deploy target (Hetzner VPS with Docker Compose is the cheapest simple path).

---

## 11. What to ignore

- Building a mobile app, WhatsApp bot, multi-country tax engine, SSO, SOC2 or Kubernetes before 50 paying customers.
- Rewriting the Rust core in another language or microservices. It is already fast and clean.
- Competing with Zoho/Tally on full accounting features. Integrate or export to them; be the trust/validation layer that feeds them.
- Generating more synthetic invoices to chase benchmark precision. Real invoices and real users are the bottleneck now.
