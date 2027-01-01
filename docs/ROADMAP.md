# Roadmap — olist-metrics-agent

> Portfolio project 3+4 (merged): a business Q&A agent on top of a
> semantic/metrics layer, **proven with evals**. Builds on the marts from
> [olist-analytics](https://github.com/c13mora/olist-analytics) (project 1).

Pace: ~3 h/week. Estimated total: ~27 h (25 h build + 2 h setup), 9 weeks,
30 Nov 2026 – 31 Jan 2027.
Rule: finish and merge each phase before starting the next. Tick a task when
it is done and verified; each phase ends with its decision record and a
pull request.

## Thesis (the one sentence this project must prove)

**An LLM agent that queries governed metrics answers business questions far
more accurately and consistently than an LLM writing raw SQL against tables.**

The deliverable is a number: *"Metrics-layer agent: X% correct vs. Y% for raw
text-to-SQL, on N business questions."*

## Constraints

- Finished before **February 2027**, when job applications start.
- Reproducible locally: DuckDB, no paid infrastructure. LLM API cost under
  ~USD 10, capped by a spend limit on the API key.
- Every phase ends with something demoable, merged to `main`.

## Scope

### In
1. **Metrics layer** over project 1 marts.
2. **MCP server** exposing the metrics as tools.
3. **Eval harness** comparing two agent variants.
4. **Write-up**: README with results, demo GIF, portfolio page section,
   LinkedIn post.

### Out (scope creep: do not build)
- Streamlit or any custom chat UI (Claude Desktop / Claude Code is the client)
- Deployment, auth, multi-user
- RAG, vector DBs, multi-agent setups, fine-tuning
- Project 2 as a standalone memo (one business insight goes into this README
  instead)

## Schedule

| Phase | Hours | Weeks | Done by |
|---|---|---|---|
| 0 — Setup | 2 | 1 | 6 Dec |
| 1 — Metrics layer | 6 | 1–3 | 20 Dec |
| 2 — MCP server | 6 | 4–5 (holidays) | 3 Jan |
| 3 — Evals | 7 | 6–8 | 20 Jan |
| 4 — Write-up and polish | 3 | 8–9 | 27 Jan |
| 5 — Publish | 3 | 9 | 31 Jan |

At 3 h/week this leaves no buffer week. Any time gained over the holidays
becomes the buffer. Phase 3 must start by early January.

## Phase 0 — Setup (~2 h)
- [x] Git repo on a `phase-0-setup` branch; public GitHub repo
      `c13mora/olist-metrics-agent`
- [x] MIT licence, `.gitignore` (data, DuckDB files, `.env`, build output),
      README stub
- [x] Python env with uv; Python version pinned
- [x] Project `CLAUDE.md` filled in from the template
- [x] Get project 1's marts locally; document the steps in the README
- [x] Linting + pre-commit; CI that runs lint
- [x] Decision record 001 (setup choices, mainly how this repo gets project
      1's marts)

## Phase 1 — Metrics layer (~6 h, hard timebox)
- [x] Check current docs and versions: MetricFlow with dbt Core on DuckDB
- [x] Write the metric definitions first (`docs/metrics.md`): formula, source
      mart, and a rule for each ambiguous case (does GMV include canceled
      orders? which date drives "monthly"? is a second order on the same day
      a repeat?)
- [x] Semantic models over the marts, with dimensions: order date
      (day/week/month), customer state, product category, seller
- [x] 8 metrics: GMV, orders, AOV, on-time delivery rate, average review
      score, repeat-customer rate, freight % of GMV, cancellation rate
- [x] Timebox check at 6 h: if MetricFlow still blocks, switch to a YAML
      metric registry plus a small Python compiler (YAML → SQL), and record
      why
- [x] Tests on 3+ known values, reconciled with hand-written SQL and with
      project 1's dashboard figures
- [x] CI builds the marts on real data and validates the metrics
- [x] Decision record 002

**Done when:** every metric queries correctly from the CLI by any dimension
and grain, with tests on 3+ known values.

## Phase 2 — MCP server (~6 h)
- [x] Check current MCP Python SDK / FastMCP docs and versions
- [x] Tools:
  - `list_metrics()` → names + one-line descriptions
  - `describe_metric(name)` → definition, dimensions, grains, caveats
  - `query_metric(metric, dimensions=[], filters={}, grain=None, start=None, end=None, order_by=None, limit=None)` → rows
    (`order_by` and `limit` added for top-N questions)
- [x] Input validation with clear errors (unknown metric, dimension or grain;
      bad dates) so the agent can self-correct
- [x] Unit tests for each tool and each error path (no LLM calls), run in CI
- [x] Connect to Claude Desktop/Code; 5 sample questions end-to-end,
      transcripts saved in `docs/`
- [x] Decision record 003

**Done when:** Claude Desktop/Code answers 5 sample questions end-to-end
through the server.

## Phase 3 — Evals (~7 h), the differentiator
- [x] `evals/questions.yaml`: 30 business questions. Mix: 10 simple
      lookups, 10 multi-dimension or time comparisons, 10 **deliberately
      ambiguous** (definition traps: "revenue", canceled orders, repeat
      customers), 3 of them unanswerable with the data
- [x] A gold answer per question, from hand-written SQL in `evals/gold/`,
      reviewed and signed off by Carlos
- [x] Freeze and commit the questions and gold answers before running any
      variant
- [x] Anthropic API key in an environment variable; USD 10 prepaid credits,
      auto-reload off
- [x] Three variants, same model (Claude Haiku 4.5), same prompt shell, same
      agent loop, each ending with a `submit_answer` tool:
  - **A — raw text-to-SQL:** a read-only `run_sql` tool, with the mart schema
    and project 1's dbt column descriptions.
  - **B — metrics agent:** only the MCP tools, through the real server.
  - **C — raw SQL plus definitions:** A, plus `docs/metrics.md` in the
    prompt, to separate "knowing the definitions" from "using the tools".
- [x] Grading by code: tolerance per question, rankings in order,
      "unanswerable" as its own answer; infra errors kept apart from wrong
      answers
- [x] Harness checks before any paid run: gold answers score 100%, a
      constant answer ~0%, an induced API error lands as an error
- [x] Pilot on 3 questions; full-run cost projected from its measured usage
- [x] Full run: 30 questions × 3 variants × 3 runs; accuracy with confidence
      intervals, consistency over 3 runs, failure category per miss
- [x] One command reruns everything and regenerates `evals/results.md`:
      summary table and failures by question type
- [x] Decision record 004

If the gap is small, **do not tune the questions to get a better result.**
Report it honestly and analyse which question types each variant fails. That
analysis is the selling point.

**Done when:** one command reruns everything and regenerates the results
file.

## Phase 4 — Write-up and polish (~3 h)
- [ ] README for reviewers: problem → thesis → architecture diagram (Mermaid)
      → results table → failure analysis → one business insight from the data
      → what it demonstrates (linked to decision records) → how to run → next
      steps → data licence
- [ ] Demo GIF of the agent answering a tricky question correctly
- [ ] Every number in the README recomputed from the eval output and the data
- [ ] Best-practice checks pass (or exceptions documented)
- [ ] Link the project 1 README and this one to each other (project 1 lists a
      semantic layer as a next step)
- [ ] Decision record 005

## Phase 5 — Publish (~3 h)
- [ ] Section on the GitHub Pages portfolio page
- [ ] LinkedIn post built around the headline number and one failure example
- [ ] Pin the repo on GitHub
- [ ] Project summary file for the Claude app

## Repo structure (target)

```
olist-metrics-agent/
├── CLAUDE.md
├── README.md
├── LICENSE
├── pyproject.toml, uv.lock
├── .github/workflows/
├── docs/
│   ├── ROADMAP.md
│   ├── metrics.md      # metric definitions and ambiguous-case rules
│   └── decisions/      # one decision record per phase
├── metrics/            # semantic layer definitions (MetricFlow YAML or fallback registry)
├── server/             # MCP server
└── evals/
    ├── questions.yaml
    ├── gold/           # hand-written SQL per question
    ├── run_evals.py
    └── results.md
```

## Risks

| Risk | Mitigation |
|---|---|
| MetricFlow + DuckDB setup eats the budget | 6 h timebox, then the YAML fallback |
| Small accuracy gap | Lean on the failure analysis by question type |
| Holidays fall in weeks 4–5 and there is no buffer week | Phase 2 is small and self-contained; Phase 3 must start by early January |
| Scope creep (UI, deploy) | "Out" list above; check it before adding anything |

## Interview narrative (what this buys)

"I built a metrics layer and an MCP agent on top of it, then measured it: X%
vs. Y% accuracy against raw text-to-SQL, mostly because governed definitions
remove ambiguity. That's how I'd introduce AI over a company's data:
semantics first, evals always."

Follow-on income angle: a pilot of the same pattern at Media Optimizers
(impact story) or as an "ask your data" offer for marketing clients.
