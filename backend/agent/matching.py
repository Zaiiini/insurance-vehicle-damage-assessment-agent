# """Step 5: match each damage mask to a car part (mask overlap) and apply severity rules."""
# from dataclasses import dataclass
# from typing import List, Optional

# from agent.segmentation import Segment
# from config import settings

# UNIDENTIFIED = "unidentified"
# _SEVERE_WORDS = ("broken", "shatter", "missing", "crush", "smash", "hole", "detach")
# _LEVELS = ["minor", "moderate", "severe"]


# @dataclass
# class Match:
#     damage: Segment
#     part: str
#     part_confidence: Optional[float]
#     overlap_ratio: float        # share of the damage mask lying inside the part
#     part_damage_ratio: float    # share of the part mask that is damaged
#     severity: str


# def severity_rule(part_damage_ratio: float, damage_label: str, confidence: float) -> str:
#     """Tunable rules: bigger share of the part damaged = worse; some damage types bump the level."""
#     if part_damage_ratio < 0.03:
#         level = 0
#     elif part_damage_ratio < 0.12:
#         level = 1
#     else:
#         level = 2
#     label = damage_label.lower()
#     if any(w in label for w in _SEVERE_WORDS) and level < 2:
#         level += 1
#     if confidence < 0.4 and level > 0:   # not sure it is that bad
#         level -= 1
#     return _LEVELS[level]


# def match_damage_to_parts(damages: List[Segment], parts: List[Segment]) -> List[Match]:
#     matches: List[Match] = []
#     for d in damages:
#         d_area = d.area
#         best_part: Optional[Segment] = None
#         best_inter = 0
#         for p in parts:
#             inter = int((d.mask & p.mask).sum())
#             if inter > best_inter:
#                 best_inter, best_part = inter, p
#         overlap = best_inter / d_area if d_area else 0.0

#         if best_part is not None and overlap >= settings.MIN_PART_OVERLAP:
#             ratio = best_inter / max(best_part.area, 1)
#             matches.append(Match(d, best_part.label, best_part.confidence, round(overlap, 3), round(ratio, 3),
#                                  severity_rule(ratio, d.label, d.confidence)))
#         else:
#             # Damage was found, but we cannot tell which part it is on
#             matches.append(Match(d, UNIDENTIFIED, None, round(overlap, 3), 0.0,
#                                  severity_rule(0.05, d.label, d.confidence)))
#     return matches


"""Step 5: match each damage mask to a car part (mask overlap) and apply severity rules."""
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from agent.segmentation import Segment
from config import settings

UNIDENTIFIED = "unidentified"
_SEVERE_WORDS = ("broken", "shatter", "missing", "crush", "smash", "hole", "detach")
_LEVELS = ["minor", "moderate", "severe"]


@dataclass
class Match:
    damage: Segment
    part: str
    part_confidence: Optional[float]
    overlap_ratio: float        # share of the damage mask lying inside the part
    part_damage_ratio: float    # share of the part mask that is damaged
    severity: str


def severity_rule(damage_ratio: float, damage_label: str, confidence: float) -> str:
    """Bigger damaged share = worse; some damage types bump the level.

    Confidence is deliberately not used to lower severity: being unsure
    of a detection does not make the damage smaller.
    """
    if damage_ratio < 0.03:
        level = 0
    elif damage_ratio < 0.12:
        level = 1
    else:
        level = 2
    label = damage_label.lower()
    if any(w in label for w in _SEVERE_WORDS) and level < 2:
        level += 1
    return _LEVELS[level]


def _car_area(damages: List[Segment], parts: List[Segment]) -> int:
    """Approximate visible car area in pixels."""
    if not damages:
        return 0
    if not parts:
        return damages[0].mask.size  # no parts found: fall back to image area
    car = np.zeros(damages[0].mask.shape, dtype=bool)
    for s in [*damages, *parts]:
        car |= s.mask.astype(bool)
    return int(car.sum())


def match_damage_to_parts(damages: List[Segment], parts: List[Segment]) -> List[Match]:
    matches: List[Match] = []
    car_area = _car_area(damages, parts)

    for d in damages:
        d_mask = d.mask.astype(bool)
        d_area = int(d_mask.sum())
        best_overlap = 0.0
        hits = []

        for p in parts:
            p_mask = p.mask.astype(bool)
            inter = int((d_mask & p_mask).sum())
            if inter == 0:
                continue
            overlap = inter / d_area
            best_overlap = max(best_overlap, overlap)
            if overlap >= settings.MIN_PART_OVERLAP:
                ratio = inter / int(p_mask.sum())
                hits.append((overlap, ratio, p))

        if not hits:
            # Part unknown: grade by the damage's share of the visible car
            car_share = d_area / car_area if car_area else 0.0
            matches.append(Match(d, UNIDENTIFIED, None, round(best_overlap, 3), 0.0,
                                 severity_rule(car_share, d.label, d.confidence)))
            continue

        for overlap, ratio, p in sorted(hits, key=lambda h: h[0], reverse=True):
            matches.append(Match(d, p.label, p.confidence, round(overlap, 3), round(ratio, 3),
                                 severity_rule(ratio, d.label, d.confidence)))
    return matches