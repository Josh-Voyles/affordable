"""End-to-end mortgage scenario orchestration combining pricing, sale, and amortization."""

from __future__ import annotations

from dataclasses import dataclass

from models.amortization import (
    AmortizationSchedule,
    calculate_amortization_schedule_unchecked,
)
from models.mortgage import (
    CalculatorMode,
    LoanAssumptions,
    MonthlyBreakdownShares,
    MortgageResult,
    build_mortgage_result,
    calculate_down_payment_percent,
    calculate_max_home_price_unchecked,
    calculate_monthly_breakdown_shares,
    is_pmi_warning_applicable,
    validate_assumptions,
    validate_non_negative,
)
from models.sell_and_buy import (
    HomeSaleAssumptions,
    HomeSaleSummary,
    calculate_sell_and_buy_affordability,
    calculate_sell_and_buy_payment,
)


@dataclass(frozen=True)
class MortgageScenario:
    """Complete domain evaluation of a buy-only or sell-and-buy mortgage scenario."""

    mode: CalculatorMode
    mortgage: MortgageResult
    effective_assumptions: LoanAssumptions
    monthly_breakdown_shares: MonthlyBreakdownShares
    down_payment_percent: int | float | None
    pmi_warning_applicable: bool
    amortization: AmortizationSchedule | None = None
    home_sale: HomeSaleSummary | None = None


def _evaluate_buy_only(
    mode: CalculatorMode,
    primary_value: float,
    assumptions: LoanAssumptions,
) -> tuple[MortgageResult, LoanAssumptions, HomeSaleSummary | None, int | float | None]:
    clean = validate_assumptions(assumptions)
    label = "home_price" if mode is CalculatorMode.PAYMENT else "monthly_budget"
    value = validate_non_negative(primary_value, label)
    if mode is CalculatorMode.PAYMENT:
        mortgage = build_mortgage_result(CalculatorMode.PAYMENT, value, clean)
    else:
        max_price = calculate_max_home_price_unchecked(value, clean)
        mortgage = build_mortgage_result(CalculatorMode.AFFORDABILITY, max_price, clean)
    down_payment_percent = calculate_down_payment_percent(clean, mortgage.home_price)
    return mortgage, clean, None, down_payment_percent


def _evaluate_sell_and_buy(
    mode: CalculatorMode,
    primary_value: float,
    assumptions: LoanAssumptions,
    home_sale: HomeSaleAssumptions,
) -> tuple[MortgageResult, LoanAssumptions, HomeSaleSummary, int | float | None]:
    if mode is CalculatorMode.PAYMENT:
        sell_result = calculate_sell_and_buy_payment(
            primary_value, assumptions, home_sale
        )
    else:
        sell_result = calculate_sell_and_buy_affordability(
            primary_value, assumptions, home_sale
        )
    return (
        sell_result.mortgage,
        sell_result.effective_assumptions,
        sell_result.home_sale,
        sell_result.home_sale.down_payment_percent,
    )


def evaluate_scenario(
    mode: CalculatorMode,
    primary_value: float,
    assumptions: LoanAssumptions,
    *,
    home_sale: HomeSaleAssumptions | None = None,
    extra_monthly_principal: float = 0.0,
) -> MortgageScenario:
    """Evaluate a buy-only or sell-and-buy mortgage scenario end to end."""
    if not isinstance(mode, CalculatorMode):
        raise ValueError("mode must be a CalculatorMode")
    extra = validate_non_negative(extra_monthly_principal, "extra_monthly_principal")
    if home_sale is None:
        mortgage, effective_assumptions, home_sale_summary, down_payment_percent = (
            _evaluate_buy_only(mode, primary_value, assumptions)
        )
    else:
        mortgage, effective_assumptions, home_sale_summary, down_payment_percent = (
            _evaluate_sell_and_buy(mode, primary_value, assumptions, home_sale)
        )
    amortization = calculate_amortization_schedule_unchecked(
        mortgage,
        effective_assumptions,
        extra_monthly_principal=extra,
    )
    monthly_breakdown_shares = calculate_monthly_breakdown_shares(
        mortgage.monthly_breakdown
    )
    pmi_warning_applicable = is_pmi_warning_applicable(
        loan_type=effective_assumptions.loan_type,
        down_payment_percent=down_payment_percent,
        pmi=effective_assumptions.pmi,
        result=mortgage,
    )
    return MortgageScenario(
        mode=mode,
        mortgage=mortgage,
        effective_assumptions=effective_assumptions,
        monthly_breakdown_shares=monthly_breakdown_shares,
        down_payment_percent=down_payment_percent,
        pmi_warning_applicable=pmi_warning_applicable,
        amortization=amortization,
        home_sale=home_sale_summary,
    )
