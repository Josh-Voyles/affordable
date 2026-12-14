"""Affordable Mortgage Calculator domain model."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math

_ROUNDING_TIE_ORDER: tuple[str, ...] = (
    "principal_and_interest",
    "property_tax",
    "house_insurance",
    "pmi",
    "hoa",
)
_REMAINDER_PRECISION_DIGITS = 9
_MAX_BOUNDARY_GUARD_STEPS = 16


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

    def to_dict(self) -> dict[str, int]:
        return {
            "principal_and_interest": self.principal_and_interest,
            "property_tax": self.property_tax,
            "house_insurance": self.house_insurance,
            "hoa": self.hoa,
            "pmi": self.pmi,
            "total": self.total,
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


@dataclass(frozen=True)
class AffordabilityResult:
    """Calculated home affordability and loan totals in whole dollars."""

    max_home_price: int
    total_loan_cost: int
    total_loan_principal: int
    total_loan_interest: int


def _validate_non_negative(value: float, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite non-negative number")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return 0.0 if numeric == 0.0 else numeric


def _validate_assumptions(assumptions: LoanAssumptions) -> LoanAssumptions:
    if not isinstance(assumptions.down_payment_unit, DownPaymentUnit):
        raise ValueError("down_payment_unit must be a DownPaymentUnit")
    if not isinstance(assumptions.loan_type, LoanType):
        raise ValueError("loan_type must be a LoanType")
    down_payment = _validate_non_negative(assumptions.down_payment, "down_payment")
    if (
        assumptions.down_payment_unit is DownPaymentUnit.PERCENT
        and down_payment > 100.0
    ):
        raise ValueError("Down Payment percentage must be between 0 and 100.")
    interest_rate = _validate_non_negative(assumptions.interest_rate, "interest_rate")
    loan_term = _validate_non_negative(assumptions.loan_term, "loan_term")
    if loan_term <= 0.0:
        raise ValueError("loan_term must be greater than zero")
    term_months = loan_term * 12.0
    if not math.isfinite(term_months) or not math.isfinite(1.0 / term_months):
        raise ValueError("loan_term exceeds representable numeric range")
    hoa_monthly = _validate_non_negative(assumptions.hoa_monthly, "hoa_monthly")
    property_tax = _validate_non_negative(assumptions.property_tax, "property_tax")
    house_insurance = _validate_non_negative(
        assumptions.house_insurance, "house_insurance"
    )
    pmi = _validate_non_negative(assumptions.pmi, "pmi")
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


def _loan_fraction(pct: float) -> float:
    return (100.0 - pct) / 100.0


def _loan_amount(home_price: float, clean: LoanAssumptions) -> float:
    if clean.down_payment_unit is DownPaymentUnit.PERCENT:
        return home_price * _loan_fraction(clean.down_payment)
    return max(0.0, home_price - clean.down_payment)


def _capital_recovery_factor(monthly_rate: float, term_months: float) -> float:
    if monthly_rate == 0.0:
        return 1.0 / term_months
    denominator = -math.expm1(-term_months * math.log1p(monthly_rate))
    if denominator == 0.0:
        return 1.0 / term_months
    return monthly_rate / denominator


def _loan_rate(clean: LoanAssumptions) -> float:
    monthly_rate = clean.interest_rate / 1200.0
    term_months = clean.loan_term * 12.0
    return _capital_recovery_factor(monthly_rate, term_months) + clean.pmi / 1200.0


def calculate_monthly_breakdown(
    home_price: float,
    assumptions: LoanAssumptions,
) -> MonthlyBreakdown:
    """Compute exact unrounded monthly housing cost components for a home price."""
    price = _validate_non_negative(home_price, "home_price")
    clean = _validate_assumptions(assumptions)
    if price == 0.0:
        return MonthlyBreakdown()

    loan_amount = _loan_amount(price, clean)
    monthly_rate = clean.interest_rate / 1200.0
    term_months = clean.loan_term * 12.0

    if loan_amount == 0.0:
        principal_and_interest = 0.0
        pmi = 0.0
    else:
        if monthly_rate == 0.0:
            principal_and_interest = loan_amount / term_months
        else:
            principal_and_interest = loan_amount * _capital_recovery_factor(
                monthly_rate, term_months
            )
        pmi = loan_amount * clean.pmi / 1200.0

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


def _apply_hamilton_delta(
    floors: dict[str, int],
    remainders: dict[str, float],
    delta: int,
) -> None:
    fractional = [name for name in _ROUNDING_TIE_ORDER if remainders[name] > 0.0]
    if delta > 0 and fractional:
        ranked = sorted(fractional, key=lambda name: -remainders[name])
        for name in ranked[:delta]:
            floors[name] += 1
    elif delta < 0 and fractional:
        ranked = sorted(reversed(fractional), key=lambda name: remainders[name])
        for name in ranked[:-delta]:
            if floors[name] > 0:
                floors[name] -= 1


def round_monthly_breakdown(breakdown: MonthlyBreakdown) -> RoundedMonthlyBreakdown:
    """Round monthly components to whole dollars summing to round(breakdown.total)."""
    values = {
        "principal_and_interest": _validate_non_negative(
            breakdown.principal_and_interest, "principal_and_interest"
        ),
        "property_tax": _validate_non_negative(breakdown.property_tax, "property_tax"),
        "house_insurance": _validate_non_negative(
            breakdown.house_insurance, "house_insurance"
        ),
        "hoa": _validate_non_negative(breakdown.hoa, "hoa"),
        "pmi": _validate_non_negative(breakdown.pmi, "pmi"),
    }
    total = breakdown.total
    if not math.isfinite(total):
        raise ValueError("breakdown total must be finite")

    target_total = round(total)
    floors = {name: math.floor(value) for name, value in values.items()}
    remainders = {
        name: round(value - floors[name], _REMAINDER_PRECISION_DIGITS)
        for name, value in values.items()
    }
    _apply_hamilton_delta(floors, remainders, target_total - sum(floors.values()))

    return RoundedMonthlyBreakdown(
        principal_and_interest=floors["principal_and_interest"],
        property_tax=floors["property_tax"],
        house_insurance=floors["house_insurance"],
        hoa=floors["hoa"],
        pmi=floors["pmi"],
    )


def _next_down(candidate: int) -> int:
    if float(candidate - 1) != float(candidate):
        return candidate - 1
    return max(0, math.floor(math.nextafter(float(candidate), 0.0)))


def _adjust_home_price_boundary(
    candidate: int,
    monthly_budget: float,
    assumptions: LoanAssumptions,
) -> int:
    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if (
            candidate == 0
            or calculate_monthly_breakdown(candidate, assumptions).total <= monthly_budget
        ):
            break
        candidate = _next_down(candidate)

    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if float(candidate + 1) == float(candidate):
            break
        if (
            calculate_monthly_breakdown(candidate + 1, assumptions).total
            <= monthly_budget
        ):
            candidate += 1
        else:
            break

    return candidate


def _max_home_price_percent(
    budget: float,
    net_budget: float,
    non_loan_rate: float,
    clean: LoanAssumptions,
) -> int:
    loan_fraction = _loan_fraction(clean.down_payment)
    effective_rate = (
        non_loan_rate
        if loan_fraction == 0.0
        else non_loan_rate + loan_fraction * _loan_rate(clean)
    )
    if effective_rate == 0.0:
        if loan_fraction == 0.0:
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

    candidate = max(0, math.floor(raw_price))
    return _adjust_home_price_boundary(candidate, budget, clean)


def calculate_max_home_price(
    monthly_budget: float,
    assumptions: LoanAssumptions,
) -> int:
    """Compute the largest whole-dollar home price fitting within monthly_budget."""
    budget = _validate_non_negative(monthly_budget, "monthly_budget")
    clean = _validate_assumptions(assumptions)

    net_budget = budget - clean.hoa_monthly
    if net_budget < 0.0:
        return 0

    non_loan_rate = clean.property_tax / 1200.0 + clean.house_insurance / 1200.0
    if clean.down_payment_unit is DownPaymentUnit.PERCENT:
        return _max_home_price_percent(budget, net_budget, non_loan_rate, clean)

    if net_budget == 0.0:
        return math.floor(clean.down_payment) if non_loan_rate == 0.0 else 0

    loan_rate = _loan_rate(clean)
    cash_only_threshold = non_loan_rate * clean.down_payment
    if net_budget < cash_only_threshold:
        raw_price = net_budget / non_loan_rate
    else:
        raw_price = clean.down_payment + (net_budget - cash_only_threshold) / (
            non_loan_rate + loan_rate
        )

    if not math.isfinite(raw_price):
        raise ValueError("Inputs produce a non-finite home price")

    candidate = max(0, math.floor(raw_price))
    return _adjust_home_price_boundary(candidate, budget, clean)


def _build_result(
    mode: CalculatorMode,
    home_price: float,
    assumptions: LoanAssumptions,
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

    exact_monthly = calculate_monthly_breakdown(home_price, assumptions)
    monthly_breakdown = round_monthly_breakdown(exact_monthly)
    home_price_int = round(home_price)
    loan_amount = _loan_amount(home_price, assumptions)
    total_loan_principal = round(loan_amount)
    down_payment_amount = home_price_int - total_loan_principal

    if assumptions.interest_rate == 0.0:
        total_loan_cost = total_loan_principal
    else:
        raw_loan_cost = exact_monthly.principal_and_interest * (assumptions.loan_term * 12.0)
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
    price = _validate_non_negative(home_price, "home_price")
    clean = _validate_assumptions(assumptions)
    return _build_result(CalculatorMode.PAYMENT, price, clean)


def calculate_affordability(
    monthly_budget: float,
    assumptions: LoanAssumptions,
) -> MortgageResult:
    """Calculate maximum affordable home price, monthly breakdown, and lifetime totals."""
    budget = _validate_non_negative(monthly_budget, "monthly_budget")
    clean = _validate_assumptions(assumptions)
    max_price = calculate_max_home_price(budget, clean)
    return _build_result(CalculatorMode.AFFORDABILITY, max_price, clean)


class AffordabilityCalculator:
    """Calculates maximum home affordability from a target monthly payment."""

    def __init__(self) -> None:
        self._max_home_price: int = 0
        self._total_loan_cost: int = 0
        self._total_loan_principal: int = 0
        self._total_loan_interest: int = 0

    def get_max_home_price(self) -> int:
        return self._max_home_price

    def get_total_loan_cost(self) -> int:
        return self._total_loan_cost

    def get_total_loan_principal(self) -> int:
        return self._total_loan_principal

    def get_total_loan_interest(self) -> int:
        return self._total_loan_interest

    def process_affordability(
        self,
        monthly_payment: float,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
        hoa_monthly: float,
        property_tax: float,
        house_insurance: float,
        pmi: float,
    ) -> AffordabilityResult:
        assumptions = LoanAssumptions(
            down_payment=down_payment,
            interest_rate=interest_rate,
            loan_term=loan_term,
            hoa_monthly=hoa_monthly,
            property_tax=property_tax,
            house_insurance=house_insurance,
            pmi=pmi,
        )
        result = calculate_affordability(monthly_payment, assumptions)
        self._max_home_price = result.home_price
        self._total_loan_cost = result.total_loan_cost
        self._total_loan_principal = result.total_loan_principal
        self._total_loan_interest = result.total_loan_interest
        return AffordabilityResult(
            max_home_price=self._max_home_price,
            total_loan_cost=self._total_loan_cost,
            total_loan_principal=self._total_loan_principal,
            total_loan_interest=self._total_loan_interest,
        )
