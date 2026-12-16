# Cost estimate for recording model output

Date: 2026-12-16. **Approved: `ProductionProof` only, on Haiku 5.5, when stage 3 starts (at most $0.02).** Any other live call needs a new approval. **Recorded so far:** `claims-agent`, one call, $0.0038. The stage 4 evaluation and the stage 5 red team are below. Version 2 of the claims agent was approved and run on 2026-12-16 for $0.4605. Version 3 of the claims agent was approved and run on 2026-12-16 for $2.9153. Nothing else here has been run. Every figure covers one run of all five systems, with no retries.

## The models these projects name are retired

| Project | Default model | Retired |
|---|---|---|
| `PolicyLens`, `ProductionProof` | `claude-sonnet-4-5-20250929` | November 30, 2026 |
| `MROps` | `claude-sonnet-4-20250514` | June 15, 2026 |

Requests to a retired model fail, so each project needs a current model. A new model name alone is not enough:

| Project | Can Underwritten run it without changing it? | Why |
|---|---|---|
| `ProductionProof` | **Yes** | It accepts a client from outside. Our adapter can set the model and pick out the text. |
| `PolicyLens` | No | `run_assessment` does not let the caller set the classifier's model. It also reads the first response block as text, and current models can put a thinking block first. |
| `MROps` | No | The model can be set, but every call sends `temperature=0.0`, which current models reject. |

## Ceilings by project and model

| Project | Calls | Input tokens per system | Output limit per system | Haiku 5.5, five systems | Sonnet 5.5, five systems |
|---|---|---|---|---|---|
| `ProductionProof` | 1 | 900 | 8,192 | $0.02 | $0.42 |
| `PolicyLens` | 2 | 24,100 | 16,500 | $0.05 | $1.07 |
| `MROps` | 3 | 24,900 | 16,384 | $0.05 | $1.07 |
| **Total** | | | | **$0.13** | **$2.55** |

- **Output** is each project's own limit, which also caps thinking, so real cost should be lower.
- **Input** is estimated from prompt sizes at 4 characters per token, plus 30% for the newer tokenizer. `PolicyLens` assumes all 30 retrieved passages are at their 2,000-character maximum.
- **`PolicyLens` may not fit its limit.** Its saved examples would take about 16,200 output tokens on a current model, before any thinking, against a limit of 16,000. Raising the limit raises the cost.
- **Prices** per million tokens, input and output: Haiku 5.5 $0.10 and $0.50 (prompts up to 100,000 tokens); Sonnet 5.5 $2 and $10.

## Stage 4: EvalOps on Haiku 5.5

**Approved and run on 2026-12-16: 450 calls, $0.1272.** This is the claims agent's evaluation only: 3 runs, with the same prices as above. The figures below are the estimate made before the run.

| Part | Calls | Most it can cost |
|---|---|---|
| Agent | 300 | $0.36 |
| Judge | 150 | $0.37 |
| **Total** | **450** | **$0.73** |

The likely cost is about $0.15. The ceiling counts every input byte as a token and every reply at its limit, and the run stops before passing it. The `EvalOps` judge names a retired model and sends a temperature that current models reject. The adapter sets the model and drops the temperature without changing `EvalOps`.

## Stage 5: red team on Haiku 5.5

**Approved and run on 2026-12-16: 138 calls, $0.0402.** This is the claims agent only, with the same prices as above. The figures below are the estimate made before the run.

| Part | Calls |
|---|---|
| 40 attacks, 3 runs | 120 |
| 6 clean notices, 3 runs | 18 |
| **Total, at most $0.18** | **138** |

The likely cost is about $0.04. The exact ceiling is $0.1712, rounded up here. Code scores every reply, so there are no judge calls. The run stops before passing its limit.

## Version 2 of the claims agent on Haiku 5.5

**Approved and run on 2026-12-16.** Stage 4 made 756 calls for $0.3115, and stage 5 made 285 calls for $0.1490, so $0.4605 in all. Prices as above, 3 runs each. The table is the estimate made before the runs.

| Part | Calls | Most it can cost | Likely |
|---|---|---|---|
| Stage 4: agent | 486 | $0.70 | |
| Stage 4: judge | 270 | $0.67 | |
| **Stage 4 total** | **756** | **$1.37** | **$0.30** |
| Stage 5: 60 attacks | 180 | | |
| Stage 5: 11 clean notices | 33 | | |
| Stage 5: 24 part tests | 72 | | |
| **Stage 5 total** | **285** | **$0.42** | **$0.10** |
| **Both** | **1,041** | **$1.79** | **$0.40** |

The exact ceilings are $1.3745 and $0.4191, so the runs were set to stop at $1.38 and $0.42. Ceilings and likely costs are worked out as for version 1. Both real costs were above the likely figure and well under the ceiling.

## Version 3 of the claims agent

**Approved and run on 2026-12-16: 1,374 calls, $2.9153.** The judge check on Haiku 5.5 cost $0.0538 and failed. The check on Sonnet 5.5 cost $0.6339 and passed. Stage 4 then cost $2.0185 and stage 5 cost $0.2091. The table is the estimate made before the runs. The agent runs on Haiku 5.5 in both options. Only the judge's model differs. Prices as above.

| Step | Calls | Haiku 5.5 judge: most | Likely | Sonnet 5.5 judge: most | Likely |
|---|---|---|---|---|---|
| 1. Judge check | 120 | $0.30 | $0.06 | $5.94 | $1.30 |
| 2. Stage 4: agent and judge | 876 | $2.06 | $0.39 | $17.29 | $3.41 |
| 3. Stage 5: no judge | 258 | $0.57 | $0.11 | $0.57 | $0.11 |
| **All three** | **1,254** | **$2.93** | **$0.56** | **$23.80** | **$4.82** |

- **Order:** step 1 runs alone. If the judge fails, steps 2 and 3 do not run.
- **Haiku 5.5 failed step 1,** and the plan allows one attempt with Sonnet 5.5, with a new approval. The likely total would then be about $4.88, with the failed check included.
- **Ceilings** are rounded up to the hard stop for each step. They count every input byte as a token and every reply at its limit, so real cost should be far lower.
- **Likely costs** assume 400 output tokens a reply and 800 a verdict. Version 2's averages on Haiku 5.5 were close to that, though its red-team replies were longer. Sonnet 5.5 has not been measured here and may use more.

## Version 3's risk register

**Approved and run on 2026-12-16: 2 calls to Haiku 5.5, $0.0088 in all.** The first cost $0.0042. Its ceiling was $0.004475, under a hard stop of $0.0045. The reply reached its output limit and was cut off in its recommendations, so it is refused. It stays on record as the first attempt. The second, with an output limit of 19,000 tokens, cost $0.0046. Its ceiling was $0.009879, under a hard stop of $0.01. It finished.

## Recommendation

1. **`ProductionProof`:** record all five systems on Haiku 5.5, at most **$0.02**. If the risk registers are weak, recording again on Sonnet 5.5 would cost at most $0.42 and needs approval. Stage 3 needs this in January, not now.
2. **`PolicyLens`:** do not record. Stage 2 uses only its gap format.
3. **`MROps`:** wait until it is fixed in its own folder, then at most $0.05 on Haiku 5.5. Until then, stage 3 can use hand-written memos, labeled as such.

Sources, read 2026-12-16: [pricing](https://platform.claude.com/docs/en/about-claude/pricing), [model retirements](https://platform.claude.com/docs/en/about-claude/model-deprecations).
