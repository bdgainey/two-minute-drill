"""Resolve names against the entire catalog before checking question eligibility."""

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass

from rapidfuzz.distance import OSA

SUFFIX = re.compile(r" (jr|sr|ii|iii|iv|v)$")
POSSESSIVE = str.maketrans("", "", "'’‘ʼ")


def normalize(value):
    text = unicodedata.normalize("NFKD", value.casefold()).translate(POSSESSIVE)
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join("".join(char if char.isalpha() else " " for char in text).split())


def deletes(value):
    return {value, *(value[:i] + value[i + 1 :] for i in range(len(value)))}


@dataclass(frozen=True)
class Match:
    status: str
    ids: tuple[str, ...] = ()


class PlayerResolver:
    def __init__(self, players):
        self.exact = defaultdict(set)
        self.short = defaultdict(set)
        self.index = defaultdict(set)
        for pid, player in players.items():
            for alias in (player["name"], *player.get("aliases", [])):
                name = normalize(alias)
                if not name:
                    continue
                self.exact[name].add(pid)
                stem = SUFFIX.sub("", name)
                # Compact spelling covers separated initials, hyphens and missing spaces.
                self.short[stem.replace(" ", "")].add(pid)
                words = stem.split()
                if len(words) > 1:
                    self.short[words[-1]].add(pid)
                    self.short[words[0][0] + words[-1]].add(pid)
                    if len(stem) >= 8 and len(words[0]) > 1:
                        for key in deletes(stem):
                            self.index[key].add(stem)
        self.names = defaultdict(set)
        for name, ids in self.exact.items():
            self.names[SUFFIX.sub("", name)].update(ids)

    @staticmethod
    def choose(ids):
        if not ids:
            return Match("unknown")
        if len(ids) == 1:
            return Match("matched", tuple(ids))
        return Match("ambiguous", tuple(sorted(ids))) if len(ids) <= 6 else Match("incomplete")

    def resolve(self, value):
        name = normalize(value)
        if name in self.exact:
            return self.choose(self.exact[name])
        stem = SUFFIX.sub("", name)
        if name != stem:
            return Match("unknown")  # Preserve suffixes on unfamiliar full names.
        shortcut = self.short.get(stem.replace(" ", ""))
        if shortcut:
            if " " not in name and len(name) < 5:
                return Match("incomplete")
            return self.choose(shortcut)

        tokens = stem.split()
        if len(tokens) < 2 or len(stem) < 8 or min(map(len, tokens)) < 2:
            return Match("incomplete" if tokens else "unknown")

        matches = set()
        candidates = {candidate for key in deletes(stem) for candidate in self.index.get(key, ())}
        for candidate in candidates:
            words = candidate.split()
            if len(words) != len(tokens) or (words[0] != tokens[0] and words[-1] != tokens[-1]):
                continue
            if OSA.distance(stem, candidate, score_cutoff=1) <= 1:
                matches.update(self.names[candidate])
        return self.choose(matches)
