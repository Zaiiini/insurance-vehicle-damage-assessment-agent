"""Step 6: is there enough evidence to write a report?"""
from dataclasses import dataclass, field
from typing import List

from agent.matching import UNIDENTIFIED, Match
from config import settings


@dataclass
class Decision:
    ok: bool
    overall: float
    reasons: List[str] = field(default_factory=list)


def evaluate(matches: List[Match], n_good_photos: int) -> Decision:
    if not matches:
        if n_good_photos < settings.MIN_PHOTOS_WHEN_NO_DAMAGE:
            return Decision(False, 0.0, [
                "No damage was detected in the only usable photo. Please add close-ups and "
                "wider shots of the damaged area from other angles."
            ])
        return Decision(True, 0.6, [])

    reasons: List[str] = []
    identified = [m for m in matches if m.part != UNIDENTIFIED]
    mean_conf = sum(m.damage.confidence for m in matches) / len(matches)
    identified_share = len(identified) / len(matches)

    if not identified:
        reasons.append("Damage was found but we could not tell which car part it is on. "
                       "Please add wider photos showing the whole panel.")
    if mean_conf < settings.MIN_MEAN_CONFIDENCE:
        reasons.append("Damage detection confidence is low. Please add sharper, well-lit close-ups.")

    overall = round(0.7 * mean_conf + 0.3 * identified_share, 3)
    return Decision(not reasons, overall, reasons)
