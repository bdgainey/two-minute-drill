import random


PLAY_TYPES = {
    "common": {
        "type": "run",
        "label": "SHORT GAIN",
        "min": 5,
        "max": 10
    },
    "uncommon": {
        "type": "run",
        "label": "BIG RUN",
        "min": 12,
        "max": 20
    },
    "rare": {
        "type": "pass",
        "label": "DEEP PASS",
        "min": 25,
        "max": 35
    },
    "hail_mary": {
        "type": "hail_mary",
        "label": "HAIL MARY!"
    }
}


def evaluate_play(rarity, ball_on, matched_name=None):
    if not 0 <= ball_on <= 100:
        raise ValueError("Invalid field position")

    # wrong answer
    if rarity not in PLAY_TYPES:
        return {
            "correct": False,
            "matchedName": None,
            "rarity": None,
            "play": {
                "type": "incomplete",
                "label": "INCOMPLETE",
                "yards": 0
            },
            "ballOn": ball_on,
            "touchdown": False
        }

    play = PLAY_TYPES[rarity]
    yards_remaining = 100 - ball_on

    # yards gained
    if rarity == "hail_mary":
        yards = yards_remaining
    else:
        yards = min(
            random.randint(play["min"], play["max"]),
            yards_remaining
        )

    new_position = ball_on + yards
    touchdown = new_position == 100

    # play
    label = play["label"]

    if touchdown and rarity != "hail_mary":
        label = "TOUCHDOWN!"

    return {
        "correct": True,
        "matchedName": matched_name,
        "rarity": rarity,
        "play": {
            "type": play["type"],
            "label": label,
            "yards": yards
        },
        "ballOn": new_position,
        "touchdown": touchdown
    }
