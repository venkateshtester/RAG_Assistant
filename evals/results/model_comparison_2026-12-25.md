# Model comparison 2026-12-25

Same questions, same rules and same checks for every model. The answer keys are small, so a difference of a few points means little.
Read `uv run python -W ignore -m rag_assistant.eval_advisor` first: an out-of-date answer key marks right answers wrong.

## Agent 2: checks test steps (`verifier_eval.py`)

| Measure | ollama |
|---|---|
| right verdicts | 1.0 |
| cases used | 8 |
| Model calls | 24 |
| Cost (USD, estimate) | 0.0000 |
| Model time (s) | 20 |

## Agent 1: lists test conditions (`analysis_eval.py`)

| Measure | ollama |
|---|---|
| criterion recall | 0.93 |
| status agreement | 0.67 |
| blocked recall | 0.0 |
| extra conditions | 0.33 |
| Model calls | 7 |
| Cost (USD, estimate) | 0.0000 |
| Model time (s) | 25 |

## Agent 1: links open questions (`oq_link_eval.py`)

| Measure | ollama |
|---|---|
| link recall | 1.0 |
| link precision | 0.25 |
| Model calls | 4 |
| Cost (USD, estimate) | 0.0000 |
| Model time (s) | 2 |

