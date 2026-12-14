"""Unit tests for the Affordable controller, Markdown renderer, and web UI."""

from __future__ import annotations

from http import HTTPStatus
import json
from pathlib import Path
import unittest

from models.affordability_calculator import DownPaymentUnit, LoanType
from views.controller import (
    AffordableController,
    FormInputs,
    MISSING_GUIDE_MESSAGE,
    PMI_WARNING_MESSAGE,
    ValidationError,
)
from views.markdown_renderer import render_markdown
from views.web_app import AffordableWebApp, MAX_REQUEST_BODY_BYTES


class TestAffordableWebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.app = AffordableWebApp()

    def _post_json(
        self, path: str, payload: dict[str, object]
    ) -> tuple[int, dict[str, object]]:
        body = json.dumps(payload).encode("utf-8")
        response = self.app.handle_request("POST", path, body)
        return response.status, json.loads(response.body.decode("utf-8"))

    def test_index_renders_dual_mode_ui_and_guide(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertIn("<title>Affordable</title>", page)
        self.assertIn('<div class="brand-name">Affordable</div>', page)
        self.assertIn("Affordable User Guide", page)
        self.assertIn('role="tablist"', page)
        self.assertIn('role="tab"', page)
        self.assertIn('role="tabpanel"', page)
        self.assertIn('aria-live="polite"', page)
        self.assertIn('aria-current="page"', page)
        self.assertIn("Find Home Price", page)
        self.assertIn("Find Monthly Payment", page)
        self.assertIn('id="monthlyPayment"', page)
        self.assertIn('placeholder="3000"', page)
        self.assertIn("$/mo", page)
        self.assertIn('id="homePrice"', page)
        self.assertIn('placeholder="425000"', page)
        self.assertIn('id="monthlyBreakdown"', page)

    def test_initial_state_is_zeroed(self) -> None:
        response = self.app.handle_request("GET", "/api/state")
        self.assertEqual(response.status, HTTPStatus.OK)
        state = json.loads(response.body.decode("utf-8"))
        self.assertEqual(state["mode"], "affordability")
        self.assertEqual(state["home_price"], 0)
        self.assertEqual(state["home_affordability"], 0)
        self.assertEqual(state["monthly_payment"], 0)
        self.assertEqual(
            state["monthly_breakdown"],
            {
                "principal_and_interest": 0,
                "property_tax": 0,
                "house_insurance": 0,
                "hoa": 0,
                "pmi": 0,
                "total": 0,
            },
        )
        self.assertEqual(state["total_loan_cost"], 0)
        self.assertEqual(state["total_principal"], 0)
        self.assertEqual(state["total_interest"], 0)
        self.assertEqual(state["down_payment_label"], "-")
        self.assertEqual(state["loan_type"], "conventional")
        self.assertIsNone(state["pmi_warning"])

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
        self.assertEqual(state["home_affordability"], 310908)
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
        self.assertEqual(state["home_affordability"], 271329)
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
        self.assertEqual(state["home_affordability"], 321210)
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
        self.assertEqual(state["home_affordability"], 425000)
        self.assertEqual(state["monthly_payment"], 2940)
        self.assertEqual(
            state["monthly_breakdown"],
            {
                "principal_and_interest": 2066,
                "property_tax": 262,
                "house_insurance": 262,
                "hoa": 350,
                "pmi": 0,
                "total": 2940,
            },
        )
        self.assertEqual(state["total_loan_cost"], 743715)
        self.assertEqual(state["total_principal"], 340000)
        self.assertEqual(state["total_interest"], 403715)
        self.assertEqual(state["down_payment_percent"], 20)
        self.assertEqual(state["down_payment_label"], "Down Payment: 20%")
        self.assertIsNone(state["pmi_warning"])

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
        self.assertGreater(state["home_affordability"], 0)
        self.assertEqual(state["down_payment_label"], "Down Payment: 20%")
        self.assertIsNone(state["pmi_warning"])

    def test_calculate_accepts_small_scientific_and_negative_zero_floats(self) -> None:
        status, state = self._post_json(
            "/api/calculate",
            {"mode": "payment", "home_price": 400000, "pmi": 0.00005},
        )
        self.assertEqual(status, HTTPStatus.OK)
        self.assertGreater(state["monthly_payment"], 0)

        inputs = FormInputs.from_mapping({"mode": "payment", "pmi": -0.0})
        self.assertEqual(inputs.pmi, "0")

    def test_reset_preserves_or_switches_mode_and_clears_pmi_warning(self) -> None:
        self._post_json("/api/calculate", {"mode": "payment", "home_price": "425000"})

        empty_resp = self.app.handle_request("POST", "/api/reset")
        self.assertEqual(empty_resp.status, HTTPStatus.OK)
        empty_state = json.loads(empty_resp.body.decode("utf-8"))
        self.assertEqual(empty_state["mode"], "payment")
        self.assertEqual(empty_state["home_price"], 0)
        self.assertEqual(empty_state["monthly_payment"], 0)
        self.assertEqual(empty_state["down_payment_label"], "-")
        self.assertIsNone(empty_state["pmi_warning"])

        status_switch, switched = self._post_json(
            "/api/reset", {"mode": "affordability"}
        )
        self.assertEqual(status_switch, HTTPStatus.OK)
        self.assertEqual(switched["mode"], "affordability")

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
        _, warned = self._post_json("/api/calculate", payload)
        self.assertEqual(warned["pmi_warning"], PMI_WARNING_MESSAGE)
        _, reset_state = self._post_json("/api/reset", {})
        self.assertIsNone(reset_state["pmi_warning"])
        _, state_after_reset = self._post_json("/api/calculate", payload)
        self.assertEqual(state_after_reset["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_failed_reset_leaves_current_state_unchanged(self) -> None:
        _, initial = self._post_json(
            "/api/calculate", {"mode": "payment", "home_price": "425000"}
        )
        bad_status, _ = self._post_json("/api/reset", {"mode": "invalid"})
        self.assertEqual(bad_status, HTTPStatus.BAD_REQUEST)

        oversized = b" " * (MAX_REQUEST_BODY_BYTES + 1)
        too_large = self.app.handle_request("POST", "/api/reset", oversized)
        self.assertEqual(too_large.status, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)

        state_resp = self.app.handle_request("GET", "/api/state")
        current = json.loads(state_resp.body.decode("utf-8"))
        self.assertEqual(current, initial)

    def test_invalid_inputs_and_reset_payloads_return_400_or_413(self) -> None:
        for bad_payload in (
            {"monthly_payment": "abc"},
            {"property_tax": "."},
            {"down_payment": "-500"},
            {"loan_term": "20"},
            {"mode": "unknown"},
            {"mode": ""},
            {"mode": 123},
            {"mode": True},
            {"monthly_payment": True},
            {"home_price": False},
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
            reset_resp = self.app.handle_request("POST", "/api/reset", raw_bad_json)
            self.assertEqual(reset_resp.status, HTTPStatus.BAD_REQUEST)

        for bad_reset in (
            {"mode": "unknown"},
            {"mode": ""},
            {"mode": None},
            {"mode": True},
        ):
            status, _ = self._post_json("/api/reset", bad_reset)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST)

        oversized = b" " * (MAX_REQUEST_BODY_BYTES + 1)
        self.assertEqual(
            self.app.handle_request("POST", "/api/calculate", oversized).status,
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )
        self.assertEqual(
            self.app.handle_request("POST", "/api/reset", oversized).status,
            HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

    def test_from_mapping_rejects_bool_and_non_finite(self) -> None:
        for bad_mapping in (
            {"monthly_payment": True},
            {"down_payment": False},
            {"interest_rate": float("nan")},
            {"property_tax": float("inf")},
            {"hoa_monthly": float("-inf")},
            {"home_price": 10**400},
            {"mode": True},
        ):
            with self.assertRaises(ValidationError):
                FormInputs.from_mapping(bad_mapping)

    def test_quit_signals_shutdown(self) -> None:
        response = self.app.handle_request("POST", "/api/quit")
        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertTrue(response.should_shutdown)

    def test_unknown_route_and_wrong_method(self) -> None:
        not_found = self.app.handle_request("GET", "/unknown")
        self.assertEqual(not_found.status, HTTPStatus.NOT_FOUND)
        wrong_method = self.app.handle_request("GET", "/api/calculate")
        self.assertEqual(wrong_method.status, HTTPStatus.METHOD_NOT_ALLOWED)
        wrong_reset = self.app.handle_request("GET", "/api/reset")
        self.assertEqual(wrong_reset.status, HTTPStatus.METHOD_NOT_ALLOWED)

    def test_missing_guide_returns_affordable_issue_link(self) -> None:
        controller = AffordableController(guide_path=Path("/nonexistent/user_guide.md"))
        self.assertEqual(controller.load_guide(), MISSING_GUIDE_MESSAGE)

    def test_markdown_renderer_escapes_html_and_formats_elements(self) -> None:
        rendered = render_markdown(
            "# Title\n\nUse **bold** and `code` with <script>alert(1)</script>.\n\n"
            "- Item one\n- See https://example.com.\n"
        )
        self.assertIn("<h1>Title</h1>", rendered)
        self.assertIn("<strong>bold</strong>", rendered)
        self.assertIn("<code>code</code>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertIn('href="https://example.com"', rendered)

    def test_index_renders_down_payment_unit_radiogroup(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertIn('id="downPaymentUnitSwitch"', page)
        self.assertIn('role="radiogroup"', page)
        self.assertIn('aria-label="Down payment unit"', page)
        self.assertIn('role="radio"', page)
        self.assertIn('data-unit="dollars"', page)
        self.assertIn('data-unit="percent"', page)
        self.assertIn('aria-label="Dollars ($)"', page)
        self.assertIn('aria-label="Percent (%)"', page)
        self.assertIn('aria-checked="true"', page)
        self.assertIn('aria-checked="false"', page)
        self.assertIn("1fr 124px 68px", page)
        self.assertIn("1fr 104px 64px", page)
        self.assertIn("downPaymentDrafts", page)

    def test_percent_mode_blank_defaults_and_summary_fields(self) -> None:
        init_resp = self.app.handle_request("GET", "/api/state")
        init_state = json.loads(init_resp.body.decode("utf-8"))
        self.assertEqual(init_state["down_payment_unit"], "dollars")
        self.assertEqual(init_state["down_payment_amount"], 0)

        status_pay, pay_state = self._post_json(
            "/api/calculate",
            {"mode": "payment", "down_payment_unit": "percent"},
        )
        self.assertEqual(status_pay, HTTPStatus.OK)
        self.assertEqual(pay_state["home_price"], 425000)
        self.assertEqual(pay_state["monthly_payment"], 2940)
        self.assertEqual(pay_state["down_payment_unit"], "percent")
        self.assertEqual(pay_state["down_payment_percent"], 20)
        self.assertEqual(pay_state["down_payment_amount"], 85000)
        self.assertEqual(pay_state["down_payment_label"], "Down Payment: $85,000")
        self.assertIsNone(pay_state["pmi_warning"])

        status_aff, aff_state = self._post_json(
            "/api/calculate",
            {"mode": "affordability", "down_payment_unit": "percent"},
        )
        self.assertEqual(status_aff, HTTPStatus.OK)
        self.assertEqual(aff_state["home_price"], 434838)
        self.assertEqual(aff_state["monthly_payment"], 3000)
        self.assertEqual(aff_state["down_payment_unit"], "percent")
        self.assertEqual(aff_state["down_payment_percent"], 20)
        self.assertEqual(aff_state["down_payment_amount"], 86968)
        self.assertEqual(aff_state["down_payment_label"], "Down Payment: $86,968")
        self.assertIsNone(aff_state["pmi_warning"])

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

        self._post_json("/api/reset", {})
        status_1999, state_1999 = self._post_json(
            "/api/calculate", {**base, "down_payment": "19.99"}
        )
        self.assertEqual(status_1999, HTTPStatus.OK)
        self.assertEqual(state_1999["down_payment_percent"], 19.99)
        self.assertEqual(state_1999["down_payment_amount"], 19990)
        self.assertEqual(state_1999["pmi_warning"], PMI_WARNING_MESSAGE)

        self._post_json("/api/reset", {})
        status_zero, state_zero = self._post_json(
            "/api/calculate",
            {**base, "home_price": "425000", "down_payment": "0"},
        )
        self.assertEqual(status_zero, HTTPStatus.OK)
        self.assertEqual(state_zero["down_payment_percent"], 0)
        self.assertEqual(state_zero["down_payment_amount"], 0)
        self.assertEqual(state_zero["down_payment_label"], "Down Payment: $0")
        self.assertEqual(state_zero["pmi_warning"], PMI_WARNING_MESSAGE)

        self._post_json("/api/reset", {})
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

    def test_reset_preserves_switches_and_atomically_validates_unit_and_loan_type(
        self,
    ) -> None:
        _, initial = self._post_json(
            "/api/calculate",
            {
                "mode": "payment",
                "home_price": "100000",
                "down_payment": "10",
                "down_payment_unit": "percent",
                "pmi": "0",
            },
        )
        self.assertEqual(initial["pmi_warning"], PMI_WARNING_MESSAGE)
        self.assertEqual(initial["loan_type"], "conventional")

        for bad_reset in (
            {"down_payment_unit": "invalid"},
            {"down_payment_unit": ""},
            {"down_payment_unit": None},
            {"down_payment_unit": True},
            {"mode": "affordability", "down_payment_unit": "bad"},
            {"loan_type": "fha"},
            {"loan_type": ""},
            {"loan_type": None},
            {"loan_type": True},
            {"mode": "affordability", "loan_type": "VA"},
        ):
            bad_status, _ = self._post_json("/api/reset", bad_reset)
            self.assertEqual(bad_status, HTTPStatus.BAD_REQUEST, msg=str(bad_reset))

        current = json.loads(
            self.app.handle_request("GET", "/api/state").body.decode("utf-8")
        )
        self.assertEqual(current, initial)
        self.assertEqual(current["pmi_warning"], PMI_WARNING_MESSAGE)

        keep_status, kept = self._post_json("/api/reset", {})
        self.assertEqual(keep_status, HTTPStatus.OK)
        self.assertEqual(kept["mode"], "payment")
        self.assertEqual(kept["down_payment_unit"], "percent")
        self.assertEqual(kept["loan_type"], "conventional")
        self.assertEqual(kept["down_payment_amount"], 0)
        self.assertEqual(kept["down_payment_label"], "-")
        self.assertIsNone(kept["pmi_warning"])

        switch_status, switched = self._post_json(
            "/api/reset",
            {
                "mode": "affordability",
                "down_payment_unit": "dollars",
                "loan_type": "va",
            },
        )
        self.assertEqual(switch_status, HTTPStatus.OK)
        self.assertEqual(switched["mode"], "affordability")
        self.assertEqual(switched["down_payment_unit"], "dollars")
        self.assertEqual(switched["loan_type"], "va")

        keep_va_status, kept_va = self._post_json("/api/reset", {})
        self.assertEqual(keep_va_status, HTTPStatus.OK)
        self.assertEqual(kept_va["loan_type"], "va")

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

        inputs_enum = FormInputs.from_mapping(
            {"down_payment_unit": DownPaymentUnit.PERCENT}
        )
        self.assertEqual(inputs_enum.down_payment_unit, "percent")
        inputs_none = FormInputs.from_mapping({"down_payment_unit": None})
        self.assertEqual(inputs_none.down_payment_unit, "dollars")
        with self.assertRaises(ValidationError):
            FormInputs.from_mapping({"down_payment_unit": True})


    def test_index_renders_inline_pmi_notice_and_loan_type_switch(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertNotIn('<dialog id="pmiDialog">', page)
        self.assertNotIn("showModal", page)
        self.assertIn('id="pmiNotice"', page)
        self.assertIn('role="region"', page)
        self.assertIn('aria-label="PMI notice"', page)
        self.assertIn('id="pmiNoticeUseVaBtn"', page)
        self.assertIn("Use VA Loan", page)
        self.assertIn('id="pmiNoticeDismissBtn"', page)
        self.assertIn('id="pmiNoticeAnnouncer"', page)
        self.assertIn('role="status"', page)
        self.assertIn('id="loanTypeSwitch"', page)
        self.assertIn('aria-labelledby="loanTypeLabel"', page)
        self.assertIn('data-loan-type="conventional"', page)
        self.assertIn('data-loan-type="va"', page)
        self.assertIn("Conventional", page)
        self.assertIn(">VA</button>", page)
        self.assertIn("conventionalPmiDraft", page)
        self.assertIn("pmiNoticeDismissed", page)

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
            },
        )
        self.assertEqual(conv_zero["pmi_warning"], PMI_WARNING_MESSAGE)
        self.assertIsNone(va_with_pmi["pmi_warning"])
        self.assertEqual(va_with_pmi["monthly_payment"], conv_zero["monthly_payment"])
        self.assertEqual(
            va_with_pmi["monthly_breakdown"], conv_zero["monthly_breakdown"]
        )

    def test_loan_type_api_and_mapping_validation(self) -> None:
        for bad_payload in (
            {"loan_type": "fha"},
            {"loan_type": "VA"},
            {"loan_type": ""},
            {"loan_type": True},
            {"loan_type": 1},
            {"loan_type": "va", "pmi": True},
        ):
            status, body = self._post_json("/api/calculate", bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST, msg=str(bad_payload))
            self.assertIn("error", body)

        inputs_enum = FormInputs.from_mapping({"loan_type": LoanType.VA})
        self.assertEqual(inputs_enum.loan_type, "va")
        inputs_none = FormInputs.from_mapping({"loan_type": None})
        self.assertEqual(inputs_none.loan_type, "conventional")
        with self.assertRaises(ValidationError):
            FormInputs.from_mapping({"loan_type": True})


if __name__ == "__main__":
    unittest.main()
