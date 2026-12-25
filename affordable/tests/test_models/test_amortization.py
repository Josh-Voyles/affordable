from __future__ import annotations

import math
import unittest

from models.amortization import calculate_amortization_schedule
from models.mortgage import (
    DownPaymentUnit,
    LoanAssumptions,
    LoanType,
    calculate_affordability,
    calculate_monthly_payment,
)


class TestAmortizationSchedule(unittest.TestCase):
    def test_amortization_schedule_baseline_invariants_and_ground_truth(self) -> None:
        assumptions_30 = LoanAssumptions(85000.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0)
        result_30 = calculate_monthly_payment(425000.0, assumptions_30)
        schedule_30 = calculate_amortization_schedule(result_30, assumptions_30)
        self.assertIsNotNone(schedule_30)
        assert schedule_30 is not None
        self.assertEqual(schedule_30.loan_term_years, 30)
        self.assertEqual(schedule_30.total_months, 360)
        self.assertEqual(len(schedule_30.yearly), 30)
        self.assertEqual(len(schedule_30.monthly), 360)
        self.assertEqual(schedule_30.principal_exceeds_interest_month, 225)
        self.assertEqual(schedule_30.month_one_principal, schedule_30.monthly[0].principal)
        self.assertEqual(schedule_30.month_one_interest, schedule_30.monthly[0].interest)
        self.assertIsNone(schedule_30.pmi_dropoff)
        self.assertIsNone(schedule_30.accelerated)
        self.assertEqual(
            sum(point.principal for point in schedule_30.yearly),
            result_30.total_loan_principal,
        )
        self.assertEqual(
            sum(point.interest for point in schedule_30.yearly),
            result_30.total_loan_interest,
        )
        self.assertEqual(
            sum(point.principal for point in schedule_30.monthly),
            result_30.total_loan_principal,
        )
        self.assertEqual(
            sum(point.interest for point in schedule_30.monthly),
            result_30.total_loan_interest,
        )
        self.assertEqual(schedule_30.yearly[-1].ending_balance, 0)
        self.assertEqual(schedule_30.yearly[-1].equity, result_30.home_price)
        self.assertEqual(schedule_30.yearly[-1].equity_percent, 100.0)
        self.assertEqual(schedule_30.monthly[-1].ending_balance, 0)

        prev_balance = result_30.total_loan_principal
        for idx, year_point in enumerate(schedule_30.yearly):
            chunk = schedule_30.monthly[idx * 12:(idx + 1) * 12]
            self.assertEqual(year_point.period, idx + 1)
            self.assertEqual(year_point.principal, sum(m.principal for m in chunk))
            self.assertEqual(year_point.interest, sum(m.interest for m in chunk))
            self.assertEqual(year_point.ending_balance, chunk[-1].ending_balance)
            self.assertEqual(
                year_point.equity, result_30.home_price - year_point.ending_balance
            )
            self.assertLessEqual(year_point.ending_balance, prev_balance)
            prev_balance = year_point.ending_balance

        assumptions_15 = LoanAssumptions(85000.0, 6.125, 15.0, 350.0, 0.74, 0.74, 0.0)
        afford_15 = calculate_affordability(3000.0, assumptions_15)
        schedule_15 = calculate_amortization_schedule(afford_15, assumptions_15)
        self.assertIsNotNone(schedule_15)
        assert schedule_15 is not None
        self.assertEqual(schedule_15.loan_term_years, 15)
        self.assertEqual(schedule_15.total_months, 180)
        self.assertEqual(schedule_15.principal_exceeds_interest_month, 45)
        self.assertEqual(
            sum(point.principal for point in schedule_15.yearly),
            afford_15.total_loan_principal,
        )
        self.assertEqual(
            sum(point.interest for point in schedule_15.yearly),
            afford_15.total_loan_interest,
        )
        self.assertEqual(schedule_15.yearly[-1].ending_balance, 0)

    def test_amortization_schedule_all_cash_zero_price_and_zero_interest(self) -> None:
        all_cash_assumptions = LoanAssumptions(
            300000.0, 6.5, 30.0, 275.0, 1.2, 0.6, 0.85
        )
        all_cash = calculate_monthly_payment(300000.0, all_cash_assumptions)
        self.assertIsNone(
            calculate_amortization_schedule(all_cash, all_cash_assumptions)
        )

        zero_price = calculate_monthly_payment(0.0, all_cash_assumptions)
        self.assertIsNone(
            calculate_amortization_schedule(zero_price, all_cash_assumptions)
        )

        zero_rate_assumptions = LoanAssumptions(
            50000.0, 0.0, 30.0, 125.5, 1.15, 0.45, 0.0
        )
        zero_rate = calculate_monthly_payment(250000.0, zero_rate_assumptions)
        schedule = calculate_amortization_schedule(
            zero_rate, zero_rate_assumptions, extra_monthly_principal=200.0
        )
        self.assertIsNotNone(schedule)
        assert schedule is not None
        self.assertEqual(schedule.principal_exceeds_interest_month, 1)
        self.assertTrue(all(point.interest == 0 for point in schedule.monthly))
        self.assertEqual(
            sum(point.principal for point in schedule.monthly),
            zero_rate.total_loan_principal,
        )
        self.assertIsNotNone(schedule.accelerated)
        assert schedule.accelerated is not None
        self.assertEqual(schedule.accelerated.interest_saved, 0)
        self.assertEqual(schedule.accelerated.total_interest, 0)
        self.assertEqual(schedule.accelerated.payoff_months, 265)
        self.assertEqual(schedule.accelerated.months_saved, 95)

    def test_amortization_extra_principal_extreme_rates_and_validation(self) -> None:
        assumptions = LoanAssumptions(85000.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.0)
        result = calculate_monthly_payment(425000.0, assumptions)
        schedule = calculate_amortization_schedule(
            result, assumptions, extra_monthly_principal=200.0
        )
        self.assertIsNotNone(schedule)
        assert schedule is not None
        self.assertIsNotNone(schedule.accelerated)
        assert schedule.accelerated is not None
        accel = schedule.accelerated
        self.assertEqual(accel.payoff_months, 286)
        self.assertEqual(accel.months_saved, 74)
        self.assertEqual(accel.interest_saved, 97501)
        self.assertEqual(
            accel.total_interest + accel.interest_saved, result.total_loan_interest
        )
        self.assertEqual(accel.total_monthly_outflow, 3140)
        self.assertEqual(len(accel.yearly_balances), 30)
        self.assertEqual(accel.yearly_balances[-1], 0)
        self.assertEqual(
            sum(point.principal for point in accel.monthly),
            result.total_loan_principal,
        )
        self.assertEqual(
            sum(point.interest for point in accel.monthly),
            accel.total_interest,
        )
        self.assertEqual(accel.monthly[-1].ending_balance, 0)

        huge_extra = calculate_amortization_schedule(
            result, assumptions, extra_monthly_principal=1_000_000.0
        )
        self.assertIsNotNone(huge_extra)
        assert huge_extra is not None
        assert huge_extra.accelerated is not None
        self.assertEqual(huge_extra.accelerated.payoff_months, 1)
        self.assertEqual(huge_extra.accelerated.months_saved, 359)
        self.assertEqual(huge_extra.accelerated.monthly[-1].ending_balance, 0)

        extreme_assumptions = LoanAssumptions(80000.0, 10000.0, 30.0, 200.0, 1.2, 0.6, 0.0)
        extreme_result = calculate_monthly_payment(400000.0, extreme_assumptions)
        extreme_schedule = calculate_amortization_schedule(
            extreme_result, extreme_assumptions
        )
        self.assertIsNotNone(extreme_schedule)
        assert extreme_schedule is not None
        self.assertEqual(
            sum(point.principal for point in extreme_schedule.yearly),
            extreme_result.total_loan_principal,
        )
        self.assertEqual(
            sum(point.interest for point in extreme_schedule.yearly),
            extreme_result.total_loan_interest,
        )
        self.assertEqual(extreme_schedule.yearly[-1].ending_balance, 0)

        for bad_extra in (-1.0, math.nan, math.inf, -math.inf, True, False):
            with self.assertRaises(ValueError):
                calculate_amortization_schedule(
                    result, assumptions, extra_monthly_principal=bad_extra
                )

        with self.assertRaises(ValueError):
            long_term = LoanAssumptions(85000.0, 6.0, 200.0)
            calculate_amortization_schedule(
                calculate_monthly_payment(425000.0, long_term), long_term
            )

    def test_amortization_pmi_dropoff_conventional_vs_va(self) -> None:
        conv_10 = LoanAssumptions(
            10.0, 6.125, 30.0, 350.0, 0.74, 0.74, 0.55, DownPaymentUnit.PERCENT
        )
        res_10 = calculate_monthly_payment(425000.0, conv_10)
        sched_10 = calculate_amortization_schedule(
            res_10, conv_10, extra_monthly_principal=200.0
        )
        self.assertIsNotNone(sched_10)
        assert sched_10 is not None
        assert sched_10.pmi_dropoff is not None
        self.assertEqual(sched_10.pmi_dropoff.initial_ltv_percent, 90.0)
        self.assertEqual(sched_10.pmi_dropoff.request_80_month, 91)
        self.assertEqual(sched_10.pmi_dropoff.auto_78_month, 105)
        self.assertEqual(sched_10.pmi_dropoff.estimated_total_pmi, 15953)
        self.assertEqual(sched_10.pmi_dropoff.post_pmi_monthly_payment, 3198)

        assert sched_10.accelerated is not None
        assert sched_10.accelerated.pmi_dropoff is not None
        self.assertEqual(sched_10.accelerated.pmi_dropoff.request_80_month, 64)
        self.assertEqual(sched_10.accelerated.pmi_dropoff.auto_78_month, 74)
        self.assertLess(
            sched_10.accelerated.pmi_dropoff.estimated_total_pmi,
            sched_10.pmi_dropoff.estimated_total_pmi,
        )

        conv_25_pmi = LoanAssumptions(
            25.0, 6.0, 30.0, 0.0, 1.0, 0.5, 0.5, DownPaymentUnit.PERCENT
        )
        res_25 = calculate_monthly_payment(400000.0, conv_25_pmi)
        sched_25 = calculate_amortization_schedule(res_25, conv_25_pmi)
        assert sched_25 is not None
        assert sched_25.pmi_dropoff is not None
        self.assertEqual(sched_25.pmi_dropoff.initial_ltv_percent, 75.0)
        self.assertEqual(sched_25.pmi_dropoff.request_80_month, 0)
        self.assertEqual(sched_25.pmi_dropoff.auto_78_month, 0)
        self.assertEqual(sched_25.pmi_dropoff.estimated_total_pmi, 0)

        va_zero_down = LoanAssumptions(
            0.0,
            6.125,
            30.0,
            350.0,
            0.74,
            0.74,
            0.85,
            DownPaymentUnit.PERCENT,
            LoanType.VA,
        )
        res_va = calculate_monthly_payment(425000.0, va_zero_down)
        sched_va = calculate_amortization_schedule(res_va, va_zero_down)
        assert sched_va is not None
        self.assertIsNone(sched_va.pmi_dropoff)
        self.assertEqual(res_va.total_loan_principal, 434_138)
        self.assertEqual(sched_va.month_one_interest, 2_216)
        self.assertEqual(sched_va.monthly[0].equity, sched_va.month_one_principal - 9_138)
        self.assertEqual(sched_va.monthly[-1].ending_balance, 0)


if __name__ == "__main__":
    unittest.main()
