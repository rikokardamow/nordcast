# deviations

Changes to the pre-registration (`notes/preregistration.md`) after the fact, each with the reason. Empty means none made. Proposals wait for the owner; nothing here has been applied.

## proposed, awaiting owner

**D-1 (21 Nov 2026, from IMPROVE.md I-07): what counts as "the first print".** The pre-registration scores "the first print of each (the earliest `published_at` in the record)". The record also holds estimated backfill vintages, whose `published_at` is a nominal lag after the ISP and not the time anyone saw the number. Tooling now refuses to score an ISP from 28 Oct 2026 on whose earliest vintage is estimated (`score.score_isp` returns `no_first_print`, writes nothing and substitutes nothing), so on that reading a call that cannot be scored against a real first print is left out rather than scored against a reconstruction. The literal wording of the pre-registration would score it. This is not an amendment: nothing was re-scored and the rule's text is untouched. If the owner agrees, an amendment would say the first print must be an `exact` vintage and that such ISPs are dropped for every method alike.

Already scored under the literal reading, left as they are (insert-only table, `on conflict do nothing`): three ISPs on 29 Oct 2026 (06:45, 07:00 and 07:30 UTC) whose earliest vintage in the development database is an estimated backfill row, published_at 30 minutes after the ISP, because the live loader had a gap then. Their calls were frozen at 06:25 UTC. Whether they stay in the headline and challenger tables is the owner's decision.
