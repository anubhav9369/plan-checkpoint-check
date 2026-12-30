#!/usr/bin/env python3
"""Check an inspectable agent plan can resume safely after a crash.

A long-running plan that restarts from step one can repeat side effects.
This checker requires a declared checkpoint policy and verifies:

- checkpoints are durable (not in-memory only) and written often enough
- a completed-step ledger records which steps already ran
- irreversible steps are checkpointed before *and* after they run, so a
  resume can tell "never started" from "already done"
- resume skips completed steps instead of re-executing them
- the checkpoint carries a plan version, so a resumed run cannot silently
  continue a different plan than the one that was approved

Plan format (JSON):
{
  "plan_id": "deploy-report",
  "version": 3,
  "checkpoint": {
    "store": "postgres",            # durable store name, not "memory"
    "every_n_steps": 1,             # checkpoint at least this often
    "max_age_seconds": 300,         # oldest acceptable checkpoint on resume
    "ledger": true,                 # completed-step ledger kept
    "resume": "skip_completed",     # or "restart" (flagged)
    "versioned": true               # checkpoint stores the plan version
  },
  "steps": [
    {"id": "fetch", "irreversible": false,
     "checkpoint_before": true, "checkpoint_after": true},
    {"id": "send", "irreversible": true,
     "checkpoint_before": true, "checkpoint_after": true}
  ]
}

Verdicts: RESUMABLE (exit 0), REVIEW (exit 1), UNSAFE (exit 2).
Usage errors exit 3.
"""
import json
import sys

VOLATILE_STORES = {"memory", "in-memory", "in_memory", "ram", "none", ""}
MAX_EVERY_N_STEPS = 5
MAX_CHECKPOINT_AGE_SECONDS = 3600


def check(plan):
    """Return (verdict, findings) where findings are (severity, message)."""
    findings = []

    def block(msg):
        findings.append(("BLOCK", msg))

    def warn(msg):
        findings.append(("WARN", msg))

    if not isinstance(plan, dict):
        return "UNSAFE", [("BLOCK", "plan must be a JSON object")]

    steps = plan.get("steps")
    if not isinstance(steps, list) or not steps:
        block("plan has no steps to checkpoint")
        steps = []

    ids = [s.get("id") for s in steps if isinstance(s, dict)]
    if len(ids) != len(set(ids)):
        block("duplicate step ids make a completed-step ledger ambiguous")
    if any(not i for i in ids):
        block("every step needs an id for the ledger")

    cp = plan.get("checkpoint")
    if not isinstance(cp, dict):
        block("no checkpoint policy declared; a crash restarts from step one")
        cp = {}

    store = str(cp.get("store", "")).strip().lower()
    if store in VOLATILE_STORES:
        block(f"checkpoint store {store or '(missing)'!r} is not durable")

    every = cp.get("every_n_steps")
    if not isinstance(every, int) or isinstance(every, bool) or every < 1:
        block("checkpoint.every_n_steps must be a positive integer")
    elif every > MAX_EVERY_N_STEPS:
        warn(f"checkpoint every {every} steps; up to {every - 1} steps "
             "of work can be repeated after a crash")

    age = cp.get("max_age_seconds")
    if age is None:
        warn("no max_age_seconds; a stale checkpoint could resume old state")
    elif not isinstance(age, (int, float)) or isinstance(age, bool) or age <= 0:
        block("checkpoint.max_age_seconds must be positive")
    elif age > MAX_CHECKPOINT_AGE_SECONDS:
        warn(f"checkpoint may be {int(age)}s old on resume; "
             "state may no longer match the world")

    if cp.get("ledger") is not True:
        block("no completed-step ledger; resume cannot know what already ran")

    resume = cp.get("resume")
    if resume == "restart":
        block("resume restarts from step one, repeating completed side effects")
    elif resume != "skip_completed":
        warn(f"resume mode {resume!r} is not 'skip_completed'")

    if cp.get("versioned") is not True:
        warn("checkpoint does not store the plan version; a resumed run "
             "could continue a different plan than the approved one")
    if "version" not in plan:
        warn("plan has no version to store in the checkpoint")

    for step in steps:
        if not isinstance(step, dict):
            block("each step must be an object")
            continue
        sid = step.get("id", "?")
        if step.get("irreversible"):
            if step.get("checkpoint_before") is not True:
                block(f"irreversible step {sid!r} has no checkpoint before it; "
                      "a crash mid-step leaves its state unknown")
            if step.get("checkpoint_after") is not True:
                block(f"irreversible step {sid!r} has no checkpoint after it; "
                      "resume may execute it a second time")
        elif step.get("checkpoint_after") is not True and every == 1:
            warn(f"step {sid!r} does not checkpoint after completion")

    if any(sev == "BLOCK" for sev, _ in findings):
        return "UNSAFE", findings
    if findings:
        return "REVIEW", findings
    return "RESUMABLE", findings


def main(argv):
    if len(argv) != 2:
        print("usage: plan_checkpoint_check.py <plan.json>", file=sys.stderr)
        return 3
    try:
        with open(argv[1], encoding="utf-8") as f:
            plan = json.load(f)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read plan: {exc}", file=sys.stderr)
        return 3
    verdict, findings = check(plan)
    for severity, message in findings:
        print(f"{severity}: {message}")
    print(verdict)
    return {"RESUMABLE": 0, "REVIEW": 1, "UNSAFE": 2}[verdict]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
