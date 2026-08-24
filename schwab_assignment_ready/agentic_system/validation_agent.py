"""
Validation Agent.

Job: look at what the Engineering Agent produced for a task and decide
pass/fail + risk level. This is deliberately mechanical, not a "does this
look good" LLM judgment call, because mechanical checks are the ones a
human can trust without re-reading everything:

- Python artifacts: must at least compile (py_compile). This catches
  syntax errors before anything downstream depends on broken code.
- Test artifacts: actually run the real test suite (unittest) and
  require it to pass. This is the strongest signal -- "the tests pass" is
  a fact, not an opinion.
- Design/schema/doc artifacts: must be non-empty and must not still
  contain a placeholder marker like "TODO" or "FIXME".

If validation fails, the orchestrator will retry the task (see
orchestrator.py) up to a configured number of attempts before marking it
BLOCKED and stopping for human review -- that's the guardrail that keeps
a string of failures from silently cascading through the whole plan.
"""
import py_compile
import subprocess
import sys
import tempfile
import os
from .models import ValidationResult

PLACEHOLDER_MARKERS = ["TODO", "FIXME", "NotImplemented"]


class ValidationAgent:
    def validate(self, task, artifact_path: str, artifact_content: str) -> ValidationResult:
        if artifact_path.endswith(".py"):
            return self._validate_python(task, artifact_path, artifact_content)
        return self._validate_text(artifact_content)

    def _validate_python(self, task, artifact_path, content) -> ValidationResult:
        issues = []
        # 1) Must at least be syntactically valid Python.
        try:
            py_compile.compile(artifact_path, doraise=True)
        except py_compile.PyCompileError as e:
            return ValidationResult(passed=False, issues=[f"Syntax error: {e}"], risk_level="high")

        # 2) If this artifact IS the test file, actually run the real test suite.
        if task.task_type == "test":
            result = self._run_real_test_suite()
            if not result[0]:
                issues.append(f"Test suite failed:\n{result[1]}")
                return ValidationResult(passed=False, issues=issues, risk_level="high")

        if any(marker in content for marker in PLACEHOLDER_MARKERS):
            issues.append("Contains an unresolved placeholder marker (TODO/FIXME).")
            return ValidationResult(passed=False, issues=issues, risk_level="medium")

        return ValidationResult(passed=True, issues=[], risk_level="low")

    def _validate_text(self, content: str) -> ValidationResult:
        if not content.strip():
            return ValidationResult(passed=False, issues=["Artifact is empty."], risk_level="high")
        if any(marker in content for marker in PLACEHOLDER_MARKERS):
            return ValidationResult(passed=False, issues=["Contains TODO/FIXME."], risk_level="medium")
        return ValidationResult(passed=True, issues=[], risk_level="low")

    def _run_real_test_suite(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "tests.test_url_shortener", "-v"],
            cwd=root, capture_output=True, text=True,
        )
        return proc.returncode == 0, proc.stdout + proc.stderr
