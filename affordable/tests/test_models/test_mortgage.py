from __future__ import annotations

import math
import time
from typing import Any
import unittest

from models.mortgage import (
    CalculatorMode,
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    MonthlyBreakdown,
    RoundedMonthlyBreakdown,
    calculate_affordability,
    calculate_down_payment_percent,
    calculate_max_home_price,
    calculate_monthly_breakdown,
    calculate_monthly_breakdown_shares,
    calculate_monthly_payment,
    is_pmi_warning_applicable,
    loan_payment_factor,
    round_monthly_breakdown,
)


class TestMortgageModel(unittest.TestCase):
    def test_calculator_mode_string_value(self) -> None:
        self.assertEqual(str(CalculatorMode.AFFORDABILITY), "affordability")
        self.assertEqual(str(CalculatorMode.PAYMENT), "payment")

    def test_calculate_affordability_baseline(self) -> None:
        result = calculate_affordability(
            1500.0,
            LoanAssumptions(20000.0, 5.0, 30.0, 50.0, 1.5, 0.75, 0.85),
        )
        self.assertEqual(result.home_price, 197638)
        self.assertEqual(result.total_loan_cost, 343296)
        self.assertEqual(result.total_loan_principal, 177638)
        self.assertEqual(result.total_loan_interest, 165658)

    def test_calculate_affordability_with_zero_interest(self) -> None:
        result = calculate_affordability(
            1500.0,
            LoanAssumptions(20000.0, 0.0, 30.0, 50.0, 1.5, 0.75, 0.85),
        )
        self.assertEqual(result.home_price, 283471)
        self.assertEqual(result.total_loan_principal, 263471)
        self.assertEqual(result.total_loan_cost, 263471)
        self.assertEqual(result.total_loan_interest, 0)

    def test_hoa_exceeding_monthly_payment_returns_zero(self) -> None:
        result = calculate_affordability(
            300.0,
            LoanAssumptions(20000.0, 6.0, 30.0, 500.0, 1.0, 0.5, 0.0),
        )
        self.assertEqual(result.home_price, 0)
        self.assertEqual(result.total_loan_cost, 0)
        self.assertEqual(result.total_loan_principal, 0)
        self.assertEqual(result.total_loan_interest, 0)

    def test_non_positive_loan_term_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            calculate_affordability(
                1500.0,
                LoanAssumptions(20000.0, 5.0, 0.0, 50.0, 1.5, 0.75, 0.0),
            )

    def test_calculate_monthly_breakdown_components(self) -> None:
        assumptions = LoanAssumptions(
            down_payment=20000.0,
            interest_rate=5.0,
            loan_term=30.0,
            hoa_monthly=50.0,
            property_tax=1.5,
            house_insurance=0.75,
            pmi=0.85,
        )
        breakdown = calculate_monthly_breakdown(299422.0, assumptions)
        self.assertEqual(f"{breakdown.principal_and_interest:.2f}", "1500.00")
        self.assertEqual(f"{breakdown.pmi:.2f}", "197.92")
        self.assertEqual(breakdown.hoa, 50.0)

    def test_standard_payment_ground_truth_cases(self) -> None:
        cases = [
            (
                "default_30yr",
                425000.0,
                LoanAssumptions(85000.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0),
                2940,
                (2066, 262, 262, 350, 0),
                (743715, 340000, 403715),
            ),
            (
                "default_15yr",
                425000.0,
                LoanAssumptions(85000.0, 6.125, 15.0, 350.0, 0.74, 0.74, 0.0),
                3766,
                (2892, 262, 262, 350, 0),
                (520582, 340000, 180582),
            ),
            (
                "zero_home_price",
                0.0,
                LoanAssumptions(50000.0, 6.5, 30.0, 400.0, 1.2, 0.5, 0.8),
                0,
                (0, 0, 0, 0, 0),
                (0, 0, 0),
            ),
            (
                "all_cash_equal",
                300000.0,
                LoanAssumptions(300000.0, 6.5, 30.0, 275.0, 1.2, 0.6, 0.85),
                725,
                (0, 300, 150, 275, 0),
                (0, 0, 0),
            ),
            (
                "all_cash_exceeds_price",
                300000.0,
                LoanAssumptions(450000.0, 6.5, 30.0, 275.0, 1.2, 0.6, 0.85),
                725,
                (0, 300, 150, 275, 0),
                (0, 0, 0),
            ),
            (
                "zero_interest_non_divisible",
                250000.0,
                LoanAssumptions(50000.0, 0.0, 30.0, 125.5, 1.15, 0.45, 0.0),
                1014,
                (555, 240, 94, 125, 0),
                (200000, 200000, 0),
            ),
            (
                "explicit_pmi_above_20pct_down",
                400000.0,
                LoanAssumptions(100000.0, 6.0, 30.0, 0.0, 1.2, 0.6, 0.8),
                2599,
                (1799, 400, 200, 0, 200),
                (647515, 300000, 347515),
            ),
            (
                "tiny_rate_0_01",
                500000.0,
                LoanAssumptions(100000.0, 0.01, 30.0, 150.0, 1.0, 0.5, 0.0),
                1888,
                (1113, 417, 208, 150, 0),
                (400602, 400000, 602),
            ),
            (
                "tiny_rate_1e_8",
                500000.0,
                LoanAssumptions(100000.0, 1e-8, 30.0, 150.0, 1.0, 0.5, 0.0),
                1886,
                (1111, 417, 208, 150, 0),
                (400000, 400000, 0),
            ),
            (
                "extreme_rate_10000pct",
                400000.0,
                LoanAssumptions(80000.0, 10000.0, 30.0, 200.0, 1.2, 0.6, 0.0),
                2667467,
                (2666667, 400, 200, 200, 0),
                (960000000, 320000, 959680000),
            ),
            (
                "reverse_case_1_equivalent",
                197638.0,
                LoanAssumptions(20000.0, 5.0, 30.0, 50.0, 1.5, 0.75, 0.85),
                1500,
                (954, 247, 123, 50, 126),
                (343296, 177638, 165658),
            ),
        ]
        for label, price, assumptions, exp_monthly, exp_parts, exp_totals in cases:
            with self.subTest(case=label):
                result = calculate_monthly_payment(price, assumptions)
                self.assertEqual(result.mode, CalculatorMode.PAYMENT)
                self.assertEqual(result.home_price, round(price))
                self.assertEqual(result.monthly_payment, exp_monthly)
                self.assertEqual(result.monthly_breakdown.total, exp_monthly)
                self.assertEqual(
                    (
                        result.monthly_breakdown.principal_and_interest,
                        result.monthly_breakdown.property_tax,
                        result.monthly_breakdown.house_insurance,
                        result.monthly_breakdown.hoa,
                        result.monthly_breakdown.pmi,
                    ),
                    exp_parts,
                )
                self.assertEqual(
                    (
                        result.total_loan_cost,
                        result.total_loan_principal,
                        result.total_loan_interest,
                    ),
                    exp_totals,
                )

    def test_ultra_tiny_rate_half_dollar_preserves_additive_totals(self) -> None:
        for term in (1.0, 15.0, 30.0, 49.0):
            with self.subTest(term=term):
                result = calculate_monthly_payment(
                    100001.5,
                    LoanAssumptions(
                        down_payment=0.0,
                        interest_rate=1e-16,
                        loan_term=term,
                    ),
                )
                self.assertGreaterEqual(result.total_loan_interest, 0)
                self.assertEqual(
                    result.total_loan_cost,
                    result.total_loan_principal + result.total_loan_interest,
                )

    def test_hamilton_rounding_tie_break_order(self) -> None:
        cases = [
            (
                "five_way_0_40",
                LoanAssumptions(45696.0, 0.0, 30.0, 100.4, 1.004, 1.004, 1.25),
                120000.0,
                (207, 101, 100, 100, 77),
                585,
            ),
            (
                "five_way_0_50_odd",
                LoanAssumptions(29100.0, 0.0, 30.0, 100.5, 1.005, 1.005, 2.0),
                120000.0,
                (253, 101, 101, 100, 151),
                706,
            ),
            (
                "five_way_0_50_even",
                LoanAssumptions(29100.0, 0.0, 30.0, 101.5, 1.005, 1.005, 2.0),
                120000.0,
                (253, 101, 100, 101, 151),
                706,
            ),
            (
                "five_way_0_60",
                LoanAssumptions(47424.0, 0.0, 30.0, 100.6, 1.006, 1.006, 1.25),
                120000.0,
                (202, 101, 101, 100, 75),
                579,
            ),
        ]
        for label, assumptions, price, exp_parts, exp_total in cases:
            with self.subTest(case=label):
                result = calculate_monthly_payment(price, assumptions)
                b = result.monthly_breakdown
                self.assertEqual(
                    (
                        b.principal_and_interest,
                        b.property_tax,
                        b.house_insurance,
                        b.hoa,
                        b.pmi,
                    ),
                    exp_parts,
                )
                self.assertEqual(b.total, exp_total)
                self.assertEqual(result.monthly_payment, exp_total)

    def test_hamilton_rounding_preserves_zero_and_exact_integers(self) -> None:
        exact = MonthlyBreakdown(
            principal_and_interest=1000.0,
            property_tax=200.6,
            house_insurance=0.0,
            hoa=350.0,
            pmi=0.0,
        )
        rounded = round_monthly_breakdown(exact)
        self.assertEqual(rounded.principal_and_interest, 1000)
        self.assertEqual(rounded.property_tax, 201)
        self.assertEqual(rounded.house_insurance, 0)
        self.assertEqual(rounded.hoa, 350)
        self.assertEqual(rounded.pmi, 0)
        self.assertEqual(rounded.total, 1551)

        large = MonthlyBreakdown(
            principal_and_interest=5e11 + 0.6,
            property_tax=0.0,
            house_insurance=0.0,
            hoa=100.0,
            pmi=0.0,
        )
        rounded_large = round_monthly_breakdown(large)
        self.assertEqual(rounded_large.principal_and_interest, 500_000_000_001)
        self.assertEqual(rounded_large.hoa, 100)
        self.assertEqual(rounded_large.total, 500_000_000_101)

    def test_reverse_affordability_regimes_and_boundaries(self) -> None:
        cases = [
            (
                "form_defaults",
                3000.0,
                LoanAssumptions(85000.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0),
                (433202, 761656, 348202, 413454),
            ),
            (
                "cash_only_exact",
                1000.0,
                LoanAssumptions(500000.0, 6.0, 30.0, 200.0, 2.0, 1.0, 0.5),
                (320000, 0, 0, 0),
            ),
            (
                "cash_only_non_int",
                1000.0,
                LoanAssumptions(500000.0, 6.0, 30.0, 200.0, 1.5, 0.75, 0.5),
                (426666, 0, 0, 0),
            ),
            (
                "breakpoint_exact_d",
                400.0,
                LoanAssumptions(200000.0, 6.0, 30.0, 100.0, 1.2, 0.6, 0.5),
                (200000, 0, 0, 0),
            ),
            (
                "breakpoint_float_trap",
                300.0,
                LoanAssumptions(100000.0, 6.0, 30.0, 200.0, 0.7, 0.5, 0.5),
                (100000, 0, 0, 0),
            ),
            (
                "zero_non_loan_hoa_eq_budget",
                500.0,
                LoanAssumptions(20000.75, 6.0, 30.0, 500.0, 0.0, 0.0, 0.5),
                (20000, 0, 0, 0),
            ),
            (
                "zero_budget_zero_hoa_cash",
                0.0,
                LoanAssumptions(20000.0, 6.0, 30.0, 0.0, 0.0, 0.0, 0.0),
                (20000, 0, 0, 0),
            ),
            (
                "pos_tax_hoa_eq_budget",
                500.0,
                LoanAssumptions(20000.0, 6.0, 30.0, 500.0, 1.0, 0.0, 0.0),
                (0, 0, 0, 0),
            ),
            (
                "unrounded_pmi_loan_amount",
                2000.0,
                LoanAssumptions(20000.5, 0.0, 30.0, 0.0, 0.0, 0.0, 12.0),
                (176522, 156522, 156522, 0),
            ),
            (
                "extreme_200pct_50yr",
                5000.0,
                LoanAssumptions(20000.0, 200.0, 50.0, 0.0, 1.0, 0.5, 0.0),
                (49627, 2962700, 29627, 2933073),
            ),
            (
                "huge_10m_budget",
                10_000_000.0,
                LoanAssumptions(500_000.0, 6.0, 30.0, 1000.0, 1.2, 0.5, 0.0),
                (1349401749, 2911445107, 1348901749, 1562543358),
            ),
            (
                "huge_1e12_budget",
                1e12,
                LoanAssumptions(1e6, 6.0, 30.0, 500.0, 1.5, 0.75, 0.5),
                (120668427756000, 260448547071298, 120668426756000, 139780120315298),
            ),
        ]
        for label, budget, assumptions, expected in cases:
            with self.subTest(case=label):
                result = calculate_affordability(budget, assumptions)
                self.assertEqual(result.mode, CalculatorMode.AFFORDABILITY)
                self.assertEqual(
                    (
                        result.home_price,
                        result.total_loan_cost,
                        result.total_loan_principal,
                        result.total_loan_interest,
                    ),
                    expected,
                )
                self.assertEqual(result.monthly_payment, result.monthly_breakdown.total)

    def test_huge_budget_runs_in_constant_time_without_hanging(self) -> None:
        assumptions = LoanAssumptions(1e6, 5.0, 30.0, 500.0, 1.5, 0.75, 0.5)
        budget = 5.995081060153656e16
        start = time.monotonic()
        result = calculate_affordability(budget, assumptions)
        elapsed = time.monotonic() - start
        self.assertGreater(result.home_price, 0)
        self.assertLessEqual(result.exact_monthly.total, budget)
        self.assertLess(elapsed, 0.1)

    def test_reverse_and_standard_round_trip_invariants(self) -> None:
        scenarios = [
            (2400.0, LoanAssumptions(50000.0, 6.125, 30.0, 350.0, 0.74, 0.34, 0.5)),
            (3000.0, LoanAssumptions(85000.0, 6.125, 15.0, 350.0, 0.74, 0.74, 0.0)),
            (1500.0, LoanAssumptions(20000.0, 0.0, 30.0, 50.0, 1.5, 0.75, 0.85)),
            (1000.0, LoanAssumptions(500000.0, 6.0, 30.0, 200.0, 1.5, 0.75, 0.5)),
        ]
        for budget, assumptions in scenarios:
            reverse = calculate_affordability(budget, assumptions)
            forward = calculate_monthly_payment(reverse.home_price, assumptions)
            self.assertLessEqual(forward.exact_monthly.total, budget)
            self.assertGreater(
                calculate_monthly_breakdown(reverse.home_price + 1, assumptions).total,
                budget,
            )
            self.assertEqual(reverse.total_loan_cost, forward.total_loan_cost)
            self.assertEqual(reverse.total_loan_principal, forward.total_loan_principal)
            self.assertEqual(reverse.total_loan_interest, forward.total_loan_interest)
            self.assertEqual(reverse.monthly_breakdown, forward.monthly_breakdown)
            self.assertEqual(
                calculate_max_home_price(forward.exact_monthly.total, assumptions),
                reverse.home_price,
            )

    def test_validation_rejects_negative_non_finite_and_bool(self) -> None:
        valid = LoanAssumptions(50000.0, 6.0, 30.0, 200.0, 1.0, 0.5, 0.0)
        for bad_value in (-1.0, math.nan, math.inf, -math.inf, True, False):
            with self.assertRaises(ValueError):
                calculate_monthly_payment(bad_value, valid)
            with self.assertRaises(ValueError):
                calculate_affordability(bad_value, valid)
            with self.assertRaises(ValueError):
                calculate_monthly_payment(
                    300000.0,
                    LoanAssumptions(bad_value, 6.0, 30.0),
                )
            with self.assertRaises(ValueError):
                round_monthly_breakdown(
                    MonthlyBreakdown(principal_and_interest=bad_value)
                )

        for bad_term in (0.0, -15.0, math.nan, math.inf, False, 1e308, 1e-320):
            with self.assertRaises(ValueError):
                calculate_monthly_payment(
                    300000.0, LoanAssumptions(50000.0, 6.0, bad_term)
                )
            with self.assertRaises(ValueError):
                calculate_affordability(
                    2000.0, LoanAssumptions(20000.0, 0.0, bad_term)
                )


class TestMortgagePercentAndPolicy(unittest.TestCase):
    def test_down_payment_unit_string_value(self) -> None:
        self.assertEqual(str(DownPaymentUnit.DOLLARS), "dollars")
        self.assertEqual(str(DownPaymentUnit.PERCENT), "percent")

    def test_standard_payment_percent_ground_truth_cases(self) -> None:
        pct = DownPaymentUnit.PERCENT
        cases = [
            (
                "default_20pct_equiv",
                425000.0,
                LoanAssumptions(20.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct),
                2940,
                (2066, 262, 262, 350, 0),
                (743715, 340000, 403715),
                85000,
            ),
            (
                "zero_pct_down",
                425000.0,
                LoanAssumptions(0.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct),
                3457,
                (2583, 262, 262, 350, 0),
                (929644, 425000, 504644),
                0,
            ),
            (
                "conventional_3_5pct_with_pmi",
                425000.0,
                LoanAssumptions(3.5, 6.125, 30.0, 350.0, 0.74, 0.74, 0.55, pct),
                3554,
                (2492, 262, 262, 350, 188),
                (897107, 410125, 486982),
                14875,
            ),
            (
                "ten_pct_15yr",
                425000.0,
                LoanAssumptions(10.0, 5.875, 15.0, 200.0, 1.1, 0.5, 0.5, pct),
                4128,
                (3202, 390, 177, 200, 159),
                (576356, 382500, 193856),
                42500,
            ),
            (
                "boundary_19_6pct",
                100000.0,
                LoanAssumptions(19.6, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0, pct),
                607,
                (482, 83, 42, 0, 0),
                (173534, 80400, 93134),
                19600,
            ),
            (
                "boundary_19_99pct",
                100000.0,
                LoanAssumptions(19.99, 6.0, 30.0, 0.0, 1.0, 0.5, 0.0, pct),
                605,
                (480, 83, 42, 0, 0),
                (172692, 80010, 92682),
                19990,
            ),
            (
                "odd_dollar_50pct_100001",
                100001.0,
                LoanAssumptions(50.0, 6.0, 30.0, 100.0, 1.2, 0.6, 0.0, pct),
                550,
                (300, 100, 50, 100, 0),
                (107920, 50000, 57920),
                50001,
            ),
            (
                "odd_dollar_50pct_100003",
                100003.0,
                LoanAssumptions(50.0, 6.0, 30.0, 100.0, 1.2, 0.6, 0.0, pct),
                550,
                (300, 100, 50, 100, 0),
                (107922, 50002, 57920),
                50001,
            ),
            (
                "sterbenz_99_9999pct",
                100_000_000.0,
                LoanAssumptions(99.9999, 6.0, 30.0, 500.0, 0.0, 0.0, 0.0, pct),
                501,
                (1, 0, 0, 500, 0),
                (216, 100, 116),
                99_999_900,
            ),
            (
                "all_cash_100pct_with_pmi",
                400000.0,
                LoanAssumptions(100.0, 6.5, 30.0, 275.0, 0.0, 0.0, 0.85, pct),
                275,
                (0, 0, 0, 275, 0),
                (0, 0, 0),
                400000,
            ),
            (
                "zero_price_percent",
                0.0,
                LoanAssumptions(20.0, 6.5, 30.0, 400.0, 1.2, 0.5, 0.8, pct),
                0,
                (0, 0, 0, 0, 0),
                (0, 0, 0),
                0,
            ),
            (
                "zero_interest_20pct",
                250000.0,
                LoanAssumptions(20.0, 0.0, 30.0, 125.5, 1.15, 0.45, 0.0, pct),
                1014,
                (555, 240, 94, 125, 0),
                (200000, 200000, 0),
                50000,
            ),
        ]
        for label, price, assumptions, exp_monthly, exp_parts, exp_totals, exp_dp in cases:
            with self.subTest(case=label):
                result = calculate_monthly_payment(price, assumptions)
                self.assertEqual(result.mode, CalculatorMode.PAYMENT)
                self.assertEqual(result.monthly_payment, exp_monthly)
                self.assertEqual(result.down_payment_amount, exp_dp)
                self.assertEqual(
                    result.down_payment_amount + result.total_loan_principal,
                    result.home_price,
                )
                self.assertEqual(
                    (
                        result.monthly_breakdown.principal_and_interest,
                        result.monthly_breakdown.property_tax,
                        result.monthly_breakdown.house_insurance,
                        result.monthly_breakdown.hoa,
                        result.monthly_breakdown.pmi,
                    ),
                    exp_parts,
                )
                self.assertEqual(
                    (
                        result.total_loan_cost,
                        result.total_loan_principal,
                        result.total_loan_interest,
                    ),
                    exp_totals,
                )

    def test_percent_tiny_rate_and_dollars_all_cash_accounting_identity(self) -> None:
        tiny = calculate_monthly_payment(
            100000.0,
            LoanAssumptions(
                down_payment=12.3445,
                interest_rate=1e-16,
                loan_term=30.0,
                down_payment_unit=DownPaymentUnit.PERCENT,
            ),
        )
        self.assertGreaterEqual(tiny.total_loan_interest, 0)
        self.assertEqual(
            tiny.total_loan_cost,
            tiny.total_loan_principal + tiny.total_loan_interest,
        )
        self.assertEqual(
            tiny.down_payment_amount + tiny.total_loan_principal,
            tiny.home_price,
        )

        dollars_excess = calculate_monthly_payment(
            300000.0,
            LoanAssumptions(450000.0, 6.5, 30.0, 275.0, 1.2, 0.6, 0.85),
        )
        self.assertEqual(dollars_excess.down_payment_amount, 300000)
        self.assertEqual(dollars_excess.total_loan_principal, 0)

    def test_reverse_affordability_percent_ground_truth_cases(self) -> None:
        pct = DownPaymentUnit.PERCENT
        cases = [
            (
                "defaults_20pct_30yr",
                3000.0,
                LoanAssumptions(20.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct),
                434838,
                3000,
                (2114, 268, 268, 350, 0),
                (760931, 347870, 413061),
                86968,
            ),
            (
                "defaults_20pct_15yr",
                3000.0,
                LoanAssumptions(20.0, 6.125, 15.0, 350.0, 0.74, 0.74, 0.0, pct),
                329670,
                3000,
                (2244, 203, 203, 350, 0),
                (403813, 263736, 140077),
                65934,
            ),
            (
                "conventional_3_5pct_with_pmi",
                3000.0,
                LoanAssumptions(3.5, 6.125, 30.0, 350.0, 0.74, 0.74, 0.55, pct),
                351502,
                3000,
                (2061, 217, 217, 350, 155),
                (741964, 339199, 402765),
                12303,
            ),
            (
                "zero_pct_down",
                3000.0,
                LoanAssumptions(0.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.85, pct),
                330515,
                3000,
                (2008, 204, 204, 350, 234),
                (722968, 330515, 392453),
                0,
            ),
            (
                "ten_pct_down",
                3000.0,
                LoanAssumptions(10.0, 6.5, 30.0, 250.0, 1.2, 0.6, 0.5, pct),
                363582,
                3000,
                (2068, 364, 182, 250, 136),
                (744580, 327224, 417356),
                36358,
            ),
            (
                "boundary_19_99pct",
                3000.0,
                LoanAssumptions(19.99, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct),
                434795,
                3000,
                (2114, 268, 268, 350, 0),
                (760951, 347879, 413072),
                86916,
            ),
            (
                "fifty_pct_odd_tie",
                3000.0,
                LoanAssumptions(50.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct),
                620407,
                3000,
                (1885, 383, 382, 350, 0),
                (678538, 310204, 368334),
                310203,
            ),
            (
                "near_100_99_9999pct",
                3000.0,
                LoanAssumptions(99.9999, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct),
                2148638,
                3000,
                (0, 1325, 1325, 350, 0),
                (5, 2, 3),
                2148636,
            ),
            (
                "all_cash_100pct_with_tax_ins",
                3000.0,
                LoanAssumptions(100.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.85, pct),
                2148648,
                3000,
                (0, 1325, 1325, 350, 0),
                (0, 0, 0),
                2148648,
            ),
            (
                "zero_interest_20pct",
                2000.0,
                LoanAssumptions(20.0, 0.0, 30.0, 200.0, 1.2, 0.6, 0.0, pct),
                483582,
                2000,
                (1075, 483, 242, 200, 0),
                (386866, 386866, 0),
                96716,
            ),
        ]
        for (
            label,
            budget,
            assumptions,
            exp_price,
            exp_monthly,
            exp_parts,
            exp_totals,
            exp_dp,
        ) in cases:
            with self.subTest(case=label):
                result = calculate_affordability(budget, assumptions)
                self.assertEqual(result.mode, CalculatorMode.AFFORDABILITY)
                self.assertEqual(result.home_price, exp_price)
                self.assertEqual(result.monthly_payment, exp_monthly)
                self.assertEqual(result.down_payment_amount, exp_dp)
                self.assertEqual(
                    result.down_payment_amount + result.total_loan_principal,
                    result.home_price,
                )
                self.assertEqual(
                    (
                        result.monthly_breakdown.principal_and_interest,
                        result.monthly_breakdown.property_tax,
                        result.monthly_breakdown.house_insurance,
                        result.monthly_breakdown.hoa,
                        result.monthly_breakdown.pmi,
                    ),
                    exp_parts,
                )
                self.assertEqual(
                    (
                        result.total_loan_cost,
                        result.total_loan_principal,
                        result.total_loan_interest,
                    ),
                    exp_totals,
                )
                self.assertLessEqual(result.exact_monthly.total, budget)
                self.assertGreater(
                    calculate_monthly_breakdown(result.home_price + 1, assumptions).total,
                    budget,
                )

    def test_reverse_percent_edge_cases_unbounded_and_huge_budgets(self) -> None:
        pct = DownPaymentUnit.PERCENT
        unbounded = LoanAssumptions(100.0, 6.0, 30.0, 350.0, 0.0, 0.0, 0.85, pct)
        below_hoa = calculate_affordability(300.0, unbounded)
        self.assertEqual(below_hoa.home_price, 0)
        self.assertEqual(below_hoa.down_payment_amount, 0)

        with self.assertRaisesRegex(ValueError, "100% down payment"):
            calculate_affordability(350.0, unbounded)
        with self.assertRaisesRegex(ValueError, "100% down payment"):
            calculate_affordability(1000.0, unbounded)
        with self.assertRaisesRegex(ValueError, "100% down payment"):
            calculate_affordability(
                0.0, LoanAssumptions(100.0, 6.0, 30.0, 0.0, 0.0, 0.0, 0.0, pct)
            )

        zero_net = calculate_affordability(
            1000.0, LoanAssumptions(100.0, 6.0, 30.0, 1000.0, 1e-16, 0.0, 0.0, pct)
        )
        self.assertEqual(zero_net.home_price, 0)

        all_cash_extreme_loan = calculate_affordability(
            1200.0, LoanAssumptions(100.0, 1e308, 1e-305, 200.0, 1.0, 0.0, 0.0, pct)
        )
        self.assertEqual(all_cash_extreme_loan.home_price, 1_200_000)

        huge = calculate_affordability(
            1e12, LoanAssumptions(20.0, 6.0, 30.0, 500.0, 1.5, 0.75, 0.5, pct)
        )
        self.assertEqual(huge.home_price, 142760523797909)

        start = time.monotonic()
        ultra = calculate_affordability(
            1e16, LoanAssumptions(20.0, 6.0, 30.0, 500.0, 1.5, 0.75, 0.5, pct)
        )
        self.assertGreater(ultra.home_price, 0)
        self.assertLessEqual(ultra.exact_monthly.total, 1e16)
        self.assertLess(time.monotonic() - start, 0.1)

    def test_percent_validation_rejects_out_of_range_and_bad_unit(self) -> None:
        pct = DownPaymentUnit.PERCENT
        for bad_pct in (-0.1, 100.0001, 150.0, math.nan, math.inf, True, False):
            assumptions = LoanAssumptions(bad_pct, 6.0, 30.0, 350.0, 0.74, 0.74, 0.0, pct)
            with self.assertRaises(ValueError):
                calculate_monthly_payment(0.0, assumptions)
            with self.assertRaises(ValueError):
                calculate_affordability(100.0, assumptions)

        bad_units: tuple[Any, ...] = ("percent", "dollars", None, 1, True)
        for bad_unit in bad_units:
            bad_assumptions = LoanAssumptions(
                20.0, 6.0, 30.0, down_payment_unit=bad_unit
            )
            with self.assertRaises(ValueError):
                calculate_monthly_payment(400000.0, bad_assumptions)
            with self.assertRaises(ValueError):
                calculate_affordability(3000.0, bad_assumptions)

    def test_reverse_and_standard_percent_round_trip_invariants(self) -> None:
        pct = DownPaymentUnit.PERCENT
        scenarios = [
            (3000.0, LoanAssumptions(20.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0, pct)),
            (3000.0, LoanAssumptions(3.5, 6.125, 30.0, 350.0, 0.74, 0.74, 0.55, pct)),
            (3000.0, LoanAssumptions(100.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.85, pct)),
            (2000.0, LoanAssumptions(0.0, 0.0, 30.0, 100.0, 1.2, 0.6, 0.0, pct)),
        ]
        for budget, assumptions in scenarios:
            reverse = calculate_affordability(budget, assumptions)
            forward = calculate_monthly_payment(reverse.home_price, assumptions)
            self.assertEqual(reverse.total_loan_cost, forward.total_loan_cost)
            self.assertEqual(reverse.total_loan_principal, forward.total_loan_principal)
            self.assertEqual(reverse.total_loan_interest, forward.total_loan_interest)
            self.assertEqual(reverse.down_payment_amount, forward.down_payment_amount)
            self.assertEqual(reverse.monthly_breakdown, forward.monthly_breakdown)
            self.assertEqual(
                calculate_max_home_price(forward.exact_monthly.total, assumptions),
                reverse.home_price,
            )

    def test_loan_type_string_value_and_pmi_policy(self) -> None:
        self.assertEqual(str(LoanType.CONVENTIONAL), "conventional")
        self.assertEqual(str(LoanType.VA), "va")
        self.assertTrue(LoanType.CONVENTIONAL.allows_pmi)
        self.assertFalse(LoanType.VA.allows_pmi)

    def test_va_purchase_fee_uses_the_base_loan_and_exact_down_payment(self) -> None:
        for down, principal in (
            (0, 204_300),
            (9_999, 194_086),
            (10_000, 192_850),
            (19_999, 182_701),
            (20_000, 182_250),
            (200_000, 0),
        ):
            with self.subTest(down=down):
                assumptions = LoanAssumptions(down, 0, 30, loan_type=LoanType.VA)
                result = calculate_monthly_payment(200_000, assumptions)
                self.assertEqual(result.total_loan_principal, principal)
                self.assertEqual(result.down_payment_amount, down)
                self.assertEqual(result.total_loan_cost, principal)
                self.assertEqual(
                    calculate_max_home_price(result.exact_monthly.total, assumptions), 200_000
                )

    def test_va_loan_ignores_pmi_across_payment_and_affordability_modes(self) -> None:
        scenarios = [
            (
                "dollars_zero_down",
                425000.0,
                3000.0,
                LoanAssumptions(
                    down_payment=0.0,
                    interest_rate=6.125,
                    loan_term=30.0,
                    hoa_monthly=350.0,
                    property_tax=0.74,
                    house_insurance=0.74,
                    pmi=0.85,
                    down_payment_unit=DownPaymentUnit.DOLLARS,
                    loan_type=LoanType.VA,
                ),
            ),
            (
                "percent_zero_down",
                425000.0,
                3000.0,
                LoanAssumptions(
                    down_payment=0.0,
                    interest_rate=6.125,
                    loan_term=30.0,
                    hoa_monthly=350.0,
                    property_tax=0.74,
                    house_insurance=0.74,
                    pmi=0.85,
                    down_payment_unit=DownPaymentUnit.PERCENT,
                    loan_type=LoanType.VA,
                ),
            ),
            (
                "percent_ten_down_15yr",
                425000.0,
                3500.0,
                LoanAssumptions(
                    down_payment=10.0,
                    interest_rate=5.875,
                    loan_term=15.0,
                    hoa_monthly=200.0,
                    property_tax=1.1,
                    house_insurance=0.5,
                    pmi=0.5,
                    down_payment_unit=DownPaymentUnit.PERCENT,
                    loan_type=LoanType.VA,
                ),
            ),
        ]
        for label, price, budget, va_assumptions in scenarios:
            with self.subTest(case=label):
                conventional_zero_pmi = LoanAssumptions(
                    down_payment=va_assumptions.down_payment,
                    interest_rate=va_assumptions.interest_rate,
                    loan_term=va_assumptions.loan_term,
                    hoa_monthly=va_assumptions.hoa_monthly,
                    property_tax=va_assumptions.property_tax,
                    house_insurance=va_assumptions.house_insurance,
                    pmi=0.0,
                    down_payment_unit=va_assumptions.down_payment_unit,
                    loan_type=LoanType.CONVENTIONAL,
                )
                va_payment = calculate_monthly_payment(price, va_assumptions)
                conv_payment = calculate_monthly_payment(price, conventional_zero_pmi)
                self.assertEqual(va_payment.exact_monthly.pmi, 0.0)
                self.assertEqual(va_payment.monthly_breakdown.pmi, 0)
                self.assertGreater(va_payment.monthly_payment, conv_payment.monthly_payment)

                va_afford = calculate_affordability(budget, va_assumptions)
                conv_afford = calculate_affordability(budget, conventional_zero_pmi)
                self.assertEqual(va_afford.exact_monthly.pmi, 0.0)
                self.assertEqual(va_afford.monthly_breakdown.pmi, 0)
                self.assertLess(va_afford.home_price, conv_afford.home_price)

                round_trip = calculate_monthly_payment(va_afford.home_price, va_assumptions)
                self.assertEqual(round_trip.monthly_breakdown, va_afford.monthly_breakdown)
                self.assertEqual(
                    calculate_max_home_price(round_trip.exact_monthly.total, va_assumptions),
                    va_afford.home_price,
                )

    def test_loan_type_validation_rejects_bad_type_and_invalid_pmi_on_va(self) -> None:
        bad_types: tuple[Any, ...] = ("va", "conventional", None, 1, True)
        for bad_type in bad_types:
            bad_assumptions = LoanAssumptions(20.0, 6.0, 30.0, loan_type=bad_type)
            with self.assertRaises(ValueError):
                calculate_monthly_payment(400000.0, bad_assumptions)
            with self.assertRaises(ValueError):
                calculate_affordability(3000.0, bad_assumptions)

        for bad_pmi in (-0.5, math.nan, math.inf, True, False):
            bad_va = LoanAssumptions(
                0.0, 6.0, 30.0, pmi=bad_pmi, loan_type=LoanType.VA
            )
            with self.assertRaises(ValueError):
                calculate_monthly_payment(400000.0, bad_va)
            with self.assertRaises(ValueError):
                calculate_affordability(3000.0, bad_va)

    def test_monthly_breakdown_shares_sum_to_100_and_preserve_zeros(self) -> None:
        default_result = calculate_monthly_payment(
            425000.0,
            LoanAssumptions(85000.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0),
        )
        shares = calculate_monthly_breakdown_shares(default_result.monthly_breakdown)
        self.assertEqual(
            shares.to_dict(),
            {
                "principal_and_interest": 70,
                "property_tax": 9,
                "house_insurance": 9,
                "hoa": 12,
                "pmi": 0,
            },
        )
        self.assertEqual(sum(shares.to_dict().values()), 100)

        all_cash = calculate_monthly_payment(
            300000.0,
            LoanAssumptions(300000.0, 6.5, 30.0, 275.0, 1.2, 0.6, 0.85),
        )
        cash_shares = calculate_monthly_breakdown_shares(all_cash.monthly_breakdown)
        self.assertEqual(cash_shares.principal_and_interest, 0)
        self.assertEqual(cash_shares.pmi, 0)
        self.assertEqual(sum(cash_shares.to_dict().values()), 100)

        empty_shares = calculate_monthly_breakdown_shares(RoundedMonthlyBreakdown())
        self.assertEqual(sum(empty_shares.to_dict().values()), 0)

        three_way_tie = calculate_monthly_breakdown_shares(
            RoundedMonthlyBreakdown(
                principal_and_interest=100,
                property_tax=100,
                house_insurance=100,
                hoa=0,
                pmi=0,
            )
        )
        self.assertEqual(
            (
                three_way_tie.principal_and_interest,
                three_way_tie.property_tax,
                three_way_tie.house_insurance,
                three_way_tie.hoa,
                three_way_tie.pmi,
            ),
            (34, 33, 33, 0, 0),
        )

    def test_loan_payment_factor_zero_rate_and_va_policy(self) -> None:
        zero_rate = LoanAssumptions(0.0, 0.0, 30.0, pmi=0.6)
        self.assertAlmostEqual(loan_payment_factor(zero_rate), 1.0 / 360.0 + 0.6 / 1200.0)

        va_zero_rate = LoanAssumptions(0.0, 0.0, 30.0, pmi=0.6, loan_type=LoanType.VA)
        self.assertAlmostEqual(loan_payment_factor(va_zero_rate), 1.0 / 360.0)

        conv_zero_pmi = LoanAssumptions(0.0, 6.125, 30.0, pmi=0.0)
        va_with_pmi = LoanAssumptions(0.0, 6.125, 30.0, pmi=0.85, loan_type=LoanType.VA)
        self.assertEqual(loan_payment_factor(va_with_pmi), loan_payment_factor(conv_zero_pmi))

    def test_buy_only_down_payment_percent_and_pmi_warning_policy(self) -> None:
        base = LoanAssumptions(19600.0, 6.0, 30.0)
        self.assertEqual(calculate_down_payment_percent(base, 100000), 20)
        self.assertIsNone(calculate_down_payment_percent(base, 0))
        self.assertEqual(
            calculate_down_payment_percent(LoanAssumptions(150000.0, 6.0, 30.0), 100000),
            100,
        )
        self.assertEqual(
            calculate_down_payment_percent(
                LoanAssumptions(19.6, 6.0, 30.0, down_payment_unit=DownPaymentUnit.PERCENT),
                100000,
            ),
            19.6,
        )
        self.assertEqual(
            calculate_down_payment_percent(
                LoanAssumptions(20.0, 6.0, 30.0, down_payment_unit=DownPaymentUnit.PERCENT),
                100000,
            ),
            20,
        )

        financed = calculate_monthly_payment(100000.0, LoanAssumptions(19400.0, 6.0, 30.0))
        self.assertTrue(
            is_pmi_warning_applicable(LoanType.CONVENTIONAL, 19, 0.0, financed)
        )
        self.assertFalse(
            is_pmi_warning_applicable(LoanType.CONVENTIONAL, 20, 0.0, financed)
        )
        self.assertFalse(
            is_pmi_warning_applicable(LoanType.CONVENTIONAL, 19, 0.5, financed)
        )
        self.assertFalse(is_pmi_warning_applicable(LoanType.VA, 19, 0.0, financed))
        self.assertFalse(
            is_pmi_warning_applicable(LoanType.CONVENTIONAL, None, 0.0, financed)
        )
        all_cash = calculate_monthly_payment(100000.0, LoanAssumptions(100000.0, 6.0, 30.0))
        self.assertFalse(
            is_pmi_warning_applicable(LoanType.CONVENTIONAL, 10, 0.0, all_cash)
        )


if __name__ == "__main__":
    unittest.main()
