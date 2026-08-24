"""
Requirement Agent.

Job: take a raw, human-written requirement and turn it into something the
rest of the pipeline can act on. Concretely it decides three things:

1. Is this greenfield (new build) or brownfield (change to something
   that already exists)? -- based on whether a codebase_path was given
   and whether the wording implies "add/change/fix existing".

2. Is this requirement ambiguous? -- based on a simple heuristic: if the
   requirement uses vague comparative/quality words ("faster", "better",
   "more scalable", "improve") without any concrete, measurable target
   ("under 100ms", "10x", "to 1000 rps"), it's flagged ambiguous. This is
   intentionally a simple rule, not an LLM call, so it is 100% explainable
   and reproducible in an interview.

3. What does the requirement actually normalize to? A one- or two-sentence
   restatement plus, for ambiguous requirements, a list of assumptions
   that WILL need explicit human approval before any code gets written.

No LLM call is required for this agent's default behavior (demo mode).
If ANTHROPIC_API_KEY is set, `use_llm=True` can be passed to have the LLM
refine the ambiguity detection and normalization wording instead of the
rule-based heuristic -- see agentic_system/llm_client.py.
"""
import re
from .models import NormalizedRequirement, RequirementType

VAGUE_TERMS = [
    "faster", "better", "improve", "more scalable", "more robust",
    "more reliable", "optimi", "modernize", "simplify", "cleaner",
]

MEASURABLE_PATTERN = re.compile(
    r"(\d+\s?(ms|s|sec|seconds|rps|req/s|requests|x|%|percent|users))", re.IGNORECASE
)

BROWNFIELD_TERMS = ["existing", "add to", "extend", "refactor", "fix", "current codebase"]


class RequirementAgent:
    def __init__(self, use_llm: bool = False, llm_client=None):
        self.use_llm = use_llm
        self.llm = llm_client
        if self.use_llm and self.llm is None:
            from .llm_client import LLMClient
            self.llm = LLMClient()

    def process(self, raw_text: str, codebase_path: str = None) -> NormalizedRequirement:
        text_lower = raw_text.lower()

        requirement_type = (
            RequirementType.BROWNFIELD
            if codebase_path or any(t in text_lower for t in BROWNFIELD_TERMS)
            else RequirementType.GREENFIELD
        )

        vague_hits = [term for term in VAGUE_TERMS if term in text_lower]
        has_measurable_target = bool(MEASURABLE_PATTERN.search(raw_text))
        is_ambiguous = bool(vague_hits) and not has_measurable_target

        ambiguities = []
        assumptions = []
        if is_ambiguous:
            for term in vague_hits:
                ambiguities.append(
                    f"The requirement says '{term}' but does not define a "
                    f"measurable target (e.g. latency in ms, target RPS, cost limit)."
                )
            assumptions = [
                "Assume the current bottleneck is DB read load (not network or CPU).",
                "Assume 'more scalable' means handling at least 10x current read "
                "traffic without a rewrite of the API contract.",
                "Assume no budget constraint was specified, so caching (cheap) is "
                "preferred over horizontal DB sharding (expensive) as a first step.",
            ]

        normalized_text = self._normalize(raw_text, requirement_type, is_ambiguous)

        if self.use_llm and self.llm and self.llm.available:
            try:
                normalized_text, ambiguities, assumptions, is_ambiguous = self._llm_refine(
                    raw_text, requirement_type, codebase_path, normalized_text, ambiguities, assumptions
                )
            except Exception as exc:
                print(f"[RequirementAgent] LLM unavailable; using deterministic fallback: {exc}")

        return NormalizedRequirement(
            original_text=raw_text,
            requirement_type=requirement_type,
            is_ambiguous=is_ambiguous,
            normalized_text=normalized_text,
            ambiguities=ambiguities,
            assumptions=assumptions,
            codebase_path=codebase_path,
        )

    def _llm_refine(self, raw_text, requirement_type, codebase_path, fallback_normalized, fallback_ambiguities, fallback_assumptions):
        from .llm_client import LLMClient
        prompt = f"""Analyze this software requirement for an engineering workflow.
Return ONLY JSON with keys: normalized_text (string), is_ambiguous (boolean), ambiguities (array of strings), assumptions (array of strings).
Do not invent requirements. If the ask is ambiguous, identify what is missing and propose explicit assumptions that require human approval.
Requirement type: {requirement_type.value}
Existing codebase path: {codebase_path or 'none'}
Requirement: {raw_text}
Deterministic fallback: {fallback_normalized}
"""
        data = self.llm.extract_json(self.llm.complete(
            "You are the requirement-analysis agent in a controlled software engineering workflow.", prompt, 1800
        ))
        return (
            str(data.get("normalized_text", fallback_normalized)),
            list(data.get("ambiguities", fallback_ambiguities)),
            list(data.get("assumptions", fallback_assumptions)),
            bool(data.get("is_ambiguous", bool(fallback_ambiguities))),
        )

    def _normalize(self, raw_text: str, req_type: RequirementType, is_ambiguous: bool) -> str:
        if is_ambiguous:
            return (
                f"[NEEDS CLARIFICATION] Original ask: \"{raw_text.strip()}\". "
                f"Cannot be safely decomposed into implementation tasks until "
                f"performance/scale targets are confirmed. Proceeding under "
                f"explicit, human-approved assumptions instead of guessing."
            )
        kind = "an enhancement to an existing system" if req_type == RequirementType.BROWNFIELD else "a new system"
        return f"Build {kind}: {raw_text.strip()}"
