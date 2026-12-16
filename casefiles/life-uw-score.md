# Case file: Life Underwriting Risk Score

Totally Fictional Mutual is a fictional insurer. Every policy, claim, document and role in this file is synthetic.

**Decision: none yet.** This file covers stages 1 and 2 of 7.

## Open items

- Serious policy gaps to close: consumer notice, unfair discrimination, vendor contracts.

## 1. Inventory and risk tier

We use a life insurance underwriting risk score with LLM-derived features to assess and price individual term life applicants.

| Item | Entry |
|---|---|
| Purpose | Score term life applicants to support the underwriter's risk class decision. |
| Business area | Life underwriting |
| Used by | Life underwriters |
| People affected | Term life applicants |
| Data | Synthetic applications; Features a language model extracts from synthetic free text; Synthetic external consumer data |
| Third parties | Language model and external consumer data from outside providers |
| Life cycle stage | Development |

### Risk tier

**Confirmed: high**, by the Compliance Officer on 2026-12-16. The AI Governance Committee is accountable. Confirmed as proposed. The score affects whether a person gets life cover and at what price.

*The project author made this decision for demonstration. The roles are fictional.*

High potential harm, and the system recommends or acts. The five considerations come from Section 3 of the NAIC model bulletin. The ratings and cutoffs are this project's own.

| Consideration | Rating (0 to 2) | Reason |
|---|---|---|
| Decision nature | 1 | It recommends a risk class; an underwriter decides. |
| Potential harm | 2 | It affects whether a person gets life cover and at what price. |
| Human involvement | 0 | An underwriter approves every case. |
| Explainability | 2 | Features drawn from free text are hard to explain to an applicant. |
| Third-party reliance | 1 | The model and some data are third-party; the score is built in-house. |

### EU AI Act reference check

The scanner, which matches keywords, returned **high risk** and matched Annex III point 5(c) (the scanner labels it 5b).

### Rules that may apply

| Rule | Section | When it applies | Checked |
|---|---|---|---|
| [NAIC Model Bulletin: Use of Artificial Intelligence Systems by Insurers (adopted December 4, 2023)](https://content.naic.org/sites/default/files/inline-files/2023-12-4%20Model%20Bulletin_Adopted_0.pdf) | Section 3 | The bulletin is a model. It applies where a state has issued its own version; the insurer's states are not yet chosen. | 2026-12-16 |
| [Colorado Amended Regulation 10-1-1 (3 CCR 702-10), implementing SB21-169: governance and risk management framework requirements for insurers' use of external consumer data and information sources, algorithms and predictive models](https://doi.colorado.gov/announcements/notice-of-adoption-amended-regulation-10-1-1-governance-and-risk-management-framework) | Amended Regulation 10-1-1, effective October 15, 2025 | The insurer is authorized in Colorado, offers individual life insurance, private passenger auto insurance or health benefit plans, and uses external consumer data and information sources, or algorithms and predictive models that use them, in any insurance practice. For this insurer that reaches term life and personal auto, not homeowners. The insurer's states are not yet chosen. | 2026-12-16. Lines covered and effective date checked on the Colorado Division of Insurance's notice of adoption. The 3 CCR 702-10 citation and the July 1, 2026 compliance and report date for auto and health insurers come from secondary sources and were not read in the regulation text. |
| [EU AI Act, Regulation (EU) 2024/1689](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A02024R1689-20260727) | Annex III, point 5(c): risk assessment and pricing in life and health insurance | Reference classification only. Whether the Act reaches this insurer has not been assessed. | 2026-12-16. Checked in the EUR-Lex consolidated text of Regulation (EU) 2024/1689 as of 27.07.2026, which includes amendment M1, Regulation (EU) 2026/1744 of 8 July 2026 (Digital Omnibus on AI). |
| [EU AI Act, Regulation (EU) 2024/1689, as amended by Regulation (EU) 2026/1744](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A02024R1689-20260727) | Article 113(c)(i): Annex III high-risk duties apply from December 2, 2027 | Reference classification only. Whether the Act reaches this insurer has not been assessed. | 2026-12-16. Checked in the EUR-Lex consolidated text of Regulation (EU) 2024/1689 as of 27.07.2026, which includes amendment M1, Regulation (EU) 2026/1744 of 8 July 2026 (Digital Omnibus on AI). |

## 2. Policy, owners and authority

### Policy check

The insurer's policy was compared with 13 guidelines in the NAIC model bulletin. 6 have gaps.

| Guideline | Expectation | Result | Policy section |
|---|---|---|---|
| 1.3 | Senior management, accountable to the board or a board committee, is responsible for the AI program. | Covered | AI Systems Policy, Section 1: Accountability |
| 1.4 | Controls for each use fit the degree of potential harm to consumers. | Covered | AI Systems Policy, Section 2: Inventory and risk tier |
| 1.7 | The program covers every phase from design to retirement. | Covered | AI Systems Policy, Section 3: Life cycle |
| 1.9 | Processes exist to tell affected consumers that AI is in use and to give them suitable information. | Not addressed | N/A |
| 2.3(b) | Scope of responsibility, authority and chain of command are set out. | Covered | AI Systems Policy, Section 5: Authority and human review |
| 2.3(d) | Monitoring, auditing, escalation and reporting protocols are set out. | Partly covered | AI Systems Policy, Section 5: Authority and human review |
| 2.4 | Methods to detect and address errors and unfair discrimination in predictive models are described. | Partly covered | AI Systems Policy, Section 4: Validation and testing |
| 3.2 | Data practices cover currency, lineage, quality, integrity, bias and suitability. | Partly covered | AI Systems Policy, Section 6: Data |
| 3.3(a) | Predictive models are inventoried and described. | Covered | AI Systems Policy, Section 2: Inventory and risk tier |
| 3.4 | Systems are validated, tested and retested as needed. | Partly covered | AI Systems Policy, Section 4: Validation and testing |
| 3.6 | Data and records are retained. | Covered | AI Systems Policy, Section 8: Records |
| 4.1 | The insurer assesses third parties and the data or AI systems it acquires from them. | Covered | AI Systems Policy, Section 7: Vendors |
| 4.2 | Where appropriate and available, contracts give audit rights and require cooperation with regulators. | Not addressed | N/A |

### Gaps

| Severity | Gap | What the policy says | Fix |
|---|---|---|---|
| High | Consumer notice | Not addressed | Add a consumer notice section: who is told, when, and in what words. Assign Compliance to own it. |
| High | Unfair discrimination | Requires testing for unfair discrimination. Does not name the method or what happens on a failed test. | Name the test, the groups compared, the pass mark and the action on failure before stage 4 runs. |
| High | Vendor contracts | Not addressed | Add audit and regulatory cooperation terms to vendor contracts, starting at renewal. |
| Medium | Escalation | Names who can switch a system off and who reverses an action. Sets no escalation path or reporting deadline. | Add an escalation path with time limits, and test it in the stage 7 drill. |
| Medium | Data | Covers source and location. Does not cover quality, currency or bias review. | Add quality, currency and bias checks to the data section. |
| Medium | Validation | Requires testing before launch. Sets no retest schedule. | Set a retest schedule by tier and a trigger for retesting after a change. |

### Who does what

| Activity | Does the work | Accountable | Consulted | Informed |
|---|---|---|---|---|
| Register the system and propose its tier | Data Science Lead | Chief Underwriting Officer | Compliance Officer | AI Governance Committee |
| Confirm the risk tier | Compliance Officer | AI Governance Committee | Chief Underwriting Officer, Model Validation Lead | Data Science Lead |
| Build and change the system | Data Science Lead | Chief Underwriting Officer | Model Validation Lead | Compliance Officer |
| Set pass marks and test before launch | Model Validation Lead | AI Governance Committee | Data Science Lead | Chief Underwriting Officer, Compliance Officer |
| Monitor the system in use | Data Science Lead | Chief Underwriting Officer | Compliance Officer | Model Validation Lead |
| Switch the system off | Underwriting Operations Manager | Chief Underwriting Officer | Data Science Lead | Compliance Officer, AI Governance Committee |
| Reverse what the system did | Underwriting Operations Manager | Chief Underwriting Officer | Data Science Lead | Compliance Officer, AI Governance Committee |
| Decide go or no-go | Compliance Officer | AI Governance Committee | Chief Underwriting Officer, Model Validation Lead | Data Science Lead |

### What the system may do

| Action | Allowed | Person approves first | Can it be undone | How | Switches it off | Reverses it |
|---|---|---|---|---|---|---|
| Read an application | Yes | No | Changes nothing | Nothing to undo. This action only reads. | Underwriting Operations Manager | Underwriting Operations Manager |
| Extract features from free text | Yes | No | Yes | Delete the features and extract them again. | Underwriting Operations Manager | Underwriting Operations Manager |
| Write the score to the underwriting file | Yes | No | Yes | Withdraw the score and have the underwriter decide without it. Until the policy is issued. | Underwriting Operations Manager | Underwriting Operations Manager |
| Set the final rate | **No** | N/A | Only offset | Correct the rate and refund any overcharge. | Underwriting Operations Manager | Chief Underwriting Officer |

These limits are also written to `scopes/life-uw-score.toml`. Nothing enforces them until stage 6.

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
