# Deploying InvoiceGuard

This guide covers two things: running the self-hosted app on a small server
with HTTPS, and the architecture to use when you launch the paid hosted tier.

## 1. Self-hosted on a VPS (single business or pilot)

**Size:** 1–2 vCPU, 2 GB RAM, 20+ GB disk is enough if extraction uses an API
provider (Claude or any OpenAI-compatible endpoint). For a local vision model
you need a GPU or accept slow CPU extraction; Ollama on a 2 GB VPS is not
realistic.

**Steps (Ubuntu 24.04, Docker installed):**

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
git clone https://github.com/shashwatttttt/InvoiceGuard.git
cd InvoiceGuard
cp .env.example .env
```

Edit `.env`:

```dotenv
# Fast hosted extraction (invoice image is sent to the provider)
INVOICEGUARD_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
# or:
# INVOICEGUARD_PROVIDER=openai
# OPENAI_API_KEY=...
# INVOICEGUARD_MODEL=...
# INVOICEGUARD_BASE_URL=https://api.openai.com/v1

# Protect the dashboard and API
INVOICEGUARD_USER=owner
INVOICEGUARD_PASSWORD=use-a-long-random-password

INVOICEGUARD_MAX_UPLOAD_MB=15
```

Keep the container bound to localhost (the default in `compose.yaml` is
`127.0.0.1:8000:8000`) and put Caddy in front for automatic HTTPS:

```bash
sudo tee /etc/caddy/Caddyfile >/dev/null <<'EOF'
invoices.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8000
}
EOF
sudo systemctl reload caddy
```

Start the app:

```bash
docker compose up -d --build
curl -fsS http://127.0.0.1:8000/health
```

**Firewall:** allow only 22, 80 and 443. Do not expose Ollama (11434), the
app's 8000 port, or the database.

**Backups:** all state lives in the `invoiceguard-data` Docker volume
(database, uploads). Take encrypted periodic backups, for example:

```bash
docker run --rm -v invoiceguard_invoiceguard-data:/data -v /backups:/backup alpine \
  tar czf /backup/invoiceguard-$(date +%F).tar.gz -C /data .
```

Store backups somewhere access-controlled and test a restore before you rely
on them.

**Updates:**

```bash
git pull
docker compose up -d --build
```

**Create the first owner** after the container is up (local accounts are
recommended over the shared Basic login):

```bash
docker compose exec invoiceguard python -m python.invoiceguard.auth \
  add-user owner@example.com --name "Owner" --role owner
```

The command prompts for a password. Add reviewers from the dashboard **Team**
panel. The older `INVOICEGUARD_USER` / `INVOICEGUARD_PASSWORD` Basic login
still works as an owner fallback if you prefer one shared login.

**Before going beyond a pilot:** use HTTPS, rotate the model API key, note your
data retention policy, add a login rate limit at Caddy/nginx, and remember
there is one organisation per instance and no per-tenant isolation yet.

## 2. Hosted tier architecture (when you charge customers)

Use the self-hosted app as a one-organisation product until per-tenant
isolation and hosted billing land. For a hosted cloud tier, change these pieces:

| Concern | Self-host | Hosted tier |
| --- | --- | --- |
| Tenancy & auth | Local owner/reviewer accounts with session cookies; one organisation per instance | Multi-tenant organisations, invitations, SSO, rate limits and login throttling, password reset by email |
| Database | SQLite file | Postgres (invoices, jobs, tenants, audit, usage counters) |
| Uploaded files | Local volume | S3-compatible object storage (e.g. Cloudflare R2) with per-tenant prefix and lifecycle rules |
| Job queue | In-process single worker thread | Redis + RQ/Celery worker pool, idempotent jobs, dead-letter state |
| Model | Customer's Ollama or API key | Small fast vision model via API (COGS ~$0.002–0.01/invoice); cap retries |
| Billing | None | Razorpay (India) or Stripe / Lemon Squeezy (global MoR); per-plan invoice quotas |
| Observability | Container logs | Error tracking (e.g. Sentry), uptime checks, usage and cost dashboard; never log invoice contents or keys |
| Backups | Volume tar | Managed Postgres backups + object storage versioning |

**Minimal hosted topology:** one small VPS (or Fly.io/Render/Railway) running
the stateless FastAPI app behind Caddy, a Postgres instance, one Redis worker
container, and R2 for files. Scale API and workers separately when queue depth
grows. Keep the Rust validator as the same compiled module.

**Data protection notes for India (DPDP Act 2023):** publish the privacy notice
(`docs/PRIVACY.md` template), state where data is processed and which model
sub-processors receive it, offer deletion, protect uploads in transit and at
rest, and keep an audit trail. Offer a self-hosted/India-region option for
customers who need it.

## 3. Pre-launch checklist

- [ ] Owner account created (or strong Basic login), reviewers added, default passwords changed
- [ ] Login rate limit at the reverse proxy
- [ ] HTTPS with a valid certificate; port 8000 not publicly reachable
- [ ] Model API key stored only in `.env`/secret store; rotated after sharing
- [ ] `INVOICEGUARD_MAX_UPLOAD_MB` appropriate for your customers
- [ ] Backups scheduled and a restore tested
- [ ] Privacy policy, terms and security policy published and linked
- [ ] Benchmark numbers labelled synthetic; real-world accuracy tested on your own invoices
- [ ] Support contact and data-deletion process written down
