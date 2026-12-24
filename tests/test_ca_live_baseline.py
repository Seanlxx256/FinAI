import unittest

from tools.run_ca_live_baseline import DEFAULT_BUDGETS, GROUNDTRUTH, SNAPSHOT, build_plan


class LiveBaselinePlanTests(unittest.TestCase):
    def test_plan_covers_all_229_references_as_229_tasks(self):
        tasks, refs, mapping = build_plan(SNAPSHOT, GROUNDTRUTH)
        self.assertEqual(len(tasks), 229)
        self.assertEqual(len(refs), 229)
        self.assertEqual(len(mapping), 229)
        self.assertEqual(set(mapping), {str(r["reference_id"]) for r in refs})
        self.assertEqual(len({t["task_id"] for t in tasks}), 229)
        self.assertEqual(len({t["case"] for t in tasks}), 229)
        # The plan carries only evaluation-unit metadata, never predictions.
        for t in tasks:
            self.assertNotIn("predictions", t)
            self.assertNotIn("prediction", t)
            self.assertNotIn("fields", t)

    def test_limit_keeps_plan_and_mapping_consistent(self):
        tasks, refs, mapping = build_plan(SNAPSHOT, GROUNDTRUTH, limit=3)
        self.assertEqual(len(tasks), 3)
        self.assertEqual(len(refs), 3)
        self.assertEqual(set(mapping), {str(r["reference_id"]) for r in refs})
        self.assertEqual(set(mapping.values()), {t["task_id"] for t in tasks})

    def test_task_id_filter_selects_exact_targets(self):
        tasks, refs, mapping = build_plan(
            SNAPSHOT, GROUNDTRUTH, task_ids={"219_MGN_2026-12-14", "220_TJGC_2026-10-14"})
        self.assertEqual({t["task_id"] for t in tasks}, {"219_MGN_2026-12-14", "220_TJGC_2026-10-14"})
        self.assertEqual({r["reference_id"] for r in refs}, set(mapping))
        with self.assertRaises(ValueError):
            build_plan(SNAPSHOT, GROUNDTRUTH, task_ids={"not-a-task"})

    def test_default_budgets_match_full_229_retest(self):
        self.assertEqual(DEFAULT_BUDGETS["model_calls_per_case"], 8)
        self.assertEqual(DEFAULT_BUDGETS["model_tokens_per_case"], 60000)
        self.assertEqual(DEFAULT_BUDGETS["research_actions"], 4)
        self.assertEqual(DEFAULT_BUDGETS["research_plans"], 2)
        self.assertEqual(DEFAULT_BUDGETS["research_seconds"], 30)
        self.assertEqual(DEFAULT_BUDGETS["process_timeout"], 240)


if __name__ == "__main__":
    unittest.main()
