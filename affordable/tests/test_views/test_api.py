from __future__ import annotations

from http import HTTPStatus
import json
from typing import Any, cast
import unittest

from models.mortgage import DownPaymentUnit, LoanType
from models.sell_and_buy import (
    DEFAULT_BUYER_CLOSING_COST_PERCENT,
    DEFAULT_SELLING_COST_PERCENT,
)
from views.api import (
    FormDefaults,
    PMI_WARNING_MESSAGE,
    ValidationError,
    calculate_payload,
)
from views.web_app import AffordableWebApp, MAX_REQUEST_BODY_BYTES


class _ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.app = AffordableWebApp()

    def _post_json(
        self, path: str, payload: dict[str, object]
    ) -> tuple[int, dict[str, Any]]:
        body = json.dumps(payload).encode("utf-8")
        response = self.app.handle_request("POST", path, body)
        return response.status, cast(dict[str, Any], json.loads(response.body.decode("utf-8")))


class TestCalculationApi(_ApiTestCase):
    def test_form_defaults_source_sell_and_buy_constants(self) -> None:
        defaults = FormDefaults()
        self.assertEqual(defaults.selling_cost_percent, DEFAULT_SELLING_COST_PERCENT)
        self.assertEqual(
            defaults.buyer_closing_cost_percent, DEFAULT_BUYER_CLOSING_COST_PERCENT
        )

    def test_calculate_known_case_1_and_stateless_pmi_warning(self) -> None:
        payload = {
            "monthly_payment": "1300",
            "down_payment": "1",
            "interest_rate": "1",
            "loan_term": "30",
            "hoa_monthly": "300",
            "property_tax": "0",
            "pmi": "0",
            "house_insurance": "0",
        }
        status, state = self._post_json("/api/calculate", payload)
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(state["mode"], "affordability")
        self.assertEqual(state["loan_type"], "conventional")
        self.assertEqual(state["home_price"], 310908)
        self.assertNotIn("home_affordability", state)
        self.assertEqual(state["monthly_payment"], 1300)
        self.assertEqual(state["monthly_breakdown"]["total"], 1300)
        self.assertEqual(state["total_loan_cost"], 360000)
        self.assertEqual(state["total_principal"], 310907)
        self.assertEqual(state["total_interest"], 49093)
        self.assertEqual(state["down_payment_label"], "Down Payment: 0%")
        self.assertEqual(state["pmi_warning"], PMI_WARNING_MESSAGE)

        status_repeat, state_repeat = self._post_json("/api/calculate", payload)
        self.assertEqual(status_repeat, HTTPStatus.OK)
        self.assertEqual(state_repeat["pmi_warning"], PMI_WARNING_MESSAGE)

        status_va, state_va = self._post_json(
            "/api/calculate", {**payload, "loan_type": "va"}
        )
        self.assertEqual(status_va, HTTPStatus.OK)
        self.assertEqual(state_va["loan_type"], "va")
        self.assertIsNone(state_va["pmi_warning"])

    def test_calculate_known_case_2_fifteen_year_term(self) -> None:
        status, state = self._post_json(
            "/api/calculate",
            {
                "monthly_payment": "2400",
                "down_payment": "50000",
                "interest_rate": "6.125",
                "loan_term": "15",
                "hoa_monthly": "350",
                "property_tax": "0.74",
                "pmi": "0",
                "house_insurance": "0",
            },
        )
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(state["home_price"], 271329)
        self.assertEqual(state["total_loan_cost"], 338882)
        self.assertEqual(state["total_principal"], 221329)
        self.assertEqual(state["total_interest"], 117553)
        self.assertEqual(state["down_payment_label"], "Down Payment: 18%")

    def test_calculate_known_case_3_with_pmi_and_insurance(self) -> None:
        status, state = self._post_json(
            "/api/calculate",
            {
                "monthly_payment": "2400",
                "down_payment": "50000",
                "interest_rate": "6.125",
                "loan_term": "30",
                "hoa_monthly": "350",
                "property_tax": "0.74",
                "pmi": "0.5",
                "house_insurance": "0.34",
            },
        )
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(state["home_price"], 321210)
        self.assertEqual(state["total_loan_cost"], 593244)
        self.assertEqual(state["total_principal"], 271210)
        self.assertEqual(state["total_interest"], 322034)
        self.assertEqual(state["down_payment_label"], "Down Payment: 16%")
        self.assertIsNone(state["pmi_warning"])

    def test_calculate_payment_mode_defaults_and_breakdown(self) -> None:
        status, state = self._post_json("/api/calculate", {"mode": "payment"})
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(state["mode"], "payment")
        self.assertEqual(state["home_price"], 425000)
        self.assertEqual(state["monthly_payment"], 3457)
        self.assertEqual(
            state["monthly_breakdown"],
            {
                "principal_and_interest": 2583,
                "property_tax": 262,
                "house_insurance": 262,
                "hoa": 350,
                "pmi": 0,
                "total": 3457,
            },
        )
        self.assertEqual(state["total_loan_cost"], 929644)
        self.assertEqual(state["total_principal"], 425000)
        self.assertEqual(state["total_interest"], 504644)
        self.assertEqual(state["down_payment_percent"], 0)
        self.assertEqual(state["down_payment_label"], "Down Payment: 0%")
        self.assertEqual(state["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_calculate_payment_mode_zero_home_price_and_all_cash(self) -> None:
        status_zero, zero_state = self._post_json(
            "/api/calculate",
            {"mode": "payment", "home_price": "0", "down_payment": "0", "pmi": "0"},
        )
        self.assertEqual(status_zero, HTTPStatus.OK)
        self.assertEqual(zero_state["home_price"], 0)
        self.assertEqual(zero_state["monthly_payment"], 0)
        self.assertIsNone(zero_state["down_payment_percent"])
        self.assertEqual(zero_state["down_payment_label"], "-")
        self.assertIsNone(zero_state["pmi_warning"])

        status_cash, cash_state = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "300000",
                "down_payment": "450000",
                "interest_rate": "6.5",
                "loan_term": "30",
                "hoa_monthly": "275",
                "property_tax": "1.2",
                "house_insurance": "0.6",
                "pmi": "0",
            },
        )
        self.assertEqual(status_cash, HTTPStatus.OK)
        self.assertEqual(cash_state["monthly_payment"], 725)
        self.assertEqual(cash_state["total_principal"], 0)
        self.assertEqual(cash_state["down_payment_percent"], 100)
        self.assertEqual(cash_state["down_payment_label"], "Down Payment: 100%")
        self.assertIsNone(cash_state["pmi_warning"])

    def test_inactive_primary_field_is_ignored(self) -> None:
        status_aff, _ = self._post_json(
            "/api/calculate",
            {
                "mode": "affordability",
                "monthly_payment": "3000",
                "home_price": "not-a-number",
            },
        )
        self.assertEqual(status_aff, HTTPStatus.OK)

        status_pay, _ = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "425000",
                "monthly_payment": "not-a-number",
            },
        )
        self.assertEqual(status_pay, HTTPStatus.OK)

    def test_pmi_warning_boundary_cases(self) -> None:
        base = {
            "mode": "payment",
            "home_price": "100000",
            "interest_rate": "6.0",
            "loan_term": "30",
            "hoa_monthly": "0",
            "property_tax": "1.0",
            "house_insurance": "0.5",
            "pmi": "0",
        }
        status_20, state_20 = self._post_json(
            "/api/calculate", {**base, "down_payment": "20000"}
        )
        self.assertEqual(status_20, HTTPStatus.OK)
        self.assertIsNone(state_20["pmi_warning"])

        status_196, state_196 = self._post_json(
            "/api/calculate", {**base, "down_payment": "19600"}
        )
        self.assertEqual(status_196, HTTPStatus.OK)
        self.assertEqual(state_196["down_payment_percent"], 20)
        self.assertIsNone(state_196["pmi_warning"])

        status_194, state_194 = self._post_json(
            "/api/calculate", {**base, "down_payment": "19400"}
        )
        self.assertEqual(status_194, HTTPStatus.OK)
        self.assertEqual(state_194["down_payment_percent"], 19)
        self.assertEqual(state_194["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_calculate_blank_inputs_use_defaults(self) -> None:
        status, state = self._post_json("/api/calculate", {})
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(state["home_price"], 362544)
        self.assertEqual(state["down_payment_label"], "Down Payment: 0%")
        self.assertEqual(state["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_blank_down_payment_defaults_to_zero_in_both_units(self) -> None:
        for unit, expected_label in (
            ("dollars", "Down Payment: 0%"),
            ("percent", "Down Payment: $0"),
        ):
            with self.subTest(unit=unit):
                status, state = self._post_json(
                    "/api/calculate",
                    {
                        "mode": "payment",
                        "home_price": "569000",
                        "down_payment": "",
                        "down_payment_unit": unit,
                        "interest_rate": "4.99",
                        "loan_term": "30",
                        "hoa_monthly": "265",
                        "property_tax": ".805",
                        "house_insurance": ".16",
                        "pmi": "",
                    },
                )
                self.assertEqual(status, HTTPStatus.OK)
                self.assertEqual(state["down_payment_amount"], 0)
                self.assertEqual(state["down_payment_percent"], 0)
                self.assertEqual(state["down_payment_label"], expected_label)
                self.assertEqual(state["total_principal"], 569000)
                self.assertEqual(state["monthly_payment"], 3774)
                self.assertEqual(
                    state["monthly_breakdown"],
                    {
                        "principal_and_interest": 3051,
                        "property_tax": 382,
                        "house_insurance": 76,
                        "hoa": 265,
                        "pmi": 0,
                        "total": 3774,
                    },
                )
                self.assertEqual(state["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_calculate_accepts_small_scientific_and_negative_zero_floats(self) -> None:
        status, state = self._post_json(
            "/api/calculate",
            {"mode": "payment", "home_price": 400000, "pmi": 0.00005},
        )
        self.assertEqual(status, HTTPStatus.OK)
        self.assertGreater(state["monthly_payment"], 0)

        neg_zero = calculate_payload({"mode": "payment", "pmi": -0.0})
        self.assertEqual(neg_zero.monthly_breakdown.pmi, 0)

    def test_invalid_inputs_return_400_or_413(self) -> None:
        for bad_payload in (
            {"monthly_payment": "abc"},
            {"property_tax": "."},
            {"down_payment": "-500"},
            {"loan_term": "20"},
            {"loan_term": True},
            {"loan_term": 30.0},
            {"mode": "unknown"},
            {"mode": ""},
            {"mode": 123},
            {"mode": True},
            {"monthly_payment": True},
            {"mode": "payment", "home_price": False},
            {"monthly_payment": "9" * 400},
            {"mode": "payment", "home_price": "-10"},
        ):
            status, body = self._post_json("/api/calculate", bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_payload))
            self.assertIn("error", body)

        for raw_bad_json in (
            b'{"monthly_payment": NaN}',
            b'{"monthly_payment": Infinity}',
            b"[]",
            b"{invalid",
        ):
            calc_resp = self.app.handle_request("POST", "/api/calculate", raw_bad_json)
            self.assertEqual(calc_resp.status, HTTPStatus.BAD_REQUEST)

        oversized = b" " * (MAX_REQUEST_BODY_BYTES + 1)
        self.assertEqual(
            self.app.handle_request("POST", "/api/calculate", oversized).status,
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

    def test_calculate_payload_rejects_bool_and_non_finite(self) -> None:
        for bad_mapping in (
            {"monthly_payment": True},
            {"down_payment": False},
            {"interest_rate": float("nan")},
            {"property_tax": float("inf")},
            {"hoa_monthly": float("-inf")},
            {"mode": "payment", "home_price": 10**400},
            {"mode": True},
        ):
            with self.assertRaises(ValidationError):
                calculate_payload(bad_mapping)

    def test_percent_mode_blank_defaults_and_summary_fields(self) -> None:
        status_pay, pay_state = self._post_json(
            "/api/calculate",
            {"mode": "payment", "down_payment_unit": "percent"},
        )
        self.assertEqual(status_pay, HTTPStatus.OK)
        self.assertEqual(pay_state["home_price"], 425000)
        self.assertEqual(pay_state["monthly_payment"], 3457)
        self.assertEqual(pay_state["down_payment_unit"], "percent")
        self.assertEqual(pay_state["down_payment_percent"], 0)
        self.assertEqual(pay_state["down_payment_amount"], 0)
        self.assertEqual(pay_state["down_payment_label"], "Down Payment: $0")
        self.assertEqual(pay_state["pmi_warning"], PMI_WARNING_MESSAGE)

        status_aff, aff_state = self._post_json(
            "/api/calculate",
            {"mode": "affordability", "down_payment_unit": "percent"},
        )
        self.assertEqual(status_aff, HTTPStatus.OK)
        self.assertEqual(aff_state["home_price"], 362544)
        self.assertEqual(aff_state["monthly_payment"], 3000)
        self.assertEqual(aff_state["down_payment_unit"], "percent")
        self.assertEqual(aff_state["down_payment_percent"], 0)
        self.assertEqual(aff_state["down_payment_amount"], 0)
        self.assertEqual(aff_state["down_payment_label"], "Down Payment: $0")
        self.assertEqual(aff_state["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_percent_mode_pmi_boundaries_and_zero_down_payment(self) -> None:
        base = {
            "mode": "payment",
            "home_price": "100000",
            "interest_rate": "6.0",
            "loan_term": "30",
            "hoa_monthly": "0",
            "property_tax": "1.0",
            "house_insurance": "0.5",
            "pmi": "0",
            "down_payment_unit": "percent",
        }
        status_20, state_20 = self._post_json(
            "/api/calculate", {**base, "down_payment": "20"}
        )
        self.assertEqual(status_20, HTTPStatus.OK)
        self.assertEqual(state_20["down_payment_percent"], 20)
        self.assertIsNone(state_20["pmi_warning"])

        status_196, state_196 = self._post_json(
            "/api/calculate", {**base, "down_payment": "19.6"}
        )
        self.assertEqual(status_196, HTTPStatus.OK)
        self.assertEqual(state_196["down_payment_percent"], 19.6)
        self.assertEqual(state_196["down_payment_amount"], 19600)
        self.assertEqual(state_196["down_payment_label"], "Down Payment: $19,600")
        self.assertEqual(state_196["pmi_warning"], PMI_WARNING_MESSAGE)

        status_1999, state_1999 = self._post_json(
            "/api/calculate", {**base, "down_payment": "19.99"}
        )
        self.assertEqual(status_1999, HTTPStatus.OK)
        self.assertEqual(state_1999["down_payment_percent"], 19.99)
        self.assertEqual(state_1999["down_payment_amount"], 19990)
        self.assertEqual(state_1999["pmi_warning"], PMI_WARNING_MESSAGE)

        status_zero, state_zero = self._post_json(
            "/api/calculate",
            {**base, "home_price": "425000", "down_payment": "0"},
        )
        self.assertEqual(status_zero, HTTPStatus.OK)
        self.assertEqual(state_zero["down_payment_percent"], 0)
        self.assertEqual(state_zero["down_payment_amount"], 0)
        self.assertEqual(state_zero["down_payment_label"], "Down Payment: $0")
        self.assertEqual(state_zero["pmi_warning"], PMI_WARNING_MESSAGE)

        status_100, state_100 = self._post_json(
            "/api/calculate", {**base, "down_payment": "100"}
        )
        self.assertEqual(status_100, HTTPStatus.OK)
        self.assertEqual(state_100["down_payment_percent"], 100)
        self.assertEqual(state_100["down_payment_amount"], 100000)
        self.assertEqual(state_100["down_payment_label"], "Down Payment: $100,000")
        self.assertIsNone(state_100["pmi_warning"])

        status_empty, state_empty = self._post_json(
            "/api/calculate", {**base, "home_price": "0", "down_payment": "10"}
        )
        self.assertEqual(status_empty, HTTPStatus.OK)
        self.assertIsNone(state_empty["down_payment_percent"])
        self.assertEqual(state_empty["down_payment_amount"], 0)
        self.assertEqual(state_empty["down_payment_label"], "-")
        self.assertIsNone(state_empty["pmi_warning"])

    def test_percent_api_validation_and_unbounded_reverse_handling(self) -> None:
        for bad_payload in (
            {"down_payment_unit": "pct"},
            {"down_payment_unit": ""},
            {"down_payment_unit": True},
            {"down_payment_unit": 100},
            {"down_payment_unit": "percent", "down_payment": "100.01"},
            {"mode": "payment", "down_payment_unit": "percent", "down_payment": "150"},
            {
                "mode": "affordability",
                "monthly_payment": "350",
                "down_payment": "100",
                "down_payment_unit": "percent",
                "hoa_monthly": "350",
                "property_tax": "0",
                "house_insurance": "0",
            },
            {
                "mode": "affordability",
                "monthly_payment": "3000",
                "down_payment": "100",
                "down_payment_unit": "percent",
                "hoa_monthly": "350",
                "property_tax": "0",
                "house_insurance": "0",
            },
        ):
            status, body = self._post_json("/api/calculate", bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_payload))
            self.assertIn("error", body)

        below_status, below_state = self._post_json(
            "/api/calculate",
            {
                "mode": "affordability",
                "monthly_payment": "300",
                "down_payment": "100",
                "down_payment_unit": "percent",
                "hoa_monthly": "350",
                "property_tax": "0",
                "house_insurance": "0",
            },
        )
        self.assertEqual(below_status, HTTPStatus.OK)
        self.assertEqual(below_state["home_price"], 0)
        self.assertEqual(below_state["down_payment_label"], "-")

        payload_enum = calculate_payload({"down_payment_unit": DownPaymentUnit.PERCENT})
        self.assertEqual(payload_enum.down_payment_unit, DownPaymentUnit.PERCENT)
        payload_none = calculate_payload({"down_payment_unit": None})
        self.assertEqual(payload_none.down_payment_unit, DownPaymentUnit.DOLLARS)
        with self.assertRaises(ValidationError):
            calculate_payload({"down_payment_unit": True})


class TestLoanTypeApi(_ApiTestCase):
    def test_va_loan_suppresses_pmi_and_warning_across_modes_and_units(self) -> None:
        cases = [
            {
                "mode": "payment",
                "home_price": "425000",
                "down_payment": "0",
                "down_payment_unit": "dollars",
                "pmi": "0",
                "loan_type": "va",
            },
            {
                "mode": "payment",
                "home_price": "425000",
                "down_payment": "0",
                "down_payment_unit": "percent",
                "pmi": "0.85",
                "loan_type": "va",
            },
            {
                "mode": "affordability",
                "monthly_payment": "3000",
                "down_payment": "0",
                "down_payment_unit": "percent",
                "pmi": "0.85",
                "loan_type": "va",
            },
            {
                "mode": "affordability",
                "monthly_payment": "3000",
                "down_payment": "10000",
                "down_payment_unit": "dollars",
                "pmi": "not-a-number",
                "loan_type": "va",
            },
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                status, state = self._post_json("/api/calculate", payload)
                self.assertEqual(status, HTTPStatus.OK)
                self.assertEqual(state["loan_type"], "va")
                self.assertEqual(state["monthly_breakdown"]["pmi"], 0)
                self.assertIsNone(state["pmi_warning"])

        _, conv_zero = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "425000",
                "down_payment": "0",
                "down_payment_unit": "percent",
                "pmi": "0",
                "loan_type": "conventional",
            },
        )
        _, va_with_pmi = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "425000",
                "down_payment": "0",
                "down_payment_unit": "percent",
                "pmi": "0.85",
                "loan_type": "va",
                "va_fee_mode": "exempt",
            },
        )
        self.assertEqual(conv_zero["pmi_warning"], PMI_WARNING_MESSAGE)
        self.assertIsNone(va_with_pmi["pmi_warning"])
        self.assertEqual(va_with_pmi["monthly_payment"], conv_zero["monthly_payment"])
        self.assertEqual(
            va_with_pmi["monthly_breakdown"], conv_zero["monthly_breakdown"]
        )

    def test_va_funding_fee_modes_and_purchase_rates(self) -> None:
        loan = {
            "mode": "payment",
            "loan_type": "va",
            "home_price": 200_000,
            "down_payment_unit": "percent",
        }
        for use, down, rate, amount in (
            ("first", 0, 2.15, 4_300),
            ("subsequent", 0, 3.3, 6_600),
            ("subsequent", 4.99, 3.3, 6_270.66),
            ("first", 5, 1.5, 2_850),
            ("subsequent", 5, 1.5, 2_850),
            ("subsequent", 9.99, 1.5, 2_700.30),
            ("first", 10, 1.25, 2_250),
            ("subsequent", 10, 1.25, 2_250),
        ):
            with self.subTest(use=use, down=down):
                status, state = self._post_json(
                    "/api/calculate", {**loan, "va_use": use, "down_payment": down}
                )
                self.assertEqual(status, HTTPStatus.OK)
                self.assertEqual(state["va"]["mode"], "financed")
                self.assertEqual(state["va"]["rate_percent"], rate)
                self.assertEqual(state["va"]["amount"], amount)
                self.assertEqual(state["total_principal"], round(200_000 - down * 2_000 + amount))

        financed = calculate_payload(loan)
        upfront = calculate_payload({**loan, "va_fee_mode": "upfront"})
        exempt = calculate_payload({**loan, "va_fee_mode": "exempt", "va_use": "subsequent"})
        self.assertEqual(financed.to_dict()["va"]["initial_equity"], -4_300)
        self.assertEqual(upfront.to_dict()["va"]["down_payment_plus_upfront_fee"], 4_300)
        self.assertEqual(exempt.to_dict()["va"]["amount"], 0)
        self.assertEqual(exempt.to_dict()["va"]["down_payment_plus_upfront_fee"], 0)
        self.assertGreater(financed.total_interest, upfront.total_interest)
        self.assertGreater(financed.monthly_payment, upfront.monthly_payment)
        self.assertEqual(upfront.total_principal, 200_000)
        self.assertEqual(upfront.amortization, exempt.amortization)

    def test_va_options_validate_only_for_va_and_skip_cash_purchases(self) -> None:
        for bad in (
            {"va_fee_mode": "waived"},
            {"va_fee_mode": True},
            {"va_use": "repeat"},
            {"va_use": []},
        ):
            status, _ = self._post_json("/api/calculate", {"loan_type": "va", **bad})
            self.assertEqual(status, HTTPStatus.BAD_REQUEST)
            for loan_type in ("conventional", "fha"):
                self.assertNotIn("va", calculate_payload({"loan_type": loan_type, **bad}).to_dict())
        for price in (0, 200_000):
            cash = calculate_payload({
                "mode": "payment", "loan_type": "va", "home_price": price, "down_payment": 200_000,
            })
            self.assertIsNone(cash.to_dict()["va"])
            self.assertIsNone(cash.amortization)

    def test_loan_type_api_and_mapping_validation(self) -> None:
        for bad_payload in (
            {"loan_type": "invalid"},
            {"loan_type": "VA"},
            {"loan_type": ""},
            {"loan_type": True},
            {"loan_type": 1},
            {"loan_type": "conventional", "pmi": True},
        ):
            status, body = self._post_json("/api/calculate", bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_payload))
            self.assertIn("error", body)

        payload_enum = calculate_payload({"loan_type": LoanType.VA})
        self.assertEqual(payload_enum.loan_type, LoanType.VA)
        payload_none = calculate_payload({"loan_type": None})
        self.assertEqual(payload_none.loan_type, LoanType.CONVENTIONAL)
        with self.assertRaises(ValidationError):
            calculate_payload({"loan_type": True})

    def test_fha_defaults_premiums_and_early_payoff(self) -> None:
        for unit, pmi in (("dollars", "0.85"), ("percent", "not-a-number")):
            status, state = self._post_json("/api/calculate", {
                "mode": "payment", "loan_type": "fha", "down_payment_unit": unit,
                "down_payment": " ", "extra_monthly_principal": "500000", "pmi": pmi,
            })
            self.assertEqual(status, HTTPStatus.OK)
            self.assertEqual(state["down_payment_unit"], "percent")
            self.assertEqual(state["down_payment_percent"], 3.5)
            self.assertEqual(state["down_payment_amount"], 14875)
            self.assertEqual(state["total_principal"], 417302)
            fha = state["fha"]
            self.assertEqual(fha["base_loan"], 410125)
            self.assertEqual(fha["upfront_mip"], 7177.18)
            self.assertEqual(fha["financed_upfront_mip"], 7177)
            self.assertEqual(fha["upfront_mip_at_closing"], 0.18)
            self.assertEqual(fha["first_year_monthly_mip"], 186.95)
            self.assertEqual(fha["initial_equity"], 7698)
            self.assertIsNone(state["pmi_warning"])
            self.assertEqual(state["monthly_breakdown"]["pmi"], 0)
            self.assertEqual(state["monthly_breakdown"]["fha_mip"], 187)
            costs = state["monthly_breakdown"]
            self.assertEqual(
                sum(v for k, v in costs.items() if k != "total"), state["monthly_payment"]
            )
            self.assertEqual(sum(state["monthly_breakdown_shares"].values()), 100)
            self.assertGreater(state["monthly_breakdown_shares"]["fha_mip"], 0)
            amort = state["amortization"]
            self.assertIsNone(amort["pmi_dropoff"])
            self.assertIsNone(amort["accelerated"]["pmi_dropoff"])
            self.assertEqual(amort["accelerated"]["total_fha_mip"], 186.95)
            self.assertEqual(amort["accelerated"]["payoff_months"], 1)
            self.assertEqual(
                amort["accelerated"]["total_monthly_outflow"], state["monthly_payment"] + 500000
            )

    def test_fha_sale_proceeds_override_drafts_and_keep_upfront_mip_out_of_cash(self) -> None:
        data = {
            "mode": "payment", "loan_type": "fha",
            "down_payment_unit": "percent", "down_payment": "1",
            "home_sale": {"sale_price": 27625, "selling_cost_percent": 0},
        }
        status, state = self._post_json("/api/calculate", data)
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(state["down_payment_unit"], "dollars")
        self.assertEqual(state["down_payment_amount"], 14875)
        self.assertEqual(state["home_sale"]["total_cash_to_close"], 27625)
        self.assertEqual(state["fha"]["upfront_mip_at_closing"], 0.18)
        self.assertEqual(state["fha"]["financed_upfront_mip"], 7177)

        cash = calculate_payload({**data, "home_sale": {"sale_price": 500000}}).to_dict()
        self.assertEqual(cash["down_payment_amount"], 425000)
        self.assertIsNone(cash["fha"])
        self.assertIsNone(cash["amortization"])

    def test_fha_input_validation_and_no_loan(self) -> None:
        for inputs in (
            {"down_payment": "0"},
            {"down_payment": "3.4999", "down_payment_unit": "percent"},
            {"mode": "payment", "home_price": 400000, "down_payment": 13999.99},
            {"monthly_payment": 1e300}, {"mode": "payment", "home_price": 1e300},
            {"interest_rate": 1e300},
        ):
            with self.subTest(inputs=inputs):
                status, body = self._post_json("/api/calculate", {"loan_type": "fha", **inputs})
                self.assertEqual(status, HTTPStatus.BAD_REQUEST)
                self.assertIn("error", body)

        for price in (0, 425000):
            cash = calculate_payload({
                "mode": "payment", "loan_type": "fha", "home_price": price, "down_payment": 425000,
            }).to_dict()
            self.assertIsNone(cash["fha"])
            self.assertIsNone(cash["amortization"])
            self.assertEqual(cash["total_principal"], 0)
            self.assertEqual(cash["monthly_breakdown"]["fha_mip"], 0)
            self.assertEqual(cash["monthly_breakdown_shares"]["fha_mip"], 0)

        for loan_type in ("va", "conventional"):
            state = calculate_payload({"loan_type": loan_type}).to_dict()
            self.assertNotIn("fha", state)
            self.assertNotIn("fha_mip", state["monthly_breakdown"])
            self.assertNotIn("fha_mip", state["monthly_breakdown_shares"])
            self.assertNotIn("total_fha_mip", state["amortization"])


class TestAmortizationAndSellAndBuyApi(_ApiTestCase):
    def test_calculate_returns_shares_and_amortization_across_modes(self) -> None:
        for mode_payload in ({"mode": "payment"}, {"mode": "affordability"}):
            with self.subTest(payload=mode_payload):
                status, state = self._post_json("/api/calculate", mode_payload)
                self.assertEqual(status, HTTPStatus.OK)
                shares = cast(dict[str, int], state["monthly_breakdown_shares"])
                self.assertEqual(sum(shares.values()), 100)
                amort = cast(dict[str, Any], state["amortization"])
                self.assertIsNotNone(amort)
                self.assertEqual(amort["loan_term_years"], 30)
                self.assertEqual(amort["total_months"], 360)
                self.assertEqual(len(amort["yearly"]), 30)
                self.assertEqual(len(amort["monthly"]), 360)
                self.assertEqual(
                    sum(row["principal"] for row in amort["yearly"]),
                    state["total_principal"],
                )
                self.assertEqual(
                    sum(row["interest"] for row in amort["yearly"]),
                    state["total_interest"],
                )
                self.assertEqual(amort["yearly"][-1]["ending_balance"], 0)
                self.assertIsNone(amort["pmi_dropoff"])
                self.assertIsNone(amort["accelerated"])

        status_cash, cash_state = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "300000",
                "down_payment": "300000",
                "hoa_monthly": "275",
                "property_tax": "1.2",
                "house_insurance": "0.6",
            },
        )
        self.assertEqual(status_cash, HTTPStatus.OK)
        self.assertIsNone(cash_state["amortization"])
        cash_shares = cast(dict[str, int], cash_state["monthly_breakdown_shares"])
        self.assertEqual(cash_shares["principal_and_interest"], 0)
        self.assertEqual(sum(cash_shares.values()), 100)

        status_zero, zero_state = self._post_json(
            "/api/calculate",
            {"mode": "payment", "home_price": "0", "down_payment": "0"},
        )
        self.assertEqual(status_zero, HTTPStatus.OK)
        self.assertIsNone(zero_state["amortization"])
        zero_shares = cast(dict[str, int], zero_state["monthly_breakdown_shares"])
        self.assertEqual(sum(zero_shares.values()), 0)

    def test_extra_monthly_principal_accelerates_without_changing_qualification(
        self,
    ) -> None:
        for base_payload in (
            {"mode": "payment", "home_price": "425000"},
            {"mode": "affordability", "monthly_payment": "3000"},
        ):
            with self.subTest(mode=base_payload["mode"]):
                status_base, base = self._post_json("/api/calculate", base_payload)
                status_extra, with_extra = self._post_json(
                    "/api/calculate",
                    {**base_payload, "extra_monthly_principal": "200"},
                )
                self.assertEqual(status_base, HTTPStatus.OK)
                self.assertEqual(status_extra, HTTPStatus.OK)
                self.assertEqual(with_extra["home_price"], base["home_price"])
                self.assertEqual(with_extra["monthly_payment"], base["monthly_payment"])
                self.assertEqual(
                    with_extra["monthly_breakdown"], base["monthly_breakdown"]
                )
                accel = cast(dict[str, Any], with_extra["amortization"]["accelerated"])
                self.assertIsNotNone(accel)
                self.assertGreater(accel["months_saved"], 0)
                self.assertGreater(accel["interest_saved"], 0)
                self.assertEqual(
                    accel["total_monthly_outflow"],
                    base["monthly_payment"] + 200,
                )
                self.assertEqual(len(accel["yearly_balances"]), 30)
                self.assertEqual(accel["yearly_balances"][-1], 0)

        for bad_extra in ("-10", "abc", ".", True, False):
            status, body = self._post_json(
                "/api/calculate",
                {"mode": "payment", "extra_monthly_principal": bad_extra},
            )
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_extra))
            self.assertIn("error", body)

        for bad_float in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValidationError):
                calculate_payload({"extra_monthly_principal": bad_float})

    def test_pmi_dropoff_api_payload_for_conventional_and_va(self) -> None:
        conv_status, conv_state = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "425000",
                "down_payment": "10",
                "down_payment_unit": "percent",
                "pmi": "0.55",
                "extra_monthly_principal": "200",
            },
        )
        self.assertEqual(conv_status, HTTPStatus.OK)
        amort = cast(dict[str, Any], conv_state["amortization"])
        self.assertEqual(amort["pmi_dropoff"]["request_80_month"], 91)
        self.assertEqual(amort["pmi_dropoff"]["auto_78_month"], 105)
        self.assertEqual(amort["pmi_dropoff"]["post_pmi_monthly_payment"], 3198)
        self.assertEqual(amort["accelerated"]["pmi_dropoff"]["request_80_month"], 64)

        va_status, va_state = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "425000",
                "down_payment": "0",
                "down_payment_unit": "percent",
                "pmi": "0.85",
                "loan_type": "va",
            },
        )
        self.assertEqual(va_status, HTTPStatus.OK)
        self.assertIsNone(va_state["amortization"]["pmi_dropoff"])

    def test_sell_and_buy_api_proceeds_payment_and_amortization_sync(self) -> None:
        status_buy, buy_only = self._post_json("/api/calculate", {})
        self.assertEqual(status_buy, HTTPStatus.OK)
        self.assertIsNone(buy_only["home_sale"])

        status, state = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "550000",
                "down_payment": "not-a-number",
                "down_payment_unit": "percent",
                "interest_rate": "6.125",
                "loan_term": "30",
                "hoa_monthly": "250",
                "property_tax": "1.0",
                "house_insurance": "0.5",
                "pmi": "0",
                "home_sale": {
                    "sale_price": "450000",
                    "mortgage_payoff": "260000",
                    "selling_cost_percent": "",
                    "buyer_closing_cost_percent": "",
                    "cash_reserve": "20000",
                    "additional_cash": "10000",
                    "current_monthly_payment": "2200",
                },
            },
        )
        self.assertEqual(status, HTTPStatus.OK)
        hs = cast(dict[str, Any], state["home_sale"])
        self.assertIsNotNone(hs)
        self.assertEqual(hs["down_payment_source"], "sale_proceeds")
        self.assertEqual(hs["selling_cost_percent"], 7.0)
        self.assertEqual(hs["buyer_closing_cost_percent"], 3.0)
        self.assertEqual(hs["net_sale_proceeds"], 158500)
        self.assertEqual(hs["buyer_closing_costs"], 16500)
        self.assertEqual(hs["down_payment_applied"], 132000)
        self.assertEqual(state["down_payment_amount"], 132000)
        self.assertEqual(state["total_principal"], 418000)
        self.assertEqual(state["down_payment_label"], "Down Payment: $132,000 (24%)")
        self.assertIsNone(state["pmi_warning"])
        self.assertEqual(hs["cash_left_after_closing"], 20000)
        self.assertEqual(hs["cash_shortfall"], 0)
        self.assertEqual(hs["reserve_shortfall"], 0)
        self.assertEqual(
            hs["monthly_payment_delta"], state["monthly_payment"] - 2200
        )
        self.assertEqual(hs["annual_payment_delta"], hs["monthly_payment_delta"] * 12)
        self.assertIsNone(hs["cash_flow_breakeven_months"])

        amort = cast(dict[str, Any], state["amortization"])
        self.assertEqual(
            sum(row["principal"] for row in amort["yearly"]),
            state["total_principal"],
        )
        self.assertEqual(amort["yearly"][-1]["ending_balance"], 0)

    def test_sell_and_buy_api_affordability_custom_pmi_and_va(self) -> None:
        status_pmi, state_pmi = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "100000",
                "interest_rate": "6.0",
                "loan_term": "30",
                "hoa_monthly": "0",
                "property_tax": "1.0",
                "house_insurance": "0.5",
                "pmi": "0",
                "home_sale": {
                    "sale_price": "19600",
                    "mortgage_payoff": "0",
                    "selling_cost_percent": "0",
                    "buyer_closing_cost_percent": "0",
                },
            },
        )
        self.assertEqual(status_pmi, HTTPStatus.OK)
        self.assertEqual(state_pmi["down_payment_percent"], 19.6)
        self.assertEqual(
            state_pmi["down_payment_label"], "Down Payment: $19,600 (19.6%)"
        )
        self.assertEqual(state_pmi["pmi_warning"], PMI_WARNING_MESSAGE)

        status_va, state_va = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "100000",
                "loan_type": "va",
                "pmi": "0.85",
                "home_sale": {
                    "sale_price": "19600",
                    "selling_cost_percent": "0",
                    "buyer_closing_cost_percent": "0",
                },
            },
        )
        self.assertEqual(status_va, HTTPStatus.OK)
        self.assertIsNone(state_va["pmi_warning"])
        self.assertEqual(state_va["monthly_breakdown"]["pmi"], 0)

        status_custom, state_custom = self._post_json(
            "/api/calculate",
            {
                "mode": "affordability",
                "monthly_payment": "4000",
                "down_payment": "20",
                "down_payment_unit": "percent",
                "interest_rate": "6.125",
                "loan_term": "30",
                "hoa_monthly": "200",
                "property_tax": "1.0",
                "house_insurance": "0.5",
                "home_sale": {
                    "sale_price": "350000",
                    "mortgage_payoff": "200000",
                    "selling_cost_percent": "7",
                    "buyer_closing_cost_percent": "3",
                    "cash_reserve": "17500",
                    "down_payment_source": "custom",
                },
            },
        )
        self.assertEqual(status_custom, HTTPStatus.OK)
        hs_custom = cast(dict[str, Any], state_custom["home_sale"])
        self.assertEqual(hs_custom["down_payment_source"], "custom")
        self.assertIsNotNone(hs_custom["cash_limited_max_price"])
        self.assertLess(
            hs_custom["cash_limited_max_price"], state_custom["home_price"]
        )
        self.assertIsNone(hs_custom["current_monthly_payment"])
        self.assertIsNone(hs_custom["monthly_payment_delta"])

    def test_sell_and_buy_api_validation_rejects_bad_inputs(self) -> None:
        for bad_payload in (
            {"home_sale": "invalid"},
            {"home_sale": []},
            {"home_sale": True},
            {"home_sale": {}},
            {"home_sale": {"sale_price": ""}},
            {"home_sale": {"sale_price": "-100"}},
            {"home_sale": {"sale_price": True}},
            {"home_sale": {"sale_price": "400000", "selling_cost_percent": "101"}},
            {"home_sale": {"sale_price": "400000", "buyer_closing_cost_percent": "100"}},
            {"home_sale": {"sale_price": "400000", "down_payment_source": "invalid"}},
            {"home_sale": {"sale_price": "400000", "current_monthly_payment": "-50"}},
            {"home_sale": {"sale_price": "400000", "mortgage_payoff": "abc"}},
            {"home_sale": {"sale_price": "9" * 400}},
        ):
            status, body = self._post_json("/api/calculate", bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_payload))
            self.assertIn("error", body)

    def test_pmi_guidance_api_tiers_terms_and_extra_isolation(self) -> None:
        base = {"mode": "payment", "home_price": "400000", "down_payment_unit": "percent"}
        cases = (
            ("0", "30", None, ("below_3", "over_20", 0.55, 0.75, 1.4, True)),
            ("5", "30", None, ("5_to_10", "over_20", 0.41, 0.59, 1.08, False)),
            ("10", "15", None, ("10_to_15", "up_to_20", 0.22, 0.27, 0.46, False)),
            ("15", "15", "0.19", ("15_to_20", "up_to_20", 0.17, 0.19, 0.27, False)),
        )
        for down, term, pmi, exp in cases:
            with self.subTest(down=down, term=term, pmi=pmi):
                req: dict[str, object] = {**base, "down_payment": down, "loan_term": term}
                if pmi is not None:
                    req["pmi"] = pmi
                status, state = self._post_json("/api/calculate", req)
                self.assertEqual(status, HTTPStatus.OK)
                self.assertEqual(
                    state["pmi_guidance"],
                    {
                        "down_payment_tier": exp[0],
                        "term_bucket": exp[1],
                        "range_low": exp[2],
                        "suggested_rate": exp[3],
                        "range_high": exp[4],
                        "below_min_down": exp[5],
                    },
                )
                self.assertEqual(
                    state["pmi_warning"], None if pmi is not None else PMI_WARNING_MESSAGE
                )

        extra_req: dict[str, object] = {**base, "down_payment": "10", "loan_term": "30"}
        _, without_extra = self._post_json("/api/calculate", extra_req)
        _, with_extra = self._post_json(
            "/api/calculate", {**extra_req, "extra_monthly_principal": "300"}
        )
        self.assertEqual(with_extra["pmi_guidance"], without_extra["pmi_guidance"])

    def test_pmi_guidance_api_exclusions_and_sell_and_buy(self) -> None:
        base = {"mode": "payment", "home_price": "400000", "down_payment_unit": "percent"}
        for none_payload in (
            {**base, "down_payment": "20"},
            {**base, "down_payment": "5", "loan_type": "va"},
            {"mode": "payment", "home_price": "400000", "loan_type": "fha"},
            {"mode": "payment", "home_price": "300000", "down_payment": "300000"},
            {"mode": "payment", "home_price": "0", "down_payment": "0"},
        ):
            with self.subTest(none_payload=none_payload):
                status, state = self._post_json("/api/calculate", none_payload)
                self.assertEqual(status, HTTPStatus.OK)
                self.assertIsNone(state["pmi_guidance"])

        sale_base = {"mode": "payment", "home_price": "100000", "pmi": "0"}
        sale_zero_costs = {"selling_cost_percent": "0", "buyer_closing_cost_percent": "0"}
        _, sale_196 = self._post_json(
            "/api/calculate",
            {**sale_base, "home_sale": {**sale_zero_costs, "sale_price": "19600"}},
        )
        self.assertEqual(
            sale_196["pmi_guidance"],
            {
                "down_payment_tier": "15_to_20",
                "term_bucket": "over_20",
                "suggested_rate": 0.20,
                "range_low": 0.19,
                "range_high": 0.32,
                "below_min_down": False,
            },
        )
        _, sale_24 = self._post_json(
            "/api/calculate",
            {**sale_base, "home_sale": {**sale_zero_costs, "sale_price": "24000"}},
        )
        self.assertIsNone(sale_24["pmi_guidance"])


if __name__ == "__main__":
    unittest.main()
