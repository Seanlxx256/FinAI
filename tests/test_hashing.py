import tempfile
import unittest
from pathlib import Path

from d2d.hashing import sha256_crlf_text, sha256_text_matches


class HashingTests(unittest.TestCase):
    def test_text_hash_accepts_lf_and_crlf_representations(self):
        with tempfile.TemporaryDirectory() as td:
            lf = Path(td) / "lf.json"
            crlf = Path(td) / "crlf.json"
            lf.write_bytes(b'{"a": 1}\n{"b": 2}\n')
            crlf.write_bytes(b'{"a": 1}\r\n{"b": 2}\r\n')
            h_lf = sha256_text_matches(lf, sha256_crlf_text(lf))
            self.assertTrue(h_lf)
            # The Windows-generated digest is reproducible from the LF checkout.
            self.assertTrue(sha256_text_matches(lf, sha256_crlf_text(crlf)))
            self.assertTrue(sha256_text_matches(crlf, sha256_crlf_text(lf)))
            self.assertEqual(sha256_crlf_text(lf), sha256_crlf_text(crlf))

    def test_tampered_hash_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.json"
            p.write_bytes(b'{"a": 1}\n')
            self.assertFalse(sha256_text_matches(p, "0" * 64))
            p.write_bytes(b'{"a": 2}\n')
            self.assertTrue(sha256_text_matches(p, __import__("hashlib").sha256(p.read_bytes()).hexdigest()))


if __name__ == "__main__":
    unittest.main()
