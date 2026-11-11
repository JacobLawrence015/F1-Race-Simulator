"""Parameters, provenance, layers and overrides (brief rules 3 and 5; CONTRACTS.md section 2)."""
from __future__ import annotations

import math

import pytest

from f1sim.config.layers import LayeredParameters, parse_override
from f1sim.errors import ConfigError, MissingDataError
from f1sim.models.params import (
    Layer, Missing, Origin, Param, ResolvedParameterSet, Status, Uncertainty,
)


def p(name, value, layer=Layer.ESTIMATED, status=Status.SYNTHETIC, sd=None, units="s"):
    return Param(name, value, units, status, Origin.SYNTHETIC if status == Status.SYNTHETIC else Origin.DEFAULT,
                 layer, "test", uncertainty=Uncertainty("normal", sd) if sd is not None else None)


def test_missing_value_is_never_zero():
    params = ResolvedParameterSet.from_params([p("a", Missing("no long runs this weekend")), p("b", 1.5)])
    values = params.to_engine_values()
    assert values["b"] == 1.5
    with pytest.raises(MissingDataError, match="no long runs"):
        values["a"]
    with pytest.raises(MissingDataError, match="not in the resolved"):
        values["c"]


def test_nan_and_none_are_refused_as_values():
    with pytest.raises(ConfigError, match="Missing"):
        p("x", math.nan)
    with pytest.raises(ConfigError, match="Missing"):
        p("x", None)


def test_every_param_needs_status_source_and_layer():
    with pytest.raises(ConfigError):
        Param("x", 1.0, "s", "not-a-status", Origin.DEFAULT, Layer.DEFAULT, "test")
    with pytest.raises(ConfigError, match="source"):
        Param("x", 1.0, "s", Status.ASSUMED, Origin.DEFAULT, Layer.DEFAULT, "")


def test_content_hash_changes_with_any_change_and_refuses_tampering():
    a = ResolvedParameterSet.from_params([p("a", 1.0), p("b", 2.0)])
    b = ResolvedParameterSet.from_params([p("b", 2.0), p("a", 1.0)])
    c = ResolvedParameterSet.from_params([p("a", 1.0), p("b", 2.0000001)])
    assert a.content_hash == b.content_hash
    assert a.content_hash != c.content_hash
    data = a.to_dict()
    data["params"][0]["value"] = 9.0
    with pytest.raises(ConfigError, match="hash"):
        ResolvedParameterSet.from_dict(data)
    assert ResolvedParameterSet.from_dict(a.to_dict()).content_hash == a.content_hash


def test_layers_resolve_highest_wins_and_baseline_ignores_overrides():
    layers = LayeredParameters(
        defaults=(p("x", 1.0, Layer.DEFAULT, Status.ASSUMED), p("y", 5.0, Layer.DEFAULT, Status.ASSUMED)),
        estimated=(p("x", 2.0),),
    )
    base = layers.resolve()
    assert base.get("x").value == 2.0 and base.get("x").layer == Layer.ESTIMATED
    assert base.get("y").value == 5.0
    override = parse_override("x=3", base)
    assert override.status == Status.USER_OVERRIDE and override.value == 3.0 and isinstance(override.value, float)
    with_ov = layers.with_overrides([override])
    assert with_ov.resolve().get("x").value == 3.0
    assert with_ov.baseline().content_hash == base.content_hash
    diffs = with_ov.resolve().diff(base)
    assert [(d.name, d.kind) for d in diffs] == [("x", "changed")]
    assert with_ov.resolve().content_hash != base.content_hash


def test_override_refuses_unknown_names_and_wrong_types():
    base = ResolvedParameterSet.from_params([p("pace.reference_lap_s", 90.0), p("tbl", (1, 2, 3))])
    with pytest.raises(ConfigError, match="Did you mean: pace.reference_lap_s"):
        parse_override("pace.reference_lap=91", base)
    with pytest.raises(ConfigError, match="expected a number"):
        parse_override("pace.reference_lap_s=fast", base)
    with pytest.raises(ConfigError, match="NAME=VALUE"):
        parse_override("pace.reference_lap_s", base)
    assert parse_override("tbl=[3, 2, 1]", base).value == (3, 2, 1)


def test_parameter_draw_uses_sd_and_only_uncertain_params():
    params = ResolvedParameterSet.from_params([p("a", 10.0, sd=0.5), p("b", 3.0), p("c", 1.0, sd=0.0)])
    assert params.uncertain_names() == ("a",)
    values = params.to_engine_values({"a": 2.0})
    assert values["a"] == pytest.approx(11.0) and values["b"] == 3.0 and values["c"] == 1.0
    with pytest.raises(ConfigError, match="no deviate"):
        params.to_engine_values({})


def test_share_estimated_or_assumed():
    params = ResolvedParameterSet.from_params([
        p("a", 1.0, Layer.DEFAULT, Status.ASSUMED), p("b", 1.0, Layer.DEFAULT, Status.MEASURED),
        p("c", 1.0, Layer.ESTIMATED, Status.ESTIMATED), p("d", 1.0),
    ])
    assert params.share_estimated_or_assumed() == pytest.approx(0.5)
    assert params.status_counts()["synthetic"] == 1


def test_frame_keeps_missing_as_missing():
    frame = ResolvedParameterSet.from_params([p("a", Missing("none yet")), p("b", 2.0, sd=0.1)]).to_frame()
    row = frame.set_index("name")
    assert row.loc["a", "value_json"] == '{"missing":"none yet"}'
    assert row.loc["a", "uncertainty_sd"] is __import__("pandas").NA
    assert row.loc["b", "uncertainty_sd"] == 0.1
