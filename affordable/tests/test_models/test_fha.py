from __future__ import annotations

from dataclasses import replace
import unittest

from models.amortization import calculate_amortization_schedule
from models.mortgage import (
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    calculate_affordability,
    calculate_max_home_price,
    calculate_monthly_breakdown,
    calculate_monthly_payment,
    loan_payment_factor,
)
from models.sell_and_buy import (
    DownPaymentSource,
    HomeSaleAssumptions,
    calculate_sell_and_buy_affordability,
    calculate_sell_and_buy_payment,
)


FHA = LoanAssumptions(3.5, 6, 30, down_payment_unit=DownPaymentUnit.PERCENT, loan_type=LoanType.FHA)


class TestFhaPurchase(unittest.TestCase):
    def test_financed_premium_payment_equity_and_schedule(self) -> None:
        mortgage = calculate_monthly_payment(400000, FHA)
        insurance = mortgage.fha
        assert insurance is not None
        self.assertEqual(mortgage.down_payment_amount, 14000)
        self.assertEqual(insurance.base_loan, 386000)
        self.assertEqual(insurance.upfront_mip, 6755)
        self.assertEqual(mortgage.total_loan_principal, 392755)
        self.assertEqual(insurance.initial_equity, 7245)
        self.assertEqual(round(mortgage.exact_monthly.principal_and_interest, 2), 2354.76)
        self.assertEqual(mortgage.exact_monthly.fha_mip, 175.93)
        self.assertAlmostEqual(insurance.total_mip(13), 12 * 175.93 + 173.70)
        self.assertEqual(mortgage.monthly_payment, 2531)
        self.assertEqual(mortgage.monthly_breakdown.fha_mip, 176)
        self.assertEqual(mortgage.total_loan_cost, 847715)
        schedule = calculate_amortization_schedule(mortgage, FHA, extra_monthly_principal=200)
        assert schedule is not None and schedule.accelerated is not None
        self.assertEqual(schedule.total_fha_mip, 40987.80)
        self.assertEqual(schedule.month_one_interest, 1964)
        self.assertEqual(schedule.monthly[0].equity, 7245 + schedule.month_one_principal)
        self.assertEqual(
            sum(row.interest for row in schedule.monthly), mortgage.total_loan_interest
        )
        self.assertEqual(sum(row.principal for row in schedule.accelerated.monthly), 392755)
        self.assertEqual(schedule.accelerated.monthly[-1].ending_balance, 0)
        self.assertEqual(
            schedule.accelerated.total_fha_mip,
            insurance.total_mip(schedule.accelerated.payoff_months),
        )
        self.assertLess(schedule.accelerated.total_fha_mip, schedule.total_fha_mip)

    def test_rate_and_duration_use_original_base_and_exact_ltv(self) -> None:
        for years, price, base, rate, duration in (
            (30, 800000, 726200, 0.50, 360),
            (30, 800000, 726201, 0.70, 360),
            (30, 400000, 380000, 0.50, 360),
            (30, 400000, 380001, 0.55, 360),
            (30, 1000000, 950000, 0.70, 360),
            (30, 1000000, 950001, 0.75, 360),
            (16, 400000, 360000, 0.50, 132),
            (15, 400000, 360000, 0.15, 132),
            (15, 400000, 360001, 0.40, 180),
            (15, 1000000, 780000, 0.15, 132),
            (15, 1000000, 780001, 0.40, 132),
            (15, 1000000, 900000, 0.40, 132),
            (15, 1000000, 900001, 0.65, 180),
            (10, 400000, 300000, 0.15, 120),
        ):
            with self.subTest(years=years, price=price, base=base):
                loan = LoanAssumptions(price - base, 6, years, loan_type=LoanType.FHA)
                insurance = calculate_monthly_payment(price, loan).fha
                assert insurance is not None
                self.assertEqual(insurance.annual_mip_percent, rate)
                self.assertEqual(insurance.duration_months, duration)
                self.assertEqual(insurance.total_mip(duration), insurance.total_mip(360))

    def test_budget_boundary_and_payment_round_trip(self) -> None:
        for loan in (
            FHA, replace(FHA, down_payment=4.9999),
            replace(FHA, loan_term=15, property_tax=1.3, house_insurance=0.4, hoa_monthly=123),
            LoanAssumptions(50000, 0, 30, loan_type=LoanType.FHA),
        ):
            with self.subTest(loan=loan):
                budget = calculate_monthly_breakdown(400009, loan).total
                result = calculate_affordability(budget, loan)
                self.assertEqual(result.home_price, 400009)
                self.assertEqual(result.exact_monthly.total, budget)
                self.assertGreater(
                    calculate_monthly_breakdown(result.home_price + 1, loan).total, budget
                )
        near_tier = replace(FHA, down_payment=4.9999)
        self.assertGreater(calculate_monthly_breakdown(400001, near_tier).total,
                           calculate_monthly_breakdown(400009, near_tier).total)
        fixed = LoanAssumptions(14000, 6, 30, loan_type=LoanType.FHA)
        self.assertEqual(calculate_max_home_price(10000, fixed), 400000)
        with self.assertRaisesRegex(ValueError, "3.5%"):
            calculate_monthly_payment(400001, fixed)
        self.assertEqual(calculate_max_home_price(0, FHA), 0)
        with self.assertRaisesRegex(ValueError, "30 years"):
            calculate_affordability(3000, replace(FHA, loan_term=31))
        with self.assertRaisesRegex(ValueError, "home price"):
            loan_payment_factor(FHA)

    def test_sale_proceeds_cash_and_payment_limits(self) -> None:
        fha_loan = replace(FHA, buyer_closing_cost_percent=3.0)
        sale = HomeSaleAssumptions(
            100000, mortgage_payoff=64000, cash_reserve=5000, additional_cash=2000
        )
        capped = calculate_sell_and_buy_affordability(10000, fha_loan, sale)
        self.assertEqual(capped.mortgage.home_price, 400000)
        self.assertEqual(capped.home_sale.down_payment_applied, 14000)
        self.assertEqual(capped.home_sale.total_cash_to_close, 26000)
        self.assertEqual(capped.home_sale.cash_left_after_closing, 5000)
        self.assertEqual(capped.home_sale.mortgage_balance_delta, 392755 - 64000)
        with self.assertRaisesRegex(ValueError, "3.5%"):
            calculate_sell_and_buy_payment(400001, fha_loan, sale)
        with self.assertRaisesRegex(ValueError, "No cash"):
            calculate_sell_and_buy_affordability(3000, fha_loan, replace(sale, cash_reserve=31000))

        budget = 2100
        result = calculate_sell_and_buy_affordability(budget, fha_loan, sale)
        price = result.mortgage.home_price
        payment = calculate_sell_and_buy_payment(price, fha_loan, sale)
        self.assertEqual(result.mortgage.exact_monthly, payment.mortgage.exact_monthly)
        self.assertLessEqual(payment.mortgage.exact_monthly.total, budget)
        self.assertGreater(
            calculate_sell_and_buy_payment(price + 1, fha_loan, sale).mortgage.exact_monthly.total,
            budget,
        )

        custom = replace(sale, down_payment_source=DownPaymentSource.CUSTOM)
        short = calculate_sell_and_buy_affordability(4000, fha_loan, custom)
        self.assertGreater(short.home_sale.cash_shortfall, 0)
        self.assertEqual(short.home_sale.cash_limited_max_price, 400000)
        self.assertEqual(short.home_sale.total_cash_to_close,
                         short.mortgage.down_payment_amount + short.home_sale.buyer_closing_costs)
