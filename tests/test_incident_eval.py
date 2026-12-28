import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from tools.run_incident_tasks import evaluate


class IncidentEvaluateTests(unittest.TestCase):
    def test_multiple_amount_suggestions_are_alternatives(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            conn = sqlite3.connect(case / "events.sqlite")
            conn.execute("CREATE TABLE discovery_candidate (ticker TEXT, metadata TEXT)")
            meta = {
                "accession": "0000200406-26-000197",
                "publication_date": "2026-10-21",
                "field_suggestions": [
                    {"field": "distribution_amount", "value": "1.34"},
                    {"field": "distribution_amount", "value": "3.98"},
                    {"field": "record_date", "value": "2026-11-24"},
                    {"field": "pay_date", "value": "2026-12-08"},
                ],
            }
            conn.execute("INSERT INTO discovery_candidate VALUES (?,?)", ("JNJ", json.dumps(meta)))
            conn.commit(); conn.close()
            incident = {"ticker": "JNJ", "core": {"announcement_date": "2026-10-21", "amount_per_share": "1.34",
                                                  "record_date": "2026-11-24", "payment_date": "2026-12-08"},
                        "optional": {}}
            ok, got, missing, opt = evaluate(case, incident)
            self.assertTrue(ok, (missing, got))
            self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
