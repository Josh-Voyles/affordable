from __future__ import annotations

from typing import Any, cast
import unittest

import models
from models.pmi import (
    MIN_CONVENTIONAL_DOWN_PERCENT,
    PMI_THRESHOLD_DOWN_PERCENT,
    SHORT_TERM_MAX_YEARS,
    PmiDownPaymentTier,
    PmiGuidance,
    PmiTermBucket,
    estimate_pmi_guidance,
)


class TestPmiGuidanceModel(unittest.TestCase):
    def test_public_reexports_and_constants(self) -> None:
        self.assertEqual(MIN_CONVENTIONAL_DOWN_PERCENT, 3.0)
        self.assertEqual(PMI_THRESHOLD_DOWN_PERCENT, 20.0)
        self.assertEqual(SHORT_TERM_MAX_YEARS, 20.0)
        for name in (
            "MIN_CONVENTIONAL_DOWN_PERCENT",
            "PMI_THRESHOLD_DOWN_PERCENT",
            "PmiDownPaymentTier",
            "PmiGuidance",
            "PmiGuidanceDict",
            "PmiTermBucket",
            "estimate_pmi_guidance",
        ):
            self.assertIn(name, models.__all__)
            self.assertTrue(hasattr(models, name))

    def test_exact_rate_tables_for_30_and_15_year_terms_and_term_split(self) -> None:
        over = PmiTermBucket.OVER_20_YEARS
        short = PmiTermBucket.UP_TO_20_YEARS
        cases = [
            (0.0, 30.0, PmiDownPaymentTier.BELOW_3, over, 0.55, 0.75, 1.40, True),
            (3.0, 30.0, PmiDownPaymentTier.FROM_3_TO_5, over, 0.55, 0.75, 1.40, False),
            (5.0, 30.0, PmiDownPaymentTier.FROM_5_TO_10, over, 0.41, 0.59, 1.08, False),
            (10.0, 30.0, PmiDownPaymentTier.FROM_10_TO_15, over, 0.30, 0.41, 0.73, False),
            (15.0, 30.0, PmiDownPaymentTier.FROM_15_TO_20, over, 0.19, 0.20, 0.32, False),
            (0.0, 15.0, PmiDownPaymentTier.BELOW_3, short, 0.40, 0.53, 1.01, True),
            (3.0, 15.0, PmiDownPaymentTier.FROM_3_TO_5, short, 0.40, 0.53, 1.01, False),
            (5.0, 15.0, PmiDownPaymentTier.FROM_5_TO_10, short, 0.30, 0.42, 0.75, False),
            (10.0, 15.0, PmiDownPaymentTier.FROM_10_TO_15, short, 0.22, 0.27, 0.46, False),
            (15.0, 15.0, PmiDownPaymentTier.FROM_15_TO_20, short, 0.17, 0.19, 0.27, False),
            (10.0, 20.0, PmiDownPaymentTier.FROM_10_TO_15, short, 0.22, 0.27, 0.46, False),
            (10.0, 20.01, PmiDownPaymentTier.FROM_10_TO_15, over, 0.30, 0.41, 0.73, False),
        ]
        for down_pct, term, tier, bucket, low, suggested, high, below_min in cases:
            with self.subTest(down_pct=down_pct, term=term):
                result = estimate_pmi_guidance(down_pct, term)
                self.assertEqual(
                    result,
                    PmiGuidance(
                        down_payment_tier=tier,
                        term_bucket=bucket,
                        suggested_rate=suggested,
                        range_low=low,
                        range_high=high,
                    ),
                )
                assert result is not None
                self.assertEqual(result.below_min_down, below_min)
                self.assertEqual(
                    result.to_dict(),
                    {
                        "down_payment_tier": tier.value,
                        "term_bucket": bucket.value,
                        "suggested_rate": suggested,
                        "range_low": low,
                        "range_high": high,
                        "below_min_down": below_min,
                    },
                )

    def test_exact_down_payment_boundaries(self) -> None:
        expected_tiers = [
            (0.0, PmiDownPaymentTier.BELOW_3),
            (2.99, PmiDownPaymentTier.BELOW_3),
            (3.0, PmiDownPaymentTier.FROM_3_TO_5),
            (4.99, PmiDownPaymentTier.FROM_3_TO_5),
            (5.0, PmiDownPaymentTier.FROM_5_TO_10),
            (9.99, PmiDownPaymentTier.FROM_5_TO_10),
            (10.0, PmiDownPaymentTier.FROM_10_TO_15),
            (14.99, PmiDownPaymentTier.FROM_10_TO_15),
            (15.0, PmiDownPaymentTier.FROM_15_TO_20),
            (19.99, PmiDownPaymentTier.FROM_15_TO_20),
            (20.0, None),
            (100.0, None),
        ]
        for down_pct, expected_tier in expected_tiers:
            with self.subTest(down_pct=down_pct):
                guidance = estimate_pmi_guidance(down_pct, 30.0)
                if expected_tier is None:
                    self.assertIsNone(guidance)
                else:
                    assert guidance is not None
                    self.assertEqual(guidance.down_payment_tier, expected_tier)
                    self.assertEqual(
                        guidance.below_min_down,
                        expected_tier is PmiDownPaymentTier.BELOW_3,
                    )

    def test_monotonicity_and_structural_invariants(self) -> None:
        sample_percents = (0.0, 3.0, 5.0, 10.0, 15.0)
        for term in (15.0, 30.0):
            results = [estimate_pmi_guidance(pct, term) for pct in sample_percents]
            for guidance in results:
                assert guidance is not None
                self.assertGreater(guidance.range_low, 0.0)
                self.assertLess(guidance.range_low, guidance.suggested_rate)
                self.assertLess(guidance.suggested_rate, guidance.range_high)
                self.assertEqual(
                    guidance.below_min_down,
                    guidance.down_payment_tier is PmiDownPaymentTier.BELOW_3,
                )
            for lower_dp, higher_dp in zip(results[1:], results[2:]):
                assert lower_dp is not None and higher_dp is not None
                self.assertGreater(lower_dp.range_low, higher_dp.range_low)
                self.assertGreater(lower_dp.suggested_rate, higher_dp.suggested_rate)
                self.assertGreater(lower_dp.range_high, higher_dp.range_high)

        for pct in sample_percents:
            short = estimate_pmi_guidance(pct, 15.0)
            long = estimate_pmi_guidance(pct, 30.0)
            assert short is not None and long is not None
            self.assertLess(short.range_low, long.range_low)
            self.assertLess(short.suggested_rate, long.suggested_rate)
            self.assertLess(short.range_high, long.range_high)

    def test_validation_and_negative_zero_normalization(self) -> None:
        neg_zero = estimate_pmi_guidance(-0.0, 30.0)
        self.assertEqual(neg_zero, estimate_pmi_guidance(0.0, 30.0))

        bad_down_values: tuple[object, ...] = (
            True,
            False,
            "10",
            "abc",
            None,
            [],
            float("nan"),
            float("inf"),
            float("-inf"),
            -0.01,
            -10.0,
            100.01,
            10**400,
        )
        for bad_down in bad_down_values:
            with self.subTest(bad_down=bad_down):
                with self.assertRaises(ValueError):
                    estimate_pmi_guidance(cast(Any, bad_down), 30.0)

        bad_term_values: tuple[object, ...] = (
            True,
            False,
            "30",
            "abc",
            None,
            float("nan"),
            float("inf"),
            float("-inf"),
            0.0,
            -0.0,
            -15.0,
            10**400,
        )
        for bad_term in bad_term_values:
            with self.subTest(bad_term=bad_term):
                with self.assertRaises(ValueError):
                    estimate_pmi_guidance(10.0, cast(Any, bad_term))


if __name__ == "__main__":
    unittest.main()
