from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
import math
from typing import TypedDict

from models.mortgage import (
    RECOMMENDED_DOWN_PAYMENT_PERCENT,
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MortgageResult,
    build_mortgage_result,
    calculate_down_payment_percent,
    calculate_max_home_price_unchecked,
    calculate_monthly_breakdown_unchecked,
    compact_percent,
    loan_amount,
    loan_payment_factor_unchecked,
    max_fha_price,
    max_va_price,
    normalize_assumptions,
    refine_max_whole_dollar,
    va_fee_for_price,
    validate_non_negative,
)
from models.va import VaFeeMode, down_payment_after_fee

DEFAULT_SELLING_COST_PERCENT = 7.0
DEFAULT_BUYER_CLOSING_COST_PERCENT = 3.0


class HomeSaleSummaryDict(TypedDict):
    down_payment_source: str
    sale_price: int
    mortgage_payoff: int
    selling_cost_percent: float
    selling_costs: int
    gross_equity: int
    current_equity_percent: float | None
    net_sale_proceeds: int
    additional_cash: int
    cash_reserve_target: int
    buyer_closing_cost_percent: float
    buyer_closing_costs: int
    down_payment_applied: int
    down_payment_percent: int | float | None
    total_cash_to_close: int
    ending_cash: int
    cash_left_after_closing: int
    cash_shortfall: int
    reserve_shortfall: int
    excess_cash_above_reserve: int
    total_transaction_costs: int
    mortgage_balance_delta: int
    current_monthly_payment: int | None
    monthly_payment_delta: int | None
    annual_payment_delta: int | None
    cash_flow_breakeven_months: int | None
    cash_limited_max_price: int | None


class DownPaymentSource(str, Enum):
    SALE_PROCEEDS = "sale_proceeds"
    CUSTOM = "custom"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class HomeSaleAssumptions:
    sale_price: float
    mortgage_payoff: float = 0.0
    selling_cost_percent: float = DEFAULT_SELLING_COST_PERCENT
    buyer_closing_cost_percent: float = DEFAULT_BUYER_CLOSING_COST_PERCENT
    additional_cash: float = 0.0
    cash_reserve: float = 0.0
    current_monthly_payment: float | None = None
    down_payment_source: DownPaymentSource = DownPaymentSource.SALE_PROCEEDS


@dataclass(frozen=True)
class HomeSaleSummary:
    """Whole-dollar sale proceeds, cash-to-close waterfall, and stay-vs-move metrics."""

    down_payment_source: DownPaymentSource
    sale_price: int
    mortgage_payoff: int
    selling_cost_percent: float
    selling_costs: int
    gross_equity: int
    current_equity_percent: float | None
    net_sale_proceeds: int
    additional_cash: int
    cash_reserve_target: int
    buyer_closing_cost_percent: float
    buyer_closing_costs: int
    down_payment_applied: int
    down_payment_percent: int | float | None
    total_cash_to_close: int
    ending_cash: int
    cash_left_after_closing: int
    cash_shortfall: int
    reserve_shortfall: int
    excess_cash_above_reserve: int
    total_transaction_costs: int
    mortgage_balance_delta: int
    current_monthly_payment: int | None = None
    monthly_payment_delta: int | None = None
    annual_payment_delta: int | None = None
    cash_flow_breakeven_months: int | None = None
    cash_limited_max_price: int | None = None

    def to_dict(self) -> HomeSaleSummaryDict:
        return {
            "down_payment_source": self.down_payment_source.value,
            "sale_price": self.sale_price,
            "mortgage_payoff": self.mortgage_payoff,
            "selling_cost_percent": self.selling_cost_percent,
            "selling_costs": self.selling_costs,
            "gross_equity": self.gross_equity,
            "current_equity_percent": self.current_equity_percent,
            "net_sale_proceeds": self.net_sale_proceeds,
            "additional_cash": self.additional_cash,
            "cash_reserve_target": self.cash_reserve_target,
            "buyer_closing_cost_percent": self.buyer_closing_cost_percent,
            "buyer_closing_costs": self.buyer_closing_costs,
            "down_payment_applied": self.down_payment_applied,
            "down_payment_percent": self.down_payment_percent,
            "total_cash_to_close": self.total_cash_to_close,
            "ending_cash": self.ending_cash,
            "cash_left_after_closing": self.cash_left_after_closing,
            "cash_shortfall": self.cash_shortfall,
            "reserve_shortfall": self.reserve_shortfall,
            "excess_cash_above_reserve": self.excess_cash_above_reserve,
            "total_transaction_costs": self.total_transaction_costs,
            "mortgage_balance_delta": self.mortgage_balance_delta,
            "current_monthly_payment": self.current_monthly_payment,
            "monthly_payment_delta": self.monthly_payment_delta,
            "annual_payment_delta": self.annual_payment_delta,
            "cash_flow_breakeven_months": self.cash_flow_breakeven_months,
            "cash_limited_max_price": self.cash_limited_max_price,
        }


@dataclass(frozen=True)
class SellAndBuyResult:
    mortgage: MortgageResult
    effective_assumptions: LoanAssumptions
    home_sale: HomeSaleSummary


@dataclass(frozen=True)
class _ValidatedSaleWaterfall:
    clean: HomeSaleAssumptions
    sale_price: int
    mortgage_payoff: int
    selling_costs: int
    gross_equity: int
    current_equity_percent: float | None
    net_sale_proceeds: int
    additional_cash: int
    cash_reserve_target: int
    deployable_cash: int


def _validate_home_sale_inputs(home_sale: HomeSaleAssumptions) -> HomeSaleAssumptions:
    if not isinstance(home_sale.down_payment_source, DownPaymentSource):
        raise ValueError("down_payment_source must be a DownPaymentSource")
    sale_price = validate_non_negative(home_sale.sale_price, "sale_price")
    mortgage_payoff = validate_non_negative(
        home_sale.mortgage_payoff, "mortgage_payoff"
    )
    selling_cost_percent = validate_non_negative(
        home_sale.selling_cost_percent, "selling_cost_percent"
    )
    if selling_cost_percent > 100.0:
        raise ValueError("Selling Costs percentage must be between 0 and 100.")
    buyer_closing_cost_percent = validate_non_negative(
        home_sale.buyer_closing_cost_percent, "buyer_closing_cost_percent"
    )
    if buyer_closing_cost_percent >= 100.0:
        raise ValueError("Buyer Closing Costs percentage must be less than 100.")
    additional_cash = validate_non_negative(
        home_sale.additional_cash, "additional_cash"
    )
    cash_reserve = validate_non_negative(home_sale.cash_reserve, "cash_reserve")
    current_monthly = (
        None
        if home_sale.current_monthly_payment is None
        else validate_non_negative(
            home_sale.current_monthly_payment, "current_monthly_payment"
        )
    )
    return HomeSaleAssumptions(
        sale_price=sale_price,
        mortgage_payoff=mortgage_payoff,
        selling_cost_percent=selling_cost_percent,
        buyer_closing_cost_percent=buyer_closing_cost_percent,
        additional_cash=additional_cash,
        cash_reserve=cash_reserve,
        current_monthly_payment=current_monthly,
        down_payment_source=home_sale.down_payment_source,
    )


def _validate_home_sale(home_sale: HomeSaleAssumptions) -> _ValidatedSaleWaterfall:
    clean = _validate_home_sale_inputs(home_sale)
    raw_selling_costs = clean.sale_price * clean.selling_cost_percent / 100.0
    if not math.isfinite(raw_selling_costs):
        raise ValueError("Inputs produce non-finite selling costs")

    sale_price_int = round(clean.sale_price)
    payoff_int = round(clean.mortgage_payoff)
    selling_costs_int = round(raw_selling_costs)
    gross_equity = sale_price_int - payoff_int
    current_equity_percent = (
        None
        if sale_price_int <= 0
        else round(gross_equity * 100.0 / sale_price_int, 1)
    )
    net_sale_proceeds = sale_price_int - payoff_int - selling_costs_int
    additional_cash_int = round(clean.additional_cash)
    cash_reserve_int = round(clean.cash_reserve)
    deployable_cash = max(0, net_sale_proceeds + additional_cash_int - cash_reserve_int)
    return _ValidatedSaleWaterfall(
        clean=clean,
        sale_price=sale_price_int,
        mortgage_payoff=payoff_int,
        selling_costs=selling_costs_int,
        gross_equity=gross_equity,
        current_equity_percent=current_equity_percent,
        net_sale_proceeds=net_sale_proceeds,
        additional_cash=additional_cash_int,
        cash_reserve_target=cash_reserve_int,
        deployable_cash=deployable_cash,
    )


def _buyer_closing_costs(home_price: float, buyer_closing_cost_percent: float) -> int:
    if home_price <= 0.0 or buyer_closing_cost_percent == 0.0:
        return 0
    raw = home_price * buyer_closing_cost_percent / 100.0
    if not math.isfinite(raw):
        raise ValueError("Inputs produce non-finite buyer closing costs")
    return round(raw)


def _proceeds_assumptions_for_price(
    price: float,
    clean_base: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> LoanAssumptions:
    buy_costs = _buyer_closing_costs(round(price), buyer_closing_cost_percent)
    available = max(0, deployable_cash - buy_costs)
    down_payment = float(available)
    if clean_base.loan_type is LoanType.VA and clean_base.va_fee_mode is VaFeeMode.UPFRONT:
        down_payment = down_payment_after_fee(price, available, clean_base.va_use)
    return replace(
        clean_base,
        down_payment=down_payment,
        down_payment_unit=DownPaymentUnit.DOLLARS,
    )


def _coupled_monthly_total(
    price: int,
    clean_base: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> float:
    if price <= 0:
        return 0.0
    effective = _proceeds_assumptions_for_price(
        price, clean_base, deployable_cash, buyer_closing_cost_percent
    )
    return calculate_monthly_breakdown_unchecked(price, effective).total


def _solve_coupled_raw_price(
    net_budget: float,
    non_loan_rate: float,
    loan_rate: float,
    deployable_cash: int,
    closing_fraction: float,
) -> float:
    cash_price_limit = deployable_cash / (1.0 + closing_fraction)
    cash_only_threshold = non_loan_rate * cash_price_limit
    if net_budget < cash_only_threshold:
        return net_budget / non_loan_rate
    if (
        deployable_cash > 0
        and closing_fraction * net_budget
        <= (non_loan_rate + loan_rate) * deployable_cash
    ):
        return (net_budget + loan_rate * deployable_cash) / (
            non_loan_rate + (1.0 + closing_fraction) * loan_rate
        )
    return net_budget / (non_loan_rate + loan_rate)


def _max_home_price_with_sale_proceeds(
    budget: float,
    clean_base: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> int:
    if clean_base.loan_type is LoanType.FHA:
        return max_fha_price(
            budget,
            lambda price: _proceeds_assumptions_for_price(
                price, clean_base, deployable_cash, buyer_closing_cost_percent
            ),
        )
    if clean_base.loan_type is LoanType.VA:
        return max_va_price(
            budget,
            lambda price: _coupled_monthly_total(price, clean_base, deployable_cash, buyer_closing_cost_percent),
        )
    loan_rate = loan_payment_factor_unchecked(clean_base)
    net_budget = budget - clean_base.hoa_monthly
    if net_budget < 0.0:
        return 0

    non_loan_rate = (
        clean_base.property_tax / 1200.0 + clean_base.house_insurance / 1200.0
    )
    closing_fraction = buyer_closing_cost_percent / 100.0

    if net_budget == 0.0:
        if non_loan_rate > 0.0:
            return 0
        raw_price = deployable_cash / (1.0 + closing_fraction)
    else:
        raw_price = _solve_coupled_raw_price(
            net_budget, non_loan_rate, loan_rate, deployable_cash, closing_fraction
        )

    if not math.isfinite(raw_price):
        raise ValueError("Inputs produce a non-finite home price")

    return refine_max_whole_dollar(
        math.floor(raw_price),
        lambda price: _coupled_monthly_total(
            price, clean_base, deployable_cash, buyer_closing_cost_percent
        )
        <= budget,
    )


def _round_sale_dollar_down_payment_to_tenths(
    down_payment_dollars: int,
    home_price: int,
) -> int | float:
    if down_payment_dollars >= home_price:
        return 100
    if down_payment_dollars * 100 < RECOMMENDED_DOWN_PAYMENT_PERCENT * home_price:
        floored_tenths = (down_payment_dollars * 1000) // home_price
        return compact_percent(floored_tenths / 10.0)
    return compact_percent(round(down_payment_dollars * 100.0 / home_price, 1))


def _compute_sale_down_payment_percent(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    down_payment_source: DownPaymentSource,
) -> int | float | None:
    if mortgage.home_price <= 0:
        return None
    if assumptions.loan_type is LoanType.VA:
        return calculate_down_payment_percent(assumptions, mortgage.home_price)
    if (
        down_payment_source is DownPaymentSource.CUSTOM
        and assumptions.down_payment_unit is DownPaymentUnit.PERCENT
    ):
        return compact_percent(assumptions.down_payment)
    return _round_sale_dollar_down_payment_to_tenths(
        mortgage.down_payment_amount, mortgage.home_price
    )


def _cash_needed_for_percent_price(
    price: int,
    assumptions: LoanAssumptions,
    buyer_closing_cost_percent: float,
) -> int:
    loan_principal = round(loan_amount(price, assumptions))
    down_payment_amount = price - loan_principal
    return down_payment_amount + _buyer_closing_costs(price, buyer_closing_cost_percent)


def _is_cash_limit_applicable(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    waterfall: _ValidatedSaleWaterfall,
    ending_cash: int,
) -> bool:
    return (
        mortgage.mode is CalculatorMode.AFFORDABILITY
        and waterfall.clean.down_payment_source is DownPaymentSource.CUSTOM
        and assumptions.down_payment_unit is DownPaymentUnit.PERCENT
        and mortgage.home_price > 0
        and ending_cash < waterfall.cash_reserve_target
    )


def _compute_cash_limited_max_price(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    waterfall: _ValidatedSaleWaterfall,
    ending_cash: int,
) -> int | None:
    if not _is_cash_limit_applicable(mortgage, assumptions, waterfall, ending_cash):
        return None

    dp_pct = assumptions.down_payment
    buy_pct = waterfall.clean.buyer_closing_cost_percent
    if mortgage.va and mortgage.va.mode is VaFeeMode.UPFRONT:
        return max_va_price(
            waterfall.deployable_cash,
            lambda price: va_fee_for_price(price, assumptions).down_payment_plus_upfront_fee
            + _buyer_closing_costs(price, buy_pct),
        )
    total_fraction = (dp_pct + buy_pct) / 100.0
    if total_fraction <= 0.0:
        return None
    if waterfall.deployable_cash <= 0:
        return 0

    raw_limit = waterfall.deployable_cash / total_fraction
    if not math.isfinite(raw_limit):
        return None

    candidate = refine_max_whole_dollar(
        math.floor(raw_limit),
        lambda price: _cash_needed_for_percent_price(price, assumptions, buy_pct)
        <= waterfall.deployable_cash,
    )
    return candidate if candidate < mortgage.home_price else None


@dataclass(frozen=True)
class _PaymentComparison:
    current_monthly_payment: int | None = None
    monthly_payment_delta: int | None = None
    annual_payment_delta: int | None = None
    cash_flow_breakeven_months: int | None = None


def _compute_payment_comparison(
    monthly_payment: int,
    current_monthly_payment: float | None,
    cash_transaction_costs: int,
) -> _PaymentComparison:
    if current_monthly_payment is None:
        return _PaymentComparison()
    current_monthly_int = round(current_monthly_payment)
    monthly_delta = monthly_payment - current_monthly_int
    monthly_savings = -monthly_delta
    breakeven_months = (
        math.ceil(cash_transaction_costs / monthly_savings)
        if monthly_savings > 0 and cash_transaction_costs > 0
        else None
    )
    return _PaymentComparison(
        current_monthly_payment=current_monthly_int,
        monthly_payment_delta=monthly_delta,
        annual_payment_delta=monthly_delta * 12,
        cash_flow_breakeven_months=breakeven_months,
    )


def _build_home_sale_summary(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    waterfall: _ValidatedSaleWaterfall,
) -> HomeSaleSummary:
    buyer_closing_costs = _buyer_closing_costs(
        mortgage.home_price, waterfall.clean.buyer_closing_cost_percent
    )
    total_cash_to_close = mortgage.down_payment_amount + buyer_closing_costs
    cash_transaction_costs = waterfall.selling_costs + buyer_closing_costs
    total_transaction_costs = cash_transaction_costs
    if mortgage.va:
        total_transaction_costs += round(mortgage.va.amount)
        if mortgage.va.mode is VaFeeMode.UPFRONT:
            total_cash_to_close = round(mortgage.va.down_payment_plus_upfront_fee) + buyer_closing_costs
            cash_transaction_costs = total_transaction_costs
    ending_cash = (
        waterfall.net_sale_proceeds + waterfall.additional_cash - total_cash_to_close
    )
    cash_left_after_closing = max(0, ending_cash)
    comparison = _compute_payment_comparison(
        mortgage.monthly_payment,
        waterfall.clean.current_monthly_payment,
        cash_transaction_costs,
    )
    down_payment_percent = _compute_sale_down_payment_percent(
        mortgage, assumptions, waterfall.clean.down_payment_source
    )
    cash_limited_max_price = _compute_cash_limited_max_price(
        mortgage, assumptions, waterfall, ending_cash
    )
    return HomeSaleSummary(
        down_payment_source=waterfall.clean.down_payment_source,
        sale_price=waterfall.sale_price,
        mortgage_payoff=waterfall.mortgage_payoff,
        selling_cost_percent=waterfall.clean.selling_cost_percent,
        selling_costs=waterfall.selling_costs,
        gross_equity=waterfall.gross_equity,
        current_equity_percent=waterfall.current_equity_percent,
        net_sale_proceeds=waterfall.net_sale_proceeds,
        additional_cash=waterfall.additional_cash,
        cash_reserve_target=waterfall.cash_reserve_target,
        buyer_closing_cost_percent=waterfall.clean.buyer_closing_cost_percent,
        buyer_closing_costs=buyer_closing_costs,
        down_payment_applied=mortgage.down_payment_amount,
        down_payment_percent=down_payment_percent,
        total_cash_to_close=total_cash_to_close,
        ending_cash=ending_cash,
        cash_left_after_closing=cash_left_after_closing,
        cash_shortfall=max(0, -ending_cash),
        reserve_shortfall=max(
            0, waterfall.cash_reserve_target - cash_left_after_closing
        ),
        excess_cash_above_reserve=max(0, ending_cash - waterfall.cash_reserve_target),
        total_transaction_costs=total_transaction_costs,
        mortgage_balance_delta=mortgage.total_loan_principal
        - waterfall.mortgage_payoff,
        current_monthly_payment=comparison.current_monthly_payment,
        monthly_payment_delta=comparison.monthly_payment_delta,
        annual_payment_delta=comparison.annual_payment_delta,
        cash_flow_breakeven_months=comparison.cash_flow_breakeven_months,
        cash_limited_max_price=cash_limited_max_price,
    )


def _normalize_base_assumptions(
    assumptions: LoanAssumptions,
    source: DownPaymentSource,
) -> LoanAssumptions:
    if source is DownPaymentSource.CUSTOM:
        return normalize_assumptions(assumptions)
    return normalize_assumptions(
        replace(
            assumptions, down_payment=0.0, down_payment_unit=DownPaymentUnit.DOLLARS
        )
    )


def calculate_sell_and_buy_payment(
    home_price: float,
    assumptions: LoanAssumptions,
    home_sale: HomeSaleAssumptions,
) -> SellAndBuyResult:
    price = validate_non_negative(home_price, "home_price")
    waterfall = _validate_home_sale(home_sale)
    clean_base = _normalize_base_assumptions(
        assumptions, waterfall.clean.down_payment_source
    )

    if waterfall.clean.down_payment_source is DownPaymentSource.CUSTOM:
        effective = clean_base
    else:
        effective = _proceeds_assumptions_for_price(
            price,
            clean_base,
            waterfall.deployable_cash,
            waterfall.clean.buyer_closing_cost_percent,
        )

    mortgage = build_mortgage_result(CalculatorMode.PAYMENT, price, effective)
    summary = _build_home_sale_summary(mortgage, effective, waterfall)
    return SellAndBuyResult(
        mortgage=mortgage,
        effective_assumptions=effective,
        home_sale=summary,
    )


def calculate_sell_and_buy_affordability(
    monthly_budget: float,
    assumptions: LoanAssumptions,
    home_sale: HomeSaleAssumptions,
) -> SellAndBuyResult:
    budget = validate_non_negative(monthly_budget, "monthly_budget")
    waterfall = _validate_home_sale(home_sale)
    clean_base = _normalize_base_assumptions(
        assumptions, waterfall.clean.down_payment_source
    )

    if waterfall.clean.down_payment_source is DownPaymentSource.CUSTOM:
        max_price = calculate_max_home_price_unchecked(budget, clean_base)
        effective = clean_base
    else:
        max_price = _max_home_price_with_sale_proceeds(
            budget,
            clean_base,
            waterfall.deployable_cash,
            waterfall.clean.buyer_closing_cost_percent,
        )
        effective = _proceeds_assumptions_for_price(
            max_price,
            clean_base,
            waterfall.deployable_cash,
            waterfall.clean.buyer_closing_cost_percent,
        )

    mortgage = build_mortgage_result(CalculatorMode.AFFORDABILITY, max_price, effective)
    summary = _build_home_sale_summary(mortgage, effective, waterfall)
    return SellAndBuyResult(
        mortgage=mortgage,
        effective_assumptions=effective,
        home_sale=summary,
    )
