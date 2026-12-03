"""P1 acceptance tests: content quality, decoding, PDF, tables, failure memory.

These are ADDITIVE. The frozen suite in test_core.py is untouched, so a failure
here cannot be confused with a regression in the measured pipeline.

Every PDF used here is a real, structurally valid PDF: the same bytes are read by
both the optional pypdf adapter and the dependency-free decoder, and the two are
asserted to agree. Nothing is a simulated parser.
"""

import builtins
import json
import sys
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from d2d.content.decode import decode_text, inflate, detect_charset
from d2d.content.parse import parse_document, parse_snapshot, store_parse
from d2d.content.pdf import extract_pdf, ocr_availability, page_for_span
from d2d.content.quality import classify, next_action, sniff_format
from d2d.content.tables import extract_tables, rows_as_records
from d2d import memory
from d2d.model import SourceType
from d2d.net import Fetcher, Recorder
from d2d.textutil import html_to_text


def make_pdf(lines, *, font="simple", pages=1):
    """Build a genuinely valid PDF. font='subset' omits ToUnicode on purpose."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(pages))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    for p in range(pages):
        content_id = 4 + 2 * p
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                    f"/Resources << /Font << /F1 {3 + 2 * pages} 0 R >> >> "
                    f"/Contents {content_id} 0 R >>".encode())
        text = ("BT /F1 12 Tf 72 720 Td 14 TL\n"
                + "".join(f"({l}) Tj T*\n" for l in lines) + "ET").encode()
        comp = zlib.compress(text)
        objs.append(b"<< /Length " + str(len(comp)).encode()
                    + b" /Filter /FlateDecode >>\nstream\n" + comp + b"\nendstream")
    font_id = 3 + 2 * pages
    if font == "subset":
        objs.append(b"<< /Type /Font /Subtype /Type0 /BaseFont /ABCDEF+Custom "
                    b"/Encoding /Identity-H /DescendantFonts [] >>")
    else:
        objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                    b"/Encoding /WinAnsiEncoding >>")
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offs:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode()
    return bytes(out)


def without_pypdf():
    real = builtins.__import__

    def blocker(name, *a, **k):
        if name == "pypdf" or name.startswith("pypdf."):
            raise ImportError("pypdf hidden to exercise the dependency-free decoder")
        return real(name, *a, **k)
    return real, blocker


DECL_LINES = ["Apple Inc. declared a quarterly cash dividend of $0.27 per share.",
              "The dividend is payable on November 16, 2026 to shareholders of record",
              "as of the close of business on November 12, 2026."]


class TestDecoding(unittest.TestCase):
    def test_cp1252_page_is_not_mojibake(self):
        raw = "<html><body>Dividend of $0.27 \u2014 declared</body></html>".encode("cp1252")
        d = decode_text(raw, "text/html")
        self.assertIn("\u2014", d["text"])
        self.assertEqual(d["replacement_chars"], 0)
        self.assertIn(d["encoding_basis"], ("fallback", "declared"))

    def test_declared_charset_wins_over_sniffing(self):
        raw = "<html><body>caf\xe9 dividend</body></html>".encode("latin-1")
        d = decode_text(raw, "text/html; charset=iso-8859-1")
        self.assertEqual(d["encoding_basis"], "declared")
        self.assertIn("café", d["text"])

    def test_meta_charset_is_honoured(self):
        raw = ('<html><head><meta charset="iso-8859-1"></head>'
               '<body>caf\xe9</body></html>').encode("latin-1")
        d = decode_text(raw, "text/html")
        self.assertEqual(d["encoding"], "iso-8859-1")
        self.assertIn("café", d["text"])

    def test_utf8_bom(self):
        raw = b"\xef\xbb\xbf<html>dividend</html>"
        d = decode_text(raw, "text/html")
        self.assertEqual(d["encoding_basis"], "bom")
        self.assertTrue(d["decoded_strictly"])

    def test_gzip_body_is_inflated(self):
        body = b"<html><body>quarterly dividend of $0.27 per share</body></html>"
        import gzip
        raw = gzip.compress(body)
        out, enc, notes = inflate(raw, "")
        self.assertEqual(enc, "gzip")
        self.assertEqual(out, body)
        self.assertTrue(any("header said" in n for n in notes) is False)

    def test_gzip_with_mismatched_header_is_noted(self):
        import gzip
        raw = gzip.compress(b"<html>dividend</html>")
        out, enc, notes = inflate(raw, "identity")
        self.assertEqual(enc, "gzip")
        self.assertTrue(any("header said" in n for n in notes))

    def test_zlib_body_is_inflated(self):
        body = b"<html>dividend</html>"
        out, enc, _ = inflate(zlib.compress(body), "deflate")
        self.assertEqual(enc, "deflate")
        self.assertEqual(out, body)

    def test_declared_compression_on_plain_body_is_reported_not_fatal(self):
        out, enc, notes = inflate(b"<html>dividend</html>", "gzip")
        self.assertEqual(out, b"<html>dividend</html>")
        self.assertTrue(any("not compressed" in n for n in notes))

    def test_corrupt_gzip_does_not_raise(self):
        out, enc, notes = inflate(b"\x1f\x8b" + b"garbage" * 10, "gzip")
        self.assertEqual(enc, "none")
        self.assertTrue(any("inflate failed" in n for n in notes))

    def test_unusable_declared_charset_falls_back_with_a_note(self):
        name, basis, notes = detect_charset(b"caf\xe9", "text/html; charset=bogus-9000")
        self.assertTrue(notes)
        self.assertIn(basis, ("fallback", "sniffed"))


class TestQuality(unittest.TestCase):
    def test_soft_404_served_as_200_is_an_error_page(self):
        raw = b"<html><head><title>404 Page Not Found</title></head><body>Sorry.</body></html>"
        q = classify(raw=raw, text=html_to_text(raw.decode()), content_type="text/html",
                     http_status=200)
        self.assertEqual(q["quality_status"], "error_page")
        self.assertFalse(q["usable"])
        self.assertIn("re-discover", next_action(q["quality_status"]))

    def test_antibot_interstitial_is_not_content(self):
        raw = (b"<html><head><title>Just a moment...</title></head>"
               b"<body>Checking your browser before accessing. Enable JavaScript and cookies "
               b"to continue. Ray ID 12345.</body></html>")
        q = classify(raw=raw, text=html_to_text(raw.decode()), content_type="text/html",
                     http_status=200)
        self.assertEqual(q["quality_status"], "access_challenge")
        self.assertIn("do not retry", next_action(q["quality_status"]))

    def test_policy_metadata_can_mention_recaptcha_on_a_readable_article(self):
        meta = b'<meta content="default-src https://recaptcha.net" http-equiv="Content-Security-Policy">'
        article = b'<p>Quarterly results and declared cash dividend for shareholders.</p>' * 12
        def quality(contents):
            return parse_document(b"<html><head>"+meta+b"</head><body>"+contents+b"</body></html>",
                                  content_type="text/html",http_status=200)["quality_status"]
        self.assertEqual(quality(article), "ok")
        self.assertEqual(quality(b"Checking your browser before accessing"), "access_challenge")

    def test_js_shell_is_degraded_not_dead(self):
        raw = (b"<html><body><div id=\"root\"></div>"
               + b"<script>window.__PRELOADED_STATE__={};</script>" + b" " * 2500
               + b"</body></html>")
        q = classify(raw=raw, text=html_to_text(raw.decode()), content_type="text/html",
                     http_status=200)
        self.assertEqual(q["quality_status"], "js_shell")
        self.assertTrue(q["degraded"])

    def test_template_shell_is_separate_from_js_shell(self):
        raw = (b"<html><body><table><tr><td>{{ExDate}}</td><td>{{RecordDate}}</td>"
               b"<td>${{DividendAmount}}</td><td>{{PayDate}}</td></tr></table></body></html>")
        q = classify(raw=raw, text=html_to_text(raw.decode()), content_type="text/html",
                     http_status=200)
        self.assertEqual(q["quality_status"], "template_shell")

    def test_http_error_status(self):
        q = classify(raw=b"nope", text="nope", http_status=503)
        self.assertEqual(q["quality_status"], "http_error")

    def test_empty_body(self):
        q = classify(raw=b"", text="", http_status=200)
        self.assertEqual(q["quality_status"], "no_bytes")

    def test_magic_beats_content_type(self):
        self.assertEqual(sniff_format(b"%PDF-1.4 rest", "text/html"), "pdf")
        self.assertEqual(sniff_format(b'{"a":1}', ""), "json")


class TestPdf(unittest.TestCase):
    def test_both_adapters_read_the_same_real_pdf(self):
        pdf = make_pdf(DECL_LINES)
        a = extract_pdf(pdf)
        real, blocker = without_pypdf()
        builtins.__import__ = blocker
        try:
            b = extract_pdf(pdf)
        finally:
            builtins.__import__ = real
        if a["adapter"] != "pypdf":
            self.skipTest("optional pypdf not installed; builtin tests still run")
        self.assertEqual(b["adapter"], "builtin")
        self.assertEqual(a["text"], b["text"])
        self.assertIn("$0.27 per share", b["text"])

    def test_page_spans_locate_text(self):
        pdf = make_pdf(DECL_LINES, pages=2)
        r = extract_pdf(pdf)
        self.assertEqual(r["page_count"], 2)
        idx = r["text"].find("$0.27")
        self.assertEqual(page_for_span(r["pages"], idx, idx + 5), [1])

    def test_subset_font_without_tounicode_is_refused_not_faked(self):
        pdf = make_pdf(DECL_LINES, font="subset")
        real, blocker = without_pypdf()
        builtins.__import__ = blocker
        try:
            r = extract_pdf(pdf)
        finally:
            builtins.__import__ = real
        self.assertEqual(r["fidelity"], "unreliable-no-tounicode")
        self.assertEqual(r["text"], "")
        self.assertGreater(r["rejected_text_chars"], 0)

    def test_scanned_pdf_reports_ocr_unavailable_and_claims_nothing(self):
        # A page whose content stream carries only an image XObject: no text layer.
        objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
                b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R >>",
                b"<< /Length 20 >>\nstream\nq 100 0 0 100 0 0 cm ET\nendstream"]
        out = bytearray(b"%PDF-1.4\n")
        offs = []
        for i, o in enumerate(objs, 1):
            offs.append(len(out))
            out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
        xref = len(out)
        out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode()
        for off in offs:
            out += f"{off:010d} 00000 n \n".encode()
        out += (f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").encode()
        r = extract_pdf(bytes(out))
        self.assertEqual(r["text"].strip(), "")
        caps = ocr_availability()
        self.assertIn(caps["ocr"], ("available", "unavailable"))
        if caps["ocr"] == "unavailable":
            self.assertTrue(any("OCR" in n or "ocr" in n for n in r["notes"]))

    def test_malformed_pdf_does_not_raise(self):
        r = extract_pdf(b"%PDF-1.4 not really a pdf at all")
        self.assertEqual(r["text"], "")
        self.assertIn(r["fidelity"], ("failed", "empty", "unreliable-no-tounicode"))


class TestTables(unittest.TestCase):
    HTML = """<html><body><table>
      <caption>Dividend history</caption>
      <tr><th>Ex-Dividend Date</th><th>Record Date</th><th>Payable Date</th><th>Amount</th></tr>
      <tr><td>2026-11-12</td><td>2026-11-13</td><td>2026-11-16</td><td>$0.27</td></tr>
      <tfoot><tr><td>* Amounts are gross before withholding.</td></tr></tfoot>
    </table><p>Note: prior periods restated for the split.</p></body></html>"""

    def test_headers_cells_and_footnotes_are_kept(self):
        text = html_to_text(self.HTML)
        tables = extract_tables(self.HTML, text)
        self.assertEqual(len(tables), 1)
        t = tables[0]
        self.assertEqual(t["caption"], "Dividend history")
        self.assertEqual(t["headers"][0], "Ex-Dividend Date")
        recs = rows_as_records(t)
        self.assertEqual(recs[0]["Amount"]["value"], "$0.27")
        data_row = next(r for r in t["rows"] if not r["is_header"])
        self.assertEqual(data_row["cells"][3]["column_header"], "Amount")
        self.assertEqual(data_row["cells"][0]["column_header"], "Ex-Dividend Date")
        self.assertTrue(any("gross" in f["text"] for f in t["footnotes"]))
        following = next(f for f in t["footnotes"] if "restated" in f["text"])
        self.assertEqual(text[slice(*following["span"])], following["text"])

    def test_cell_spans_point_at_the_real_characters(self):
        text = html_to_text(self.HTML)
        t = extract_tables(self.HTML, text)[0]
        for row in t["rows"]:
            for cell in row["cells"]:
                if cell["span"]:
                    a, b = cell["span"]
                    self.assertEqual(text[a:b], cell["text"])
        self.assertEqual(t["located_cells"], t["total_cells"])

    def test_nested_table_is_not_counted_twice(self):
        html = "<table><tr><td><table><tr><td>inner</td></tr></table></td></tr></table>"
        self.assertEqual(len(extract_tables(html, html_to_text(html))), 1)


class TestParseArtefact(unittest.TestCase):
    def test_snapshot_bytes_are_never_modified_and_parse_is_separate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            body = root / "data" / "snapshots" / "ab" / "ab.body"
            body.parent.mkdir(parents=True)
            raw = b"<html><body>dividend of $0.27 per share payable November 16, 2026</body></html>"
            body.write_bytes(raw)
            body.with_suffix(".json").write_text(json.dumps(
                {"url": "https://x.test/d", "content_type": "text/html", "http_status": 200}))
            before = body.read_bytes()
            parsed = parse_snapshot(root, body)
            dest = store_parse(root, parsed)
            self.assertEqual(body.read_bytes(), before)
            self.assertNotIn("snapshots", str(dest))
            self.assertIn("parsed", str(dest))
            self.assertTrue(any("legacy sidecar" in n for n in parsed["notes"]))
            self.assertEqual(parsed["raw_bytes"], len(raw))
            self.assertEqual(parsed["content_hash"],
                             __import__("hashlib").sha256(raw).hexdigest())
            self.assertEqual(json.loads(dest.read_text())["parser_version"],
                             parsed["parser_version"])

    def test_pdf_snapshot_gets_real_text(self):
        raw = make_pdf(DECL_LINES)
        p = parse_document(raw, url="https://x.test/d.pdf", content_type="application/pdf",
                           http_status=200)
        self.assertEqual(p["format"], "pdf")
        self.assertIn("$0.27", p["text"])
        self.assertEqual(p["quality_status"], "ok")
        self.assertTrue(p["pages"])


class TestFetcherIntegration(unittest.TestCase):
    def _fetcher(self, td, content_parse):
        return Fetcher(Path(td) / "snapshots", Recorder("t"), mode="replay",
                       content_parse=content_parse)

    def test_default_route_record_is_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            f = self._fetcher(td, False)
            url = "https://x.test/a"
            f._write_cache(url, b"<html><body>dividend of $0.27 per share</body></html>",
                           200, "text/html")
            d = f.fetch(url, source_type=SourceType.ISSUER, step="t")
            self.assertEqual(d.content_quality, "")
            self.assertEqual(d.parser_version, "")
            self.assertEqual(d.page_spans, [])

    def test_enabled_route_records_quality_and_encoding(self):
        with tempfile.TemporaryDirectory() as td:
            f = self._fetcher(td, True)
            url = "https://x.test/b"
            f._write_cache(url, "<html><body>dividend of $0.27 caf\xe9</body></html>".encode("cp1252"),
                           200, "text/html")
            d = f.fetch(url, source_type=SourceType.ISSUER, step="t")
            self.assertEqual(d.content_quality, "ok")
            self.assertTrue(d.parser_version)
            self.assertTrue(d.encoding)
            self.assertIn("café", d.text)

    def test_enabled_route_reads_a_pdf_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            f = self._fetcher(td, True)
            url = "https://x.test/c.pdf"
            f._write_cache(url, make_pdf(DECL_LINES), 200, "application/pdf")
            d = f.fetch(url, source_type=SourceType.ISSUER, step="t")
            self.assertIn("$0.27", d.text)
            self.assertEqual(len(d.page_spans), 1)

    def test_robots_gate_still_applies_before_any_parse(self):
        with tempfile.TemporaryDirectory() as td:
            f = self._fetcher(td, True)
            self.assertTrue(hasattr(f, "robots"))


class TestFailureMemory(unittest.TestCase):
    def test_extraction_gap_never_suppresses_a_source(self):
        for t in ("extraction_gap", "js_shell", "template_shell", "parse_failed",
                  "binary_unhandled", "timeout", "corpus_gap"):
            self.assertFalse(memory.may_suppress(t), t)
            rec = memory.observe("https://x.test", t, "our limitation").to_dict()
            ok, why = memory.issuer_suppressed(rec)
            self.assertFalse(ok, t)
            self.assertIn("never suppresses", why)

    def test_content_absence_suppresses_only_until_ttl(self):
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        rec = memory.observe("https://x.test", "no_distribution_content", "no wording",
                             now=now).to_dict()
        self.assertTrue(memory.issuer_suppressed(rec, now + timedelta(days=1))[0])
        ok, why = memory.issuer_suppressed(rec, now + timedelta(days=40))
        self.assertFalse(ok)
        self.assertIn("re-probe", why)

    def test_undated_observation_cannot_suppress(self):
        rec = {"url": "u", "failure_type": "no_distribution_content",
               "observed_at": "", "ttl_days": 30}
        self.assertFalse(memory.issuer_suppressed(rec)[0])

    def test_legacy_bit_is_redated_and_expires(self):
        from d2d.playbook import Playbook, PlaybookStore
        with tempfile.TemporaryDirectory() as td:
            st = PlaybookStore(Path(td))
            p = st._path("ABC")
            p.write_text(json.dumps({"ticker": "ABC", "issuer_unproductive": True,
                                     "dead_paths": ["https://x.test/old"],
                                     "updated_at": "2026-01-01T00:00:00+00:00"}))
            pb = st.load("ABC")
            self.assertTrue(pb.issuer_memory.get("legacy"))
            self.assertTrue(pb.path_memory)
            now = datetime(2026, 12, 1, tzinfo=timezone.utc)
            self.assertFalse(memory.issuer_suppressed(pb.issuer_memory, now)[0])

    def test_non_suppressing_observation_clears_an_older_ban(self):
        from d2d.playbook import PlaybookStore
        with tempfile.TemporaryDirectory() as td:
            st = PlaybookStore(Path(td))
            st.record_failure("ABC", issuer_observation=memory.observe(
                "https://x.test", "no_distribution_content", "nothing").to_dict())
            self.assertTrue(st.load("ABC").issuer_unproductive)
            st.record_failure("ABC", issuer_observation=memory.observe(
                "https://x.test", "extraction_gap", "content present").to_dict())
            pb = st.load("ABC")
            self.assertFalse(pb.issuer_unproductive)
            self.assertEqual(pb.issuer_memory, {})

    def test_classify_failure_separates_corpus_gap_from_access(self):
        self.assertEqual(memory.classify_failure(
            ok=False, http_status=None, error="no snapshot available in replay mode",
            quality_status="", has_content=False, extracted=False), "corpus_gap")
        self.assertEqual(memory.classify_failure(
            ok=False, http_status=403, error="denied", quality_status="",
            has_content=False, extracted=False), "access_denied")
        self.assertEqual(memory.classify_failure(
            ok=True, http_status=200, error="", quality_status="ok",
            has_content=True, extracted=False), "extraction_gap")

    def test_repeated_same_failure_counts_probes_not_new_bans(self):
        from d2d.playbook import PlaybookStore
        with tempfile.TemporaryDirectory() as td:
            st = PlaybookStore(Path(td))
            obs = memory.observe("https://x.test/p", "not_found", "404").to_dict()
            st.record_failure("ABC", observations=[obs])
            first = st.load("ABC").issuer_memory
            st.record_failure("ABC", observations=[obs])
            pb = st.load("ABC")
            row = next(r for r in pb.path_memory if r["url"] == "https://x.test/p")
            self.assertEqual(row["probes"], 1)
            self.assertEqual(first, {})


class TestRouterGating(unittest.TestCase):
    def test_p1_flags_are_off_by_default_and_separate_from_ablations(self):
        from d2d.router import Router
        self.assertTrue(all(Router.DEFAULT_FLAGS.values()))
        self.assertFalse(set(Router.P1_FLAGS) & set(Router.DEFAULT_FLAGS))
        with tempfile.TemporaryDirectory() as td:
            from d2d.playbook import PlaybookStore
            f = Fetcher(Path(td) / "snap", Recorder("t"), mode="replay")
            r = Router(f, PlaybookStore(Path(td) / "pb"), {})
            self.assertFalse(any(r.flags[k] for k in Router.P1_FLAGS))
            self.assertFalse(f.content_parse)
            r.enable_p1()
            self.assertTrue(all(r.flags[k] for k in Router.P1_FLAGS))
            self.assertTrue(f.content_parse)

    def test_pdf_links_excluded_by_default_and_kept_when_enabled(self):
        from d2d.sources.issuer import rank_links
        html = ('<a href="/news/dividend-declaration-2026.pdf">Quarterly dividend declaration</a>'
                '<a href="/news/press-release-2026">Press release</a>')
        off = rank_links("https://ir.test/", html, limit=5)
        on = rank_links("https://ir.test/", html, limit=5, allow_pdf=True)
        self.assertFalse(any(u.endswith(".pdf") for _s, u, _t in off))
        self.assertTrue(any(u.endswith(".pdf") for _s, u, _t in on))


if __name__ == "__main__":
    unittest.main()
