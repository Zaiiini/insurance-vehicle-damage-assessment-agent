"""Fixed safety rules for the "Safety & next steps" PDF.

This file is DATA, not logic: every sentence a policyholder reads comes from here, so the insurer can review and
approve it. Change RULES_VERSION whenever the wording or a verdict changes; each PDF prints the version it used.

How a finding is matched
- Its part is mapped to a PART_GROUP (see below), its damage type and severity come from the model / adjuster.
- RULES are checked top to bottom; the FIRST rule whose conditions all match is used (so specific rules come first).
- The car's overall verdict is the WORST verdict among all findings: stop > care > ok.

A rule's `when` may contain:  damage (list), groups (list), severity (list). A missing key matches anything.
"""

RULES_VERSION = "2026.1"

# Verdict levels, mildest first
OK, CARE, STOP = "ok", "care", "stop"
VERDICT_ORDER = [OK, CARE, STOP]
VERDICT_TEXT = {
    STOP: "Please do not drive your car",
    CARE: "You can drive, but carefully and with limits",
    OK: "Your car looks safe to drive",
}

PART_GROUPS = {
    "windshield": ["windshield"],
    "windows": ["back-windshield", "front-window", "back-window"],
    "lights": ["headlight", "tail-light"],
    "wheels": ["front-wheel", "back-wheel"],
    "front": ["front-bumper", "hood", "grille", "fender"],
    "rear": ["back-bumper", "trunk", "quarter-panel"],
    "sides": ["front-door", "back-door", "rocker-panel"],
    "mirror": ["mirror"],
    "other": ["roof", "license-plate"],
    "unknown": ["unidentified"],
}

RULES = [
    # ---------------------------------------------------------------- tires & wheels
    {
        "id": "TIRE-01", "when": {"damage": ["tire_flat"]}, "verdict": STOP,
        "title": "Flat tire",
        "reason": "A flat tire makes the car unsafe to drive, even for a short distance.",
        "steps": [
            "Do not drive on the flat tire, not even slowly to a garage.",
            "If it is safe, fit the spare wheel. Otherwise call roadside assistance.",
            "Ask the garage to check the wheel rim as well as the tire.",
        ],
    },
    {
        "id": "WHEEL-01", "when": {"groups": ["wheels"]}, "verdict": CARE,
        "title": "Damaged wheel",
        "reason": "A damaged wheel rim can lead to a sudden tire failure.",
        "steps": [
            "Drive slowly and avoid motorways until the wheel has been checked.",
            "Stop driving if the steering shakes or the car pulls to one side.",
            "Have the wheel and tire inspected soon.",
        ],
    },
    # ---------------------------------------------------------------- glass
    {
        "id": "GLASS-01", "when": {"damage": ["glass_shatter"], "groups": ["windshield"]}, "verdict": STOP,
        "title": "Broken windscreen",
        "reason": "A broken windscreen blocks your view and no longer protects you properly.",
        "steps": [
            "Do not drive the car. Arrange towing or a mobile glass repair service.",
            "Cover the opening with a sheet or plastic if rain is expected.",
            "Wear gloves if you remove loose glass from the seats or dashboard.",
        ],
    },
    {
        "id": "GLASS-02", "when": {"damage": ["glass_shatter"]}, "verdict": CARE,
        "title": "Broken window or rear screen",
        "reason": "A broken window lets in weather and makes the car easy to break into.",
        "steps": [
            "Wear gloves and carefully clear loose glass from inside the car.",
            "Cover the opening with strong plastic and tape until it is repaired.",
            "Do not leave valuables in the car.",
            "If the rear screen is broken, use your side mirrors and drive carefully.",
        ],
    },
    {
        "id": "CRACK-01", "when": {"damage": ["crack"], "groups": ["windshield"], "severity": ["moderate", "severe"]},
        "verdict": STOP,
        "title": "Cracked windscreen",
        "reason": "A large windscreen crack can spread suddenly and block your view.",
        "steps": [
            "Do not drive until the windscreen has been inspected.",
            "Keep the car out of direct sun and avoid slamming the doors, so the crack does not spread.",
        ],
    },
    {
        "id": "CRACK-02", "when": {"damage": ["crack"], "groups": ["windshield", "windows"]}, "verdict": CARE,
        "title": "Small crack in the glass",
        "reason": "Small cracks in glass can grow with heat and vibration.",
        "steps": [
            "Do not point the heater or air conditioning straight at the glass.",
            "Book a glass repair soon. Small cracks are often repairable if fixed early.",
        ],
    },
    # ---------------------------------------------------------------- lights
    {
        "id": "LAMP-01", "when": {"damage": ["lamp_broken"], "groups": ["lights"]}, "verdict": CARE,
        "title": "Broken light",
        "reason": "A broken light makes it harder for you to see, or for others to see you.",
        "steps": [
            "Do not drive after dark, or in rain or fog, until the light is replaced.",
            "Check that your brake lights and indicators still work (ask someone to look).",
            "Driving without working lights can get you a traffic fine.",
        ],
    },
    {
        "id": "LAMP-02", "when": {"damage": ["lamp_broken"]}, "verdict": CARE,
        "title": "Broken lamp",
        "reason": "A broken lamp can affect how well other drivers see you.",
        "steps": [
            "Avoid driving at night or in poor weather until it is repaired.",
            "Check all your lights work before you drive.",
        ],
    },
    # ---------------------------------------------------------------- body
    {
        "id": "FRONT-01", "when": {"groups": ["front"], "severity": ["severe"]}, "verdict": STOP,
        "title": "Heavy damage to the front of the car",
        "reason": "Heavy front damage can affect the radiator, engine or headlights.",
        "steps": [
            "Do not drive. Arrange towing to a garage.",
            "Look under the car for leaking fluid. If you see any, do not start the engine.",
            "Do not open the bonnet if it is bent and will not open normally.",
        ],
    },
    {
        "id": "FRONT-02", "when": {"groups": ["front"], "severity": ["moderate"]}, "verdict": CARE,
        "title": "Damage to the front of the car",
        "reason": "Front damage can hide problems you cannot see in a photo.",
        "steps": [
            "Before driving, check the bonnet closes and locks properly.",
            "Check there are no warning lights on the dashboard and no fluid under the car.",
            "Make sure both headlights still work and point straight.",
        ],
    },
    {
        "id": "SIDE-01", "when": {"groups": ["sides"], "severity": ["severe", "moderate"]}, "verdict": CARE,
        "title": "Damaged door or side panel",
        "reason": "A damaged door may not close or lock properly.",
        "steps": [
            "Check every door opens, closes and locks.",
            "If a door will not close fully, do not drive the car.",
            "Avoid using a damaged door if it sticks, to prevent further damage.",
        ],
    },
    {
        "id": "REAR-01", "when": {"groups": ["rear"], "severity": ["severe"]}, "verdict": CARE,
        "title": "Heavy damage to the rear of the car",
        "reason": "Rear damage can affect the boot lock, rear lights and exhaust.",
        "steps": [
            "Check the boot closes and locks, and that the rear lights and indicators work.",
            "Listen for a loud or rattling exhaust. If you hear one, have it checked before long trips.",
        ],
    },
    {
        "id": "MIRROR-01", "when": {"groups": ["mirror"]}, "verdict": CARE,
        "title": "Damaged mirror",
        "reason": "A damaged mirror makes lane changes and reversing less safe.",
        "steps": [
            "Adjust your other mirrors and take extra care when changing lanes.",
            "Replace the mirror before long journeys.",
        ],
    },
    {
        "id": "UNKNOWN-01", "when": {"groups": ["unknown"]}, "verdict": CARE,
        "title": "Damage we could not place exactly",
        "reason": "We found damage but could not tell exactly which part it is on.",
        "steps": [
            "Walk around the car and check the area shown in your photos.",
            "Check doors, lights and the bonnet or boot work normally before driving.",
            "Adding a wider photo of that area helps us finish your assessment.",
        ],
    },
    {
        "id": "SCRATCH-01", "when": {"damage": ["scratch"], "severity": ["severe"]}, "verdict": OK,
        "title": "Deep scratches",
        "reason": "Scratches do not usually affect safety.",
        "steps": [
            "If bare metal is showing, cover it with tape before rain to stop rust.",
            "Wash the area gently. Do not use polish until it has been assessed.",
        ],
    },
    {
        "id": "SCRATCH-02", "when": {"damage": ["scratch"]}, "verdict": OK,
        "title": "Scratches",
        "reason": "Scratches are cosmetic and do not affect safety.",
        "steps": ["No action needed for safety. Keep the area clean until it is repaired."],
    },
    {
        "id": "DENT-01", "when": {"damage": ["dent", "crack"]}, "verdict": OK,
        "title": "Dents or cracks in a body panel",
        "reason": "Small body damage does not usually affect safety.",
        "steps": [
            "Check for loose or sharp pieces that could fall off while driving.",
            "Check nearby doors, lights and lids still work normally.",
        ],
    },
    # ---------------------------------------------------------------- fallback (keep last)
    {
        "id": "OTHER-01", "when": {}, "verdict": CARE,
        "title": "Other damage",
        "reason": "Some damage could not be matched to a standard rule.",
        "steps": ["Have the car checked by a garage before long journeys."],
    },
]

NO_DAMAGE = {
    "id": "NONE-01", "verdict": OK,
    "title": "No visible damage found",
    "reason": "We did not find visible damage in your photos.",
    "steps": ["If you notice anything unusual while driving, stop and have the car checked."],
}

# ---------------------------------------------------------------- general advice, printed on every PDF
WARNING_SIGNS = [
    "a warning light on the dashboard",
    "fluid leaking under the car",
    "the steering pulling to one side or shaking",
    "new noises, smoke or a burning smell",
    "brakes that feel different",
]

DONTS = [
    "Do not start repairs before your claim is approved. Unapproved repairs may not be covered.",
    "Do not throw away damaged parts. The adjuster may need to see them.",
    "Do not agree who was at fault with another driver. Just exchange details.",
]

KEEP = [
    "All photos of the damage and the place where it happened",
    "Receipts for towing, taxis or emergency repairs",
    "The police report or reference number, if another person or vehicle was involved",
    "The other driver's name, phone number, plate number and insurance details",
]
