# parking – open choices and ideas not taken yet

One line each. Numbers refer to `IMPROVE.md` (run 01, 21 Nov 2026). Nothing here is built until the owner says so.

- **I-08** Chain the daily frozen files (`forecasts/frozen/CHAIN.jsonl`, each day's sha256 with the previous one's) so append-only is checkable; changes the public proof's shape, so the owner decides and CHANGELOG says so.
- **I-09** Restart the record (no freeze since 31 Oct 2026), stamp the 31 Oct day by hand, and decide on `pmset`/an always-on host as `notes/incidents.md` already asks; at the restart also delete the sentence "The record is paused: ..." in README.md under Scorecard (added in round 2, I-22).
- **I-10** Incident entry for the 31 Oct → now gap: last archive commit 31 Oct 22:45 UTC, last backup 23:05 UTC; the cause is the owner's to state.
- **I-11** README voice: merge or drop `docs/plain-readme-charts` (plain short scorecard with the full table behind `<details>`); delete or rebase `paper-figures-2` and `literature` (superseded); look at `paper-figures` (8 ahead, 9,434 diff lines).
- **I-12** Coverage and direction hit by 4-hour Copenhagen block and by previous-ISP regime, with a Kupiec p per block, in `docs/scorecard-detail.md`; next run after I-02.
- **I-13** Always-valid monitor on the challenger window (port of desk-core `sequential`), reported beside the pre-registered bootstrap, never as the test; the owner decides whether to show it.
- **I-14** The traded number: 10 MW hold-into-imbalance P&L from the live record (first-print imbalance − day-ahead, under `notes/limits.md`) as a README column and a house-style figure; ~6 h; paper only.
- **I-15** A licence for the repo's own code and notes (MIT/Apache-2.0 for code, CC BY 4.0 for notes and figures would match the data); the owner picks.
- **I-16** Delete the disabled `.github/workflows/*.yml`; CHANGELOG 30 Oct recorded keeping them, so this reverses a decision.
- From `notes/literature.md`: Nord Pool intraday VWAP for the target and next products as a feature after G1; Chronos-2 with covariates first in the phase-2 council; the validation note should say a 60-day win is a promotion rule, not a seasonal result.
- **I-19** Write `print_missing` score rows for frozen calls with no first print after N hours, and decide how the test treats them (the schema allows the status; no code writes it). Until then the readme note counts them as "had none recorded for over 14 days".
