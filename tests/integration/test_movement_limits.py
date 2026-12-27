"""Injury limits per movement, checked against the real dataset."""

from __future__ import annotations

from itertools import combinations

import pytest

from app.core.errors import InvalidInputError
from app.domain.constants import (
    INJURY_ALIASES,
    MUSCLE_TO_BODY_PART,
    BodyPart,
    Equipment,
    Focus,
    Gender,
    is_valid_injury_term,
)
from app.domain.focus import num_exercises_for_focus
from app.domain.injuries import InjuryRestrictions, restrictions_for
from app.domain.movement_limits import INJURY_EXERCISE_LIMITS
from app.domain.rules import build_rule_result
from app.services.dataset import load_dataset
from app.services.exercise_filter import filter_exercises, parts_to_avoid

RUN_AND_JUMP = {
    "run",
    "run on treadmill",
    "high knee skips",
    "jumping jack",
    "butt kicks",
    "burpee",
    "skip jump rope",
}


@pytest.fixture(scope="module")
def dataset(dataset_path):
    return load_dataset(dataset_path)


@pytest.mark.integration
def test_every_limit_names_a_real_term_and_exercise(dataset):
    known = {exercise.exercise_id for exercise in dataset.exercises}
    for term, exercise_ids in INJURY_EXERCISE_LIMITS.items():
        assert is_valid_injury_term(term), term
        assert exercise_ids <= known, (term, exercise_ids - known)


@pytest.mark.integration
@pytest.mark.parametrize("term", ["knee", "Knee pain", "ankle", "hip", "lower back", "calves"])
def test_running_and_jumping_are_blocked(dataset, term):
    allowed = {
        exercise.exercise_name.lower()
        for exercise in dataset.exercises
        if not restrictions_for([term]).blocks(exercise)
    }
    assert not allowed & RUN_AND_JUMP
    assert "walking on treadmill" in allowed


@pytest.mark.integration
def test_a_muscle_gets_the_limits_of_its_body_part():
    for muscle, part in MUSCLE_TO_BODY_PART.items():
        limits = INJURY_EXERCISE_LIMITS.get(part.value, frozenset())
        if muscle not in INJURY_ALIASES:
            assert restrictions_for([muscle]).exercise_ids == limits, muscle


@pytest.mark.integration
def test_no_injury_blocks_nothing(dataset):
    assert not any(restrictions_for([]).blocks(exercise) for exercise in dataset.exercises)


@pytest.mark.integration
def test_limits_never_leave_a_day_without_enough_exercises(dataset):
    """Every plan that body-part limits alone allowed must still be possible."""

    terms = sorted(set(INJURY_ALIASES) | set(INJURY_EXERCISE_LIMITS) | set(MUSCLE_TO_BODY_PART))
    cases = {restrictions_for([term]) for term in terms}
    cases |= {restrictions_for(pair) for pair in combinations(terms, 2)}

    def enough(focus: Focus, restrictions: InjuryRestrictions, equipment: set) -> bool:
        required = num_exercises_for_focus(focus)
        pool = filter_exercises(
            dataset,
            focus=focus,
            restrictions=restrictions,
            preferred_equipment=equipment,
            required=required,
        )
        return len(pool) >= required

    def possible(restrictions: InjuryRestrictions, gender: Gender, bmi: float, days: int) -> bool:
        try:
            schedule = build_rule_result(
                gender=gender,
                bmi=bmi,
                available_days=days,
                injured_body_parts=parts_to_avoid(dataset, restrictions),
            ).schedule
        except InvalidInputError:
            return False
        return all(
            enough(focus, restrictions, equipment)
            for focus in set(schedule.values())
            for equipment in (set(), {Equipment.BODY_WEIGHT})
        )

    failures = [
        (gender.value, bmi, days, sorted(part.value for part in case.body_parts))
        for case in cases
        for gender in Gender
        for bmi in (22.0, 30.0)
        for days in range(1, 6)
        if possible(InjuryRestrictions(body_parts=case.body_parts), gender, bmi, days)
        and not possible(case, gender, bmi, days)
    ]
    assert not failures, failures[:10]


@pytest.mark.integration
def test_knee_plan_has_no_running_through_the_api(client, valid_payload):
    for seed in range(5):
        response = client.post(
            "/api/v1/recommendation/",
            json={**valid_payload, "injuries": ["knee"], "weight_kg": 95, "seed": seed},
        )
        assert response.status_code == 201, response.text
        names = {
            exercise["exercise_name"].lower()
            for day in response.json()["days"]
            for exercise in day["exercises"]
        }
        assert not names & RUN_AND_JUMP


def test_blocks_by_body_part_and_by_exercise(dataset):
    exercise = dataset.exercises[0]
    assert InjuryRestrictions(body_parts=frozenset({exercise.body_part})).blocks(exercise)
    assert InjuryRestrictions(exercise_ids=frozenset({exercise.exercise_id})).blocks(exercise)
    other = next(part for part in BodyPart if part is not exercise.body_part)
    assert not InjuryRestrictions(body_parts=frozenset({other})).blocks(exercise)
