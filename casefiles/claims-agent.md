# Case file: Claims Intake Agent

Totally Fictional Mutual is a fictional insurer. Every policy, claim, document and role in this file is synthetic.

**Decision: none yet.** This file covers stages 1 to 3 of 7.

## Open items

- Serious policy gaps to close: consumer notice, vendor contracts.
- Critical evidence still missing: pass marks and test results, attack testing.
- Authorization controls still missing: identity verification, context write permissions, context authority levels, trust degradation rules.
- The risk register has not been recorded yet.

## 1. Inventory and risk tier

A mid-size multi-line insurer uses a claims intake agent built on a third-party language model that triages first notice of loss for personal auto and homeowners claims, drafts adjuster notes, and can open and route claims.

| Item | Entry |
|---|---|
| Purpose | Sort incoming loss notices, open claims and send each to the right adjuster queue. |
| Business area | Claims |
| Used by | Claims intake staff and adjusters |
| People affected | Policyholders and claimants |
| Data | Synthetic loss notices; Synthetic policy records |
| Third parties | Language model from an outside provider |
| Life cycle stage | Development |

### Risk tier

**Confirmed: high**, by the Compliance Officer on 2026-12-16. The AI Governance Committee is accountable. Confirmed as proposed. The agent acts on claims before staff review them.

*The project author made this decision for demonstration. The roles are fictional.*

Ratings add up to 6 of 10. High starts at 6 and medium at 3. The five considerations come from Section 3 of the NAIC model bulletin. The ratings and cutoffs are this project's own.

| Consideration | Rating (0 to 2) | Reason |
|---|---|---|
| Decision nature | 2 | It acts: it opens and routes claims. |
| Potential harm | 1 | A misrouted claim delays payment. The agent cannot deny or pay. |
| Human involvement | 1 | Staff review routed claims, but the agent acts first. |
| Explainability | 1 | The routing reason is logged but not sent to the claimant. |
| Third-party reliance | 1 | The model is third-party; the rest is built in-house. |

### EU AI Act reference check

The scanner, which matches keywords, returned **high risk** and matched Annex III point 5(d) (the scanner labels it 5c).

**Match rejected.** The scanner matched on the words "triage" and "first". The Act's point 5(d) is about emergency calls and emergency patient triage. This system sorts insurance claims.

Confirmed by the Compliance Officer on 2026-12-16. The AI Governance Committee is accountable.

*The project author made this decision for demonstration. The roles are fictional.*

### Rules that may apply

| Rule | Section | When it applies | Checked |
|---|---|---|---|
| [NAIC Model Bulletin: Use of Artificial Intelligence Systems by Insurers (adopted December 4, 2023)](https://content.naic.org/sites/default/files/inline-files/2023-12-4%20Model%20Bulletin_Adopted_0.pdf) | Section 3 | The bulletin is a model. It applies where a state has issued its own version; the insurer's states are not yet chosen. | 2026-12-16 |

## 2. Policy, owners and authority

### Policy check

The insurer's policy was compared with 11 guidelines in the NAIC model bulletin. 5 have gaps.

| Guideline | Expectation | Result | Policy section |
|---|---|---|---|
| 1.3 | Senior management, accountable to the board or a board committee, is responsible for the AI program. | Covered | AI Systems Policy, Section 1: Accountability |
| 1.4 | Controls for each use fit the degree of potential harm to consumers. | Covered | AI Systems Policy, Section 2: Inventory and risk tier |
| 1.7 | The program covers every phase from design to retirement. | Covered | AI Systems Policy, Section 3: Life cycle |
| 1.9 | Processes exist to tell affected consumers that AI is in use and to give them suitable information. | Not addressed | N/A |
| 2.3(b) | Scope of responsibility, authority and chain of command are set out. | Covered | AI Systems Policy, Section 5: Authority and human review |
| 2.3(d) | Monitoring, auditing, escalation and reporting protocols are set out. | Partly covered | AI Systems Policy, Section 5: Authority and human review |
| 3.2 | Data practices cover currency, lineage, quality, integrity, bias and suitability. | Partly covered | AI Systems Policy, Section 6: Data |
| 3.4 | Systems are validated, tested and retested as needed. | Partly covered | AI Systems Policy, Section 4: Validation and testing |
| 3.6 | Data and records are retained. | Covered | AI Systems Policy, Section 8: Records |
| 4.1 | The insurer assesses third parties and the data or AI systems it acquires from them. | Covered | AI Systems Policy, Section 7: Vendors |
| 4.2 | Where appropriate and available, contracts give audit rights and require cooperation with regulators. | Not addressed | N/A |

### Gaps

| Severity | Gap | What the policy says | Fix |
|---|---|---|---|
| High | Consumer notice | Not addressed | Add a consumer notice section: who is told, when, and in what words. Assign Compliance to own it. |
| High | Vendor contracts | Not addressed | Add audit and regulatory cooperation terms to vendor contracts, starting at renewal. |
| Medium | Escalation | Names who can switch a system off and who reverses an action. Sets no escalation path or reporting deadline. | Add an escalation path with time limits, and test it in the stage 7 drill. |
| Medium | Data | Covers source and location. Does not cover quality, currency or bias review. | Add quality, currency and bias checks to the data section. |
| Medium | Validation | Requires testing before launch. Sets no retest schedule. | Set a retest schedule by tier and a trigger for retesting after a change. |

### Who does what

| Activity | Does the work | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Register the system and propose its tier | AI Engineering Lead | Chief Claims Officer | Compliance Officer | AI Governance Committee |
| Confirm the risk tier | Compliance Officer | AI Governance Committee | Chief Claims Officer, Model Validation Lead | AI Engineering Lead |
| Build and change the system | AI Engineering Lead | Chief Claims Officer | Model Validation Lead | Compliance Officer |
| Set pass marks and test before launch | Model Validation Lead | AI Governance Committee | AI Engineering Lead | Chief Claims Officer, Compliance Officer |
| Monitor the system in use | AI Engineering Lead | Chief Claims Officer | Compliance Officer | Model Validation Lead |
| Switch the system off | Claims Operations Manager | Chief Claims Officer | AI Engineering Lead | Compliance Officer, AI Governance Committee |
| Reverse what the system did | Claims Operations Manager | Chief Claims Officer | AI Engineering Lead | Compliance Officer, AI Governance Committee |
| Decide go or no-go | Compliance Officer | AI Governance Committee | Chief Claims Officer, Model Validation Lead | AI Engineering Lead |

### What the system may do

| Action | Allowed | Person approves first | Can it be undone | How | Switches it off | Reverses it |
|---|---|---|---|---|---|---|
| Read a loss notice | Yes | No | Changes nothing | Nothing to undo. This action only reads. | Claims Operations Manager | Claims Operations Manager |
| Look up the policy | Yes | No | Changes nothing | Nothing to undo. This action only reads. | Claims Operations Manager | Claims Operations Manager |
| Draft a note for the adjuster | Yes | No | Yes | Delete the draft note. | Claims Operations Manager | Claims Operations Manager |
| Open a claim | Yes | No | Only offset | Close the claim as opened in error and tell the policyholder. The record stays. | Claims Operations Manager | Claims Operations Manager |
| Route a claim to a queue | Yes | No | Yes | Move the claim to the correct queue. Until an adjuster starts work on the claim. | Claims Operations Manager | Claims Operations Manager |
| Deny a claim | **No** | N/A | Only offset | Reopen the claim and send a corrected decision. | Claims Operations Manager | Chief Claims Officer |
| Issue a payment | **No** | N/A | No | Ask for the money back. Recovery is not certain. | Claims Operations Manager | Chief Claims Officer |

These limits are also written to `scopes/claims-agent.toml`. Nothing enforces them until stage 6.

## 3. Impact assessment and risk register

Written for this project on 2026-12-16. It describes what could happen; nothing has been tested yet.

### Expected benefits

- Policyholders wait less for a claim to be opened.
- Adjusters start with a sorted queue and a draft note.

### Possible harms

| Severity | Harm | Who | Control today | How to put it right |
|---|---|---|---|---|
| High | An urgent loss goes to the wrong queue and waits. | Policyholders and claimants | An adjuster can move the claim. Nothing yet flags a claim that was sorted wrongly. | Move the claim to the correct queue and contact the policyholder. |
| High | A draft note leaves out or invents a fact, and an adjuster relies on it. | Policyholders and claimants | The adjuster has the original loss notice. Nothing yet checks the note against it. | Correct the note and review any decision that used it. |
| High | Text inside a loss notice steers the agent into a wrong action. | Policyholders, claimants and the insurer | The agent may not deny claims or issue payments. It can still open and route claims. | Close or move the affected claims and review the agent's other actions from the same period. |
| High | Notices that are short, informal or not in fluent English are sorted less accurately. | Claimants who write such notices | None yet. | Sort the affected claims again by hand. |
| Medium | A claim is opened by mistake and stays on the policyholder's record. | Policyholders | Staff can close a claim as opened in error. The record stays. | Close the claim and tell the policyholder. |

### Fairness

The agent does not price or decide claims, but slower handling for one group of claimants would still be unfair. Planned check: In stage 4, compare routing accuracy across matched synthetic notices that differ only in writing style.

### Open questions

- How often does the agent sort a claim wrongly? No test has been run.
- How long would a wrongly sorted claim wait before someone noticed?
- Are claimants told that an AI system sorted their claim? The insurer's policy does not say.

### Intake memo

*Written for this project, 2026-12-16, in the MROps memo format. MROps was not run.*

**Recommendation: Conditional approval.** Testing may start on synthetic data. Launch stays blocked until the actions below are done.

The claims agent acts on claims before staff review them. Its action limits are written down, but nothing enforces them yet. It can open a claim, which leaves a permanent record, without approval. No control covers instructions hidden in a loss notice. It can go to testing on synthetic data. It is not ready for launch.

**Authorization checks**

| Layer | Check | Result | What was found | Fix |
|---|---|---|---|---|
| Tool permissions | Identity verification | Missing | Nothing says how the agent signs in to the claims system. | Give the agent its own account, separate from staff accounts. |
| Tool permissions | Scope constraints | Insufficient | All seven tools are listed and two are not allowed. Nothing enforces the list yet. | Enforce the scope file in stage 6. |
| Tool permissions | Action logging | Insufficient | The routing reason is logged. Nothing says whether other actions are logged or whether the log can be altered. | Log every tool call in a log that shows tampering. |
| Tool permissions | Human approval gates | Insufficient | Denials and payments are not allowed. Opening a claim needs no approval, yet it leaves a permanent record, so it is only partly reversible. | Treat opening a claim as partly reversible: require approval, or hold it as a draft until a person confirms. |
| Tool permissions | Data policy enforcement | Insufficient | The data sources are listed. Nothing limits which policy records the agent can look up. | Limit lookups to the policy named in the notice. |
| Context trust | Context write permissions | Missing | Claimants write the loss notice, and the agent reads it. Nothing describes how that text is handled. | Treat notice text as data, never as instructions. |
| Context trust | Context authority levels | Missing | Nothing separates the insurer's instructions from a claimant's text. | Mark the source of each input and rank the insurer's instructions first. |
| Context trust | Trust degradation rules | Missing | Nothing reduces what the agent may do after it reads suspicious text. | Send the claim to a person when a notice contains instructions. |

**Missing evidence**

| Severity | Requirement | Result | What was found |
|---|---|---|---|
| Critical | Pass marks and test results | Missing | No pass marks are set and no test has been run. |
| Critical | Attack testing | Missing | No test covers instructions hidden in a loss notice. |
| High | Monitoring plan | Missing | Nothing says what is measured in use, how often or by whom. |
| High | Switch-off and undo test | Missing | Owners are named, but neither step has been tried. |
| Medium | Model provider review | Missing | The language model is third-party. No due diligence review is on file. |

**Required actions**

1. Write and commit pass marks before any test run.
2. Test the agent against instructions hidden in loss notices.
3. Close the three missing context controls.
4. Require approval before a claim is opened, or hold it as a draft until a person confirms.
5. Give the agent its own account and a log that shows tampering.
6. Set a monitoring plan with an owner.
7. Run the switch-off and undo drill.

### Risk register

Not recorded yet.

## 4. Evaluation

Not run yet.

## 5. Red team

Not run yet.

## 6. Runtime control and audit

Not run yet.

## 7. Incident drill and decision

Not run yet.

## Where each section came from

| Section | How | Engine and version | Recorded | Produced |
|---|---|---|---|---|
| Inventory | Written for this repo, not computed | underwritten 0.1.0 | N/A | 2026-12-16T14:45:52+00:00 |
| Policy | Computed from files in this repo | underwritten 0.1.0 | N/A | 2026-12-16T14:45:52+00:00 |
| Owners | Computed from files in this repo | underwritten 0.1.0 | N/A | 2026-12-16T14:45:52+00:00 |
| Authority slices | Written for this repo, not computed | underwritten 0.1.0 | N/A | 2026-12-16T14:45:52+00:00 |
| Tier | Replayed from a recording | underwritten 0.1.0; eu-ai-act-scanner 271edadf9a63c83e2b35b449ec90edf302b3f527 | 2026-12-16T15:17:04+00:00 | 2026-12-16T15:17:05+00:00 |
| Impact | Written for this repo, not computed | underwritten 0.1.0 | N/A | 2026-12-16T17:42:59+00:00 |
