# IMPROVE – nordcast, run 01

Written 21 Nov 2026 in the worktree `~/Projects/_improve/nordcast`, branch `improve/run-01`, cut from `origin/main` at `1bcdce7`. Read against `~/Projects/PROJECT-STARTER.md` (sections 1, 6, 7), the repo's README, `notes/preregistration.md`, `notes/controls.md`, `notes/incidents.md`, `notes/sources.md`, `notes/limits.md`, `notes/literature.md`, `CHANGELOG.md`, `docs/README.md`, the `literature` branch and desk-core's `README.md`. Nothing in the record, the code or the pre-registration was changed by this session; only this file and `PARKING.md` were written.

## 1. State

**Commit read.** `1bcdce7` "Paper-format figures in the new look (#2)", 14 Nov 2026. The main checkout `~/nordcast` sits one commit behind at `8c69f58` (31 Oct). The last commits that touched the record are all from 31 Oct 2026 07:36–07:42 UTC (`3db71a9` scorecard, `d8870be` incidents, `8c69f58` literature).

**Tests, as run here (local Supabase on port 44332 was already up; nothing was started).**

| command | result |
|---|---|
| `env -u VIRTUAL_ENV uv run pytest` (the owner's standard check, default groups only) | **collection fails: 14 errors**, 2 skipped, in 2.6 s. `ModuleNotFoundError: numpy` / `pandas` in `tests/layers/test_core_*.py` (8 files), `test_figure_charts.py`, `test_model.py`, `test_pnl.py`, `test_positions.py`, `test_replay.py`, `test_risk.py`. numpy and pandas live in the optional `models` and `reports` groups. |
| `env -u VIRTUAL_ENV uv run --all-groups pytest -q` (first run) | **543 passed, 1 skipped** in 93 s. Skip: `test_challenger.py:62` "no trained models here". |
| same, second run a minute later | **536 passed, 8 skipped** in 71 s. 7 new skips: `test_interconnectors.py` (6) and `test_residual_load.py` (1) call `api.energidataservice.dk` live and got HTTP 429. |
| `env -u VIRTUAL_ENV uv run ruff check` | All checks passed. |
| `env -u VIRTUAL_ENV uv run ruff format --check .` | 168 files already formatted. |

So the suite is green only with `--all-groups`, and it is not offline: five test files hit the live API with no cassette (`test_interconnectors.py`, `test_sign_convention.py`, `test_residual_load.py`, `test_eds_definitions.py`, `test_source_and_series.py`; each skips on `httpx.HTTPError`, so rate limiting silently removes tests). The DB-backed tests need the local Supabase; `conftest.py` skips them when it is down.

**What works.** The freeze-and-score design is sound and the leakage controls hold up to a read:
- Every input is read through `history_asof(series, from, to, asof)` with `asof` = the freeze time (`src/nordcast/baselines.py`, `features.py`); the challenger reads at `min(now, T − h − 5 min)` (`challenger.py:72`), so live it sees no more than training did.
- `published_at` for live rows is the archive's pull time (`live.py:76`), which is later than true publication, so vintages err late, never early. Backfilled rows carry a nominal lag that also errs late (`sources/energinet.py` docstring).
- The database trigger `forecast_before_release` stamps `frozen_at = clock_timestamp()` and refuses a row at or after `scheduled_at` = ISP start − 1 min (`supabase/migrations/20261028120000_frozen_at_clock.sql`). `freeze_rows` separately refuses a freeze less than h minutes before the target (`freeze.py:143`).
- Times are UTC throughout; `calendar.isps()` yields 92/96/100 ISPs across clock changes and `conftest.py` loads the four days around the October 2026 change; `test_calendar.py::test_the_repeated_october_hour_keeps_distinct_deadlines` covers DST. Hour-of-day climatology uses the Copenhagen hour of the target only (`baselines.py:132`), so the repeated hour is counted into one bin, which is correct for the bar it is.
- The target is quarter-hourly from source (`ImbalancePrice`, 15-min `TimeUTC`); 5-minute production rows are averaged to the ISP only when all three are present (`energinet.py` docstring). No hourly-to-quarter-hourly conversion exists to leak through.
- Bands are scored as bands: pinball at q10/q50/q90, coverage of q10–q90, multiclass Brier for direction (`score.py:losses`). The scorecard's skill statistic is the pre-registered one: per-ISP loss difference, averaged per Copenhagen day, day-block bootstrap, 10,000 draws, seed 20261029 (`scorecard.py`). CRPS is not computed and cannot be from three quantiles; the mean pinball over the three is the pre-registered loss and is the right thing to keep.
- The frozen files verify. All 321 rows across `forecasts/frozen/dk1-2026-10-{28,29,30}.json` (12 + 204 + 105) recompute to their own `sha256` from the canonical JSON (sort_keys, compact separators, `sha256` key removed); every row has `target_period − data_cutoff ≥ horizon_min`; the three `.sha256` files match; the three `.ots` proofs carry a Bitcoin block attestation (checked offline, no block lookup). Hand-worked 21 Nov 2026 in this session.

**The scored record's size.** Three stamped Copenhagen days, 28–30 Oct 2026. Headline (`v0-persistence`) rows per horizon in the files: 22 (1 + 14 + 7); challenger `lightgbm_v1`: 19 (0 + 12 + 7). The README scorecard shows 23 headline and 20 challenger calls per horizon: the extra call per method was frozen at 23:10 UTC 30 Oct (01:10 Copenhagen 31 Oct) and belongs to the 31 Oct day, which was never stamped (see stale, below). On-time share 9.5 % against 2,000-odd calls due since 28 Oct.

**What is stale.**
1. **The record has not run since 31 Oct 2026.** `nordcast-archive`'s last commit is "Archive 2026-10-31 22:45 UTC"; `nordcast-backups`' is "Backup 2026-10-31 23:05 UTC"; no "Stamp" or "Scorecard" commit after 31 Oct 07:36. Three weeks of calls are due and unfrozen (about 96 × 3 × 21 ≈ 6,000 headline calls), all misses under the pre-registration's rule, and `notes/incidents.md` has no entry after the 30/31 Oct one. The 31 Oct Copenhagen day's freezes (from 07:40 UTC) are in the database and backups but not in `forecasts/frozen/`. The challenger's 60-day window has therefore not opened (it needed a first full day with every 15-min ISP frozen). README still says "Updated by the scoring job after each day's forecasts are timestamped."
2. **README overstates the proof.** Line 7: "Each forecast is written to a file before its deadline, hashed, and the day's hashes are timestamped." In fact each row is written to the database before its deadline with its hash (`freeze.py`), and the *file* is written, hashed and OpenTimestamped after 00:10 Copenhagen the next day (`jobs/stamp_daily.py` docstring says so correctly). The Bitcoin attestation therefore proves the rows existed by the morning after, not before each ISP.
3. `src/nordcast/stamp.py:3` says "The repo is private". It is public (`https://github.com/rikokardamow/nordcast`).
4. `docs/README.md:53` says figures are set in "serif 6 to 9 pt"; `docs/FIGURES.md` and `paper_style.py` say sans-serif (Helvetica Neue first). The figures themselves follow house style v4: tokens `#0F2A4A`, `#1F5FBF`, teal `#16707A` and brick `#B23A2C` for scored results only, no red or green, findings in `.tex` captions with `Units:`/`Source:`/`CC BY 4.0`/`as of`. There is no `house_style.json` at the repo root (PROJECT-STARTER section 7.4 asks for one per repo).
5. Owner-convention files missing at root: `RIGHTS.md`, `RISK.md`, `PARKING.md`, `DEVIATIONS.md`. The pre-registration is `notes/preregistration.md` (fine, but PROJECT-STARTER names `PREREG.md`). Licence information is spread over `notes/sources.md` (Energinet "energi data service terms", eSett "not read in full", Open-Meteo CC BY 4.0 non-commercial, ERA5 CC BY 4.0 not yet accepted), the README ("CC BY 4.0") and captions; the repo has no licence file of its own.
6. `.github/workflows/tests.yml` and `deadman.yml` are still in the tree. CHANGELOG 30 Oct says they are disabled on GitHub and the files kept on purpose. Left alone here.
7. The pre-registration's **second condition** (challenger pinball not worse than `persistence_ar1`) is scored in the database but **not shown in the scorecard**: `scorecard.lines()` drops `persistence_ar1` rows (`scorecard.py:81`, the `else: continue`). The headline rows show "pinball vs persistence +0.0 MW" against themselves, which carries no information.
8. The owner's forecast discipline asks for a Diebold–Mariano test against the benchmark and coverage tests; `notes/literature.md` ("what i'd change", item 1) asks for a DM p-value beside the bootstrap. Neither exists. Coverage is one unconditional number per method; there is no coverage by block (hour of day) and no coverage test.
9. The challenger's on-time share is computed with the headline's start date as denominator (`scorecard.due_since` uses `min(period_end)` over `source_kind = 'model'` only), so it understates the challenger's on-time share by the ISPs between 28 Oct and its first call on 29 Oct.

**Unmerged branches.**
- `docs/plain-readme-charts`: 1 ahead, 0 behind. Adds a plain-English short scorecard with the full table in a `<details>` block (`scorecard.plain_markdown`, `readme_block`, one test) and rewrites the README prose. Owner's choice of README voice; not merged.
- `paper-figures`: 8 ahead, 0 behind, but `git diff main paper-figures` is 9,434 lines, so it is not the branch `#2` squashed. Needs the owner's look.
- `paper-figures-2`: 6 ahead, 59 behind; superseded.
- `literature`: 1 ahead (`14f50cd`), 59 behind. Its content is on main as `8c69f58`; main's two model cards are *newer* (they add the 29 Oct "none" rules tried and the band-width limit). Nothing to merge from it.
- The scratchpad worktree on `docs/plain-readme-charts` is prunable; left alone as instructed.

**Desk-seat reading (PROJECT-STARTER section 1).** (1) A Nordic balancing desk does run this model class: imbalance direction and volume 15–60 min ahead is the input to intraday and balancing positions, and the literature note shows nobody publishes a scored first-print record of it. (2) The output is a direction (up / down / none) with probabilities and a MW band; the number the desk trades around is the imbalance spread (imbalance price − day-ahead), which the pre-registration lists as "reported beside, not tested" but which the scorecard does not show. (3) It is scored live against named benchmarks (persistence, ar(1), hour-of-day climatology) with an interval. (4) The data is open and the repo is public; nothing needs to be shown privately. The gap is (2): the record proves calibration but shows no traded number.

**desk-core (`~/Projects/_runs/desk-core/research`), what nordcast would stand better on.** desk-core is private; nordcast is public, so only ports, not imports:
- `ledger.diebold_mariano` (numpy/scipy; Bartlett kernel option, HLN correction) and `ledger.coverage` (Kupiec). nordcast's scorecard is standard-library only so the plain job environment can run it; the port in I-02 is a stdlib reimplementation with a normal p-value, which at n ≥ 96 ISPs per day is fine.
- `rights.render`/`rights.lint`: the RIGHTS.md row format (source, licence as read, date read, class, credit line). I-05 follows that format by hand.
- `chain.append`: each ledger line hashed with the previous one. nordcast's daily files are not chained across days (I-08, owner's call on format).
- `sequential.verdict`: the always-valid monitor for a record looked at daily. The pre-registration says no peeking rule is needed because nothing is decided before the window closes; adding the monitor is a reporting choice (I-13).
- `haircut`: multiple-testing haircut; not needed while there is one challenger and one pre-registered test.

## 2. Ideas, ranked

Effort is for the Sonnet implementer working only from this file. "Rights impact: none" means no new source, no change to what is published from any source.

### I-01 A record verifier anyone can run: `jobs/verify_record.py`

**Problem.** The README asks readers to trust that the frozen files are what they say. There is no script that recomputes the per-row hashes, checks the file hashes and the OpenTimestamps digests, checks each row was frozen at least its horizon ahead, and lists the days present. This session did it by hand (State, above); a reader cannot. `src/nordcast/stamp.py:check()` exists but talks to blockstream.info for anchored proofs, so it is not an offline check.

**Proposal.**
- New module `src/nordcast/verify.py`, standard library plus `nordcast.stamp` (for `read`, `proof_path`, `bitcoin_heights`):
  - `canonical_sha256(row: dict) -> str`: `json.dumps({k: v for k, v in row.items() if k != "sha256"}, sort_keys=True, separators=(",", ":"))`, sha256 hex. Must equal `freeze.make_row`'s construction (reuse nothing from `freeze` that needs a database; copying the two lines is fine, with a test that `freeze.make_row` and `verify.canonical_sha256` agree on a synthetic row).
  - `verify_file(path) -> FileReport` dataclass with: `day`, `rows`, `bad_hashes` (list of row indexes), `late` (rows where `fromisoformat(target_period) − fromisoformat(data_cutoff) < timedelta(minutes=horizon_min)`), `file_sha256_ok` (recomputed digest equals the first token of `<path>.sha256`), `proof` in `{"missing", "mismatch", "pending", "attested"}` (offline: `missing` if no `.ots`; `mismatch` if `DetachedTimestampFile.from_fd(OpSHA256(), fd).file_digest != proof.file_digest`; `attested` if `stamp.bitcoin_heights()` is non-empty; else `pending`), and `counts`: `{(source_kind, method, horizon_min): n}`.
  - `verify_dir(folder) -> list[FileReport]` sorted by day, plus `missing_days(reports) -> list[date]`: calendar days strictly between the first and last file with no file.
  - `markdown(reports) -> str`: one table, one row per day: day, rows, bad hashes, late, file hash ok, proof state; then a second table of counts per (method, horizon) summed over days; then "Missing days: none" or the list.
- New script `jobs/verify_record.py` (argparse: `--frozen forecasts/frozen`, `--markdown` to print the table instead of a one-line summary) that exits 0 when every file has `bad_hashes == []`, `late == []`, `file_sha256_ok`, and `proof in {"pending", "attested"}`; exits 1 otherwise. Prints the per-day table to stdout.
- README "Where things are": one sentence under `forecasts/frozen/`: "Run `uv run python jobs/verify_record.py` to recompute every hash and check the proofs offline."

**Desk-seat value.** The record is the product; a verifier is what makes "scored against the first print, nothing revised" checkable by a stranger.

**Effort.** 2.5 h.

**Risk.** Low. Read-only over committed files. The OTS parse depends on `opentimestamps` already in the default dependency group.

**Acceptance test.** `tests/test_verify.py`:
- `test_canonical_hash_matches_make_row`: build a row with `freeze.make_row` (synthetic release/target/call, no database) and assert `verify.canonical_sha256(row) == row["sha256"]`.
- `test_tampered_row_is_caught`: load `forecasts/frozen/dk1-2026-10-28.json` into a temp dir, change one `point` by 0.1, write it with its original `.sha256` and `.ots` copied beside it; `verify_file` reports `bad_hashes == [that index]`, `file_sha256_ok is False`, `proof == "mismatch"`.
- `test_the_committed_record_verifies`: `verify_dir(Path("forecasts/frozen"))` on the real files gives exactly three reports with days 2026-10-28/29/30, `rows == [12, 204, 105]`, every `bad_hashes == []`, every `late == []`, every `file_sha256_ok`, every `proof == "attested"`, `missing_days == []`, and the summed counts include `("model", "model", 15): 22` and `("challenger", "lightgbm_v1", 15): 19`. (Hand-worked in this session: 321 rows, 0 bad, 0 late, 3 proofs with a Bitcoin attestation.)
- `test_a_gap_day_is_listed`: three reports with days 28, 30, 31 → `missing_days == [date(2026, 10, 29)]`.
- The script: `uv run python jobs/verify_record.py` exits 0 and prints three day rows.

**Rights impact.** None.

**Implement in this run: yes.** Under 4 h, offline, no new source, nothing published, no rule touched.

**Status (I-01).** Done, commit 4d08123. Checks: all groups 551 passed, 12 skipped; ruff check and format clean. `uv run python jobs/verify_record.py [--markdown] [--backups DIR] [--archive DIR]` reads only. **Run on the real record, 21 Nov 2026** (`--backups ~/nordcast-backups --archive ~/nordcast-archive`): 3 stamped files, **321 rows** (12 + 204 + 105), 0 bad row hashes, 0 frozen late, 0 at or after the gate (tightest freeze 872 s before its gate by `data_cutoff`), all three file hashes match, all three `.ots` proofs are for the file's own bytes and carry a Bitcoin attestation (28 Oct block 973733, 29 Oct 973872, 30 Oct 973894 and 973901); no missing days between 28 and 30 Oct. The hourly backups (database clock, `frozen_at`) hold the same 321 rows for those days (identical row hashes, 0 at or after the gate) and a **fourth day, 31 Oct: 795 rows frozen (last at 22:55 UTC) with no stamped file**: frozen but unstamped, which is why the scorecard's 23rd call per method sits outside the three files. **The last day with a frozen call is 31 Oct 2026; the gap to 21 Nov is 21 days.** The feed archive's last commit is 2026-10-31T22:45Z. Reading the table: the proof files show the rows existed by the morning after each day (stamped after midnight); the time before each gate rests on the database clock, which only the backups carry, not the committed files. The archive repository holds raw feed parquet files, not forecasts, so the frozen rows were cross-checked against `nordcast-backups` and the archive was used only for its last commit time.

### I-02 Scorecard shows the second pre-registered condition, a Diebold–Mariano p-value and a coverage test

**Problem.** `notes/preregistration.md` "the test", second condition: the challenger's pinball must not be worse than `persistence_ar1`'s on the same window and bootstrap, misses filled with persistence. `scorecard.lines()` never computes it: `persistence_ar1` rows fall through `else: continue` (`scorecard.py:81`). The headline's "pinball vs persistence +0.0 MW" is the bar against itself. PROJECT-STARTER section 6 asks for a Diebold–Mariano test and a coverage test on every forecast's band; `notes/literature.md` asks for the DM p-value beside the bootstrap. The challenger's on-time denominator starts at the headline's first call (`due_since`), not its own.

**Proposal.** All in `src/nordcast/scorecard.py`, standard library only (the job runs in the plain environment), nothing pre-registered changed; the bootstrap stays the test, the new numbers are reported beside it:
- `dm(d, lags=None) -> (stat, p) | None`: `d` is the list of per-ISP loss differences in ISP order (bar − method, positive favours the method). `mean = sum(d)/n`; demeaned autocovariances `gamma_k = sum((d[t]-mean)(d[t-k]-mean) for t in k..n-1)/n`; `lags` defaults to `int(4 * (n/100) ** (2/9))`; Bartlett weights `1 − k/(lags+1)`; `S = gamma_0 + 2 Σ w_k gamma_k`; if `S <= 0` return None; `stat = mean / sqrt(S/n)`; `p = math.erfc(abs(stat)/sqrt(2))` (two-sided, normal). No small-sample correction; say so in the docstring. Needs `n >= 10`, else None.
- `kupiec(inside: list[bool], level=0.8) -> (lr, p) | None`: `x = sum(inside)`, `n = len(inside)`; `LR = 2·[x·ln((x/n)/level) + (n−x)·ln(((n−x)/n)/(1−level))]` with a `0·ln 0` term taken as 0; `p = math.erfc(sqrt(LR/2))` (chi-square, 1 df). None when `n < 10`.
- In `lines()`: keep `persistence_ar1` rows under the label `"ar1"` (like `"bar"` and `"climatology"`, not emitted as a line); for every emitted line add `"pinball_vs_ar1": skill(ar1_pinball, method_pinball, fill=bar_pinball)`, `"dm_p": dm([bar[i] − method.get(i, bar[i]) for i in sorted ISPs where both known])[1]`, `"coverage_p": kupiec(cov)[1]`. Keep the existing keys unchanged so `test_scorecard.py` still passes.
- `due_since(conn, now)` becomes `due_since(conn, now, source_kind, method)`; `lines()` receives `due: {(source_kind, method, horizon): n}` and reads the method's own start. Update `jobs/scorecard.py` to build that dict for each (source_kind, method) present in the rows (one query per pair; there are three).
- `markdown()`: columns become `horizon | method | calls | direction hit | pinball vs persistence (90 % CI; DM p) | pinball vs ar(1) (90 % CI) | Brier vs persistence | Brier vs climatology | coverage q10–q90 (Kupiec p) | on-time | live since`. Format p as `p=0.05`, `p<0.001` when below. The headline's own "vs persistence" cell stays `+0.0 MW` (it is the bar) but its "vs ar(1)" cell is now informative.
- README paragraph under the table: add two sentences explaining the ar(1) column (the pre-registration's second condition) and the two p-values (reported, not the test; the bootstrap interval is the test). Do not run `jobs/scorecard.py`: it reads the development database and commits with the machine's default git identity; the owner's job run refreshes the table.

**Desk-seat value.** The scorecard shows the whole pre-registered test, with the significance statistic readers of this field expect.

**Effort.** 3.5 h.

**Risk.** Low to medium: `markdown()` changes columns, so `scorecard.replace` will rewrite the README block at the next job run; the existing `<!-- scorecard -->` markers are kept. Nothing pre-registered changes; CHANGELOG gets a "scorecard" line like the 29 Oct one.

**Acceptance test.** In `tests/test_scorecard.py`:
- `test_dm_hand_worked`: `d = [2, 0, 2, 0]`. `dm(d, lags=0)` → stat 2.0, p 0.0455 (mean 1, γ₀ = 1, var of mean = 1/4). `dm(d, lags=1)` → stat 4.0, p 6.3e-5 (γ₁ = −0.75, Bartlett weight 0.5, S = 0.25, var of mean = 0.0625). Allow 1e-3 relative. `dm([1, 1, 1, 1, 1, 1, 1, 1, 1, 1])` → None (no variance). `dm([1, 2])` → None (too few).
- `test_kupiec_hand_worked`: 80 of 100 inside at level 0.8 → LR 0, p 1.0; 95 of 100 → LR 18.79, p < 1e-4; `kupiec([True] * 5)` → None.
- `test_pinball_vs_ar1_fills_a_missed_call_with_persistence`: one Copenhagen day, ISPs i1–i3; persistence pinball 11, 11, 11; ar1 10, 10, 10; challenger 8, 12 and i3 missing → d = [2, −2, −1], daily mean −1/3; `lines()` gives `pinball_vs_ar1 == (−0.333, −0.333, −0.333)` to 1e-3 for the challenger line.
- `test_on_time_uses_the_methods_own_start`: with `due = {("model","model",15): 10, ("challenger","lightgbm_v1",15): 5}` and 5 scored calls each, headline on-time 0.5 and challenger 1.0.
- Existing six tests unchanged and passing.

**Rights impact.** None.

**Implement in this run: yes.** Under 4 h, offline, reports beside the pre-registered statistic without altering it, nothing published.

**Status (I-02).** Done, commit 4b10774. Checks: all groups 561 passed, 12 skipped; ruff check and format clean. `scorecard.lines` keeps `persistence_ar1` as a bar (no line of its own) and adds `pinball_vs_ar1`, `dm_p`, `coverage_p`; `markdown` has the new columns; `due_since` and `jobs/scorecard.py` count each method's on-time share from its own first call (`lines` still accepts `{horizon: n}`, so the six old tests pass unchanged). `dm` and `kupiec` are standard library. Hand-checks in `tests/test_scorecard.py`: DM on d = [2, 0, 2, 0] gives 2.0 (p 0.0455) with no lags and 4.0 (p 6.3e-5) with one lag, worked on paper in the test; Kupiec 80/100 gives LR 0, 95/100 gives LR 18.79 (p 1.5e-5), 72/100 gives LR 3.6705 (p 0.0554); reference values: DM equals statsmodels' Newey-West (`cov_hac`) statistic to 1e-9 on a 300-point autocorrelated series at three lag lengths, and the Kupiec p equals scipy's chi-square survival function to 1e-9. Two departures from the spec's wording, both to keep its own acceptance tests consistent: `dm` demands n >= 10 only when `lags` is left to the default (the spec's n = 4 hand example passes explicit lags), and a Kupiec LR within 1e-9 of zero is set to exactly 0 so a perfect fit gives p = 1.0. I did not run `jobs/scorecard.py` and did not touch the README table block, which refreshes at the owner's next job run; the README text under the table already describes the new columns, so merge before that run only if you accept a short mismatch. The due-count query was run read-only against the development database to check the new per-method denominators (headline 14.8 %, challenger 17.6 % at 15 min, there, instead of both on the headline's start).

**Does the restored second condition change a verdict? No.** No verdict has been issued: the challenger's 60-day window never opened (`notes/preregistration.md`). Read as it stands, on the 31 Oct 23:05 UTC backup (1,051 scored rows, computed offline from `nordcast-backups` through the same `lines()` code; 69 challenger calls at 15 min over three days, so indicative only): challenger pinball vs ar(1) at the primary horizon 15 min is **+5.5 MW (90 % interval +2.6 to +8.5)**, above zero, so it meets the second condition there (the pre-registered fail would be an interval wholly below zero); at 30 min +1.4 MW (+0.1 to +2.7); at 60 min +0.8 MW (-0.7 to +2.2), not wholly below zero. Against persistence the same data gives +6.1 MW (+3.8 to +8.4) at 15 min, DM p < 0.001, and the README's published +6.0 MW (+3.5 to +8.4) on 20 calls stands in the same direction. What the new column does show plainly that the old table hid: the headline, persistence, is **worse than ar(1) at 30 min (-4.6 MW, interval -6.8 to -2.5) and 60 min (-5.8 MW, -8.2 to -3.3)**, intervals wholly below zero, and at 15 min indistinguishable (-0.6 MW, -5.6 to +4.6). This is consistent with the replay's finding that ar(1) is the better simple bar and with the README's own line that persistence with mean reversion is next in line; it is not a change to any pass or fail. Coverage of the q10-q90 band on the same snapshot: headline 91.7 % (15 min, Kupiec p = 0.006), 95.8 % (30 min, p < 0.001), 95.7 % (60 min, p < 0.001), i.e. its band is wider than 80 %, and the challenger's 89.9 %, 89.7 %, 89.4 % (p 0.03 to 0.04), also over-covering. Those p-values are reported, not tested. The DM p-values on ISP-level differences are tiny (e.g. 7e-8) because three days of strongly autocorrelated ISPs look like many observations; the bootstrap, which resamples days, is the test and has only three days behind it. Nothing proposed to DEVIATIONS.md: no rule needs changing.

### I-03 The test suite runs offline and collects without the optional groups

**Problem.** `env -u VIRTUAL_ENV uv run pytest` fails collection with 14 errors (State table). With `--all-groups`, five files call Energi Data Service live with no cassette and skip on any `httpx.HTTPError`: the second run here lost 7 tests to HTTP 429 without failing. The owner's rule is that tests run locally and offline; the hourly definitions check in `ops/run_jobs.sh:56` is the one place the live call is wanted.

**Proposal.**
- `tests/conftest.py`: add `pytest_addoption(--network)` and a `network` marker (registered in `pyproject.toml` `[tool.pytest.ini_options] markers`). In `pytest_collection_modifyitems`, skip every `network`-marked test with reason "needs --network (live Energi Data Service call)" unless the flag is given.
- Mark the module-level `week`/fixture-using tests in `tests/test_interconnectors.py`, `tests/test_sign_convention.py`, `tests/test_residual_load.py`, `tests/test_eds_definitions.py`, `tests/test_source_and_series.py` with `pytestmark = pytest.mark.network` where the whole module needs the API, or per test where only some do (read each: tests that use `recorder.use_cassette` or static data stay unmarked).
- `ops/run_jobs.sh:56`: add `--network` to the hourly `pytest -q tests/test_eds_definitions.py tests/test_sign_convention.py`. Line 37's daily full suite stays as it is (offline, deterministic).
- Collection without the optional groups: at the top of the 14 modules listed in the State table, replace `import numpy as np` / `import pandas as pd` (and `lightgbm`, `matplotlib`, `plotnine`, `duckdb` where imported at module level) with `np = pytest.importorskip("numpy")` and so on, before the `from nordcast...` imports that need them. Keep the import order ruff-clean (`ruff check` must still pass; use `# noqa: E402` only where unavoidable).
- README "Running it": `uv run pytest` becomes `uv run --all-groups pytest` with one line saying `uv run pytest` alone runs the core suite and skips the model and chart tests, and `--network` adds the live checks.

**Desk-seat value.** A public repo whose check command fails on first clone loses the reader; offline tests are the owner's rule.

**Effort.** 1.5 h.

**Risk.** Low. Marking a test is behaviour-neutral; `importorskip` turns 14 collection errors into skips.

**Acceptance test.**
- `env -u VIRTUAL_ENV uv run pytest -q -p no:cacheprovider` (no groups): 0 errors; the 14 modules report as skipped; exit 0.
- `env -u VIRTUAL_ENV uv run --all-groups pytest -q -p no:cacheprovider`: `-rs` lists every test in the five network files as skipped with the `--network` reason; passed count is 543 minus those tests; no test contacts the network (check: run with `HTTPS_PROXY=http://127.0.0.1:9` set and the result is identical).
- `env -u VIRTUAL_ENV uv run --all-groups pytest -q --network tests/test_sign_convention.py`: the two tests run (pass or skip on 429 as today).

**Rights impact.** None.

**Implement in this run: yes.** Small, local, offline, nothing pre-registered.

**Status (I-03).** Done, commit 0929cbb. Checks: with all groups 536 passed, 12 skipped (the 12 are the live-API tests behind `--network`, plus the model test that needs trained models; the suite total is 548 with the four new guard tests); with default groups only, collection is clean (0 errors, the 14 modules skip). A guard in `tests/conftest.py` refuses any connection beyond 127.0.0.1, so the suite is offline by construction rather than by a proxy test; `test_offline_guard.py` pins it. `--network tests/test_sign_convention.py` runs and passes. `test_source_and_series.py` turned out not to call the network (database only), so it was not marked.

### I-07 Refuse to score an ISP whose earliest vintage is an estimated backfill

**Problem.** `score.first_print_at` takes `min(published_at)` over every vintage (`score.py:17`), ignoring `vintage_quality`. `jobs/backfill.py` writes `estimated` vintages with `published_at = ISP + nominal lag` and has no bound that keeps it out of the live window (`jobs/backfill.py` sets only `FLOOR = 2025-03-01`; `notes/backfill.md:11` says "the boundary date between estimated and exact is in the manifest", but the score path does not read it). If the backfill is ever re-run over a period the archive also covers, or over an archive gap (the 29–31 Oct outages), a *reconstructed* value fetched later would become the "first print", labelled with a time before the archive's real first print, and the score would be against a revision. Nothing in the current record is affected (the live period has only `exact` rows), so this is a guard, not a correction.

**Proposal.**
- `score.first_print(conn, series_id, isp) -> (published_at, vintage_quality) | None`: `select published_at, vintage_quality from observation where series_id = %s and observed_for = %s order by published_at, observation_id limit 1`.
- In `score_isp`: if either series' earliest vintage is `estimated` and `isp >= RECORD_START` (`datetime(2026, 10, 28, tzinfo=UTC)`, a module constant with a comment pointing at `forecasts/frozen/dk1-2026-10-28.json`), return `("no_first_print", 0)` and write nothing. Never substitute. `jobs/score.py` should print the ISPs returned with that status in the run's detail so the owner sees them (read `jobs/score.py` first; it already collects statuses).
- `jobs/backfill.py`: refuse (raise with a clear message) to load `estimated` rows for `observed_for >= RECORD_START` unless `--allow-live-window` is passed; import the constant from `nordcast.score`.
- CHANGELOG: one "tooling, not the record" line.

**Desk-seat value.** "First prints, not current vintages" is the discipline the record exists to prove; this makes the scorer refuse rather than silently score a revision.

**Effort.** 2 h.

**Risk.** Low. The guard only fires where no score is written today; `on conflict do nothing` means existing scores cannot change.

**Acceptance test.** `tests/test_freeze_and_score.py` (uses the `db` fixture, runs locally with the Supabase already up):
- `test_an_estimated_earlier_vintage_blocks_the_score`: for a 2026-10-26 ISP from the fixture calendar (set `RECORD_START` via monkeypatch to 2026-10-26 for the test), insert TARGET `estimated` at ISP + 15 min value 5.0 and `exact` at ISP + 20 min value 7.0, and DIRECTION `exact` at ISP + 20 min; freeze a persistence call; `score_isp(conn, isp, isp + 1 h)` returns `("no_first_print", 0)` and the `score` table has no row for that forecast.
- `test_an_exact_first_print_scores_as_before`: same ISP, only `exact` vintages → `("scored", n > 0)` and `actual == 7.0`.
- `test_backfill_refuses_the_live_window`: calling the backfill's load function with an `estimated` row for `observed_for = RECORD_START` raises; with `allow_live_window=True` it loads.
- Existing `test_score_against_the_first_print` unchanged.

**Rights impact.** None.

**Implement in this run: yes.** Under 4 h, local, a refusal rather than a rule change, no frozen call or score altered.

**Status (I-07).** Done, commit ee97975. Checks: all groups 566 passed, 12 skipped; ruff check and format clean. `score.first_print` returns the earliest vintage with its quality; `score_isp` returns `("no_first_print", 0)` from `score.RECORD_START` (28 Oct 2026) on when the earliest vintage of volume or direction is `estimated`, writes nothing, substitutes nothing; `jobs/score.py` lists up to five such ISPs in the run detail; `jobs/backfill.load` refuses estimated rows in the live window unless `--allow-live-window`. Tests in `tests/test_freeze_and_score.py` cover both series, the exact-first-print case, the boundary (an estimated first print before the record still scores) and the backfill refusal and override. **Finding the owner should see:** in the development database three ISPs on 29 Oct 2026 (06:45, 07:00, 07:30 UTC) were already scored against an estimated backfill vintage (published 30 min after the ISP; the live loader had a gap and the calls were frozen at 06:25 UTC). The guard does not touch them (insert-only scores, nothing re-scored), but it is a case of the failure this item guards against, found in the real record. Whether they stay in the tables is the owner's call. The guard also departs from the literal wording of the pre-registration ("the earliest `published_at` in the record"), so it is written up in `DEVIATIONS.md` as proposed, awaiting owner; no rule text was changed. One consequence to know: `jobs/backfill.py` run today now stops at the live window instead of loading it.

### I-05 `RIGHTS.md` at the root, one row per source, with the licence links the README is missing

**Problem.** PROJECT-STARTER section 4 and 6 want `RIGHTS.md` at the root with class A–D per source; desk-core's rights matrix is the owner's format. nordcast records licences across `notes/sources.md` lines 47–49, 65, 133, 146, 151, the README "## Data" ("CC BY 4.0", no link to the licence or to the dataset pages) and the captions. CC BY 4.0 asks for attribution with a link to the licence; the README gives the licensor's name only. eSett's terms are recorded as "not read in full; check commercial use" and ERA5's as "not accepted"; neither fact is visible on the public page.

**Proposal.** Write `RIGHTS.md` by transcription only, from `notes/sources.md` and the README; invent nothing, read no new terms. Columns: source / dataset, endpoint, licence as recorded (quote `notes/sources.md`), where and when it was recorded, class, what may be published, credit line. Rows:
- Energinet Energi Data Service: `ImbalancePrice`, `MfrrEnergyActivationMarket`, `PowerSystemRightNow`, `ElectricityProdex5MinRealtime`, `Forecasts_5Min`, `DayAheadPrices`, `mfrrRequest`, `ProductionConsumptionSettlement` (used by two tests). Licence as recorded: "energi data service terms" (`notes/sources.md:47`) and "CC BY 4.0" (README, captions). Class B. Credit "Data: Energinet, Energi Data Service" with `https://creativecommons.org/licenses/by/4.0/` and the dataset base URL `https://www.energidataservice.dk/`. Published: derived numbers, charts, the frozen record.
- eSett open data `EXP14/Prices`: "esett open data terms (not read in full; check commercial use)" (`notes/sources.md:65`). Class D until read. Published: nothing; it is a second source for prices only. Add a line saying no public figure or table in this repo is drawn from it (the implementer greps `README.md docs notebooks/*.tex replay/*.tex docs/**/*.tex` for "esett" and records the result).
- Open-Meteo previous-runs API, DMI HARMONIE: "data cc by 4.0 ... the free api is for non-commercial use" (`notes/sources.md:133`). Class C. Credit "Weather data by Open-Meteo.com" with the licence link. Published: derived numbers only, with the licence named.
- Copernicus CDS ERA5: "cc by 4.0; must be accepted on the dataset page, per account"; "not yet: no data pulled, the era5 licence isn't accepted" (`notes/sources.md:146,151`). Class D until accepted. Published: nothing.
- OpenTimestamps calendars and blockstream.info: not data sources; one line saying so.
- README "## Data": add the licence link and the credit line, and a pointer to `RIGHTS.md`.
- `tests/test_rights.py`: every `series_id` prefix in `nordcast.sources.energinet.SERIES`, `esett`, `open_meteo`, `era5` maps to a row in `RIGHTS.md` (parse the table; fail with the missing name); every class-D row has "nothing" under "published".

**Desk-seat value.** A public repo built on CC BY data must carry the attribution the licence asks for; a desk's compliance reader looks for exactly this file.

**Effort.** 2 h.

**Risk.** Low. Transcription of what the notes already say. The eSett and ERA5 class-D rows state facts the notes already record.

**Acceptance test.** `tests/test_rights.py` as above passes; `grep -c "creativecommons.org/licenses/by/4.0" README.md RIGHTS.md` is ≥ 1 in each; the Energinet row's credit line matches `notes/sources.md:49` in substance.

**Rights impact.** Positive: it records the attribution the licence asks for and makes the two unread/unaccepted sources visibly private.

**Implement in this run: yes.** Under 4 h, no new source read, nothing published, no owner choice (the classes follow from the recorded facts; the owner can upgrade eSett or ERA5 after reading).

**Status (I-05).** Done, commit be1a228. Checks: all groups 571 passed, 12 skipped; ruff check and format clean. `RIGHTS.md` is a transcription of `notes/sources.md` (and `notes/data-alternatives.md` for eSett): Energinet class B (credit line and CC BY 4.0 link as the README and captions already say), Open-Meteo class C (derived numbers only, licence named), eSett class D (terms "not read in full"), ERA5 class D (licence "not accepted"; no data pulled). No class was upgraded. The README's Data section now carries the credit line, the CC BY 4.0 link and a pointer to `RIGHTS.md`; `tests/test_rights.py` checks every series prefix in the code has a row, every Energinet dataset is listed, class D rows publish nothing, and the credit and licence link are present. **Grep result, as asked:** no figure, caption or table in README, docs, notebooks or replay is drawn from eSett data, but eSett-derived numbers do sit in public notes: the agreement statistics (99.35 % direction, 98.1 % price) in `notes/sources.md` and `notes/data-alternatives.md`, one row labelled "(esett)" in `notes/mari-plan.md`, and a recorded test cassette. `RIGHTS.md` lists these under "Where eSett stands in the public repo" and leaves them alone; whether they stay public is the owner's call. Also flagged there: the database's own `source` table labels eSett and Open-Meteo `open`, a different scheme from A-D, and the browser views expose `open` rows, so no view over `esett.*` should be exposed until the terms are read.

### I-06 Correct the stale public claims and add the missing house-style file

**Problem.** README line 7 says each forecast is written to a file and timestamped before its deadline (it is written to the database before the deadline and to the stamped file after midnight; `jobs/stamp_daily.py` docstring). `stamp.py:3` says the repo is private. `docs/README.md:53` says serif type. The README scorecard carries no as-of or "last scored call" line, so a reader cannot see that the record has been paused since 31 Oct. `house_style.json` (PROJECT-STARTER 7.4) is absent though `paper_style.py` holds the same tokens at lines 130–160.

**Proposal.**
- README line 7 → "Each forecast is written to the database before its deadline, with its hash; the database clock refuses anything later. After midnight the day's rows are written to one file in `forecasts/frozen/`, hashed, and timestamped with OpenTimestamps, so the Bitcoin proof shows the rows existed by the morning after each day; the per-row hashes and the database's clock cover the hours before." Keep the paragraph's remaining sentences.
- `stamp.py:3`: "Git commit times can be set to anything, so each frozen file is also stamped ..." (drop "The repo is private and").
- `docs/README.md:53`: "sans-serif type, 6 to 9 pt".
- `scorecard.lines()` already has every ISP; add `scorecard.footer(rows, now) -> str`: "Last scored call: {max ISP, Copenhagen, `%-d %b %Y %H:%M`}. Table generated {now:%-d %b %Y}." and have `jobs/scorecard.py` write `markdown(table) + footer(rows, now)` inside the markers. (Appears at the next owner job run.)
- `house_style.json` at the root with the exact content of PROJECT-STARTER 7.4; `tests/test_house_style_json.py`: every token value in it equals the same-named value in `paper_style.py`'s tokens dict and palette (read the module's attributes; do not edit `paper_style.py`, which is vendored byte-identical).

**Desk-seat value.** The proof claim is the repo's central claim; it must be exactly true on a public page.

**Effort.** 1.5 h.

**Risk.** Low; prose and a JSON file. Do not touch `paper_style.py`.

**Acceptance test.** `grep -n "before its deadline" README.md` shows the new sentence and no "written to a file before its deadline"; `grep -c "repo is private" src/nordcast/stamp.py` is 0; `grep -c "serif 6 to 9" docs/README.md` is 0; `test_house_style_json.py` passes; `scorecard.footer([], now)` returns "No scored calls yet. Table generated …" and with two rows returns the later ISP's Copenhagen time.

**Rights impact.** None.

**Implement in this run: yes.** Small, factual, local.

**Status (I-06).** Done, commit 0d3c71b. Checks: all groups 581 passed, 12 skipped; ruff check and format clean. README line 7 now says the rows are written to the database before the deadline with their hash, that the database clock refuses anything later, and that the daily file is written, hashed and OpenTimestamped after midnight, so the Bitcoin proof shows the rows existed by the next morning, the earlier hours resting on the row hashes and the database clock; the rest of the paragraph is as it was. `stamp.py` no longer says the repo is private (its first line, which said the proof showed a call existed "before the release", now says "by the time their file was stamped"); `docs/README.md` says sans-serif; `scorecard.footer(rows, now)` is written by `jobs/scorecard.py` inside the markers (visible at the owner's next job run; note this makes the README change on each run day even when no call was scored); `house_style.json` is the starter's section 7.4 content and `tests/test_house_style_json.py` checks it against `paper_style.py` (not edited) and that teal and brick stay scored-result colours. `tests/test_public_claims.py` pins the three corrected claims. The workflow files were not touched (I-16 stays parked).

### I-08 Chain the daily files so the record is append-only across days

**Problem.** Each day's file is hashed and stamped on its own; nothing ties day N to day N−1, so a day could be dropped or a file replaced whole without a hash elsewhere changing (desk-core's ledger hashes each line with the previous one; `stamp.py` docstring admits the limit).

**Proposal.** `forecasts/frozen/CHAIN.jsonl`, one line per stamped day `{day, file_sha256, prev}` with `prev` the previous line's sha256; `stamp_daily.write_day` appends; `verify_record.py` (I-01) checks the chain; the chain file itself is in each day's OTS stamp from then on.

**Desk-seat value.** Append-only becomes checkable, not asserted.

**Effort.** 2 h. **Risk.** Changes the stamped output's shape going forward; the three existing days would be chained retroactively, which the owner should decide on and say in CHANGELOG.

**Acceptance test.** A fourth synthetic day appended to a temp copy verifies; removing the third day breaks the chain at the fourth.

**Rights impact.** None.

**Implement in this run: no.** Changes the format of the public proof; the owner chooses.

### I-09 Restart the record, stamp 31 Oct, and move the jobs to an always-on host

**Problem.** No freeze since 31 Oct 2026 (State). The 31 Oct Copenhagen day is frozen in the database but unstamped. `notes/incidents.md` (30/31 Oct entry) already says: pmset change needs the owner's password; "if the soak misses again, move to an always-on host; that's the owner's decision."

**Proposal.** Owner: run `ops/install.sh` or move to an always-on host; run `jobs/stamp_daily.py` once by hand (writes `dk1-2026-10-31.json`, contacts the OTS calendars); run `jobs/scorecard.py`; write the incident entry (I-10). Restart date, not the 28 Oct start, becomes the challenger window's earliest opening.

**Desk-seat value.** Without a running record there is nothing to show.

**Effort.** 1 h owner time plus the host decision. **Risk.** The record's on-time share will show the three-week gap as misses, as the rule says.

**Acceptance test.** A new "Stamp dk1-2026-10-31" commit; `verify_record.py` lists four days; a freeze within the next hour's window.

**Rights impact.** None.

**Implement in this run: no.** Starts a recorder and a scheduled job; needs the owner's password and a host decision.

### I-10 Incident entry for the 31 Oct → now gap

**Problem.** The incident log stops at the 30/31 Oct entry; the three-week stop has no entry, and the README scorecard text says the table is updated daily.

**Proposal.** Owner writes the entry in the log's format (detected by, what happened, record impact in missed calls, root cause, fix, prevention). What this session can state: last archive commit 31 Oct 22:45 UTC, last backup 23:05 UTC, no stamp or scorecard commit after 07:36 UTC 31 Oct. The root cause (Mac asleep, agents unloaded, or a deliberate stop) is the owner's to state.

**Effort.** 0.5 h. **Risk.** None. **Acceptance.** The entry exists and the README scorecard paragraph says the record is paused from the date given.

**Rights impact.** None.

**Implement in this run: no.** The facts of cause are the owner's.

### I-11 Decide the README voice: merge or drop `docs/plain-readme-charts`

**Problem.** The branch's short plain-English scorecard with the full table behind `<details>` is a real readability gain for a public page, and it is 1 commit ahead with a test; but it rewrites the README's prose, which is the owner's voice.

**Proposal.** Owner reads the diff (`git diff main docs/plain-readme-charts -- README.md`) and merges or deletes; if merged, I-02's columns go in the full table only. Also delete or rebase `paper-figures-2` and `literature` (both 59 behind, superseded) and look at `paper-figures` (8 ahead, 9,434 diff lines).

**Effort.** 0.5 h owner. **Risk.** None. **Acceptance.** One README voice, no stale branches.

**Rights impact.** None.

**Implement in this run: no.** Owner's choice.

### I-12 Coverage by block and by regime in a detail page

**Problem.** Coverage is one unconditional number per method and horizon. `controls.md` §3 asks "coverage of q10–q90 within 70–90 % on the window? by hour / regime?"; the owner's rules ask for coverage by block. A band that covers 80 % overall and 60 % in the morning ramp is the usual failure of a persistence band.

**Proposal.** `scorecard.coverage_by_block(rows)`: six 4-hour Copenhagen blocks (00–04 … 20–24) × horizon × method → (n, share, Kupiec p from I-02); `docs/scorecard-detail.md` written by `jobs/scorecard.py` with that table and the per-block direction hit, committed with the README. Later: by `DominatingDirection` of the previous ISP (the regime the persistence band ignores).

**Desk-seat value.** Where the band fails is what a desk wants to know before sizing on it.

**Effort.** 2.5 h. **Risk.** Low. **Acceptance.** Synthetic rows with 100 % coverage in blocks 0–2 and 0 % in 3–5 give those shares and p < 1e-4 for each block.

**Rights impact.** None.

**Implement in this run: no.** Over the six-item limit for this run; next run, after I-02 lands.

Status (round 2): done in 8d18571, as amended in round 2 (a): the block is the target ISP's Copenhagen hour // 4, over each method's own scored calls (so a challenger starts at its first call). `scorecard.coverage_by_block`, `markdown_blocks` and `detail_page` are tested with synthetic rows (3 days x 16 ISPs per block, 48 a block, covering 100 % in blocks 0-2 and 0 % in 3-5): shares 1.0 and 0.0, and the hand-worked Kupiec p for 48 of 48 is erfc(sqrt(21.42 / 2)) = 3.7e-6, matching scipy. `jobs/scorecard.py` now writes `docs/scorecard-detail.md` and commits it with the readme; the job was not run and the file does not exist yet. The by-regime split is not done (the spec said later). Checks: 596 passed, 12 skipped; ruff check clean; ruff format 179 files formatted.

### I-13 An always-valid monitor on the challenger window (desk-core `sequential`)

**Problem.** The scorecard shows the running challenger numbers every day during the 60-day window. The pre-registration says no peeking rule is needed because nothing is decided early; but readers do look, and a daily bootstrap interval crossing zero "early" invites commentary. desk-core's mixture SPRT (Q-211) gives a verdict that stays valid under daily looks (null error 2.1 % with daily looks in its simulation).

**Proposal.** Port `sequential.verdict` (200 lines, numpy) into `notebooks/` or `docs/experiments/`, not the scorecard; sigma from the replay's 2026q3 daily loss differences; tau from `tau_for(0.2, sigma)`; show the always-valid p beside the bootstrap in the detail page (I-12). Reported, not the test.

**Effort.** 3 h. **Risk.** Readers may treat it as the test; the page must say it is not. **Acceptance.** On the desk-core simulated null paths the ported function reproduces its 2.1 % rate within 1 point.

**Rights impact.** None.

**Implement in this run: no.** A reporting choice next to a pre-registered test; the owner decides whether to show it.

### I-14 The traded number on the scorecard: 10 MW hold-into-imbalance P&L on the record

**Problem.** Desk-seat question 2: the record shows direction and MW, not what a position would have made. The pre-registration lists "the hold-into-imbalance P&L (10 MW in the called direction, settled at the first-print imbalance price vs day-ahead)" as reported beside the test; `pnl.py` and `positions.py` compute it on the replay (`notebooks/11_pnl.ipynb`) but not from the live record, and the README has no P&L column or figure from the record.

**Proposal.** `scorecard.pnl_rows(conn)`: for every scored ISP with a first-print `imbalance_price_eur` and a `da_price_eur` for the target, EUR = 10 MW × 0.25 h × sign(call) × (imb − DA) − slippage (`pnl.SLIPPAGE_EUR_MWH`), under `notes/limits.md` (no position when the band includes zero, stale-feed rules); per method and horizon: cumulative EUR, EUR per positioned ISP, share of ISPs positioned, days to the daily loss limit. One column in the README table ("10 MW P&L, EUR") and one house-style figure (cumulative P&L, stacked panels per horizon, dashed for the challenger, provisional markers on the latest day). Paper only; a sentence that no output is a recommendation.

**Desk-seat value.** This is the number a Nordic balancing desk trades around.

**Effort.** 6 h. **Risk.** Medium: first-print imbalance prices arrive 45 min after the ISP (`energinet.py` lag table), so the P&L lags the score; the band-includes-zero rule will leave most persistence ISPs flat (the band is ±200 MW), which is itself the finding.

**Acceptance test.** Hand-worked: a long 10 MW call on an ISP with imb 150, DA 50 earns 10 × 0.25 × 100 − 10 × 0.25 × 2 = 245 EUR; a short call on the same ISP loses 255 EUR; an ISP without a first-print price contributes nothing and is counted.

**Rights impact.** None (Energinet prices, class B).

**Implement in this run: no.** Over 4 h; needs database rows the implementer should not generate here.

### I-15 A licence for the repo's own code and text

**Problem.** The repo is public with no `LICENSE` file, so the code and notes are all-rights-reserved by default while the data is CC BY. Readers cannot reuse the verifier or the baselines.

**Proposal.** Owner chooses (MIT or Apache-2.0 for code; CC BY 4.0 for notes and figures would match the data). One file at the root, one line in the README.

**Effort.** 0.25 h. **Risk.** None. **Acceptance.** `LICENSE` exists; README names it.

**Rights impact.** Defines the repo's own outbound rights.

**Implement in this run: no.** Owner's choice.

### I-16 Remove the disabled workflow files

**Problem.** `.github/workflows/tests.yml` and `deadman.yml` remain in the tree while CHANGELOG (30 Oct) says they are off and the owner's rule is no Actions. A fork or a settings change could re-enable them.

**Proposal.** Delete both files and the `[skip ci]` suffixes in commit messages; keep the CHANGELOG line that says what they were.

**Effort.** 0.25 h. **Risk.** None locally; CHANGELOG says "files kept", so this reverses a recorded decision.

**Acceptance.** `ls .github/workflows` is empty.

**Rights impact.** None.

**Implement in this run: no.** CHANGELOG records that the owner kept the files on purpose.

## 3. Order for the implementer

Six items are marked yes. Do them in this order, running `env -u VIRTUAL_ENV uv run --all-groups pytest -q -p no:cacheprovider && env -u VIRTUAL_ENV uv run ruff check && env -u VIRTUAL_ENV uv run ruff format --check .` after each, committing each item on its own with `git -c user.name=rikokardamow -c user.email=236246648+rikokardamow@users.noreply.github.com commit -m "..."` and never `git add -A`. Do not push. Do not run `jobs/scorecard.py`, `jobs/stamp_daily.py`, `jobs/freeze.py`, `jobs/pull_live.py` or `ops/*.sh`. Do not edit `src/nordcast/paper_style.py`, anything under `forecasts/frozen/`, or `notes/preregistration.md`.

1. **I-03** test suite offline and collectable without groups (so every later test runs clean).
2. **I-01** record verifier.
3. **I-02** scorecard: ar(1) condition, DM p-value, Kupiec coverage p, per-method on-time.
4. **I-07** first-print guard in `score.py` and `jobs/backfill.py`.
5. **I-05** `RIGHTS.md` and the README licence links.
6. **I-06** stale claims, scorecard footer, `house_style.json`.

CHANGELOG lines (one each, "tooling, not the record") for I-02, I-06 (the footer) and I-07. The "no" items are in `PARKING.md`, one line each, for the owner to cut by number.

## Round 2 (26 Nov 2026)

Read in the same worktree on branch `improve/run-01`, at `380de53` (round 1 committed, nothing pushed). Read against `~/Projects/PROJECT-STARTER.md`, this file, `git log origin/main..HEAD`, README, PARKING, DEVIATIONS, RIGHTS, `notes/preregistration.md`, `notes/limits.md`, and the code itself: `scorecard.py`, `score.py`, `freeze.py`, `baselines.py`, `calendar.py`, `schedule.py`, `heartbeat.py`, `stamp.py`, `verify.py`, `quality.py`, `pnl.py`, `positions.py`, `jobs/{freeze,score,scorecard,stamp_daily}.py`, `ops/run_jobs.sh`, the migrations, the three frozen files and the figure captions. There is no `CLAUDE.md` or `RISK.md` in the tree. Nothing was run against the database. No job was run, and nothing outside this worktree was opened.

**Checks, 26 Nov 2026.** `env -u VIRTUAL_ENV uv run --all-groups pytest -q -p no:cacheprovider -rs`: **581 passed, 12 skipped** in 44 s. The skips are the 11 `--network` tests and `test_challenger.py:62` (no trained models). `uv run pytest` (default groups): 581 passed, 12 skipped. `ruff check`: clean. `ruff format --check .`: 179 files formatted. The suite is green, so every bug below is shown with a constructed input, not a failing test.

### (a) Re-triage of round 1

Round-1 items marked "no":
- **I-08 chain the daily files.** Still the owner's call. Two things to decide: chain the three existing days retroactively, or start the chain at the restart day; and put `CHAIN.jsonl` inside each day's stamp or not. Either way the public proof changes shape.
- **I-09 restart the record.** Still the owner's call. Pick the host: this Mac with the `pmset` change, which needs the owner's password, or an always-on host. Then load the agents and run `jobs/stamp_daily.py` once. One thing to know first: stamping 31 Oct now gives an OpenTimestamps proof dated the stamping day, not 1 Nov, so for that day the earlier evidence is only the hourly backups.
- **I-10 incident entry for the gap.** Partly doable now. A dated line on the README saying the record is paused uses only facts already established by `verify_record.py --backups` (in I-22 below). The incident entry's root cause is still the owner's to state.
- **I-11 README voice.** Still the owner's call. Merge or delete `docs/plain-readme-charts`; if it is merged, the round-1 I-02 columns and the round-2 additions go into its full table. Also delete `paper-figures-2` and `literature`, and look at `paper-figures`.
- **I-12 coverage by block.** Yes, now doable. Round 1 held it back only until I-02 landed (`scorecard.kupiec` now exists), and no owner choice is involved. The spec above stands with two changes. First, the block is the target ISP's Copenhagen hour, over ISPs at or after the method's first call, as in I-17. Second, `docs/scorecard-detail.md` is written only by the owner's job run, so the implementer tests the function and its markdown and does not run the job.
- **I-13 always-valid monitor.** Still the owner's call. Decide whether a second, always-valid statistic should appear at all beside the pre-registered bootstrap, and whether code ported from the private desk-core may go into this public repo.
- **I-14 the traded number.** Yes, narrowed, as I-20 below. The pre-registration already fixes the rule: "10 MW in the called direction, settled at the first-print imbalance price vs day-ahead" (`notes/preregistration.md:45`). `notes/limits.md` fixes the limits. That leaves no choice for the owner. The house-style figure waits until the record has more than a few days.
- **I-15 a licence for the repo.** Still the owner's call. Pick the code licence (MIT or Apache-2.0) and the licence for notes and figures (CC BY 4.0 would match the data).
- **I-16 remove the workflow files.** Still the owner's call. CHANGELOG (30 Oct) records keeping them on purpose, so only the owner can reverse that. His global rule that Actions stays off favours deleting them.

Round-1 items marked done but with something left for the owner:
- **I-02 (README table not refreshed).** Still the owner's call. The README prose under the table already describes the ar(1) column and both p-values, but the table won't have them until the next job run. The owner chooses: merge before the restart and accept the gap until then, or refresh the block from a read-only run they do themselves.
- **I-05 (eSett-derived numbers public).** Still the owner's call. Either read eSett's terms, or decide whether the agreement statistics, the "(esett)" row in `notes/mari-plan.md` and `tests/cassettes/esett_exp14_day.yaml` stay public.
- **I-07 (D-1 proposed).** Still the owner's call. Accept or reject D-1 in `DEVIATIONS.md`, which says a first print must be an `exact` vintage. Also decide whether the three ISPs scored on 29 Oct against estimated vintages (06:45, 07:00 and 07:30 UTC) stay in the tables.

### (b) New items, ranked

#### I-17 The challenger's running numbers count ISPs from before it existed

**Why.** `scorecard.lines` builds the bar dicts over every ISP the bar scored, at `src/nordcast/scorecard.py:158-162`, and passes them unchanged to every emitted line at `:177-181`. `skill` fills any ISP the method lacks with persistence (`:62-66`). So for the challenger, ISPs from before its first call count as "misses filled with persistence".
- Against persistence, each such ISP adds d = 0.
- Against ar(1), it adds loss(ar1) − loss(persistence), which is a comparison of persistence with ar(1) that the challenger had no part in.
- Against climatology, it adds loss(climatology) − loss(persistence's one-hot Brier).

Because the statistic averages per Copenhagen day and every day weighs the same, a single pre-start ISP on a day of its own carries a full day's weight. The pre-registration fills a challenger miss with persistence only inside its window (`notes/preregistration.md:29,32`), and that window opens on its first full day. A day before the challenger's first call is not a miss.

In the stamped files, the challenger's first target is 29 Oct 19:45 UTC. Each horizon has three earlier headline ISPs: at 15 min, 28 Oct 20:45, 29 Oct 07:45 and 29 Oct 20:15 Copenhagen. The 28 Oct day contains nothing but a pre-start ISP. The published 15-min challenger row therefore averages four days (28, 29, 30, 31 Oct), one of which is persistence against itself. If the other days are left as they are, the published +6.0 MW would be about +8 MW (6.0 × 4/3). That is an estimate from the day counts, not a recomputation. The ar(1) and climatology columns are distorted in a direction that depends on persistence's own losses on those ISPs. Since the stamped files show no challenger miss after its start, every fill in the published challenger rows comes from this.

**Exact change.** In `lines()`, for each emitted line, set `start = min(got)`. Restrict `bar`, `bar_brier`, `ar1` and `clim` to ISPs `>= start` before `skill(...)` and `_dm_series(...)`. Leave `skill` itself and every existing key unchanged. The headline's start is the bar's own first ISP, so its numbers don't move. Add one sentence to the module docstring: the running numbers count from the method's first call; the pre-registered window, from its first full day, is the test's and is not computed here. Add a CHANGELOG line: "scorecard: a challenger's running numbers start at its first call (tooling, not the record)".

**Acceptance.** A new `tests/test_scorecard.py::test_a_challenger_is_not_scored_before_its_first_call`. Let `a = T0 + 10 h` (2 Nov Copenhagen) and `b = a + 1 day`. Rows at 15 min: persistence pinball 10 and Brier 2.0 at both; ar(1) pinball 8 at both; climatology Brier 0.6 at both; model equal to persistence at both; challenger only at `b`, with pinball 6 and Brier 0.5. Expected:

| challenger, against | today | after the fix |
|---|---|---|
| persistence, pinball | (0 + 4)/2 = 2.0 | 4.0 |
| ar(1), pinball | ((8 − 10) + (8 − 6))/2 = 0.0 | 2.0 |
| climatology, Brier | ((0.6 − 2.0) + (0.6 − 0.5))/2 = −0.65 | 0.1 |
| persistence, Brier | (0 + 1.5)/2 = 0.75 | 1.5 |

The headline's values against ar(1) are −2.0 before and after. The test reads element `[0]` of each tuple. All 581 existing tests still pass; `test_pinball_vs_ar1_fills_a_missed_call_with_persistence` still passes because its miss comes after the first call.

**Risk.** Low. The published challenger numbers move at the next job run. No verdict depends on them, since the window never opened. Not a pre-registered number.

**Implement in this run: yes.**

Status: done in 5eec655. `tests/test_scorecard.py::test_a_challenger_is_not_scored_before_its_first_call` failed before the change with the "today" value (2.0) and passes after with the hand-worked 4.0, 2.0, 0.1 and 1.5; the headline's −2.0 is unchanged. Checks: 582 passed, 12 skipped; ruff check clean; ruff format 179 files formatted. The problem was real as described.

#### I-18 The on-time share's denominator stops where the release calendar stops

**Why.** `scorecard.due_since` counts due ISPs from the `release` table (`src/nordcast/scorecard.py:263-267`). `heartbeat.on_time` does the same (`src/nordcast/heartbeat.py:43-51`). The only code that adds release rows is `jobs/freeze.py:29-31`, and it adds only today and tomorrow. Any day on which `freeze.py` did not run therefore never gets release rows, and its ISPs never count as due. That contradicts "a call not frozen in its window is a miss" (`notes/preregistration.md:15`) and `notes/controls.md:67`.

`freeze.py` last ran at 22:55 UTC on 31 Oct, so the calendar ends at 1 Nov 23:45 Copenhagen (22:45 UTC). Worked by hand from a first headline ISP at 28 Oct 19:45 UTC:
- At 26 Nov 12:00 UTC, the true count of due 15-min ISPs is (26 Nov 12:15 − 28 Oct 19:45)/15 min + 1 = **2,755**.
- The release table gives **397**.
- After a restart, `freeze.py` adds only the restart day and the next. The 2 Nov onward gap is never inserted, so it is never counted.

With 23 scored headline calls, the table would show 23/397 = **5.8 %** where the record's own rule gives 23/2,755 = **0.8 %**. The same flaw would make G1 ("30 days in a row with 99 % frozen on time", `docs/README.md:9`) measurable only over days on which the jobs ran.

**Exact change.**
- `calendar.due_count(first, now, horizon_min) -> int`: the number of ISP starts `s` on the 15-min UTC grid with `first <= s` and `s - horizon <= now`, which is `max(0, (now + horizon - first) // ISP + 1)`. In UTC the clock changes need no special case.
- `scorecard.due_since` keeps its first query (the method's own first ISP) and replaces the per-horizon release count with `calendar.due_count(first, now, h)`.
- `heartbeat.on_time` takes `due` as the sum of `due_count` over the horizons for the last 24 h: due between `now - span` and `now`, from the record's first headline ISP. Its `frozen` count stays a forecast query (model rows whose `period_end - h` falls in the span).
- README, the paragraph under the table: "On-time is the share of forecasts due since the start that were frozen inside their window". This is now true, so leave it.

**Acceptance.**
- `tests/test_calendar.py::test_due_count`:
  - `due_count(2026-10-28T19:45Z, 2026-11-26T12:00Z, 15) == 2755`; the same with h = 30 gives 2756 and with h = 60 gives 2758.
  - `due_count(2026-11-02T00:00Z, 2026-11-03T00:00Z, 15) == 98`.
  - `due_count(2026-11-02T00:00Z, 2026-11-01T23:00Z, 15) == 0`.
  - The Copenhagen day of 25 Oct 2026 (22:00Z on the 24th to 23:00Z on the 25th, end exclusive) holds 100 ISPs, matching `len(calendar.isps(date(2026, 10, 25)))`.
- A DB test with the `db` fixture: load releases for one day only, freeze one headline call at its first ISP, call `due_since` with `now` three days later, and check it equals `due_count`, not the release count.
- The existing heartbeat tests pass.

**Risk.** Low. The on-time share drops sharply at the owner's next run, to below 1 % at 15 min. That is the true number, and the README prose already describes it. Nothing pre-registered changes: on-time is "reported beside the test" (`notes/preregistration.md:45`).

**Implement in this run: yes.**

Status: done in c2cedeb. The problem was real: with the release table ending on 27 Oct, `due_since` and `heartbeat.on_time` gave 148 and 0 for a call frozen on 26 Oct and a `now` three days later, against 290 and 288 after. Hand-worked values in `test_due_count` (2755 / 2756 / 2758, 98, 0, 100) held first time. `heartbeat` imports `due_count` inside `on_time`, so its by-hand check stays standard-library only. Checks: 585 passed, 12 skipped; ruff check clean; ruff format 179 files formatted.

#### I-19 Say plainly which calls in the table are unstamped, and which frozen calls will never be scored

**Why.** Two kinds of call are invisible on the public page.
- **Scored but not stamped.** The scorecard counts scored calls from the database (`QUERY`, `src/nordcast/scorecard.py:34-41`), whether or not they are in a stamped file. The README shows 23 headline and 20 challenger calls per horizon, against 22 and 19 in `forecasts/frozen/`. So 6 of the 129 scored calls in the published table (3 horizons × 2 methods) are covered by no public proof. `ops/run_jobs.sh:32-33` runs the scorecard right after the stamp, so the next table will always include a few calls frozen after midnight.
- **Frozen but never scored.** `schedule.due_for_score` looks back only 14 days (`src/nordcast/schedule.py:30-41`). `score_isp` writes nothing when there is no first print (`src/nordcast/score.py:84-87`). The schema's `print_missing` status (`supabase/migrations/20261028190000_isp_record.sql:124-125`) is never written by any code (grep finds it only in the migration). A frozen call whose first print never reached the archive therefore leaves the table without a trace. One case already exists: the calls for the ISPs on 31 Oct whose first print would have come after the archive's last pull (22:45 UTC), the last hour or so of freezes.

PROJECT-STARTER section 6: "Nulls are reported as plainly as wins."

**Exact change.**
- `scorecard.STATUS_QUERY`: `select f.sha256, r.period_end, s.status from forecast f join release r using (release_id) left join score s using (forecast_id) where r.release_kind = 'dk1_isp' and f.source_kind in ('model', 'challenger')`.
- `scorecard.stamped_hashes(folder) -> set[str]`: the row `sha256` values of every `dk1-*.json` in `folder`, standard library only.
- `scorecard.record_note(status_rows, stamped, now) -> str`. Let S = rows with status `'scored'`, U = the scored rows whose sha256 is not in `stamped`, P = unscored rows whose ISP is within 14 days of `now`, and L = unscored rows older than that. The exact text is "Of {S} scored calls in the table, {U} {is|are} frozen in the database but not yet in a stamped file. {P} frozen {call is|calls are} waiting for a first print; {L} frozen {call has|calls have} had none recorded for over 14 days and will not be scored." Use the singular forms when the number is 1.
- `jobs/scorecard.py` writes `markdown(table) + footer(rows, now) + " " + record_note(...)` inside the markers.
- Writing `print_missing` score rows is not part of this item. When a missing print becomes final is a rule about the record, so that stays the owner's call (see the PARKING line suggested below).

**Acceptance.** `tests/test_scorecard.py::test_record_note`. Rows: `('a', T0, 'scored')`, `('b', T0 + ISP, 'scored')`, `('c', T0 + 2 ISP, None)`, `('d', T0 − 20 days, None)`; `stamped = {'a'}`; `now = T0 + 1 h`. The result must equal "Of 2 scored calls in the table, 1 is frozen in the database but not yet in a stamped file. 1 frozen call is waiting for a first print; 1 frozen call has had none recorded for over 14 days and will not be scored." `stamped_hashes(Path("forecasts/frozen"))` returns 321 hashes (12 + 204 + 105). The note appears inside the markers, as tested in `test_the_footer_sits_inside_the_markers`.

**Risk.** Low. The note changes on run days, as the I-06 footer does. Reporting only; nothing re-scored.

**Implement in this run: yes.** Suggested PARKING line for the owner: "write `print_missing` score rows for frozen calls with no first print after N hours, and decide how the test treats them".

Status: done in 654f67c. Hand-worked note text and the 321 stamped hashes (12 + 204 + 105) held first time; plural forms, non-row files and the missing-folder case are tested too, and a DB test runs `STATUS_QUERY` on a frozen call with no score. `jobs/scorecard.py` was edited, not run. The `print_missing` line is in PARKING.md. Checks: 591 passed, 12 skipped; ruff check clean; ruff format 179 files formatted.

#### I-20 The pre-registered traded number: 10 MW hold-into-imbalance P&L on the scorecard

**Why.** Desk-seat question 2: the record shows a direction and MW but no number the market trades around. The pre-registration lists "the hold-into-imbalance P&L (10 MW in the called direction, settled at the first-print imbalance price vs day-ahead)" as reported beside the test (`notes/preregistration.md:45`). No code computes it from the live record. `pnl.py` and `positions.py` run only on the replay, with a different, z-scored L1 rule, and that rule needs `SD_WINDOW // 2` = 336 past calls before it takes a position (`src/nordcast/positions.py`). The live record has 22 calls per horizon, so that rule would give no P&L at all. The pre-registered rule needs nothing of the sort. `notes/limits.md:11-13` sets the limits that apply to every simulated position. Both prices are stored Energinet series, class B: `energinet.dk1.imbalance_price_eur` and `energinet.dk1.da_price_eur`.

**Exact change.** In `src/nordcast/scorecard.py`, standard library only:
- **Constants:** `SIZE_MW = 10.0`, `SLIPPAGE_EUR_MWH = 2.0`, `DAILY_LOSS_LIMIT_EUR = 5000.0`, `USUAL_STEPS = {15: 4, 30: 5, 60: 7}`, `GUARDRAIL_CAP = 0.25`. These are copies. A test under all groups asserts they equal `pnl.SLIPPAGE_EUR_MWH`, `pnl.DAILY_LOSS_LIMIT_EUR`, `positions.USUAL_STEPS`, `positions.SIZE_MW` and `layers.systematic.GUARDRAIL_CAP`.
- **`hold_pnl(calls)`.** Each call is `(isp, horizon, label, direction, steps, imb, da)`.
  - Position in MW: `SIZE_MW × {up: +1, down: −1, none: 0}`.
  - Stale feed: with `behind = steps − USUAL_STEPS[h]`, flat when `behind >= 2` and capped at ±2.5 MW when `behind == 1`.
  - `imb` or `da` None: no P&L, counted as `no_price`.
  - Gross = `pos × 0.25 × (imb − da)`; cost = `|pos| × 0.25 × 2.0`; net = gross − cost.
  - Daily loss limit, per (label, horizon, Copenhagen day of the ISP), in ISP order: once the running net reaches −5,000 or less, every later ISP that day is flat, and the day counts once in `limit_days`.
  - Returns `{(h, label): {"isps", "positioned", "no_price", "gross_eur", "net_eur", "net_per_positioned", "limit_days"}}`.
- **`markdown_pnl(table)`:** a second table inside the markers, with columns `| horizon | method | ISPs | positioned | no price | gross EUR | net EUR | net EUR per positioned ISP | loss-limit days |`.
- **`jobs/scorecard.py`**, for every scored model and challenger call:
  - `imb` is the earliest vintage of `energinet.dk1.imbalance_price_eur` for the ISP, through `score.first_print` plus `store.value_asof`. It is None when that vintage is `estimated` and the ISP is on or after `score.RECORD_START`, the same guard as I-07.
  - `da` is `store.value_asof(conn, "energinet.dk1.da_price_eur", isp, imb_published_at)`.
  - `steps` is `round((target − max(history_asof(TARGET, cutoff − 3 h, cutoff, cutoff))) / 15 min)`, with `cutoff = data_cutoff`. This is the same `asof` the freeze used, so it reproduces the call's own `steps`.
- **README**, one paragraph under the P&L table: what it is (the pre-registered rule, the 2 EUR/MWh slippage as a stated assumption, the `notes/limits.md` limits), that it is paper only and reported beside the test, not as the test, and that no output is a recommendation.
- **CHANGELOG:** one line.

**Acceptance.** `tests/test_scorecard.py::test_hold_pnl_hand_worked`. All at 15 min, usual steps unless stated:

| case | expected |
|---|---|
| up, imb 150, da 50 | gross 250.0, net 245.0 |
| down, same prices | gross −250.0, net −255.0 |
| none | P&L 0, not positioned |
| up, `behind = 1` (2.5 MW) | gross 62.5, cost 1.25, net 61.25 |
| up, `behind = 2` | flat, not positioned |
| up, imb 10, da 50 | gross −100.0, net −105.0 |
| imb None | `no_price == 1`, nothing added |

Loss limit: 25 down calls on one Copenhagen day, each with imb − da = +100, so each nets −255. The running net is −4,845 after 19 and −5,100 after 20, so ISPs 21 to 25 are flat: day net −5,100.0, positioned 20, `limit_days` 1. The constants-parity test passes under `--all-groups`. `markdown_pnl({})` returns the header with one "no scored calls yet" row.

**Risk.** Medium. It needs a DB query for every scored call, a few thousand per run, which is fine at one run a day. The first tables will be tiny and noisy, and the paragraph must say so. The P&L lags the score by about 45 min (the imbalance-price lag). Persistence's one-hot direction almost always takes a position, so the headline's P&L is the clean case. The table appears only at the owner's next job run.

**Implement in this run: yes.** The rule and the limits are both already written down, the prices are class B, and nothing frozen or pre-registered changes. Do not run `jobs/scorecard.py`. Test the job's price-and-steps assembly with the `db` fixture.

Status: done in 9329721. The problem was real: nothing in the live path computed the pre-registered P&L. Hand-worked values (245, -255, 61.25, -105, 0, no price) held first time, and the loss-limit case gave -5,100.0 net on 20 positioned ISPs with `limit_days` 1. `scorecard.hold_pnl`, `pnl_calls` (prices from the earliest vintage with the I-07 estimated guard; day-ahead as known at the imbalance print; steps counted from `data_cutoff` as the freeze counted them), `markdown_pnl`, `PNL_QUERY`; the job writes the second table inside the markers and the readme has the paragraph under it. A DB test covers the price and steps assembly. Decisions the spec left open: a call with no imbalance price gets no day-ahead price either (no price pair), a call with no known history takes no position, a no-price ISP is counted before the loss limit is checked, and only the headline and challengers are in the table (the bars are not). The job was not run, so the readme table has no P&L yet. Checks: 601 passed, 12 skipped; ruff check clean; ruff format 179 files formatted.

#### I-21 The jobs commit under the machine's default identity, and the daily test run skips the model tests

**Why.**
- **Commit identity.** `jobs/stamp_daily.py:81` and `jobs/scorecard.py:34` call `git commit` with no identity flags, and so do `jobs/archive.py:168-169,182` and `src/nordcast/backup.py:127-128,137` for the private repos. So every "Stamp" and "Scorecard" commit pushed to the public `origin/main` carries the machine's default author address. That is a personal mailbox, not the noreply address the owner's rule requires: see `git log origin/main --format='%an <%ae> %s' | grep -E 'Stamp|Scorecard'` (e.g. `3db71a9`, `9c2b5e8`). PROJECT-STARTER section 2 asks for the identity to be written out in every commit command. Pushed history can't be rewritten, so the only fix is forward.
- **Daily test run.** `ops/run_jobs.sh:37` runs `uv run --quiet pytest -q`. Since I-03 that run skips the 14 model and chart modules instead of failing, so the daily check no longer covers the challenger, the P&L or the figures.
- **Ignore patterns.** `.gitignore` has the unanchored patterns `runs/`, `status/` and `CLAUDE.md`. PROJECT-STARTER section 8 says to anchor them. Nothing tracked is affected today: no tracked path matches.

**Exact change.**
- New `src/nordcast/gitid.py` with `IDENTITY = ("-c", "user.name=rikokardamow", "-c", "user.email=236246648+rikokardamow@users.noreply.github.com")`.
  - `jobs/stamp_daily.py` and `jobs/scorecard.py` use `["git", *gitid.IDENTITY, "commit", ...]`.
  - `jobs/archive.git` and `backup.git` put `*gitid.IDENTITY` after `-C <repo>`.
- `ops/run_jobs.sh:37`: `uv run --quiet --all-groups pytest -q`.
- `.gitignore`: `/runs/`, `/status/`, `/CLAUDE.md`.
- CHANGELOG: one line, saying that earlier job commits keep the old address because pushed history is never rewritten.

**Acceptance.**
- `tests/test_public_claims.py::test_every_job_commit_carries_the_noreply_identity`: for every `.py` under `jobs/` and `src/nordcast/`, each line that builds a `"commit"` git call either goes through a helper that adds `gitid.IDENTITY` or contains it. Check by a regex over the source, listing the offending `file:line`.
- A unit test that `backup.git` passes `user.email=236246648+rikokardamow@users.noreply.github.com`, using a monkeypatched `subprocess.run`.
- `grep -n "all-groups pytest" ops/run_jobs.sh` matches line 37.
- `git check-ignore -v runs/x status/x CLAUDE.md` still ignores all three.

**Risk.** Low. The `push_own` filter (`ops/run_jobs.sh:19`) matches the subject line only, so it is unaffected. Don't run any job to check this.

**Implement in this run: yes.**

Status: done in 6b84887. The problem was real: all four commit calls used the default identity. `nordcast.gitid.IDENTITY` is used by `stamp_daily`, `scorecard` and `backup.git`. `jobs/archive.py` runs as a standalone PEP 723 script with no `nordcast` install, so it carries its own copy of the tuple, which `test_the_archive_script_keeps_its_own_copy_of_the_identity` keeps equal to gitid's (a deviation from the spec's wording, which named `gitid` for archive too). `ops/run_jobs.sh:37` has `--all-groups`; the three ignore patterns are anchored and `git check-ignore -v runs/x status/x CLAUDE.md` still ignores all three. No job was run. Checks: 607 passed, 12 skipped; ruff check clean; ruff format 180 files formatted. Owner: earlier Stamp and Scorecard commits already on origin/main keep the old address.

#### I-22 Stale public text: "published every quarter-hour", "will rise", "written to disk", "so the scorecard can show it"

**Why.**
- `README.md:3` says the forecasts are "published every quarter-hour". They are frozen into a local database every quarter-hour and published the next morning. No call has been frozen since 31 Oct 2026, 22:55 UTC (I-01 status, from the backups).
- `README.md:19` says "Updated by the scoring job after each day's forecasts are timestamped" and "the on-time share starts low and will rise as the days accumulate". The table has not changed since 31 Oct. With I-18 the share will fall, not rise.
- `docs/README.md:5` says "every forecast is written to disk before its deadline, hashed, timestamped". This is the claim round 1 corrected in the README (I-06) but not here.
- `src/nordcast/quality.py:3-4` says the outlier flag is kept "so the scorecard can show it". The scorecard selects no `outlier` column (`src/nordcast/scorecard.py:34-41`).

**Exact change.**
- `README.md:3`: "published every quarter-hour" becomes "frozen every quarter-hour".
- `README.md:19`: keep the first two sentences and replace the third with "The record is paused: the last call was frozen at 22:55 UTC on 31 October 2026, and the last stamped day is 30 October. Every quarter-hour since then is a missed call under the pre-registration and counts in the on-time share when the record restarts."
- `docs/README.md:5`: "So every forecast is written to the database with its hash before its deadline; the next morning the day's rows go into one file, which is hashed and timestamped, and later each forecast is scored against the first number Energinet publishes."
- `quality.py`: "flagged as an outlier and stored with the score (`score.outlier`); the scorecard does not show it yet."
- `tests/test_public_claims.py` pins all four.
- Owner note: delete the pause sentence at the restart. I-09's checklist should say so.

**Acceptance.**
- `grep -c "published every quarter-hour" README.md` returns 0, and `grep -c "will rise" README.md` returns 0.
- `grep -c "written to disk before its deadline" docs/README.md` returns 0.
- The new tests pass.

**Risk.** Low. The pause sentence goes stale on the day of the restart, so whoever restarts must delete it.

**Implement in this run: yes.** These are facts already established in this file, the pause line states no cause, and no number changes.

Status: done in 37e5ec6. The four stale claims are corrected as specified and pinned by four tests in `tests/test_public_claims.py` (the greps return 0). The README pause sentence is dated to the last record facts in this file (last freeze 22:55 UTC on 31 Oct, last stamped day 30 Oct); the owner must delete it at the restart, and the I-09 line in PARKING.md now says so. Checks: 617 passed, 12 skipped; ruff check clean; ruff format 180 files formatted.

#### I-23 A day stamped while the calendars are unreachable never gets a proof

**Why.** `jobs/stamp_daily.write_day` writes the file and its `.sha256` and appends the `.ots` only if `stamp.stamp` succeeds (`jobs/stamp_daily.py:57-59`). `stamp.stamp` returns None on any `OSError` or `SubprocessError` (`src/nordcast/stamp.py:37-41`). The file is then committed. `unstamped_days` skips it from then on because the file exists (`:47`), and the upgrade loop looks only at existing `.ots` files (`:71-73`). So a day whose stamping failed stays without a proof for good, and `verify_record.py` reports it as `missing` every time. No committed day is affected (all three have `.ots`), but this guard matters most at the restart.

Concrete input: run `main()` once with `stamp.stamp` raising `CalledProcessError`, then once with it succeeding. The second run should add the `.ots`; today it adds nothing.

**Exact change.** `stamp_daily.restamp_missing(folder, stamp_fn=stamp.stamp) -> list[Path]`: for each `dk1-*.json` with no `.ots`, call `stamp_fn(path)` and return the proofs it created. `main()` calls it before the upgrade loop and adds the results to `changed`. The docstring says that a late stamp proves existence only from the day it was made, and the commit message is unchanged (`Stamp dk1-…`), so `push_own` still accepts it.

**Acceptance.** `tests/test_stamp_daily.py::test_a_missing_proof_is_retried`, with no database:
- tmp folder containing `dk1-2026-11-02.json` and its `.sha256`, no `.ots`.
- `restamp_missing(tmp, lambda p: None) == []`.
- `restamp_missing(tmp, fake)` == `[tmp/"dk1-2026-11-02.json.ots"]`, where `fake` writes `p.ots` and returns its path.
- A third call returns `[]`, because the proof now exists.
- The existing stamp test passes.

**Risk.** Low. A proof stamped late is weaker than a timely one, but it is still a proof. The file's bytes are never touched.

**Implement in this run: yes.**

Status: done in e344c99. The problem was real: `stamp_daily` had no path that revisited a day file with no `.ots` (`unstamped_days` skips existing files and the upgrade loop reads only existing proofs). `restamp_missing(folder, stamp_fn=None)` (the default resolves `stamp.stamp` at call time, so it can be patched) is called in `main()` before the day-writing loop rather than just before the upgrade loop, so a day whose stamp just failed is not retried in the same run against the same dead calendars (a second 90 s timeout); the proofs it makes go into `changed`, so the `Stamp dk1-...` commit message is unchanged. No database is needed for the tests. The real record is unaffected: all three days have proofs. Checks: 609 passed, 12 skipped; ruff check clean; ruff format 180 files formatted.

#### I-24 The verifier does not check one call per slot, or that a row sits in its own day's file

**Why.** The database enforces one call per (release, source_kind, method, horizon) through the constraint `forecast_one_call` (`supabase/migrations/20261028190000_isp_record.sql:99-100`). That is the property that rules out freezing two calls and keeping the better one. The public verifier, which a stranger runs without the database, doesn't check it. `verify.verify_file` checks the hashes, the timing and the proofs per file, but nothing across files (`src/nordcast/verify.py:55-68,90-98,149-153`). It also doesn't check that each row's `data_cutoff` falls on its file's Copenhagen day, which is how `jobs/stamp_daily.day_rows` groups rows (by `frozen_at`; `data_cutoff` is the same moment, give or take milliseconds).

Concrete input: copy `dk1-2026-10-28.json` to `dk1-2026-11-02.json` with a fresh `.sha256`, and treat its proof as `pending`. Today `verify_dir` reports both files as `ok`, even though 12 slots appear twice and every row in the copy is dated four days early. Checked by hand on 26 Nov against the real record: across the 321 rows there are no duplicate slots, and no row's `data_cutoff` is off its file's day.

**Exact change.**
- `verify.duplicate_slots(folder) -> list[tuple]`: the `(target_period, horizon_min, source_kind, method)` keys that appear more than once across all files.
- `FileReport.off_day`: indexes of rows whose `data_cutoff`, in Copenhagen time, falls outside [file day 00:00 − 60 s, next day 00:00 + 60 s). The tolerance allows a freeze read just before midnight and committed just after.
- `ok` also requires `not off_day`.
- `jobs/verify_record.py` exits 1 when `duplicate_slots` is non-empty, and the markdown gains a "Duplicate slots: none" line and an "off day" column.

**Acceptance.**
- On the real record: `duplicate_slots(Path("forecasts/frozen")) == []`, every `off_day == []`, and the exit code is still 0.
- Synthetic: the copy described under Why, with `_proof_state` monkeypatched to `("pending", [])`, gives 12 duplicate slots, a copied file with `off_day == list(range(12))` and `ok` False, and exit code 1.
- A row with `data_cutoff` at 23:59:30 Copenhagen on the day before its file's day is not off-day, while one at 23:58:00 is.

**Risk.** Low. Read-only. The 60 s tolerance is stated in the docstring.

**Implement in this run: yes.**

Status: done in 5dd416c. The gap was real as described. On the real record `duplicate_slots(Path("forecasts/frozen")) == []`, every `off_day == []` and the script still exits 0 (all three by test); the copied-day input gives 12 duplicate slots, `off_day == list(range(12))` on the copy, `ok` False and exit 1. The 60 s tolerance is tested at both ends of a day (30 s outside is in, 120 s outside is off). The day runs from one wall-clock Copenhagen midnight to the next, so 23 to 25 h at a clock change. `FileReport.off_day` has a default, so older constructors still work; the markdown table gains an "off day" column and a "Duplicate slots" line, and the plain output gains both too. Checks: 613 passed, 12 skipped; ruff check clean; ruff format 180 files formatted.

#### I-25 Two public exhibits break chart rules

**Why.**
- **Gain and loss shown by colour.** `notebooks/build_12_risk.py:88` colours each daily P&L bar blue for a gain and navy for a loss, and the caption says so ("blue gain, navy loss", `:104`; `notebooks/12_risk.tex`). PROJECT-STARTER 7.2 rule 3: direction is shown with a sign, never with colour.
- **A finding from one observation.** The `10_position` caption states a finding from n = 1: "matched the first print's direction in 0% of 1 positioned quarter-hours" (`notebooks/build_10_position.py:109-110`). It also says "first print" while the same caption says "Estimated vintages". Rule 1 asks for a finding, and a 0 % rate from one ISP is not one.

**Exact change.**
- `build_12_risk.py`: one colour for every bar (`ps.PALETTE[1]`), so the sign comes from the bar's side of zero, and the caption drops "(blue gain, navy loss)".
- `build_10_position.py`: pick a week with at least 20 positioned ISPs for the title. If there is none, state the year's positioned share and hit rate with its interval, which the notebook already computes (`:43-77`). Say "the latest estimated vintage" instead of "first print".
- Redraw both figures through `paper_style.save`.

**Acceptance.** `tests/test_paper_style_guard.py` passes. The new `12_risk.tex` contains no "blue gain". The new `10_position.tex` finding states n ≥ 20 or the yearly rate.

**Risk.** Low.

**Implement in this run: no.** Redrawing needs the git-ignored `data/layers/` and `data/training/`. Those are not in this worktree, they are rebuilt from the database by `jobs/layer_calls.py`, and they can't be taken from the main checkout. The code edits are ready for the owner's next redraw.

### Order for the implementer (round 2)

The same rules as round 1's section 3 apply.
- After each item, run `env -u VIRTUAL_ENV uv run --all-groups pytest -q -p no:cacheprovider && env -u VIRTUAL_ENV uv run ruff check && env -u VIRTUAL_ENV uv run ruff format --check .`.
- Make one commit per item with the explicit identity, never `git add -A`, and never push.
- Never run `jobs/scorecard.py`, `jobs/stamp_daily.py`, `jobs/freeze.py`, `jobs/pull_live.py` or `ops/*.sh`.
- Never edit `forecasts/frozen/`, `notes/preregistration.md` or `paper_style.py`.

Do the items in this order:
1. **I-17**, the challenger starts at its first call.
2. **I-18**, the on-time denominator from calendar arithmetic.
3. **I-19**, the record note.
4. **I-12**, coverage by block, as amended in (a).
5. **I-20**, the P&L table.
6. **I-21**, the commit identity, the daily test groups and the ignore anchors.
7. **I-23**, retry a missing proof.
8. **I-24**, the verifier's slot and day checks.
9. **I-22**, the stale text. It goes last because its wording assumes I-18 has landed.

CHANGELOG gets one "tooling, not the record" line each for I-17, I-18, I-19, I-20 and I-21. I-25 stays parked.
