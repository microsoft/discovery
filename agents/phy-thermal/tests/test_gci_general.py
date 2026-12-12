"""Scalar GCI regression controls only: no solver, files, or physical validation."""

from __future__ import annotations

import math
from dataclasses import fields
from decimal import Decimal
from itertools import permutations

import discovery_thermal.core.gci as gci_module
import pytest
from discovery_thermal.core.gci import GCIResult, gci


@pytest.mark.parametrize("h,order", [
    ([0.1, 0.4, 0.6], 1.0),
    ([0.1, 0.2, 1.0], 2.0),
    ([0.1, 0.2, 0.4], 2.0),
])
@pytest.mark.parametrize("offset,coefficient", [
    (100.0, 1.0), (-100.0, 1.0), (100.0, -1.0), (-100.0, -1.0),
])
def test_manufactured_power_series_all_paired_permutations(h, order, offset, coefficient):
    phi = [offset + coefficient * size**order for size in h]
    expected_fine = 125 * abs(coefficient * h[0]**order / phi[0])
    expected_coarse = 125 * abs(coefficient * h[1]**order / phi[1])
    for indices in permutations(range(3)):
        sizes = [h[i] for i in indices]
        responses = [phi[i] for i in indices]
        before = (sizes[:], responses[:])
        result = gci(sizes, responses)
        assert (sizes, responses) == before
        assert result.status == "monotonic"
        assert result.order == pytest.approx(order, rel=2e-10)
        assert result.extrapolated == pytest.approx(offset, rel=0, abs=2e-10)
        assert result.rel_error_fine == pytest.approx(abs((phi[1] - phi[0]) / phi[0]))
        assert result.gci_fine_pct == pytest.approx(expected_fine, rel=2e-10)
        assert result.gci_coarse_pct == pytest.approx(expected_coarse, rel=2e-10)
        assert result.gci_fine_pct > 0 and result.gci_coarse_pct > 0
        assert result.asymptotic_ratio == pytest.approx(abs(phi[0] / phi[1]), rel=2e-10)
        assert result.convergence_ratio == pytest.approx((phi[1] - phi[0]) / (phi[2] - phi[1]))
        assert result.r21 == h[1] / h[0] and result.r32 == h[2] / h[1]
        fitted = [size**result.order for size in h]
        assert ((fitted[2] - fitted[1]) / (fitted[1] - fitted[0])) == pytest.approx(
            (phi[2] - phi[1]) / (phi[1] - phi[0]), rel=2e-11)


def test_result_schema_is_unchanged():
    expected = (
        "status", "order", "extrapolated", "rel_error_fine", "gci_fine_pct",
        "gci_coarse_pct", "asymptotic_ratio", "convergence_ratio", "r21", "r32", "note",
    )
    result = gci([1, 2, 4], [101, 104, 116])
    assert tuple(field.name for field in fields(GCIResult)) == expected
    assert tuple(result.as_dict()) == expected
    assert result.as_dict() == {name: getattr(result, name) for name in expected}


@pytest.mark.parametrize("safety_factor", [0.5, 1, 2.5, 10.0])
def test_positive_safety_factor_scales_only_uncertainty(safety_factor):
    baseline = gci([0.1, 0.2, 1.0], [100.01, 100.04, 101.0], 1.0)
    result = gci([0.1, 0.2, 1.0], [100.01, 100.04, 101.0], safety_factor)
    assert result.order == baseline.order and result.extrapolated == baseline.extrapolated
    assert result.rel_error_fine == baseline.rel_error_fine
    assert result.gci_fine_pct == pytest.approx(safety_factor * baseline.gci_fine_pct)
    assert result.gci_coarse_pct == pytest.approx(safety_factor * baseline.gci_coarse_pct)
    assert result.asymptotic_ratio == pytest.approx(baseline.asymptotic_ratio)


@pytest.mark.parametrize("scale", [1e-200, 1e-3, 1e3, 1e200])
def test_common_grid_size_rescaling_does_not_change_the_dimensionless_result(scale):
    result = gci([scale * h for h in (0.1, 0.2, 1.0)], [100.01, 100.04, 101.0])
    assert result.status == "monotonic" and result.order == pytest.approx(2, rel=2e-10)
    assert result.extrapolated == pytest.approx(100.0)
    assert result.gci_fine_pct == pytest.approx(1.25 / 100.01, rel=2e-10)


@pytest.mark.parametrize("h,phi", [
    ([1, 2, 4], [1, 2, 3]),  # Zero-order boundary.
    ([1, 2, 4], [1, 3, 4]),
    ([1, 4, 8], [1, 3, 4]),  # Unequal-ratio zero-order boundary.
    ([1, 2, 16], [10, 11, 13]),  # Increasing coarse changes still give no positive order.
    ([1, 2, 4], [1.0, 0.5, 0.25]),
])
def test_no_positive_order_is_divergent_without_uncertainty(h, phi):
    result = gci(h, phi)
    assert result.status == "divergent" and "no positive" in result.note
    assert result.order is None and result.extrapolated is None
    assert result.gci_fine_pct is None and result.gci_coarse_pct is None


@pytest.mark.parametrize("phi", [
    [100.0, 101.0, 100.5], [100.0, 99.0, 100.5],
    [1e-300, 2e-300, -1e300], [-1e300, 0.0, -1e-300],
])
def test_opposite_difference_signs_are_oscillatory_even_if_ratio_underflows(phi):
    result = gci([1, 2, 4], phi)
    assert result.status == "oscillatory"
    assert result.order is None and result.gci_fine_pct is None


@pytest.mark.parametrize("phi", [
    [100.0, 100.0, 100.0], [0.0, 0.0, 0.0],
    [100.0, 100.0, 101.0], [-100.0, -100.0, -101.0],
    [1e16 + x for x in (0.01, 0.04, 0.16)],  # Input rounding erased all differences.
    [2.0**52 + x for x in (0.125, 0.25, 4.0)],
])
def test_repeated_fine_responses_do_not_prove_mesh_independence(phi):
    result = gci([1, 2, 4], phi)
    assert result.status == "invalid"
    assert "unidentifiable" in result.note and "GCI unknown" in result.note
    assert result.order is None and result.extrapolated is None
    assert result.rel_error_fine is None
    assert result.gci_fine_pct is None and result.gci_coarse_pct is None


def test_identical_coarse_pair_remains_divergent_not_a_zero_uncertainty_estimate():
    result = gci([1, 2, 4], [100, 101, 101])
    assert result.status == "divergent" and "coarse pair identical" in result.note
    assert result.order is None and result.gci_fine_pct is None


def test_zero_fine_response_leaves_relative_uncertainty_unknown():
    result = gci([1, 2, 4], [0, 3, 15])
    assert result.status == "monotonic" and result.order == pytest.approx(2)
    assert result.extrapolated == pytest.approx(-1)
    assert result.rel_error_fine is None and result.gci_fine_pct is None
    assert "fine value is zero" in result.note


def test_zero_middle_response_does_not_invent_coarse_relative_uncertainty():
    result = gci([1, 2, 4], [-3, 0, 12])
    assert result.order == pytest.approx(2) and result.extrapolated == pytest.approx(-4)
    assert result.gci_fine_pct == pytest.approx(125 / 3)
    assert result.gci_coarse_pct is None and result.asymptotic_ratio is None
    assert "middle value is zero" in result.note


def test_just_positive_order_is_not_rounded_to_the_zero_order_limit():
    coarse = math.nextafter(1.0, math.inf)
    result = gci([1, 2, 4], [-1.0, 0.0, coarse])
    expected_order = math.log1p(coarse - 1.0) / math.log(2)
    assert result.status == "monotonic"
    assert result.order == pytest.approx(expected_order, rel=2e-12, abs=0)
    assert result.gci_fine_pct is not None and result.gci_fine_pct > 0


@pytest.mark.parametrize("order", [0.125, 0.7, 3.5, 128.0, 512.0, 1000.0])
def test_fractional_and_high_orders_with_unequal_ratios(order):
    h = [1.0, 1.2, 1.5]
    result = gci(h, [100 + size**order for size in h])
    assert result.status == "monotonic"
    assert result.order == pytest.approx(order, rel=2e-10)
    assert result.extrapolated == pytest.approx(100.0, rel=0, abs=2e-9)
    assert result.gci_fine_pct == pytest.approx(125 / 101, rel=2e-9)


def test_root_beyond_bounded_search_is_unknown_not_a_guessed_order():
    h = [1.0, 1.125, 1.265625]
    result = gci(h, [size**1025 for size in h])
    assert result.status == "invalid"
    assert "bounded search" in result.note and "1024" in result.note
    assert result.order is None and result.gci_fine_pct is None


def test_root_at_the_search_cap_is_allowed_when_converged():
    h = [1.0, 1.125, 1.265625]
    result = gci(h, [size**1024 for size in h])
    assert result.status == "monotonic"
    assert result.order == pytest.approx(1024, rel=2e-12)
    assert result.gci_fine_pct == pytest.approx(125, rel=2e-10)


def test_iteration_exhaustion_never_returns_the_last_iterate(monkeypatch):
    monkeypatch.setattr(gci_module, "_ORDER_ITERATIONS", 0)
    result = gci([0.1, 0.2, 1.0], [100.01, 100.04, 101.0])
    assert result.status == "invalid" and "no converged positive order" in result.note
    assert result.order is None and result.gci_fine_pct is None


def test_large_offset_subtracted_floats_use_a_finite_correction():
    offset = 1e308
    coefficient = math.ulp(offset)
    phi = [offset + coefficient * i for i in (1, 4, 16)]
    result = gci([1, 2, 4], phi)
    assert result.status == "monotonic" and result.order == pytest.approx(2, rel=2e-12)
    assert result.extrapolated == offset
    assert result.gci_fine_pct == pytest.approx(125 * coefficient / phi[0], rel=2e-11)
    assert result.gci_fine_pct > 0


def test_nonzero_subnormal_differences_are_not_treated_as_identical():
    tiny = math.ulp(0.0)
    result = gci([1, 2, 4], [tiny, 4 * tiny, 16 * tiny])
    assert result.status == "monotonic" and result.order == pytest.approx(2)
    assert result.extrapolated == 0
    assert result.gci_fine_pct == pytest.approx(125, rel=2e-11)


def test_refinement_power_can_overflow_while_relative_gci_is_representable():
    result = gci([1e-200, 1.0, 2.0], [1e-200, 1.0, 4.0])
    assert result.status == "monotonic" and result.order == pytest.approx(2, rel=2e-12)
    assert result.extrapolated == 1e-200
    assert result.gci_fine_pct == pytest.approx(125e-200, rel=2e-9, abs=0)
    assert result.gci_coarse_pct == pytest.approx(125, rel=2e-11)


def test_observed_ratio_can_overflow_without_losing_a_finite_order():
    result = gci([1e-100, 1e-50, 1e150], [1e-200, 1e-100, 1e300])
    assert result.status == "monotonic" and result.order == pytest.approx(2, rel=2e-12)
    assert result.extrapolated == pytest.approx(0, abs=2e-210)
    assert result.gci_fine_pct == pytest.approx(125, rel=2e-10)
    assert result.gci_coarse_pct == pytest.approx(125, rel=2e-10)


def test_unrepresentably_small_relative_gci_is_unknown_not_zero():
    tiny = math.ulp(0.0)
    result = gci([1e-200, 1.0, 2.0], [1.0, 2.0, 5.0], tiny)
    assert result.status == "monotonic" and result.order == pytest.approx(2)
    assert result.gci_fine_pct is None
    assert "uncertainty unknown" in result.note


def test_unrepresentably_large_relative_gci_is_unknown_not_zero():
    result = gci([1, 2, 4], [math.ulp(0.0), 1.0, 5.0])
    assert result.status == "monotonic" and result.order == pytest.approx(2)
    assert result.rel_error_fine is None and result.gci_fine_pct is None
    assert "uncertainty unknown" in result.note


@pytest.mark.parametrize("h", [[1, 1, 2], [1, 1.05, 2], [1, 2, 2.1]])
def test_insufficient_refinement_ratio_is_invalid(h):
    result = gci(h, [101, 104, 116])
    assert result.status == "invalid" and "below 1.1" in result.note
    assert result.order is None and result.gci_fine_pct is None


def test_existing_inclusive_refinement_ratio_floor_is_preserved():
    result = gci([1.0, 1.1, 2.2], [101.0, 101.21, 104.84])
    assert result.status == "monotonic" and result.order == pytest.approx(2)


def test_unrepresentable_mesh_ratios_are_explicitly_invalid():
    result = gci([math.ulp(0.0), 1.0, 2.0], [101, 104, 116])
    assert result.status == "invalid" and "refinement ratios" in result.note
    assert result.order is None


def test_overflowed_response_subtractions_are_explicitly_invalid():
    result = gci([1, 2, 4], [-1e308, 1e308, 1.1e308])
    assert result.status == "invalid" and "differences overflow" in result.note
    assert result.order is None and result.gci_fine_pct is None


def test_unrepresentable_extrapolation_is_explicitly_invalid():
    result = gci([1, 2, 4], [1e308, 5e307, -6.25e306])
    assert result.status == "invalid" and "extrapolated response" in result.note
    assert result.order is None and result.gci_fine_pct is None


@pytest.mark.parametrize("h,phi", [([], []), ([1, 2], [1, 2, 3]), ([1, 2, 3], [1, 2]),
                                    ([1, 2, 3, 4], [1, 2, 3, 4])])
def test_exactly_three_grids_are_required(h, phi):
    with pytest.raises(ValueError, match="exactly three"):
        gci(h, phi)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("argument", ["h", "phi"])
def test_nonfinite_grid_inputs_are_refused(argument, index, bad):
    inputs = {"h": [1, 2, 4], "phi": [101, 104, 116]}
    inputs[argument][index] = bad
    with pytest.raises(ValueError, match="finite"):
        gci(**inputs)


@pytest.mark.parametrize("bad", [0, -1, -0.0])
@pytest.mark.parametrize("index", range(3))
def test_grid_sizes_must_be_strictly_positive(index, bad):
    h = [1, 2, 4]
    h[index] = bad
    with pytest.raises(ValueError, match="positive"):
        gci(h, [101, 104, 116])


@pytest.mark.parametrize("bad", [0, -1.0, -0.0, math.nan, math.inf, -math.inf, 10**400])
def test_safety_factor_must_be_finite_and_positive(bad):
    with pytest.raises(ValueError, match="finite|positive"):
        gci([1, 2, 4], [101, 104, 116], bad)


class _UnitValue:
    unit = "m"

    def __float__(self):
        pytest.fail("GCI must not coerce unit-bearing values")


@pytest.mark.parametrize("bad", [
    True, False, "1.25", "1 m", None, 1 + 0j, Decimal("1.25"),
    {"value": 1.25, "unit": "m"}, _UnitValue(),
])
@pytest.mark.parametrize("argument", ["h", "phi", "safety_factor"])
def test_boolean_string_unit_and_coercible_types_are_refused(argument, bad):
    inputs = {"h": [1, 2, 4], "phi": [101, 104, 116], "safety_factor": 1.25}
    if argument == "safety_factor":
        inputs[argument] = bad
    else:
        inputs[argument][0] = bad
    with pytest.raises(ValueError, match="real numbers without units"):
        gci(**inputs)


@pytest.mark.parametrize("argument", ["h", "phi"])
def test_unrepresentable_integer_inputs_are_refused(argument):
    inputs = {"h": [1, 2, 4], "phi": [101, 104, 116]}
    inputs[argument][0] = 10**400
    with pytest.raises(ValueError, match="finite"):
        gci(**inputs)