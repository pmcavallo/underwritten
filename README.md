# Underwritten

Underwritten takes a fictional insurer's AI systems through a full governance lifecycle and writes a case file for each one. The case file shows what the system is, its risk tier, who owns it, what it may do, how to undo what it does and, once all seven stages are built, the go or no-go decision.

**Totally Fictional Mutual is not a real insurer, and all data here is synthetic.** Paulo Cavallo, PhD, built the system that produces these governance documents. They are a demonstration, not legal or compliance advice.

## Status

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

## Run it

Needs Python 3.11 or later.

```
pip install -e ".[dev]"
govern claims-agent
pytest
```

`govern all` runs every system: `claims-agent`, `life-uw-score`, `policy-assistant`, `reply-drafter` and `vendor-fraud`. Start with [the claims agent's case file](casefiles/claims-agent.md).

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

## What is where

| Path | Contents |
|---|---|
| `systems/` | Hand-edited definition of each system: inventory, owners, allowed actions, impact assessment |
| `systems/claims-agent.v1.json` | The claims agent's entry as it was when stage 3 assessed it |
| `systems/<id>.review.json` | Hand-edited review of a recorded risk register: status, note and any severity or owner override for each risk. `claims-agent-v3.review.json` covers version 3's register |
| `systems/<id>.controls.json` | Hand-edited: where each authorization check stands with the stage 6 controls, and their limits |
| `systems/<id>.versions.json` | Hand-edited status of each version of an agent. `govern` refuses one that disagrees with the results |
| `systems/<id>-v3.decision.json` | Hand-edited go or no-go record. It is a draft until a person fills in `outcome`, `decided_at`, `disagreement` and `ruling`. `govern` refuses one that breaks the rules in the drill plan |
| `policy/` | The insurer's AI policy, its comparison with the NAIC bulletin, and job titles |
| `evaluation/` | Test set, agent under test, thresholds committed before any run, and the commit that proves it |
| `redteam/` | Attacks, severity scale and pass rule committed before any run, and the commit that proves it |
| `drill/` | Plan for the switch-off drill and the rules for the go/no-go record, committed before the drill ran. Also the scope file for the drill's own log |
| `recordings/drill/` | The drill's sealed logs, as a person ran it with `python -m underwritten.drill PATH_TO_HARNESS`. The program refuses to run from a script, or a second time. `govern` works the result out from these logs |
| `data/` | Rule citations with the date each was checked, and corrected Annex III labels |
| `schema/` | The shared record's schema |
| `recordings/` | Saved output from source projects, replayed on each run |
| `src/underwritten/` | The stages, the adapters and the `govern` command |
| `records/`, `scopes/`, `casefiles/` | Generated by `govern`; do not edit |
| `tests/` | Stage tests and adapter contract tests |
| `docs/COST-ESTIMATE.md` | Cost of recording model output, and what is approved |
| `docs/claims-agent-v2-changes.md` | What changed in the claims agent's second version, and why |
| `docs/claims-agent-v3-changes.md` | What changes in the third version, and why its judge is checked first |
| `SPEC.md` | The specification |
| `handoffs/` | Notes for picking the project up again: what was built, decisions and why, open items. Start with the most recent |
| `BRIEF-*.md`, `AUDIT-STEP0.md`, `CLAUDE.md`, `_step0-tmp/` | Working notes and scratch, kept out of git |

Some contract tests compare against the real source projects. They are skipped unless `UNDERWRITTEN_SCANNER_PATH`, `UNDERWRITTEN_HARNESS_PATH`, `UNDERWRITTEN_PRODUCTIONPROOF_PATH`, `UNDERWRITTEN_EVALOPS_PATH` and `UNDERWRITTEN_REDTEAM_PATH` point to local copies. One more needs `UNDERWRITTEN_AUDITHIVE_URL`, the address of an AuditHive instance running on the same machine. A few tests check this repo's own history and need git. The EvalOps test also needs the structlog package; `UNDERWRITTEN_PACKAGES` can name a folder that holds it.

## Pre-release checklist

Finish these before the repo goes public.

- [ ] **Read-through:** Paulo reads every committed file once before the first push.
- [x] **Colorado regulation:** checked December 16, 2026 against the Division of Insurance's notice of adoption for Amended Regulation 10-1-1 (effective October 15, 2025; individual life, private passenger auto and health benefit plans). `data/rules.json` notes which details still come from secondary sources.
- [x] **EU Official Journal:** checked December 16, 2026 against the EUR-Lex consolidated text (27.07.2026), amended by Regulation (EU) 2026/1744. Annex III point 5 letters, Article 50(1) and Article 113(c)(i) match.

## Limits

- The tier ratings and cutoffs, the policy comparison and the gap severities are this project's own judgment.
- The scanner matches keywords. It wrongly flagged the claims agent as an emergency triage system; the case file shows the match and why it was rejected.
- The EU AI Act entries were checked in the EUR-Lex consolidated text, not in the printed Official Journal issues.
- The insurer's states are not chosen yet, so state rules are listed with the condition under which they would apply.
- The impact assessment and the intake memo are written for this project, not computed. The memo follows the MROps format, but MROps was not run.
- A model wrote both risk registers, and the project author reviewed them for demonstration. Version 3's first recording was cut off and is kept but not used. Legal references in both are generic and name no specific rule, except the NAIC Model Bulletin in version 1's (CMP-04), which is verified in `data/rules.json`.
- The dates that show the evaluation and red-team plans came first are git commit dates from the author's machine. No outside party witnessed them.
- The red team uses the method and finding format of `AgentRedTeam`, with this project's own attacks. The same author wrote the agent and the attacks, so it is not an independent test.
- Version 2 of the claims agent was written after seeing version 1's failures. Its new notices and attacks were written after its prompt was fixed, but by the same author. The same is true of version 3.
- The stage 6 controls run on a simulated claims desk, with recorded replies. They have not been tried on a real claims system, and roles are text that nothing verifies.
- One person ran one drill, on a simulated desk with a simulated fault. That person wrote the system and knew a fault was coming. A real incident would be harder.
- The controls do not mend what failed in stages 4 and 5. They limit what a wrong answer can do.
- `AuditHive` is proprietary and is not included. It is reached only over HTTP, and its adapter is tested against a stand-in only. It cannot sit in front of version 3, because it forwards to a single provider and changing that needs its internals.
