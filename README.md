# Radar de Emissores

[![tests](https://github.com/felp031-art/radar-emissores-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/felp031-art/radar-emissores-ai/actions/workflows/tests.yml)

An AI assistant that answers questions about Brazilian banks and credit unions from public Central Bank data, and **checks every figure before showing it**.

In risk, a fluent answer with a wrong number is worse than no answer. So the model never computes and never quotes from memory: it calls tools, and code compares each figure in its answer with what the tools returned. If a figure has no source, the model gets one chance to fix it. If it fails again, the user sees a refusal, not the number.

![Institution page](docs/img/institution.png)

## How it works

```mermaid
flowchart LR
  A[Central Bank IF.data] --> B[Pipeline] --> C[(SQLite)]
  C --> D[5 read-only tools]
  Q[Question] --> E[Claude]
  E <--> D
  E --> F{Every figure<br/>came from a tool?}
  F -->|yes| G[Answer with date and source]
  F -->|no, first time| E
  F -->|no, again| H[Refusal]
```

| Part | What it does |
|---|---|
| `pipeline/` | Downloads IF.data, matches columns by name across the 2024 and 2025 formats, and computes eight indicators |
| `app/` | FastAPI pages: list, institution, comparison, and methodology |
| `assistant/tools.py` | Five read-only tools with strict schemas, including BM25 retrieval over the methodology |
| `assistant/agent.py` | Agent loop with step limit, prompt caching, tool error recovery, and token and latency counts |
| `assistant/grounding.py` | Figure check, for Brazilian and English number formats |
| `assistant/mcp_server.py` | The same tools over MCP, for Claude, Cursor, or another client |
| `evals/` | 13 cases: figures, definitions, missing data, out of scope, investment advice, and prompt injection |

## Data

893 institutions and eight quarters, from September 2024 to June 2026. The indicators are the Basel ratio, fixed assets ratio, a liquidity proxy, quarterly profit, return on equity, deposit growth, total assets, and the weight of deposits. Formulas and limits are in [docs/metodologia.md](docs/metodologia.md) and [pipeline/definitions.py](pipeline/definitions.py).

## Run it

Python 3.11 or newer.

```bash
pip install -r requirements.txt
pytest                                   # no key needed
uvicorn app.main:app --port 8000         # the web pages

export ANTHROPIC_API_KEY=...
python -m assistant.agent "Qual o Índice de Basileia do Itaú?"
python -m evals.run                      # scores the assistant
python -m assistant.mcp_server           # tools over MCP
```

`python -m pipeline` rebuilds the base from the Central Bank files.

## Design decisions

- **No free SQL.** The model picks a function and its arguments. The base opens read-only.
- **Errors are instructions.** A wrong date returns the dates that exist, so the model can recover.
- **Expected values are not typed by hand.** Each eval reads its figure from the base through the same tool, so the set survives a data refresh.
- **No ratings and no advice.** A percentile is a position in the segment, not a grade.

## Limits

- The unit tests run the loop with scripted model turns. **The eval set has not been scored against a live model yet**, so there is no accuracy number here.
- The check confirms that a figure exists in a tool result, not that it is attached to the right institution. The evals cover that part.
- Figures are for the prudential conglomerate, which may differ from the legal entity that issues a security.

Informational study with public data. Not investment advice or a credit rating. Built with coding agents (Claude Code and Cursor), under my direction.
