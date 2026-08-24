# Agentic Software Engineering System — URL Shortener Prototype

A small, runnable prototype that turns a software requirement into a
reviewable engineering outcome: it understands the requirement, breaks it
into tasks, executes those tasks through a real orchestrator (with
dependency handling, retries, and a human-approval checkpoint), and
produces working code + tests + docs for the mandatory use case: a URL
shortener with APIs, persistence, and analytics.

Built to be **small enough to fully understand and defend**, not to look
impressive. See `INTERVIEW_NOTES.md` for a plain-English walkthrough of
every piece, and `ARCHITECTURE.md` for the technical design and
trade-offs.

## Project structure

```
schwab_assignment/
├── url_shortener/          # The actual, working URL shortener (stdlib HTTP + SQLite)
│   ├── app.py               # 3 HTTP endpoints
│   ├── db.py                 # persistence (urls table, clicks table)
│   └── shortcode.py         # short-code generation
├── brownfield_sample/      # A deliberately simple "existing" shortener
│   └── app.py                # (no analytics) — used only by the brownfield example
├── agentic_system/         # The agents + orchestrator
│   ├── models.py             # shared data structures (Task, Plan, ...)
│   ├── requirement_agent.py  # understands & normalizes the requirement
│   ├── planning_agent.py     # breaks requirement into tasks + dependencies
│   ├── engineering_agent.py  # produces each task's artifact (code/design/doc)
│   ├── validation_agent.py   # validates each artifact (compiles / tests pass)
│   └── orchestrator.py       # runs the plan: order, retries, human approval
├── examples/                # One script per required scenario
│   ├── run_greenfield.py     # "Build a scalable URL shortener..."
│   ├── run_brownfield.py     # "Add click analytics to the existing..."
│   ├── run_ambiguous.py      # "Make the URL shortener faster..."
│   └── run_retry_demo.py     # shows the retry/recovery path explicitly
├── tests/
│   └── test_url_shortener.py # unit + integration tests for the real service
├── output/                  # Generated artifacts + engineering_summary.json per run
├── run_all_examples.py      # runs all 4 example scripts back to back
├── requirements.txt
├── ARCHITECTURE.md
└── INTERVIEW_NOTES.md
```

## Setup

Requires Python 3.9+. No mandatory third-party packages are required.

```bash
python --version
```

Optional Claude mode requires an Anthropic API key. The key is never stored in the project:

```bash
# macOS/Linux
export ANTHROPIC_API_KEY="your-key"
# optional model override
export ANTHROPIC_MODEL="claude-sonnet-4-6"
```

## Running the tests

```bash
python -m unittest tests.test_url_shortener -v
```

9 tests, all passing: 3 for short-code generation, 3 for the persistence
layer, 3 integration tests against the real Flask app (shorten → redirect
→ analytics, unknown code → 404, invalid URL → 400).

## Running the URL shortener itself

```bash
python -m url_shortener.app
# in another terminal:
curl -X POST localhost:8000/shorten -H "Content-Type: application/json" \
     -d '{"long_url": "https://www.anthropic.com"}'
# => {"short_code": "...", "short_url": "http://localhost:8000/...", "long_url": "..."}

curl -i localhost:8000/<short_code>          # redirects (302), records a click
curl localhost:8000/analytics/<short_code>   # {"total_clicks": 1, "recent_clicks": [...]}
```

## Optional Claude / LLM mode (Option B)

The default mode is deterministic so the project can be run without an API key. Option B adds a real Claude integration through `agentic_system/llm_client.py`. When `--llm` is used and `ANTHROPIC_API_KEY` is present:

- RequirementAgent asks Claude to refine requirement normalization and ambiguity detection.
- EngineeringAgent gives Claude the task, workflow context, and a known-good baseline artifact and asks it to generate/refine the artifact.
- Mechanical validation still decides whether the result passes. If the LLM call fails, the deterministic baseline is used instead.

This is intentionally a **guarded LLM path**, not blind code generation. The project remains runnable without the API key.

Run the mandatory scenario with Claude:

```bash
python examples/run_greenfield.py --llm
```

Or use the simple CLI:

```bash
python main.py --llm
```

## Running the agentic system

```bash
python run_all_examples.py
```

This runs, in order:

1. **Greenfield** — the mandatory requirement ("Build a scalable URL
   shortener service with APIs, persistence, and analytics"), fully
   decomposed and executed into 9 tasks producing real, validated code.
2. **Brownfield** — "Add click analytics to the existing URL shortener."
   The Requirement Agent first inspects `brownfield_sample/app.py`
   (a plain create+redirect service with no analytics) before any task
   is planned, and later tasks reference exactly what it found.
3. **Ambiguous** — "Make the URL shortener faster and more scalable."
   No measurable target is given, so the system stops at a human-approval
   checkpoint with explicit assumptions instead of guessing at code.
4. **Retry demo** — simulates one transient task failure to show the
   orchestrator retrying and recovering, and a second run where a task
   fails every attempt to show the orchestrator stopping the whole run
   instead of continuing on top of a broken artifact.

Each scenario writes its artifacts and a full `engineering_summary.json`
(requirement, plan, every task's status/attempts/validation result, and a
run log) to `output/<scenario>/`. Sample runs are already committed there
so you can look at real output without running anything.

Run any scenario on its own with, e.g., `python examples/run_greenfield.py`.

For a quick retry/recovery demonstration from the main CLI:

```bash
python main.py --demo-retry
```

This intentionally simulates one transient failure, shows the automatic retry, and then completes the workflow.

## A note on substitutions made in this environment

The assignment brief suggested FastAPI + pydantic + pytest. This project
was built and fully tested in a sandbox with **no internet access to pip**,
where only Flask was pre-installed. Flask + the standard library's
`unittest` fill the exact same roles ("a lightweight Python API framework"
/ "pytest for tests") with no change to any design decision — the routes,
persistence, and orchestration are identical in shape either way. If you
have network access, swapping `url_shortener/app.py` to FastAPI is a
mechanical, same-shape change. This is called out because I'd rather be
upfront about it than have it look like an oversight.
