"""
Retry / error-recovery demo.

The mandatory use case's real code and tests are deterministic in demo
mode, so on their own they will never actually fail validation -- which
would make it impossible to *show* the retry/recovery path the assignment
asks for. To demonstrate it honestly, this script tells the orchestrator
to simulate one transient failure on a specific task (as if, e.g., a
flaky test runner or a partial write happened) and shows that:

  1. The task is retried automatically (up to MAX_ATTEMPTS).
  2. The retry succeeds and the run continues normally.
  3. If a task fails MAX_ATTEMPTS times in a row, the orchestrator stops
     the whole run and marks it INCOMPLETE rather than pressing on with
     a broken artifact (see the second run below).

Run: python examples/run_retry_demo.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentic_system.requirement_agent import RequirementAgent
from agentic_system.planning_agent import PlanningAgent
from agentic_system.orchestrator import Orchestrator

REQUIREMENT = "Build a scalable URL shortener service with APIs, persistence, and analytics."


def run_with_one_transient_failure():
    print("### Scenario 1: task fails once, then succeeds on retry ###\n")
    normalized = RequirementAgent().process(REQUIREMENT)
    plan = PlanningAgent().decompose(normalized)

    output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "output", "retry_demo_recovers")
    orchestrator = Orchestrator(
        output_dir=output_dir,
        simulate_failures={"t4_implement_shorten_api": 1},  # fails attempt 1, succeeds attempt 2
    )
    summary = orchestrator.run(plan)
    for line in summary["run_log"]:
        print(" ", line)
    print(f"\nFinal status: {summary['final_status']}\n")


def run_with_unrecoverable_failure():
    print("### Scenario 2: task fails every attempt -> run stops, marked INCOMPLETE ###\n")
    normalized = RequirementAgent().process(REQUIREMENT)
    plan = PlanningAgent().decompose(normalized)

    output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "output", "retry_demo_gives_up")
    orchestrator = Orchestrator(
        output_dir=output_dir,
        simulate_failures={"t5_implement_redirect_api": 99},  # never succeeds
    )
    summary = orchestrator.run(plan)
    for line in summary["run_log"]:
        print(" ", line)
    print(f"\nFinal status: {summary['final_status']}")


if __name__ == "__main__":
    run_with_one_transient_failure()
    print("\n" + "=" * 70 + "\n")
    run_with_unrecoverable_failure()
