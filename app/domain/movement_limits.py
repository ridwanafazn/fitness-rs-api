"""Exercises to avoid per injury, beyond the injured body parts.

Body parts alone miss movements that load an injured joint from elsewhere:
running is ``cardio``, yet it is hard on a bad knee.  This is a conservative
heuristic, not medical advice, and should be reviewed by a qualified trainer.
Keys are dataset exercise IDs; a test checks that every ID exists.
"""

from __future__ import annotations

from typing import Dict, FrozenSet

# Running and jumping.
IMPACT = frozenset(
    {
        "2136",  # run
        "2135",  # run on treadmill
        "1928",  # high knee skips
        "1967",  # jumping jack
        "4275",  # butt kicks
        "293",  # burpee
        "4906",  # skip jump rope
        "1822",  # dumbbell plyo squat
    }
)
# Fast or deep knee and hip bending filed under cardio, abs or shoulders.
DEEP_BEND = frozenset(
    {
        "1929",  # high knee squat
        "2081",  # mountain climber
        "1592",  # bridge - mountain climber (cross body)
        "2619",  # push press
        "1479",  # barbell clean and press
    }
)
KNEELING = frozenset(
    {
        "1626",  # cable kneeling crunch
        "3570",  # wheel rollout
        "1460",  # assisted chest dip (kneeling)
        "435",  # cable kneeling triceps extension
    }
)
SINGLE_LEG = frozenset(
    {
        "146",  # dumbbell lunge
        "1550",  # barbell single leg split squat
        "1549",  # barbell side split squat
        "4921",  # dumbbell goblet split squat
        "28",  # barbell one leg squat
        "2906",  # kettlebell one legged deadlift
    }
)
# Body weight carried by the hands.
PUSH_UPS = frozenset(
    {
        "114",  # decline push-up
        "230",  # push-up
        "2670",  # deep push-up
        "1734",  # diamond push up
        "4980",  # reverse push up
        "113",  # close grip push up
        "293",  # burpee
        "2081",  # mountain climber
        "1592",  # bridge - mountain climber (cross body)
        "1594",  # bridge - straight arm
        "2824",  # cobra yoga pose
        "2247",  # standing wheel rollout
        "3570",  # wheel rollout
    }
)
DIPS = frozenset(
    {
        "111",  # chest dip
        "1460",  # assisted chest dip (kneeling)
        "262",  # triceps dip
        "4518",  # elbow dips
        "56",  # bench dip (knees bent)
        "2762",  # bench dip on floor
    }
)
OVERHEAD = frozenset(
    {
        "338",  # cable wide grip rear pulldown behind neck
        "5111",  # hanging toes to bar
        "1572",  # barbell upright row
        "5755",  # dumbbell biceps curl to shoulder press
        "425",  # cable high pulley overhead tricep extension
        "1645",  # cable overhead triceps extension
        "1881",  # dumbbell standing triceps extension
        "1840",  # dumbbell seated bench extension
        "3433",  # dumbbells seated triceps extension
        "2796",  # dumbbell bent arm pullover hold
        "1967",  # jumping jack
        "4906",  # skip jump rope
        "1480",  # barbell clean grip front squat
    }
)
DEEP_SHOULDER_STRETCH = frozenset(
    {
        "1759",  # dumbbell fly
        "5182",  # dumbbell incline around the world
        "1573",  # barbell wide bench press
        "330",  # smith wide grip decline bench press
    }
)
BEHIND_NECK = frozenset(
    {
        "338",  # cable wide grip rear pulldown behind neck
        "2239",  # standing behind neck press
        "1537",  # barbell seated behind head military press
        "240",  # smith behind neck press
        "1572",  # barbell upright row
        "1857",  # dumbbell shrug
        "5313",  # trap bar standing shrug
        "2186",  # sit-up
        "1452",  # 3/4 sit-up
    }
)
# Deadlifts, good mornings and swings.
HINGES = frozenset(
    {
        "1536",  # barbell romanian deadlift
        "4960",  # barbell sumo romanian deadlift
        "5382",  # barbell banded romanian deadlift
        "1483",  # barbell deadlift
        "1525",  # barbell rack pull
        "3462",  # dumbbell romanian deadlift
        "2906",  # kettlebell one legged deadlift
        "5343",  # kettlebell suitcase deadlift
        "5601",  # kettlebells sumo deadlift
        "392",  # smith stiff legged deadlift
        "2860",  # smith good morning off pins
        "244",  # smith deadlift
        "1567",  # barbell straight leg deadlift
        "1495",  # barbell good morning
        "4675",  # dumbbell swing
        "2000",  # kettlebell swing
    }
)
# Weight pressing down on the spine while standing.
SPINE_LOAD = frozenset(
    {
        "1477",  # barbell bench squat
        "2494",  # barbell sumo squat
        "18",  # barbell full squat
        "28",  # barbell one leg squat
        "1549",  # barbell side split squat
        "1550",  # barbell single leg split squat
        "1480",  # barbell clean grip front squat
        "14",  # barbell front chest squat
        "2798",  # barbell zercher squat hold
        "1502",  # barbell jefferson squat
        "258",  # smith squat
        "2206",  # smith hack squat
        "5217",  # smith sumo squat
        "1559",  # barbell standing leg calf raise
        "352",  # barbell floor calf raise
        "2239",  # standing behind neck press
        "2593",  # barbell standing military press
        "27557",  # barbell standing shoulders press
        "4269",  # barbell standing close grip military press
        "2619",  # push press
        "1479",  # barbell clean and press
        "5755",  # dumbbell biceps curl to shoulder press
        "1527",  # barbell rear delt row
    }
)
SPINE_FLEXION = frozenset(
    {
        "2186",  # sit-up
        "1452",  # 3/4 sit-up
        "2092",  # otis up
        "5801",  # weighted seated tuck crunch on floor
        "2283",  # weighted crunch
        "1626",  # cable kneeling crunch
        "1673",  # cable side bend
        "5111",  # hanging toes to bar
        "4853",  # vertical leg raise
        "2247",  # standing wheel rollout
        "3570",  # wheel rollout
    }
)

_KNEE = IMPACT | DEEP_BEND | KNEELING | SINGLE_LEG
_LOWER_BACK = IMPACT | HINGES | SPINE_LOAD | SPINE_FLEXION
_SHOULDER = PUSH_UPS | DIPS | OVERHEAD | BEHIND_NECK | DEEP_SHOULDER_STRETCH
_ELBOW = PUSH_UPS | DIPS
_ANKLE = IMPACT | DEEP_BEND | SINGLE_LEG | frozenset({"4896"})  # incline treadmill walk
_HIP = IMPACT | DEEP_BEND | SINGLE_LEG | HINGES | frozenset({"4853", "5111"})  # leg raises
_LEG_STRAIN = IMPACT | DEEP_BEND

# Normalised injury term -> exercise IDs. Muscle names use their body part.
INJURY_EXERCISE_LIMITS: Dict[str, FrozenSet[str]] = {
    **dict.fromkeys(("knee", "knees", "acl", "meniscus", "patella"), _KNEE),
    **dict.fromkeys(
        ("lower back", "lowerback", "low back", "lumbago", "sciatica", "back"),
        _LOWER_BACK,
    ),
    **dict.fromkeys(("shoulder", "shoulders", "rotator cuff"), _SHOULDER),
    **dict.fromkeys(("elbow", "elbows", "tennis elbow", "tricep", "triceps"), _ELBOW),
    **dict.fromkeys(("wrist", "wrists"), PUSH_UPS | frozenset({"1479", "1480"})),
    **dict.fromkeys(("ankle", "ankles"), _ANKLE),
    **dict.fromkeys(("hip", "hips"), _HIP),
    "hernia": HINGES | SPINE_LOAD | SPINE_FLEXION,
    "neck": BEHIND_NECK,
    "chest": PUSH_UPS | DIPS | frozenset({"2796"}),  # pullover
    **dict.fromkeys(
        (
            "glute",
            "glutes",
            "quad",
            "quads",
            "quadriceps",
            "hamstring",
            "hamstrings",
            "calf",
            "calves",
        ),
        _LEG_STRAIN,
    ),
}
