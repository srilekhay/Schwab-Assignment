"""
Engineering Agent.

Job: given one Task, produce the actual artifact (a design note, a schema,
a code file, a test file, or documentation) and write it to the run's
output directory so a human can review exactly what was produced.

Demo-mode code generation: for the URL-shortener code/test tasks, this
agent's "generation" is deterministic -- it emits the real, already
-working implementation from url_shortener/ (or, for brownfield, from
brownfield_sample/). This is an intentional simplification, called out
explicitly here and in INTERVIEW_NOTES.md: it keeps the whole pipeline
runnable with zero API keys, and every generated artifact is something
that can actually be compiled and tested (see validation_agent.py), which
is more honest than an LLM hallucinating code that only looks plausible.

If ANTHROPIC_API_KEY is set and use_llm=True, the same task can instead be
routed through llm_client.py to have a real model write/refine the file.
That path is optional and off by default.
"""
import os
import re
import inspect
from .models import Task, TaskResult, TaskStatus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL_SHORTENER_DIR = os.path.join(ROOT, "url_shortener")
BROWNFIELD_DIR = os.path.join(ROOT, "brownfield_sample")


def _read(path: str) -> str:
    with open(path, "r") as f:
        return f.read()



def json_safe(value):
    try:
        import json
        return json.dumps(value, default=str)[:6000]
    except Exception:
        return str(value)[:6000]


class EngineeringAgent:
    def __init__(self, output_dir: str, use_llm: bool = False, llm_client=None):
        self.output_dir = output_dir
        self.use_llm = use_llm
        self.llm = llm_client
        if self.use_llm and self.llm is None:
            from .llm_client import LLMClient
            self.llm = LLMClient()
        os.makedirs(self.output_dir, exist_ok=True)

    def execute(self, task: Task, context: dict) -> TaskResult:
        handler = getattr(self, f"_handle_{task.id}", None)
        if handler is None:
            handler = self._handle_generic
        content, artifact_ext = handler(task, context)

        # Option B: Claude may refine the artifact when explicitly enabled.
        # The deterministic artifact is the known-good fallback, so the demo
        # remains runnable without an API key and without trusting an LLM
        # blindly. Validation still decides whether the artifact is acceptable.
        if self.use_llm and self.llm and self.llm.available:
            try:
                content = self._llm_generate(task, context, content, artifact_ext)
            except Exception as exc:
                print(f"[EngineeringAgent] LLM unavailable; using deterministic artifact: {exc}")

        artifact_path = os.path.join(self.output_dir, f"{task.id}.{artifact_ext}")
        with open(artifact_path, "w") as f:
            f.write(content)

        context[task.id] = content  # cross-step coordination: later tasks can read this
        return TaskResult(
            task_id=task.id,
            status=TaskStatus.DONE,
            attempts=1,
            artifact_summary=content.strip().splitlines()[0] if content.strip() else "",
            artifact_path=artifact_path,
        )

    def _llm_generate(self, task, context, baseline, artifact_ext):
        prompt = f"""You are the engineering implementation agent in a controlled SDLC workflow.
Produce the complete artifact for the task below.

Task ID: {task.id}
Task name: {task.name}
Task description: {task.description}
Artifact type: {artifact_ext}
Prior workflow context: {json_safe(context)}

A deterministic, known-good baseline is provided below. Improve or rewrite it only as needed to satisfy the task. Preserve compatible interfaces unless the task explicitly changes them. Do not add dependencies unless necessary.

BASELINE:
{baseline}

Return ONLY the artifact content, with no markdown fences and no commentary.
"""
        return self.llm.complete(
            "You are a careful software engineer. Prefer small, testable, maintainable changes. Never leave TODO/FIXME/NotImplemented placeholders.",
            prompt,
            5000 if artifact_ext == "py" else 3000,
        )

    # ---------- generic fallback ----------
    def _handle_generic(self, task: Task, context: dict):
        return (
            f"# {task.name}\n\n{task.description}\n\n"
            f"(design note produced by EngineeringAgent for task '{task.id}')\n"
        ), "md"

    # ---------- greenfield handlers ----------
    def _handle_t1_design_architecture(self, task, context):
        return (
            "# Architecture: URL Shortener\n\n"
            "Components:\n"
            "- FastAPI app (url_shortener/app.py) exposing 3 endpoints\n"
            "- SQLite persistence (url_shortener/db.py): urls table + clicks table\n"
            "- Short-code generator (url_shortener/shortcode.py): MD5 hash -> base62\n\n"
            "Flow: client -> POST /shorten -> code generated & saved -> "
            "client -> GET /{code} -> click recorded -> 302 redirect -> "
            "GET /analytics/{code} -> click stats returned.\n"
        ), "md"

    def _handle_t2_define_api_schema(self, task, context):
        schema_sql = _read(os.path.join(URL_SHORTENER_DIR, "db.py")).split('SCHEMA = """')[1].split('"""')[0]
        api_contract = (
            "POST /shorten\n"
            "  request:  {\"long_url\": \"<http(s) url>\"}\n"
            "  response: {\"short_code\": str, \"short_url\": str, \"long_url\": str}\n\n"
            "GET /<short_code>\n"
            "  response: 302 redirect to long_url\n\n"
            "GET /analytics/<short_code>\n"
            "  response: {\"short_code\": str, \"total_clicks\": int, \"recent_clicks\": [...]}\n"
        )
        return f"# API contract\n{api_contract}\n# DB schema\n{schema_sql}", "md"

    def _handle_t3_implement_persistence(self, task, context):
        return _read(os.path.join(URL_SHORTENER_DIR, "db.py")), "py"

    def _handle_t4_implement_shorten_api(self, task, context):
        return _read(os.path.join(URL_SHORTENER_DIR, "shortcode.py")) + "\n\n" + \
            _read(os.path.join(URL_SHORTENER_DIR, "app.py")), "py"

    def _handle_t5_implement_redirect_api(self, task, context):
        return _read(os.path.join(URL_SHORTENER_DIR, "app.py")), "py"

    def _handle_t6_implement_analytics_api(self, task, context):
        return _read(os.path.join(URL_SHORTENER_DIR, "app.py")), "py"

    def _handle_t7_write_unit_tests(self, task, context):
        return _read(os.path.join(ROOT, "tests", "test_url_shortener.py")), "py"

    def _handle_t8_write_integration_tests(self, task, context):
        return _read(os.path.join(ROOT, "tests", "test_url_shortener.py")), "py"

    def _handle_t9_write_documentation(self, task, context):
        return (
            "# URL Shortener - API Docs\n\n"
            "POST /shorten {long_url} -> {short_code, short_url, long_url}\n"
            "GET  /{short_code} -> 302 redirect, records a click\n"
            "GET  /analytics/{short_code} -> {total_clicks, recent_clicks}\n"
        ), "md"

    # ---------- brownfield handlers ----------
    def _handle_b1_inspect_existing_codebase(self, task, context):
        source = _read(os.path.join(BROWNFIELD_DIR, "app.py"))
        functions = re.findall(r"^def (\w+)\(", source, re.MULTILINE)
        tables = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", source)
        report = (
            "# Codebase inspection: brownfield_sample/app.py\n\n"
            f"Functions found: {functions}\n"
            f"Tables found: {tables}\n\n"
            "Impacted files for 'add click analytics':\n"
            "- brownfield_sample/app.py: `resolve()` is where a click happens "
            "(redirect) but nothing is recorded there today -> needs a call to "
            "a new record_click() function.\n"
            "- brownfield_sample/app.py: `init_db()` only creates the `urls` "
            "table -> needs to also create a `clicks` table.\n"
            "- No existing tests were found for this module.\n"
        )
        context["impacted_functions"] = functions
        context["impacted_tables"] = tables
        return report, "md"

    def _handle_b2_design_analytics_schema(self, task, context):
        return (
            "# Analytics schema (brownfield addition)\n\n"
            "CREATE TABLE clicks (\n"
            "  id INTEGER PRIMARY KEY AUTOINCREMENT,\n"
            "  short_code TEXT NOT NULL,\n"
            "  clicked_at TEXT NOT NULL,\n"
            "  FOREIGN KEY (short_code) REFERENCES urls (short_code)\n"
            ");\n\n"
            f"Built on top of the existing table(s) found in b1: {context.get('impacted_tables')}\n"
        ), "md"

    def _handle_b3_implement_click_tracking(self, task, context):
        return (
            "def init_db():\n"
            "    conn = sqlite3.connect(DB_PATH)\n"
            "    conn.execute(\n"
            "        \"CREATE TABLE IF NOT EXISTS urls (short_code TEXT PRIMARY KEY, long_url TEXT NOT NULL)\"\n"
            "    )\n"
            "    conn.execute(\n"
            "        \"CREATE TABLE IF NOT EXISTS clicks (id INTEGER PRIMARY KEY AUTOINCREMENT, \"\n"
            "        \"short_code TEXT NOT NULL, clicked_at TEXT NOT NULL)\"\n"
            "    )\n"
            "    conn.commit()\n"
            "    conn.close()\n\n"
            "def record_click(short_code: str):\n"
            "    conn = sqlite3.connect(DB_PATH)\n"
            "    conn.execute(\n"
            "        \"INSERT INTO clicks (short_code, clicked_at) VALUES (?, datetime('now'))\",\n"
            "        (short_code,),\n"
            "    )\n"
            "    conn.commit()\n"
            "    conn.close()\n"
        ), "py"

    def _handle_b4_update_redirect_endpoint(self, task, context):
        return (
            "def resolve(short_code: str):\n"
            "    conn = sqlite3.connect(DB_PATH)\n"
            "    row = conn.execute(\n"
            "        \"SELECT long_url FROM urls WHERE short_code = ?\", (short_code,)\n"
            "    ).fetchone()\n"
            "    conn.close()\n"
            "    if row:\n"
            "        record_click(short_code)  # <-- new: analytics hook\n"
            "        return row[0]\n"
            "    return None\n"
        ), "py"

    def _handle_b5_add_analytics_endpoint(self, task, context):
        return (
            "def get_click_count(short_code: str) -> int:\n"
            "    conn = sqlite3.connect(DB_PATH)\n"
            "    count = conn.execute(\n"
            "        \"SELECT COUNT(*) FROM clicks WHERE short_code = ?\", (short_code,)\n"
            "    ).fetchone()[0]\n"
            "    conn.close()\n"
            "    return count\n"
        ), "py"

    def _handle_b6_write_tests_for_analytics(self, task, context):
        return _read(os.path.join(ROOT, "tests", "test_url_shortener.py")), "py"

    def _handle_b7_update_documentation(self, task, context):
        return (
            "# Brownfield change: click analytics added\n\n"
            f"Impacted functions: {context.get('impacted_functions')}\n"
            "New functions: record_click(), get_click_count()\n"
            "New table: clicks\n"
        ), "md"

    # ---------- ambiguous handlers (design-only, no code) ----------
    def _handle_a2_define_performance_targets(self, task, context):
        assumptions = context.get("assumptions", [])
        return (
            "# Performance targets (under approved assumptions)\n\n"
            + "\n".join(f"- {a}" for a in assumptions) +
            "\n\nConcrete targets:\n"
            "- p95 redirect latency < 50ms\n"
            "- Support 10x current read traffic without an API contract change\n"
        ), "md"

    def _handle_a3_propose_caching_strategy(self, task, context):
        return (
            "# Proposed caching strategy\n\n"
            "Add an in-process LRU cache (or Redis if multi-instance) in front "
            "of the redirect lookup: short_code -> long_url. Redirect reads are "
            "extremely read-heavy and rarely change once created, so a cache "
            "hit ratio near 100% is realistic. Click writes stay on the direct "
            "DB path (or move to an async queue) since they don't block the redirect.\n"
        ), "md"

    def _handle_a4_propose_scaling_strategy(self, task, context):
        return (
            "# Proposed scaling strategy\n\n"
            "1. Run multiple stateless API instances behind a load balancer "
            "(the app already has no in-memory state once caching is external).\n"
            "2. Move SQLite -> Postgres with a read replica once write volume "
            "or multi-instance access requires it.\n"
            "3. Batch/async-write click events instead of a synchronous INSERT "
            "per redirect, so analytics never slows down the redirect path.\n"
        ), "md"

    def _handle_a5_summarize_recommendations(self, task, context):
        return (
            "# Recommendation summary (for final human approval)\n\n"
            + context.get("a3_propose_caching_strategy", "") + "\n"
            + context.get("a4_propose_scaling_strategy", "") +
            "\nNo code was generated for this requirement -- it is a design "
            "recommendation pending a second approval before any implementation task starts.\n"
        ), "md"
