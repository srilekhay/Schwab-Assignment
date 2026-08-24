"""
Orchestrator.

This is "the manager" (see INTERVIEW_NOTES.md for the plain-English
version). Concretely it does five things a simple for-loop over prompts
would NOT do:

1. Respects task dependencies (topological order), not just list order.
2. Passes a shared `context` dict between tasks so later tasks can use
   earlier tasks' findings (cross-step coordination) -- e.g. the
   brownfield "inspect codebase" task's findings feed straight into the
   "update documentation" task's content.
3. Retries a failed task (regenerate + re-validate) up to max_attempts
   before giving up and marking the whole run BLOCKED -- it does not
   silently continue building on top of a broken artifact.
4. Stops at defined human-approval checkpoints and will not proceed
   past them without an explicit approval -- this is the "controlled
   autonomy" requirement: the agents can run several steps unattended,
   but a human still has to sign off before anything is considered final.
5. Produces a final engineering summary of everything that happened,
   including every artifact path and every validation result, so the
   review is auditable after the fact.
"""
import os
import json
from datetime import datetime, timezone
from typing import Callable, Dict, List

from .models import Plan, Task, TaskStatus, TaskResult
from .engineering_agent import EngineeringAgent
from .validation_agent import ValidationAgent

MAX_ATTEMPTS = 2


def default_auto_approve(checkpoint_name: str, details: dict) -> bool:
    """Demo-mode approval: auto-approves and logs it, so the whole pipeline
    is runnable non-interactively. Pass a real callback (e.g. one that
    calls input()) to require a human to actually type 'yes'."""
    print(f"\n[HUMAN APPROVAL CHECKPOINT: {checkpoint_name}] -> auto-approved (demo mode)")
    return True


class Orchestrator:
    def __init__(self, output_dir: str, approval_callback: Callable[[str, dict], bool] = None,
                 simulate_failures: Dict[str, int] = None, use_llm: bool = False):
        self.output_dir = output_dir
        self.engineering_agent = EngineeringAgent(output_dir, use_llm=use_llm)
        self.validation_agent = ValidationAgent()
        self.approval_callback = approval_callback or default_auto_approve
        # task_id -> number of times it should fail before succeeding (demo/testing only)
        self.simulate_failures = simulate_failures or {}
        self._failure_counts: Dict[str, int] = {}

    def run(self, plan: Plan) -> dict:
        context = {"assumptions": plan.requirement.assumptions}
        results: Dict[str, TaskResult] = {}
        run_log: List[str] = []

        ordered = self._topological_order(plan.tasks)
        by_id = {t.id: t for t in plan.tasks}

        for task_id in ordered:
            task = by_id[task_id]

            unmet = [d for d in task.depends_on if results.get(d, None) is None
                     or results[d].status != TaskStatus.DONE]
            if unmet:
                results[task_id] = TaskResult(task_id, TaskStatus.BLOCKED, 0,
                                               f"Blocked: unmet dependencies {unmet}")
                run_log.append(f"BLOCKED {task_id}: unmet dependencies {unmet}")
                break

            # human approval checkpoint (ambiguous-requirement flow)
            if task.id == "a1_flag_ambiguity_and_get_approval":
                approved = self.approval_callback("Approve assumptions before proceeding", {
                    "ambiguities": plan.requirement.ambiguities,
                    "assumptions": plan.requirement.assumptions,
                })
                run_log.append(f"Checkpoint 'approve assumptions': {'APPROVED' if approved else 'REJECTED'}")
                if not approved:
                    results[task_id] = TaskResult(task_id, TaskStatus.BLOCKED, 0, "Human rejected assumptions.")
                    break
                results[task_id] = TaskResult(task_id, TaskStatus.DONE, 1, "Assumptions approved by human.")
                run_log.append(f"DONE {task_id}")
                continue

            result = self._run_task_with_retry(task, context, run_log)
            results[task_id] = result
            if result.status != TaskStatus.DONE:
                run_log.append(f"STOPPING: {task_id} did not succeed after retries.")
                break

        final_status = "COMPLETE" if all(r.status == TaskStatus.DONE for r in results.values()) else "INCOMPLETE"

        # final human approval before "delivery" (skip for ambiguous flow's own second
        # checkpoint, which is already represented by a5's doc being the delivered artifact)
        final_approved = False
        if final_status == "COMPLETE":
            final_approved = self.approval_callback("Final delivery approval", {
                "requirement": plan.requirement.normalized_text,
                "tasks_completed": list(results.keys()),
            })
            run_log.append(f"Checkpoint 'final delivery': {'APPROVED' if final_approved else 'REJECTED'}")

        summary = self._build_summary(plan, results, run_log, final_status, final_approved)
        summary_path = os.path.join(self.output_dir, "engineering_summary.json")
        with open(summary_path, "w") as f:
            json.dump(summary, f, indent=2, default=str)

        return summary

    def _run_task_with_retry(self, task: Task, context: dict, run_log: List[str]) -> TaskResult:
        attempts = 0
        last_result = None
        while attempts < MAX_ATTEMPTS:
            attempts += 1
            run_log.append(f"RUNNING {task.id} (attempt {attempts})")

            # optional demo failure injection to exercise the retry path honestly
            required_failures = self.simulate_failures.get(task.id, 0)
            done_failures = self._failure_counts.get(task.id, 0)
            if done_failures < required_failures:
                self._failure_counts[task.id] = done_failures + 1
                run_log.append(f"FAILED {task.id}: simulated transient failure (demo)")
                last_result = TaskResult(task.id, TaskStatus.FAILED, attempts, "Simulated failure")
                continue

            task_result = self.engineering_agent.execute(task, context)
            with open(task_result.artifact_path) as f:
                content = f.read()
            validation = self.validation_agent.validate(task, task_result.artifact_path, content)
            task_result.validation = validation

            if validation.passed:
                task_result.status = TaskStatus.DONE
                run_log.append(f"DONE {task.id} (validated, risk={validation.risk_level})")
                return task_result
            else:
                run_log.append(f"VALIDATION FAILED {task.id}: {validation.issues}")
                last_result = task_result
                last_result.status = TaskStatus.FAILED

        last_result.status = TaskStatus.BLOCKED
        return last_result

    def _topological_order(self, tasks: List[Task]) -> List[str]:
        by_id = {t.id: t for t in tasks}
        visited, order = set(), []

        def visit(tid):
            if tid in visited:
                return
            visited.add(tid)
            for dep in by_id[tid].depends_on:
                visit(dep)
            order.append(tid)

        for t in tasks:
            visit(t.id)
        return order

    def _build_summary(self, plan: Plan, results: Dict[str, TaskResult], run_log, final_status, final_approved) -> dict:
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "requirement": {
                "original": plan.requirement.original_text,
                "normalized": plan.requirement.normalized_text,
                "type": plan.requirement.requirement_type.value,
                "is_ambiguous": plan.requirement.is_ambiguous,
                "ambiguities": plan.requirement.ambiguities,
                "assumptions": plan.requirement.assumptions,
            },
            "plan_notes": plan.notes,
            "final_status": final_status,
            "final_delivery_approved": final_approved,
            "tasks": {
                tid: {
                    "status": r.status.value,
                    "attempts": r.attempts,
                    "artifact_path": r.artifact_path,
                    "validation": {
                        "passed": r.validation.passed,
                        "issues": r.validation.issues,
                        "risk_level": r.validation.risk_level,
                    } if r.validation else None,
                }
                for tid, r in results.items()
            },
            "run_log": run_log,
        }
