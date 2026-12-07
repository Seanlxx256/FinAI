import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from d2d import snapshots
from tools.pin_documents import collect, official_url, reference_documents, verify_receipt


class OriginalCaptureTest(unittest.TestCase):
    def test_deduplication_keeps_pdf_page_locators(self):
        url = "https://ir.example.org/results.pdf"
        payload = {"events": [{"event_id": event, "field_sources": [
            {"official_url": f"{url}#page={page}", "fields": ["record_date"]}
        ]} for event, page in [("one", 1), ("two", 3)]]}
        targets = reference_documents(payload)
        self.assertEqual(list(targets), [url])
        self.assertEqual([item["citation_url"] for item in targets[url]], [f"{url}#page=1", f"{url}#page=3"])
        for invalid in ("http://ir.example.org/", "https://127.0.0.1/", "https://secret@ir.example.org/"):
            with self.assertRaises(ValueError):
                official_url(invalid)

    def test_offline_reuse_replays_raw_bytes_and_fails_closed_on_archive_tampering(self):
        url = "https://ir.example.org/release.html"
        raw = ("<html><head><title>Quarterly dividend announcement</title></head><body><p>"
               "The Board of Directors has declared a quarterly cash dividend of $0.24 per common share "
               "payable June 30, 2025 to shareholders of record on June 13, 2025. "
               "The common shares are listed and the company publishes corporate action notices "
               "through this investor relations site.</p></body></html>").encode()
        digest = hashlib.sha256(raw).hexdigest()
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "prior" / "snapshots"
            meta = {"url": url, "sha256": digest, "fetched_at": "2025-06-13T11:00:00+00:00",
                    "http_status": 200, "content_type": "text/html", "content_encoding": ""}
            snapshots.preserve(snapshots.url_base(source, url), raw, meta)
            out = root / "batch"
            receipt = collect({url: [], "https://ir.example.org/missing.html": []}, out, [source], replay_only=True)
            self.assertEqual(receipt["source_attempts"], [])
            found = next(row for row in receipt["documents"] if row["requested_url"] == url)
            self.assertEqual(found["acquisition"], "snapshot_reuse")
            path = out / "capture.json"
            path.write_text(json.dumps(receipt))
            self.assertEqual(verify_receipt(path)["originals_verified"], 1)
            body = out / found["archive_path"]
            self.assertEqual(body.read_bytes(), raw)
            body.write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "corrupt or substituted"):
                verify_receipt(path)
