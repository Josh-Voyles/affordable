"""Unit tests for the Affordable controller, Markdown renderer, and web UI."""

from __future__ import annotations

from http import HTTPStatus
import json
from pathlib import Path
import unittest

from views.controller import (
    AffordableController,
    MISSING_GUIDE_MESSAGE,
    PMI_WARNING_MESSAGE,
)
from views.markdown_renderer import render_markdown
from views.web_app import AffordableWebApp


class TestAffordableWebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.app = AffordableWebApp()

    def _post_json(self, path: str, payload: dict[str, object]) -> tuple[int, dict[str, object]]:
        body = json.dumps(payload).encode("utf-8")
        response = self.app.handle_request("POST", path, body)
        return response.status, json.loads(response.body.decode("utf-8"))

    def test_index_renders_affordable_branding_and_guide(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertIn("<title>Affordable</title>", page)
        self.assertIn('<div class="brand-name">Affordable</div>', page)
        self.assertIn("Affordable User Guide", page)

    def test_initial_state_is_zeroed(self) -> None:
        response = self.app.handle_request("GET", "/api/state")
        self.assertEqual(response.status, HTTPStatus.OK)
        state = json.loads(response.body.decode("utf-8"))
        self.assertEqual(state["home_affordability"], 0)
        self.assertEqual(state["total_loan_cost"], 0)
        self.assertEqual(state["total_principal"], 0)
        self.assertEqual(state["total_interest"], 0)
        self.assertEqual(state["down_payment_label"], "-")

    def test_calculate_known_case_1_and_pmi_warning_once(self) -> None:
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
        self.assertEqual(state["home_affordability"], 310908)
        self.assertEqual(state["total_loan_cost"], 360000)
        self.assertEqual(state["total_principal"], 310907)
        self.assertEqual(state["total_interest"], 49093)
        self.assertEqual(state["down_payment_label"], "Down Payment: 0%")
        self.assertEqual(state["pmi_warning"], PMI_WARNING_MESSAGE)

        status_repeat, state_repeat = self._post_json("/api/calculate", payload)
        self.assertEqual(status_repeat, HTTPStatus.OK)
        self.assertIsNone(state_repeat["pmi_warning"])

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

    def test_calculate_blank_inputs_use_defaults(self) -> None:
        status, state = self._post_json("/api/calculate", {})
        self.assertEqual(status, HTTPStatus.OK)
        self.assertGreater(state["home_affordability"], 0)
        self.assertTrue(str(state["down_payment_label"]).startswith("Down Payment: "))

    def test_reset_restores_initial_state_and_rearms_pmi_warning(self) -> None:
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
        self._post_json("/api/calculate", payload)

        status, reset_state = self._post_json("/api/reset", {})
        self.assertEqual(status, HTTPStatus.OK)
        self.assertEqual(reset_state["home_affordability"], 0)
        self.assertEqual(reset_state["total_loan_cost"], 0)
        self.assertEqual(reset_state["total_principal"], 0)
        self.assertEqual(reset_state["total_interest"], 0)
        self.assertEqual(reset_state["down_payment_label"], "-")

        _, state_after_reset = self._post_json("/api/calculate", payload)
        self.assertEqual(state_after_reset["pmi_warning"], PMI_WARNING_MESSAGE)

    def test_invalid_inputs_return_bad_request(self) -> None:
        for bad_payload in (
            {"monthly_payment": "abc"},
            {"property_tax": "."},
            {"down_payment": "-500"},
            {"loan_term": "20"},
        ):
            status, body = self._post_json("/api/calculate", bad_payload)
            self.assertEqual(status, HTTPStatus.BAD_REQUEST)
            self.assertIn("error", body)

    def test_quit_signals_shutdown(self) -> None:
        response = self.app.handle_request("POST", "/api/quit")
        self.assertEqual(response.status, HTTPStatus.OK)
        self.assertTrue(response.should_shutdown)

    def test_unknown_route_and_wrong_method(self) -> None:
        not_found = self.app.handle_request("GET", "/unknown")
        self.assertEqual(not_found.status, HTTPStatus.NOT_FOUND)
        wrong_method = self.app.handle_request("GET", "/api/calculate")
        self.assertEqual(wrong_method.status, HTTPStatus.METHOD_NOT_ALLOWED)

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


if __name__ == "__main__":
    unittest.main()
