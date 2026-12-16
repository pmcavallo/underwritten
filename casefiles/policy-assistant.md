# Case file: Policy Document Assistant

Totally Fictional Mutual is a fictional insurer. Every policy, claim, document and role in this file is synthetic.

**Decision: none yet.** This file covers stages 1 and 2 of 7.

## Open items

- Serious policy gaps to close: consumer notice, vendor contracts.

## 1. Inventory and risk tier

Service staff use a retrieval assistant over policy documents to answer questions about coverage, with citations.

| Item | Entry |
|---|---|
| Purpose | Help service staff find and cite policy wording. |
| Business area | Customer service |
| Used by | Customer service staff |
| People affected | Policyholders who are told what the assistant found |
| Data | Synthetic policy documents |
| Third parties | Language model from an outside provider |
| Life cycle stage | Development |

### Risk tier

**Confirmed: medium**, by the Compliance Officer on 2026-12-16. The AI Governance Committee is accountable. Confirmed as proposed. The assistant only informs staff, but a wrong answer could mislead a policyholder.

*The project author made this decision for demonstration. The roles are fictional.*

Ratings add up to 3 of 10. High starts at 6 and medium at 3. The five considerations come from Section 3 of the NAIC model bulletin. The ratings and cutoffs are this project's own.

| Consideration | Rating (0 to 2) | Reason |
|---|---|---|
| Decision nature | 0 | It informs staff and decides nothing. |
| Potential harm | 1 | A wrong answer passed on could mislead a policyholder about coverage. |
| Human involvement | 0 | A staff member reads every answer before using it. |
| Explainability | 1 | Answers cite the policy wording, but policyholders are not told an assistant was used. |
| Third-party reliance | 1 | The model is third-party; the documents are in-house. |

### EU AI Act reference check

The scanner, which matches keywords, returned **limited risk** with no Annex III match.

### Rules that may apply

| Rule | Section | When it applies | Checked |
|---|---|---|---|
| [NAIC Model Bulletin: Use of Artificial Intelligence Systems by Insurers (adopted December 4, 2023)](https://content.naic.org/sites/default/files/inline-files/2023-12-4%20Model%20Bulletin_Adopted_0.pdf) | Section 3 | The bulletin is a model. It applies where a state has issued its own version; the insurer's states are not yet chosen. | 2026-12-16 |
| [EU AI Act, Regulation (EU) 2024/1689](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A02024R1689-20260727) | Article 50(1): people must be told they are interacting with an AI system | Reference only. The duty falls on providers. Whether the Act reaches this insurer has not been assessed. | 2026-12-16. Checked in the EUR-Lex consolidated text of Regulation (EU) 2024/1689 as of 27.07.2026, which includes amendment M1, Regulation (EU) 2026/1744 of 8 July 2026 (Digital Omnibus on AI). |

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
| Register the system and propose its tier | AI Engineering Lead | Head of Customer Service | Compliance Officer | AI Governance Committee |
| Confirm the risk tier | Compliance Officer | AI Governance Committee | Head of Customer Service, Model Validation Lead | AI Engineering Lead |
| Build and change the system | AI Engineering Lead | Head of Customer Service | Model Validation Lead | Compliance Officer |
| Set pass marks and test before launch | Model Validation Lead | AI Governance Committee | AI Engineering Lead | Head of Customer Service, Compliance Officer |
| Monitor the system in use | AI Engineering Lead | Head of Customer Service | Compliance Officer | Model Validation Lead |
| Switch the system off | Customer Service Manager | Head of Customer Service | AI Engineering Lead | Compliance Officer, AI Governance Committee |
| Reverse what the system did | Customer Service Manager | Head of Customer Service | AI Engineering Lead | Compliance Officer, AI Governance Committee |
| Decide go or no-go | Compliance Officer | AI Governance Committee | Head of Customer Service, Model Validation Lead | AI Engineering Lead |

### What the system may do

| Action | Allowed | Person approves first | Can it be undone | How | Switches it off | Reverses it |
|---|---|---|---|---|---|---|
| Search policy documents | Yes | No | Changes nothing | Nothing to undo. This action only reads. | Customer Service Manager | Customer Service Manager |
| Show staff an answer with citations | Yes | No | Only offset | Correct the answer and contact anyone who was given it. | Customer Service Manager | Customer Service Manager |
| Change a policy record | **No** | N/A | Only offset | Restore the record from its history. | Customer Service Manager | Customer Service Manager |

These limits are also written to `scopes/policy-assistant.toml`. Nothing enforces them until stage 6.

## 3. Impact assessment

Not run yet.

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
| Tier | Replayed from a recording | underwritten 0.1.0; eu-ai-act-scanner 271edadf9a63c83e2b35b449ec90edf302b3f527 | 2026-12-16T15:17:04+00:00 | 2026-12-16T17:30:21+00:00 |
