"""Amortization schedules, PMI drop-off milestones, and extra-principal payoff."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
import math
from typing import TypedDict

from models.mortgage import (
    LoanAssumptions,
    MortgageResult,
    apportion_sequence,
    loan_amount,
    round_monthly_breakdown_unchecked,
    validate_assumptions,
    validate_non_negative,
)

_MAX_AMORTIZATION_MONTHS = 1200
_BALANCE_EPSILON = 1e-9
_PMI_REQUEST_LTV = 0.80
_PMI_AUTO_LTV = 0.78


class AmortizationPointDict(TypedDict):
    period: int
    principal: int
    interest: int
    ending_balance: int
    cumulative_principal: int
    cumulative_interest: int
    equity: int
    equity_percent: float


class PmiDropoffDict(TypedDict):
    initial_ltv_percent: float
    request_80_month: int | None
    auto_78_month: int | None
    estimated_total_pmi: int
    post_pmi_monthly_payment: int


class AcceleratedPayoffDict(TypedDict):
    extra_monthly_principal: float
    payoff_months: int
    months_saved: int
    total_interest: int
    interest_saved: int
    total_monthly_outflow: int
    yearly_balances: list[int]
    yearly: list[AmortizationPointDict]
    monthly: list[AmortizationPointDict]
    pmi_dropoff: PmiDropoffDict | None


class AmortizationScheduleDict(TypedDict):
    loan_term_years: int
    total_months: int
    month_one_principal: int
    month_one_interest: int
    principal_exceeds_interest_month: int | None
    yearly: list[AmortizationPointDict]
    monthly: list[AmortizationPointDict]
    pmi_dropoff: PmiDropoffDict | None
    accelerated: AcceleratedPayoffDict | None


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

    def to_dict(self) -> AmortizationPointDict:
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

    def to_dict(self) -> PmiDropoffDict:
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

    def to_dict(self) -> AcceleratedPayoffDict:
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

    def to_dict(self) -> AmortizationScheduleDict:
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


def _step_amortization_month(
    balance: float,
    monthly_rate: float,
    scheduled_pi: float,
    extra_monthly_principal: float,
    is_final_month: bool,
) -> tuple[float, float, float]:
    interest_m = 0.0 if monthly_rate == 0.0 else balance * monthly_rate
    if is_final_month:
        return balance, interest_m, 0.0
    base_principal = max(0.0, scheduled_pi - interest_m)
    principal_m = min(balance, base_principal + extra_monthly_principal)
    next_balance = max(0.0, balance - principal_m)
    if next_balance <= _BALANCE_EPSILON:
        principal_m += next_balance
        next_balance = 0.0
    return principal_m, interest_m, next_balance


def _simulate_amortization_exact(
    principal_amount: float,
    monthly_rate: float,
    scheduled_pi: float,
    total_months: int,
    extra_monthly_principal: float = 0.0,
) -> tuple[list[float], list[float], list[float]]:
    balance = principal_amount
    principals: list[float] = []
    interests: list[float] = []
    balances: list[float] = []

    for month in range(1, total_months + 1):
        principal_m, interest_m, balance = _step_amortization_month(
            balance=balance,
            monthly_rate=monthly_rate,
            scheduled_pi=scheduled_pi,
            extra_monthly_principal=extra_monthly_principal,
            is_final_month=month == total_months,
        )
        principals.append(principal_m)
        interests.append(interest_m)
        balances.append(balance)
        if extra_monthly_principal > 0.0 and balance == 0.0:
            break

    return principals, interests, balances


def _build_monthly_points(
    rounded_principals: Sequence[int],
    rounded_interests: Sequence[int],
    target_principal: int,
    home_price: int,
) -> tuple[AmortizationPoint, ...]:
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
        equity_pct = (
            100.0 if ending_balance == 0 else round(equity * 100.0 / home_price, 1)
        )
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
    return tuple(monthly_points)


def _build_yearly_points(
    monthly_points: Sequence[AmortizationPoint],
) -> tuple[AmortizationPoint, ...]:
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
    return tuple(yearly_points)


def _build_amortization_points(
    exact_principals: Sequence[float],
    exact_interests: Sequence[float],
    target_principal: int,
    target_interest: int,
    home_price: int,
) -> tuple[tuple[AmortizationPoint, ...], tuple[AmortizationPoint, ...]]:
    rounded_principals = apportion_sequence(exact_principals, target_principal)
    rounded_interests = apportion_sequence(exact_interests, target_interest)
    monthly = _build_monthly_points(
        rounded_principals, rounded_interests, target_principal, home_price
    )
    yearly = _build_yearly_points(monthly)
    return yearly, monthly


def _find_ltv_month(
    initial_principal: float,
    exact_balances: Sequence[float],
    threshold: float,
) -> int | None:
    limit = threshold + _BALANCE_EPSILON
    if initial_principal <= limit:
        return 0
    for month, balance in enumerate(exact_balances, start=1):
        if balance <= limit:
            return month
    return None


def _compute_pmi_dropoff(
    home_price: float,
    principal_amount: float,
    exact_balances: Sequence[float],
    result: MortgageResult,
    clean: LoanAssumptions,
) -> PmiDropoff | None:
    if not clean.loan_type.allows_pmi or clean.pmi <= 0.0:
        return None

    initial_ltv = round(principal_amount * 100.0 / home_price, 1)
    request_80_month = _find_ltv_month(
        principal_amount, exact_balances, _PMI_REQUEST_LTV * home_price
    )
    auto_78_month = _find_ltv_month(
        principal_amount, exact_balances, _PMI_AUTO_LTV * home_price
    )
    pmi_months = request_80_month or 0
    estimated_total_pmi = round(result.exact_monthly.pmi * pmi_months)
    post_pmi_monthly_payment = round_monthly_breakdown_unchecked(
        replace(result.exact_monthly, pmi=0.0)
    ).total
    return PmiDropoff(
        initial_ltv_percent=initial_ltv,
        request_80_month=request_80_month,
        auto_78_month=auto_78_month,
        estimated_total_pmi=estimated_total_pmi,
        post_pmi_monthly_payment=post_pmi_monthly_payment,
    )


def _find_crossover_month(
    principals: Sequence[float],
    interests: Sequence[float],
) -> int | None:
    for month, (p_val, i_val) in enumerate(zip(principals, interests), start=1):
        if p_val > i_val:
            return month
    return None


def _build_accelerated_payoff(
    *,
    result: MortgageResult,
    clean: LoanAssumptions,
    home_price_float: float,
    principal_amount: float,
    monthly_rate: float,
    scheduled_pi: float,
    total_months: int,
    loan_term_years: int,
    extra: float,
) -> AcceleratedPayoff:
    accel_principals, accel_interests, accel_balances = _simulate_amortization_exact(
        principal_amount=principal_amount,
        monthly_rate=monthly_rate,
        scheduled_pi=scheduled_pi,
        total_months=total_months,
        extra_monthly_principal=extra,
    )
    accel_interest_total = (
        0
        if clean.interest_rate == 0.0
        else min(
            result.total_loan_interest, max(0, round(math.fsum(accel_interests)))
        )
    )
    accel_yearly, accel_monthly = _build_amortization_points(
        exact_principals=accel_principals,
        exact_interests=accel_interests,
        target_principal=result.total_loan_principal,
        target_interest=accel_interest_total,
        home_price=result.home_price,
    )
    yearly_balances = tuple(
        accel_yearly[idx].ending_balance if idx < len(accel_yearly) else 0
        for idx in range(loan_term_years)
    )
    accel_pmi = _compute_pmi_dropoff(
        home_price=home_price_float,
        principal_amount=principal_amount,
        exact_balances=accel_balances,
        result=result,
        clean=clean,
    )
    outflow = result.exact_monthly.total + extra
    if not math.isfinite(outflow):
        raise ValueError(
            "extra_monthly_principal produces a non-finite monthly outflow"
        )
    return AcceleratedPayoff(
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


def calculate_amortization_schedule_unchecked(
    result: MortgageResult,
    clean: LoanAssumptions,
    extra_monthly_principal: float = 0.0,
) -> AmortizationSchedule | None:
    """Build amortization schedules for already-validated assumptions and extra principal."""
    if result.home_price <= 0 or result.total_loan_principal <= 0:
        return None

    total_months = round(clean.loan_term * 12.0)
    if total_months < 1 or total_months > _MAX_AMORTIZATION_MONTHS:
        raise ValueError("loan_term is outside the supported amortization range")

    home_price_float = float(result.home_price)
    principal_amount = loan_amount(home_price_float, clean)
    if principal_amount <= 0.0:
        return None

    monthly_rate = clean.interest_rate / 1200.0
    scheduled_pi = result.exact_monthly.principal_and_interest
    base_principals, base_interests, base_balances = _simulate_amortization_exact(
        principal_amount=principal_amount,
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
    crossover_month = _find_crossover_month(base_principals, base_interests)
    pmi_dropoff = _compute_pmi_dropoff(
        home_price=home_price_float,
        principal_amount=principal_amount,
        exact_balances=base_balances,
        result=result,
        clean=clean,
    )
    accelerated = (
        _build_accelerated_payoff(
            result=result,
            clean=clean,
            home_price_float=home_price_float,
            principal_amount=principal_amount,
            monthly_rate=monthly_rate,
            scheduled_pi=scheduled_pi,
            total_months=total_months,
            loan_term_years=len(yearly),
            extra=extra_monthly_principal,
        )
        if extra_monthly_principal > 0.0
        else None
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


def calculate_amortization_schedule(
    result: MortgageResult,
    assumptions: LoanAssumptions,
    extra_monthly_principal: float = 0.0,
) -> AmortizationSchedule | None:
    """Build yearly and monthly amortization schedules, milestones, and extra-payment savings."""
    clean = validate_assumptions(assumptions)
    extra = validate_non_negative(extra_monthly_principal, "extra_monthly_principal")
    return calculate_amortization_schedule_unchecked(result, clean, extra)
