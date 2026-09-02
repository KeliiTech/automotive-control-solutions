# ACS Telegram Reporting Protocol

## Purpose

ACS work is not considered observable merely because a worker claims completion. Every milestone must produce a Telegram-visible handoff and a verifiable artifact/test reference.

## Required worker report

Each worker reports to Kingpin through the Operations Kanban handoff, and Kingpin reports the milestone through the designated Telegram channel. The report must include:

- task ID and worker/profile;
- exact files changed or `CHANGES_MADE:NONE`;
- exact artifact paths;
- commands actually run;
- raw pass/fail result and counts;
- current status: implemented, tested, integrated, deployed, live-verified, or user-accepted;
- limitations and blockers;
- next bounded task ID;
- whether owner interaction is required.

## No unsupported completion claims

“Built,” “working,” “connected,” “deployed,” and “accepted” are separate claims. A Telegram report must not claim a stronger state than the evidence supports.

## Autonomous loop

```text
worker implements
  -> worker posts evidence to Kanban
  -> Kingpin reads back artifacts/tests
  -> Kingpin posts Telegram-visible review
  -> Kingpin assigns one next task
  -> next worker reports again
```

## Owner interruption rule

Routine next-step decisions remain autonomous. Contact the owner only for an explicit permission gate, credential interaction, safety decision, or scope decision that cannot be resolved from the project contract.
