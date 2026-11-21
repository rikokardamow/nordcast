"""house_style.json (the shared design tokens) says what the vendored
paper_style.py says. paper_style.py is not edited here."""

import json
from pathlib import Path

import pytest

pytest.importorskip("matplotlib")
from nordcast import paper_style as ps

HS = json.loads((Path(__file__).resolve().parents[1] / "house_style.json").read_text())


def test_tokens_match_paper_style():
    assert HS["tokens"] == ps.TOKENS


def test_palette_is_the_six_series_colours():
    assert HS["palette"] == list(ps.PALETTE[:6]) == list(ps.CYCLE)
    assert HS["yellow_filled_only"] == ps.YELLOW


def test_diverging_scale_matches():
    assert HS["diverging"] == list(ps.DIVERGING)


def test_font_stack_is_the_house_sans_serif():
    stack = [f.strip() for f in HS["font"].split(",")]
    assert stack == [*ps._FONT_PREFERENCE, "sans-serif"]


def test_the_scored_state_colours_are_used_for_nothing_else():
    # house rule 4: teal (hit) and brick (miss) mark scored results only
    scored = {ps.TOKENS["state_hit"], ps.TOKENS["state_miss"]}
    for key, value in HS["tokens"].items():
        if value in scored:
            assert key in ("state_hit", "state_miss")
    assert not scored & set(HS["palette"])
