from __future__ import annotations

from typing import Any, cast
import unittest

from models.mortgage import (
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
)
from models.pmi import PmiDownPaymentTier, PmiTermBucket, estimate_pmi_guidance
from models.scenario import evaluate_scenario
from models.sell_and_buy import DownPaymentSource, HomeSaleAssumptions


class TestMortgageScenario(unittest.TestCase):
    def test_buy_only_payment_and_affordability_orchestration(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=85_000.0,
            interest_rate=6.125,
            loan_term=30.0,
            hoa_monthly=350.0,
            property_tax=0.74,
            house_insurance=0.74,
            pmi=0.0,
        )
        payment = evaluate_scenario(CalculatorMode.PAYMENT, 425_000.0, assumptions)
        self.assertEqual(payment.mode, CalculatorMode.PAYMENT)
        self.assertEqual(payment.mortgage.home_price, 425_000)
        self.assertEqual(payment.mortgage.monthly_payment, 2_940)
        self.assertEqual(payment.down_payment_percent, 20)
        self.assertFalse(payment.pmi_warning_applicable)
        self.assertIsNone(payment.home_sale)
        self.assertEqual(sum(payment.monthly_breakdown_shares.to_dict().values()), 100)
        assert payment.amortization is not None
        self.assertEqual(payment.amortization.total_months, 360)
        self.assertEqual(
            sum(point.principal for point in payment.amortization.yearly),
            payment.mortgage.total_loan_principal,
        )

        afford = evaluate_scenario(
            CalculatorMode.AFFORDABILITY,
            3_000.0,
            assumptions,
            extra_monthly_principal=200.0,
        )
        self.assertEqual(afford.mode, CalculatorMode.AFFORDABILITY)
        self.assertEqual(afford.mortgage.home_price, 433_202)
        self.assertEqual(afford.down_payment_percent, 20)
        self.assertFalse(afford.pmi_warning_applicable)
        assert afford.amortization is not None
        assert afford.amortization.accelerated is not None
        self.assertGreater(afford.amortization.accelerated.months_saved, 0)
        self.assertGreater(afford.amortization.accelerated.interest_saved, 0)

    def test_down_payment_rounding_differs_between_buy_only_and_sell_and_buy(self) -> None:
        buy_196 = evaluate_scenario(
            CalculatorMode.PAYMENT,
            100_000.0,
            LoanAssumptions(19_600.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0),
        )
        self.assertEqual(buy_196.down_payment_percent, 20)
        self.assertFalse(buy_196.pmi_warning_applicable)

        buy_194 = evaluate_scenario(
            CalculatorMode.PAYMENT,
            100_000.0,
            LoanAssumptions(19_400.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0),
        )
        self.assertEqual(buy_194.down_payment_percent, 19)
        self.assertTrue(buy_194.pmi_warning_applicable)

        sell_196 = evaluate_scenario(
            CalculatorMode.PAYMENT,
            100_000.0,
            LoanAssumptions(0.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0),
            home_sale=HomeSaleAssumptions(
                sale_price=19_600.0,
                selling_cost_percent=0.0,
            ),
        )
        self.assertEqual(sell_196.down_payment_percent, 19.6)
        self.assertTrue(sell_196.pmi_warning_applicable)
        assert sell_196.home_sale is not None
        self.assertEqual(sell_196.home_sale.down_payment_applied, 19_600)

    def test_sell_and_buy_va_normalizes_pmi_and_suppresses_warning(self) -> None:
        va_assumptions = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.0,
            loan_term=30.0,
            hoa_monthly=200.0,
            property_tax=1.0,
            house_insurance=0.5,
            pmi=0.85,
            down_payment_unit=DownPaymentUnit.PERCENT,
            loan_type=LoanType.VA,
            buyer_closing_cost_percent=3.0,
        )
        scenario = evaluate_scenario(
            CalculatorMode.AFFORDABILITY,
            3_200.0,
            va_assumptions,
            home_sale=HomeSaleAssumptions(
                sale_price=400_000.0,
                mortgage_payoff=280_000.0,
                down_payment_source=DownPaymentSource.SALE_PROCEEDS,
            ),
        )
        self.assertEqual(scenario.effective_assumptions.pmi, 0.0)
        self.assertEqual(scenario.mortgage.monthly_breakdown.pmi, 0)
        self.assertFalse(scenario.pmi_warning_applicable)
        assert scenario.home_sale is not None
        assert scenario.amortization is not None
        self.assertIsNone(scenario.amortization.pmi_dropoff)

    def test_all_cash_and_zero_price_skip_amortization_and_pmi_warning(self) -> None:
        all_cash = evaluate_scenario(
            CalculatorMode.PAYMENT,
            300_000.0,
            LoanAssumptions(350_000.0, 6.5, 30.0, 200.0, 1.0, 0.5, 0.0),
        )
        self.assertIsNone(all_cash.amortization)
        self.assertFalse(all_cash.pmi_warning_applicable)
        self.assertEqual(all_cash.down_payment_percent, 100)

        zero_price = evaluate_scenario(
            CalculatorMode.PAYMENT,
            0.0,
            LoanAssumptions(0.0, 6.5, 30.0, 200.0, 1.0, 0.5, 0.0),
        )
        self.assertIsNone(zero_price.amortization)
        self.assertFalse(zero_price.pmi_warning_applicable)
        self.assertIsNone(zero_price.down_payment_percent)
        self.assertEqual(sum(zero_price.monthly_breakdown_shares.to_dict().values()), 0)

    def test_invalid_mode_and_extra_principal_raise_value_error(self) -> None:
        base = LoanAssumptions(20_000.0, 6.0, 30.0)
        with self.assertRaises(ValueError):
            evaluate_scenario(cast(Any, "payment"), 400_000.0, base)
        with self.assertRaises(ValueError):
            evaluate_scenario(
                CalculatorMode.PAYMENT,
                400_000.0,
                base,
                extra_monthly_principal=-50.0,
            )

    def test_pmi_guidance_eligibility_rounding_and_loan_types(self) -> None:
        buy_196 = evaluate_scenario(
            CalculatorMode.PAYMENT,
            100_000.0,
            LoanAssumptions(19_600.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0),
        )
        self.assertIsNone(buy_196.pmi_guidance)

        sell_196 = evaluate_scenario(
            CalculatorMode.PAYMENT,
            100_000.0,
            LoanAssumptions(0.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0),
            home_sale=HomeSaleAssumptions(sale_price=19_600.0, selling_cost_percent=0.0),
        )
        self.assertEqual(sell_196.pmi_guidance, estimate_pmi_guidance(19.6, 30.0))

        with_pmi_15 = evaluate_scenario(
            CalculatorMode.PAYMENT,
            400_000.0,
            LoanAssumptions(
                down_payment=10.0,
                interest_rate=6.0,
                loan_term=15.0,
                pmi=0.27,
                down_payment_unit=DownPaymentUnit.PERCENT,
            ),
        )
        self.assertFalse(with_pmi_15.pmi_warning_applicable)
        assert with_pmi_15.pmi_guidance is not None
        self.assertEqual(
            with_pmi_15.pmi_guidance.down_payment_tier, PmiDownPaymentTier.FROM_10_TO_15
        )
        self.assertEqual(with_pmi_15.pmi_guidance.term_bucket, PmiTermBucket.UP_TO_20_YEARS)
        self.assertEqual(with_pmi_15.pmi_guidance.suggested_rate, 0.27)

        va_scenario = evaluate_scenario(
            CalculatorMode.PAYMENT,
            400_000.0,
            LoanAssumptions(
                down_payment=5.0,
                interest_rate=6.0,
                loan_term=30.0,
                down_payment_unit=DownPaymentUnit.PERCENT,
                loan_type=LoanType.VA,
            ),
        )
        self.assertIsNone(va_scenario.pmi_guidance)

        fha_scenario = evaluate_scenario(
            CalculatorMode.PAYMENT,
            400_000.0,
            LoanAssumptions(
                down_payment=3.5,
                interest_rate=6.0,
                loan_term=30.0,
                down_payment_unit=DownPaymentUnit.PERCENT,
                loan_type=LoanType.FHA,
            ),
        )
        self.assertIsNone(fha_scenario.pmi_guidance)

        all_cash = evaluate_scenario(
            CalculatorMode.PAYMENT,
            300_000.0,
            LoanAssumptions(350_000.0, 6.5, 30.0),
        )
        self.assertIsNone(all_cash.pmi_guidance)

        zero_price = evaluate_scenario(
            CalculatorMode.PAYMENT,
            0.0,
            LoanAssumptions(0.0, 6.5, 30.0),
        )
        self.assertIsNone(zero_price.pmi_guidance)


if __name__ == "__main__":
    unittest.main()
