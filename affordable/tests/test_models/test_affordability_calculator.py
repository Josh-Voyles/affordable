"""Unit tests for AffordabilityCalculator using Python's standard library."""

from __future__ import annotations

import unittest

from models.affordability_calculator import AffordabilityCalculator


class TestAffordabilityCalculator(unittest.TestCase):
    def setUp(self) -> None:
        self.calculator = AffordabilityCalculator()

    def test_process_affordability(self) -> None:
        result = self.calculator.process_affordability(
            1500.0, 20000.0, 5, 30, 50, 1.5, 0.75, 0.85
        )
        self.assertEqual(result.max_home_price, 197638)
        self.assertEqual(result.total_loan_cost, 343296)
        self.assertEqual(result.total_loan_principal, 177638)
        self.assertEqual(result.total_loan_interest, 165658)
        self.assertEqual(self.calculator.get_max_home_price(), 197638)
        self.assertEqual(self.calculator.get_total_loan_cost(), 343296)
        self.assertEqual(self.calculator.get_total_loan_principal(), 177638)
        self.assertEqual(self.calculator.get_total_loan_interest(), 165658)

    def test_process_affordability_with_zero_interest(self) -> None:
        self.calculator.process_affordability(
            1500.0, 20000.0, 0, 30, 50, 1.5, 0.75, 0.85
        )
        self.assertEqual(self.calculator.get_max_home_price(), 283471)

    def test_hoa_exceeding_monthly_payment_returns_zero(self) -> None:
        result = self.calculator.process_affordability(
            300.0, 20000.0, 6.0, 30, 500.0, 1.0, 0.5, 0.0
        )
        self.assertEqual(result.max_home_price, 0)
        self.assertEqual(result.total_loan_cost, 0)
        self.assertEqual(result.total_loan_principal, 0)
        self.assertEqual(result.total_loan_interest, 0)

    def test_non_positive_loan_term_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            self.calculator.process_affordability(
                1500.0, 20000.0, 5.0, 0, 50.0, 1.5, 0.75, 0.0
            )

    def test_adjust_for_property_taxes_and_insurance(self) -> None:
        monthly_payment = 1500.0 - 50
        interest_rate = 5 / 100 / 12
        loan_term = 30 * 12
        property_tax = 1.5 / 100 / 12
        house_insurance = 0.75 / 100 / 12
        pmi = 0.85 / 100
        result = self.calculator._adjust_for_property_taxes_and_insurance(
            monthly_payment,
            299422,
            20000.0,
            interest_rate,
            loan_term,
            property_tax,
            50,
            house_insurance,
            pmi,
        )
        self.assertEqual(f"{result:.2f}", "197638.00")

    def test_calculate_monthly_pmi(self) -> None:
        pmi = 0.85 / 100
        result = self.calculator._calculate_monthly_pmi_payment(
            299422.0, 20000.0, pmi
        )
        self.assertEqual(f"{result:.2f}", "197.92")

    def test_calculate_monthly_mortgage_payment(self) -> None:
        interest_rate = 5 / 100 / 12
        loan_term = 30 * 12
        result = self.calculator._calculate_monthly_mortgage_payment(
            299422.0, 20000.0, interest_rate, loan_term
        )
        self.assertEqual(f"{result:.2f}", "1500.00")

    def test_calculate_numerator(self) -> None:
        interest_rate = 6.125 / 100 / 12
        loan_term = 30 * 12
        result = self.calculator._calculate_numerator(interest_rate, loan_term)
        self.assertEqual(f"{result:.2f}", "0.03")

    def test_calculate_denominator(self) -> None:
        interest_rate = 6.125 / 100 / 12
        loan_term = 30 * 12
        result = self.calculator._calculate_denominator(interest_rate, loan_term)
        self.assertEqual(f"{result:.2f}", "5.25")


if __name__ == "__main__":
    unittest.main()
