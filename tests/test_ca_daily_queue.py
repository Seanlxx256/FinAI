import json
from pathlib import Path

from tools.build_ca_daily_queue import build
from tools.evaluate_ca_daily_small import followup_document_matches

ROOT = Path(__file__).resolve().parents[1]


def test_daily_shadow_queue_contains_runtime_inputs_only(tmp_path):
    manifest = build(ROOT / "data/ca-lifecycle-groundtruth-v1.4-daily-support-01.json", tmp_path / "config")
    jobs = json.loads((tmp_path / "config/runtime-jobs.json").read_text(encoding="utf-8"))
    policy = json.loads((tmp_path / "config/policy.json").read_text(encoding="utf-8"))
    queue = json.loads((tmp_path / "config/queue.json").read_text(encoding="utf-8"))
    assert manifest["event_count"] == 9
    assert len(jobs) == 9
    assert all(set(job) == {"ticker", "start", "end"} for job in jobs)
    runtime_text = (tmp_path / "config/runtime-jobs.json").read_text(encoding="utf-8")
    assert "ex_date" not in runtime_text and "source_url" not in runtime_text
    assert policy["daily"]["exchange_notices"] is True
    assert "exchange_official" in policy["allowed_sources"]
    assert "www.miaxglobal.com" in policy["exchange_hosts"]
    assert manifest["runtime_inputs_contain_gt_fields_or_answer_urls"] is False
    assert queue["dataset_status"] == "review_candidate_not_frozen"
    assert queue["runtime_inputs_contain_gt"] is False


def test_occ_memo_number_is_an_equivalent_followup_source():
    follow = {"source_url": "https://infomemo.theocc.com/infomemos?number=54300"}
    assert followup_document_matches(
        {"url": "https://www.miaxglobal.com/sites/default/files/alert-files/SIGA_Dividend__54300.pdf"},
        follow,
    )
    assert not followup_document_matches(
        {"url": "https://www.miaxglobal.com/sites/default/files/alert-files/OTHER__54301.pdf"},
        follow,
    )
