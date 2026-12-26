from __future__ import annotations

from dataclasses import dataclass, field

from models.amortization import (
    AmortizationSchedule,
    calculate_amortization_schedule_unchecked,
)
from models.mortgage import (
    CalculatorMode,
    CashToClose,
    LoanAssumptions,
    MonthlyBreakdownShares,
    MortgageResult,
    build_mortgage_result,
    calculate_cash_to_close,
    calculate_down_payment_percent,
    calculate_max_home_price_unchecked,
    calculate_monthly_breakdown_shares,
    is_pmi_warning_applicable,
    normalize_assumptions,
    validate_non_negative,
)
from models.pmi import PmiGuidance, estimate_pmi_guidance
from models.sell_and_buy import (
    HomeSaleAssumptions,
    HomeSaleSummary,
    calculate_sell_and_buy_affordability,
    calculate_sell_and_buy_payment,
)


@dataclass(frozen=True)
class MortgageScenario:
    mode: CalculatorMode
    mortgage: MortgageResult
    effective_assumptions: LoanAssumptions
    monthly_breakdown_shares: MonthlyBreakdownShares
    down_payment_percent: int | float | None
    pmi_warning_applicable: bool
    amortization: AmortizationSchedule | None = None
    home_sale: HomeSaleSummary | None = None
    cash_to_close: CashToClose = field(default_factory=CashToClose)
    pmi_guidance: PmiGuidance | None = None


def _resolve_pmi_guidance(
    assumptions: LoanAssumptions,
    down_payment_percent: int | float | None,
    mortgage: MortgageResult,
) -> PmiGuidance | None:
    if (
        assumptions.loan_type.allows_pmi
        and mortgage.home_price > 0
        and mortgage.total_loan_principal > 0
        and down_payment_percent is not None
    ):
        return estimate_pmi_guidance(down_payment_percent, assumptions.loan_term)
    return None


def _evaluate_buy_only(
    mode: CalculatorMode,
    primary_value: float,
    clean: LoanAssumptions,
) -> MortgageResult:
    if mode is CalculatorMode.PAYMENT:
        price = validate_non_negative(primary_value, "home_price")
    else:
        budget = validate_non_negative(primary_value, "monthly_budget")
        price = calculate_max_home_price_unchecked(budget, clean)
    return build_mortgage_result(mode, price, clean)


def evaluate_scenario(
    mode: CalculatorMode,
    primary_value: float,
    assumptions: LoanAssumptions,
    *,
    home_sale: HomeSaleAssumptions | None = None,
    extra_monthly_principal: float = 0.0,
) -> MortgageScenario:
    if not isinstance(mode, CalculatorMode):
        raise ValueError("mode must be a CalculatorMode")
    extra = validate_non_negative(extra_monthly_principal, "extra_monthly_principal")
    if home_sale is None:
        effective_assumptions = normalize_assumptions(assumptions)
        mortgage = _evaluate_buy_only(mode, primary_value, effective_assumptions)
        home_sale_summary = None
        down_payment_percent = calculate_down_payment_percent(
            effective_assumptions, mortgage.home_price
        )
    else:
        if mode is CalculatorMode.PAYMENT:
            sale = calculate_sell_and_buy_payment(primary_value, assumptions, home_sale)
        else:
            sale = calculate_sell_and_buy_affordability(primary_value, assumptions, home_sale)
        mortgage = sale.mortgage
        effective_assumptions = sale.effective_assumptions
        home_sale_summary = sale.home_sale
        down_payment_percent = home_sale_summary.down_payment_percent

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
        cash_to_close=calculate_cash_to_close(mortgage, effective_assumptions),
        pmi_guidance=_resolve_pmi_guidance(
            effective_assumptions, down_payment_percent, mortgage
        ),
    )
