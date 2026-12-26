from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
from typing import Any, cast
import unittest

from views.api import PMI_WARNING_MESSAGE
from views.page import (
    APP_TITLE,
    MISSING_GUIDE_MESSAGE,
    load_guide,
    render_page,
    render_template,
    serialize_inline_json,
)

_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
    }
)


@dataclass
class _HtmlNode:
    tag: str
    attrs: dict[str, str | None]
    order: int
    text_parts: list[str] = field(default_factory=list)
    children: list[_HtmlNode] = field(default_factory=list)

    @property
    def classes(self) -> frozenset[str]:
        raw = self.attrs.get("class") or ""
        return frozenset(raw.split())

    @property
    def text(self) -> str:
        return "".join(self.text_parts).strip()

    @property
    def full_text(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.full_text)
        return " ".join(part.strip() for part in parts if part.strip())


class _DomParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: list[_HtmlNode] = []
        self.by_id: dict[str, _HtmlNode] = {}
        self._stack: list[_HtmlNode] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _HtmlNode(tag=tag, attrs=dict(attrs), order=len(self.nodes))
        self.nodes.append(node)
        elem_id = node.attrs.get("id")
        if elem_id is not None:
            self.by_id[elem_id] = node
        if self._stack:
            self._stack[-1].children.append(node)
        if tag not in _VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        node = _HtmlNode(tag=tag, attrs=dict(attrs), order=len(self.nodes))
        self.nodes.append(node)
        elem_id = node.attrs.get("id")
        if elem_id is not None:
            self.by_id[elem_id] = node
        if self._stack:
            self._stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        while self._stack:
            popped = self._stack.pop()
            if popped.tag == tag:
                break

    def handle_data(self, data: str) -> None:
        if self._stack:
            self._stack[-1].text_parts.append(data)

    def find_all(
        self,
        *,
        tag: str | None = None,
        role: str | None = None,
        css_class: str | None = None,
    ) -> list[_HtmlNode]:
        matches: list[_HtmlNode] = []
        for node in self.nodes:
            if tag is not None and node.tag != tag:
                continue
            if role is not None and node.attrs.get("role") != role:
                continue
            if css_class is not None and css_class not in node.classes:
                continue
            matches.append(node)
        return matches


def _parse_dom(markup: str) -> _DomParser:
    parser = _DomParser()
    parser.feed(markup)
    return parser


class TestPageRendering(unittest.TestCase):
    def setUp(self) -> None:
        self.page = render_page()
        self.dom = _parse_dom(self.page)

    def test_page_structure_csp_hygiene_and_external_assets(self) -> None:
        titles = self.dom.find_all(tag="title")
        self.assertEqual(titles[0].text, APP_TITLE)
        self.assertEqual(self.dom.find_all(css_class="brand-name")[0].text, APP_TITLE)
        self.assertIn("Affordable User Guide", self.dom.by_id["guidePage"].full_text)

        self.assertEqual(self.dom.find_all(tag="style"), [])
        self.assertEqual(
            [node for node in self.dom.nodes if "style" in node.attrs], []
        )

        stylesheets = [
            node.attrs.get("href")
            for node in self.dom.find_all(tag="link")
            if node.attrs.get("rel") == "stylesheet"
        ]
        self.assertEqual(stylesheets, ["/static/styles.css"])

        scripts = self.dom.find_all(tag="script")
        self.assertEqual(len(scripts), 2)
        self.assertEqual(scripts[0].attrs.get("id"), "appBootstrap")
        self.assertEqual(scripts[0].attrs.get("type"), "application/json")
        self.assertEqual(scripts[1].attrs.get("type"), "module")
        self.assertEqual(scripts[1].attrs.get("src"), "/static/js/app.js")

        for removed in ("quitButton", "closedScreen", "/api/quit", "/api/reset", "/api/state"):
            self.assertNotIn(removed, self.page)

    def test_page_starts_with_form_defaults_and_no_estimate(self) -> None:
        bootstrap_node = self.dom.by_id["appBootstrap"]
        bootstrap = cast(dict[str, Any], json.loads(bootstrap_node.text))
        self.assertEqual(bootstrap["default_loan_term"], "30")
        self.assertEqual(bootstrap["default_pmi_placeholder"], "0.00")
        self.assertEqual(bootstrap["default_pmi_warning"], PMI_WARNING_MESSAGE)
        self.assertEqual(
            bootstrap["down_payment_placeholders"],
            {"dollars": "0", "percent": "0"},
        )
        self.assertEqual(
            bootstrap["property_tax_placeholders"],
            {"percent": "0.74", "dollars": "0"},
        )
        self.assertEqual(
            bootstrap["house_insurance_placeholders"],
            {"percent": "0.74", "dollars": "0"},
        )
        self.assertNotIn("initial_state", bootstrap)
        self.assertIn("is-empty", self.dom.by_id["summaryCard"].classes)
        for control in ("jumpToSummaryBtn", "extraMonthlyPrincipal", "applyExtraButton"):
            self.assertIn("disabled", self.dom.by_id[control].attrs)

    def test_dual_mode_tabs_primary_inputs_and_loan_term_controls(self) -> None:
        self.assertTrue(self.dom.find_all(role="tablist"))
        tabs = self.dom.find_all(role="tab")
        self.assertEqual([tab.text for tab in tabs], ["Find Home Price", "Find Monthly Payment"])
        self.assertTrue(self.dom.find_all(role="tabpanel"))
        self.assertEqual(
            self.dom.by_id["calculatorNavButton"].attrs.get("aria-current"), "page"
        )
        self.assertEqual(self.dom.by_id["monthlyPayment"].attrs.get("placeholder"), "3000")
        self.assertEqual(self.dom.by_id["homePrice"].attrs.get("placeholder"), "425000")
        self.assertEqual(self.dom.by_id["downPayment"].attrs.get("placeholder"), "0")

        term_switch = self.dom.by_id["loanTermSwitch"]
        self.assertEqual(term_switch.attrs.get("aria-labelledby"), "loanTermLabel")
        term_radios = [
            child for child in term_switch.children if child.attrs.get("role") == "radio"
        ]
        self.assertEqual([r.attrs.get("data-loan-term") for r in term_radios], ["30", "15"])
        self.assertIn("loanTerm", self.dom.by_id)

    def test_down_payment_unit_and_loan_type_radiogroups(self) -> None:
        unit_switch = self.dom.by_id["downPaymentUnitSwitch"]
        self.assertEqual(unit_switch.attrs.get("role"), "radiogroup")
        self.assertEqual(unit_switch.attrs.get("aria-label"), "Down payment unit")
        self.assertIn("seg-control-attached", unit_switch.classes)
        unit_radios = [c for c in unit_switch.children if c.attrs.get("role") == "radio"]
        self.assertEqual([r.attrs.get("data-unit") for r in unit_radios], ["dollars", "percent"])
        self.assertEqual(
            [r.attrs.get("aria-label") for r in unit_radios],
            ["Dollars ($)", "Percent (%)"],
        )
        self.assertEqual([r.attrs.get("aria-checked") for r in unit_radios], ["true", "false"])

        loan_switch = self.dom.by_id["loanTypeSwitch"]
        self.assertEqual(loan_switch.attrs.get("aria-labelledby"), "loanTypeLabel")
        loan_radios = [c for c in loan_switch.children if c.attrs.get("role") == "radio"]
        self.assertEqual(
            [r.attrs.get("data-loan-type") for r in loan_radios],
            ["conventional", "va", "fha"],
        )
        self.assertEqual([r.text for r in loan_radios], ["Conventional", "VA", "FHA"])
        self.assertEqual([r.attrs["aria-checked"] for r in loan_radios], ["true", "false", "false"])
        self.assertEqual([r.attrs["tabindex"] for r in loan_radios], ["0", "-1", "-1"])
        self.assertEqual(self.dom.by_id["downPayment"].attrs["data-fha-percent"], "3.5")
        self.assertIn("hidden", self.dom.by_id["fhaSummary"].classes)

        for switch_id, input_id, label_aria in (
            ("propertyTaxUnitSwitch", "propertyTax", "Property tax unit"),
            ("houseInsuranceUnitSwitch", "houseInsurance", "Homeowner's insurance unit"),
        ):
            switch = self.dom.by_id[switch_id]
            self.assertEqual(switch.attrs.get("role"), "radiogroup")
            self.assertEqual(switch.attrs.get("aria-label"), label_aria)
            self.assertIn("seg-control-attached-annual", switch.classes)
            radios = [c for c in switch.children if c.attrs.get("role") == "radio"]
            self.assertEqual([r.attrs.get("data-unit") for r in radios], ["dollars", "percent"])
            self.assertEqual([r.text for r in radios], ["$/yr", "%/yr"])
            self.assertEqual([r.attrs.get("aria-checked") for r in radios], ["false", "true"])
            self.assertEqual([r.attrs.get("tabindex") for r in radios], ["-1", "0"])
            self.assertNotIn("maxlength", self.dom.by_id[input_id].attrs)

    def test_va_fee_controls_and_exemption_guidance(self) -> None:
        fields = self.dom.by_id["vaFields"]
        self.assertIn("hidden", fields.classes)
        self.assertIn("disabled", fields.attrs)
        self.assertIn("hidden", self.dom.by_id["vaSummary"].classes)
        for element_id, label, checked in (
            ("vaFirstUse", "First use", True),
            ("vaExempt", "Fee exempt", False),
            ("vaFinanceFee", "Finance fee", True),
        ):
            checkbox = self.dom.by_id[element_id]
            self.assertEqual(checkbox.attrs["type"], "checkbox")
            self.assertEqual("checked" in checkbox.attrs, checked)
            self.assertIn(label, fields.full_text)
        hint = self.dom.by_id["vaFeeHint"]
        self.assertEqual(self.dom.by_id["vaExempt"].attrs["aria-describedby"], "vaFeeHint")
        self.assertIn("VA disability compensation", hint.full_text)

    def test_pmi_notice_amortization_and_document_order_invariants(self) -> None:
        self.assertEqual(self.dom.find_all(tag="dialog"), [])
        self.assertNotIn("showModal", self.page)

        pmi_notice = self.dom.by_id["pmiNotice"]
        self.assertEqual(pmi_notice.attrs.get("role"), "region")
        self.assertEqual(pmi_notice.attrs.get("aria-label"), "PMI notice")
        self.assertEqual(pmi_notice.attrs.get("aria-hidden"), "true")
        self.assertIn("inert", pmi_notice.attrs)
        self.assertEqual(self.dom.by_id["pmiNoticeMessage"].text, PMI_WARNING_MESSAGE)
        pmi_apply = self.dom.by_id["pmiNoticeApplyBtn"]
        self.assertIn("hidden", pmi_apply.classes)
        self.assertEqual(pmi_apply.attrs.get("type"), "button")
        self.assertLess(pmi_apply.order, self.dom.by_id["pmiNoticeUseVaBtn"].order)
        self.assertEqual(self.dom.by_id["pmiNoticeUseVaBtn"].text, "Use VA Loan")
        self.assertIn("pmiNoticeDismissBtn", self.dom.by_id)
        self.assertEqual(self.dom.by_id["pmiNoticeAnnouncer"].attrs.get("role"), "status")

        pmi_hint = self.dom.by_id["pmiHint"]
        self.assertIn("status-note", pmi_hint.classes)
        self.assertNotIn("hidden", pmi_hint.classes)
        self.assertEqual(self.dom.by_id["pmi"].attrs.get("aria-describedby"), "pmiHint")
        self.assertIn("0.2%", pmi_hint.text)
        self.assertIn("1.4%", pmi_hint.text)

        sale_pmi_apply = self.dom.by_id["saleNoticeApplyPmiBtn"]
        self.assertIn("hidden", sale_pmi_apply.classes)
        self.assertEqual(sale_pmi_apply.attrs.get("type"), "button")
        self.assertLess(
            self.dom.by_id["saleNoticeUseProceedsBtn"].order, sale_pmi_apply.order
        )
        self.assertLess(
            sale_pmi_apply.order, self.dom.by_id["saleNoticeUseVaBtn"].order
        )

        guide_text = self.dom.by_id["guidePage"].full_text
        self.assertIn("15% to below 20% down", guide_text)
        self.assertIn("3% to below 5% down", guide_text)
        self.assertNotIn("| --- |", guide_text)

        clear_extra = self.dom.by_id["clearExtraButton"]
        self.assertEqual(clear_extra.attrs.get("type"), "button")
        self.assertIn("disabled", clear_extra.attrs)
        self.assertNotIn("hidden", clear_extra.classes)

        self.assertIn("is-idle", self.dom.by_id["extraSavingsSummary"].classes)
        self.assertIn("is-neutral", self.dom.by_id["pmiDropoffBanner"].classes)
        self.assertIn("is-inactive", self.dom.by_id["accelLegendItem"].classes)

        for required_id in (
            "summaryCard",
            "summaryEmptyState",
            "monthlyBreakdown",
            "monthlyBreakdownBar",
            "monthlyBreakdownLegend",
            "loanSplitWrap",
            "amortizationCard",
            "amortizationChart",
            "amortChartBody",
            "amortGridLayer",
            "amortBaseSeriesLayer",
            "amortAccelSeriesLayer",
            "amortCursorLayer",
            "extraPaymentForm",
            "extraMonthlyPrincipal",
            "scheduleDetails",
            "scheduleGranularitySwitch",
            "scheduleSeriesSwitch",
            "jumpToSummaryBtn",
        ):
            self.assertIn(required_id, self.dom.by_id)

        self.assertLess(
            self.dom.by_id["calculatorPage"].order, self.dom.by_id["summaryCard"].order
        )
        self.assertLess(
            self.dom.by_id["summaryCard"].order, self.dom.by_id["guidePage"].order
        )
        summary_live = self.dom.find_all(css_class="summary-live")[0]
        self.assertEqual(summary_live.attrs.get("aria-live"), "polite")
        self.assertLess(summary_live.order, pmi_notice.order)
        self.assertLess(pmi_notice.order, self.dom.by_id["guidePage"].order)
        self.assertLess(
            self.dom.by_id["calculateButton"].order, self.dom.by_id["errorBanner"].order
        )
        amort_workspace = self.dom.find_all(css_class="amort-workspace")[0]
        self.assertLess(amort_workspace.order, self.dom.by_id["pmiDropoffBanner"].order)
        self.assertLess(
            self.dom.by_id["pmiDropoffBanner"].order,
            self.dom.by_id["scheduleDetails"].order,
        )

    def test_sell_and_buy_progressive_disclosure_dom_and_aria(self) -> None:
        switch = self.dom.by_id["sellingHomeSwitch"]
        self.assertEqual(switch.attrs.get("role"), "switch")
        self.assertEqual(switch.attrs.get("aria-checked"), "false")
        self.assertEqual(switch.attrs.get("aria-controls"), "homeSalePanel")
        self.assertIn("Selling a current home?", switch.full_text)
        self.assertEqual(self.dom.by_id["salePrice"].attrs.get("placeholder"), "e.g. 450000")
        self.assertEqual(
            self.dom.by_id["currentMonthlyPayment"].attrs.get("placeholder"), "Optional"
        )
        for required_id in (
            "homeSalePanel",
            "mortgagePayoff",
            "sellingCostPercent",
            "buyerClosingCostPercent",
            "closingCostHint",
            "cashToCloseSummary",
            "cashToCloseTotal",
            "cashToCloseSub",
            "cashReserve",
            "additionalCash",
            "useSaleProceedsCheckbox",
            "homeSaleSummary",
            "saleNotice",
            "saleNoticeUseProceedsBtn",
            "handoffPriceBtn",
        ):
            self.assertIn(required_id, self.dom.by_id)

        closing_input = self.dom.by_id["buyerClosingCostPercent"]
        self.assertEqual(closing_input.attrs.get("name"), "buyer_closing_cost_percent")
        self.assertEqual(closing_input.attrs.get("placeholder"), "3")
        self.assertNotIn("disabled", closing_input.attrs)
        self.assertIn("hidden", self.dom.by_id["closingCostHint"].classes)
        self.assertGreater(
            closing_input.order, self.dom.by_id["calculatorFormFields"].order
        )
        self.assertLess(
            self.dom.by_id["cashToCloseSummary"].order,
            self.dom.by_id["homeSaleSummary"].order,
        )

    def test_missing_guide_returns_affordable_issue_link(self) -> None:
        self.assertEqual(
            load_guide(Path("/nonexistent/user_guide.md")),
            MISSING_GUIDE_MESSAGE,
        )

    def test_serialize_inline_json_escapes_script_breakout_characters(self) -> None:
        encoded = serialize_inline_json({"msg": "</script>&<>\u2028\u2029"})
        self.assertNotIn("</script>", encoded)
        self.assertNotIn("<", encoded)
        self.assertNotIn(">", encoded)
        self.assertNotIn("&", encoded)
        self.assertNotIn("\u2028", encoded)
        self.assertNotIn("\u2029", encoded)
        self.assertEqual(json.loads(encoded), {"msg": "</script>&<>\u2028\u2029"})

    def test_render_template_strict_keys_and_single_pass_non_rescanning(self) -> None:
        self.assertEqual(
            render_template("Hello {{name}} ({{role}})", {"name": "Ada", "role": "eng"}),
            "Hello Ada (eng)",
        )
        self.assertEqual(
            render_template(
                "A={{first}} B={{second}}",
                {"first": "{{second}} {{missing}}", "second": "literal"},
            ),
            "A={{second}} {{missing}} B=literal",
        )
        with self.assertRaises(KeyError):
            render_template("Hello {{missing}}", {})
        with self.assertRaises(KeyError):
            render_template("Hello {{name}}", {"name": "Ada", "extra": "unused"})


if __name__ == "__main__":
    unittest.main()
