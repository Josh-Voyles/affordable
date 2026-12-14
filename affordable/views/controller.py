"""UI-agnostic application controller for Affordable."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import math
from pathlib import Path
import re
from typing import Mapping

from models.affordability_calculator import (
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MortgageResult,
    RoundedMonthlyBreakdown,
    calculate_affordability,
    calculate_monthly_payment,
)

NUMERIC_INPUT_PATTERN = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
ALLOWED_LOAN_TERMS: tuple[int, ...] = (30, 15)
RECOMMENDED_DOWN_PAYMENT_PERCENT = 20
PMI_WARNING_MESSAGE = (
    "Private Mortgage Insurance is typically required for conventional loans "
    "with down payments less than 20%."
)
MISSING_GUIDE_MESSAGE = (
    "File Not Found: Please open an issue -> https://github.com/Josh-Voyles/affordable/issues"
)
DEFAULT_GUIDE_PATH = Path(__file__).resolve().parent.parent / "docs" / "user_guide.md"


class ValidationError(ValueError):
    """Raised when a user supplies invalid calculator input."""


@dataclass(frozen=True)
class FormDefaults:
    """Placeholder default values applied when an input field is left blank."""

    monthly_payment: float = 3000.0
    down_payment: float = 85000.0
    interest_rate: float = 6.125
    loan_term: int = 30
    hoa_monthly: float = 350.0
    property_tax: float = 0.74
    pmi: float = 0.0
    house_insurance: float = 0.74
    home_price: float = 425000.0
    down_payment_percent: float = 20.0


def _coerce_numeric_text(raw: object, key: str, default: str = "") -> str:
    if raw is None:
        return default
    if isinstance(raw, bool):
        raise ValidationError(f"Invalid value for {key}.")
    if isinstance(raw, int):
        try:
            numeric = float(raw)
        except OverflowError as exc:
            raise ValidationError(f"Invalid value for {key}.") from exc
        if not math.isfinite(numeric):
            raise ValidationError(f"Invalid value for {key}.")
        return str(raw)
    if isinstance(raw, float):
        if not math.isfinite(raw):
            raise ValidationError(f"Invalid value for {key}.")
        if raw == 0.0:
            return "0"
        return format(Decimal(str(raw)), "f")
    if isinstance(raw, str):
        return raw.strip()
    raise ValidationError(f"Invalid value for {key}.")


def _coerce_mode_text(raw: object) -> str:
    if raw is None:
        return CalculatorMode.AFFORDABILITY.value
    if isinstance(raw, CalculatorMode):
        return raw.value
    if isinstance(raw, str):
        return raw.strip()
    raise ValidationError("Invalid value for mode.")


def _coerce_down_payment_unit_text(raw: object) -> str:
    if raw is None:
        return DownPaymentUnit.DOLLARS.value
    if isinstance(raw, DownPaymentUnit):
        return raw.value
    if isinstance(raw, str):
        return raw.strip()
    raise ValidationError("Invalid value for down_payment_unit.")


def _coerce_loan_type_text(raw: object) -> str:
    if raw is None:
        return LoanType.CONVENTIONAL.value
    if isinstance(raw, LoanType):
        return raw.value
    if isinstance(raw, str):
        return raw.strip()
    raise ValidationError("Invalid value for loan_type.")


@dataclass(frozen=True)
class FormInputs:
    """Raw string inputs collected from a UI form."""

    monthly_payment: str = ""
    down_payment: str = ""
    interest_rate: str = ""
    loan_term: str = "30"
    hoa_monthly: str = ""
    property_tax: str = ""
    pmi: str = ""
    house_insurance: str = ""
    mode: str = CalculatorMode.AFFORDABILITY.value
    home_price: str = ""
    down_payment_unit: str = DownPaymentUnit.DOLLARS.value
    loan_type: str = LoanType.CONVENTIONAL.value

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> FormInputs:
        return cls(
            monthly_payment=_coerce_numeric_text(
                data.get("monthly_payment"), "monthly_payment"
            ),
            down_payment=_coerce_numeric_text(data.get("down_payment"), "down_payment"),
            interest_rate=_coerce_numeric_text(
                data.get("interest_rate"), "interest_rate"
            ),
            loan_term=_coerce_numeric_text(data.get("loan_term"), "loan_term", "30"),
            hoa_monthly=_coerce_numeric_text(data.get("hoa_monthly"), "hoa_monthly"),
            property_tax=_coerce_numeric_text(data.get("property_tax"), "property_tax"),
            pmi=_coerce_numeric_text(data.get("pmi"), "pmi"),
            house_insurance=_coerce_numeric_text(
                data.get("house_insurance"), "house_insurance"
            ),
            mode=_coerce_mode_text(data.get("mode")),
            home_price=_coerce_numeric_text(data.get("home_price"), "home_price"),
            down_payment_unit=_coerce_down_payment_unit_text(
                data.get("down_payment_unit")
            ),
            loan_type=_coerce_loan_type_text(data.get("loan_type")),
        )


@dataclass(frozen=True)
class CalculationViewModel:
    """Display state returned to any UI view."""

    mode: CalculatorMode = CalculatorMode.AFFORDABILITY
    home_price: int = 0
    monthly_payment: int = 0
    monthly_breakdown: RoundedMonthlyBreakdown = field(
        default_factory=RoundedMonthlyBreakdown
    )
    total_loan_cost: int = 0
    total_principal: int = 0
    total_interest: int = 0
    down_payment_percent: int | float | None = None
    pmi_warning: str | None = None
    down_payment_unit: DownPaymentUnit = DownPaymentUnit.DOLLARS
    down_payment_amount: int = 0
    loan_type: LoanType = LoanType.CONVENTIONAL

    @property
    def home_affordability(self) -> int:
        return self.home_price

    @property
    def down_payment_label(self) -> str:
        if self.down_payment_percent is None:
            return "-"
        if self.down_payment_unit is DownPaymentUnit.PERCENT:
            return f"Down Payment: ${self.down_payment_amount:,}"
        return f"Down Payment: {self.down_payment_percent}%"

    def to_dict(self) -> dict[str, object]:
        return {
            "mode": self.mode.value,
            "home_price": self.home_price,
            "home_affordability": self.home_affordability,
            "monthly_payment": self.monthly_payment,
            "monthly_breakdown": self.monthly_breakdown.to_dict(),
            "total_loan_cost": self.total_loan_cost,
            "total_principal": self.total_principal,
            "total_interest": self.total_interest,
            "down_payment_percent": self.down_payment_percent,
            "down_payment_label": self.down_payment_label,
            "pmi_warning": self.pmi_warning,
            "down_payment_unit": self.down_payment_unit.value,
            "down_payment_amount": self.down_payment_amount,
            "loan_type": self.loan_type.value,
        }


class AffordableController:
    """Owns calculator state, validation, PMI warnings, and guide loading."""

    def __init__(
        self,
        guide_path: Path = DEFAULT_GUIDE_PATH,
        defaults: FormDefaults | None = None,
    ) -> None:
        self.guide_path = guide_path
        self.defaults = defaults or FormDefaults()
        self.current_state = CalculationViewModel()

    def calculate(self, inputs: FormInputs) -> CalculationViewModel:
        mode = self.parse_mode(inputs.mode)
        assumptions = self._parse_shared_assumptions(inputs)
        result = self._run_calculation(mode, inputs, assumptions)

        down_payment_percent = self._compute_down_payment_percent(
            assumptions, result.home_price
        )
        pmi_warning = self._evaluate_pmi_warning(
            loan_type=assumptions.loan_type,
            down_payment_percent=down_payment_percent,
            pmi=assumptions.pmi,
            result=result,
        )

        self.current_state = CalculationViewModel(
            mode=mode,
            home_price=result.home_price,
            monthly_payment=result.monthly_payment,
            monthly_breakdown=result.monthly_breakdown,
            total_loan_cost=result.total_loan_cost,
            total_principal=result.total_loan_principal,
            total_interest=result.total_loan_interest,
            down_payment_percent=down_payment_percent,
            pmi_warning=pmi_warning,
            down_payment_unit=assumptions.down_payment_unit,
            down_payment_amount=result.down_payment_amount,
            loan_type=assumptions.loan_type,
        )
        return self.current_state

    def reset(
        self,
        mode: str | CalculatorMode | None = None,
        down_payment_unit: str | DownPaymentUnit | None = None,
        loan_type: str | LoanType | None = None,
    ) -> CalculationViewModel:
        target_mode = (
            self.current_state.mode if mode is None else self.parse_mode(mode)
        )
        target_unit = (
            self.current_state.down_payment_unit
            if down_payment_unit is None
            else self.parse_down_payment_unit(down_payment_unit)
        )
        target_loan_type = (
            self.current_state.loan_type
            if loan_type is None
            else self.parse_loan_type(loan_type)
        )
        self.current_state = CalculationViewModel(
            mode=target_mode,
            down_payment_unit=target_unit,
            loan_type=target_loan_type,
        )
        return self.current_state

    def load_guide(self) -> str:
        try:
            return self.guide_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return MISSING_GUIDE_MESSAGE

    @staticmethod
    def parse_mode(raw: object) -> CalculatorMode:
        if isinstance(raw, CalculatorMode):
            return raw
        if isinstance(raw, str):
            try:
                return CalculatorMode(raw.strip())
            except ValueError:
                pass
        raise ValidationError("Mode must be 'affordability' or 'payment'.")

    @staticmethod
    def parse_down_payment_unit(raw: object) -> DownPaymentUnit:
        if isinstance(raw, DownPaymentUnit):
            return raw
        if isinstance(raw, str):
            try:
                return DownPaymentUnit(raw.strip())
            except ValueError:
                pass
        raise ValidationError("Down payment unit must be 'dollars' or 'percent'.")

    @staticmethod
    def parse_loan_type(raw: object) -> LoanType:
        if isinstance(raw, LoanType):
            return raw
        if isinstance(raw, str):
            try:
                return LoanType(raw.strip())
            except ValueError:
                pass
        raise ValidationError("Loan type must be 'conventional' or 'va'.")

    def _parse_shared_assumptions(self, inputs: FormInputs) -> LoanAssumptions:
        down_payment_unit = self.parse_down_payment_unit(inputs.down_payment_unit)
        loan_type = self.parse_loan_type(inputs.loan_type)
        down_payment_default = (
            self.defaults.down_payment_percent
            if down_payment_unit is DownPaymentUnit.PERCENT
            else self.defaults.down_payment
        )
        pmi = (
            self._parse_number(
                inputs.pmi, self.defaults.pmi, "Private Mortgage Insurance"
            )
            if loan_type.allows_pmi
            else 0.0
        )
        return LoanAssumptions(
            down_payment=self._parse_number(
                inputs.down_payment, down_payment_default, "Down Payment"
            ),
            interest_rate=self._parse_number(
                inputs.interest_rate, self.defaults.interest_rate, "Interest Rate"
            ),
            loan_term=float(self._parse_loan_term(inputs.loan_term)),
            hoa_monthly=self._parse_number(
                inputs.hoa_monthly, self.defaults.hoa_monthly, "Expected HOA"
            ),
            property_tax=self._parse_number(
                inputs.property_tax, self.defaults.property_tax, "Property Tax Rate"
            ),
            house_insurance=self._parse_number(
                inputs.house_insurance,
                self.defaults.house_insurance,
                "Homeowner's Insurance",
            ),
            pmi=pmi,
            down_payment_unit=down_payment_unit,
            loan_type=loan_type,
        )

    def _run_calculation(
        self,
        mode: CalculatorMode,
        inputs: FormInputs,
        assumptions: LoanAssumptions,
    ) -> MortgageResult:
        try:
            if mode is CalculatorMode.PAYMENT:
                home_price = self._parse_number(
                    inputs.home_price, self.defaults.home_price, "Home Price"
                )
                return calculate_monthly_payment(home_price, assumptions)

            monthly_payment = self._parse_number(
                inputs.monthly_payment,
                self.defaults.monthly_payment,
                "Desired Monthly Payment",
            )
            return calculate_affordability(monthly_payment, assumptions)
        except ValidationError:
            raise
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    @staticmethod
    def _compute_down_payment_percent(
        assumptions: LoanAssumptions,
        home_price: int,
    ) -> int | float | None:
        if home_price == 0:
            return None
        if assumptions.down_payment_unit is DownPaymentUnit.PERCENT:
            pct = assumptions.down_payment
            return int(pct) if pct.is_integer() else pct
        if assumptions.down_payment >= home_price:
            return 100
        return min(100, round(assumptions.down_payment / home_price * 100))

    @staticmethod
    def _evaluate_pmi_warning(
        loan_type: LoanType,
        down_payment_percent: int | float | None,
        pmi: float,
        result: MortgageResult,
    ) -> str | None:
        if (
            not loan_type.allows_pmi
            or result.home_price <= 0
            or result.total_loan_principal <= 0
            or down_payment_percent is None
            or down_payment_percent >= RECOMMENDED_DOWN_PAYMENT_PERCENT
            or pmi > 0
        ):
            return None
        return PMI_WARNING_MESSAGE

    @staticmethod
    def _parse_number(raw: str, default: float, label: str) -> float:
        text = raw.strip()
        if not text:
            return default
        if not NUMERIC_INPUT_PATTERN.match(text):
            raise ValidationError(f"{label} must be a non-negative number.")
        value = float(text)
        if not math.isfinite(value):
            raise ValidationError(f"{label} must be a finite non-negative number.")
        return value

    @staticmethod
    def _parse_loan_term(raw: str) -> int:
        text = raw.strip()
        if not text:
            return ALLOWED_LOAN_TERMS[0]
        if text.isdigit():
            term = int(text)
            if term in ALLOWED_LOAN_TERMS:
                return term
        allowed = ", ".join(str(term) for term in ALLOWED_LOAN_TERMS)
        raise ValidationError(f"Loan Term must be one of: {allowed}.")
