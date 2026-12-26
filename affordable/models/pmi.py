from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
import math
from typing import TypedDict

MIN_CONVENTIONAL_DOWN_PERCENT = 3.0
PMI_THRESHOLD_DOWN_PERCENT = 20.0
SHORT_TERM_MAX_YEARS = 20.0


class PmiDownPaymentTier(StrEnum):
    BELOW_3 = "below_3"
    FROM_3_TO_5 = "3_to_5"
    FROM_5_TO_10 = "5_to_10"
    FROM_10_TO_15 = "10_to_15"
    FROM_15_TO_20 = "15_to_20"


class PmiTermBucket(StrEnum):
    UP_TO_20_YEARS = "up_to_20"
    OVER_20_YEARS = "over_20"


class PmiGuidanceDict(TypedDict):
    down_payment_tier: str
    term_bucket: str
    suggested_rate: float
    range_low: float
    range_high: float
    below_min_down: bool


@dataclass(frozen=True)
class PmiGuidance:
    """Annual conventional PMI benchmark rates for a down-payment tier and term bucket."""

    down_payment_tier: PmiDownPaymentTier
    term_bucket: PmiTermBucket
    suggested_rate: float
    range_low: float
    range_high: float

    @property
    def below_min_down(self) -> bool:
        return self.down_payment_tier is PmiDownPaymentTier.BELOW_3

    def to_dict(self) -> PmiGuidanceDict:
        return {
            "down_payment_tier": self.down_payment_tier.value,
            "term_bucket": self.term_bucket.value,
            "suggested_rate": self.suggested_rate,
            "range_low": self.range_low,
            "range_high": self.range_high,
            "below_min_down": self.below_min_down,
        }


_PMI_RATES: dict[PmiTermBucket, dict[PmiDownPaymentTier, tuple[float, float, float]]] = {
    PmiTermBucket.OVER_20_YEARS: {
        PmiDownPaymentTier.FROM_15_TO_20: (0.19, 0.20, 0.32),
        PmiDownPaymentTier.FROM_10_TO_15: (0.30, 0.41, 0.73),
        PmiDownPaymentTier.FROM_5_TO_10: (0.41, 0.59, 1.08),
        PmiDownPaymentTier.FROM_3_TO_5: (0.55, 0.75, 1.40),
        PmiDownPaymentTier.BELOW_3: (0.55, 0.75, 1.40),
    },
    PmiTermBucket.UP_TO_20_YEARS: {
        PmiDownPaymentTier.FROM_15_TO_20: (0.17, 0.19, 0.27),
        PmiDownPaymentTier.FROM_10_TO_15: (0.22, 0.27, 0.46),
        PmiDownPaymentTier.FROM_5_TO_10: (0.30, 0.42, 0.75),
        PmiDownPaymentTier.FROM_3_TO_5: (0.40, 0.53, 1.01),
        PmiDownPaymentTier.BELOW_3: (0.40, 0.53, 1.01),
    },
}


def _validate_finite_float(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be a finite number")
    return 0.0 if numeric == 0.0 else numeric


def _down_payment_tier(down_payment_percent: float) -> PmiDownPaymentTier:
    if down_payment_percent >= 15.0:
        return PmiDownPaymentTier.FROM_15_TO_20
    if down_payment_percent >= 10.0:
        return PmiDownPaymentTier.FROM_10_TO_15
    if down_payment_percent >= 5.0:
        return PmiDownPaymentTier.FROM_5_TO_10
    if down_payment_percent >= MIN_CONVENTIONAL_DOWN_PERCENT:
        return PmiDownPaymentTier.FROM_3_TO_5
    return PmiDownPaymentTier.BELOW_3


def estimate_pmi_guidance(
    down_payment_percent: float,
    loan_term: float,
) -> PmiGuidance | None:
    """Return conventional PMI rate guidance for <20% down, or None at >=20%."""
    clean_down = _validate_finite_float(down_payment_percent, "down_payment_percent")
    if clean_down < 0.0 or clean_down > 100.0:
        raise ValueError("down_payment_percent must be between 0 and 100")
    clean_term = _validate_finite_float(loan_term, "loan_term")
    if clean_term <= 0.0:
        raise ValueError("loan_term must be greater than zero")
    if clean_down >= PMI_THRESHOLD_DOWN_PERCENT:
        return None
    tier = _down_payment_tier(clean_down)
    term_bucket = (
        PmiTermBucket.UP_TO_20_YEARS
        if clean_term <= SHORT_TERM_MAX_YEARS
        else PmiTermBucket.OVER_20_YEARS
    )
    range_low, suggested_rate, range_high = _PMI_RATES[term_bucket][tier]
    return PmiGuidance(
        down_payment_tier=tier,
        term_bucket=term_bucket,
        suggested_rate=suggested_rate,
        range_low=range_low,
        range_high=range_high,
    )
