"""Unit tests for the Affordable web application, CLI, and Markdown renderer."""

from __future__ import annotations

from http import HTTPStatus
import io
import json
from pathlib import Path
from typing import Any, cast
import unittest

from main import parse_args
from models.affordability_calculator import DownPaymentUnit, LoanType
from views.markdown_renderer import render_markdown
from views.web_app import (
    AffordableWebApp,
    DEFAULT_HOST,
    DEFAULT_PORT,
    MAX_REQUEST_BODY_BYTES,
    MISSING_GUIDE_MESSAGE,
    PMI_WARNING_MESSAGE,
    ValidationError,
    _make_handler,
    _serialize_inline_json,
    calculate_payload,
    load_guide,
)


class _MemorySocket:
    def __init__(self, raw_request: bytes) -> None:
        self._input = io.BytesIO(raw_request)
        self.output = io.BytesIO()

    def makefile(self, mode: str, *_args: object, **_kwargs: object) -> io.BytesIO:
        return self._input if "r" in mode else self.output

    def sendall(self, data: bytes) -> None:
        self.output.write(data)

    def close(self) -> None:
        pass


class TestAffordableWebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.app = AffordableWebApp()

    def _post_json(
        self, path: str, payload: dict[str, object]
    ) -> tuple[int, dict[str, object]]:
        body = json.dumps(payload).encode("utf-8")
        response = self.app.handle_request("POST", path, body)
        return response.status, json.loads(response.body.decode("utf-8"))

    def test_cli_defaults_and_overrides(self) -> None:
        defaults = parse_args([])
        self.assertEqual(defaults.host, DEFAULT_HOST)
        self.assertEqual(defaults.port, DEFAULT_PORT)

        custom = parse_args(["--host", "0.0.0.0", "--port", "9090"])
        self.assertEqual(custom.host, "0.0.0.0")
        self.assertEqual(custom.port, 9090)

    def test_index_renders_web_only_dual_mode_ui_and_guide(self) -> None:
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
        self.assertNotIn("quitButton", page)
        self.assertNotIn("closedScreen", page)
        self.assertNotIn("/api/quit", page)
        self.assertNotIn("/api/reset", page)
        self.assertNotIn("/api/state", page)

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

    def _get_text(self, path: str) -> str:
        response = self.app.handle_request("GET", path)
        self.assertEqual(response.status, HTTPStatus.OK, msg=path)
        return response.body.decode("utf-8")

    def _extract_bootstrap(self, page: str) -> dict[str, Any]:
        marker = '<script id="appBootstrap" type="application/json">'
        start = page.index(marker) + len(marker)
        end = page.index("</script>", start)
        return cast(dict[str, Any], json.loads(page[start:end]))

    def test_blank_down_payment_defaults_to_zero_in_both_units(self) -> None:
        page = self.app.handle_request("GET", "/").body.decode("utf-8")
        self.assertRegex(
            page,
            r'<input id="downPayment"[^>]*placeholder="0"',
        )
        bootstrap = self._extract_bootstrap(page)
        self.assertEqual(
            bootstrap["down_payment_placeholders"],
            {"dollars": "0", "percent": "0"},
        )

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

    def test_unknown_removed_routes_and_wrong_methods(self) -> None:
        for method, route in (
            ("GET", "/unknown"),
            ("GET", "/api/state"),
            ("POST", "/api/reset"),
            ("POST", "/api/quit"),
        ):
            response = self.app.handle_request(method, route)
            self.assertEqual(response.status, HTTPStatus.NOT_FOUND, msg=f"{method} {route}")

        self.assertEqual(
            self.app.handle_request("GET", "/api/calculate").status,
            HTTPStatus.METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            self.app.handle_request("POST", "/").status,
            HTTPStatus.METHOD_NOT_ALLOWED,
        )

    def test_missing_guide_returns_affordable_issue_link(self) -> None:
        self.assertEqual(
            load_guide(Path("/nonexistent/user_guide.md")),
            MISSING_GUIDE_MESSAGE,
        )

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
        self.assertIn("seg-control-attached", page)
        self.assertIn("downPaymentDrafts", self._get_text("/static/js/form.js"))

    def test_index_renders_minimalist_workspace_and_loan_term_switch(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertIn('<link rel="stylesheet" href="/static/styles.css">', page)
        styles = self._get_text("/static/styles.css")
        self.assertIn('class="topbar"', page)
        self.assertIn('class="calculator-workspace"', page)
        self.assertIn('id="summaryCard"', page)
        self.assertIn('id="summaryEmptyState"', page)
        self.assertIn('id="loanTermSwitch"', page)
        self.assertIn('aria-labelledby="loanTermLabel"', page)
        self.assertIn('data-loan-term="30"', page)
        self.assertIn('data-loan-term="15"', page)
        self.assertIn('id="loanTerm"', page)
        self.assertIn("--accent: #0F6B63;", styles)
        self.assertNotIn("#b14138", styles)
        calc_start = page.index('id="calculatorPage"')
        guide_start = page.index('id="guidePage"')
        summary_pos = page.index('id="summaryCard"')
        pmi_pos = page.index('id="pmiNotice"')
        live_pos = page.index('class="summary-live" aria-live="polite"')
        self.assertLess(calc_start, summary_pos)
        self.assertLess(summary_pos, guide_start)
        self.assertLess(live_pos, pmi_pos)
        self.assertLess(pmi_pos, guide_start)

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
        self.assertIn("conventionalPmiDraft", self._get_text("/static/js/form.js"))
        self.assertIn("pmiNoticeDismissed", self._get_text("/static/js/summary.js"))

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

    def _send_raw_http(self, raw_request: bytes) -> str:
        handler_cls = _make_handler(self.app)
        sock = _MemorySocket(raw_request)
        handler_cls(cast(Any, sock), ("127.0.0.1", 0), cast(Any, None))
        return sock.output.getvalue().decode("utf-8")

    def test_http_handler_serves_headers_calculate_and_rejects_quit(self) -> None:
        index_raw = self._send_raw_http(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        self.assertTrue(index_raw.startswith("HTTP/1.0 200 "))
        self.assertIn("Cache-Control: no-store", index_raw)
        self.assertIn("X-Content-Type-Options: nosniff", index_raw)
        self.assertIn("<title>Affordable</title>", index_raw)

        calc_body = json.dumps({"mode": "payment", "home_price": "425000"}).encode("utf-8")
        calc_raw = self._send_raw_http(
            (
                f"POST /api/calculate HTTP/1.1\r\n"
                f"Host: localhost\r\n"
                f"Content-Type: application/json\r\n"
                f"Content-Length: {len(calc_body)}\r\n\r\n"
            ).encode("utf-8")
            + calc_body
        )
        self.assertTrue(calc_raw.startswith("HTTP/1.0 200 "))
        _, _, response_json = calc_raw.partition("\r\n\r\n")
        self.assertEqual(json.loads(response_json)["monthly_payment"], 3457)

        quit_raw = self._send_raw_http(
            b"POST /api/quit HTTP/1.1\r\nHost: localhost\r\nContent-Length: 0\r\n\r\n"
        )
        self.assertTrue(quit_raw.startswith("HTTP/1.0 404 "))

        bad_len_raw = self._send_raw_http(
            b"POST /api/calculate HTTP/1.1\r\nHost: localhost\r\nContent-Length: abc\r\n\r\n"
        )
        self.assertTrue(bad_len_raw.startswith("HTTP/1.0 400 "))

        huge_len_raw = self._send_raw_http(
            (
                f"POST /api/calculate HTTP/1.1\r\n"
                f"Host: localhost\r\n"
                f"Content-Length: {MAX_REQUEST_BODY_BYTES + 1}\r\n\r\n"
            ).encode("utf-8")
        )
        self.assertTrue(huge_len_raw.startswith("HTTP/1.0 413 "))

    def test_index_renders_visual_breakdown_and_amortization_ui(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertIn('id="monthlyBreakdownBar"', page)
        self.assertIn('id="monthlyBreakdownLegend"', page)
        self.assertIn('id="loanSplitWrap"', page)
        self.assertIn('id="amortizationCard"', page)
        self.assertIn('id="amortizationChart"', page)
        self.assertIn('id="amortChartBody"', page)
        self.assertIn('id="pmiDropoffBanner"', page)
        self.assertIn('id="extraPaymentForm"', page)
        self.assertIn('id="extraMonthlyPrincipal"', page)
        self.assertIn('id="extraSavingsSummary"', page)
        self.assertIn('id="scheduleDetails"', page)
        self.assertIn('id="scheduleGranularitySwitch"', page)
        self.assertIn('id="scheduleSeriesSwitch"', page)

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
                accel = cast(
                    dict[str, Any],
                    cast(dict[str, Any], with_extra["amortization"])["accelerated"],
                )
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
        va_amort = cast(dict[str, Any], va_state["amortization"])
        self.assertIsNone(va_amort["pmi_dropoff"])

    def test_index_renders_static_zero_shift_layout_and_initial_state(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        styles = self._get_text("/static/styles.css")

        self.assertIn("scrollbar-gutter: stable;", styles)
        self.assertIn("animation-duration: 0.001ms !important;", styles)
        self.assertIn("transition-delay: 0s !important;", styles)
        self.assertIn('id="monthlyBreakdown" class="monthly-breakdown"', page)
        self.assertIn('id="loanSplitWrap" class="loan-split"', page)
        self.assertIn('id="amortizationCard" class="card results-card"', page)
        self.assertIn('id="extraSavingsSummary" class="stat-strip savings-strip is-idle"', page)
        self.assertIn('id="clearExtraButton" type="button"', page)
        self.assertNotIn(
            'id="clearExtraButton" type="button"\n'
            '                          class="btn btn-secondary hidden"',
            page,
        )
        self.assertIn('id="pmiDropoffBanner" class="callout callout-info milestone-banner is-neutral"', page)
        self.assertIn('id="accelLegendItem" class="chart-legend-item is-inactive"', page)
        self.assertIn('id="scheduleSeriesSwitch" class="seg-control schedule-toggle"', page)
        self.assertIn('id="jumpToSummaryBtn"', page)
        self.assertIn('id="amortGridLayer"', page)
        self.assertIn('id="amortBaseSeriesLayer"', page)
        self.assertIn('id="amortAccelSeriesLayer"', page)
        self.assertIn('id="amortCursorLayer"', page)
        self.assertIn('role="region" aria-label="PMI notice" aria-hidden="true" inert', page)
        self.assertIn(f'<span id="pmiNoticeMessage">{PMI_WARNING_MESSAGE}</span>', page)
        self.assertIn('<script type="module" src="/static/js/app.js"></script>', page)

        calc_btn_pos = page.index('id="calculateButton"')
        err_banner_pos = page.index('id="errorBanner"')
        self.assertLess(calc_btn_pos, err_banner_pos)

        amort_ws_pos = page.index('class="amort-workspace"')
        pmi_dropoff_pos = page.index('id="pmiDropoffBanner"')
        schedule_pos = page.index('id="scheduleDetails"')
        self.assertLess(amort_ws_pos, pmi_dropoff_pos)
        self.assertLess(pmi_dropoff_pos, schedule_pos)

        embedded_initial = self._extract_bootstrap(page)["initial_state"]
        self.assertEqual(
            embedded_initial,
            calculate_payload({}, self.app.defaults).to_dict(),
        )

    def test_serialize_inline_json_escapes_script_breakout_characters(self) -> None:
        encoded = _serialize_inline_json({"msg": "</script>&<>\u2028\u2029"})
        self.assertNotIn("</script>", encoded)
        self.assertNotIn("<", encoded)
        self.assertNotIn(">", encoded)
        self.assertNotIn("&", encoded)
        self.assertNotIn("\u2028", encoded)
        self.assertNotIn("\u2029", encoded)
        self.assertEqual(json.loads(encoded), {"msg": "</script>&<>\u2028\u2029"})

    def test_index_renders_sell_and_buy_progressive_disclosure_ui(self) -> None:
        response = self.app.handle_request("GET", "/")
        self.assertEqual(response.status, HTTPStatus.OK)
        page = response.body.decode("utf-8")
        self.assertIn('id="sellingHomeSwitch"', page)
        self.assertIn('role="switch"', page)
        self.assertIn('aria-checked="false"', page)
        self.assertIn('aria-controls="homeSalePanel"', page)
        self.assertIn('id="homeSalePanel"', page)
        self.assertIn('id="salePrice"', page)
        self.assertIn('placeholder="e.g. 450000"', page)
        self.assertIn('id="mortgagePayoff"', page)
        self.assertIn('id="currentMonthlyPayment"', page)
        self.assertIn('placeholder="Optional"', page)
        self.assertIn('id="sellingCostPercent"', page)
        self.assertIn('id="buyerClosingCostPercent"', page)
        self.assertIn('id="cashReserve"', page)
        self.assertIn('id="additionalCash"', page)
        self.assertIn('id="useSaleProceedsCheckbox"', page)
        self.assertIn('id="homeSaleSummary"', page)
        self.assertIn('id="saleNotice"', page)
        self.assertIn('id="saleNoticeUseProceedsBtn"', page)
        self.assertIn('id="handoffPriceBtn"', page)
        self.assertIn("sanitizeNumericDraft", self._get_text("/static/js/utils.js"))
        self.assertIn("Selling a current home?", page)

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


if __name__ == "__main__":
    unittest.main()
