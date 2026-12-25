from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP
from typing import TypedDict

MIN_DOWN_PERCENT = 3.5
MAX_EXACT_PRICE = 2**53 - 1
_MIN_DOWN_RATE = Decimal(str(MIN_DOWN_PERCENT)) / 100
_UPFRONT_RATE = Decimal("0.0175")
_CENT = Decimal("0.01")


def has_minimum_down(price: float, down_payment: float) -> bool:
    return Decimal(str(down_payment)) >= Decimal(str(price)) * _MIN_DOWN_RATE


def base_loan_amount(price: float, down_payment: float, *, percent: bool) -> int:
    if price > MAX_EXACT_PRICE:
        raise ValueError("FHA home price exceeds the whole-dollar calculation range.")
    value = Decimal(str(price))
    down = Decimal(str(down_payment))
    if percent:
        down = value * down / 100
    elif not has_minimum_down(price, down_payment):
        raise ValueError(
            "FHA requires at least 3.5% down. "
            "Increase the down payment or available cash, or lower the price."
        )
    return max(0, int(value - down))


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


class FhaInsuranceDict(TypedDict):
    base_loan: int
    upfront_mip: float
    financed_upfront_mip: int
    upfront_mip_at_closing: float
    initial_equity: int
    initial_equity_percent: float
    annual_mip_percent: float
    duration_months: int
    first_year_monthly_mip: float


@dataclass(frozen=True)
class FhaInsurance:
    home_price: float
    base_loan: int
    term_years: float
    interest_rate: float
    pi_factor: float

    @property
    def upfront_mip(self) -> Decimal:
        return (self.base_loan * _UPFRONT_RATE).quantize(_CENT, rounding=ROUND_DOWN)

    @property
    def financed_upfront_mip(self) -> int:
        return int(self.upfront_mip)

    @property
    def principal(self) -> int:
        return self.base_loan + self.financed_upfront_mip

    @property
    def initial_equity(self) -> int:
        return round(self.home_price) - self.principal

    @property
    def _ltv_percent(self) -> Decimal:
        return self.base_loan * 100 / Decimal(str(self.home_price))

    @property
    def annual_mip_percent(self) -> float:
        high_balance = self.base_loan > 726_200
        ltv = self._ltv_percent
        if self.term_years > 15:
            if ltv <= 95:
                return 0.70 if high_balance else 0.50
            return 0.75 if high_balance else 0.55
        if ltv <= 90:
            return 0.40 if high_balance and ltv > 78 else 0.15
        return 0.65 if high_balance else 0.40

    @property
    def duration_months(self) -> int:
        months = round(self.term_years * 12)
        return min(132, months) if self._ltv_percent <= 90 else months

    def monthly_mip_by_year(self) -> Iterator[Decimal]:
        """Yield HUD's monthly premium for each year of the original payment schedule."""
        balance = Decimal(self.principal)
        rate = Decimal(str(self.interest_rate))
        annual_rate = Decimal(str(self.annual_mip_percent)) / 100
        try:
            payment = _cents(Decimal(str(self.principal * self.pi_factor)))
            for _ in range(0, self.duration_months, 12):
                total = Decimal(0)
                for _ in range(12):
                    total += balance
                    balance += _cents(_cents(balance * rate) / 1200) - payment
                    if balance <= 0:
                        break
                annual = _cents(total * annual_rate / 12)
                yield _cents(_cents(annual / (1 + _UPFRONT_RATE)) / 12)
                if balance <= 0:
                    break
        except InvalidOperation as exc:
            raise ValueError("Inputs exceed the FHA premium calculation range.") from exc

    @property
    def first_year_monthly_mip(self) -> float:
        return float(next(self.monthly_mip_by_year()))

    def total_mip(self, payoff_months: int) -> float:
        remaining = min(self.duration_months, payoff_months)
        total = Decimal(0)
        for monthly in self.monthly_mip_by_year():
            total += monthly * min(12, remaining)
            remaining -= 12
            if remaining <= 0:
                break
        return float(total)

    def to_dict(self) -> FhaInsuranceDict:
        return {
            "base_loan": self.base_loan,
            "upfront_mip": float(self.upfront_mip),
            "financed_upfront_mip": self.financed_upfront_mip,
            "upfront_mip_at_closing": float(self.upfront_mip % 1),
            "initial_equity": self.initial_equity,
            "initial_equity_percent": round(self.initial_equity * 100 / self.home_price, 1),
            "annual_mip_percent": self.annual_mip_percent,
            "duration_months": self.duration_months,
            "first_year_monthly_mip": self.first_year_monthly_mip,
        }
