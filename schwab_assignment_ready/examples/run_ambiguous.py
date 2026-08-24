"""
Ambiguous example: "Make the URL shortener faster and more scalable."
No concrete target is given, so the Requirement Agent flags this as
ambiguous, and the Planning Agent produces a plan that starts with a
human-approval checkpoint instead of guessing at an implementation.

Run: python examples/run_ambiguous.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentic_system.requirement_agent import RequirementAgent
from agentic_system.planning_agent import PlanningAgent
from agentic_system.orchestrator import Orchestrator

REQUIREMENT = "Make the URL shortener faster and more scalable."


def main():
    use_llm = "--llm" in sys.argv
    req_agent = RequirementAgent(use_llm=use_llm)
    plan_agent = PlanningAgent()

    normalized = req_agent.process(REQUIREMENT)
    print("=== Requirement Agent output ===")
    print(f"Type: {normalized.requirement_type.value} | Ambiguous: {normalized.is_ambiguous}")
    print("Ambiguities detected:")
    for a in normalized.ambiguities:
        print(f"  - {a}")
    print("Proposed assumptions (pending human approval):")
    for a in normalized.assumptions:
        print(f"  - {a}")
    print(f"Normalized: {normalized.normalized_text}\n")

    plan = plan_agent.decompose(normalized)
    print("=== Planning Agent output ===")
    for t in plan.tasks:
        print(f"  {t.id:40s} depends_on={t.depends_on}")
    print()

    output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "output", "ambiguous")
    orchestrator = Orchestrator(output_dir=output_dir, use_llm=use_llm)
    summary = orchestrator.run(plan)

    print("=== Orchestrator run log ===")
    for line in summary["run_log"]:
        print(" ", line)

    print(f"\nFinal status: {summary['final_status']} "
          f"(final delivery approved: {summary['final_delivery_approved']})")
    print(f"Full summary written to: {os.path.join(output_dir, 'engineering_summary.json')}")
    return summary


if __name__ == "__main__":
    main()
