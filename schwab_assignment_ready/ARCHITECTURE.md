# Architecture

## 1. Overview

The system has two halves that are easy to keep separate in your head:

1. **The agentic system** (`agentic_system/`) — a general pipeline that
   takes a requirement and produces engineering artifacts under human
   oversight. It doesn't know anything specifically about URL shorteners;
   it knows how to run a plan.
2. **The URL shortener** (`url_shortener/`) — the actual product the
   agentic system is asked to build. It's a normal, small Flask + SQLite
   service that could exist with no agentic system around it at all.

Task handlers in `engineering_agent.py` are the bridge between the two:
each handler corresponds to one task in the plan and returns the piece of
the URL shortener that task is responsible for.

## 2. Agents and what each one owns

| Agent | Input | Output | Owns |
|---|---|---|---|
| Requirement Agent | raw text (+ optional codebase path) | `NormalizedRequirement` | classifying greenfield/brownfield, detecting ambiguity |
| Planning Agent | `NormalizedRequirement` | `Plan` (list of `Task`, each with `depends_on`) | task decomposition, dependency ordering |
| Engineering Agent | one `Task` + shared `context` dict | an artifact file (code/design/schema/doc) | "doing the work" |
| Validation Agent | one artifact | `ValidationResult` (pass/fail, risk level) | catching broken output before it's trusted |
| Orchestrator | a `Plan` | `engineering_summary.json` | sequencing, retries, human approval, final report |

Five agents, not fifteen. The assignment explicitly says "keep the number
of agents small" and this is close to the suggested architecture, with one
simplification explained below.

**Why this shape and not fewer/more agents:** each agent has a single,
narrow responsibility that maps to something an interviewer can ask about
independently ("how do you detect ambiguity?" is a Requirement Agent
question; "how do you know the code actually works?" is a Validation
Agent question). Collapsing them into one big "do everything" agent would
be simpler to write but impossible to explain cleanly, and collapsing
Planning and Engineering into one step would hide the decomposition step
the assignment specifically asks to see.

## 3. Execution model / control flow

```
requirement text
      │
      ▼
RequirementAgent.process()  →  NormalizedRequirement
      │
      ▼
PlanningAgent.decompose()   →  Plan (tasks + dependencies)
      │
      ▼
Orchestrator.run(plan):
   for each task in dependency order:
       if unmet dependencies → mark BLOCKED, stop
       if task is a human-approval checkpoint → call approval_callback, stop if rejected
       else:
           attempt = 0
           while attempt < MAX_ATTEMPTS:
               artifact = EngineeringAgent.execute(task, context)
               result   = ValidationAgent.validate(task, artifact)
               if result.passed: mark DONE, continue to next task
               else: retry
           if never passed → mark BLOCKED, stop the whole run
   if all tasks DONE → ask for final delivery approval
   write engineering_summary.json
```

This is a **dependency-ordered DAG walk**, not a fixed list executed
top-to-bottom. For the mandatory use case the dependency graph happens to
be close to linear, but the brownfield plan shows real branching (task
`b1`'s findings are read by every later task via the shared `context`
dict — that's the "cross-step coordination" requirement, not just
sequencing).

## 4. Cross-step coordination (not just sequential execution)

The orchestrator passes one `context: dict` through the whole run.
Concretely:
- Brownfield: `b1_inspect_existing_codebase` writes
  `context["impacted_functions"]` and `context["impacted_tables"]` after
  actually reading `brownfield_sample/app.py` with a regex scan. Task `b7`
  (update documentation) reads those same keys back out of `context` and
  puts them in the final doc — it never re-derives them.
- Ambiguous: `a1` (the approval checkpoint) doesn't write to context, but
  the requirement's `assumptions` are seeded into `context` before the run
  starts, and `a2_define_performance_targets` reads them to state concrete
  targets. `a5_summarize_recommendations` reads the *outputs* of `a3` and
  `a4` out of context to assemble the final recommendation doc.

This is what makes it "orchestration" rather than "a sequence of
independent prompts": later steps depend on the actual content earlier
steps produced, not just on "step N finished."

## 5. Error handling and recovery

`orchestrator._run_task_with_retry()` will retry a failed task up to
`MAX_ATTEMPTS` (2) times before giving up. A failure can be:
- A **real** failure: e.g. the test-suite task's validation actually runs
  `unittest` and fails if a test fails.
- A **simulated** failure, used only in `examples/run_retry_demo.py`, to
  exercise this path deterministically without needing to hand-craft a
  broken artifact. This is called out explicitly in that file's docstring
  so it isn't mistaken for a real bug being papered over.

If a task exhausts its retries, the orchestrator **stops the entire run**
rather than skipping the task and continuing — later tasks would be
building on top of something known to be broken, which is worse than
stopping cleanly and surfacing it to a human.

## 6. Validation strategy

Validation is deliberately mechanical, not "does this look good":
- Python artifacts: must pass `py_compile` (catches syntax errors).
- Files belonging to a `test` task: the **real** test suite
  (`python -m unittest tests.test_url_shortener`) is executed as a
  subprocess and must pass.
- Everything else (design notes, schemas, docs): must be non-empty and
  free of leftover `TODO`/`FIXME` markers.

This means "the tests passed" is a fact the orchestrator can point to, not
an LLM's opinion of its own work.

## 7. Controlled autonomy / human-in-the-loop

Two distinct checkpoints exist, and they're implemented as ordinary tasks
in the plan (not bolted on outside it), so they show up in the run log and
the final summary like anything else:

1. **Final delivery approval** — after *every* plan (greenfield,
   brownfield, ambiguous) completes all its tasks, the orchestrator calls
   `approval_callback("Final delivery approval", ...)` before writing the
   summary as `COMPLETE`. In demo mode this auto-approves and prints that
   it did so; in a real deployment this callback would block on an actual
   human action (a Slack approval, a PR review, etc.).
2. **Approve assumptions** (ambiguous flow only) — before *any* design
   work happens, the system stops and asks a human to approve or reject
   the assumptions it proposed. If rejected, the run stops immediately
   with nothing built.

**Why this matters (this is the answer to "why not fully autonomous?"):**
an agent that infers a target ("scalable" → let's add Kubernetes and
Redis) can quietly turn a one-line requirement into a large, expensive,
wrong build. Gating on human approval at the point of maximum ambiguity —
before code, not after — is cheap insurance against exactly that.

## 8. Why SQLite, why Flask, why no message queue/cache/K8s

The assignment explicitly asks to avoid unnecessary infrastructure. For a
prototype:
- **SQLite**: zero setup, one file, fully ACID for this scale. Trade-off:
  a single file is a single point of write contention — fine for a demo,
  not for real production traffic.
- **Flask**: one dependency, synchronous, easy to read top-to-bottom.
  (FastAPI/pydantic were the original plan; substituted only because this
  sandbox had no network access to install them — see README.md.)
- **No Kafka/Redis/K8s/Terraform**: none of the required capabilities
  (create, redirect, track clicks) need them at this scale. They're
  discussed as *future* scaling steps (§9), not built speculatively.

## 9. Scalability considerations (what would change in production)

- **Redirect path (read-heavy)**: put a cache (in-process LRU, or Redis if
  running multiple instances) in front of `db.get_url()`. Short-code →
  long-URL mappings are immutable once created, so cache invalidation is a
  non-issue — a huge simplification compared to most caching problems.
- **Click writes**: currently a synchronous `INSERT` on every redirect.
  At high traffic this should become an async/batched write (e.g. push to
  a queue, flush in batches) so analytics writes never add latency to the
  redirect path users actually feel.
- **Persistence**: SQLite → Postgres once there's more than one API
  instance (SQLite doesn't handle concurrent writers from multiple
  processes/hosts well). A read replica handles the click-analytics query
  load separately from the hot redirect-lookup path.
- **Short-code generation**: current approach (hash + collision-check
  against the DB) does an extra DB read per creation in the worst case.
  A production system would more likely use a centralized ID
  generator (DB sequence or Snowflake-style ID) to make code generation
  collision-free without a lookup.
- **Horizontal scaling of the API tier**: the app is already stateless
  (no in-memory session state), so running N instances behind a load
  balancer is a config change, not a code change, once the DB layer above
  is upgraded to support concurrent writers.

## 10. Security considerations

- Validate `long_url` is a well-formed `http`/`https` URL before storing
  it (implemented) — prevents storing `javascript:` URLs or garbage that
  could be used for redirect-based attacks.
- Rate-limit `POST /shorten` in production (not implemented here) to stop
  the service being used to mass-generate short links for spam/phishing.
- Consider an allow/deny list or a URL-reputation check before redirecting
  in a public-facing deployment, since a URL shortener is a classic vector
  for disguising malicious links.
- Short codes are derived from a hash of the URL, not sequential IDs —
  this avoids trivially enumerable codes (`GET /1`, `GET /2`, ...) leaking
  how many links exist or what they point to.

## 11. Known limitations of this prototype

- Code "generation" in demo mode is deterministic/template-based, not an
  LLM writing new code from scratch each run (see `engineering_agent.py`
  docstring for the reasoning). An LLM-backed mode is a natural extension
  (`llm_client.py`-style hook) but was deliberately not the default so the
  whole thing runs with zero API keys and 100% reproducible validation.
- The ambiguity detector is a keyword/regex heuristic, not semantic
  understanding — it will miss ambiguous phrasing that doesn't use one of
  its trigger words, and could over-flag a requirement that happens to use
  one of them even when it's actually well-specified elsewhere.
- Retry demonstration uses simulated failures because the deterministic
  demo-mode artifacts don't fail validation on their own — real failures
  in an LLM-backed mode (a genuinely broken generation) would exercise the
  exact same retry code path without simulation.
- Single-process, single-machine orchestrator — no distributed task queue,
  no persistence of in-flight run state if the process crashes mid-run.


## Option B: guarded Claude integration

The prototype supports an optional real LLM path through `agentic_system/llm_client.py`. It uses the Anthropic Messages API directly with Python's standard library, so there is no mandatory SDK dependency. The deterministic workflow remains the default. With `--llm` and `ANTHROPIC_API_KEY`, the Requirement Agent can ask Claude to refine normalization/ambiguity analysis, and the Engineering Agent can ask Claude to generate or refine an artifact using a known-good baseline.

The LLM is not the final authority. The orchestrator still applies task dependencies, retries, mechanical validation and human approval. If an LLM request fails, the system falls back to the deterministic baseline so the demo remains runnable. This is the intended controlled-autonomy guardrail.
