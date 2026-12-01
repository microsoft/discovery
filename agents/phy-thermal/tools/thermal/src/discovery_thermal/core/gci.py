"""Grid convergence: Richardson extrapolation and the Grid Convergence Index.

Procedure of Celik et al. (2008), "Procedure for Estimation and Reporting of
Uncertainty Due to Discretization in CFD Applications", J. Fluids Eng. 130(7).
Grids are ordered fine (1) -> coarse (3) by representative cell size h.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from sys import float_info

_ORDER_CAP = 1024.0
_ORDER_ITERATIONS = 200
_ORDER_TOLERANCE = 1e-13


@dataclass
class GCIResult:
    status: str  # "monotonic", "oscillatory", "divergent", "converged", "invalid"
    order: float | None
    extrapolated: float | None
    rel_error_fine: float | None
    gci_fine_pct: float | None
    gci_coarse_pct: float | None
    asymptotic_ratio: float | None
    convergence_ratio: float | None
    r21: float
    r32: float
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def _log_ratio(numerator: float, denominator: float) -> float:
    ratio = numerator / denominator
    if 0.5 <= ratio <= 2.0:
        return math.log1p((numerator - denominator) / denominator)
    if math.isfinite(ratio) and ratio >= float_info.min:
        return math.log(ratio)
    return math.log(numerator) - math.log(denominator)


def _log_expm1(x: float) -> float:
    """Log of the positive exponential difference, without forming a large exponential."""
    return x + math.log(-math.expm1(-x))


def _log_scaled_expm1(x: float) -> float:
    """Log of the negative exponential difference divided by its argument."""
    if x < 1e-3:
        # Retain the small correction rather than rounding the quotient to one.
        return -x / 2 + x * x * (1 / 24 - x * x / 2880)
    return math.log(-math.expm1(-x) / x)


def _positive_order(target: float, a: float, b: float) -> float | None:
    """Bisect the strictly increasing log-ratio increment above its zero-order limit."""
    def increment(p: float) -> float:
        return math.fsum((p * b, _log_scaled_expm1(p * b),
                          -_log_scaled_expm1(p * a)))

    low, high = 0.0, 1.0
    while high < _ORDER_CAP and increment(high) < target:
        high = min(2 * high, _ORDER_CAP)
    if increment(high) < target:
        return None
    for _ in range(_ORDER_ITERATIONS):
        p = low + (high - low) / 2
        value = increment(p)
        if value < target:
            low = p
        else:
            high = p
        if (high - low <= _ORDER_TOLERANCE * p
                and abs(value - target) <= _ORDER_TOLERANCE * target):
            return p
    return None


def _positive_exp(log_value: float) -> float | None:
    """Unknown, not zero uncertainty, when a positive result is unrepresentable."""
    try:
        value = math.exp(log_value)
    except OverflowError:
        return None
    return value if math.isfinite(value) and value > 0 else None


def gci(h: list[float], phi: list[float], safety_factor: float = 1.25) -> GCIResult:
    """Three-grid GCI, sorted fine to coarse; units must be checked by the caller.

    Inputs are finite built-in real scalars, with positive sizes and safety factor.
    Repeated responses do not identify an order or prove zero discretization error.
    """
    if len(h) != 3 or len(phi) != 3:
        raise ValueError("GCI needs exactly three grids")
    raw = (*h, *phi, safety_factor)
    if any(type(x) not in (int, float) for x in raw):
        raise ValueError("GCI requires real numbers without units, not booleans or coercible types")
    try:
        values = tuple(float(x) for x in raw)
    except OverflowError as exc:
        raise ValueError("GCI inputs must be finite floating-point values") from exc
    h, phi, safety_factor = values[:3], values[3:6], values[6]
    if any(not math.isfinite(x) for x in values) or min(h) <= 0 or safety_factor <= 0:
        raise ValueError("cell sizes and safety_factor must be finite and positive; values finite")
    (h1, f1), (h2, f2), (h3, f3) = sorted(zip(h, phi, strict=True))
    r21, r32 = h2 / h1, h3 / h2
    base = dict(r21=r21, r32=r32)

    def unavailable(status: str, note: str, ratio: float | None = None) -> GCIResult:
        return GCIResult(status, None, None, None, None, None, None, ratio, note=note, **base)

    if not all(math.isfinite(r) for r in (r21, r32)):
        return unavailable("invalid", "refinement ratios are not representable as finite values")
    if min(r21, r32) < 1.1:
        return unavailable("invalid", "refinement ratio below 1.1 (Celik recommends > 1.3)")
    e21, e32 = f2 - f1, f3 - f2
    if not all(math.isfinite(e) for e in (e21, e32)):
        return unavailable("invalid", "response differences overflow; order and GCI unknown")
    if e21 == 0:
        pair = "all grids" if e32 == 0 else "fine pair"
        return unavailable("invalid", f"identical on {pair}; exact/repeated differences make order "
                           "unidentifiable and GCI unknown", 0.0 if e32 else None)
    if e32 == 0:
        return unavailable("divergent", "coarse pair identical but fine pair differs; "
                           "no positive order fits the differences", math.inf)
    ratio = e21 / e32
    if (e21 > 0) != (e32 > 0):
        return unavailable("oscillatory", "oscillatory convergence: Richardson extrapolation "
                           "is not applicable", ratio)

    a, b = _log_ratio(h2, h1), _log_ratio(h3, h2)
    log_observed = _log_ratio(abs(e32), abs(e21))
    log_limit = _log_ratio(b, a)
    if log_observed <= log_limit:
        return unavailable("divergent", "no positive apparent order: observed difference ratio "
                           "is at or below the zero-order limit", ratio)
    # The exact unequal-ratio equation has one positive root above this limit.
    p = _positive_order(log_observed - log_limit, a, b)
    if p is None:
        return unavailable("invalid", f"no converged positive order in bounded search "
                           f"(0, {_ORDER_CAP:g}]; GCI unknown", ratio)

    x21, x32 = p * a, p * b
    log_d21, log_d32 = _log_expm1(x21), _log_expm1(x32)
    log_e21, log_e32 = math.log(abs(e21)), math.log(abs(e32))
    # Subtract the correction, not two response-sized products.  Log scaling
    # handles powers too large to form even when the correction is finite.
    correction = (e21 / math.expm1(x21) if x21 < 700 else
                  math.copysign(math.exp(log_e21 - log_d21), e21))
    ext = f1 - correction
    if not math.isfinite(ext):
        return unavailable("invalid", "extrapolated response is not finite; GCI unknown", ratio)
    if f1 == 0:
        return GCIResult("monotonic", p, ext, None, None, None, None, ratio,
                         note="fine value is zero; relative GCI undefined", **base)

    notes = []
    ea21 = abs(e21 / f1)
    if not math.isfinite(ea21) or ea21 == 0:
        ea21 = None
        notes.append("relative fine-grid change is not representable")
    log_scale = math.log(100.0) + math.log(safety_factor)
    log_g21 = math.fsum((log_scale, log_e21, -log_d21, -math.log(abs(f1))))
    g21 = _positive_exp(log_g21)
    if g21 is None:
        notes.append("relative fine GCI is not representable; uncertainty unknown")
    g32, asym = None, None
    if f2 == 0:
        notes.append("middle value is zero; coarse relative GCI undefined")
    else:
        log_g32 = math.fsum((log_scale, log_e32, -log_d32, -math.log(abs(f2))))
        g32 = _positive_exp(log_g32)
        asym = _positive_exp(math.fsum((log_g32, -log_g21, -x21)))
        if g32 is None or asym is None:
            notes.append("coarse GCI or asymptotic ratio is not representable")
    return GCIResult("monotonic", p, ext, ea21, g21, g32, asym, ratio,
                     note="; ".join(notes), **base)
