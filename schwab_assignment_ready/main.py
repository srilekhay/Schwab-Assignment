"""Simple entry point for the Charles Schwab assignment prototype."""
import argparse
import os
import sys

from agentic_system.requirement_agent import RequirementAgent
from agentic_system.planning_agent import PlanningAgent
from agentic_system.orchestrator import Orchestrator


def main():
    parser = argparse.ArgumentParser(description="Agentic software engineering prototype")
    parser.add_argument(
        "requirement",
        nargs="?",
        default="Build a scalable URL shortener service with APIs, persistence, and analytics.",
        help="Software requirement to process",
    )
    parser.add_argument("--llm", action="store_true", help="Use Claude when ANTHROPIC_API_KEY is available")
    parser.add_argument("--demo-retry", action="store_true", help="Demonstrate one transient task failure and automatic retry")
    args = parser.parse_args()

    if args.demo_retry:
        # Keep the retry demo simple enough to run from the main CLI.
        requirement = RequirementAgent(use_llm=False).process(args.requirement)
        plan = PlanningAgent().decompose(requirement)
        root = os.path.dirname(os.path.abspath(__file__))
        output_dir = os.path.join(root, "output", "cli_retry_demo")

        # Simulate one transient failure on a real task. The orchestrator
        # should retry it automatically and then continue the workflow.
        orchestrator = Orchestrator(
            output_dir=output_dir,
            simulate_failures={"t4_implement_shorten_api": 1},
            use_llm=False,
        )
        summary = orchestrator.run(plan)

        print("=== RETRY / RECOVERY DEMO ===")
        for line in summary["run_log"]:
            print(line)
        print(f"\nFinal status: {summary['final_status']}")
        print(f"Artifacts: {output_dir}")
        return

    if args.llm and not os.getenv("ANTHROPIC_API_KEY"):
        print("--llm was requested but ANTHROPIC_API_KEY is not set. Falling back to deterministic demo mode.\n")

    requirement = RequirementAgent(use_llm=args.llm).process(args.requirement)
    plan = PlanningAgent().decompose(requirement)

    print("=== REQUIREMENT ===")
    print(requirement.normalized_text)
    print(f"Ambiguous: {requirement.is_ambiguous}")
    if requirement.ambiguities:
        print("Ambiguities:")
        for item in requirement.ambiguities:
            print(f"  - {item}")

    print("\n=== PLAN ===")
    for task in plan.tasks:
        print(f"{task.id}: {task.name} | depends_on={task.depends_on}")

    root = os.path.dirname(os.path.abspath(__file__))
    output_dir = os.path.join(root, "output", "cli_run")
    summary = Orchestrator(output_dir=output_dir, use_llm=args.llm).run(plan)

    print("\n=== RESULT ===")
    print(f"Status: {summary['final_status']}")
    print(f"Human final approval: {summary['final_delivery_approved']}")
    print(f"Artifacts: {output_dir}")


if __name__ == "__main__":
    main()
