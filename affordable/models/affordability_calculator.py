"""Affordable Mortgage Calculator domain model."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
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
_MAX_AMORTIZATION_MONTHS = 1200
_BALANCE_EPSILON = 1e-9
_PMI_REQUEST_LTV = 0.80
_PMI_AUTO_LTV = 0.78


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
class MonthlyBreakdownShares:
    """Whole-percentage monthly housing cost shares summing to 100 when non-zero."""

    principal_and_interest: int = 0
    property_tax: int = 0
    house_insurance: int = 0
    hoa: int = 0
    pmi: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "principal_and_interest": self.principal_and_interest,
            "property_tax": self.property_tax,
            "house_insurance": self.house_insurance,
            "hoa": self.hoa,
            "pmi": self.pmi,
        }


@dataclass(frozen=True)
class AmortizationPoint:
    """Single month or year entry in a loan amortization schedule."""

    period: int
    principal: int
    interest: int
    ending_balance: int
    cumulative_principal: int
    cumulative_interest: int
    equity: int
    equity_percent: float

    def to_dict(self) -> dict[str, int | float]:
        return {
            "period": self.period,
            "principal": self.principal,
            "interest": self.interest,
            "ending_balance": self.ending_balance,
            "cumulative_principal": self.cumulative_principal,
            "cumulative_interest": self.cumulative_interest,
            "equity": self.equity,
            "equity_percent": self.equity_percent,
        }


@dataclass(frozen=True)
class PmiDropoff:
    """Estimated 80% request and 78% automatic LTV milestones for conventional PMI."""

    initial_ltv_percent: float
    request_80_month: int | None
    auto_78_month: int | None
    estimated_total_pmi: int
    post_pmi_monthly_payment: int

    def to_dict(self) -> dict[str, int | float | None]:
        return {
            "initial_ltv_percent": self.initial_ltv_percent,
            "request_80_month": self.request_80_month,
            "auto_78_month": self.auto_78_month,
            "estimated_total_pmi": self.estimated_total_pmi,
            "post_pmi_monthly_payment": self.post_pmi_monthly_payment,
        }


@dataclass(frozen=True)
class AcceleratedPayoff:
    """Payoff trajectory and savings when adding extra monthly principal."""

    extra_monthly_principal: float
    payoff_months: int
    months_saved: int
    total_interest: int
    interest_saved: int
    total_monthly_outflow: int
    yearly_balances: tuple[int, ...]
    yearly: tuple[AmortizationPoint, ...]
    monthly: tuple[AmortizationPoint, ...]
    pmi_dropoff: PmiDropoff | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "extra_monthly_principal": self.extra_monthly_principal,
            "payoff_months": self.payoff_months,
            "months_saved": self.months_saved,
            "total_interest": self.total_interest,
            "interest_saved": self.interest_saved,
            "total_monthly_outflow": self.total_monthly_outflow,
            "yearly_balances": list(self.yearly_balances),
            "yearly": [point.to_dict() for point in self.yearly],
            "monthly": [point.to_dict() for point in self.monthly],
            "pmi_dropoff": self.pmi_dropoff.to_dict() if self.pmi_dropoff else None,
        }


@dataclass(frozen=True)
class AmortizationSchedule:
    """Amortization schedule, key payoff milestones, and optional extra-payment comparison."""

    loan_term_years: int
    total_months: int
    month_one_principal: int
    month_one_interest: int
    principal_exceeds_interest_month: int | None
    yearly: tuple[AmortizationPoint, ...]
    monthly: tuple[AmortizationPoint, ...]
    pmi_dropoff: PmiDropoff | None = None
    accelerated: AcceleratedPayoff | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "loan_term_years": self.loan_term_years,
            "total_months": self.total_months,
            "month_one_principal": self.month_one_principal,
            "month_one_interest": self.month_one_interest,
            "principal_exceeds_interest_month": self.principal_exceeds_interest_month,
            "yearly": [point.to_dict() for point in self.yearly],
            "monthly": [point.to_dict() for point in self.monthly],
            "pmi_dropoff": self.pmi_dropoff.to_dict() if self.pmi_dropoff else None,
            "accelerated": self.accelerated.to_dict() if self.accelerated else None,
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


def loan_payment_factor(assumptions: LoanAssumptions) -> float:
    """Return monthly P&I plus PMI rate per dollar of financed principal."""
    return _loan_rate(_validate_assumptions(assumptions))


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
    floors = {name: math.floor(value) for name, value in values.items()}
    remainders = {
        name: round(value - floors[name], _REMAINDER_PRECISION_DIGITS)
        for name, value in values.items()
    }
    _apply_hamilton_delta(floors, remainders, 100 - sum(floors.values()))
    return MonthlyBreakdownShares(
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


def _apportion_sequence(values: Sequence[float], target_total: int) -> list[int]:
    count = len(values)
    if count == 0:
        return []
    if target_total <= 0:
        return [0] * count

    exact_sum = math.fsum(values)
    if exact_sum <= 0.0:
        return [0] * count

    working = list(values)
    if abs(target_total - exact_sum) > count:
        scale = target_total / exact_sum
        working = [value * scale for value in values]

    floors = [math.floor(value) for value in working]
    remainders = [
        round(value - floor_val, _REMAINDER_PRECISION_DIGITS)
        for value, floor_val in zip(working, floors)
    ]
    delta = target_total - sum(floors)
    if delta > 0:
        fractional = [idx for idx, rem in enumerate(remainders) if rem > 0.0]
        candidates = fractional if len(fractional) >= delta else list(range(count))
        ranked = sorted(candidates, key=lambda idx: (-remainders[idx], idx))
        for idx in ranked[:delta]:
            floors[idx] += 1
    elif delta < 0:
        fractional = [
            idx
            for idx, (floor_val, rem) in enumerate(zip(floors, remainders))
            if floor_val > 0 and rem > 0.0
        ]
        candidates = (
            fractional
            if len(fractional) >= -delta
            else [idx for idx, floor_val in enumerate(floors) if floor_val > 0]
        )
        ranked = sorted(candidates, key=lambda idx: (remainders[idx], -idx))
        for idx in ranked[:-delta]:
            floors[idx] -= 1
    return floors


def _simulate_amortization_exact(
    loan_amount: float,
    monthly_rate: float,
    scheduled_pi: float,
    total_months: int,
    extra_monthly_principal: float = 0.0,
) -> tuple[list[float], list[float], list[float]]:
    balance = loan_amount
    principals: list[float] = []
    interests: list[float] = []
    balances: list[float] = []

    for month in range(1, total_months + 1):
        interest_m = 0.0 if monthly_rate == 0.0 else balance * monthly_rate
        if month == total_months:
            principal_m = balance
            balance = 0.0
        else:
            base_principal = max(0.0, scheduled_pi - interest_m)
            principal_m = min(balance, base_principal + extra_monthly_principal)
            balance = max(0.0, balance - principal_m)
            if balance <= _BALANCE_EPSILON:
                principal_m += balance
                balance = 0.0

        principals.append(principal_m)
        interests.append(interest_m)
        balances.append(balance)
        if extra_monthly_principal > 0.0 and balance == 0.0:
            break

    return principals, interests, balances


def _build_amortization_points(
    exact_principals: Sequence[float],
    exact_interests: Sequence[float],
    target_principal: int,
    target_interest: int,
    home_price: int,
) -> tuple[tuple[AmortizationPoint, ...], tuple[AmortizationPoint, ...]]:
    rounded_principals = _apportion_sequence(exact_principals, target_principal)
    rounded_interests = _apportion_sequence(exact_interests, target_interest)

    monthly_points: list[AmortizationPoint] = []
    cum_principal = 0
    cum_interest = 0
    for month, (principal_m, interest_m) in enumerate(
        zip(rounded_principals, rounded_interests), start=1
    ):
        cum_principal += principal_m
        cum_interest += interest_m
        ending_balance = target_principal - cum_principal
        equity = home_price - ending_balance
        equity_pct = 100.0 if ending_balance == 0 else round(equity * 100.0 / home_price, 1)
        monthly_points.append(
            AmortizationPoint(
                period=month,
                principal=principal_m,
                interest=interest_m,
                ending_balance=ending_balance,
                cumulative_principal=cum_principal,
                cumulative_interest=cum_interest,
                equity=equity,
                equity_percent=equity_pct,
            )
        )

    yearly_points: list[AmortizationPoint] = []
    for year_idx, start in enumerate(range(0, len(monthly_points), 12), start=1):
        chunk = monthly_points[start : start + 12]
        last = chunk[-1]
        yearly_points.append(
            AmortizationPoint(
                period=year_idx,
                principal=sum(point.principal for point in chunk),
                interest=sum(point.interest for point in chunk),
                ending_balance=last.ending_balance,
                cumulative_principal=last.cumulative_principal,
                cumulative_interest=last.cumulative_interest,
                equity=last.equity,
                equity_percent=last.equity_percent,
            )
        )

    return tuple(yearly_points), tuple(monthly_points)


def _compute_pmi_dropoff(
    home_price: float,
    loan_amount: float,
    exact_balances: Sequence[float],
    result: MortgageResult,
    clean: LoanAssumptions,
) -> PmiDropoff | None:
    if not clean.loan_type.allows_pmi or clean.pmi <= 0.0:
        return None

    threshold_80 = _PMI_REQUEST_LTV * home_price
    threshold_78 = _PMI_AUTO_LTV * home_price
    initial_ltv = round(loan_amount * 100.0 / home_price, 1)

    request_80_month: int | None = 0 if loan_amount <= threshold_80 + _BALANCE_EPSILON else None
    auto_78_month: int | None = 0 if loan_amount <= threshold_78 + _BALANCE_EPSILON else None
    for month, balance in enumerate(exact_balances, start=1):
        if request_80_month is None and balance <= threshold_80 + _BALANCE_EPSILON:
            request_80_month = month
        if auto_78_month is None and balance <= threshold_78 + _BALANCE_EPSILON:
            auto_78_month = month
        if request_80_month is not None and auto_78_month is not None:
            break

    pmi_months = request_80_month or 0
    estimated_total_pmi = round(result.exact_monthly.pmi * pmi_months)
    post_pmi_monthly_payment = round_monthly_breakdown(
        replace(result.exact_monthly, pmi=0.0)
    ).total
    return PmiDropoff(
        initial_ltv_percent=initial_ltv,
        request_80_month=request_80_month,
        auto_78_month=auto_78_month,
        estimated_total_pmi=estimated_total_pmi,
        post_pmi_monthly_payment=post_pmi_monthly_payment,
    )


def calculate_amortization_schedule(
    result: MortgageResult,
    assumptions: LoanAssumptions,
    extra_monthly_principal: float = 0.0,
) -> AmortizationSchedule | None:
    """Build yearly and monthly amortization schedules, milestones, and extra-payment savings."""
    clean = _validate_assumptions(assumptions)
    extra = _validate_non_negative(extra_monthly_principal, "extra_monthly_principal")
    if result.home_price <= 0 or result.total_loan_principal <= 0:
        return None

    total_months = round(clean.loan_term * 12.0)
    if total_months < 1 or total_months > _MAX_AMORTIZATION_MONTHS:
        raise ValueError("loan_term is outside the supported amortization range")

    home_price_float = float(result.home_price)
    loan_amount = _loan_amount(home_price_float, clean)
    if loan_amount <= 0.0:
        return None

    monthly_rate = clean.interest_rate / 1200.0
    scheduled_pi = result.exact_monthly.principal_and_interest
    base_principals, base_interests, base_balances = _simulate_amortization_exact(
        loan_amount=loan_amount,
        monthly_rate=monthly_rate,
        scheduled_pi=scheduled_pi,
        total_months=total_months,
    )
    yearly, monthly = _build_amortization_points(
        exact_principals=base_principals,
        exact_interests=base_interests,
        target_principal=result.total_loan_principal,
        target_interest=result.total_loan_interest,
        home_price=result.home_price,
    )
    crossover_month = next(
        (
            month
            for month, (p_val, i_val) in enumerate(
                zip(base_principals, base_interests), start=1
            )
            if p_val > i_val
        ),
        None,
    )
    pmi_dropoff = _compute_pmi_dropoff(
        home_price=home_price_float,
        loan_amount=loan_amount,
        exact_balances=base_balances,
        result=result,
        clean=clean,
    )

    accelerated: AcceleratedPayoff | None = None
    if extra > 0.0:
        accel_principals, accel_interests, accel_balances = _simulate_amortization_exact(
            loan_amount=loan_amount,
            monthly_rate=monthly_rate,
            scheduled_pi=scheduled_pi,
            total_months=total_months,
            extra_monthly_principal=extra,
        )
        accel_interest_total = (
            0
            if clean.interest_rate == 0.0
            else min(result.total_loan_interest, max(0, round(math.fsum(accel_interests))))
        )
        accel_yearly, accel_monthly = _build_amortization_points(
            exact_principals=accel_principals,
            exact_interests=accel_interests,
            target_principal=result.total_loan_principal,
            target_interest=accel_interest_total,
            home_price=result.home_price,
        )
        loan_term_years = len(yearly)
        yearly_balances = tuple(
            accel_yearly[idx].ending_balance if idx < len(accel_yearly) else 0
            for idx in range(loan_term_years)
        )
        accel_pmi = _compute_pmi_dropoff(
            home_price=home_price_float,
            loan_amount=loan_amount,
            exact_balances=accel_balances,
            result=result,
            clean=clean,
        )
        outflow = result.exact_monthly.total + extra
        if not math.isfinite(outflow):
            raise ValueError("extra_monthly_principal produces a non-finite monthly outflow")
        accelerated = AcceleratedPayoff(
            extra_monthly_principal=extra,
            payoff_months=len(accel_monthly),
            months_saved=total_months - len(accel_monthly),
            total_interest=accel_interest_total,
            interest_saved=result.total_loan_interest - accel_interest_total,
            total_monthly_outflow=round(outflow),
            yearly_balances=yearly_balances,
            yearly=accel_yearly,
            monthly=accel_monthly,
            pmi_dropoff=accel_pmi,
        )

    return AmortizationSchedule(
        loan_term_years=len(yearly),
        total_months=total_months,
        month_one_principal=monthly[0].principal,
        month_one_interest=monthly[0].interest,
        principal_exceeds_interest_month=crossover_month,
        yearly=yearly,
        monthly=monthly,
        pmi_dropoff=pmi_dropoff,
        accelerated=accelerated,
    )
