"""UI-agnostic application controller for Affordable."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import re
from typing import Mapping

from models.affordability_calculator import AffordabilityCalculator

NUMERIC_INPUT_PATTERN = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
ALLOWED_LOAN_TERMS: tuple[int, ...] = (30, 15)
RECOMMENDED_DOWN_PAYMENT_PERCENT = 20
PMI_WARNING_MESSAGE = (
    "Private Mortgage Insurance is typically required with down payments less than 20 percent."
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

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> FormInputs:
        def read_text(key: str, default: str = "") -> str:
            raw = data.get(key, default)
            if raw is None:
                return default
            if isinstance(raw, (int, float)):
                return str(raw)
            if isinstance(raw, str):
                return raw.strip()
            raise ValidationError(f"Invalid value for {key}.")

        return cls(
            monthly_payment=read_text("monthly_payment"),
            down_payment=read_text("down_payment"),
            interest_rate=read_text("interest_rate"),
            loan_term=read_text("loan_term", "30"),
            hoa_monthly=read_text("hoa_monthly"),
            property_tax=read_text("property_tax"),
            pmi=read_text("pmi"),
            house_insurance=read_text("house_insurance"),
        )


@dataclass(frozen=True)
class CalculationViewModel:
    """Display state returned to any UI view."""

    home_affordability: int = 0
    total_loan_cost: int = 0
    total_principal: int = 0
    total_interest: int = 0
    down_payment_percent: int | None = None
    pmi_warning: str | None = None

    @property
    def down_payment_label(self) -> str:
        if self.down_payment_percent is None:
            return "-"
        return f"Down Payment: {self.down_payment_percent}%"

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["down_payment_label"] = self.down_payment_label
        return payload


class AffordableController:
    """Owns calculator state, validation, PMI warnings, and guide loading."""

    def __init__(
        self,
        guide_path: Path = DEFAULT_GUIDE_PATH,
        defaults: FormDefaults | None = None,
    ) -> None:
        self.guide_path = guide_path
        self.defaults = defaults or FormDefaults()
        self.is_pmi_warned = False
        self.current_state = CalculationViewModel()

    def calculate(self, inputs: FormInputs) -> CalculationViewModel:
        monthly_payment = self._parse_number(
            inputs.monthly_payment, self.defaults.monthly_payment, "Desired Monthly Payment"
        )
        down_payment = self._parse_number(
            inputs.down_payment, self.defaults.down_payment, "Down Payment"
        )
        interest_rate = self._parse_number(
            inputs.interest_rate, self.defaults.interest_rate, "Interest Rate"
        )
        loan_term = self._parse_loan_term(inputs.loan_term)
        hoa_monthly = self._parse_number(
            inputs.hoa_monthly, self.defaults.hoa_monthly, "Expected HOA"
        )
        property_tax = self._parse_number(
            inputs.property_tax, self.defaults.property_tax, "Property Tax Rate"
        )
        house_insurance = self._parse_number(
            inputs.house_insurance, self.defaults.house_insurance, "Homeowner's Insurance"
        )
        pmi = self._parse_number(
            inputs.pmi, self.defaults.pmi, "Private Mortgage Insurance"
        )

        calculator = AffordabilityCalculator()
        result = calculator.process_affordability(
            monthly_payment=monthly_payment,
            down_payment=down_payment,
            interest_rate=interest_rate,
            loan_term=float(loan_term),
            hoa_monthly=hoa_monthly,
            property_tax=property_tax,
            house_insurance=house_insurance,
            pmi=pmi,
        )

        if result.max_home_price > 0:
            down_payment_percent = round(down_payment / result.max_home_price * 100)
        else:
            down_payment_percent = 0

        pmi_warning: str | None = None
        if (
            down_payment_percent < RECOMMENDED_DOWN_PAYMENT_PERCENT
            and pmi <= 0
            and not self.is_pmi_warned
        ):
            pmi_warning = PMI_WARNING_MESSAGE
            self.is_pmi_warned = True

        self.current_state = CalculationViewModel(
            home_affordability=result.max_home_price,
            total_loan_cost=result.total_loan_cost,
            total_principal=result.total_loan_principal,
            total_interest=result.total_loan_interest,
            down_payment_percent=down_payment_percent,
            pmi_warning=pmi_warning,
        )
        return self.current_state

    def reset(self) -> CalculationViewModel:
        self.is_pmi_warned = False
        self.current_state = CalculationViewModel()
        return self.current_state

    def load_guide(self) -> str:
        try:
            return self.guide_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return MISSING_GUIDE_MESSAGE

    @staticmethod
    def _parse_number(raw: str, default: float, label: str) -> float:
        text = raw.strip()
        if not text:
            return default
        if not NUMERIC_INPUT_PATTERN.match(text):
            raise ValidationError(f"{label} must be a non-negative number.")
        return float(text)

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
