# Underwritten: Specification v1 (2026-12-16)

## Goal
One repo that runs a fictional insurer's AI systems through a complete governance lifecycle, end to end, from a clean clone, with one command per system. The output for each system is a case file a reviewer can read top to bottom: what the system is, what risk tier it sits in, who owns what, what was tested against which pre-written thresholds, what broke, how it is controlled in production, how it is switched off and undone, and the go or no-go decision with its reasons.

## The insurer
A fictional mid-size multi-line insurer (personal auto, homeowners, term life). Its name is Totally Fictional Mutual. All policyholders, claims and documents are synthetic.

## The five AI systems

| ID | System | Why it is in the set |
|---|---|---|
| `claims-agent` | Claims intake agent: triages first notice of loss, drafts adjuster notes, can open and route claims | Agentic, takes actions; the full-depth case |
| `life-uw-score` | Life underwriting risk score with LLM-derived features | Unfair-discrimination testing; traditional model plus LLM |
| `policy-assistant` | RAG assistant over policy documents for service staff | Retrieval faithfulness, citation traceability |
| `reply-drafter` | Customer reply drafter, human approves before send | Human-in-the-loop design, the Issue 031 scenario |
| `vendor-fraud` | Third-party fraud scoring tool | Embedded vendor AI the insurer does not control |

## The shared record
Each system has one JSON record (`records/<id>.json`) that every stage reads and appends to. Draft top-level keys: `system`, `inventory`, `tier`, `policy`, `owners`, `authority_slices`, `impact`, `eval_plan`, `eval_results`, `redteam`, `controls`, `drill`, `decision`, `provenance` (who or what produced each section, when, from which engine and version). The schema is `schema/record.schema.json`.

## The seven stages and their engines

| Stage | Output | Engine (source project, called through an adapter) |
|---|---|---|
| 1. Inventory and risk tier | Registry entry, tier, applicable rules | New registry (from the AI Asset Registry spec) + `eu-ai-act-scanner` rules + insurance tiers |
| 2. Policy, owners, authority slices | Policy section, RACI, slice table with a named owner for each kill switch and rollback | `PolicyLens`, retargeted from its banking policy set to the insurer's |
| 3. Impact assessment | Impact assessment, risk register | `ProductionProof` risk register + `MROps` intake-memo pattern |
| 4. Evaluation | Pre-registered thresholds, then results | `EvalOps` + the pre-registered method from `autodoc-ai-v3` (Traced, Not Trusted) |
| 5. Red team | Layered findings | `AgentRedTeam` five-layer method |
| 6. Runtime control and audit | Policy enforcement, audit trail, scope, actions, undo | `AuditHive` (via its interface) + `accountability_harness` |
| 7. Incident drill and decision | Drill log (who switched it off, how long, what was undone), go or no-go record | New |

Thresholds for stages 4 and 5 are written and committed before any run, as in Issue 031.

## Regulatory anchors (verify at origin before use)
- NAIC Model Bulletin on the Use of Artificial Intelligence Systems by Insurers, adopted Dec 4, 2023. As of spring 2026, 24 states and D.C. had adopted it (Mayer Brown, April 2026); recheck current status. The bulletin's documented AI program (AIS Program) is the spine of stages 1 to 3.
- State insurance-specific AI rules for life underwriting (Colorado's unfair-discrimination testing regime is the best known). Confirm current citations.
- EU AI Act: life and health insurance risk assessment and pricing listed as high-risk in Annex III; Annex III obligations now apply from Dec 2, 2027 under the Digital Omnibus.
- Texas TRAIGA (effective Jan 1, 2026) if the insurer is placed in Texas. Confirm scope.

## Phases
- **Phase 0 (now to Dec 22):** step 0 connection audit; insurer name; record schema; stage 1 and 2 skeleton in replay mode.
- **Phase 1 (Jan 9 to Jan 17):** stages 3 to 5 wired for `claims-agent`.
- **Phase 2 (late Jan to Feb):** stages 6 and 7, the drill, the remaining four systems, case files, README, public release.

## Definition of done
- `govern <system-id>` runs stages 1 to 7 from a clean clone with no API key (replay mode) and writes `casefiles/<system-id>.md`.
- A live mode exists, off by default, with a cost estimate printed before it runs.
- Every source project is reached through an adapter with a contract test.
- Every regulatory reference in a case file carries its source and verification date.
- README states synthetic data, fictional insurer, and the honest-claim framing.
