"""Temporary compatibility shim re-exporting decomposed mortgage and amortization APIs."""

from __future__ import annotations

from models.amortization import (
    AcceleratedPayoff,
    AmortizationPoint,
    AmortizationSchedule,
    PmiDropoff,
    calculate_amortization_schedule,
)
from models.mortgage import (
    RECOMMENDED_DOWN_PAYMENT_PERCENT,
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MonthlyBreakdown,
    MonthlyBreakdownShares,
    MortgageResult,
    RoundedMonthlyBreakdown,
    calculate_affordability,
    calculate_down_payment_percent,
    calculate_max_home_price,
    calculate_monthly_breakdown,
    calculate_monthly_breakdown_shares,
    calculate_monthly_payment,
    is_pmi_warning_applicable,
    loan_payment_factor,
    round_monthly_breakdown,
)

__all__ = [
    "AcceleratedPayoff",
    "AmortizationPoint",
    "AmortizationSchedule",
    "CalculatorMode",
    "DownPaymentUnit",
    "LoanAssumptions",
    "LoanType",
    "MonthlyBreakdown",
    "MonthlyBreakdownShares",
    "MortgageResult",
    "PmiDropoff",
    "RECOMMENDED_DOWN_PAYMENT_PERCENT",
    "RoundedMonthlyBreakdown",
    "calculate_affordability",
    "calculate_amortization_schedule",
    "calculate_down_payment_percent",
    "calculate_max_home_price",
    "calculate_monthly_breakdown",
    "calculate_monthly_breakdown_shares",
    "calculate_monthly_payment",
    "is_pmi_warning_applicable",
    "loan_payment_factor",
    "round_monthly_breakdown",
]
