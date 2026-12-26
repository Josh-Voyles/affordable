from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
import math
from typing import NotRequired, TypedDict

from models import fha, va

RECOMMENDED_DOWN_PAYMENT_PERCENT = 20
DEFAULT_BUYER_CLOSING_COST_PERCENT = 3.0
_ROUNDING_TIE_ORDER: tuple[str, ...] = (
    "principal_and_interest",
    "property_tax",
    "house_insurance",
    "pmi",
    "fha_mip",
    "hoa",
)
_REMAINDER_PRECISION_DIGITS = 9
_MAX_BOUNDARY_GUARD_STEPS = 16


class RoundedMonthlyBreakdownDict(TypedDict):
    principal_and_interest: int
    property_tax: int
    house_insurance: int
    hoa: int
    pmi: int
    fha_mip: NotRequired[int]
    total: int


class MonthlyBreakdownSharesDict(TypedDict):
    principal_and_interest: int
    property_tax: int
    house_insurance: int
    hoa: int
    pmi: int
    fha_mip: NotRequired[int]


class CalculatorMode(str, Enum):
    AFFORDABILITY = "affordability"
    PAYMENT = "payment"

    def __str__(self) -> str:
        return self.value


class DownPaymentUnit(str, Enum):
    DOLLARS = "dollars"
    PERCENT = "percent"

    def __str__(self) -> str:
        return self.value


class AnnualCostUnit(str, Enum):
    PERCENT = "percent"
    DOLLARS = "dollars"

    def __str__(self) -> str:
        return self.value


class CashToCloseDict(TypedDict):
    down_payment: int
    buyer_closing_cost_percent: float
    buyer_closing_costs: int
    upfront_loan_fee: int
    total: int


@dataclass(frozen=True)
class CashToClose:
    """Whole-dollar upfront cash required at closing."""

    down_payment: int = 0
    buyer_closing_cost_percent: float = 0.0
    buyer_closing_costs: int = 0
    upfront_loan_fee: int = 0

    @property
    def total(self) -> int:
        return self.down_payment + self.buyer_closing_costs + self.upfront_loan_fee

    def to_dict(self) -> CashToCloseDict:
        return {
            "down_payment": self.down_payment,
            "buyer_closing_cost_percent": self.buyer_closing_cost_percent,
            "buyer_closing_costs": self.buyer_closing_costs,
            "upfront_loan_fee": self.upfront_loan_fee,
            "total": self.total,
        }


class LoanType(str, Enum):
    CONVENTIONAL = "conventional"
    VA = "va"
    FHA = "fha"

    def __str__(self) -> str:
        return self.value

    @property
    def allows_pmi(self) -> bool:
        return self is LoanType.CONVENTIONAL


@dataclass(frozen=True)
class LoanAssumptions:
    down_payment: float
    interest_rate: float
    loan_term: float
    hoa_monthly: float = 0.0
    property_tax: float = 0.0
    house_insurance: float = 0.0
    pmi: float = 0.0
    down_payment_unit: DownPaymentUnit = DownPaymentUnit.DOLLARS
    loan_type: LoanType = LoanType.CONVENTIONAL
    va_fee_mode: va.VaFeeMode = va.VaFeeMode.FINANCED
    va_use: va.VaUse = va.VaUse.FIRST
    property_tax_unit: AnnualCostUnit = AnnualCostUnit.PERCENT
    house_insurance_unit: AnnualCostUnit = AnnualCostUnit.PERCENT
    buyer_closing_cost_percent: float = 0.0


@dataclass(frozen=True)
class MonthlyBreakdown:
    """Exact unrounded monthly housing cost components."""

    principal_and_interest: float = 0.0
    property_tax: float = 0.0
    house_insurance: float = 0.0
    hoa: float = 0.0
    pmi: float = 0.0
    fha_mip: float = 0.0

    @property
    def total(self) -> float:
        return math.fsum(
            (
                self.principal_and_interest,
                self.property_tax,
                self.house_insurance,
                self.hoa,
                self.pmi,
                self.fha_mip,
            )
        )


@dataclass(frozen=True)
class RoundedMonthlyBreakdown:
    """Whole-dollar monthly housing cost components."""

    principal_and_interest: int = 0
    property_tax: int = 0
    house_insurance: int = 0
    hoa: int = 0
    pmi: int = 0
    fha_mip: int = 0

    @property
    def total(self) -> int:
        return (
            self.principal_and_interest
            + self.property_tax
            + self.house_insurance
            + self.hoa
            + self.pmi
            + self.fha_mip
        )

    def to_dict(self) -> RoundedMonthlyBreakdownDict:
        breakdown: RoundedMonthlyBreakdownDict = {
            "principal_and_interest": self.principal_and_interest,
            "property_tax": self.property_tax,
            "house_insurance": self.house_insurance,
            "hoa": self.hoa,
            "pmi": self.pmi,
            "total": self.total,
        }
        if self.fha_mip:
            breakdown["fha_mip"] = self.fha_mip
        return breakdown


@dataclass(frozen=True)
class MonthlyBreakdownShares:
    """Whole-percentage monthly housing cost shares summing to 100 when non-zero."""

    principal_and_interest: int = 0
    property_tax: int = 0
    house_insurance: int = 0
    hoa: int = 0
    pmi: int = 0
    fha_mip: int = 0

    def to_dict(self) -> MonthlyBreakdownSharesDict:
        shares: MonthlyBreakdownSharesDict = {
            "principal_and_interest": self.principal_and_interest,
            "property_tax": self.property_tax,
            "house_insurance": self.house_insurance,
            "hoa": self.hoa,
            "pmi": self.pmi,
        }
        if self.fha_mip:
            shares["fha_mip"] = self.fha_mip
        return shares


@dataclass(frozen=True)
class MortgageResult:
    mode: CalculatorMode
    home_price: int
    monthly_payment: int
    total_loan_cost: int
    total_loan_principal: int
    total_loan_interest: int
    monthly_breakdown: RoundedMonthlyBreakdown
    exact_monthly: MonthlyBreakdown
    down_payment_amount: int = 0
    fha: fha.FhaInsurance | None = None
    va: va.FundingFee | None = None


def validate_non_negative(value: float, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite non-negative number")
    try:
        numeric = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite non-negative number") from exc
    if not math.isfinite(numeric) or numeric < 0.0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return 0.0 if numeric == 0.0 else numeric


def _validate_loan_term(loan_term: float) -> float:
    clean_term = validate_non_negative(loan_term, "loan_term")
    if clean_term <= 0.0:
        raise ValueError("loan_term must be greater than zero")
    term_months = clean_term * 12.0
    if not math.isfinite(term_months) or not math.isfinite(1.0 / term_months):
        raise ValueError("loan_term exceeds representable numeric range")
    return clean_term


def _validate_enum_fields(assumptions: LoanAssumptions) -> None:
    checks: tuple[tuple[object, type[Enum], str], ...] = (
        (assumptions.down_payment_unit, DownPaymentUnit, "down_payment_unit"),
        (assumptions.loan_type, LoanType, "loan_type"),
        (assumptions.va_fee_mode, va.VaFeeMode, "va_fee_mode"),
        (assumptions.va_use, va.VaUse, "va_use"),
        (assumptions.property_tax_unit, AnnualCostUnit, "property_tax_unit"),
        (assumptions.house_insurance_unit, AnnualCostUnit, "house_insurance_unit"),
    )
    for value, enum_cls, field_name in checks:
        if not isinstance(value, enum_cls):
            raise ValueError(f"{field_name} must be a {enum_cls.__name__}")


def _validate_buyer_closing_cost_percent(value: float) -> float:
    clean_percent = validate_non_negative(value, "buyer_closing_cost_percent")
    if clean_percent >= 100.0:
        raise ValueError("Buyer Closing Costs percentage must be less than 100.")
    return clean_percent


def _validate_fha_assumptions(
    loan_term: float,
    down_payment: float,
    down_payment_unit: DownPaymentUnit,
) -> None:
    if not 1 <= loan_term * 12 <= 360:
        raise ValueError("FHA loan terms must be between 1 month and 30 years.")
    if down_payment_unit is DownPaymentUnit.PERCENT and down_payment < fha.MIN_DOWN_PERCENT:
        raise ValueError("Enter at least 3.5% down for an FHA loan.")


def normalize_assumptions(assumptions: LoanAssumptions) -> LoanAssumptions:
    _validate_enum_fields(assumptions)
    down_payment = validate_non_negative(assumptions.down_payment, "down_payment")
    if (
        assumptions.down_payment_unit is DownPaymentUnit.PERCENT
        and down_payment > 100.0
    ):
        raise ValueError("Down Payment percentage must be between 0 and 100.")
    interest_rate = validate_non_negative(assumptions.interest_rate, "interest_rate")
    loan_term = _validate_loan_term(assumptions.loan_term)
    if assumptions.loan_type is LoanType.FHA:
        _validate_fha_assumptions(loan_term, down_payment, assumptions.down_payment_unit)
    hoa_monthly = validate_non_negative(assumptions.hoa_monthly, "hoa_monthly")
    property_tax = validate_non_negative(assumptions.property_tax, "property_tax")
    house_insurance = validate_non_negative(
        assumptions.house_insurance, "house_insurance"
    )
    pmi = validate_non_negative(assumptions.pmi, "pmi")
    buyer_closing_cost_percent = _validate_buyer_closing_cost_percent(
        assumptions.buyer_closing_cost_percent
    )
    effective_pmi = pmi if assumptions.loan_type.allows_pmi else 0.0
    return LoanAssumptions(
        down_payment=down_payment,
        interest_rate=interest_rate,
        loan_term=loan_term,
        hoa_monthly=hoa_monthly,
        property_tax=property_tax,
        house_insurance=house_insurance,
        pmi=effective_pmi,
        down_payment_unit=assumptions.down_payment_unit,
        loan_type=assumptions.loan_type,
        va_fee_mode=assumptions.va_fee_mode,
        va_use=assumptions.va_use,
        property_tax_unit=assumptions.property_tax_unit,
        house_insurance_unit=assumptions.house_insurance_unit,
        buyer_closing_cost_percent=buyer_closing_cost_percent,
    )


def loan_fraction(down_payment_percent: float) -> float:
    return (100.0 - down_payment_percent) / 100.0


def loan_amount(home_price: float, clean: LoanAssumptions) -> float:
    """Return the base loan before any financed upfront premium."""
    if clean.loan_type is LoanType.FHA:
        return fha.base_loan_amount(
            home_price,
            clean.down_payment,
            percent=clean.down_payment_unit is DownPaymentUnit.PERCENT,
        )
    if clean.down_payment_unit is DownPaymentUnit.PERCENT:
        return home_price * loan_fraction(clean.down_payment)
    return max(0.0, home_price - clean.down_payment)


def _capital_recovery_factor(monthly_rate: float, term_months: float) -> float:
    if monthly_rate == 0.0:
        return 1.0 / term_months
    denominator = -math.expm1(-term_months * math.log1p(monthly_rate))
    if denominator == 0.0:
        return 1.0 / term_months
    return monthly_rate / denominator


def loan_payment_factor_unchecked(clean: LoanAssumptions) -> float:
    if clean.loan_type is LoanType.FHA:
        raise ValueError(
            "FHA mortgage insurance depends on the home price. Use the monthly breakdown."
        )
    monthly_rate = clean.interest_rate / 1200.0
    term_months = clean.loan_term * 12.0
    return _capital_recovery_factor(monthly_rate, term_months) + clean.pmi / 1200.0


def loan_payment_factor(assumptions: LoanAssumptions) -> float:
    """Return monthly P&I plus PMI rate per dollar of financed principal."""
    return loan_payment_factor_unchecked(normalize_assumptions(assumptions))


def va_fee_for_price(price: float, clean: LoanAssumptions) -> va.FundingFee:
    return va.funding_fee(
        price, clean.down_payment, clean.va_fee_mode, clean.va_use,
        percent=clean.down_payment_unit is DownPaymentUnit.PERCENT,
    )


def _annual_cost_monthly(
    amount: float,
    unit: AnnualCostUnit,
    price: float,
) -> float:
    if unit is AnnualCostUnit.DOLLARS:
        return amount / 12.0
    return price * amount / 1200.0


def fixed_monthly_costs(clean: LoanAssumptions) -> float:
    try:
        total = math.fsum(
            (
                clean.hoa_monthly,
                clean.property_tax / 12.0
                if clean.property_tax_unit is AnnualCostUnit.DOLLARS
                else 0.0,
                clean.house_insurance / 12.0
                if clean.house_insurance_unit is AnnualCostUnit.DOLLARS
                else 0.0,
            )
        )
    except OverflowError as exc:
        raise ValueError("Inputs produce a non-finite monthly payment") from exc
    if not math.isfinite(total):
        raise ValueError("Inputs produce a non-finite monthly payment")
    return total


def non_loan_monthly_rate(clean: LoanAssumptions) -> float:
    tax_rate = (
        0.0
        if clean.property_tax_unit is AnnualCostUnit.DOLLARS
        else clean.property_tax / 1200.0
    )
    ins_rate = (
        0.0
        if clean.house_insurance_unit is AnnualCostUnit.DOLLARS
        else clean.house_insurance / 1200.0
    )
    return tax_rate + ins_rate


def calculate_buyer_closing_costs(
    home_price: float,
    buyer_closing_cost_percent: float,
) -> int:
    """Compute whole-dollar buyer closing costs from purchase price and percent."""
    price = validate_non_negative(home_price, "home_price")
    percent = _validate_buyer_closing_cost_percent(buyer_closing_cost_percent)
    if price == 0.0 or percent == 0.0:
        return 0
    raw = price * percent / 100.0
    if not math.isfinite(raw):
        raise ValueError("Inputs produce non-finite buyer closing costs")
    return round(raw)


def calculate_cash_to_close(
    result: MortgageResult,
    assumptions: LoanAssumptions,
) -> CashToClose:
    """Compute whole-dollar estimated upfront cash needed at closing."""
    percent = _validate_buyer_closing_cost_percent(assumptions.buyer_closing_cost_percent)
    if result.home_price <= 0:
        return CashToClose(buyer_closing_cost_percent=percent)
    closing_costs = calculate_buyer_closing_costs(result.home_price, percent)
    upfront_loan_fee = (
        round(result.va.down_payment_plus_upfront_fee) - result.down_payment_amount
        if result.va and result.va.mode is va.VaFeeMode.UPFRONT
        else 0
    )
    return CashToClose(
        down_payment=result.down_payment_amount,
        buyer_closing_cost_percent=percent,
        buyer_closing_costs=closing_costs,
        upfront_loan_fee=upfront_loan_fee,
    )


def _monthly_costs(
    price: float,
    clean: LoanAssumptions,
) -> tuple[float, fha.FhaInsurance | va.FundingFee | None, MonthlyBreakdown]:
    if price == 0.0:
        return 0.0, None, MonthlyBreakdown()

    upfront: va.FundingFee | fha.FhaInsurance | None = None
    if clean.loan_type is LoanType.VA:
        upfront = va_fee_for_price(price, clean)
    principal = upfront.principal if upfront else loan_amount(price, clean)
    factor = (
        _capital_recovery_factor(clean.interest_rate / 1200.0, clean.loan_term * 12.0)
        if principal else 0.0
    )
    monthly_mip = 0.0
    if clean.loan_type is LoanType.FHA and principal:
        upfront = fha.FhaInsurance(
            price, int(principal), clean.loan_term, clean.interest_rate, factor
        )
        principal = upfront.principal
        monthly_mip = upfront.first_year_monthly_mip

    property_tax = _annual_cost_monthly(
        clean.property_tax, clean.property_tax_unit, price
    )
    house_insurance = _annual_cost_monthly(
        clean.house_insurance, clean.house_insurance_unit, price
    )

    breakdown = MonthlyBreakdown(
        principal_and_interest=principal * factor,
        property_tax=property_tax,
        house_insurance=house_insurance,
        hoa=clean.hoa_monthly,
        pmi=principal * clean.pmi / 1200.0,
        fha_mip=monthly_mip,
    )
    try:
        total = breakdown.total
    except OverflowError as exc:
        raise ValueError("Inputs produce a non-finite monthly payment") from exc
    if not math.isfinite(total):
        raise ValueError("Inputs produce a non-finite monthly payment")
    return principal, upfront, breakdown


def calculate_monthly_breakdown_unchecked(
    price: float,
    clean: LoanAssumptions,
) -> MonthlyBreakdown:
    _, _, breakdown = _monthly_costs(price, clean)
    return breakdown


def calculate_monthly_breakdown(
    home_price: float,
    assumptions: LoanAssumptions,
) -> MonthlyBreakdown:
    price = validate_non_negative(home_price, "home_price")
    clean = normalize_assumptions(assumptions)
    return calculate_monthly_breakdown_unchecked(price, clean)


def _increment_component_floors(
    floors: dict[str, int],
    remainders: dict[str, float],
    fractional: list[str],
    delta: int,
) -> None:
    ranked = sorted(fractional, key=lambda name: -remainders[name])
    for name in ranked[:delta]:
        floors[name] += 1


def _decrement_component_floors(
    floors: dict[str, int],
    remainders: dict[str, float],
    fractional: list[str],
    steps: int,
) -> None:
    ranked = sorted(reversed(fractional), key=lambda name: remainders[name])
    for name in ranked[:steps]:
        if floors[name] > 0:
            floors[name] -= 1


def _hamilton_round_components(
    values: dict[str, float],
    target_total: int,
) -> dict[str, int]:
    floors = {name: math.floor(value) for name, value in values.items()}
    remainders = {
        name: round(value - floors[name], _REMAINDER_PRECISION_DIGITS)
        for name, value in values.items()
    }
    fractional = [name for name in _ROUNDING_TIE_ORDER if remainders[name] > 0.0]
    delta = target_total - sum(floors.values())
    if delta > 0 and fractional:
        _increment_component_floors(floors, remainders, fractional, delta)
    elif delta < 0 and fractional:
        _decrement_component_floors(floors, remainders, fractional, -delta)
    return floors


def round_monthly_breakdown_unchecked(
    breakdown: MonthlyBreakdown,
) -> RoundedMonthlyBreakdown:
    values = {
        "principal_and_interest": breakdown.principal_and_interest,
        "property_tax": breakdown.property_tax,
        "house_insurance": breakdown.house_insurance,
        "hoa": breakdown.hoa,
        "pmi": breakdown.pmi,
        "fha_mip": breakdown.fha_mip,
    }
    floors = _hamilton_round_components(values, round(breakdown.total))
    return RoundedMonthlyBreakdown(
        principal_and_interest=floors["principal_and_interest"],
        property_tax=floors["property_tax"],
        house_insurance=floors["house_insurance"],
        hoa=floors["hoa"],
        pmi=floors["pmi"],
        fha_mip=floors["fha_mip"],
    )


def round_monthly_breakdown(breakdown: MonthlyBreakdown) -> RoundedMonthlyBreakdown:
    """Round monthly components to whole dollars summing to round(breakdown.total)."""
    clean = MonthlyBreakdown(
        principal_and_interest=validate_non_negative(
            breakdown.principal_and_interest, "principal_and_interest"
        ),
        property_tax=validate_non_negative(breakdown.property_tax, "property_tax"),
        house_insurance=validate_non_negative(
            breakdown.house_insurance, "house_insurance"
        ),
        hoa=validate_non_negative(breakdown.hoa, "hoa"),
        pmi=validate_non_negative(breakdown.pmi, "pmi"),
        fha_mip=validate_non_negative(breakdown.fha_mip, "fha_mip"),
    )
    if not math.isfinite(clean.total):
        raise ValueError("breakdown total must be finite")
    return round_monthly_breakdown_unchecked(clean)


def calculate_monthly_breakdown_shares(
    breakdown: RoundedMonthlyBreakdown,
) -> MonthlyBreakdownShares:
    """Compute whole-percentage monthly cost shares summing to 100 when total > 0."""
    total = breakdown.total
    if total <= 0:
        return MonthlyBreakdownShares()

    values = {
        "principal_and_interest": breakdown.principal_and_interest * 100.0 / total,
        "property_tax": breakdown.property_tax * 100.0 / total,
        "house_insurance": breakdown.house_insurance * 100.0 / total,
        "hoa": breakdown.hoa * 100.0 / total,
        "pmi": breakdown.pmi * 100.0 / total,
        "fha_mip": breakdown.fha_mip * 100.0 / total,
    }
    floors = _hamilton_round_components(values, 100)
    return MonthlyBreakdownShares(
        principal_and_interest=floors["principal_and_interest"],
        property_tax=floors["property_tax"],
        house_insurance=floors["house_insurance"],
        hoa=floors["hoa"],
        pmi=floors["pmi"],
        fha_mip=floors["fha_mip"],
    )


def _apportion_positive_delta(
    floors: list[int],
    remainders: list[float],
    delta: int,
) -> None:
    fractional = [idx for idx, rem in enumerate(remainders) if rem > 0.0]
    candidates = fractional if len(fractional) >= delta else list(range(len(floors)))
    ranked = sorted(candidates, key=lambda idx: (-remainders[idx], idx))
    for idx in ranked[:delta]:
        floors[idx] += 1


def _apportion_negative_delta(
    floors: list[int],
    remainders: list[float],
    steps: int,
) -> None:
    fractional = [
        idx
        for idx, (floor_val, rem) in enumerate(zip(floors, remainders))
        if floor_val > 0 and rem > 0.0
    ]
    candidates = (
        fractional
        if len(fractional) >= steps
        else [idx for idx, floor_val in enumerate(floors) if floor_val > 0]
    )
    ranked = sorted(candidates, key=lambda idx: (remainders[idx], -idx))
    for idx in ranked[:steps]:
        floors[idx] -= 1


def apportion_sequence(values: Sequence[float], target_total: int) -> list[int]:
    count = len(values)
    if count == 0:
        return []
    if target_total <= 0:
        return [0] * count

    exact_sum = math.fsum(values)
    if exact_sum <= 0.0:
        return [0] * count

    working = (
        [value * (target_total / exact_sum) for value in values]
        if abs(target_total - exact_sum) > count
        else list(values)
    )
    floors = [math.floor(value) for value in working]
    remainders = [
        round(value - floor_val, _REMAINDER_PRECISION_DIGITS)
        for value, floor_val in zip(working, floors)
    ]
    delta = target_total - sum(floors)
    if delta > 0:
        _apportion_positive_delta(floors, remainders, delta)
    elif delta < 0:
        _apportion_negative_delta(floors, remainders, -delta)
    return floors


def _next_down(candidate: int) -> int:
    if float(candidate - 1) != float(candidate):
        return candidate - 1
    return max(0, math.floor(math.nextafter(float(candidate), 0.0)))


def refine_max_whole_dollar(
    candidate: int,
    fits: Callable[[int], bool],
) -> int:
    current = max(0, candidate)
    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if current == 0 or fits(current):
            break
        current = _next_down(current)

    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if float(current + 1) == float(current) or not fits(current + 1):
            break
        current += 1

    return current


def _max_home_price_percent(
    budget: float,
    net_budget: float,
    non_loan_rate: float,
    clean: LoanAssumptions,
) -> int:
    financed_fraction = loan_fraction(clean.down_payment)
    effective_rate = (
        non_loan_rate
        if financed_fraction == 0.0
        else non_loan_rate + financed_fraction * loan_payment_factor_unchecked(clean)
    )
    if effective_rate == 0.0:
        if financed_fraction == 0.0:
            raise ValueError(
                "Cannot determine a maximum home price with a 100% down payment "
                "when neither property tax nor homeowner's insurance scales with home price."
            )
        raise ValueError("Inputs produce a non-finite home price")
    if net_budget == 0.0:
        return 0

    raw_price = net_budget / effective_rate
    if not math.isfinite(raw_price):
        raise ValueError("Inputs produce a non-finite home price")

    return refine_max_whole_dollar(
        math.floor(raw_price),
        lambda price: calculate_monthly_breakdown_unchecked(price, clean).total
        <= budget,
    )


def _fha_price_fits(
    price: int,
    budget: float,
    assumptions_at: Callable[[int], LoanAssumptions],
) -> bool:
    clean = assumptions_at(price)
    if (
        clean.down_payment_unit is DownPaymentUnit.DOLLARS
        and not fha.has_minimum_down(price, clean.down_payment)
    ):
        return False
    return calculate_monthly_breakdown_unchecked(price, clean).total <= budget


def max_fha_price(budget: float, assumptions_at: Callable[[int], LoanAssumptions]) -> int:
    initial = assumptions_at(0)
    if initial.down_payment == 0:
        raise ValueError(
            "No cash available for the 3.5% FHA down payment. Enter a down payment or add cash."
        )
    if (
        budget <= fixed_monthly_costs(initial)
        and initial.down_payment_unit is DownPaymentUnit.PERCENT
    ):
        return 0

    low, high = 0, fha.MAX_EXACT_PRICE // 100
    while high - low > 1:
        mid = (low + high) // 2
        if _fha_price_fits(mid * 100, budget, assumptions_at):
            low = mid
        else:
            high = mid
    if high == fha.MAX_EXACT_PRICE // 100 and _fha_price_fits(high * 100, budget, assumptions_at):
        raise ValueError("FHA home price exceeds the whole-dollar calculation range.")
    for price in range(high * 100 - 1, low * 100, -1):
        if _fha_price_fits(price, budget, assumptions_at):
            return price
    return low * 100


def max_va_price(budget: float, cost_at: Callable[[int], float]) -> int:
    low, high = 0, va.MAX_EXACT_PRICE
    while high - low > 1:
        mid = (low + high) // 2
        if cost_at(mid) <= budget:
            low = mid
        else:
            high = mid
    if high == va.MAX_EXACT_PRICE and cost_at(high) <= budget:
        raise ValueError("VA home price exceeds the whole-dollar calculation range.")
    return low


def calculate_max_home_price_unchecked(
    budget: float,
    clean: LoanAssumptions,
) -> int:
    if not (clean.down_payment_unit is DownPaymentUnit.PERCENT and clean.down_payment == 100):
        if clean.loan_type is LoanType.FHA:
            return max_fha_price(budget, lambda price: clean)
        if clean.loan_type is LoanType.VA:
            return max_va_price(
                budget, lambda price: calculate_monthly_breakdown_unchecked(price, clean).total
            )
    net_budget = budget - fixed_monthly_costs(clean)
    if net_budget < 0.0:
        return 0

    non_loan_rate = non_loan_monthly_rate(clean)
    if clean.down_payment_unit is DownPaymentUnit.PERCENT:
        return _max_home_price_percent(budget, net_budget, non_loan_rate, clean)

    if net_budget == 0.0:
        return math.floor(clean.down_payment) if non_loan_rate == 0.0 else 0

    loan_rate = loan_payment_factor_unchecked(clean)
    cash_only_threshold = non_loan_rate * clean.down_payment
    if net_budget < cash_only_threshold:
        raw_price = net_budget / non_loan_rate
    else:
        raw_price = clean.down_payment + (net_budget - cash_only_threshold) / (
            non_loan_rate + loan_rate
        )

    if not math.isfinite(raw_price):
        raise ValueError("Inputs produce a non-finite home price")

    return refine_max_whole_dollar(
        math.floor(raw_price),
        lambda price: calculate_monthly_breakdown_unchecked(price, clean).total
        <= budget,
    )


def calculate_max_home_price(
    monthly_budget: float,
    assumptions: LoanAssumptions,
) -> int:
    """Compute the largest whole-dollar home price fitting within monthly_budget."""
    budget = validate_non_negative(monthly_budget, "monthly_budget")
    clean = normalize_assumptions(assumptions)
    return calculate_max_home_price_unchecked(budget, clean)


def build_mortgage_result(
    mode: CalculatorMode,
    home_price: float,
    clean: LoanAssumptions,
) -> MortgageResult:
    if home_price == 0.0:
        return MortgageResult(
            mode=mode,
            home_price=0,
            monthly_payment=0,
            total_loan_cost=0,
            total_loan_principal=0,
            total_loan_interest=0,
            monthly_breakdown=RoundedMonthlyBreakdown(),
            exact_monthly=MonthlyBreakdown(),
            down_payment_amount=0,
        )

    principal, upfront, exact_monthly = _monthly_costs(home_price, clean)
    monthly_breakdown = round_monthly_breakdown_unchecked(exact_monthly)
    home_price_int = round(home_price)
    total_loan_principal = round(principal)
    down_payment_amount = home_price_int - (
        round(upfront.base_loan) if upfront else total_loan_principal
    )

    if clean.interest_rate == 0.0:
        total_loan_cost = total_loan_principal
    else:
        raw_loan_cost = exact_monthly.principal_and_interest * (clean.loan_term * 12.0)
        if not math.isfinite(raw_loan_cost):
            raise ValueError("Inputs produce a non-finite total loan cost")
        total_loan_cost = max(total_loan_principal, round(raw_loan_cost))

    total_loan_interest = total_loan_cost - total_loan_principal
    return MortgageResult(
        mode=mode,
        home_price=home_price_int,
        monthly_payment=monthly_breakdown.total,
        total_loan_cost=total_loan_cost,
        total_loan_principal=total_loan_principal,
        total_loan_interest=total_loan_interest,
        monthly_breakdown=monthly_breakdown,
        exact_monthly=exact_monthly,
        down_payment_amount=down_payment_amount,
        fha=upfront if isinstance(upfront, fha.FhaInsurance) else None,
        va=upfront if isinstance(upfront, va.FundingFee) and principal else None,
    )


def calculate_monthly_payment(
    home_price: float,
    assumptions: LoanAssumptions,
) -> MortgageResult:
    price = validate_non_negative(home_price, "home_price")
    clean = normalize_assumptions(assumptions)
    return build_mortgage_result(CalculatorMode.PAYMENT, price, clean)


def calculate_affordability(
    monthly_budget: float,
    assumptions: LoanAssumptions,
) -> MortgageResult:
    budget = validate_non_negative(monthly_budget, "monthly_budget")
    clean = normalize_assumptions(assumptions)
    max_price = calculate_max_home_price_unchecked(budget, clean)
    return build_mortgage_result(CalculatorMode.AFFORDABILITY, max_price, clean)


def compact_percent(value: float) -> int | float:
    return int(value) if value.is_integer() else value


def _round_dollar_down_payment_to_whole_percent(
    down_payment_dollars: float,
    home_price: int,
) -> int:
    if down_payment_dollars >= home_price:
        return 100
    return min(100, round(down_payment_dollars / home_price * 100))


def calculate_down_payment_percent(
    assumptions: LoanAssumptions,
    home_price: int,
) -> int | float | None:
    if home_price <= 0:
        return None
    if assumptions.down_payment_unit is DownPaymentUnit.PERCENT:
        return compact_percent(assumptions.down_payment)
    if assumptions.loan_type is LoanType.VA:
        return compact_percent(
            math.floor(min(assumptions.down_payment, home_price) * 10_000 / home_price) / 100
        )
    if assumptions.loan_type is LoanType.FHA:
        return compact_percent(min(100.0, round(assumptions.down_payment / home_price * 100, 2)))
    return _round_dollar_down_payment_to_whole_percent(
        assumptions.down_payment, home_price
    )


def is_pmi_warning_applicable(
    loan_type: LoanType,
    down_payment_percent: int | float | None,
    pmi: float,
    result: MortgageResult,
) -> bool:
    """Return True when a conventional financed loan has <20% down and 0% PMI."""
    return (
        loan_type.allows_pmi
        and result.home_price > 0
        and result.total_loan_principal > 0
        and down_payment_percent is not None
        and down_payment_percent < RECOMMENDED_DOWN_PAYMENT_PERCENT
        and pmi <= 0.0
    )
