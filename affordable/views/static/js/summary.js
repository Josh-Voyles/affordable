import {
  formatCompactCurrency,
  formatCurrency,
  formatCurrencyWithCents,
  formatDuration,
  formatHeroValue,
  formatPmiRate,
  formatSignedCurrency,
  setMetricText,
  setSlotLayerVisible,
} from "./utils.js";

const PMI_TIER_LABELS = {
  "15_to_20": "15%\u201320%",
  "10_to_15": "10%\u201315%",
  "5_to_10": "5%\u201310%",
  "3_to_5": "3%\u20135%",
  below_3: "3%\u20135%",
};

function getPmiTermYears(state, guidance) {
  return (
    state.amortization?.loan_term_years ??
    (guidance.term_bucket === "up_to_20" ? 15 : 30)
  );
}

function formatPmiNoticeText(guidance, termYears, fallbackWarning) {
  if (!guidance) {
    return fallbackWarning;
  }
  const rate = formatPmiRate(guidance.suggested_rate);
  const low = formatPmiRate(guidance.range_low);
  const high = formatPmiRate(guidance.range_high);
  if (guidance.below_min_down) {
    return `Conventional loans typically require at least 3% down and PMI below 20%. At 3%\u20135% down (${termYears}-yr), typical PMI is ${rate}% (~740 credit; ${low}%\u2013${high}% for 680\u2013760+).`;
  }
  const tierLabel = PMI_TIER_LABELS[guidance.down_payment_tier] || "below 20%";
  return `PMI is typically required below 20% down. For ${tierLabel} down (${termYears}-yr), typical PMI is ${rate}% (~740 credit; ${low}%\u2013${high}% for 680\u2013760+).`;
}

function buildModeHandoffLabel(state) {
  if (state.mode === "affordability" && Number(state.home_price) > 0) {
    return `Open ${formatCurrency(state.home_price)} in Find Monthly Payment \u2192`;
  }
  if (state.mode === "payment" && Number(state.monthly_payment) > 0) {
    return `Open ${formatHeroValue("payment", state.monthly_payment)} in Find Home Price \u2192`;
  }
  return "";
}

function buildSummaryStatusText(state, dismissed = false) {
  if (dismissed) {
    return "PMI notice dismissed for this estimate.";
  }
  if (state.fha) {
    return "Total P&I excludes monthly MIP. Check your FHA eligibility and county loan limit with a lender.";
  }
  if (state.home_sale && state.home_price > 0) {
    const hs = state.home_sale;
    const dpText =
      hs.down_payment_percent !== null ? `${hs.down_payment_percent}%` : "0%";
    if (state.total_principal === 0) {
      return `Sale proceeds cover the purchase and closing costs in full with ${formatCurrency(hs.cash_left_after_closing)} left over.`;
    }
    return `Sale proceeds cover your ${dpText} down payment and closing costs with ${formatCurrency(hs.cash_left_after_closing)} left after closing.`;
  }
  if (state.home_price === 0) {
    return "No housing cost estimated for $0 inputs.";
  }
  if (state.total_principal === 0) {
    return "No financed loan. Paid in full at closing.";
  }
  if (state.loan_type === "va") {
    if (state.va?.mode === "financed" && state.total_interest > 0) {
      return "VA loans have no PMI. You pay interest on the funding fee when you roll it into the mortgage.";
    }
    return "VA loan active. Private Mortgage Insurance does not apply.";
  }
  if (
    !state.home_sale &&
    Number(state.monthly_breakdown?.pmi || 0) > 0 &&
    state.amortization?.pmi_dropoff?.request_80_month === 0
  ) {
    return "Down payment is 20% or more. Conventional PMI is typically not required; clear PMI to remove it.";
  }
  if (state.monthly_breakdown && Number(state.monthly_breakdown.pmi || 0) > 0) {
    return "Estimated PMI is included in the monthly breakdown. See drop-off milestones below.";
  }
  if (state.down_payment_percent !== null && Number(state.down_payment_percent) >= 20) {
    return "Down payment is 20% or more. Conventional PMI is typically not required.";
  }
  return "Estimate updated for your current loan assumptions.";
}

function formatCashToCloseSub(cashToClose, homePrice, { compact = false } = {}) {
  if (Number(homePrice) <= 0 || !cashToClose) {
    return "No upfront cash estimated";
  }
  const fmt = compact ? formatCompactCurrency : formatCurrency;
  const parts = [];
  if (Number(cashToClose.down_payment) > 0) {
    parts.push(`${fmt(cashToClose.down_payment)} down`);
  }
  if (Number(cashToClose.buyer_closing_costs) > 0) {
    const label = compact
      ? `${fmt(cashToClose.buyer_closing_costs)} (${cashToClose.buyer_closing_cost_percent}%)`
      : `${fmt(cashToClose.buyer_closing_costs)} closing (${cashToClose.buyer_closing_cost_percent}%)`;
    parts.push(label);
  }
  if (Number(cashToClose.upfront_loan_fee) > 0) {
    parts.push(`${fmt(cashToClose.upfront_loan_fee)} VA fee`);
  }
  if (parts.length === 0) {
    return "$0 down \u00b7 0% closing costs";
  }
  return parts.join(" + ");
}

function vaFeeSummary(va) {
  if (va.mode === "exempt") {
    return "VA funding fee: $0 (exempt)";
  }
  const use = va.use === "first" ? "first use" : "subsequent use";
  const fee = `VA funding fee (${va.rate_percent}%, ${use}): ${formatCurrencyWithCents(va.amount)}`;
  const base = `Base loan: ${formatCurrencyWithCents(va.base_loan)}`;
  if (va.mode === "upfront") {
    return `${fee} at closing\n${base} · Down payment + fee: ${formatCurrencyWithCents(va.down_payment_plus_upfront_fee)}`;
  }
  return `${fee} financed\n${base} · Starting equity: ${formatSignedCurrency(va.initial_equity)}`;
}

function buildSaleAlert(state) {
  const hs = state.home_sale;
  if (!hs) {
    return null;
  }
  let pmiSuffix = "";
  let suggestedPmiRate = null;
  if (state.pmi_warning) {
    const guidance = state.pmi_guidance;
    if (guidance) {
      const rate = formatPmiRate(guidance.suggested_rate);
      const low = formatPmiRate(guidance.range_low);
      const high = formatPmiRate(guidance.range_high);
      const termYears = getPmiTermYears(state, guidance);
      const tierLabel = PMI_TIER_LABELS[guidance.down_payment_tier] || "below 20%";
      pmiSuffix = guidance.below_min_down
        ? ` Conventional loans also typically require at least 3% down and PMI (~${rate}% at 3%\u20135% down, ${termYears}-yr).`
        : ` Conventional PMI also typically applies (~${rate}% for ${tierLabel} down, ${termYears}-yr; ${low}%\u2013${high}% for 680\u2013760+).`;
      suggestedPmiRate = rate;
    } else {
      pmiSuffix = " Conventional PMI also typically applies below 20% down.";
    }
  }
  const canUseProceeds = hs.down_payment_source === "custom";
  const canUseVa = Boolean(state.pmi_warning);
  const limitNote =
    hs.cash_limited_max_price !== null
      ? ` At ${hs.down_payment_percent}% down, available cash supports up to ${formatCurrency(hs.cash_limited_max_price)}.`
      : "";

  if (hs.net_sale_proceeds < 0) {
    const gap = formatCurrency(Math.abs(hs.net_sale_proceeds));
    const totalNeed = formatCurrency(hs.cash_shortfall);
    const msg =
      hs.cash_shortfall > 0
        ? `Payoff and selling costs exceed the sale price by ${gap}. You need ${totalNeed} in cash to close both transactions.${limitNote}${pmiSuffix}`
        : `Payoff and selling costs exceed the sale price by ${gap}, covered by your additional cash.${pmiSuffix}`;
    return {
      severity: "danger",
      title: "Underwater Sale:",
      message: msg,
      canUseProceeds: canUseProceeds && hs.cash_shortfall > 0,
      canUseVa,
      suggestedPmiRate,
    };
  }

  if (hs.cash_shortfall > 0) {
    return {
      severity: "warn",
      title: "Cash Shortfall:",
      message: `You need ${formatCurrency(hs.cash_shortfall)} more in cash to cover down payment and closing costs.${limitNote}${pmiSuffix}`,
      canUseProceeds,
      canUseVa,
      suggestedPmiRate,
    };
  }

  if (hs.reserve_shortfall > 0) {
    return {
      severity: "warn",
      title: "Reserve Shortfall:",
      message: `${formatCurrency(hs.cash_left_after_closing)} remains after closing, ${formatCurrency(hs.reserve_shortfall)} below your ${formatCurrency(hs.cash_reserve_target)} reserve goal.${limitNote}${pmiSuffix}`,
      canUseProceeds,
      canUseVa,
      suggestedPmiRate,
    };
  }

  return null;
}

export function createSummaryController({
  theme,
  defaultPmiWarning,
  getFallbackFocus,
  onUseVa,
  onApplyPmi,
  onUseSaleProceeds,
  onHandoffMode,
}) {
  const summaryCard = document.getElementById("summaryCard");
  const summaryEmptyState = document.getElementById("summaryEmptyState");
  const heroLabel = document.getElementById("heroLabel");
  const heroValue = document.getElementById("heroValue");
  const downPaymentHeader = document.getElementById("downPaymentHeader");
  const fhaSummary = document.getElementById("fhaSummary");
  const vaSummary = document.getElementById("vaSummary");
  const totalCostEl = document.getElementById("totalCost");
  const principalEl = document.getElementById("principal");
  const interestEl = document.getElementById("interest");
  const heroSubRow = document.getElementById("heroSubRow");
  const paymentDeltaBadge = document.getElementById("paymentDeltaBadge");
  const handoffPriceBtn = document.getElementById("handoffPriceBtn");
  const cashToCloseSummary = document.getElementById("cashToCloseSummary");
  const cashToCloseTotalEl = document.getElementById("cashToCloseTotal");
  const cashToCloseSubEl = document.getElementById("cashToCloseSub");
  const homeSaleSummary = document.getElementById("homeSaleSummary");
  const saleNetProceedsEl = document.getElementById("saleNetProceeds");
  const saleNetProceedsSubEl = document.getElementById("saleNetProceedsSub");
  const saleCashToCloseEl = document.getElementById("saleCashToClose");
  const saleCashToCloseSubEl = document.getElementById("saleCashToCloseSub");
  const saleCashOutcomeLabelEl = document.getElementById("saleCashOutcomeLabel");
  const saleCashOutcomeEl = document.getElementById("saleCashOutcome");
  const saleCashOutcomeSubEl = document.getElementById("saleCashOutcomeSub");
  const saleMoveContextEl = document.getElementById("saleMoveContext");
  const monthlyBreakdownContext = document.getElementById("monthlyBreakdownContext");
  const monthlyBreakdownBar = document.getElementById("monthlyBreakdownBar");
  const monthlyBreakdownLegend = document.getElementById("monthlyBreakdownLegend");
  const loanSplitBar = document.getElementById("loanSplitBar");
  const loanSplitCaption = document.getElementById("loanSplitCaption");
  const pmiNotice = document.getElementById("pmiNotice");
  const pmiNoticeMessage = document.getElementById("pmiNoticeMessage");
  const pmiNoticeAnnouncer = document.getElementById("pmiNoticeAnnouncer");
  const pmiNoticeApplyBtn = document.getElementById("pmiNoticeApplyBtn");
  const pmiNoticeUseVaBtn = document.getElementById("pmiNoticeUseVaBtn");
  const pmiNoticeDismissBtn = document.getElementById("pmiNoticeDismissBtn");
  const saleNotice = document.getElementById("saleNotice");
  const saleNoticeTitle = document.getElementById("saleNoticeTitle");
  const saleNoticeMessage = document.getElementById("saleNoticeMessage");
  const saleNoticeActions = document.getElementById("saleNoticeActions");
  const saleNoticeUseProceedsBtn = document.getElementById("saleNoticeUseProceedsBtn");
  const saleNoticeApplyPmiBtn = document.getElementById("saleNoticeApplyPmiBtn");
  const saleNoticeUseVaBtn = document.getElementById("saleNoticeUseVaBtn");

  const breakdownParts = [
    ["principal_and_interest", "P&I", theme.vizPi],
    ["property_tax", "Tax", theme.vizTax],
    ["house_insurance", "Insurance", theme.vizInsurance],
    ["hoa", "HOA", theme.vizHoa],
    ["pmi", "PMI", theme.vizPmi],
    ["fha_mip", "FHA MIP", theme.vizPmi],
  ];

  const breakdownSegments = new Map();
  for (const [key, , color] of breakdownParts) {
    let segment = monthlyBreakdownBar.querySelector(`[data-part="${key}"]`);
    if (!segment) {
      segment = document.createElement("span");
      segment.className = "stacked-segment";
      segment.dataset.part = key;
      monthlyBreakdownBar.appendChild(segment);
    }
    segment.style.background = color;
    breakdownSegments.set(key, segment);
  }

  const loanSplitSegments = {
    principal: loanSplitBar.querySelector('[data-split="principal"]'),
    interest: loanSplitBar.querySelector('[data-split="interest"]'),
  };
  if (loanSplitSegments.principal) {
    loanSplitSegments.principal.style.background = theme.vizPrincipal;
  }
  if (loanSplitSegments.interest) {
    loanSplitSegments.interest.style.background = theme.vizInterest;
  }

  let pmiNoticeDismissed = false;
  let lastAnnouncedPmi = "";

  function resetApplyPmiButton(btn) {
    btn.classList.add("hidden");
    delete btn.dataset.rate;
  }

  function setApplyPmiButton(btn, rate) {
    if (rate) {
      btn.textContent = `Use ${rate}% PMI`;
      btn.dataset.rate = rate;
      btn.classList.remove("hidden");
    } else {
      resetApplyPmiButton(btn);
    }
  }

  function setSummaryFooter({
    showNotice = false,
    warningMessage = "",
    suggestedPmiRate = null,
    saleAlert = null,
    fallbackText = "",
    announce = false,
  }) {
    const preservedWarning = warningMessage || defaultPmiWarning;
    if (pmiNoticeMessage.textContent !== preservedWarning) {
      pmiNoticeMessage.textContent = preservedWarning;
    }

    const showSaleAlert = Boolean(saleAlert);
    const showPmi = !showSaleAlert && Boolean(showNotice);

    if (!showPmi && pmiNotice.contains(document.activeElement)) {
      const fallbackFocus = getFallbackFocus();
      if (fallbackFocus) {
        fallbackFocus.focus();
      }
    }
    if (!showSaleAlert && saleNotice.contains(document.activeElement)) {
      const fallbackFocus = getFallbackFocus();
      if (fallbackFocus) {
        fallbackFocus.focus();
      }
    }

    if (showSaleAlert) {
      const hasSalePmiRate = Boolean(saleAlert.suggestedPmiRate);
      if (
        (!hasSalePmiRate && document.activeElement === saleNoticeApplyPmiBtn) ||
        (!saleAlert.canUseProceeds &&
          document.activeElement === saleNoticeUseProceedsBtn) ||
        (!saleAlert.canUseVa && document.activeElement === saleNoticeUseVaBtn)
      ) {
        const fallbackFocus = getFallbackFocus();
        if (fallbackFocus) {
          fallbackFocus.focus();
        }
      }
      const wasHidden = saleNotice.classList.contains("is-hidden-slot");
      saleNotice.classList.toggle("callout-danger", saleAlert.severity === "danger");
      saleNotice.classList.toggle("callout-warn", saleAlert.severity !== "danger");
      saleNoticeTitle.textContent = saleAlert.title;
      saleNoticeMessage.textContent = saleAlert.message;
      saleNoticeUseProceedsBtn.classList.toggle("hidden", !saleAlert.canUseProceeds);
      setApplyPmiButton(saleNoticeApplyPmiBtn, saleAlert.suggestedPmiRate);
      saleNoticeUseVaBtn.classList.toggle("hidden", !saleAlert.canUseVa);
      saleNoticeActions.classList.toggle(
        "hidden",
        !saleAlert.canUseProceeds && !hasSalePmiRate && !saleAlert.canUseVa
      );
      resetApplyPmiButton(pmiNoticeApplyBtn);
      setSlotLayerVisible(summaryEmptyState, false);
      setSlotLayerVisible(pmiNotice, false);
      setSlotLayerVisible(saleNotice, true);
      const fullAnnouncement = `${saleAlert.title} ${saleAlert.message}`;
      if (announce && (wasHidden || lastAnnouncedPmi !== fullAnnouncement)) {
        pmiNoticeAnnouncer.textContent = fullAnnouncement;
        lastAnnouncedPmi = fullAnnouncement;
      }
      return;
    }

    setSlotLayerVisible(saleNotice, false);
    resetApplyPmiButton(saleNoticeApplyPmiBtn);

    if (showPmi) {
      const hasPmiRate = Boolean(suggestedPmiRate);
      if (!hasPmiRate && document.activeElement === pmiNoticeApplyBtn) {
        const fallbackFocus = getFallbackFocus();
        if (fallbackFocus) {
          fallbackFocus.focus();
        }
      }
      setApplyPmiButton(pmiNoticeApplyBtn, suggestedPmiRate);
      const wasHidden = pmiNotice.classList.contains("is-hidden-slot");
      setSlotLayerVisible(summaryEmptyState, false);
      setSlotLayerVisible(pmiNotice, true);
      if (announce && (wasHidden || lastAnnouncedPmi !== preservedWarning)) {
        pmiNoticeAnnouncer.textContent = preservedWarning;
        lastAnnouncedPmi = preservedWarning;
      }
      return;
    }

    setSlotLayerVisible(pmiNotice, false);
    resetApplyPmiButton(pmiNoticeApplyBtn);
    pmiNoticeAnnouncer.textContent = "";
    lastAnnouncedPmi = "";
    summaryEmptyState.textContent = fallbackText;
    setSlotLayerVisible(summaryEmptyState, true);
  }

  function renderHomeSaleSummary(state, animate) {
    const hs = state.home_sale;
    const handoffLabel = buildModeHandoffLabel(state);
    const showHandoff = Boolean(handoffLabel);
    if (showHandoff) {
      handoffPriceBtn.textContent = handoffLabel;
      handoffPriceBtn.classList.remove("hidden");
    } else {
      if (document.activeElement === handoffPriceBtn) {
        const fallbackFocus = getFallbackFocus();
        if (fallbackFocus) {
          fallbackFocus.focus();
        }
      }
      handoffPriceBtn.classList.add("hidden");
    }

    if (!hs) {
      paymentDeltaBadge.classList.add("hidden");
      homeSaleSummary.classList.add("hidden");
      cashToCloseSummary.classList.remove("hidden");
      const ctc = state.cash_to_close || { total: 0 };
      setMetricText(cashToCloseTotalEl, formatCurrency(ctc.total), animate);
      cashToCloseSubEl.textContent = formatCashToCloseSub(ctc, state.home_price, {
        compact: false,
      });
      heroSubRow.classList.toggle("hidden", !showHandoff);
      return;
    }

    cashToCloseSummary.classList.add("hidden");

    const showDelta =
      hs.monthly_payment_delta !== null && hs.current_monthly_payment !== null;
    if (showDelta) {
      const delta = Number(hs.monthly_payment_delta);
      const annual = Number(hs.annual_payment_delta);
      const currentText = formatCurrency(hs.current_monthly_payment);
      paymentDeltaBadge.classList.remove("delta-savings", "delta-increase");
      if (delta === 0) {
        paymentDeltaBadge.textContent = `Same as current ${currentText}/mo`;
      } else if (delta < 0) {
        paymentDeltaBadge.classList.add("delta-savings");
        paymentDeltaBadge.textContent = `-${formatCurrency(Math.abs(delta))}/mo (-${formatCurrency(Math.abs(annual))}/yr) vs. current ${currentText}/mo`;
      } else {
        paymentDeltaBadge.classList.add("delta-increase");
        paymentDeltaBadge.textContent = `+${formatCurrency(delta)}/mo (+${formatCurrency(annual)}/yr) vs. current ${currentText}/mo`;
      }
      paymentDeltaBadge.classList.remove("hidden");
    } else {
      paymentDeltaBadge.classList.add("hidden");
    }
    heroSubRow.classList.toggle("hidden", !showDelta && !showHandoff);

    homeSaleSummary.classList.remove("hidden");
    setMetricText(saleNetProceedsEl, formatSignedCurrency(hs.net_sale_proceeds), animate);
    saleNetProceedsEl.classList.toggle("metric-danger", hs.net_sale_proceeds < 0);
    let proceedsSub = `${formatCompactCurrency(hs.sale_price)} \u2212 ${formatCompactCurrency(hs.mortgage_payoff)} \u2212 ${formatCompactCurrency(hs.selling_costs)} (${hs.selling_cost_percent}%)`;
    if (hs.additional_cash > 0) {
      proceedsSub += ` + ${formatCompactCurrency(hs.additional_cash)} added`;
    }
    saleNetProceedsSubEl.textContent = proceedsSub;

    const ctc = state.cash_to_close || {
      down_payment: hs.down_payment_applied,
      buyer_closing_cost_percent: hs.buyer_closing_cost_percent,
      buyer_closing_costs: hs.buyer_closing_costs,
      upfront_loan_fee: 0,
      total: hs.total_cash_to_close,
    };
    setMetricText(saleCashToCloseEl, formatCurrency(hs.total_cash_to_close), animate);
    saleCashToCloseSubEl.textContent = formatCashToCloseSub(ctc, state.home_price, {
      compact: true,
    });

    saleCashOutcomeEl.classList.remove("metric-positive", "metric-danger", "metric-warn");
    if (hs.cash_shortfall > 0) {
      saleCashOutcomeLabelEl.textContent = "Cash Needed";
      setMetricText(saleCashOutcomeEl, `-${formatCurrency(hs.cash_shortfall)}`, animate);
      saleCashOutcomeEl.classList.add("metric-danger");
      saleCashOutcomeSubEl.textContent =
        hs.net_sale_proceeds < 0 ? "Sale & closing shortfall" : "Short at closing";
    } else if (hs.reserve_shortfall > 0) {
      saleCashOutcomeLabelEl.textContent = "Cash Left Over";
      setMetricText(saleCashOutcomeEl, formatCurrency(hs.cash_left_after_closing), animate);
      saleCashOutcomeEl.classList.add("metric-warn");
      saleCashOutcomeSubEl.textContent =
        `${formatCompactCurrency(hs.reserve_shortfall)} below ${formatCompactCurrency(hs.cash_reserve_target)} reserve`;
    } else {
      saleCashOutcomeLabelEl.textContent = "Cash Left Over";
      setMetricText(saleCashOutcomeEl, formatCurrency(hs.cash_left_after_closing), animate);
      saleCashOutcomeEl.classList.add("metric-positive");
      if (hs.cash_reserve_target > 0 && hs.excess_cash_above_reserve > 0) {
        saleCashOutcomeSubEl.textContent =
          `${formatCompactCurrency(hs.cash_reserve_target)} reserve + ${formatCompactCurrency(hs.excess_cash_above_reserve)} extra`;
      } else if (hs.cash_reserve_target > 0) {
        saleCashOutcomeSubEl.textContent = `Meets ${formatCompactCurrency(hs.cash_reserve_target)} reserve`;
      } else {
        saleCashOutcomeSubEl.textContent = "After down & closing";
      }
    }

    saleMoveContextEl.replaceChildren();
    const contextItems = [
      `Switching costs: ${formatCurrency(hs.total_transaction_costs)}`,
      hs.mortgage_balance_delta === 0
        ? "Loan balance: Same"
        : `Loan balance: ${formatSignedCurrency(hs.mortgage_balance_delta, { alwaysSign: true })}`,
    ];
    if (
      state.home_price > 0 &&
      hs.current_equity_percent !== null &&
      hs.down_payment_percent !== null
    ) {
      const upfront = state.fha ?? state.va;
      const equity = upfront?.initial_equity ?? hs.down_payment_applied;
      const equityPercent = upfront?.initial_equity_percent ?? hs.down_payment_percent;
      contextItems.push(
        `Equity: ${formatCompactCurrency(hs.gross_equity)} (${hs.current_equity_percent}%) \u2192 ${formatCompactCurrency(equity)} (${equityPercent}%)`
      );
    }
    if (hs.cash_flow_breakeven_months !== null) {
      contextItems.push(`Break-even: ${formatDuration(hs.cash_flow_breakeven_months)}`);
    }
    for (const text of contextItems) {
      const span = document.createElement("span");
      span.className = "sale-context-item";
      span.textContent = text;
      saleMoveContextEl.appendChild(span);
    }
  }

  function setLegendPlaceholder(text) {
    monthlyBreakdownLegend.replaceChildren();
    const item = document.createElement("li");
    item.className = "legend-placeholder";
    item.textContent = text;
    monthlyBreakdownLegend.appendChild(item);
  }

  function renderMonthlyBreakdown(state) {
    vaSummary.classList.toggle("hidden", !state.va);
    vaSummary.textContent = state.va ? vaFeeSummary(state.va) : "";
    const fha = state.fha;
    fhaSummary.classList.toggle("hidden", !fha);
    if (fha) {
      const financed = `${formatCurrency(fha.financed_upfront_mip)} financed`;
      const upfront = fha.upfront_mip_at_closing
        ? `${formatCurrencyWithCents(fha.upfront_mip)} (${financed} + ${formatCurrencyWithCents(fha.upfront_mip_at_closing)} at closing)`
        : financed;
      fhaSummary.textContent =
        `FHA base loan: ${formatCurrency(fha.base_loan)} · Starting equity: ${formatCurrency(fha.initial_equity)}\n` +
        `Upfront MIP: ${upfront}\n` +
        `First-year MIP: ${formatCurrencyWithCents(fha.first_year_monthly_mip)}/mo ` +
        `(${fha.annual_mip_percent}% annually for ${formatDuration(fha.duration_months)})`;
    }
    monthlyBreakdownLegend.replaceChildren();
    const total = Number(state.monthly_payment);
    const breakdown = state.monthly_breakdown;
    const shares = state.monthly_breakdown_shares || {};
    if (!breakdown || total <= 0) {
      monthlyBreakdownContext.textContent = "Monthly Breakdown ($0/mo)";
      for (const segment of breakdownSegments.values()) {
        segment.style.flexGrow = "0";
        segment.classList.remove("is-active");
      }
      setLegendPlaceholder("No monthly housing costs estimated.");
      return;
    }

    monthlyBreakdownContext.textContent =
      state.mode === "payment"
        ? `Monthly Breakdown (on ${formatCurrency(state.home_price)} home)`
        : `Monthly Breakdown (${formatCurrency(total)}/mo)`;

    let rendered = 0;
    for (const [key, label, color] of breakdownParts) {
      const amount = Number(breakdown[key] || 0);
      const segment = breakdownSegments.get(key);
      if (amount <= 0) {
        if (segment) {
          segment.style.flexGrow = "0";
          segment.classList.remove("is-active");
        }
        continue;
      }
      rendered += 1;
      if (segment) {
        segment.style.flexGrow = String(amount);
        segment.classList.add("is-active");
      }

      const share = Number(shares[key] ?? Math.round((amount / total) * 100));
      const item = document.createElement("li");
      const swatch = document.createElement("span");
      swatch.className = "swatch";
      swatch.style.background = color;
      swatch.setAttribute("aria-hidden", "true");
      item.appendChild(swatch);
      item.appendChild(
        document.createTextNode(`${label} ${formatCurrency(amount)} (${share}%)`)
      );
      monthlyBreakdownLegend.appendChild(item);
    }

    if (rendered === 0) {
      setLegendPlaceholder("No monthly housing costs estimated.");
    }
  }

  function renderLoanSplit(state) {
    const totalCost = Number(state.total_loan_cost || 0);
    const principal = Number(state.total_principal || 0);
    const interest = Number(state.total_interest || 0);
    if (totalCost <= 0 || principal <= 0) {
      if (loanSplitSegments.principal) {
        loanSplitSegments.principal.style.flexGrow = "0";
        loanSplitSegments.principal.classList.remove("is-active");
      }
      if (loanSplitSegments.interest) {
        loanSplitSegments.interest.style.flexGrow = "0";
        loanSplitSegments.interest.classList.remove("is-active");
      }
      loanSplitCaption.textContent =
        Number(state.home_price || 0) > 0
          ? "Paid in full at closing \u00b7 No financed loan"
          : "Principal \u2014 \u00b7 Interest \u2014";
      return;
    }

    const principalPct = Math.round((principal / totalCost) * 100);
    const interestPct = 100 - principalPct;
    if (loanSplitSegments.principal) {
      loanSplitSegments.principal.style.flexGrow = String(principal);
      loanSplitSegments.principal.classList.toggle("is-active", principal > 0);
    }
    if (loanSplitSegments.interest) {
      loanSplitSegments.interest.style.flexGrow = String(interest);
      loanSplitSegments.interest.classList.toggle("is-active", interest > 0);
    }
    loanSplitCaption.textContent =
      `Principal ${principalPct}% \u00b7 Interest ${interestPct}%`;
  }

  function render(state, { animate = false, extraOnly = false } = {}) {
    const mode = state.mode === "payment" ? "payment" : "affordability";
    summaryCard.classList.remove("is-empty");
    heroLabel.textContent =
      mode === "payment" ? "Estimated Monthly Payment" : "Your Max House Price";
    const primaryAmount = mode === "payment" ? state.monthly_payment : state.home_price;
    setMetricText(heroValue, formatHeroValue(mode, primaryAmount), animate && !extraOnly);
    setMetricText(totalCostEl, formatCurrency(state.total_loan_cost), animate && !extraOnly);
    setMetricText(principalEl, formatCurrency(state.total_principal), animate && !extraOnly);
    setMetricText(interestEl, formatCurrency(state.total_interest), animate && !extraOnly);
    downPaymentHeader.textContent = state.down_payment_label;

    if (!extraOnly) {
      renderHomeSaleSummary(state, animate);
      renderMonthlyBreakdown(state);
      renderLoanSplit(state);
    }

    const saleAlert = buildSaleAlert(state);
    if (saleAlert) {
      setSummaryFooter({
        saleAlert,
        announce: !extraOnly,
      });
    } else if (state.pmi_warning) {
      const guidance = state.pmi_guidance || null;
      const termYears = guidance ? getPmiTermYears(state, guidance) : 30;
      setSummaryFooter({
        showNotice: !pmiNoticeDismissed,
        warningMessage: formatPmiNoticeText(guidance, termYears, state.pmi_warning),
        suggestedPmiRate: guidance ? formatPmiRate(guidance.suggested_rate) : null,
        fallbackText: buildSummaryStatusText(state, pmiNoticeDismissed),
        announce: !extraOnly,
      });
    } else {
      pmiNoticeDismissed = false;
      setSummaryFooter({
        showNotice: false,
        fallbackText: buildSummaryStatusText(state),
        announce: false,
      });
    }
  }

  function clear({ activeMode, summaryMessage }) {
    summaryCard.classList.add("is-empty");
    heroLabel.textContent =
      activeMode === "payment" ? "Estimated Monthly Payment" : "Your Max House Price";
    heroValue.textContent = formatHeroValue(activeMode, 0);
    totalCostEl.textContent = "$0";
    principalEl.textContent = "$0";
    interestEl.textContent = "$0";
    downPaymentHeader.textContent = "Down Payment: \u2014";
    heroSubRow.classList.add("hidden");
    paymentDeltaBadge.classList.add("hidden");
    handoffPriceBtn.classList.add("hidden");
    cashToCloseSummary.classList.remove("hidden");
    cashToCloseTotalEl.textContent = "$0";
    cashToCloseSubEl.textContent = "Down payment + buyer closing costs";
    homeSaleSummary.classList.add("hidden");
    fhaSummary.classList.add("hidden");
    vaSummary.classList.add("hidden");
    monthlyBreakdownContext.textContent = "Monthly Breakdown";
    for (const segment of breakdownSegments.values()) {
      segment.style.flexGrow = "0";
      segment.classList.remove("is-active");
    }
    setLegendPlaceholder("Select Calculate to view monthly cost shares.");
    if (loanSplitSegments.principal) {
      loanSplitSegments.principal.style.flexGrow = "0";
      loanSplitSegments.principal.classList.remove("is-active");
    }
    if (loanSplitSegments.interest) {
      loanSplitSegments.interest.style.flexGrow = "0";
      loanSplitSegments.interest.classList.remove("is-active");
    }
    loanSplitCaption.textContent = "Principal \u2014 \u00b7 Interest \u2014";
    setSummaryFooter({
      showNotice: false,
      fallbackText: summaryMessage || "Leave fields blank to use the defaults.",
      announce: false,
    });
  }

  function resetPmiDismissed() {
    pmiNoticeDismissed = false;
  }

  function scrollIntoView() {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    summaryCard.scrollIntoView({
      behavior: reduced ? "auto" : "smooth",
      block: "start",
    });
  }

  function bindEvents() {
    pmiNoticeApplyBtn.addEventListener("click", () => {
      if (pmiNoticeApplyBtn.dataset.rate) {
        onApplyPmi(pmiNoticeApplyBtn.dataset.rate);
      }
    });
    saleNoticeApplyPmiBtn.addEventListener("click", () => {
      if (saleNoticeApplyPmiBtn.dataset.rate) {
        onApplyPmi(saleNoticeApplyPmiBtn.dataset.rate);
      }
    });
    pmiNoticeUseVaBtn.addEventListener("click", onUseVa);
    saleNoticeUseVaBtn.addEventListener("click", onUseVa);
    saleNoticeUseProceedsBtn.addEventListener("click", onUseSaleProceeds);
    handoffPriceBtn.addEventListener("click", onHandoffMode);

    pmiNoticeDismissBtn.addEventListener("click", () => {
      if (pmiNotice.contains(document.activeElement)) {
        const targetInput = getFallbackFocus();
        if (targetInput) {
          targetInput.focus();
        }
      }
      pmiNoticeDismissed = true;
      setSummaryFooter({
        showNotice: false,
        fallbackText: "PMI notice dismissed for this estimate.",
        announce: false,
      });
    });
  }

  return {
    render,
    clear,
    resetPmiDismissed,
    scrollIntoView,
    bindEvents,
  };
}
