from __future__ import annotations

import math
import time
import unittest
from typing import Any, cast

from models.amortization import calculate_amortization_schedule
from models.mortgage import (
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    calculate_affordability,
    calculate_monthly_breakdown,
)
from models.sell_and_buy import (
    DownPaymentSource,
    HomeSaleAssumptions,
    HomeSaleSummary,
    calculate_sell_and_buy_affordability,
    calculate_sell_and_buy_payment,
)
from models.va import VaFeeMode


class TestSellAndBuyCalculator(unittest.TestCase):
    def _assert_accounting_identities(
        self, summary: HomeSaleSummary, financed_fee: int = 0
    ) -> None:
        self.assertEqual(
            summary.sale_price,
            summary.mortgage_payoff + summary.selling_costs + summary.net_sale_proceeds,
        )
        self.assertEqual(
            summary.total_cash_to_close,
            summary.down_payment_applied + summary.buyer_closing_costs,
        )
        self.assertEqual(
            summary.net_sale_proceeds + summary.additional_cash,
            summary.down_payment_applied
            + summary.buyer_closing_costs
            + summary.ending_cash,
        )
        self.assertEqual(
            summary.cash_left_after_closing + summary.reserve_shortfall,
            summary.cash_reserve_target + summary.excess_cash_above_reserve,
        )
        self.assertEqual(
            summary.total_transaction_costs,
            summary.selling_costs + summary.buyer_closing_costs + financed_fee,
        )

    def test_proceeds_payment_typical_trade_up(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.125,
            loan_term=30.0,
            hoa_monthly=250.0,
            property_tax=1.0,
            house_insurance=0.5,
            pmi=0.0,
            buyer_closing_cost_percent=3.0,
        )
        home_sale = HomeSaleAssumptions(
            sale_price=450_000.0,
            mortgage_payoff=260_000.0,
            selling_cost_percent=7.0,
            additional_cash=10_000.0,
            cash_reserve=20_000.0,
            current_monthly_payment=2_200.0,
        )
        result = calculate_sell_and_buy_payment(550_000.0, assumptions, home_sale)
        s = result.home_sale
        self._assert_accounting_identities(s)

        self.assertEqual(result.mortgage.mode, CalculatorMode.PAYMENT)
        self.assertEqual(s.selling_costs, 31_500)
        self.assertEqual(s.gross_equity, 190_000)
        self.assertEqual(s.current_equity_percent, 42.2)
        self.assertEqual(s.net_sale_proceeds, 158_500)
        self.assertEqual(s.buyer_closing_costs, 16_500)
        self.assertEqual(s.down_payment_applied, 132_000)
        self.assertEqual(result.mortgage.down_payment_amount, 132_000)
        self.assertEqual(result.mortgage.total_loan_principal, 418_000)
        self.assertEqual(s.down_payment_percent, 24)
        self.assertEqual(s.ending_cash, 20_000)
        self.assertEqual(s.cash_left_after_closing, 20_000)
        self.assertEqual(s.cash_shortfall, 0)
        self.assertEqual(s.reserve_shortfall, 0)
        self.assertEqual(s.excess_cash_above_reserve, 0)
        self.assertEqual(s.total_transaction_costs, 48_000)
        self.assertEqual(s.mortgage_balance_delta, 158_000)
        self.assertEqual(s.current_monthly_payment, 2_200)
        self.assertEqual(
            s.monthly_payment_delta, result.mortgage.monthly_payment - 2_200
        )
        self.assertEqual(s.annual_payment_delta, (s.monthly_payment_delta or 0) * 12)
        self.assertIsNone(s.cash_flow_breakeven_months)

        amort = calculate_amortization_schedule(
            result.mortgage, result.effective_assumptions
        )
        assert amort is not None
        self.assertEqual(
            amort.yearly[-1].cumulative_principal, result.mortgage.total_loan_principal
        )
        self.assertEqual(amort.yearly[0].equity, 550_000 - amort.yearly[0].ending_balance)

    def test_downsizing_all_cash_with_excess_and_breakeven(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.0,
            loan_term=30.0,
            hoa_monthly=200.0,
            property_tax=1.0,
            house_insurance=0.5,
            buyer_closing_cost_percent=3.0,
        )
        home_sale = HomeSaleAssumptions(
            sale_price=700_000.0,
            mortgage_payoff=200_000.0,
            selling_cost_percent=7.0,
            cash_reserve=50_000.0,
            current_monthly_payment=3_200.0,
        )
        result = calculate_sell_and_buy_payment(300_000.0, assumptions, home_sale)
        s = result.home_sale
        self._assert_accounting_identities(s)

        self.assertEqual(s.selling_costs, 49_000)
        self.assertEqual(s.net_sale_proceeds, 451_000)
        self.assertEqual(s.buyer_closing_costs, 9_000)
        self.assertEqual(s.down_payment_applied, 300_000)
        self.assertEqual(s.down_payment_percent, 100)
        self.assertEqual(result.mortgage.total_loan_principal, 0)
        self.assertEqual(s.ending_cash, 142_000)
        self.assertEqual(s.cash_left_after_closing, 142_000)
        self.assertEqual(s.cash_shortfall, 0)
        self.assertEqual(s.reserve_shortfall, 0)
        self.assertEqual(s.excess_cash_above_reserve, 92_000)
        self.assertEqual(s.mortgage_balance_delta, -200_000)
        self.assertLess(s.monthly_payment_delta or 0, 0)
        expected_breakeven = math.ceil(
            s.total_transaction_costs / abs(s.monthly_payment_delta or 1)
        )
        self.assertEqual(s.cash_flow_breakeven_months, expected_breakeven)

    def test_underwater_sale_preserves_negative_proceeds_and_shortfall(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.25,
            loan_term=30.0,
            hoa_monthly=150.0,
            property_tax=1.0,
            house_insurance=0.5,
            buyer_closing_cost_percent=3.0,
        )
        home_sale = HomeSaleAssumptions(
            sale_price=320_000.0,
            mortgage_payoff=305_000.0,
            selling_cost_percent=8.0,
            cash_reserve=10_000.0,
        )
        result = calculate_sell_and_buy_payment(350_000.0, assumptions, home_sale)
        s = result.home_sale
        self._assert_accounting_identities(s)

        self.assertEqual(s.selling_costs, 25_600)
        self.assertEqual(s.net_sale_proceeds, -10_600)
        self.assertEqual(s.buyer_closing_costs, 10_500)
        self.assertEqual(s.down_payment_applied, 0)
        self.assertEqual(s.down_payment_percent, 0)
        self.assertEqual(s.ending_cash, -21_100)
        self.assertEqual(s.cash_left_after_closing, 0)
        self.assertEqual(s.cash_shortfall, 21_100)
        self.assertEqual(s.reserve_shortfall, 10_000)
        self.assertEqual(s.excess_cash_above_reserve, 0)

    def test_reserve_shortfall_separated_from_closing_shortfall(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.0,
            loan_term=30.0,
            property_tax=1.0,
            house_insurance=0.5,
            buyer_closing_cost_percent=3.0,
        )
        home_sale = HomeSaleAssumptions(
            sale_price=300_000.0,
            mortgage_payoff=250_000.0,
            selling_cost_percent=7.0,
            cash_reserve=40_000.0,
        )
        result = calculate_sell_and_buy_payment(400_000.0, assumptions, home_sale)
        s = result.home_sale
        self._assert_accounting_identities(s)

        self.assertEqual(s.net_sale_proceeds, 29_000)
        self.assertEqual(s.buyer_closing_costs, 12_000)
        self.assertEqual(s.down_payment_applied, 0)
        self.assertEqual(s.ending_cash, 17_000)
        self.assertEqual(s.cash_left_after_closing, 17_000)
        self.assertEqual(s.cash_shortfall, 0)
        self.assertEqual(s.reserve_shortfall, 23_000)
        self.assertEqual(s.excess_cash_above_reserve, 0)

    def test_affordability_coupled_solver_regimes_and_round_trip_parity(self) -> None:
        scenarios = [
            (
                "typical_trade_up",
                3_200.0,
                LoanAssumptions(
                    0.0, 6.125, 30.0, 250.0, 1.0, 0.5, 0.0, buyer_closing_cost_percent=3.0
                ),
                HomeSaleAssumptions(450_000.0, 260_000.0, 7.0, 0.0, 20_000.0),
            ),
            (
                "all_cash_downsize",
                800.0,
                LoanAssumptions(
                    0.0, 6.0, 30.0, 200.0, 1.2, 0.6, 0.0, buyer_closing_cost_percent=3.0
                ),
                HomeSaleAssumptions(800_000.0, 100_000.0, 7.0, 0.0, 50_000.0),
            ),
            (
                "zero_down_shortfall_regime",
                4_500.0,
                LoanAssumptions(
                    0.0, 6.5, 30.0, 100.0, 1.0, 0.5, 0.5, buyer_closing_cost_percent=3.0
                ),
                HomeSaleAssumptions(300_000.0, 270_000.0, 7.0, 0.0, 0.0),
            ),
            (
                "underwater_va_zero_down",
                3_000.0,
                LoanAssumptions(
                    0.0,
                    6.0,
                    30.0,
                    200.0,
                    1.0,
                    0.5,
                    0.85,
                    loan_type=LoanType.VA,
                    buyer_closing_cost_percent=3.0,
                ),
                HomeSaleAssumptions(300_000.0, 310_000.0, 7.0, 0.0, 0.0),
            ),
            (
                "zero_closing_matches_base_calculator",
                3_000.0,
                LoanAssumptions(0.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0),
                HomeSaleAssumptions(400_000.0, 315_000.0, 0.0, 0.0, 0.0),
            ),
            (
                "zero_interest_rate",
                2_000.0,
                LoanAssumptions(
                    0.0, 0.0, 30.0, 100.0, 1.0, 0.5, 0.0, buyer_closing_cost_percent=3.0
                ),
                HomeSaleAssumptions(400_000.0, 250_000.0, 7.0, 0.0, 10_000.0),
            ),
        ]
        for label, budget, assumptions, home_sale in scenarios:
            with self.subTest(case=label):
                rev = calculate_sell_and_buy_affordability(
                    budget, assumptions, home_sale
                )
                fwd = calculate_sell_and_buy_payment(
                    rev.mortgage.home_price, assumptions, home_sale
                )
                fee = rev.mortgage.va
                self._assert_accounting_identities(rev.home_sale, round(fee.amount) if fee else 0)
                self.assertEqual(rev.mortgage.mode, CalculatorMode.AFFORDABILITY)
                self.assertLessEqual(rev.mortgage.exact_monthly.total, budget)
                self.assertEqual(
                    rev.mortgage.monthly_breakdown, fwd.mortgage.monthly_breakdown
                )
                self.assertEqual(
                    rev.mortgage.total_loan_cost, fwd.mortgage.total_loan_cost
                )
                self.assertEqual(
                    rev.mortgage.total_loan_principal, fwd.mortgage.total_loan_principal
                )
                self.assertEqual(rev.home_sale, fwd.home_sale)

                next_price = rev.mortgage.home_price + 1
                next_fwd = calculate_sell_and_buy_payment(
                    next_price, assumptions, home_sale
                )
                self.assertGreater(next_fwd.mortgage.exact_monthly.total, budget)

        zero_closing = calculate_sell_and_buy_affordability(
            3_000.0,
            LoanAssumptions(0.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0),
            HomeSaleAssumptions(400_000.0, 315_000.0, 0.0, 0.0, 0.0),
        )
        base = calculate_affordability(
            3_000.0,
            LoanAssumptions(85_000.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0),
        )
        self.assertEqual(zero_closing.mortgage, base)

    def test_zero_net_budget_all_cash_boundary_and_hoa_exceeding_budget(self) -> None:
        assumptions = LoanAssumptions(
            0.0, 6.0, 30.0, 350.0, 0.0, 0.0, 0.0, buyer_closing_cost_percent=3.0
        )
        home_sale = HomeSaleAssumptions(
            sale_price=200_000.0,
            mortgage_payoff=100_000.0,
            selling_cost_percent=0.0,
        )
        at_hoa = calculate_sell_and_buy_affordability(350.0, assumptions, home_sale)
        self._assert_accounting_identities(at_hoa.home_sale)
        self.assertEqual(at_hoa.mortgage.home_price, 97_087)
        self.assertEqual(at_hoa.mortgage.total_loan_principal, 0)
        self.assertEqual(at_hoa.home_sale.buyer_closing_costs, 2_913)
        self.assertEqual(at_hoa.home_sale.down_payment_applied, 97_087)
        self.assertEqual(at_hoa.home_sale.ending_cash, 0)

        below_hoa = calculate_sell_and_buy_affordability(300.0, assumptions, home_sale)
        self._assert_accounting_identities(below_hoa.home_sale)
        self.assertEqual(below_hoa.mortgage.home_price, 0)
        self.assertEqual(below_hoa.home_sale.buyer_closing_costs, 0)
        self.assertEqual(below_hoa.home_sale.ending_cash, 100_000)

        pos_tax = LoanAssumptions(
            0.0, 6.0, 30.0, 350.0, 1.0, 0.0, 0.0, buyer_closing_cost_percent=3.0
        )
        at_hoa_with_tax = calculate_sell_and_buy_affordability(
            350.0, pos_tax, home_sale
        )
        self.assertEqual(at_hoa_with_tax.mortgage.home_price, 0)

    def test_custom_percent_down_cash_limited_max_price_and_shortfall(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=20.0,
            interest_rate=6.125,
            loan_term=30.0,
            hoa_monthly=200.0,
            property_tax=1.0,
            house_insurance=0.5,
            down_payment_unit=DownPaymentUnit.PERCENT,
            buyer_closing_cost_percent=3.0,
        )
        home_sale = HomeSaleAssumptions(
            sale_price=350_000.0,
            mortgage_payoff=200_000.0,
            selling_cost_percent=7.0,
            cash_reserve=17_500.0,
            down_payment_source=DownPaymentSource.CUSTOM,
        )
        result = calculate_sell_and_buy_affordability(4_000.0, assumptions, home_sale)
        s = result.home_sale
        self._assert_accounting_identities(s)

        self.assertEqual(s.net_sale_proceeds, 125_500)
        self.assertEqual(s.down_payment_percent, 20)
        self.assertGreater(s.cash_shortfall + s.reserve_shortfall, 0)
        self.assertIsNotNone(s.cash_limited_max_price)
        limit_price = s.cash_limited_max_price
        assert limit_price is not None
        self.assertLess(limit_price, result.mortgage.home_price)
        at_limit = calculate_sell_and_buy_payment(limit_price, assumptions, home_sale)
        self.assertGreaterEqual(at_limit.home_sale.ending_cash, s.cash_reserve_target)
        above_limit = calculate_sell_and_buy_payment(
            limit_price + 1, assumptions, home_sale
        )
        self.assertLess(above_limit.home_sale.ending_cash, s.cash_reserve_target)

    def test_custom_percent_zero_down_zero_closing_no_div_zero(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=0.0,
            interest_rate=6.0,
            loan_term=30.0,
            down_payment_unit=DownPaymentUnit.PERCENT,
        )
        home_sale = HomeSaleAssumptions(
            sale_price=300_000.0,
            mortgage_payoff=310_000.0,
            selling_cost_percent=7.0,
            down_payment_source=DownPaymentSource.CUSTOM,
        )
        result = calculate_sell_and_buy_affordability(3_000.0, assumptions, home_sale)
        self.assertIsNone(result.home_sale.cash_limited_max_price)
        self.assertGreater(result.home_sale.cash_shortfall, 0)

    def test_down_payment_percent_never_rounds_up_to_20_when_below_20(self) -> None:
        assumptions = LoanAssumptions(0.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0)
        for net_cash, expected_pct in (
            (19_600.0, 19.6),
            (19_990.0, 19.9),
            (20_000.0, 20),
            (20_010.0, 20),
            (25_240.0, 25.2),
        ):
            with self.subTest(net_cash=net_cash):
                res = calculate_sell_and_buy_payment(
                    100_000.0,
                    assumptions,
                    HomeSaleAssumptions(
                        sale_price=net_cash,
                        selling_cost_percent=0.0,
                    ),
                )
                self.assertEqual(res.home_sale.down_payment_percent, expected_pct)

    def test_huge_budget_runs_in_constant_time(self) -> None:
        assumptions = LoanAssumptions(
            0.0, 6.0, 30.0, 500.0, 1.5, 0.75, 0.0, buyer_closing_cost_percent=3.0
        )
        home_sale = HomeSaleAssumptions(1_000_000.0, 200_000.0, 7.0)
        start = time.monotonic()
        result = calculate_sell_and_buy_affordability(1e15, assumptions, home_sale)
        elapsed = time.monotonic() - start
        self.assertGreater(result.mortgage.home_price, 0)
        self.assertLessEqual(
            calculate_monthly_breakdown(
                result.mortgage.home_price, result.effective_assumptions
            ).total,
            1e15,
        )
        self.assertLess(elapsed, 0.1)

    def test_validation_rejects_invalid_home_sale_assumptions(self) -> None:
        base = LoanAssumptions(0.0, 6.0, 30.0)
        invalid_cases = [
            HomeSaleAssumptions(sale_price=-1.0),
            HomeSaleAssumptions(sale_price=math.nan),
            HomeSaleAssumptions(sale_price=math.inf),
            HomeSaleAssumptions(sale_price=cast(Any, True)),
            HomeSaleAssumptions(sale_price=400_000.0, mortgage_payoff=-10.0),
            HomeSaleAssumptions(sale_price=400_000.0, selling_cost_percent=100.1),
            HomeSaleAssumptions(sale_price=400_000.0, additional_cash=-5.0),
            HomeSaleAssumptions(sale_price=400_000.0, cash_reserve=-5.0),
            HomeSaleAssumptions(sale_price=400_000.0, current_monthly_payment=-1.0),
            HomeSaleAssumptions(sale_price=1e308, selling_cost_percent=50.0),
            HomeSaleAssumptions(
                sale_price=400_000.0,
                down_payment_source=cast(Any, "invalid"),
            ),
        ]
        for bad in invalid_cases:
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    calculate_sell_and_buy_payment(400_000.0, base, bad)
                with self.assertRaises(ValueError):
                    calculate_sell_and_buy_affordability(3_000.0, base, bad)

        for bad_closing in (100.0, 105.0):
            bad_loan = LoanAssumptions(
                0.0, 6.0, 30.0, buyer_closing_cost_percent=bad_closing
            )
            with self.assertRaises(ValueError):
                calculate_sell_and_buy_payment(
                    400_000.0, bad_loan, HomeSaleAssumptions(400_000.0)
                )

        with self.assertRaises(ValueError):
            calculate_sell_and_buy_payment(
                1e308,
                LoanAssumptions(0.0, 6.0, 30.0, buyer_closing_cost_percent=3.0),
                HomeSaleAssumptions(400_000.0),
            )

    def test_va_upfront_fee_and_sale_proceeds_meet_the_down_payment_tier_together(self) -> None:
        loan = LoanAssumptions(
            0,
            6,
            30,
            loan_type=LoanType.VA,
            va_fee_mode=VaFeeMode.UPFRONT,
            buyer_closing_cost_percent=3.0,
        )
        sale = HomeSaleAssumptions(20_850, selling_cost_percent=0, cash_reserve=2_000)
        result = calculate_sell_and_buy_payment(200_000, loan, sale)
        summary = result.home_sale
        self.assertEqual(summary.down_payment_applied, 10_000)
        self.assertEqual(summary.buyer_closing_costs, 6_000)
        self.assertEqual(summary.total_cash_to_close, 18_850)
        self.assertEqual(summary.total_transaction_costs, 8_850)
        self.assertEqual(summary.ending_cash, 2_000)
        self.assertEqual(result.mortgage.total_loan_principal, 190_000)
        budget = result.mortgage.exact_monthly.total
        self.assertEqual(
            calculate_sell_and_buy_affordability(budget, loan, sale).mortgage.home_price,
            200_000,
        )
        higher = calculate_sell_and_buy_payment(200_001, loan, sale)
        self.assertLess(higher.home_sale.down_payment_applied, 9_000)
        self.assertEqual(higher.home_sale.ending_cash, 2_000)
        self.assertGreater(higher.mortgage.exact_monthly.total, budget)

    def test_va_custom_down_payment_cash_limit_includes_only_upfront_fees(self) -> None:
        sale = HomeSaleAssumptions(
            4_300,
            selling_cost_percent=0,
            down_payment_source=DownPaymentSource.CUSTOM,
        )
        for mode in VaFeeMode:
            with self.subTest(mode=mode):
                loan = LoanAssumptions(0, 0, 30, down_payment_unit=DownPaymentUnit.PERCENT,
                                       loan_type=LoanType.VA, va_fee_mode=mode)
                result = calculate_sell_and_buy_affordability(1000, loan, sale)
                summary = result.home_sale
                if mode is VaFeeMode.UPFRONT:
                    self.assertEqual(summary.total_cash_to_close, 7_740)
                    self.assertEqual(summary.cash_shortfall, 3_440)
                    self.assertEqual(summary.cash_limited_max_price, 200_000)
                else:
                    self.assertEqual(summary.total_cash_to_close, 0)
                    self.assertEqual(summary.ending_cash, 4_300)
                    self.assertIsNone(summary.cash_limited_max_price)

    def test_va_financed_fee_counts_once_in_cash_flow_break_even(self) -> None:
        sale = HomeSaleAssumptions(
            20_000,
            current_monthly_payment=1_000,
            selling_cost_percent=0,
            down_payment_source=DownPaymentSource.CUSTOM,
        )
        for mode, months in ((VaFeeMode.FINANCED, 14), (VaFeeMode.UPFRONT, 24)):
            with self.subTest(mode=mode):
                loan = LoanAssumptions(
                    0,
                    0,
                    30,
                    loan_type=LoanType.VA,
                    va_fee_mode=mode,
                    buyer_closing_cost_percent=3.0,
                )
                summary = calculate_sell_and_buy_payment(200_000, loan, sale).home_sale
                self.assertEqual(summary.total_transaction_costs, 10_300)
                self.assertEqual(summary.cash_flow_breakeven_months, months)

    def test_va_effective_assumptions_normalizes_pmi_to_zero(self) -> None:
        va_assumptions = LoanAssumptions(
            down_payment=10.0,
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
        proceeds_sale = HomeSaleAssumptions(
            sale_price=400_000.0,
            mortgage_payoff=250_000.0,
            down_payment_source=DownPaymentSource.SALE_PROCEEDS,
        )
        custom_sale = HomeSaleAssumptions(
            sale_price=400_000.0,
            mortgage_payoff=250_000.0,
            down_payment_source=DownPaymentSource.CUSTOM,
        )
        for label, result in (
            (
                "payment_proceeds",
                calculate_sell_and_buy_payment(500_000.0, va_assumptions, proceeds_sale),
            ),
            (
                "payment_custom",
                calculate_sell_and_buy_payment(500_000.0, va_assumptions, custom_sale),
            ),
            (
                "affordability_proceeds",
                calculate_sell_and_buy_affordability(3_000.0, va_assumptions, proceeds_sale),
            ),
            (
                "affordability_custom",
                calculate_sell_and_buy_affordability(3_000.0, va_assumptions, custom_sale),
            ),
        ):
            with self.subTest(case=label):
                self.assertEqual(result.effective_assumptions.loan_type, LoanType.VA)
                self.assertEqual(result.effective_assumptions.pmi, 0.0)
                self.assertEqual(result.mortgage.monthly_breakdown.pmi, 0)
                amort = calculate_amortization_schedule(
                    result.mortgage, result.effective_assumptions
                )
                assert amort is not None
                self.assertIsNone(amort.pmi_dropoff)


if __name__ == "__main__":
    unittest.main()
