from __future__ import annotations

from http import HTTPStatus
import json
from typing import Any, cast
import unittest

from models.mortgage import AnnualCostUnit
from views.api import ValidationError, calculate_payload
from views.web_app import AffordableWebApp


class TestClosingCostsAndAnnualUnitsApi(unittest.TestCase):
    def setUp(self) -> None:
        self.app = AffordableWebApp()

    def _post_json(self, payload: dict[str, object]) -> tuple[int, dict[str, Any]]:
        body = json.dumps(payload).encode("utf-8")
        response = self.app.handle_request("POST", "/api/calculate", body)
        return response.status, cast(
            dict[str, Any], json.loads(response.body.decode("utf-8"))
        )

    def test_buy_only_cash_to_close_defaults_and_loan_types(self) -> None:
        status_default, default_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "400000",
                "down_payment": "5",
                "down_payment_unit": "percent",
            }
        )
        self.assertEqual(status_default, HTTPStatus.OK)
        self.assertEqual(
            default_state["cash_to_close"],
            {
                "down_payment": 20_000,
                "buyer_closing_cost_percent": 3.0,
                "buyer_closing_costs": 12_000,
                "upfront_loan_fee": 0,
                "total": 32_000,
            },
        )

        status_zero, zero_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "400000",
                "down_payment": "5",
                "down_payment_unit": "percent",
                "buyer_closing_cost_percent": "0",
            }
        )
        self.assertEqual(status_zero, HTTPStatus.OK)
        self.assertEqual(zero_state["monthly_payment"], default_state["monthly_payment"])
        self.assertEqual(zero_state["total_principal"], default_state["total_principal"])
        self.assertEqual(zero_state["cash_to_close"]["buyer_closing_costs"], 0)
        self.assertEqual(zero_state["cash_to_close"]["total"], 20_000)

        status_va, va_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "200000",
                "down_payment": "0",
                "loan_type": "va",
                "va_fee_mode": "upfront",
                "buyer_closing_cost_percent": "3",
            }
        )
        self.assertEqual(status_va, HTTPStatus.OK)
        self.assertEqual(
            va_state["cash_to_close"],
            {
                "down_payment": 0,
                "buyer_closing_cost_percent": 3.0,
                "buyer_closing_costs": 6_000,
                "upfront_loan_fee": 4_300,
                "total": 10_300,
            },
        )

        status_fha, fha_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "400000",
                "loan_type": "fha",
                "buyer_closing_cost_percent": "3",
            }
        )
        self.assertEqual(status_fha, HTTPStatus.OK)
        self.assertEqual(
            fha_state["cash_to_close"],
            {
                "down_payment": 14_000,
                "buyer_closing_cost_percent": 3.0,
                "buyer_closing_costs": 12_000,
                "upfront_loan_fee": 0,
                "total": 26_000,
            },
        )

    def test_sell_and_buy_top_level_and_legacy_closing_cost_compatibility(self) -> None:
        base_sale = {
            "sale_price": "400000",
            "mortgage_payoff": "250000",
            "selling_cost_percent": "7",
        }
        status_top, top_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "500000",
                "buyer_closing_cost_percent": "2.5",
                "home_sale": base_sale,
            }
        )
        self.assertEqual(status_top, HTTPStatus.OK)
        self.assertEqual(top_state["home_sale"]["buyer_closing_cost_percent"], 2.5)
        self.assertEqual(top_state["home_sale"]["buyer_closing_costs"], 12_500)
        self.assertEqual(
            top_state["cash_to_close"]["total"],
            top_state["home_sale"]["total_cash_to_close"],
        )

        status_legacy, legacy_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "500000",
                "home_sale": {**base_sale, "buyer_closing_cost_percent": "2.5"},
            }
        )
        self.assertEqual(status_legacy, HTTPStatus.OK)
        self.assertEqual(legacy_state["home_sale"], top_state["home_sale"])
        self.assertEqual(legacy_state["cash_to_close"], top_state["cash_to_close"])

        status_override, override_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "500000",
                "buyer_closing_cost_percent": "4",
                "home_sale": {**base_sale, "buyer_closing_cost_percent": "2.5"},
            }
        )
        self.assertEqual(status_override, HTTPStatus.OK)
        self.assertEqual(override_state["home_sale"]["buyer_closing_cost_percent"], 4.0)
        self.assertEqual(override_state["home_sale"]["buyer_closing_costs"], 20_000)

    def test_annual_dollar_tax_and_insurance_api_and_defaults(self) -> None:
        status_blank, blank_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "400000",
                "down_payment": "80000",
                "interest_rate": "0",
                "hoa_monthly": "0",
                "property_tax": "",
                "property_tax_unit": "dollars",
                "house_insurance": "",
                "house_insurance_unit": "dollars",
            }
        )
        self.assertEqual(status_blank, HTTPStatus.OK)
        self.assertEqual(blank_state["property_tax_unit"], "dollars")
        self.assertEqual(blank_state["house_insurance_unit"], "dollars")
        self.assertEqual(blank_state["monthly_breakdown"]["property_tax"], 0)
        self.assertEqual(blank_state["monthly_breakdown"]["house_insurance"], 0)

        status_pay, pay_state = self._post_json(
            {
                "mode": "payment",
                "home_price": "400000",
                "down_payment": "80000",
                "interest_rate": "0",
                "hoa_monthly": "250",
                "property_tax": "4800",
                "property_tax_unit": "dollars",
                "house_insurance": "1800",
                "house_insurance_unit": "dollars",
            }
        )
        self.assertEqual(status_pay, HTTPStatus.OK)
        self.assertEqual(pay_state["monthly_breakdown"]["property_tax"], 400)
        self.assertEqual(pay_state["monthly_breakdown"]["house_insurance"], 150)
        self.assertEqual(pay_state["monthly_breakdown"]["hoa"], 250)
        self.assertEqual(pay_state["monthly_payment"], 1_689)

        status_rev, rev_state = self._post_json(
            {
                "mode": "affordability",
                "monthly_payment": "3000",
                "down_payment": "20",
                "down_payment_unit": "percent",
                "interest_rate": "6.0",
                "hoa_monthly": "200",
                "property_tax": "4800",
                "property_tax_unit": "dollars",
                "house_insurance": "1800",
                "house_insurance_unit": "dollars",
            }
        )
        self.assertEqual(status_rev, HTTPStatus.OK)
        self.assertGreater(rev_state["home_price"], 0)
        self.assertEqual(rev_state["monthly_breakdown"]["property_tax"], 400)
        self.assertEqual(rev_state["monthly_breakdown"]["house_insurance"], 150)
        self.assertEqual(rev_state["property_tax_unit"], "dollars")
        self.assertEqual(rev_state["house_insurance_unit"], "dollars")

        payload_enum = calculate_payload(
            {
                "property_tax_unit": AnnualCostUnit.DOLLARS,
                "house_insurance_unit": AnnualCostUnit.DOLLARS,
            }
        )
        self.assertEqual(payload_enum.property_tax_unit, AnnualCostUnit.DOLLARS)
        self.assertEqual(payload_enum.house_insurance_unit, AnnualCostUnit.DOLLARS)

    def test_validation_rejects_invalid_closing_cost_and_annual_units(self) -> None:
        for bad_payload in (
            {"buyer_closing_cost_percent": "-1"},
            {"buyer_closing_cost_percent": "100"},
            {"buyer_closing_cost_percent": "120"},
            {"buyer_closing_cost_percent": "abc"},
            {"buyer_closing_cost_percent": True},
            {"property_tax_unit": "monthly"},
            {"property_tax_unit": ""},
            {"property_tax_unit": True},
            {"house_insurance_unit": "yearly"},
            {"house_insurance_unit": 12},
            {
                "mode": "affordability",
                "monthly_payment": "600",
                "down_payment": "100",
                "down_payment_unit": "percent",
                "hoa_monthly": "200",
                "property_tax": "3600",
                "property_tax_unit": "dollars",
                "house_insurance": "1200",
                "house_insurance_unit": "dollars",
            },
        ):
            status, body = self._post_json(bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_payload))
            self.assertIn("error", body)

        status_below, below_state = self._post_json(
            {
                "mode": "affordability",
                "monthly_payment": "599",
                "down_payment": "100",
                "down_payment_unit": "percent",
                "hoa_monthly": "200",
                "property_tax": "3600",
                "property_tax_unit": "dollars",
                "house_insurance": "1200",
                "house_insurance_unit": "dollars",
            }
        )
        self.assertEqual(status_below, HTTPStatus.OK)
        self.assertEqual(below_state["home_price"], 0)
        self.assertEqual(below_state["cash_to_close"]["total"], 0)

        for bad_float in (float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValidationError):
                calculate_payload({"buyer_closing_cost_percent": bad_float})


if __name__ == "__main__":
    unittest.main()
