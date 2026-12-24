"""Class names of the bundled models, offered as choices when a reviewer edits or adds a finding.
Kept static so the API process never has to load the (heavy) models just to list them."""
from agent.matching import UNIDENTIFIED

PARTS = [
    "front-bumper", "back-bumper", "hood", "trunk", "roof", "grille", "fender", "quarter-panel",
    "front-door", "back-door", "rocker-panel", "mirror", "headlight", "tail-light", "windshield",
    "back-windshield", "front-window", "back-window", "front-wheel", "back-wheel", "license-plate", UNIDENTIFIED,
]
DAMAGE_TYPES = ["dent", "scratch", "crack", "glass_shatter", "lamp_broken", "tire_flat"]
SEVERITIES = ["minor", "moderate", "severe"]
