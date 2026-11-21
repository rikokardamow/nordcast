"""RIGHTS.md has a row for every source the code reads, and nothing from a
class D source is marked publishable."""

import re
from pathlib import Path

from nordcast.sources import energinet, energinet_rt, era5, esett, open_meteo

RIGHTS = Path(__file__).resolve().parents[1] / "RIGHTS.md"
README = Path(__file__).resolve().parents[1] / "README.md"
LICENCE = "creativecommons.org/licenses/by/4.0"


def rows():
    """RIGHTS.md's source table as a list of {column: cell}."""
    table = [ln for ln in RIGHTS.read_text().splitlines() if ln.startswith("|")]
    head = [c.strip() for c in table[0].strip("|").split("|")]
    return [
        dict(zip(head, [c.strip() for c in ln.strip("|").split("|")], strict=True))
        for ln in table[2:]
    ]


def prefixes():
    ids = [
        *energinet.SERIES,
        *esett.SERIES,
        energinet_rt.SERIES_ID,
        open_meteo.series_id("point", "var"),
        era5.series_id("point"),
    ]
    return {i.split(".")[0] for i in ids}


def test_every_series_prefix_has_a_row():
    have = {r["series prefix"].strip("`") for r in rows()}
    assert prefixes() - have == set(), "RIGHTS.md has no row for these"


def test_every_energinet_dataset_is_listed():
    (row,) = [r for r in rows() if r["series prefix"] == "`energinet`"]
    datasets = {s.dataset for s in energinet.SERIES.values()}
    assert {d for d in datasets if d not in row["datasets and endpoints"]} == set()


def test_every_class_is_a_to_d_and_class_d_publishes_nothing():
    for r in rows():
        assert r["class"] in {"A", "B", "C", "D"}, r["source"]
        if r["class"] == "D":
            assert r["may be published"].lower().startswith("nothing"), r["source"]


def test_the_two_unread_sources_stay_class_d():
    by = {r["series prefix"].strip("`"): r["class"] for r in rows()}
    assert by["esett"] == "D" and by["era5"] == "D"


def test_the_credit_line_and_licence_link_are_in_the_readme_and_rights():
    assert LICENCE in RIGHTS.read_text()
    readme = README.read_text()
    assert LICENCE in readme
    assert "RIGHTS.md" in readme
    assert re.search(r"Data: Energinet, Energi Data Service", readme)
