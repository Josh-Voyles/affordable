"""Affordable Mortgage Calculator domain model."""

from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class AffordabilityResult:
    """Calculated home affordability and loan totals in whole dollars."""

    max_home_price: int
    total_loan_cost: int
    total_loan_principal: int
    total_loan_interest: int


class AffordabilityCalculator:
    """Calculates maximum home affordability from a target monthly payment."""

    def __init__(self) -> None:
        self._max_home_price: int = 0
        self._total_loan_cost: int = 0
        self._total_loan_principal: int = 0
        self._total_loan_interest: int = 0

    def get_max_home_price(self) -> int:
        return self._max_home_price

    def get_total_loan_cost(self) -> int:
        return self._total_loan_cost

    def get_total_loan_principal(self) -> int:
        return self._total_loan_principal

    def get_total_loan_interest(self) -> int:
        return self._total_loan_interest

    def process_affordability(
        self,
        monthly_payment: float,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
        hoa_monthly: float,
        property_tax: float,
        house_insurance: float,
        pmi: float,
    ) -> AffordabilityResult:
        if loan_term <= 0:
            raise ValueError("loan_term must be greater than zero")

        monthly_interest_rate = interest_rate / 100 / 12
        term_months = loan_term * 12
        monthly_property_tax = property_tax / 100 / 12
        monthly_house_insurance = house_insurance / 100 / 12
        annual_pmi_rate = pmi / 100

        self._max_home_price = self._calculate_max_home_price(
            monthly_payment,
            down_payment,
            monthly_interest_rate,
            term_months,
            hoa_monthly,
            monthly_property_tax,
            monthly_house_insurance,
            annual_pmi_rate,
        )
        self._total_loan_cost = self._calculate_total_loan_price(
            self._max_home_price, down_payment, monthly_interest_rate, term_months
        )
        self._total_loan_principal = self._calculate_total_loan_principal(
            self._max_home_price, down_payment
        )
        self._total_loan_interest = self._calculate_loan_interest(
            self._max_home_price, down_payment, monthly_interest_rate, term_months
        )
        return AffordabilityResult(
            max_home_price=self._max_home_price,
            total_loan_cost=self._total_loan_cost,
            total_loan_principal=self._total_loan_principal,
            total_loan_interest=self._total_loan_interest,
        )

    def _calculate_max_home_price(
        self,
        monthly_payment: float,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
        hoa_monthly: float,
        property_tax: float,
        house_insurance: float,
        pmi: float,
    ) -> int:
        numerator = self._calculate_numerator(interest_rate, loan_term)
        denominator = self._calculate_denominator(interest_rate, loan_term)

        net_monthly_payment = monthly_payment - hoa_monthly

        if net_monthly_payment < 0:
            return 0
        if numerator == 0:
            max_home_price = net_monthly_payment * loan_term
        else:
            max_home_price = (net_monthly_payment * denominator) / numerator

        max_home_price = round(max_home_price + down_payment)

        adjusted_price = self._adjust_for_property_taxes_and_insurance(
            net_monthly_payment,
            max_home_price,
            down_payment,
            interest_rate,
            loan_term,
            property_tax,
            hoa_monthly,
            house_insurance,
            pmi,
        )
        return round(adjusted_price)

    def _calculate_total_loan_price(
        self,
        max_home_price: float,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
    ) -> int:
        monthly_payment = self._calculate_monthly_mortgage_payment(
            max_home_price, down_payment, interest_rate, loan_term
        )
        return round(monthly_payment * loan_term)

    def _calculate_total_loan_principal(
        self, max_home_price: float, down_payment: float
    ) -> int:
        loan_principal = max(0.0, max_home_price - down_payment)
        return round(loan_principal)

    def _calculate_loan_interest(
        self,
        max_home_price: float,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
    ) -> int:
        total_home_loan_price = self._calculate_total_loan_price(
            max_home_price, down_payment, interest_rate, loan_term
        )
        loan_principal = self._calculate_total_loan_principal(
            max_home_price, down_payment
        )
        return round(total_home_loan_price - loan_principal)

    def _adjust_for_property_taxes_and_insurance(
        self,
        monthly_payment: float,
        max_home_price: int,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
        property_tax: float,
        hoa_monthly: float,
        house_insurance: float,
        pmi: float,
    ) -> int:
        del hoa_monthly
        while max_home_price > 0:
            monthly_tax_payment = max_home_price * property_tax
            monthly_insurance_payment = max_home_price * house_insurance
            monthly_pmi_payment = self._calculate_monthly_pmi_payment(
                max_home_price, down_payment, pmi
            )

            estimated_monthly_payment = (
                self._calculate_monthly_mortgage_payment(
                    max_home_price, down_payment, interest_rate, loan_term
                )
                + monthly_tax_payment
                + monthly_insurance_payment
                + monthly_pmi_payment
            )
            if estimated_monthly_payment <= monthly_payment:
                return max_home_price
            max_home_price -= 1
        return 0

    def _calculate_monthly_pmi_payment(
        self, max_home_price: float, down_payment: float, pmi: float
    ) -> float:
        loan_amount = self._calculate_total_loan_principal(max_home_price, down_payment)
        if loan_amount == 0 or max_home_price == 0:
            return 0.0
        annual_premium = loan_amount * pmi
        return annual_premium / 12

    def _calculate_monthly_mortgage_payment(
        self,
        max_home_price: float,
        down_payment: float,
        interest_rate: float,
        loan_term: float,
    ) -> float:
        loan_amount = max(0.0, max_home_price - down_payment)
        if interest_rate == 0:
            return loan_amount / loan_term
        numerator = self._calculate_numerator(interest_rate, loan_term)
        denominator = self._calculate_denominator(interest_rate, loan_term)
        return loan_amount * numerator / denominator

    def _calculate_numerator(self, interest_rate: float, loan_term: float) -> float:
        return interest_rate * math.pow((1 + interest_rate), loan_term)

    def _calculate_denominator(self, interest_rate: float, loan_term: float) -> float:
        return math.pow((1 + interest_rate), loan_term) - 1
