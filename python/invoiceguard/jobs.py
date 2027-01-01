"""Background processing of uploaded invoices, one at a time.

A local model handles one request at a time anyway, so a single worker is the right
size. Jobs live in the database, so a restart does not lose the queue.
"""
import logging
import tempfile
import threading
from pathlib import Path

from python.invoiceguard import store
from python.invoiceguard.extract import extract_invoice
from python.invoiceguard.merge import split_invoices
from python.invoiceguard.models import BadModelOutput, ConfigError, ModelUnavailable
from python.invoiceguard.pipeline import read_document, render_pages, review

log = logging.getLogger("invoiceguard.jobs")


def process_job(job):
    """Read, extract and review one uploaded file. Returns the names of the stored invoices.

    A single-page image is one invoice. A PDF may hold one multi-page invoice or
    several invoices; each document found becomes its own stored invoice.
    """
    path = Path(job["stored_path"])
    text, source = read_document(path)  # text layer for PDFs, OCR for images

    with tempfile.TemporaryDirectory() as tmp:
        images = [path]
        if path.suffix.lower() == ".pdf":
            images = render_pages(path, Path(tmp))
        pages = [extract_invoice(image) for image in images]

    invoices = split_invoices(pages)
    if not invoices:
        raise ValueError("the uploaded file has no invoice pages")

    base = f"upload-{job['id'][:8]}"
    names = []
    for index, invoice in enumerate(invoices, 1):
        name = base if len(invoices) == 1 else f"{base}-{index}"
        result = review(
            invoice, text, known=store.all_data(exclude=name), text_source=source or "text_layer"
        )
        store.save_result(name, "upload", result)
        store.add_audit(
            "system",
            "auto_approved" if result["status"] == "approved" else "needs_review",
            name,
            "; ".join(result["reasons"]),
        )
        names.append(name)
    return names


class JobRunner:
    def __init__(self, poll_seconds=2.0):
        self.poll_seconds = poll_seconds
        self._stop = threading.Event()
        self._thread = None

    def process_one(self):
        """Run the oldest queued job. Returns False when the queue was empty."""
        job = store.next_queued_job()
        if job is None:
            return False
        if not store.claim_job(job["id"]):
            return True  # another worker took it

        try:
            names = process_job(job)
            store.finish_job(
                job["id"],
                "done",
                invoice_name=names[0] if names else "",
                invoice_names=names,
            )
        except ModelUnavailable as error:
            store.finish_job(job["id"], "failed", error=f"The model service is not available: {error}")
        except (ConfigError, BadModelOutput) as error:
            store.finish_job(job["id"], "failed", error=str(error))
        except Exception as error:
            # Details go to the server log only. The person sees a short, safe message.
            log.exception("job %s crashed", job["id"])
            store.finish_job(job["id"], "failed", error=f"Unexpected error ({type(error).__name__})")
        return True

    def _run(self):
        while not self._stop.is_set():
            try:
                busy = self.process_one()
            except Exception:
                log.exception("job runner error")
                busy = False
            if not busy:
                self._stop.wait(self.poll_seconds)

    def start(self):
        store.reset_stuck_jobs()
        self._thread = threading.Thread(target=self._run, name="invoiceguard-worker", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
