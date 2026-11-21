# rights

What each data source allows, as already recorded in `notes/sources.md` (and `notes/data-alternatives.md` for eSett), put in one place. Nothing here is a new reading of anyone's terms: it transcribes what the notes say, with the class that follows. Where the notes say the terms were not read or not accepted, the class is D until the owner has read them.

Classes (from the owner's project starter): **A** may publish derived numbers, no attribution burden. **B** same, with attribution. **C** research or non-commercial only; because this project is free and information only, it may be published with the licence named and no ads. **D** no, or terms not read: private only.

| source | series prefix | datasets and endpoints | licence as recorded | recorded | class | may be published | credit line |
|---|---|---|---|---|---|---|---|
| Energinet, Energi Data Service | `energinet` | `ImbalancePrice`, `MfrrEnergyActivationMarket`, `PowerSystemRightNow`, `ElectricityProdex5MinRealtime`, `Forecasts_5Min`, `DayAheadPrices` (api.energidataservice.dk); `mfrrRequest` (electricitymarketservice.energinet.dk); `ProductionConsumptionSettlement` (used by two tests, not stored) | "energi data service terms" (`notes/sources.md`); "republish raw? yes, with attribution"; the README and figure captions say CC BY 4.0 | 28 Oct 2026, API metadata | B | derived numbers, charts, the frozen record and the scored table, with the credit line | Data: Energinet, Energi Data Service, https://www.energidataservice.dk/ (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/) |
| eSett Oy, open data | `esett` | `EXP14/Prices` (api.opendata.esett.com), dk1 | "esett open data terms (not read in full; check commercial use)" (`notes/sources.md`); "assume attribution required, check commercial use" (`notes/data-alternatives.md`) | 28 Oct 2026 | D | nothing, until the terms are read | Data: eSett Open Data (only if ever published) |
| Open-Meteo, DMI HARMONIE model data | `openmeteo` | previous-runs API, `dmi_harmonie_arome_europe` (previous-runs-api.open-meteo.com) | "data cc by 4.0, 'weather data by open-meteo.com'; the free api is for non-commercial use, which this public research record is" (`notes/sources.md`) | 29 Oct 2026 | C | derived numbers only, with the licence named; no raw rows, no ads | Weather data by Open-Meteo.com, https://open-meteo.com/ (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/; free API, non-commercial) |
| Copernicus Climate Data Store, ERA5 single levels | `era5` | `reanalysis-era5-single-levels` through `cdsapi` (`jobs/backfill_era5.py`) | "cc by 4.0; must be accepted on the dataset page, per account"; "not yet: no data pulled, the era5 licence isn't accepted" (`notes/sources.md`) | 30 Oct 2026 | D | nothing: no data pulled, licence not accepted | none until accepted |

Not data sources: the OpenTimestamps calendars and `blockstream.info` are used only to timestamp and check the frozen files (`src/nordcast/stamp.py`), and nothing from them is republished. The raw feed archive (`nordcast-archive`) and the hourly database backups (`nordcast-backups`) are private repositories; this file governs only what this public repository shows.

## Where eSett stands in the public repo

No figure, caption or table in the README, `docs/`, `notebooks/` or `replay/` is drawn from eSett data (searched 21 Nov 2026 for "esett"). It appears in four public places, none a figure:

- the README's Data section says it is used as a second source for prices;
- `notes/sources.md` and `notes/data-alternatives.md` report how often eSett's direction and price agree with Energinet's (99.35 % of 57,877 ISPs; price within 0.01 EUR in 98.1 %), a derived statistic about the source;
- `notes/mari-plan.md` has one row of imbalance-price spread for Oct 2024 to Feb 2025 labelled "(esett)";
- `src/nordcast/sources/esett.py`, its test cassette `tests/cassettes/esett_exp14_day.yaml` and the migration that registers it.

Whether the agreement statistics, the one `notes/mari-plan.md` row and the recorded cassette may stay public while the terms are unread is the owner's call; this file does not change them.

## For the owner to reconcile

- The database's own `source` table labels eSett and Open-Meteo `open` (its scheme is `open`, `derived`, `restricted`), and the browser views expose `open` and `derived` rows. That label is not the class above. Until the eSett terms are read, no view over `esett.*` series should be exposed.
- Energinet's terms are recorded as "energi data service terms" and the README says CC BY 4.0. The class is B on the notes' own "republish raw? yes, with attribution"; the terms page itself was not re-read for this file.
