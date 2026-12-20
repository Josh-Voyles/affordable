"""Core mortgage types, validation, rounding, pricing, and affordability solvers."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
import math
from typing import TypedDict

RECOMMENDED_DOWN_PAYMENT_PERCENT = 20
_ROUNDING_TIE_ORDER: tuple[str, ...] = (
    "principal_and_interest",
    "property_tax",
    "house_insurance",
    "pmi",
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
    total: int


class MonthlyBreakdownSharesDict(TypedDict):
    principal_and_interest: int
    property_tax: int
    house_insurance: int
    hoa: int
    pmi: int


class CalculatorMode(str, Enum):
    """Supported mortgage calculation directions."""

    AFFORDABILITY = "affordability"
    PAYMENT = "payment"

    def __str__(self) -> str:
        return self.value


class DownPaymentUnit(str, Enum):
    """Supported units for expressing a down payment."""

    DOLLARS = "dollars"
    PERCENT = "percent"

    def __str__(self) -> str:
        return self.value


class LoanType(str, Enum):
    """Supported mortgage loan programs."""

    CONVENTIONAL = "conventional"
    VA = "va"

    def __str__(self) -> str:
        return self.value

    @property
    def allows_pmi(self) -> bool:
        return self is LoanType.CONVENTIONAL


@dataclass(frozen=True)
class LoanAssumptions:
    """Shared loan and carrying-cost assumptions for mortgage calculations."""

    down_payment: float
    interest_rate: float
    loan_term: float
    hoa_monthly: float = 0.0
    property_tax: float = 0.0
    house_insurance: float = 0.0
    pmi: float = 0.0
    down_payment_unit: DownPaymentUnit = DownPaymentUnit.DOLLARS
    loan_type: LoanType = LoanType.CONVENTIONAL


@dataclass(frozen=True)
class MonthlyBreakdown:
    """Exact unrounded monthly housing cost components."""

    principal_and_interest: float = 0.0
    property_tax: float = 0.0
    house_insurance: float = 0.0
    hoa: float = 0.0
    pmi: float = 0.0

    @property
    def total(self) -> float:
        return math.fsum(
            (
                self.principal_and_interest,
                self.property_tax,
                self.house_insurance,
                self.hoa,
                self.pmi,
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

    @property
    def total(self) -> int:
        return (
            self.principal_and_interest
            + self.property_tax
            + self.house_insurance
            + self.hoa
            + self.pmi
        )

    def to_dict(self) -> RoundedMonthlyBreakdownDict:
        return {
            "principal_and_interest": self.principal_and_interest,
            "property_tax": self.property_tax,
            "house_insurance": self.house_insurance,
            "hoa": self.hoa,
            "pmi": self.pmi,
            "total": self.total,
        }


@dataclass(frozen=True)
class MonthlyBreakdownShares:
    """Whole-percentage monthly housing cost shares summing to 100 when non-zero."""

    principal_and_interest: int = 0
    property_tax: int = 0
    house_insurance: int = 0
    hoa: int = 0
    pmi: int = 0

    def to_dict(self) -> MonthlyBreakdownSharesDict:
        return {
            "principal_and_interest": self.principal_and_interest,
            "property_tax": self.property_tax,
            "house_insurance": self.house_insurance,
            "hoa": self.hoa,
            "pmi": self.pmi,
        }


@dataclass(frozen=True)
class MortgageResult:
    """Full mortgage calculation result for either affordability or payment mode."""

    mode: CalculatorMode
    home_price: int
    monthly_payment: int
    total_loan_cost: int
    total_loan_principal: int
    total_loan_interest: int
    monthly_breakdown: RoundedMonthlyBreakdown
    exact_monthly: MonthlyBreakdown
    down_payment_amount: int = 0


def validate_non_negative(value: float, name: str) -> float:
    """Validate that value is a finite, non-negative non-boolean number."""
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


def validate_assumptions(assumptions: LoanAssumptions) -> LoanAssumptions:
    """Validate LoanAssumptions and normalize PMI to 0 for non-PMI loan types."""
    if not isinstance(assumptions.down_payment_unit, DownPaymentUnit):
        raise ValueError("down_payment_unit must be a DownPaymentUnit")
    if not isinstance(assumptions.loan_type, LoanType):
        raise ValueError("loan_type must be a LoanType")
    down_payment = validate_non_negative(assumptions.down_payment, "down_payment")
    if (
        assumptions.down_payment_unit is DownPaymentUnit.PERCENT
        and down_payment > 100.0
    ):
        raise ValueError("Down Payment percentage must be between 0 and 100.")
    interest_rate = validate_non_negative(assumptions.interest_rate, "interest_rate")
    loan_term = _validate_loan_term(assumptions.loan_term)
    hoa_monthly = validate_non_negative(assumptions.hoa_monthly, "hoa_monthly")
    property_tax = validate_non_negative(assumptions.property_tax, "property_tax")
    house_insurance = validate_non_negative(
        assumptions.house_insurance, "house_insurance"
    )
    pmi = validate_non_negative(assumptions.pmi, "pmi")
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
    )


def loan_fraction(down_payment_percent: float) -> float:
    """Return the financed fraction of a home price for a down payment percentage."""
    return (100.0 - down_payment_percent) / 100.0


def loan_amount(home_price: float, clean: LoanAssumptions) -> float:
    """Return financed principal for validated assumptions and home price."""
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
    """Return monthly P&I plus PMI rate per dollar of principal for validated inputs."""
    monthly_rate = clean.interest_rate / 1200.0
    term_months = clean.loan_term * 12.0
    return _capital_recovery_factor(monthly_rate, term_months) + clean.pmi / 1200.0


def loan_payment_factor(assumptions: LoanAssumptions) -> float:
    """Return monthly P&I plus PMI rate per dollar of financed principal."""
    return loan_payment_factor_unchecked(validate_assumptions(assumptions))


def calculate_monthly_breakdown_unchecked(
    price: float,
    clean: LoanAssumptions,
) -> MonthlyBreakdown:
    """Compute unrounded monthly housing cost components for already-validated inputs."""
    if price == 0.0:
        return MonthlyBreakdown()

    principal = loan_amount(price, clean)
    monthly_rate = clean.interest_rate / 1200.0
    term_months = clean.loan_term * 12.0

    if principal == 0.0:
        principal_and_interest = 0.0
        pmi = 0.0
    else:
        principal_and_interest = principal * _capital_recovery_factor(
            monthly_rate, term_months
        )
        pmi = principal * clean.pmi / 1200.0

    property_tax = price * clean.property_tax / 1200.0
    house_insurance = price * clean.house_insurance / 1200.0

    breakdown = MonthlyBreakdown(
        principal_and_interest=principal_and_interest,
        property_tax=property_tax,
        house_insurance=house_insurance,
        hoa=clean.hoa_monthly,
        pmi=pmi,
    )
    if not math.isfinite(breakdown.total):
        raise ValueError("Inputs produce a non-finite monthly payment")
    return breakdown


def calculate_monthly_breakdown(
    home_price: float,
    assumptions: LoanAssumptions,
) -> MonthlyBreakdown:
    """Compute exact unrounded monthly housing cost components for a home price."""
    price = validate_non_negative(home_price, "home_price")
    clean = validate_assumptions(assumptions)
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
    """Round already-validated monthly components to whole dollars summing to round(total)."""
    values = {
        "principal_and_interest": breakdown.principal_and_interest,
        "property_tax": breakdown.property_tax,
        "house_insurance": breakdown.house_insurance,
        "hoa": breakdown.hoa,
        "pmi": breakdown.pmi,
    }
    floors = _hamilton_round_components(values, round(breakdown.total))
    return RoundedMonthlyBreakdown(
        principal_and_interest=floors["principal_and_interest"],
        property_tax=floors["property_tax"],
        house_insurance=floors["house_insurance"],
        hoa=floors["hoa"],
        pmi=floors["pmi"],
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
    }
    floors = _hamilton_round_components(values, 100)
    return MonthlyBreakdownShares(
        principal_and_interest=floors["principal_and_interest"],
        property_tax=floors["property_tax"],
        house_insurance=floors["house_insurance"],
        hoa=floors["hoa"],
        pmi=floors["pmi"],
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
    """Apportion non-negative floats to integers summing to target_total."""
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
    """Adjust an analytical whole-dollar estimate to the exact feasibility boundary."""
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
                "when property tax and homeowner's insurance are both 0%."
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


def calculate_max_home_price_unchecked(
    budget: float,
    clean: LoanAssumptions,
) -> int:
    """Compute the largest whole-dollar home price fitting within budget for clean inputs."""
    net_budget = budget - clean.hoa_monthly
    if net_budget < 0.0:
        return 0

    non_loan_rate = clean.property_tax / 1200.0 + clean.house_insurance / 1200.0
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
    clean = validate_assumptions(assumptions)
    return calculate_max_home_price_unchecked(budget, clean)


def build_mortgage_result(
    mode: CalculatorMode,
    home_price: float,
    clean: LoanAssumptions,
) -> MortgageResult:
    """Build a MortgageResult from validated home_price and clean LoanAssumptions."""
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

    exact_monthly = calculate_monthly_breakdown_unchecked(home_price, clean)
    monthly_breakdown = round_monthly_breakdown_unchecked(exact_monthly)
    home_price_int = round(home_price)
    principal = loan_amount(home_price, clean)
    total_loan_principal = round(principal)
    down_payment_amount = home_price_int - total_loan_principal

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
    )


def calculate_monthly_payment(
    home_price: float,
    assumptions: LoanAssumptions,
) -> MortgageResult:
    """Calculate monthly payment, breakdown, and lifetime totals for a home price."""
    price = validate_non_negative(home_price, "home_price")
    clean = validate_assumptions(assumptions)
    return build_mortgage_result(CalculatorMode.PAYMENT, price, clean)


def calculate_affordability(
    monthly_budget: float,
    assumptions: LoanAssumptions,
) -> MortgageResult:
    """Calculate maximum affordable home price, monthly breakdown, and lifetime totals."""
    budget = validate_non_negative(monthly_budget, "monthly_budget")
    clean = validate_assumptions(assumptions)
    max_price = calculate_max_home_price_unchecked(budget, clean)
    return build_mortgage_result(CalculatorMode.AFFORDABILITY, max_price, clean)


def calculate_down_payment_percent(
    assumptions: LoanAssumptions,
    home_price: int,
) -> int | float | None:
    """Compute buy-only down payment percentage using whole-percent rounding."""
    if home_price <= 0:
        return None
    if assumptions.down_payment_unit is DownPaymentUnit.PERCENT:
        pct = assumptions.down_payment
        return int(pct) if pct.is_integer() else pct
    if assumptions.down_payment >= home_price:
        return 100
    return min(100, round(assumptions.down_payment / home_price * 100))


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
