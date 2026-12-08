# Repository assessment

The local checkout was at `9fae98b` with an untracked developer `venv/`. The release branch starts from GitHub main at `a603dbc`, which incorporates contributor PR #3. Remote topic branches were question-generator and typos, both represented in that history. The virtual environment is preserved and ignored.

Flask served a single template and had no gameplay API, database, environment configuration, deployment pipeline or tests. Vanilla JS held the timer, field position and outcome, replaying one mock question with five names. The upstream typo PR indexed single deletions in those five names. The separate Python rarity module defined four play tiers and bounded gains. The canvas handled formations, runs, passes and end-zone movement. The 600 prompt definitions contained 496 franchise pairs, 64 opponent yardage prompts and 40 QB touchdown prompts. There were no answer sets or pinned upstream inputs. The generator imported Polars and nflreadpy, but the runtime only needed Flask.

Implementation order was verified snapshot and question generation, canonical resolver and scoring, persistent game and API, browser experience, then verification and release packaging. The canvas, prompt IDs, scoring bands and deletion-index approach carry forward.
