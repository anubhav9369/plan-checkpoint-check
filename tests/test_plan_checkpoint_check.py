import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from plan_checkpoint_check import check

GOOD = {
    "plan_id": "weekly-report",
    "version": 3,
    "checkpoint": {
        "store": "postgres",
        "every_n_steps": 1,
        "max_age_seconds": 300,
        "ledger": True,
        "resume": "skip_completed",
        "versioned": True,
    },
    "steps": [
        {"id": "fetch", "irreversible": False,
         "checkpoint_before": True, "checkpoint_after": True},
        {"id": "send", "irreversible": True,
         "checkpoint_before": True, "checkpoint_after": True},
    ],
}


def variant(**cp_changes):
    plan = copy.deepcopy(GOOD)
    plan["checkpoint"].update(cp_changes)
    return plan


class CheckpointCheckTests(unittest.TestCase):
    def test_good_plan_is_resumable(self):
        verdict, findings = check(copy.deepcopy(GOOD))
        self.assertEqual(verdict, "RESUMABLE")
        self.assertEqual(findings, [])

    def test_missing_checkpoint_policy_is_unsafe(self):
        plan = copy.deepcopy(GOOD)
        del plan["checkpoint"]
        self.assertEqual(check(plan)[0], "UNSAFE")

    def test_memory_store_is_unsafe(self):
        self.assertEqual(check(variant(store="memory"))[0], "UNSAFE")

    def test_missing_store_is_unsafe(self):
        plan = variant()
        del plan["checkpoint"]["store"]
        self.assertEqual(check(plan)[0], "UNSAFE")

    def test_no_ledger_is_unsafe(self):
        self.assertEqual(check(variant(ledger=False))[0], "UNSAFE")

    def test_restart_resume_is_unsafe(self):
        self.assertEqual(check(variant(resume="restart"))[0], "UNSAFE")

    def test_unknown_resume_mode_is_review(self):
        self.assertEqual(check(variant(resume="ask"))[0], "REVIEW")

    def test_irreversible_without_checkpoint_after_is_unsafe(self):
        plan = copy.deepcopy(GOOD)
        plan["steps"][1]["checkpoint_after"] = False
        verdict, findings = check(plan)
        self.assertEqual(verdict, "UNSAFE")
        self.assertTrue(any("second time" in m for _, m in findings))

    def test_irreversible_without_checkpoint_before_is_unsafe(self):
        plan = copy.deepcopy(GOOD)
        del plan["steps"][1]["checkpoint_before"]
        self.assertEqual(check(plan)[0], "UNSAFE")

    def test_duplicate_step_ids_are_unsafe(self):
        plan = copy.deepcopy(GOOD)
        plan["steps"][1]["id"] = "fetch"
        self.assertEqual(check(plan)[0], "UNSAFE")

    def test_infrequent_checkpoints_are_review(self):
        self.assertEqual(check(variant(every_n_steps=10))[0], "REVIEW")

    def test_zero_every_n_steps_is_unsafe(self):
        self.assertEqual(check(variant(every_n_steps=0))[0], "UNSAFE")

    def test_bool_every_n_steps_is_unsafe(self):
        self.assertEqual(check(variant(every_n_steps=True))[0], "UNSAFE")

    def test_stale_checkpoint_age_is_review(self):
        self.assertEqual(check(variant(max_age_seconds=86400))[0], "REVIEW")

    def test_unversioned_checkpoint_is_review(self):
        self.assertEqual(check(variant(versioned=False))[0], "REVIEW")

    def test_examples_match_their_names(self):
        base = os.path.join(os.path.dirname(__file__), "..", "examples")
        with open(os.path.join(base, "resumable-plan.json")) as f:
            self.assertEqual(check(json.load(f))[0], "RESUMABLE")
        with open(os.path.join(base, "unsafe-plan.json")) as f:
            self.assertEqual(check(json.load(f))[0], "UNSAFE")


if __name__ == "__main__":
    unittest.main()
