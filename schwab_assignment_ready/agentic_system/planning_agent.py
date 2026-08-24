"""
Planning / Decomposition Agent.

Job: turn a NormalizedRequirement into a Plan -- an ordered set of Tasks
with explicit dependencies. The task templates below are intentionally
hand-written per scenario type (greenfield / brownfield / ambiguous)
rather than invented dynamically by an LLM every time. Reasoning: for a
fixed domain (this URL shortener use case) a hand-designed task graph is
more predictable, more testable, and easier for a human to review than a
freshly-generated one every run -- which matters a lot for "controlled
autonomy". A real system would likely template common SDLC task shapes
like this and only ask an LLM to fill in the scenario-specific details.
"""
from .models import Plan, Task, NormalizedRequirement, RequirementType


class PlanningAgent:
    def decompose(self, requirement: NormalizedRequirement) -> Plan:
        if requirement.is_ambiguous:
            return self._plan_ambiguous(requirement)
        if requirement.requirement_type == RequirementType.BROWNFIELD:
            return self._plan_brownfield(requirement)
        return self._plan_greenfield(requirement)

    def _plan_greenfield(self, requirement: NormalizedRequirement) -> Plan:
        tasks = [
            Task("t1_design_architecture", "Design architecture",
                 "Define the components (API, DB, analytics) and how they interact.",
                 "design", depends_on=[]),
            Task("t2_define_api_schema", "Define API contract & DB schema",
                 "Define request/response models and the SQLite schema.",
                 "schema", depends_on=["t1_design_architecture"]),
            Task("t3_implement_persistence", "Implement persistence layer",
                 "Implement save/get URL and click-recording functions.",
                 "code", depends_on=["t2_define_api_schema"]),
            Task("t4_implement_shorten_api", "Implement POST /shorten",
                 "Implement short-code generation + create endpoint.",
                 "code", depends_on=["t3_implement_persistence"]),
            Task("t5_implement_redirect_api", "Implement GET /{code} redirect",
                 "Implement redirect endpoint, recording a click on each hit.",
                 "code", depends_on=["t3_implement_persistence"]),
            Task("t6_implement_analytics_api", "Implement GET /analytics/{code}",
                 "Implement click-count + recent-click-history endpoint.",
                 "code", depends_on=["t5_implement_redirect_api"]),
            Task("t7_write_unit_tests", "Write unit tests",
                 "Unit-test short-code generation and persistence functions.",
                 "test", depends_on=["t4_implement_shorten_api", "t6_implement_analytics_api"]),
            Task("t8_write_integration_tests", "Write integration tests",
                 "End-to-end test: shorten -> redirect -> analytics via the API.",
                 "test", depends_on=["t7_write_unit_tests"]),
            Task("t9_write_documentation", "Write documentation",
                 "Document the API contract, schema and how to run it.",
                 "doc", depends_on=["t8_write_integration_tests"]),
        ]
        return Plan(requirement=requirement, tasks=tasks, notes=[
            "Greenfield build: full URL shortener with persistence and analytics."
        ])

    def _plan_brownfield(self, requirement: NormalizedRequirement) -> Plan:
        tasks = [
            Task("b1_inspect_existing_codebase", "Inspect existing codebase",
                 "Read the existing service and list its modules/functions and "
                 "what would be impacted by adding analytics.",
                 "analysis", depends_on=[]),
            Task("b2_design_analytics_schema", "Design analytics schema",
                 "Design a 'clicks' table and how it links to the existing 'urls' table.",
                 "schema", depends_on=["b1_inspect_existing_codebase"]),
            Task("b3_implement_click_tracking", "Implement click tracking",
                 "Add a record_click() function and clicks table to the persistence layer.",
                 "code", depends_on=["b2_design_analytics_schema"]),
            Task("b4_update_redirect_endpoint", "Update redirect logic",
                 "Update the redirect/resolve function to call record_click().",
                 "code", depends_on=["b3_implement_click_tracking"]),
            Task("b5_add_analytics_endpoint", "Add analytics endpoint",
                 "Add a new endpoint/function to read back click stats.",
                 "code", depends_on=["b4_update_redirect_endpoint"]),
            Task("b6_write_tests_for_analytics", "Write tests for analytics",
                 "Unit tests proving clicks are recorded and retrievable, and that "
                 "existing shorten/redirect behavior is unchanged (regression check).",
                 "test", depends_on=["b5_add_analytics_endpoint"]),
            Task("b7_update_documentation", "Update documentation",
                 "Document the new analytics capability and impacted files.",
                 "doc", depends_on=["b6_write_tests_for_analytics"]),
        ]
        return Plan(requirement=requirement, tasks=tasks, notes=[
            f"Brownfield change against existing codebase at: {requirement.codebase_path}",
            "Task b1 must run first and its findings are fed into b2-b7 "
            "(cross-step coordination: later tasks reference the exact function "
            "names discovered in b1, not generic placeholders)."
        ])

    def _plan_ambiguous(self, requirement: NormalizedRequirement) -> Plan:
        tasks = [
            Task("a1_flag_ambiguity_and_get_approval", "Flag ambiguity, request approval",
                 "Surface the ambiguities and proposed assumptions to a human "
                 "reviewer. Do NOT proceed to design/code until approved.",
                 "analysis", depends_on=[]),
            Task("a2_define_performance_targets", "Define performance targets",
                 "Under the approved assumptions, state concrete, testable targets.",
                 "design", depends_on=["a1_flag_ambiguity_and_get_approval"]),
            Task("a3_propose_caching_strategy", "Propose caching strategy",
                 "Propose an in-memory/edge cache for hot redirects.",
                 "design", depends_on=["a2_define_performance_targets"]),
            Task("a4_propose_scaling_strategy", "Propose scaling strategy",
                 "Propose read replicas / horizontal API scaling for the DB and app tier.",
                 "design", depends_on=["a2_define_performance_targets"]),
            Task("a5_summarize_recommendations", "Summarize recommendations",
                 "Produce a short recommendation doc for a second, final human review.",
                 "doc", depends_on=["a3_propose_caching_strategy", "a4_propose_scaling_strategy"]),
        ]
        return Plan(requirement=requirement, tasks=tasks, notes=[
            "Ambiguous requirement: no code is generated. The plan produces "
            "design recommendations gated by TWO human checkpoints (approve "
            "assumptions, then approve final recommendation) instead of guessing."
        ])
