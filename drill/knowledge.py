"""Load and cache immutable, versioned football indexes."""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from random import Random

from .catalog import load_indexes, open_catalog
from .resolver import PlayerResolver

BANK = Path(__file__).resolve().parent.parent / "data"
SEED_LENGTH = 36


class Knowledge:
    def __init__(self, version, players, questions, rarity):
        self.version = version
        self.players = players
        self.questions = questions
        self.rarity = rarity
        self.resolver = PlayerResolver(players)
        self.pools = defaultdict(lambda: defaultdict(list))
        for question in questions.values():
            self.pools[question["difficulty"]][question["template"]].append(question["id"])

    def sequence(self, seed, excluded=()):
        rng = Random(seed)
        used = set(excluded)
        sequence = []
        previous = None
        pattern = ("easy", "easy", "medium", "easy", "medium", "easy", "hard")
        for index in range(SEED_LENGTH):
            tier = pattern[index % len(pattern)]
            options = self.pools[tier]
            families = sorted(options)
            rng.shuffle(families)
            families.sort(key=lambda name: name == previous)
            for family in families:
                available = [key for key in options[family] if key not in used]
                if available:
                    chosen = rng.choice(available)
                    sequence.append(chosen)
                    used.add(chosen)
                    previous = family
                    break
            else:
                all_available = sorted(self.questions.keys() - set(sequence))
                chosen = rng.choice(all_available)
                sequence.append(chosen)
                used.add(chosen)
                previous = self.questions[chosen]["template"]
        return sequence


@lru_cache(maxsize=4)
def load_knowledge(version, directory=BANK):
    with open_catalog(directory / f"{version}.sqlite3.gz", version) as catalog:
        return Knowledge(version, *load_indexes(catalog))


def current_version(directory=BANK):
    return json.loads((directory / "manifest.json").read_text())["version"]
