# nordcast

Short-term forecasts of the power imbalance in western Denmark (DK1), frozen every quarter-hour and scored against the grid operator's first published number.

Energinet runs the Danish grid. Every 15 minutes it has to make up the difference between what was scheduled and what actually happened: if generation falls short it buys up-regulation, if there is too much it buys down-regulation. nordcast forecasts which way that will go and by how many megawatts, 15, 30 and 60 minutes ahead of each quarter-hour.

The point is the record rather than the model. Each forecast is written to the database before its deadline, with its hash, and the database's own clock refuses anything later. After midnight the day's rows are written to one file, hashed, and timestamped with OpenTimestamps, so the Bitcoin proof shows the rows existed by the next morning; for the hours before that, the row hashes and the database clock are what vouch for the timing. Once Energinet publishes the outcome, the forecast is scored against that first number. Nothing is revised afterwards, so the table below includes the misses and the deadlines that were not met.

The forecast on the record today is persistence, the assumption that the next quarter-hour looks like the last one. A LightGBM model runs alongside it as a challenger. It is frozen and scored on exactly the same terms, but it only replaces persistence if it passes the test set out in advance in `notes/preregistration.md`, and not before 1 April 2027.

![DK1 system imbalance and wind forecast error, 20 to 26 October 2026](notebooks/01_look.png)

*Figure: Up-regulation was needed in 34% of quarter-hours and down-regulation in 36% in DK1, 20 to 26 October 2026. Source: Energinet, Energi Data Service (ImbalancePrice, PowerSystemRightNow, Forecasts_5Min); CC BY 4.0; as of 2026-10-31.*

The upper panel is the forecast target, the balancing energy Energinet activated in each quarter-hour. The lower panel is the main thing a model can see coming: wind generation arriving above or below the day-ahead forecast.

## Scorecard

Updated by the scoring job after each day's forecasts are timestamped. The record started on 28 October 2026 and the jobs only began running on a timer on 29 October, so for now the numbers say very little. The record is paused: the last call was frozen at 22:55 UTC on 31 October 2026, and the last stamped day is 30 October. Every quarter-hour since then is a missed call under the pre-registration and counts in the on-time share when the record restarts.

<!-- scorecard -->
| horizon | method | calls | direction hit | pinball vs persistence (90 % CI) | Brier vs persistence | Brier vs climatology | coverage q10–q90 | on-time | live since |
|---|---|---|---|---|---|---|---|---|---|
| 15 min | headline | 23 | 26.1 % | +0.0 MW (+0.0 to +0.0) | +0.000 (+0.000 to +0.000) | -0.646 (-1.236 to +0.072) | 95.7 % | 9.5 % | 28 Oct 2026 |
| 15 min | lightgbm_v1 (challenger) | 20 | 45.0 % | +6.0 MW (+3.5 to +8.4) | +0.301 (-0.088 to +0.772) | -0.345 (-0.839 to +0.149) | 90.0 % | 8.3 % | 29 Oct 2026 |
| 30 min | headline | 23 | 39.1 % | +0.0 MW (+0.0 to +0.0) | +0.000 (+0.000 to +0.000) | -0.698 (-1.068 to -0.351) | 100.0 % | 9.5 % | 28 Oct 2026 |
| 30 min | lightgbm_v1 (challenger) | 20 | 35.0 % | +5.9 MW (+3.4 to +8.4) | +0.345 (+0.135 to +0.528) | -0.353 (-0.764 to +0.058) | 90.0 % | 8.3 % | 29 Oct 2026 |
| 60 min | headline | 23 | 47.8 % | +0.0 MW (+0.0 to +0.0) | +0.000 (+0.000 to +0.000) | -0.717 (-1.136 to -0.345) | 100.0 % | 9.4 % | 28 Oct 2026 |
| 60 min | lightgbm_v1 (challenger) | 20 | 30.0 % | +6.0 MW (+2.3 to +9.7) | +0.237 (+0.045 to +0.533) | -0.480 (-0.902 to -0.059) | 90.0 % | 8.2 % | 29 Oct 2026 |
<!-- /scorecard -->

Calls is the number of scored forecasts at that horizon. Direction hit is how often the forecast named the right direction (up, down, or neither). The pinball column compares the volume forecast with plain persistence, in MW, with a 90% bootstrap interval; positive is better, and for persistence itself it is zero by definition. Coverage is how often the actual value fell inside the published 10th to 90th percentile range, where 80% is the target. On-time is the share of forecasts due since the start that were frozen inside their window. The ar(1) column is the pre-registered second condition: the same comparison against persistence with mean reversion, the replay's winner, which the challenger must not be worse than; for the headline it shows how persistence itself stands against ar(1). The two p-values are reported beside the test, not as the test, which is the bootstrap interval: DM p is a Diebold-Mariano test of the pinball difference against persistence, and the Kupiec p tests whether coverage differs from the 80% target. A dash means there is too little data or no difference to test.

The second table is the pre-registered traded number: what 10 MW held in the called direction for each quarter-hour would have made, bought at the day-ahead price and settled at the first-published imbalance price, less 2 EUR/MWh of slippage, which is a stated assumption and not a measured cost. The limits in `notes/limits.md` apply: no position when the feed is two or more quarter-hours stale, a quarter of the size when it is one stale, and flat for the rest of a Copenhagen day once the day's net has reached a loss of EUR 5,000. "No price" counts calls whose first-published imbalance or day-ahead price is not in the record, or whose imbalance price exists only as an estimated backfill. The P&L is paper only and is reported beside the test, not as it. It is not a recommendation, and while the table rests on a few days it is noisy: read it as showing that the number can be computed, not as a result.

## Before going live

The methods were rehearsed on 2025 and 2026 data in quarterly rounds, each adding one method to the ladder. This used reconstructed data, so it is not part of the record, but it is why persistence with mean reversion is next in line.

![Replay: mean absolute error of the 15-minute call, by round](replay/mae_by_round.png)

*Figure: Adding mean reversion to persistence cut the 15-minute error by 17% to 21% in each replay round both ran. Source: Energinet, Energi Data Service (replay/scorecard.csv, h = 15 min); CC BY 4.0; as of 2026-09-30.*

The full log of each round, with the configuration and the review, is in `notes/replay-log.md`.

## Running it

The jobs run on one Mac against a local Supabase database.

```bash
uv sync --all-groups
ops/start_stack.sh                          # Colima and Supabase; Postgres on port 44332
uv run python jobs/pull_live.py             # load the latest feeds
uv run --group models python jobs/freeze.py # freeze whatever is due
uv run python jobs/score.py                 # score whatever has an outcome
uv run --all-groups pytest
```

`uv run pytest` alone runs the core suite and skips the model and chart tests. The suite makes no network call; `--network` adds the checks against the live Energi Data Service.

`ops/install.sh` sets up four launchd agents: an archive job every minute, the forecasting jobs every minute, the database stack at login, and a watchdog that reloads any of them launchd has lost. The two charts above are rebuilt by the scripts in `notebooks/`; the command is in each docstring.

## Where things are

- `src/nordcast/` is the code: data sources, the schedule, freezing, scoring, the scorecard, backups.
- `jobs/` has one script per scheduled step and `ops/` the launchd agents that call them.
- `forecasts/frozen/` holds every frozen forecast with its hash and timestamp proof. Run `uv run python jobs/verify_record.py` to recompute every hash and check the proofs offline.
- `RIGHTS.md` is the licence register: each source, its terms as recorded, and what may be published.
- `notes/` is the working record: the plan, the pre-registration, the data register, model cards and the incident log. `docs/README.md` explains how they fit together.
- `replay/` has the rehearsal rounds, `tests/` the tests, `supabase/migrations/` the schema.
- `notebooks/` has the notebooks behind the charts; [notebooks/README.md](notebooks/README.md) shows the model, position, P&L and risk charts.

Raw feeds are archived every minute to a private repository, `nordcast-archive`, so that first prints are never lost, and the database is backed up hourly to `nordcast-backups`.

## Data

Data: Energinet, Energi Data Service (https://www.energidataservice.dk/), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): imbalance prices and direction, the real-time power system feed, five-minute production and forecasts, and mFRR activations and requests. eSett is used as a second source for prices. Weather data by [Open-Meteo.com](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), free API for non-commercial use) is also recorded. `RIGHTS.md` lists every source with its licence, class and what may be published; eSett and ERA5 are private until their terms are read or accepted.

Related work: `jacobazu/dk1-imbalance-forecasting` back-tests DK1 imbalance spreads, `siddiqov/dk-power-imbalance-trading` fits CatBoost to DK1 and DK2 imbalance prices, and `nordic-balancing` provides clients for eSett, Energinet and Fingrid prices. What this project adds is the record itself: frozen, hashed, timestamped forecasts scored against the first print, a separate direction call, and a replay log.
