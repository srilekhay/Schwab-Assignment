"""
Brownfield example: "Add click analytics to the existing URL shortener."
The existing codebase is brownfield_sample/app.py -- a shortener that
only supports create + redirect, with no analytics at all.

Run: python examples/run_brownfield.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agentic_system.requirement_agent import RequirementAgent
from agentic_system.planning_agent import PlanningAgent
from agentic_system.orchestrator import Orchestrator

REQUIREMENT = "Add click analytics to the existing URL shortener."
CODEBASE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              "brownfield_sample")


def main():
    use_llm = "--llm" in sys.argv
    req_agent = RequirementAgent(use_llm=use_llm)
    plan_agent = PlanningAgent()

    normalized = req_agent.process(REQUIREMENT, codebase_path=CODEBASE_PATH)
    print("=== Requirement Agent output ===")
    print(f"Type: {normalized.requirement_type.value} | Ambiguous: {normalized.is_ambiguous}")
    print(f"Normalized: {normalized.normalized_text}\n")

    plan = plan_agent.decompose(normalized)
    print("=== Planning Agent output ===")
    for t in plan.tasks:
        print(f"  {t.id:35s} depends_on={t.depends_on}")
    print()

    output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "output", "brownfield")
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
