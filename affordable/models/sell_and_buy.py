"""Sell-and-buy home transition calculations built on the core mortgage model."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from enum import Enum

from models.affordability_calculator import (
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    MortgageResult,
    calculate_affordability,
    calculate_monthly_breakdown,
    calculate_monthly_payment,
    loan_payment_factor,
)

_MAX_BOUNDARY_GUARD_STEPS = 16


class DownPaymentSource(str, Enum):
    """Strategy used to fund the down payment when selling a current home."""

    SALE_PROCEEDS = "sale_proceeds"
    CUSTOM = "custom"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class HomeSaleAssumptions:
    """Assumptions for selling a current home and funding a new purchase."""

    sale_price: float
    mortgage_payoff: float = 0.0
    selling_cost_percent: float = 7.0
    buyer_closing_cost_percent: float = 3.0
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

    def to_dict(self) -> dict[str, object]:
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
    """Combined new-home mortgage result, effective assumptions, and sale summary."""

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


def _validate_non_negative(value: float, name: str) -> float:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a finite non-negative number")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0:
        raise ValueError(f"{name} must be a finite non-negative number")
    return 0.0 if numeric == 0.0 else numeric


def _validate_home_sale(home_sale: HomeSaleAssumptions) -> _ValidatedSaleWaterfall:
    if not isinstance(home_sale.down_payment_source, DownPaymentSource):
        raise TypeError("down_payment_source must be a DownPaymentSource")
    sale_price = _validate_non_negative(home_sale.sale_price, "sale_price")
    mortgage_payoff = _validate_non_negative(
        home_sale.mortgage_payoff, "mortgage_payoff"
    )
    selling_cost_percent = _validate_non_negative(
        home_sale.selling_cost_percent, "selling_cost_percent"
    )
    if selling_cost_percent > 100.0:
        raise ValueError("Selling Costs percentage must be between 0 and 100.")
    buyer_closing_cost_percent = _validate_non_negative(
        home_sale.buyer_closing_cost_percent, "buyer_closing_cost_percent"
    )
    if buyer_closing_cost_percent >= 100.0:
        raise ValueError("Buyer Closing Costs percentage must be less than 100.")
    additional_cash = _validate_non_negative(
        home_sale.additional_cash, "additional_cash"
    )
    cash_reserve = _validate_non_negative(home_sale.cash_reserve, "cash_reserve")
    current_monthly = (
        None
        if home_sale.current_monthly_payment is None
        else _validate_non_negative(
            home_sale.current_monthly_payment, "current_monthly_payment"
        )
    )

    raw_selling_costs = sale_price * selling_cost_percent / 100.0
    if not math.isfinite(raw_selling_costs):
        raise ValueError("Inputs produce non-finite selling costs")

    sale_price_int = round(sale_price)
    payoff_int = round(mortgage_payoff)
    selling_costs_int = round(raw_selling_costs)
    gross_equity = sale_price_int - payoff_int
    current_equity_percent = (
        None
        if sale_price_int <= 0
        else round(gross_equity * 100.0 / sale_price_int, 1)
    )
    net_sale_proceeds = sale_price_int - payoff_int - selling_costs_int
    additional_cash_int = round(additional_cash)
    cash_reserve_int = round(cash_reserve)
    deployable_cash = max(0, net_sale_proceeds + additional_cash_int - cash_reserve_int)

    clean = HomeSaleAssumptions(
        sale_price=sale_price,
        mortgage_payoff=mortgage_payoff,
        selling_cost_percent=selling_cost_percent,
        buyer_closing_cost_percent=buyer_closing_cost_percent,
        additional_cash=additional_cash,
        cash_reserve=cash_reserve,
        current_monthly_payment=current_monthly,
        down_payment_source=home_sale.down_payment_source,
    )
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


def _next_down(candidate: int) -> int:
    if float(candidate - 1) != float(candidate):
        return candidate - 1
    return max(0, math.floor(math.nextafter(float(candidate), 0.0)))


def _proceeds_assumptions_for_price(
    price: float,
    base: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> LoanAssumptions:
    buy_costs = _buyer_closing_costs(round(price), buyer_closing_cost_percent)
    down_payment = max(0, deployable_cash - buy_costs)
    return replace(
        base,
        down_payment=float(down_payment),
        down_payment_unit=DownPaymentUnit.DOLLARS,
    )


def _coupled_monthly_total(
    price: int,
    base: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> float:
    if price <= 0:
        return 0.0
    effective = _proceeds_assumptions_for_price(
        price, base, deployable_cash, buyer_closing_cost_percent
    )
    return calculate_monthly_breakdown(price, effective).total


def _adjust_coupled_price_boundary(
    candidate: int,
    monthly_budget: float,
    base: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> int:
    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if (
            candidate == 0
            or _coupled_monthly_total(
                candidate, base, deployable_cash, buyer_closing_cost_percent
            )
            <= monthly_budget
        ):
            break
        candidate = _next_down(candidate)

    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if float(candidate + 1) == float(candidate):
            break
        if (
            _coupled_monthly_total(
                candidate + 1, base, deployable_cash, buyer_closing_cost_percent
            )
            <= monthly_budget
        ):
            candidate += 1
        else:
            break

    return candidate


def _max_home_price_with_sale_proceeds(
    monthly_budget: float,
    assumptions: LoanAssumptions,
    deployable_cash: int,
    buyer_closing_cost_percent: float,
) -> int:
    budget = _validate_non_negative(monthly_budget, "monthly_budget")
    base = replace(
        assumptions, down_payment=0.0, down_payment_unit=DownPaymentUnit.DOLLARS
    )
    loan_rate = loan_payment_factor(base)
    net_budget = budget - base.hoa_monthly
    if net_budget < 0.0:
        return 0

    non_loan_rate = base.property_tax / 1200.0 + base.house_insurance / 1200.0
    closing_fraction = buyer_closing_cost_percent / 100.0

    if net_budget == 0.0:
        if non_loan_rate > 0.0:
            return 0
        raw_cash = deployable_cash / (1.0 + closing_fraction)
        if not math.isfinite(raw_cash):
            raise ValueError("Inputs produce a non-finite home price")
        return _adjust_coupled_price_boundary(
            max(0, math.floor(raw_cash)),
            budget,
            base,
            deployable_cash,
            buyer_closing_cost_percent,
        )

    cash_price_limit = deployable_cash / (1.0 + closing_fraction)
    cash_only_threshold = non_loan_rate * cash_price_limit
    if net_budget < cash_only_threshold:
        raw_price = net_budget / non_loan_rate
    elif (
        deployable_cash > 0
        and closing_fraction * net_budget
        <= (non_loan_rate + loan_rate) * deployable_cash
    ):
        raw_price = (net_budget + loan_rate * deployable_cash) / (
            non_loan_rate + (1.0 + closing_fraction) * loan_rate
        )
    else:
        raw_price = net_budget / (non_loan_rate + loan_rate)

    if not math.isfinite(raw_price):
        raise ValueError("Inputs produce a non-finite home price")

    return _adjust_coupled_price_boundary(
        max(0, math.floor(raw_price)),
        budget,
        base,
        deployable_cash,
        buyer_closing_cost_percent,
    )


def _compute_sale_down_payment_percent(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    down_payment_source: DownPaymentSource,
) -> int | float | None:
    if mortgage.home_price <= 0:
        return None
    if (
        down_payment_source is DownPaymentSource.CUSTOM
        and assumptions.down_payment_unit is DownPaymentUnit.PERCENT
    ):
        pct = assumptions.down_payment
        return int(pct) if pct.is_integer() else pct

    dp = mortgage.down_payment_amount
    price = mortgage.home_price
    if dp >= price:
        return 100
    if dp * 5 < price:
        floored_tenths = (dp * 1000) // price
        pct_val = floored_tenths / 10.0
        return int(pct_val) if pct_val.is_integer() else pct_val

    rounded = round(dp * 100.0 / price, 1)
    return int(rounded) if rounded.is_integer() else rounded


def _cash_needed_for_percent_price(
    price: int,
    down_payment_percent: float,
    buyer_closing_cost_percent: float,
) -> int:
    loan_principal = round(price * ((100.0 - down_payment_percent) / 100.0))
    down_payment_amount = price - loan_principal
    return down_payment_amount + _buyer_closing_costs(price, buyer_closing_cost_percent)


def _compute_cash_limited_max_price(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    waterfall: _ValidatedSaleWaterfall,
    ending_cash: int,
) -> int | None:
    if (
        mortgage.mode is not CalculatorMode.AFFORDABILITY
        or waterfall.clean.down_payment_source is not DownPaymentSource.CUSTOM
        or assumptions.down_payment_unit is not DownPaymentUnit.PERCENT
        or mortgage.home_price <= 0
        or ending_cash >= waterfall.cash_reserve_target
    ):
        return None

    dp_pct = assumptions.down_payment
    buy_pct = waterfall.clean.buyer_closing_cost_percent
    total_fraction = (dp_pct + buy_pct) / 100.0
    if total_fraction <= 0.0:
        return None
    if waterfall.deployable_cash <= 0:
        return 0

    raw_limit = waterfall.deployable_cash / total_fraction
    if not math.isfinite(raw_limit):
        return None

    candidate = max(0, math.floor(raw_limit))
    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if (
            candidate == 0
            or _cash_needed_for_percent_price(candidate, dp_pct, buy_pct)
            <= waterfall.deployable_cash
        ):
            break
        candidate = _next_down(candidate)

    for _ in range(_MAX_BOUNDARY_GUARD_STEPS):
        if float(candidate + 1) == float(candidate):
            break
        if (
            _cash_needed_for_percent_price(candidate + 1, dp_pct, buy_pct)
            <= waterfall.deployable_cash
        ):
            candidate += 1
        else:
            break

    return candidate if candidate < mortgage.home_price else None


def _build_home_sale_summary(
    mortgage: MortgageResult,
    assumptions: LoanAssumptions,
    waterfall: _ValidatedSaleWaterfall,
) -> HomeSaleSummary:
    buyer_closing_costs = _buyer_closing_costs(
        mortgage.home_price, waterfall.clean.buyer_closing_cost_percent
    )
    down_payment_applied = mortgage.down_payment_amount
    total_cash_to_close = down_payment_applied + buyer_closing_costs
    ending_cash = (
        waterfall.net_sale_proceeds + waterfall.additional_cash - total_cash_to_close
    )
    cash_left_after_closing = max(0, ending_cash)
    cash_shortfall = max(0, -ending_cash)
    reserve_shortfall = max(0, waterfall.cash_reserve_target - cash_left_after_closing)
    excess_cash_above_reserve = max(0, ending_cash - waterfall.cash_reserve_target)
    total_transaction_costs = waterfall.selling_costs + buyer_closing_costs
    mortgage_balance_delta = mortgage.total_loan_principal - waterfall.mortgage_payoff

    current_monthly_int: int | None = None
    monthly_delta: int | None = None
    annual_delta: int | None = None
    breakeven_months: int | None = None
    if waterfall.clean.current_monthly_payment is not None:
        current_monthly_int = round(waterfall.clean.current_monthly_payment)
        monthly_delta = mortgage.monthly_payment - current_monthly_int
        annual_delta = monthly_delta * 12
        if monthly_delta < 0 and total_transaction_costs > 0:
            breakeven_months = math.ceil(total_transaction_costs / -monthly_delta)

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
        down_payment_applied=down_payment_applied,
        down_payment_percent=down_payment_percent,
        total_cash_to_close=total_cash_to_close,
        ending_cash=ending_cash,
        cash_left_after_closing=cash_left_after_closing,
        cash_shortfall=cash_shortfall,
        reserve_shortfall=reserve_shortfall,
        excess_cash_above_reserve=excess_cash_above_reserve,
        total_transaction_costs=total_transaction_costs,
        mortgage_balance_delta=mortgage_balance_delta,
        current_monthly_payment=current_monthly_int,
        monthly_payment_delta=monthly_delta,
        annual_payment_delta=annual_delta,
        cash_flow_breakeven_months=breakeven_months,
        cash_limited_max_price=cash_limited_max_price,
    )


def calculate_sell_and_buy_payment(
    home_price: float,
    assumptions: LoanAssumptions,
    home_sale: HomeSaleAssumptions,
) -> SellAndBuyResult:
    """Calculate monthly payment and cash transition when selling a current home."""
    price = _validate_non_negative(home_price, "home_price")
    waterfall = _validate_home_sale(home_sale)

    if waterfall.clean.down_payment_source is DownPaymentSource.CUSTOM:
        effective = assumptions
    else:
        effective = _proceeds_assumptions_for_price(
            price,
            assumptions,
            waterfall.deployable_cash,
            waterfall.clean.buyer_closing_cost_percent,
        )

    mortgage = calculate_monthly_payment(price, effective)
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
    """Calculate maximum affordable home price and cash transition when selling a home."""
    budget = _validate_non_negative(monthly_budget, "monthly_budget")
    waterfall = _validate_home_sale(home_sale)

    if waterfall.clean.down_payment_source is DownPaymentSource.CUSTOM:
        mortgage = calculate_affordability(budget, assumptions)
        effective = assumptions
    else:
        max_price = _max_home_price_with_sale_proceeds(
            budget,
            assumptions,
            waterfall.deployable_cash,
            waterfall.clean.buyer_closing_cost_percent,
        )
        effective = _proceeds_assumptions_for_price(
            max_price,
            assumptions,
            waterfall.deployable_cash,
            waterfall.clean.buyer_closing_cost_percent,
        )
        mortgage = replace(
            calculate_monthly_payment(max_price, effective),
            mode=CalculatorMode.AFFORDABILITY,
        )

    summary = _build_home_sale_summary(mortgage, effective, waterfall)
    return SellAndBuyResult(
        mortgage=mortgage,
        effective_assumptions=effective,
        home_sale=summary,
    )
