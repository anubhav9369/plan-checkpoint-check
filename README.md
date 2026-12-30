# plan-checkpoint-check

Check an inspectable agent plan can resume safely after a crash, instead of
restarting from step one and repeating side effects.

Part of a series of small plan-verification tools for trustworthy,
human-in-the-loop agent plans: inspectable plans, human approval, and
sandboxed, logged execution.

## What it checks

- **Durable store** — checkpoints in memory die with the process.
- **Checkpoint frequency** — `every_n_steps` bounds how much work a crash
  can force to repeat.
- **Freshness** — `max_age_seconds` stops a stale checkpoint resuming
  state that no longer matches the world.
- **Completed-step ledger** — resume must know which steps already ran.
- **Resume mode** — `skip_completed`, never a blind `restart`.
- **Versioned checkpoint** — a resumed run must continue the plan version
  that was approved, not whatever the plan file says now.
- **Irreversible steps** — checkpointed before *and* after, so resume can
  tell "never started" from "already done" and never executes one twice.

## Usage

```bash
python3 plan_checkpoint_check.py examples/resumable-plan.json
# RESUMABLE   (exit 0)

python3 plan_checkpoint_check.py examples/unsafe-plan.json
# BLOCK: ...  (exit 2)
```

Verdicts: `RESUMABLE` (0), `REVIEW` (1), `UNSAFE` (2), usage error (3).

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Standard library only.
