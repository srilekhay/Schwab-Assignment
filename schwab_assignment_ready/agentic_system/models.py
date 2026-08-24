"""
Shared data structures passed between agents and the orchestrator.

Keeping these as plain dataclasses (not a framework's proprietary
"message" type) is a deliberate choice: it makes the hand-off between
agents easy to inspect, log, and explain -- you can print any of these
objects and see exactly what one agent gave the next one.
"""
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum


class RequirementType(str, Enum):
    GREENFIELD = "greenfield"
    BROWNFIELD = "brownfield"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class NormalizedRequirement:
    original_text: str
    requirement_type: RequirementType
    is_ambiguous: bool
    normalized_text: str
    ambiguities: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    codebase_path: Optional[str] = None


@dataclass
class Task:
    id: str
    name: str
    description: str
    task_type: str  # "analysis" | "design" | "schema" | "code" | "test" | "doc"
    depends_on: List[str] = field(default_factory=list)


@dataclass
class Plan:
    requirement: NormalizedRequirement
    tasks: List[Task]
    notes: List[str] = field(default_factory=list)


@dataclass
class ValidationResult:
    passed: bool
    issues: List[str] = field(default_factory=list)
    risk_level: str = "low"  # low | medium | high


@dataclass
class TaskResult:
    task_id: str
    status: TaskStatus
    attempts: int
    artifact_summary: str
    artifact_path: Optional[str] = None
    validation: Optional[ValidationResult] = None
