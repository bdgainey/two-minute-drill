# Name recognition and rarity

The resolver identifies an NFL player before checking whether they qualify. The index includes historical same-name players. A known ineligible identity remains ineligible even when an eligible player has a similar name.

```text
normalize case, Unicode, accents, punctuation and spaces
look up the canonical full name or verified alias
try compact names, initials and surnames
retrieve fuzzy candidates through single-character deletion keys
rank candidates by optimal string alignment distance
require one unchanged name token at an edge and at most one edit
accept a unique identity, ask for a choice, or reject
verify the chosen player ID against the question-answer index
```

Apostrophes are removed and hyphens become token boundaries. Compact spelling handles punctuation and initials. Exact suffixes take precedence. A suffix-free match keeps all matching players, so “Robert Griffin” requires a choice. An unfamiliar supplied suffix does not collapse to a shorter name. Clear single-character edits or adjacent transpositions qualify on names of at least eight characters. When two identities are equally plausible, the resolver asks which one the player meant. Very broad candidate sets require more detail. No suggestion includes eligibility.

Exact lookup is linear in input length. Deletion keys require O(L²) character copies for input length L. RapidFuzz scores only the candidates in the resulting buckets. The input limit is 80 characters. The hard one-edit threshold favors avoiding a wrong acceptance. Evaluation compares it against canonical-only lookup. [Evaluation](EVALUATION.md)

## Rarity

Prominence estimates combine log-scaled games with recorded stats, the highest of several scaled career production values, recorded seasons, and a small recency term. Each question ranks its eligible identities by this estimate. A rank of 1 is the least prominent answer for that question and 0 is the most prominent. These are estimated ranks and do not represent player submission percentages.

Common answers have rarity below 0.34 and gain 5–10 yards. Uncommon answers start at 0.34 and gain 12–20. Rare answers start at 0.80 and gain 25–35. Gains interpolate within each tier and stop at the goal line.

A Hail Mary requires rarity of at least 0.985, at least 40 eligible players, absolute prominence of 1.8, two previous correct plays, and 30 or more yards to go. The prominence floor limits instant wins based on exceptionally sparse records. Qualifying Hail Marys score from the current spot.

## Empirical calibration

Run `.venv/bin/python -m scripts.rarity_report td-00-0033873` to examine accepted answers in completed official drives for the current catalog. It keeps the earliest accepted identity per guest and question. A 40-observation prior weighted by the prominence estimate smooths frequencies. The report withholds observed estimates below 80 distinct contributors. Gameplay uses frozen estimates today. Review real usage and abuse patterns before introducing a new scoring version.
