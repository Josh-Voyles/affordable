from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
import math
import re
from typing import NotRequired, TypedDict, TypeVar

from models.amortization import AmortizationSchedule, AmortizationScheduleDict
from models.fha import MIN_DOWN_PERCENT, FhaInsurance, FhaInsuranceDict
from models.mortgage import (
    DEFAULT_BUYER_CLOSING_COST_PERCENT,
    AnnualCostUnit,
    CalculatorMode,
    CashToClose,
    CashToCloseDict,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MonthlyBreakdownShares,
    MonthlyBreakdownSharesDict,
    RoundedMonthlyBreakdown,
    RoundedMonthlyBreakdownDict,
)
from models.pmi import PmiGuidance, PmiGuidanceDict
from models.scenario import evaluate_scenario
from models.sell_and_buy import (
    DEFAULT_SELLING_COST_PERCENT,
    DownPaymentSource,
    HomeSaleAssumptions,
    HomeSaleSummary,
    HomeSaleSummaryDict,
)
from models.va import FundingFee, FundingFeeDict, VaFeeMode, VaUse

NUMERIC_INPUT_PATTERN = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
ALLOWED_LOAN_TERMS: tuple[int, ...] = (30, 15)
PMI_WARNING_MESSAGE = (
    "Private Mortgage Insurance is typically required for conventional loans "
    "with down payments less than 20%."
)

_E = TypeVar("_E", bound=Enum)


class ValidationError(ValueError):
    """Raised when a client supplies invalid calculator input."""


class CalculationPayloadDict(TypedDict):
    mode: str
    home_price: int
    monthly_payment: int
    monthly_breakdown: RoundedMonthlyBreakdownDict
    monthly_breakdown_shares: MonthlyBreakdownSharesDict
    total_loan_cost: int
    total_principal: int
    total_interest: int
    down_payment_percent: int | float | None
    down_payment_label: str
    pmi_warning: str | None
    pmi_guidance: PmiGuidanceDict | None
    down_payment_unit: str
    down_payment_amount: int
    loan_type: str
    property_tax_unit: str
    house_insurance_unit: str
    cash_to_close: CashToCloseDict
    amortization: AmortizationScheduleDict | None
    home_sale: HomeSaleSummaryDict | None
    fha: NotRequired[FhaInsuranceDict | None]
    va: NotRequired[FundingFeeDict | None]


@dataclass(frozen=True)
class FormDefaults:
    """Placeholder default values applied when an input field is left blank."""

    monthly_payment: float = 3000.0
    down_payment: float = 0.0
    interest_rate: float = 6.125
    loan_term: int = 30
    hoa_monthly: float = 350.0
    property_tax: float = 0.74
    property_tax_dollars: float = 0.0
    pmi: float = 0.0
    house_insurance: float = 0.74
    house_insurance_dollars: float = 0.0
    home_price: float = 425000.0
    down_payment_percent: float = 0.0
    selling_cost_percent: float = DEFAULT_SELLING_COST_PERCENT
    buyer_closing_cost_percent: float = DEFAULT_BUYER_CLOSING_COST_PERCENT


@dataclass(frozen=True)
class CalculationPayload:
    mode: CalculatorMode
    home_price: int
    monthly_payment: int
    monthly_breakdown: RoundedMonthlyBreakdown
    total_loan_cost: int
    total_principal: int
    total_interest: int
    down_payment_percent: int | float | None
    pmi_warning: str | None
    down_payment_unit: DownPaymentUnit
    down_payment_amount: int
    loan_type: LoanType
    property_tax_unit: AnnualCostUnit = AnnualCostUnit.PERCENT
    house_insurance_unit: AnnualCostUnit = AnnualCostUnit.PERCENT
    cash_to_close: CashToClose = field(default_factory=CashToClose)
    monthly_breakdown_shares: MonthlyBreakdownShares = field(
        default_factory=MonthlyBreakdownShares
    )
    amortization: AmortizationSchedule | None = None
    home_sale: HomeSaleSummary | None = None
    fha: FhaInsurance | None = None
    va: FundingFee | None = None
    pmi_guidance: PmiGuidance | None = None

    @property
    def down_payment_label(self) -> str:
        if self.down_payment_percent is None:
            return "-"
        if self.home_sale is not None or self.fha or self.va:
            return (
                f"Down Payment: ${self.down_payment_amount:,} "
                f"({self.down_payment_percent}%)"
            )
        if self.down_payment_unit is DownPaymentUnit.PERCENT:
            return f"Down Payment: ${self.down_payment_amount:,}"
        return f"Down Payment: {self.down_payment_percent}%"

    def to_dict(self) -> CalculationPayloadDict:
        payload: CalculationPayloadDict = {
            "mode": self.mode.value,
            "home_price": self.home_price,
            "monthly_payment": self.monthly_payment,
            "monthly_breakdown": self.monthly_breakdown.to_dict(),
            "monthly_breakdown_shares": self.monthly_breakdown_shares.to_dict(),
            "total_loan_cost": self.total_loan_cost,
            "total_principal": self.total_principal,
            "total_interest": self.total_interest,
            "down_payment_percent": self.down_payment_percent,
            "down_payment_label": self.down_payment_label,
            "pmi_warning": self.pmi_warning,
            "pmi_guidance": self.pmi_guidance.to_dict() if self.pmi_guidance else None,
            "down_payment_unit": self.down_payment_unit.value,
            "down_payment_amount": self.down_payment_amount,
            "loan_type": self.loan_type.value,
            "property_tax_unit": self.property_tax_unit.value,
            "house_insurance_unit": self.house_insurance_unit.value,
            "cash_to_close": self.cash_to_close.to_dict(),
            "amortization": self.amortization.to_dict() if self.amortization else None,
            "home_sale": self.home_sale.to_dict() if self.home_sale else None,
        }
        if self.loan_type is LoanType.FHA:
            payload["fha"] = self.fha.to_dict() if self.fha else None
            payload["monthly_breakdown"]["fha_mip"] = self.monthly_breakdown.fha_mip
            payload["monthly_breakdown_shares"]["fha_mip"] = self.monthly_breakdown_shares.fha_mip
        if self.loan_type is LoanType.VA:
            payload["va"] = self.va.to_dict() if self.va else None
        return payload


def reject_json_constant(token: str) -> object:
    raise ValueError(f"Invalid JSON constant: {token}")


def _parse_enum(
    raw: object,
    enum_cls: type[_E],
    default: _E,
    error_message: str,
) -> _E:
    if raw is None:
        return default
    if isinstance(raw, enum_cls):
        return raw
    if isinstance(raw, str):
        try:
            return enum_cls(raw.strip())
        except ValueError:
            pass
    raise ValidationError(error_message)


def _validate_numeric_value(raw: int | float, label: str) -> float:
    try:
        value = float(raw)
    except OverflowError as exc:
        raise ValidationError(
            f"{label} must be a finite non-negative number."
        ) from exc
    if not math.isfinite(value) or value < 0.0:
        raise ValidationError(f"{label} must be a finite non-negative number.")
    return 0.0 if value == 0.0 else value


def _parse_number_text(raw: str, default: float, label: str) -> float:
    text = raw.strip()
    if not text:
        return default
    if not NUMERIC_INPUT_PATTERN.match(text):
        raise ValidationError(f"{label} must be a non-negative number.")
    value = float(text)
    if not math.isfinite(value):
        raise ValidationError(f"{label} must be a finite non-negative number.")
    return 0.0 if value == 0.0 else value


def _parse_number(raw: object, default: float, label: str) -> float:
    if raw is None:
        return default
    if isinstance(raw, bool):
        raise ValidationError(f"{label} must be a non-negative number.")
    if isinstance(raw, (int, float)):
        return _validate_numeric_value(raw, label)
    if isinstance(raw, str):
        return _parse_number_text(raw, default, label)
    raise ValidationError(f"{label} must be a non-negative number.")


def _coerce_loan_term(raw: object) -> int | None:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return ALLOWED_LOAN_TERMS[0]
        return int(text) if text.isdigit() else None
    return None


def _parse_loan_term(raw: object) -> int:
    if raw is None:
        return ALLOWED_LOAN_TERMS[0]
    term = _coerce_loan_term(raw)
    if term in ALLOWED_LOAN_TERMS:
        return term
    allowed = ", ".join(str(option) for option in ALLOWED_LOAN_TERMS)
    raise ValidationError(f"Loan Term must be one of: {allowed}.")


def _parse_optional_number(raw: object, label: str) -> float | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    return _parse_number(raw, 0.0, label)


def _parse_required_number(
    raw: object,
    label: str,
    missing_message: str,
) -> float:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise ValidationError(missing_message)
    return _parse_number(raw, 0.0, label)


def _parse_home_sale(
    raw: object,
    defaults: FormDefaults,
) -> HomeSaleAssumptions | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValidationError("Home sale details must be a JSON object.")
    down_payment_source = _parse_enum(
        raw.get("down_payment_source"),
        DownPaymentSource,
        DownPaymentSource.SALE_PROCEEDS,
        "Down payment source must be 'sale_proceeds' or 'custom'.",
    )
    sale_price = _parse_required_number(
        raw.get("sale_price"),
        "Expected Sale Price",
        "Enter an Expected Sale Price (or turn off Selling a Current Home).",
    )
    return HomeSaleAssumptions(
        sale_price=sale_price,
        mortgage_payoff=_parse_number(
            raw.get("mortgage_payoff"), 0.0, "Mortgage Payoff"
        ),
        selling_cost_percent=_parse_number(
            raw.get("selling_cost_percent"),
            defaults.selling_cost_percent,
            "Selling Costs",
        ),
        additional_cash=_parse_number(
            raw.get("additional_cash"), 0.0, "Additional Cash"
        ),
        cash_reserve=_parse_number(raw.get("cash_reserve"), 0.0, "Cash to Keep"),
        current_monthly_payment=_parse_optional_number(
            raw.get("current_monthly_payment"), "Current Monthly Payment"
        ),
        down_payment_source=down_payment_source,
    )


def _parse_down_payment(
    data: Mapping[str, object],
    defaults: FormDefaults,
    loan_type: LoanType,
    *,
    ignore_down_payment: bool,
) -> tuple[DownPaymentUnit, float]:
    if ignore_down_payment:
        return DownPaymentUnit.DOLLARS, 0.0
    unit = _parse_enum(
        data.get("down_payment_unit"),
        DownPaymentUnit,
        DownPaymentUnit.DOLLARS,
        "Down payment unit must be 'dollars' or 'percent'.",
    )
    if loan_type is LoanType.FHA:
        amount = _parse_optional_number(data.get("down_payment"), "Down Payment")
        return (DownPaymentUnit.PERCENT, MIN_DOWN_PERCENT) if amount is None else (unit, amount)
    default_value = (
        defaults.down_payment_percent
        if unit is DownPaymentUnit.PERCENT
        else defaults.down_payment
    )
    amount = _parse_number(data.get("down_payment"), default_value, "Down Payment")
    return unit, amount


@dataclass(frozen=True)
class _AnnualCostSpec:
    value_key: str
    unit_key: str
    percent_default: float
    dollars_default: float
    label: str


def _parse_annual_cost(
    data: Mapping[str, object],
    spec: _AnnualCostSpec,
) -> tuple[AnnualCostUnit, float]:
    unit = _parse_enum(
        data.get(spec.unit_key),
        AnnualCostUnit,
        AnnualCostUnit.PERCENT,
        f"{spec.label} unit must be 'percent' or 'dollars'.",
    )
    default_value = (
        spec.dollars_default if unit is AnnualCostUnit.DOLLARS else spec.percent_default
    )
    return unit, _parse_number(data.get(spec.value_key), default_value, spec.label)


def _parse_buyer_closing_cost_percent(
    data: Mapping[str, object],
    defaults: FormDefaults,
) -> float:
    raw = data.get("buyer_closing_cost_percent")
    if raw is None:
        raw_home_sale = data.get("home_sale")
        if isinstance(raw_home_sale, Mapping):
            raw = raw_home_sale.get("buyer_closing_cost_percent")
    return _parse_number(
        raw,
        defaults.buyer_closing_cost_percent,
        "Buyer Closing Costs",
    )


def _parse_assumptions(
    data: Mapping[str, object],
    defaults: FormDefaults,
    *,
    ignore_down_payment: bool = False,
) -> LoanAssumptions:
    loan_type = _parse_enum(
        data.get("loan_type"),
        LoanType,
        LoanType.CONVENTIONAL,
        "Loan type must be 'conventional', 'va', or 'fha'.",
    )
    down_payment_unit, down_payment = _parse_down_payment(
        data, defaults, loan_type, ignore_down_payment=ignore_down_payment
    )
    property_tax_unit, property_tax = _parse_annual_cost(
        data,
        _AnnualCostSpec(
            "property_tax",
            "property_tax_unit",
            defaults.property_tax,
            defaults.property_tax_dollars,
            "Property Tax",
        ),
    )
    house_insurance_unit, house_insurance = _parse_annual_cost(
        data,
        _AnnualCostSpec(
            "house_insurance",
            "house_insurance_unit",
            defaults.house_insurance,
            defaults.house_insurance_dollars,
            "Homeowner's Insurance",
        ),
    )
    pmi = (
        _parse_number(data.get("pmi"), defaults.pmi, "Private Mortgage Insurance")
        if loan_type.allows_pmi
        else 0.0
    )
    va = data if loan_type is LoanType.VA else {}
    return LoanAssumptions(
        down_payment=down_payment,
        interest_rate=_parse_number(
            data.get("interest_rate"), defaults.interest_rate, "Interest Rate"
        ),
        loan_term=float(_parse_loan_term(data.get("loan_term"))),
        hoa_monthly=_parse_number(
            data.get("hoa_monthly"), defaults.hoa_monthly, "Expected HOA"
        ),
        property_tax=property_tax,
        house_insurance=house_insurance,
        pmi=pmi,
        down_payment_unit=down_payment_unit,
        loan_type=loan_type,
        va_fee_mode=_parse_enum(
            va.get("va_fee_mode"), VaFeeMode, VaFeeMode.FINANCED,
            "VA funding fee must be 'financed', 'upfront', or 'exempt'.",
        ),
        va_use=_parse_enum(
            va.get("va_use"), VaUse, VaUse.FIRST, "VA loan use must be 'first' or 'subsequent'.",
        ),
        property_tax_unit=property_tax_unit,
        house_insurance_unit=house_insurance_unit,
        buyer_closing_cost_percent=_parse_buyer_closing_cost_percent(data, defaults),
    )


def _parse_primary_value(
    mode: CalculatorMode,
    data: Mapping[str, object],
    defaults: FormDefaults,
) -> float:
    if mode is CalculatorMode.PAYMENT:
        return _parse_number(
            data.get("home_price"), defaults.home_price, "Home Price"
        )
    return _parse_number(
        data.get("monthly_payment"),
        defaults.monthly_payment,
        "Desired Monthly Payment",
    )


def calculate_payload(
    data: Mapping[str, object],
    defaults: FormDefaults = FormDefaults(),
) -> CalculationPayload:
    mode = _parse_enum(
        data.get("mode"),
        CalculatorMode,
        CalculatorMode.AFFORDABILITY,
        "Mode must be 'affordability' or 'payment'.",
    )
    home_sale_input = _parse_home_sale(data.get("home_sale"), defaults)
    ignore_down_payment = (
        home_sale_input is not None
        and home_sale_input.down_payment_source is DownPaymentSource.SALE_PROCEEDS
    )
    assumptions = _parse_assumptions(
        data, defaults, ignore_down_payment=ignore_down_payment
    )
    primary_value = _parse_primary_value(mode, data, defaults)
    extra_monthly_principal = _parse_number(
        data.get("extra_monthly_principal"),
        0.0,
        "Extra Monthly Principal",
    )
    try:
        scenario = evaluate_scenario(
            mode,
            primary_value,
            assumptions,
            home_sale=home_sale_input,
            extra_monthly_principal=extra_monthly_principal,
        )
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    except OverflowError as exc:
        raise ValidationError("Inputs exceed the supported numeric range.") from exc

    mortgage = scenario.mortgage
    pmi_warning = PMI_WARNING_MESSAGE if scenario.pmi_warning_applicable else None
    return CalculationPayload(
        mode=scenario.mode,
        home_price=mortgage.home_price,
        monthly_payment=mortgage.monthly_payment,
        monthly_breakdown=mortgage.monthly_breakdown,
        monthly_breakdown_shares=scenario.monthly_breakdown_shares,
        total_loan_cost=mortgage.total_loan_cost,
        total_principal=mortgage.total_loan_principal,
        total_interest=mortgage.total_loan_interest,
        down_payment_percent=scenario.down_payment_percent,
        pmi_warning=pmi_warning,
        down_payment_unit=scenario.effective_assumptions.down_payment_unit,
        down_payment_amount=mortgage.down_payment_amount,
        loan_type=scenario.effective_assumptions.loan_type,
        property_tax_unit=scenario.effective_assumptions.property_tax_unit,
        house_insurance_unit=scenario.effective_assumptions.house_insurance_unit,
        cash_to_close=scenario.cash_to_close,
        amortization=scenario.amortization,
        home_sale=scenario.home_sale,
        fha=mortgage.fha,
        va=mortgage.va,
        pmi_guidance=scenario.pmi_guidance,
    )
