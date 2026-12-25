from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from enum import StrEnum
from typing import TypedDict

MAX_EXACT_PRICE = 2**53 - 1
_CENT = Decimal("0.01")


class VaUse(StrEnum):
    FIRST = "first"
    SUBSEQUENT = "subsequent"


class VaFeeMode(StrEnum):
    FINANCED = "financed"
    UPFRONT = "upfront"
    EXEMPT = "exempt"


class FundingFeeDict(TypedDict):
    mode: str
    use: str
    base_loan: float
    rate_percent: float
    amount: float
    down_payment_plus_upfront_fee: float
    initial_equity: int
    initial_equity_percent: float


@dataclass(frozen=True)
class FundingFee:
    home_price: float
    mode: VaFeeMode
    use: VaUse
    base_loan: float
    rate_percent: float
    amount: float

    @property
    def principal(self) -> float:
        return self.base_loan + self.amount if self.mode is VaFeeMode.FINANCED else self.base_loan

    @property
    def down_payment_plus_upfront_fee(self) -> float:
        upfront = self.amount if self.mode is VaFeeMode.UPFRONT else 0
        return round(self.home_price - self.base_loan + upfront, 2)

    def to_dict(self) -> FundingFeeDict:
        equity = round(self.home_price) - round(self.principal)
        return {
            "mode": self.mode.value,
            "use": self.use.value,
            "base_loan": self.base_loan,
            "rate_percent": self.rate_percent,
            "amount": self.amount,
            "down_payment_plus_upfront_fee": self.down_payment_plus_upfront_fee,
            "initial_equity": equity,
            "initial_equity_percent": (
                round(equity * 100 / self.home_price, 1) if self.home_price else 0.0
            ),
        }


def funding_fee(
    price: float, down_payment: float, mode: VaFeeMode, use: VaUse, *, percent: bool = False
) -> FundingFee:
    if price > MAX_EXACT_PRICE:
        raise ValueError("VA home price exceeds the whole-dollar calculation range.")
    value = Decimal(str(price))
    down = Decimal(str(down_payment))
    if percent:
        down = value * down / 100
    base = max(Decimal(0), value - down).quantize(_CENT, rounding=ROUND_HALF_UP)
    if mode is VaFeeMode.EXEMPT or not base:
        rate_bps = 0
    elif down * 100 >= value * 10:
        rate_bps = 125
    elif down * 100 >= value * 5:
        rate_bps = 150
    else:
        rate_bps = 215 if use is VaUse.FIRST else 330
    amount = (base * rate_bps / 10_000).quantize(_CENT, rounding=ROUND_HALF_UP)
    return FundingFee(price, mode, use, float(base), rate_bps / 100, float(amount))


def down_payment_after_fee(price: float, cash: int, use: VaUse) -> float:
    down = float(min(price, cash))
    while down > 0:
        fee = funding_fee(price, down, VaFeeMode.UPFRONT, use)
        available = round(cash - fee.amount, 2)
        if available >= down:
            return down
        down = available
    return 0.0
