"""Domain models and data transfer objects for the Kindergarten Staff Scheduling Assistant.

This module defines the core data contracts shared across modules. It includes
all data structures needed for Scenario 1 (filtering and ranking candidates),
while also defining the extensible fields required for future MVP phases
(such as candidate phone numbers for WhatsApp messaging, absence lifecycle
statuses for assignment closure, and dynamic constraint models for re-ranking).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

try:
    from typing import Literal
except ImportError:
    from typing_extensions import Literal

from pydantic import BaseModel, Field


@dataclass
class Substitute:
    """Represents a kindergarten assistant / substitute staff member."""

    first_name: str
    last_name: str
    city: str
    neighborhood: str
    age: int
    experience_years: int
    certifications: List[str]
    phone_number: str
    available_days: List[str]
    id: Optional[int] = None
    available_start: str = "07:30"
    available_end: str = "15:00"


@dataclass
class GardenDistance:
    """Represents the pre-calculated travel distance from a substitute to a kindergarten."""

    substitute_id: int
    garden_name: str
    distance_km: float


@dataclass
class AbsenceRequest:
    """Represents a coordinator's report of a sudden staff absence at a kindergarten."""

    garden_name: str
    date: str
    start_time: str
    end_time: str
    absence_id: Optional[int] = None
    status: str = "OPEN"
    assigned_substitute_id: Optional[int] = None
    requirements: List[str] = field(default_factory=list)
    absent_staff_member: str = ""
    notes: str = ""
    assigned_candidate_name: Optional[str] = None
    arrival_time: Optional[str] = None
    created_at: str = ""


@dataclass
class CandidateMatch:
    """Represents a substitute eligible for an absence, populated with garden metrics."""

    substitute_id: int
    first_name: str
    last_name: str
    city: str
    neighborhood: str
    experience_years: int
    certifications: List[str]
    distance_km: float
    phone_number: str = ""
    available_start: str = "07:30"
    available_end: str = "15:00"


@dataclass
class ScoringWeights:
    """Heuristic scoring parameters used to evaluate candidate suitability."""

    experience_weight: float = 10.0
    distance_penalty_weight: float = 2.0
    delay_penalty_per_minute: float = 0.5
    base_score: float = 0.0
    certification_match_bonus: float = 15.0


@dataclass
class CandidateConstraint:
    """Constraints and availability feedback extracted from candidate conversations."""

    substitute_id: int
    delay_minutes: int = 0
    is_available: bool = True
    notes: str = ""


@dataclass
class RankedCandidate:
    """A scored substitute candidate sorted for presentation or placement."""

    candidate: CandidateMatch
    score: float
    rank: int
    breakdown: Dict[str, float] = field(default_factory=dict)


@dataclass
class DialogueContext:
    """Context information for managing arrival confirmation dialogue."""

    candidate_name: str
    garden_name: str
    shift_date: str
    shift_hours: str
    candidate_phone: str = ""
    chat_history: List[Dict[str, str]] = field(default_factory=list)

    @property
    def history(self) -> List[Dict[str, str]]:
        """Alias for chat_history to support multi-turn history access."""
        return self.chat_history

    @history.setter
    def history(self, val: List[Dict[str, str]]) -> None:
        self.chat_history = val


class ReplyExtractionSchema(BaseModel):
    """Pydantic schema for structured constraint extraction from candidate WhatsApp replies."""

    status: Literal["CONFIRMED", "DECLINED", "CONDITIONAL", "PENDING"] = Field(
        ...,
        description=(
            "CONFIRMED: unambiguous full on-time attendance. "
            "CONDITIONAL: agrees to attend with a concrete time constraint "
            "(late arrival, early leave, or a similar condition). "
            "DECLINED: explicitly declines or is unavailable. "
            "PENDING: uncertain or hesitating, a question, or a polite non-committal reply."
        ),
    )
    arrival_time: Optional[str] = Field(
        default=None,
        description="Arrival time in HH:MM format if arriving late or partially, otherwise null",
    )
    notes: str = Field(
        ..., description="Concise Hebrew summary of the candidate's reply in up to 10 words"
    )


@dataclass
class ExtractedConstraints:
    """Structured availability status and constraints extracted from dialogue."""

    willingness: str = "CONFIRMED"
    arrival_time: Optional[str] = None
    notes: str = "Stub confirmation"
    confidence: Optional[float] = None
    top_alternatives: Optional[List[Tuple[str, float]]] = None