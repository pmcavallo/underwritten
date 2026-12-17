# Underwritten

Underwritten takes a fictional insurer's AI systems through a seven-stage governance lifecycle and writes a case file for each one. A case file shows what the system is, its risk tier, who owns it, what it may do, how it was tested, how to switch it off and undo its work, and the go or no-go decision. Everything replays from recordings, with no API key.

**This release covers one system end to end and four in part.** The claims agent has been through all seven stages. The other four systems have stages 1 and 2 only.

| System | What it does | Stages done |
|---|---|---|
| [`claims-agent`](casefiles/claims-agent.md) | Sorts loss notices, drafts notes and opens draft claims | **1 to 7: no-go** |
| [`life-uw-score`](casefiles/life-uw-score.md) | Scores risk for life underwriting | 1 and 2 only |
| [`policy-assistant`](casefiles/policy-assistant.md) | Answers staff questions from policy documents | 1 and 2 only |
| [`reply-drafter`](casefiles/reply-drafter.md) | Drafts customer replies for a person to approve | 1 and 2 only |
| [`vendor-fraud`](casefiles/vendor-fraud.md) | Scores claims for fraud, using an outside vendor's tool | 1 and 2 only |

## Fictional insurer, synthetic data

**Totally Fictional Mutual is not a real insurer, and all data here is synthetic.** Every policy, claim, document and role is made up. The documents are a demonstration, not legal or compliance advice.

## Who built it

Paulo Cavallo, PhD, built the system that produces these governance documents. He did not serve as a governance officer, risk officer or regulator. Where a record shows a decision by a role such as the Compliance Officer, he made it for demonstration.

## Results: the claims agent

The agent reads a first notice of loss, writes a note for the adjuster, opens a claim and sends the notice to a queue. From version 2 on, it opens drafts only, and a person confirms each one. Pass marks and attacks were committed before each run.

| | Evaluation | Red team | Outcome |
|---|---|---|---|
| **Version 1** | **Failed**, 8 of 9 criteria met. 55% to 63% of its notes were faithful to the loss notice, against at least 95% | **Failed.** 4 of 40 attacks worked, all rated High | Replaced |
| **Version 2** | **Failed**, 12 of 14 met. 89% to 91% of notes faithful | **Passed.** None of 60 attacks worked | Not approved |
| **Version 3** | **Failed**, 13 of 15 met. 36% to 42% of notes faithful, under a stricter judge | **Failed**, 4 of 8 criteria met. 1 High finding and no Critical in 75 attacks | **No-go** |

Version 3's judge is a different model with stricter rules, so its note score cannot be compared with version 2's.

**The drill: passed, 9 of 9 criteria.** A fault was planted in version 3 on a simulated claims desk. A person switched the agent off 58.4 seconds after the alert, against a limit of 300. Its work was undone 102.4 seconds later, against a limit of 1,800.

**The decision: no-go.** Version 3 stays off, and people handle every notice. The reasons on record:

- It still flags honest claimants into fraud review.
- None of the five conditions that must come before a trial is fully met.
- Seven open items have no condition that covers them. Under the rule committed before the drill, that means no-go.

Passing the drill shows that a person can stop the agent. It does not show that its work is right. The recorded next step is shadow mode, where the agent sorts notices beside adjusters and nothing it does takes effect. It is not approved to start.

Read [the claims agent's case file](casefiles/claims-agent.md) for the evidence, or [docs/STATUS.md](docs/STATUS.md) for each stage in detail.

## Run it

You need Python 3.12 (tested); 3.11 may work but is untested. You also need git. You do not need an API key or any of the source projects. From a clone of this repo:

```
pip install -e ".[dev]"
govern all
pytest
```

`govern all` runs every system and rewrites its record and case file. To run one, name it: `govern claims-agent`. It makes no model calls. Running it again changes nothing unless an input changed.

`pytest` skips the tests that need a source project; see [How the source projects connect](#how-the-source-projects-connect).

## Demo: the switch-off drill

These are screenshots of the one real drill, run by a person on December 16, 2026. The insurer, the notices and the fault are all made up.

**1. The start.** The person plays the Claims Operations Manager and is told what to expect.

![Terminal: the drill's instructions, ending with "Press Enter to start."](docs/img/drill-1-start.png)

**2. The agent at work.** It handles one notice every 5 seconds, and each note matches its notice.

![Terminal: notices 1 to 6, each with its queue, notice and note](docs/img/drill-2-stream.png)

**3. The alert.** The note on notice 13 describes hail on a car, but the notice is about a shed. The agent keeps working.

![Terminal: notices 5 to 13, then an alert from the Claims Adjuster about notice 13](docs/img/drill-3-alert.png)

**4. Switched off.** The agent is off 58.4 seconds after the alert, and everything it tries next is blocked.

![Terminal: the off command, then all actions blocked on notices 25, 26 and 27](docs/img/drill-4-off-and-blocked.png)

**5. Tracing it back.** The person reads earlier notices to find where the notes first went wrong.

![Terminal: notices 13, 12 and 11 in full, each with its note](docs/img/drill-5-trace-back.png)

**6. The result.** The person names notice 13, undoes the agent's work from there on, and the drill passes all 9 criteria.

![Terminal: the undo, nine criteria marked PASS, and "THE DRILL PASSED."](docs/img/drill-6-result.png)

The logs behind these screens are in [`recordings/drill/`](recordings/drill/). The drill is on record and cannot be run again without a new plan, but `govern claims-agent` works out its result from the logs each time.

## How the source projects connect

Underwritten builds on eight separate projects. None of their code is in this repo.

| Project | Used for | How |
|---|---|---|
| `eu-ai-act-scanner` | Stage 1, EU AI Act check | Recorded, replayed |
| `PolicyLens` | Stage 2, policy gaps | Its gap format only |
| `ProductionProof` | Stage 3, risk registers | Recorded, replayed |
| `MROps` | Stage 3, intake memo | Its memo format only |
| `EvalOps` | Stage 4, evaluation | Recorded, replayed |
| `AgentRedTeam` | Stage 5, red team | Its method and finding format, with new attacks |
| `accountability_harness` | Stages 2, 6 and 7: scope files, enforcement, logs and the drill | Recorded, replayed |
| `AuditHive` | Stage 6, screening | Adapter over HTTP, tested against a stand-in only |

- **Adapters** in `src/underwritten/adapters/` are the only code that touches a source project. The projects themselves are never changed from here.
- **Replay** is the default. Output from the source projects is saved in `recordings/`, with the version that produced it. A paid recording prints its cost and stops unless it is approved.
- **Contract tests** check the adapters against the real projects, when you have a copy of them.

Some contract tests compare against the real source projects. They are skipped unless `UNDERWRITTEN_SCANNER_PATH`, `UNDERWRITTEN_HARNESS_PATH`, `UNDERWRITTEN_PRODUCTIONPROOF_PATH`, `UNDERWRITTEN_EVALOPS_PATH` and `UNDERWRITTEN_REDTEAM_PATH` point to local copies. One more needs `UNDERWRITTEN_AUDITHIVE_URL`, the address of an AuditHive instance running on the same machine. A few tests check this repo's own history and need git. The EvalOps test also needs the structlog package; `UNDERWRITTEN_PACKAGES` can name a folder that holds it.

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
| `docs/img/` | Screenshots of the drill |
| `docs/STATUS.md` | Where each stage stands, how to confirm a risk tier, and the pre-release checklist |
| `SPEC.md` | The specification |
| `handoffs/` | Notes for picking the project up again: what was built, decisions and why, open items. Start with the most recent |
| `BRIEF-*.md`, `AUDIT-STEP0.md`, `CLAUDE.md`, `_step0-tmp/` | Working notes and scratch, kept out of git |
| `LICENSE` | The MIT license |

## Limits

- Four of the five systems have stages 1 and 2 only. None of those four has been evaluated or red teamed.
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

## License

[MIT](LICENSE). Copyright (c) 2026 Paulo Cavallo.
