# Evaluation

## Player-name recognition

The 19 development examples cover the initial requirements. The 61 held-out examples use different player identities and include typed variants, invalid names, ambiguities, and contextual cases. They are manually labeled and use no real player submissions. The benchmark runs each example 50 times after warm-up. The baseline performs exact canonical lookup after folding case and whitespace. The production resolver adds aliases, multiple normalization paths, a deletion index, an edit-distance check and explicit ambiguity handling. Two held-out inputs were labeled ambiguous after verifying multiple real identities share those names. The recognition thresholds were unchanged after the held-out run.

| Held-out measure | Exact baseline | Production |
|---|---:|---:|
| Overall accuracy | 47.54% | 88.52% |
| Identity precision | 93.75% | 100.00% |
| Identity recall | 35.71% | 83.33% |
| Identity F1 | 0.517 | 0.909 |
| False-positive rate | 5.26% | 0.00% |
| False-negative rate | 64.29% | 16.67% |
| Ambiguity precision | 75.00% | 100.00% |
| Ambiguity recall | 60.00% | 100.00% |
| Warm mean | 0.73 µs | 4.89 µs |
| Warm median | 0.70 µs | 3.71 µs |
| Warm p95 | 0.88 µs | 8.61 µs |
| Warm p99 | 1.20 µs | 10.38 µs |

Accuracy requires the correct resolved identity, an ambiguity for a labeled collision, more detail for an overbroad input, or rejection for unrelated text. Identity precision and recall focus on single-ID matches. False positives count single-ID acceptance of non-identity cases. Development accuracy was 94.74% for production and 42.11% for exact matching. Both methods classified eligibility correctly in all five held-out contextual cases.

| Held-out case group | Production correct |
|---|---:|
| Exact name or case and spacing variants | 9 / 9 |
| Single-edit names | 8 / 8 |
| Multi-edit names | 0 / 5 |
| Initials, hyphens, apostrophes, accents | 9 / 9 |
| Suffix and conflicting suffix | 4 / 4 |
| Unique surname or alias | 2 / 4 |
| Ambiguous or overbroad inputs | 8 / 8 |
| Eligible or ineligible known players | 5 / 5 |
| Fabricated names or unrelated input | 9 / 9 |

“Megatron” and “Chad Ochocinco” were unsupported aliases in the held-out catalog. Names with multiple altered tokens fell outside the confidence threshold. Zero observed false positives in this small sample does not establish a production false-positive rate. The JSON report contains every measured category and failure. [Recognition results](../evaluation/results/recognition.json)

## Drive simulation

Each model played 5,000 deterministic drives per clock policy, with 240 seeded question sequences. Models vary available knowledge, recall time, rarity preference, and deliberate Hail Mary selection. Family difficulty reduces recall on more specific questions. Raw inputs, human pressure and network behavior are approximations. These are simulations.

| Runoff | Casual win rate | Regular win rate | Expert win rate |
|---|---:|---:|---:|
| 5 seconds, release default | 1.30% | 65.60% | 99.98% |
| 8 seconds | 0.52% | 24.62% | 98.34% |
| 10 seconds, prototype rule | 0.26% | 10.22% | 91.90% |

The five-second setting and revised common-to-uncommon boundary shorten the effective drive for a broad football audience. With the release rules, the modeled regular fan averaged 71.13 yards. Winning regular drives averaged 8.47 correct answers. The expert model won quickly and could compete on the remaining clock. The casual model stayed difficult. Practice mode offers a way to learn the question families. Hail Marys occurred in 18 casual, 42 regular and 80 expert drives at five seconds. All results need calibration against human playtests. [Simulation results](../evaluation/results/simulation.json)

## Local application performance

Measurements used one Gunicorn worker, four threads and PostgreSQL in Docker on the development host. They are sequential loopback requests, so they exclude internet round-trip time and large-concurrency effects.

| Operation | Median | p95 |
|---|---:|---:|
| Generate a 36-question sequence | 0.188 ms | 0.224 ms |
| Calculate scoring from a warmed answer index | 0.001 ms | 0.001 ms |
| HTTP game start, 10 requests | 7.446 ms | 8.629 ms |
| HTTP answer, 50 requests | 5.545 ms | 9.262 ms |
| HTTP daily leaderboard, 30 requests | 5.340 ms | 11.252 ms |

Cold catalog loading took 881 ms. HTML, stylesheet, three scripts and the browser font totaled 78,159 uncompressed bytes. The warmed web container used about 267 MiB in a local Docker stats sample. The web image measured 207 MB. The offline ingest reads 55 source files and never runs in an answer request. [Performance results](../evaluation/results/performance.json)

```bash
.venv/bin/python -m scripts.evaluate
.venv/bin/python -m scripts.simulate
.venv/bin/python -m scripts.benchmark --url http://127.0.0.1:8080
```
