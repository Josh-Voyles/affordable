from __future__ import annotations

from dataclasses import replace
import math
from typing import Any, cast
import unittest

from models.mortgage import (
    DEFAULT_BUYER_CLOSING_COST_PERCENT,
    AnnualCostUnit,
    CalculatorMode,
    CashToClose,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    calculate_affordability,
    calculate_buyer_closing_costs,
    calculate_cash_to_close,
    calculate_max_home_price,
    calculate_monthly_breakdown,
    calculate_monthly_payment,
)
from models.scenario import evaluate_scenario
from models.sell_and_buy import (
    DownPaymentSource,
    HomeSaleAssumptions,
    calculate_sell_and_buy_affordability,
    calculate_sell_and_buy_payment,
)
from models.va import VaFeeMode, VaUse


class TestCashToCloseModel(unittest.TestCase):
    def test_buy_only_closing_costs_and_isolation_from_loan_and_budget(self) -> None:
        base = LoanAssumptions(
            down_payment=5.0,
            interest_rate=6.0,
            loan_term=30.0,
            hoa_monthly=200.0,
            property_tax=1.0,
            house_insurance=0.5,
            down_payment_unit=DownPaymentUnit.PERCENT,
            buyer_closing_cost_percent=0.0,
        )
        with_closing = replace(
            base, buyer_closing_cost_percent=DEFAULT_BUYER_CLOSING_COST_PERCENT
        )
        pay_zero = evaluate_scenario(CalculatorMode.PAYMENT, 400_000.0, base)
        pay_three = evaluate_scenario(CalculatorMode.PAYMENT, 400_000.0, with_closing)

        self.assertEqual(pay_three.mortgage, pay_zero.mortgage)
        self.assertEqual(pay_three.amortization, pay_zero.amortization)
        self.assertEqual(
            pay_three.cash_to_close,
            CashToClose(
                down_payment=20_000,
                buyer_closing_cost_percent=3.0,
                buyer_closing_costs=12_000,
                upfront_loan_fee=0,
            ),
        )
        self.assertEqual(pay_three.cash_to_close.total, 32_000)
        self.assertEqual(pay_zero.cash_to_close.total, 20_000)

        rev_zero = evaluate_scenario(CalculatorMode.AFFORDABILITY, 3_000.0, base)
        rev_three = evaluate_scenario(CalculatorMode.AFFORDABILITY, 3_000.0, with_closing)
        self.assertEqual(rev_three.mortgage, rev_zero.mortgage)
        self.assertEqual(
            rev_three.cash_to_close.buyer_closing_costs,
            round(rev_three.mortgage.home_price * 0.03),
        )
        self.assertEqual(
            rev_three.cash_to_close.total,
            rev_three.mortgage.down_payment_amount
            + rev_three.cash_to_close.buyer_closing_costs,
        )

    def test_va_and_fha_cash_to_close_and_switching_cost_accounting(self) -> None:
        for fee_mode, expected_fee, expected_total in (
            (VaFeeMode.FINANCED, 0, 6_000),
            (VaFeeMode.UPFRONT, 4_300, 10_300),
            (VaFeeMode.EXEMPT, 0, 6_000),
        ):
            with self.subTest(fee_mode=fee_mode):
                va_loan = LoanAssumptions(
                    down_payment=0.0,
                    interest_rate=6.0,
                    loan_term=30.0,
                    down_payment_unit=DownPaymentUnit.PERCENT,
                    loan_type=LoanType.VA,
                    va_fee_mode=fee_mode,
                    va_use=VaUse.FIRST,
                    buyer_closing_cost_percent=3.0,
                )
                scenario = evaluate_scenario(CalculatorMode.PAYMENT, 200_000.0, va_loan)
                self.assertEqual(scenario.cash_to_close.down_payment, 0)
                self.assertEqual(scenario.cash_to_close.buyer_closing_costs, 6_000)
                self.assertEqual(scenario.cash_to_close.upfront_loan_fee, expected_fee)
                self.assertEqual(scenario.cash_to_close.total, expected_total)

        odd_va = LoanAssumptions(
            down_payment=5.0,
            interest_rate=6.0,
            loan_term=30.0,
            down_payment_unit=DownPaymentUnit.PERCENT,
            loan_type=LoanType.VA,
            va_fee_mode=VaFeeMode.UPFRONT,
            buyer_closing_cost_percent=3.0,
        )
        odd_sale = HomeSaleAssumptions(
            sale_price=250_000.0,
            mortgage_payoff=100_000.0,
            down_payment_source=DownPaymentSource.CUSTOM,
        )
        odd_scenario = evaluate_scenario(
            CalculatorMode.PAYMENT, 200_001.0, odd_va, home_sale=odd_sale
        )
        assert odd_scenario.home_sale is not None
        assert odd_scenario.mortgage.va is not None
        self.assertEqual(
            odd_scenario.cash_to_close.total,
            odd_scenario.home_sale.total_cash_to_close,
        )
        self.assertEqual(
            odd_scenario.cash_to_close.down_payment
            + odd_scenario.cash_to_close.upfront_loan_fee,
            round(odd_scenario.mortgage.va.down_payment_plus_upfront_fee),
        )

        fha_loan = LoanAssumptions(
            down_payment=3.5,
            interest_rate=6.0,
            loan_term=30.0,
            down_payment_unit=DownPaymentUnit.PERCENT,
            loan_type=LoanType.FHA,
            buyer_closing_cost_percent=3.0,
        )
        fha_buy = evaluate_scenario(CalculatorMode.PAYMENT, 425_000.0, fha_loan)
        assert fha_buy.mortgage.fha is not None
        self.assertEqual(fha_buy.mortgage.fha.financed_upfront_mip, 7_177)
        self.assertEqual(fha_buy.cash_to_close.down_payment, 14_875)
        self.assertEqual(fha_buy.cash_to_close.buyer_closing_costs, 12_750)
        self.assertEqual(fha_buy.cash_to_close.upfront_loan_fee, 0)
        self.assertEqual(fha_buy.cash_to_close.total, 27_625)

        fha_sale = evaluate_scenario(
            CalculatorMode.PAYMENT,
            400_000.0,
            fha_loan,
            home_sale=HomeSaleAssumptions(
                sale_price=300_000.0,
                mortgage_payoff=200_000.0,
                selling_cost_percent=0.0,
                current_monthly_payment=3_531.0,
                down_payment_source=DownPaymentSource.CUSTOM,
            ),
        )
        assert fha_sale.home_sale is not None
        assert fha_sale.mortgage.fha is not None
        self.assertEqual(fha_sale.cash_to_close.total, 26_000)
        self.assertEqual(fha_sale.home_sale.total_cash_to_close, 26_000)
        self.assertEqual(
            fha_sale.home_sale.total_transaction_costs,
            12_000 + fha_sale.mortgage.fha.financed_upfront_mip,
        )
        self.assertEqual(fha_sale.home_sale.cash_flow_breakeven_months, 12)

    def test_all_cash_zero_price_and_validation_boundaries(self) -> None:
        all_cash = evaluate_scenario(
            CalculatorMode.PAYMENT,
            300_000.0,
            LoanAssumptions(
                down_payment=300_000.0,
                interest_rate=6.0,
                loan_term=30.0,
                buyer_closing_cost_percent=3.0,
            ),
        )
        self.assertEqual(all_cash.mortgage.total_loan_principal, 0)
        self.assertEqual(all_cash.cash_to_close.down_payment, 300_000)
        self.assertEqual(all_cash.cash_to_close.buyer_closing_costs, 9_000)
        self.assertEqual(all_cash.cash_to_close.total, 309_000)

        zero_price = evaluate_scenario(
            CalculatorMode.PAYMENT,
            0.0,
            LoanAssumptions(
                down_payment=0.0,
                interest_rate=6.0,
                loan_term=30.0,
                hoa_monthly=350.0,
                property_tax=6_000.0,
                house_insurance=2_400.0,
                property_tax_unit=AnnualCostUnit.DOLLARS,
                house_insurance_unit=AnnualCostUnit.DOLLARS,
                buyer_closing_cost_percent=3.0,
            ),
        )
        self.assertEqual(zero_price.mortgage.monthly_payment, 0)
        self.assertEqual(zero_price.cash_to_close.total, 0)
        self.assertEqual(zero_price.cash_to_close.buyer_closing_costs, 0)

        self.assertEqual(calculate_buyer_closing_costs(0.0, 3.0), 0)
        self.assertEqual(calculate_buyer_closing_costs(400_000.0, 0.0), 0)
        self.assertEqual(calculate_buyer_closing_costs(400_000.0, -0.0), 0)
        self.assertEqual(calculate_buyer_closing_costs(400_000.0, 3.0), 12_000)

        sample_mortgage = calculate_monthly_payment(
            400_000.0, LoanAssumptions(80_000.0, 6.0, 30.0)
        )
        self.assertEqual(
            calculate_cash_to_close(
                sample_mortgage,
                LoanAssumptions(80_000.0, 6.0, 30.0, buyer_closing_cost_percent=2.5),
            ).to_dict(),
            {
                "down_payment": 80_000,
                "buyer_closing_cost_percent": 2.5,
                "buyer_closing_costs": 10_000,
                "upfront_loan_fee": 0,
                "total": 90_000,
            },
        )

        for bad_assumptions in (
            LoanAssumptions(0.0, 6.0, 30.0, buyer_closing_cost_percent=-1.0),
            LoanAssumptions(0.0, 6.0, 30.0, buyer_closing_cost_percent=100.0),
            LoanAssumptions(0.0, 6.0, 30.0, buyer_closing_cost_percent=math.nan),
            LoanAssumptions(0.0, 6.0, 30.0, buyer_closing_cost_percent=math.inf),
            LoanAssumptions(0.0, 6.0, 30.0, buyer_closing_cost_percent=cast(Any, True)),
            LoanAssumptions(
                0.0, 6.0, 30.0, property_tax_unit=cast(Any, "dollars")
            ),
            LoanAssumptions(
                0.0, 6.0, 30.0, house_insurance_unit=cast(Any, "percent")
            ),
        ):
            with self.subTest(bad=bad_assumptions):
                with self.assertRaises(ValueError):
                    calculate_monthly_payment(400_000.0, bad_assumptions)


class TestAnnualDollarTaxAndInsurance(unittest.TestCase):
    def test_annual_cost_unit_string_values_and_exact_monthly_division(self) -> None:
        self.assertEqual(str(AnnualCostUnit.PERCENT), "percent")
        self.assertEqual(str(AnnualCostUnit.DOLLARS), "dollars")

        assumptions = LoanAssumptions(
            down_payment=20.0,
            interest_rate=0.0,
            loan_term=30.0,
            hoa_monthly=250.0,
            property_tax=4_800.0,
            house_insurance=1_800.0,
            down_payment_unit=DownPaymentUnit.PERCENT,
            property_tax_unit=AnnualCostUnit.DOLLARS,
            house_insurance_unit=AnnualCostUnit.DOLLARS,
        )
        result = calculate_monthly_payment(400_000.0, assumptions)
        self.assertAlmostEqual(result.exact_monthly.principal_and_interest, 320_000.0 / 360.0)
        self.assertEqual(result.exact_monthly.property_tax, 400.0)
        self.assertEqual(result.exact_monthly.house_insurance, 150.0)
        self.assertEqual(result.exact_monthly.hoa, 250.0)
        self.assertEqual(result.monthly_breakdown.property_tax, 400)
        self.assertEqual(result.monthly_breakdown.house_insurance, 150)
        self.assertEqual(result.monthly_breakdown.hoa, 250)
        self.assertEqual(result.monthly_breakdown.principal_and_interest, 889)
        self.assertEqual(result.monthly_payment, 1_689)

    def test_reverse_round_trip_with_fixed_dollar_tax_and_insurance(self) -> None:
        cases = (
            (
                "conv_both_dollars_percent_down",
                3_000.0,
                LoanAssumptions(
                    down_payment=20.0,
                    interest_rate=6.125,
                    loan_term=30.0,
                    hoa_monthly=200.0,
                    property_tax=4_800.0,
                    house_insurance=1_800.0,
                    down_payment_unit=DownPaymentUnit.PERCENT,
                    property_tax_unit=AnnualCostUnit.DOLLARS,
                    house_insurance_unit=AnnualCostUnit.DOLLARS,
                ),
            ),
            (
                "conv_mixed_tax_dollars_ins_percent",
                2_800.0,
                LoanAssumptions(
                    down_payment=60_000.0,
                    interest_rate=6.5,
                    loan_term=30.0,
                    hoa_monthly=150.0,
                    property_tax=5_400.0,
                    house_insurance=0.5,
                    down_payment_unit=DownPaymentUnit.DOLLARS,
                    property_tax_unit=AnnualCostUnit.DOLLARS,
                    house_insurance_unit=AnnualCostUnit.PERCENT,
                ),
            ),
            (
                "va_both_dollars",
                3_200.0,
                LoanAssumptions(
                    down_payment=5.0,
                    interest_rate=6.0,
                    loan_term=30.0,
                    hoa_monthly=100.0,
                    property_tax=3_600.0,
                    house_insurance=2_400.0,
                    down_payment_unit=DownPaymentUnit.PERCENT,
                    loan_type=LoanType.VA,
                    property_tax_unit=AnnualCostUnit.DOLLARS,
                    house_insurance_unit=AnnualCostUnit.DOLLARS,
                ),
            ),
            (
                "fha_both_dollars",
                3_000.0,
                LoanAssumptions(
                    down_payment=3.5,
                    interest_rate=6.0,
                    loan_term=30.0,
                    hoa_monthly=150.0,
                    property_tax=4_200.0,
                    house_insurance=1_500.0,
                    down_payment_unit=DownPaymentUnit.PERCENT,
                    loan_type=LoanType.FHA,
                    property_tax_unit=AnnualCostUnit.DOLLARS,
                    house_insurance_unit=AnnualCostUnit.DOLLARS,
                ),
            ),
        )
        for label, budget, assumptions in cases:
            with self.subTest(case=label):
                rev = calculate_affordability(budget, assumptions)
                self.assertGreater(rev.home_price, 0)
                self.assertLessEqual(rev.exact_monthly.total, budget)
                fwd = calculate_monthly_payment(rev.home_price, assumptions)
                self.assertEqual(rev.monthly_breakdown, fwd.monthly_breakdown)
                self.assertGreater(
                    calculate_monthly_breakdown(rev.home_price + 1, assumptions).total,
                    budget,
                )

    def test_fixed_monthly_boundaries_and_sell_and_buy_reverse_parity(self) -> None:
        fixed_all = LoanAssumptions(
            down_payment=100.0,
            interest_rate=6.0,
            loan_term=30.0,
            hoa_monthly=200.0,
            property_tax=3_600.0,
            house_insurance=1_200.0,
            down_payment_unit=DownPaymentUnit.PERCENT,
            property_tax_unit=AnnualCostUnit.DOLLARS,
            house_insurance_unit=AnnualCostUnit.DOLLARS,
        )
        self.assertEqual(calculate_max_home_price(599.99, fixed_all), 0)
        with self.assertRaisesRegex(ValueError, "100% down payment"):
            calculate_max_home_price(600.0, fixed_all)
        with self.assertRaisesRegex(ValueError, "100% down payment"):
            calculate_max_home_price(1_500.0, fixed_all)

        dollar_down = replace(
            fixed_all, down_payment=50_000.0, down_payment_unit=DownPaymentUnit.DOLLARS
        )
        self.assertEqual(calculate_max_home_price(599.99, dollar_down), 0)
        self.assertEqual(calculate_max_home_price(600.0, dollar_down), 50_000)

        fha_fixed = replace(
            fixed_all, down_payment=3.5, loan_type=LoanType.FHA
        )
        self.assertEqual(calculate_max_home_price(600.0, fha_fixed), 0)
        self.assertEqual(calculate_max_home_price(500.0, fha_fixed), 0)

        sale = HomeSaleAssumptions(
            sale_price=250_000.0,
            mortgage_payoff=147_000.0,
            selling_cost_percent=0.0,
        )
        sale_loan = replace(
            dollar_down,
            down_payment=0.0,
            buyer_closing_cost_percent=3.0,
        )
        at_fixed = calculate_sell_and_buy_affordability(600.0, sale_loan, sale)
        self.assertEqual(at_fixed.mortgage.home_price, 100_000)
        self.assertEqual(at_fixed.mortgage.total_loan_principal, 0)
        self.assertEqual(at_fixed.home_sale.buyer_closing_costs, 3_000)
        self.assertEqual(at_fixed.home_sale.ending_cash, 0)

        below_fixed = calculate_sell_and_buy_affordability(599.0, sale_loan, sale)
        self.assertEqual(below_fixed.mortgage.home_price, 0)

        financed_sale = calculate_sell_and_buy_affordability(2_400.0, sale_loan, sale)
        fwd_sale = calculate_sell_and_buy_payment(
            financed_sale.mortgage.home_price, sale_loan, sale
        )
        self.assertEqual(financed_sale.home_sale, fwd_sale.home_sale)
        self.assertLessEqual(financed_sale.mortgage.exact_monthly.total, 2_400.0)
        self.assertGreater(
            calculate_sell_and_buy_payment(
                financed_sale.mortgage.home_price + 1, sale_loan, sale
            ).mortgage.exact_monthly.total,
            2_400.0,
        )

        overflow_loan = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.0,
            loan_term=30.0,
            hoa_monthly=1.7e308,
            property_tax=1.7e308,
            house_insurance=1.7e308,
            property_tax_unit=AnnualCostUnit.DOLLARS,
            house_insurance_unit=AnnualCostUnit.DOLLARS,
        )
        with self.assertRaises(ValueError):
            calculate_affordability(3_000.0, overflow_loan)


if __name__ == "__main__":
    unittest.main()
