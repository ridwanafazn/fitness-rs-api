"""Injury-to-body-part mapping.

The public API accepts common human terms (``knee``, ``lower back``, ``ACL``)
and converts them into the body parts the recommender understands.  Unknown
terms are rejected instead of silently ignored: silently dropping an injury is
the most dangerous failure mode for a fitness recommender.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Iterable, List, Set

from app.core.errors import UnknownInjuryError
from app.domain.constants import (
    INJURY_ALIASES,
    MUSCLE_TO_BODY_PART,
    BodyPart,
    normalise_injury_token,
    supported_injury_terms,
)
from app.domain.models import Exercise
from app.domain.movement_limits import INJURY_EXERCISE_LIMITS


@dataclass(frozen=True)
class InjuryRestrictions:
    """Everything a set of injuries rules out: body parts and single exercises."""

    body_parts: FrozenSet[BodyPart] = frozenset()
    exercise_ids: FrozenSet[str] = frozenset()

    def blocks(self, exercise: Exercise) -> bool:
        return (
            exercise.body_part in self.body_parts or exercise.exercise_id in self.exercise_ids
        )


def restrictions_for(injuries: Iterable[str]) -> InjuryRestrictions:
    """Resolve injury terms to restrictions, rejecting unknown terms."""

    terms = list(injuries)
    return InjuryRestrictions(
        body_parts=frozenset(map_injury_to_body_parts(terms)),
        exercise_ids=frozenset().union(*(_exercise_limits(term) for term in terms)),
    )


def _exercise_limits(raw: str) -> FrozenSet[str]:
    term = normalise_injury_token(raw)
    if term not in INJURY_EXERCISE_LIMITS and term not in INJURY_ALIASES:
        # A muscle name gets the limits of the body part it belongs to.
        part = MUSCLE_TO_BODY_PART.get(term)
        term = part.value if part else term
    return INJURY_EXERCISE_LIMITS.get(term, frozenset())


def map_injury_to_body_parts(injuries: Iterable[str]) -> Set[BodyPart]:
    """Return every body part that should be avoided for the given injuries.

    Raises:
        UnknownInjuryError: if any term is not part of the supported vocabulary.
    """

    mapped: Set[BodyPart] = set()
    unknown: List[str] = []

    for raw in injuries:
        term = normalise_injury_token(raw)
        if not term:
            continue
        if term in INJURY_ALIASES:
            mapped.update(INJURY_ALIASES[term])
            continue
        if term in MUSCLE_TO_BODY_PART:
            mapped.add(MUSCLE_TO_BODY_PART[term])
            continue
        try:
            mapped.add(BodyPart(term))
        except ValueError:
            unknown.append(raw)

    if unknown:
        examples = ", ".join(sorted(supported_injury_terms())[:20])
        raise UnknownInjuryError(
            f"Nama cedera tidak dikenali: {', '.join(unknown)}.",
            details={
                "unknown_terms": unknown,
                "supported_examples": examples,
                "hint": (
                    "Gunakan body part (chest, back, shoulders), nama otot "
                    "(pectoralis major), atau istilah umum (knee, lower back, "
                    "elbow, wrist)."
                ),
            },
        )

    return mapped
