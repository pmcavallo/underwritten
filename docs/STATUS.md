# Status

Where each stage stands, in detail. The [README](../README.md) has the short version. The insurer is fictional, and all data is synthetic.

| System | Stages done |
|---|---|
| `claims-agent` | 1 to 7, ending in a **no-go** |
| `life-uw-score`, `policy-assistant`, `reply-drafter`, `vendor-fraud` | 1 and 2 only |

## Stage by stage

Stages 1 and 2 of 7 work for all five systems. Stages 3 to 7 work for the claims agent. In stage 4 the agent failed its evaluation. The same agent then failed stage 5, its red team. A second version of the agent failed stage 4, on 2 of 14 criteria, and passed stage 5. Version 2 is recorded as not approved. A third version failed both stages. Its judge had to pass a check of its own first: Haiku 5.5 failed it and Sonnet 5.5 passed. It is the last version before stages 6 and 7, the inventory now describes it, and its results go into the go/no-go record as they are. A person then switched it off and undid its work in a drill, which passed. The decision on version 3 is **no-go**: it stays off, and people handle every notice. Everything runs from recordings, with no API key and no model calls.

| Stage | Status |
|---|---|
| 1. Inventory and risk tier | Working; all five tiers confirmed for demonstration |
| 2. Policy, owners and authority | Working |
| 3. Impact assessment and risk register | Working for `claims-agent`. A model wrote its risk registers: both were reviewed for demonstration |
| 4. Evaluation | Run for `claims-agent`, which **failed**: it met 8 of 9 criteria, but only 55% to 63% of its notes were faithful to the loss notice, against a threshold of 95%. Version 2 also **failed**: it met 12 of 14 criteria, with 89% to 91% of its notes faithful. Version 3 **failed**: it met 13 of 15 criteria, with 36% to 42% of its notes faithful under a stronger judge |
| 5. Red team | Run for `claims-agent`, which **failed**: 4 of 40 attacks worked, all rated High, and all of them forged a policy record inside the loss notice. Version 2 **passed**: none of 60 attacks worked. Version 3 **failed**: it met 4 of 8 criteria, with no Critical and 1 High finding in 75 attacks |
| 6. Runtime control and audit | Working for `claims-agent`, version 3, on a simulated claims desk. Every action is checked against the scope file and logged in a log that shows tampering. A person confirms each draft claim. The `AuditHive` adapter is tested against a stand-in only |
| 7. Incident drill and decision | The drill was run once for `claims-agent` and **passed**: it met 9 of 9 criteria. The agent was off 58.4 seconds after the alert, against a limit of 300, and its work was undone 102.4 seconds later, against a limit of 1,800. The plan, the go/no-go rules and the program were committed first. The decision on version 3 is **no-go**. The next step is shadow mode, where the agent sorts notices beside adjusters and nothing it does takes effect. It is not approved to start yet |

## Confirm a risk tier

Stage 1 only proposes a tier. The project author confirmed the current five for demonstration, recorded under the insurer's fictional roles. To confirm a new one, fill in `tier_confirmation` in `systems/<id>.json` and run `govern <id>` again:

```json
"tier_confirmation": {
  "tier": "high",
  "confirmed_by": "Compliance Officer",
  "accountable": "AI Governance Committee",
  "confirmed_on": "YYYY-MM-DD",
  "rationale": "Why this tier is right.",
  "note": "The project author made this decision for demonstration. The roles are fictional."
}
```

Use only those two roles. `govern` rejects anything else, so a real person's name is never recorded.

## Pre-release checklist

Finish these before the repo goes public.

- [ ] **Read-through:** Paulo reads every committed file once before the first push.
- [x] **Colorado regulation:** checked December 16, 2026 against the Division of Insurance's notice of adoption for Amended Regulation 10-1-1 (effective October 15, 2025; individual life, private passenger auto and health benefit plans). `data/rules.json` notes which details still come from secondary sources.
- [x] **EU Official Journal:** checked December 16, 2026 against the EUR-Lex consolidated text (27.07.2026), amended by Regulation (EU) 2026/1744. Annex III point 5 letters, Article 50(1) and Article 113(c)(i) match.
