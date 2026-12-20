
    const form = document.getElementById("calculatorForm");
    const formFields = document.getElementById("calculatorFormFields");
    const formStatusNormal = document.getElementById("formStatusNormal");
    const formStatusText = document.getElementById("formStatusText");
    const jumpToSummaryBtn = document.getElementById("jumpToSummaryBtn");
    const errorBanner = document.getElementById("errorBanner");
    const errorBannerText = document.getElementById("errorBannerText");
    const pmiNotice = document.getElementById("pmiNotice");
    const pmiNoticeMessage = document.getElementById("pmiNoticeMessage");
    const pmiNoticeAnnouncer = document.getElementById("pmiNoticeAnnouncer");
    const pmiNoticeUseVaBtn = document.getElementById("pmiNoticeUseVaBtn");
    const pmiNoticeDismissBtn = document.getElementById("pmiNoticeDismissBtn");
    const saleNotice = document.getElementById("saleNotice");
    const saleNoticeTitle = document.getElementById("saleNoticeTitle");
    const saleNoticeMessage = document.getElementById("saleNoticeMessage");
    const saleNoticeActions = document.getElementById("saleNoticeActions");
    const saleNoticeUseProceedsBtn = document.getElementById("saleNoticeUseProceedsBtn");
    const saleNoticeUseVaBtn = document.getElementById("saleNoticeUseVaBtn");
    const sellingHomeSwitch = document.getElementById("sellingHomeSwitch");
    const homeSalePanel = document.getElementById("homeSalePanel");
    const salePriceInput = document.getElementById("salePrice");
    const mortgagePayoffInput = document.getElementById("mortgagePayoff");
    const currentMonthlyPaymentInput = document.getElementById("currentMonthlyPayment");
    const sellingCostPercentInput = document.getElementById("sellingCostPercent");
    const buyerClosingCostPercentInput = document.getElementById("buyerClosingCostPercent");
    const cashReserveInput = document.getElementById("cashReserve");
    const additionalCashInput = document.getElementById("additionalCash");
    const homeSaleInputs = [
      salePriceInput,
      mortgagePayoffInput,
      currentMonthlyPaymentInput,
      sellingCostPercentInput,
      buyerClosingCostPercentInput,
      cashReserveInput,
      additionalCashInput,
    ];
    const downPaymentLabel = document.getElementById("downPaymentLabel");
    const downPaymentControl = document.getElementById("downPaymentControl");
    const useProceedsToggleWrap = document.getElementById("useProceedsToggleWrap");
    const useSaleProceedsCheckbox = document.getElementById("useSaleProceedsCheckbox");
    const heroSubRow = document.getElementById("heroSubRow");
    const paymentDeltaBadge = document.getElementById("paymentDeltaBadge");
    const handoffPriceBtn = document.getElementById("handoffPriceBtn");
    const homeSaleSummary = document.getElementById("homeSaleSummary");
    const saleNetProceedsEl = document.getElementById("saleNetProceeds");
    const saleNetProceedsSubEl = document.getElementById("saleNetProceedsSub");
    const saleCashToCloseEl = document.getElementById("saleCashToClose");
    const saleCashToCloseSubEl = document.getElementById("saleCashToCloseSub");
    const saleCashOutcomeLabelEl = document.getElementById("saleCashOutcomeLabel");
    const saleCashOutcomeEl = document.getElementById("saleCashOutcome");
    const saleCashOutcomeSubEl = document.getElementById("saleCashOutcomeSub");
    const saleMoveContextEl = document.getElementById("saleMoveContext");
    const calculatorPage = document.getElementById("calculatorPage");
    const guidePage = document.getElementById("guidePage");
    const calculatorNavButton = document.getElementById("calculatorNavButton");
    const guideNavButton = document.getElementById("guideNavButton");
    const resetButton = document.getElementById("resetButton");
    const summaryCard = document.getElementById("summaryCard");
    const summaryEmptyState = document.getElementById("summaryEmptyState");
    const heroLabel = document.getElementById("heroLabel");
    const heroValue = document.getElementById("heroValue");
    const downPaymentHeader = document.getElementById("downPaymentHeader");
    const totalCostEl = document.getElementById("totalCost");
    const principalEl = document.getElementById("principal");
    const interestEl = document.getElementById("interest");
    const monthlyBreakdownContext = document.getElementById("monthlyBreakdownContext");
    const monthlyBreakdownBar = document.getElementById("monthlyBreakdownBar");
    const monthlyBreakdownLegend = document.getElementById("monthlyBreakdownLegend");
    const loanSplitBar = document.getElementById("loanSplitBar");
    const loanSplitCaption = document.getElementById("loanSplitCaption");
    const amortizationSubtitle = document.getElementById("amortizationSubtitle");
    const pmiDropoffBanner = document.getElementById("pmiDropoffBanner");
    const pmiDropoffText = document.getElementById("pmiDropoffText");
    const accelLegendItem = document.getElementById("accelLegendItem");
    const readoutYearVal = document.getElementById("readoutYearVal");
    const readoutBalanceVal = document.getElementById("readoutBalanceVal");
    const readoutEquityVal = document.getElementById("readoutEquityVal");
    const readoutInterestVal = document.getElementById("readoutInterestVal");
    const readoutAccelCell = document.getElementById("readoutAccelCell");
    const readoutAccelVal = document.getElementById("readoutAccelVal");
    const amortizationChart = document.getElementById("amortizationChart");
    const amortChartDesc = document.getElementById("amortChartDesc");
    const amortGridLayer = document.getElementById("amortGridLayer");
    const amortBaseSeriesLayer = document.getElementById("amortBaseSeriesLayer");
    const amortAccelSeriesLayer = document.getElementById("amortAccelSeriesLayer");
    const amortCursorLayer = document.getElementById("amortCursorLayer");
    const extraPaymentForm = document.getElementById("extraPaymentForm");
    const extraMonthlyLabel = document.getElementById("extraMonthlyLabel");
    const extraMonthlyControl = document.getElementById("extraMonthlyControl");
    const extraMonthlyPrincipalInput = document.getElementById("extraMonthlyPrincipal");
    const extraMonthlyUnit = document.getElementById("extraMonthlyUnit");
    const applyExtraButton = document.getElementById("applyExtraButton");
    const clearExtraButton = document.getElementById("clearExtraButton");
    const extraStatusNote = document.getElementById("extraStatusNote");
    const extraPaymentError = document.getElementById("extraPaymentError");
    const extraPaymentErrorText = document.getElementById("extraPaymentErrorText");
    const extraSavingsSummary = document.getElementById("extraSavingsSummary");
    const extraInterestSaved = document.getElementById("extraInterestSaved");
    const extraTotalInterestNote = document.getElementById("extraTotalInterestNote");
    const extraTimeSaved = document.getElementById("extraTimeSaved");
    const extraPayoffNote = document.getElementById("extraPayoffNote");
    const extraMonthlyOutflow = document.getElementById("extraMonthlyOutflow");
    const extraOutflowNote = document.getElementById("extraOutflowNote");
    const amortStatusAnnouncer = document.getElementById("amortStatusAnnouncer");
    const scheduleDetails = document.getElementById("scheduleDetails");
    const scheduleMeta = document.getElementById("scheduleMeta");
    const scheduleGranularitySwitch = document.getElementById("scheduleGranularitySwitch");
    const scheduleGranularityRadios = Array.from(
      scheduleGranularitySwitch.querySelectorAll('[role="radio"]')
    );
    const scheduleSeriesSwitch = document.getElementById("scheduleSeriesSwitch");
    const scheduleSeriesRadios = Array.from(
      scheduleSeriesSwitch.querySelectorAll('[role="radio"]')
    );
    const scheduleCaption = document.getElementById("scheduleCaption");
    const schedulePeriodHeader = document.getElementById("schedulePeriodHeader");
    const scheduleTableBody = document.getElementById("scheduleTableBody");
    const modeSwitch = document.getElementById("modeSwitch");
    const modeTabs = Array.from(modeSwitch.querySelectorAll('[role="tab"]'));
    const monthlyPaymentInput = document.getElementById("monthlyPayment");
    const homePriceInput = document.getElementById("homePrice");
    const loanTypeSwitch = document.getElementById("loanTypeSwitch");
    const loanTypeRadios = Array.from(loanTypeSwitch.querySelectorAll('[role="radio"]'));
    const loanTermSwitch = document.getElementById("loanTermSwitch");
    const loanTermRadios = Array.from(loanTermSwitch.querySelectorAll('[role="radio"]'));
    const downPaymentInput = document.getElementById("downPayment");
    const downPaymentUnitSwitch = document.getElementById("downPaymentUnitSwitch");
    const downPaymentUnitRadios = Array.from(
      downPaymentUnitSwitch.querySelectorAll('[role="radio"]')
    );
    const loanTermSelect = document.getElementById("loanTerm");
    const pmiLabel = document.getElementById("pmiLabel");
    const pmiControl = document.getElementById("pmiControl");
    const pmiInput = document.getElementById("pmi");
    const pmiUnit = document.getElementById("pmiUnit");
    const affordabilityRow = [
      document.getElementById("monthlyPaymentField"),
      document.getElementById("monthlyPaymentLabel"),
      monthlyPaymentInput,
      document.getElementById("monthlyPaymentUnit"),
    ];
    const paymentRow = [
      document.getElementById("homePriceField"),
      document.getElementById("homePriceLabel"),
      homePriceInput,
      document.getElementById("homePriceUnit"),
    ];

    const formTextInputs = Array.from(form.querySelectorAll('input[type="text"]'));
    const numericInputs = [...formTextInputs, extraMonthlyPrincipalInput];
    const validPartialNumber = /^\d*(\.\d*)?$/;
    const SVG_NS = "http://www.w3.org/2000/svg";
    const CHART_BOX = { width: 640, height: 230, left: 62, right: 18, top: 16, bottom: 32 };
    const INITIAL_PAYLOAD = {
      mode: "affordability",
      monthly_payment: "",
      down_payment: "",
      down_payment_unit: "dollars",
      interest_rate: "",
      loan_term: DEFAULT_LOAN_TERM,
      property_tax: "",
      house_insurance: "",
      hoa_monthly: "",
      pmi: "",
      loan_type: "conventional",
    };

    function readCssVar(name, fallback) {
      const value = getComputedStyle(document.documentElement)
        .getPropertyValue(name)
        .trim();
      return value || fallback;
    }

    const THEME = {
      vizPi: readCssVar("--viz-pi", "#1E3A5F"),
      vizTax: readCssVar("--viz-tax", "#2A7B9B"),
      vizInsurance: readCssVar("--viz-insurance", "#6E55B8"),
      vizHoa: readCssVar("--viz-hoa", "#BD7210"),
      vizPmi: readCssVar("--viz-pmi", "#B83B5E"),
      vizBalance: readCssVar("--viz-balance", "#111827"),
      vizPrincipal: readCssVar("--viz-principal", "#0F6B63"),
      vizInterest: readCssVar("--viz-interest", "#B84F11"),
      vizAccelerated: readCssVar("--viz-accelerated", "#2459C7"),
      vizMilestone: readCssVar("--viz-milestone", "#9A5B0A"),
      vizGrid: readCssVar("--viz-grid", "#ECEFF4"),
      vizAxis: readCssVar("--viz-axis", "#98A2B3"),
      vizCursor: readCssVar("--viz-cursor", "#647084"),
      textMuted: readCssVar("--text-muted", "#5C6675"),
      surface: readCssVar("--surface", "#FFFFFF"),
    };

    const BREAKDOWN_PARTS = [
      ["principal_and_interest", "P&I", THEME.vizPi],
      ["property_tax", "Tax", THEME.vizTax],
      ["house_insurance", "Insurance", THEME.vizInsurance],
      ["hoa", "HOA", THEME.vizHoa],
      ["pmi", "PMI", THEME.vizPmi],
    ];

    const breakdownSegments = new Map();
    for (const [key, , color] of BREAKDOWN_PARTS) {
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
      loanSplitSegments.principal.style.background = THEME.vizPrincipal;
    }
    if (loanSplitSegments.interest) {
      loanSplitSegments.interest.style.background = THEME.vizInterest;
    }

    let activeMode = "affordability";
    let activeDownPaymentUnit = "dollars";
    let activeLoanType = "conventional";
    let activeLoanTerm = DEFAULT_LOAN_TERM;
    let isSellingHome = false;
    let useSaleProceeds = true;
    const downPaymentDrafts = { dollars: "", percent: "" };
    const homeSaleDrafts = {
      salePrice: "",
      mortgagePayoff: "",
      currentMonthlyPayment: "",
      sellingCostPercent: "",
      buyerClosingCostPercent: "",
      cashReserve: "",
      additionalCash: "",
    };
    let conventionalPmiDraft = "";
    let pmiNoticeDismissed = false;
    let isShowingInitialDefault = true;
    let lastAnnouncedPmi = "";
    let lastCalculatedPayload = null;
    let latestState = null;
    let calcRequestSeq = 0;
    let activeScheduleGranularity = "yearly";
    let activeScheduleSeries = "baseline";
    let activeChartYear = null;
    let activeChartLayout = null;

    function formatCurrency(value) {
      return "$" + Number(value).toLocaleString("en-US");
    }

    function formatSignedCurrency(value, { alwaysSign = false } = {}) {
      const num = Number(value);
      if (num < 0) {
        return `-${formatCurrency(Math.abs(num))}`;
      }
      if (alwaysSign && num > 0) {
        return `+${formatCurrency(num)}`;
      }
      return formatCurrency(num);
    }

    function formatCompactCurrency(value) {
      const num = Number(value);
      if (num === 0) {
        return "$0";
      }
      const sign = num < 0 ? "-" : "";
      const absNum = Math.abs(num);
      const scales = [
        [1e12, "T"],
        [1e9, "B"],
        [1e6, "M"],
        [1e3, "k"],
      ];
      for (const [threshold, suffix] of scales) {
        if (absNum >= threshold) {
          const scaled = (absNum / threshold).toFixed(1).replace(/\.0$/, "");
          return `${sign}$${scaled}${suffix}`;
        }
      }
      return `${sign}$${Math.round(absNum).toLocaleString("en-US")}`;
    }

    function sanitizeNumericDraft(raw) {
      return String(raw).replace(/[$,\s]/g, "");
    }

    function formatDuration(totalMonths) {
      const months = Math.max(0, Math.round(Number(totalMonths)));
      if (months === 0) {
        return "0 mos";
      }
      const yrs = Math.floor(months / 12);
      const rem = months % 12;
      const parts = [];
      if (yrs > 0) {
        parts.push(yrs === 1 ? "1 yr" : `${yrs} yrs`);
      }
      if (rem > 0) {
        parts.push(rem === 1 ? "1 mo" : `${rem} mos`);
      }
      return parts.join(" ");
    }

    function formatMilestoneMonth(month) {
      return `${formatDuration(month)} (Mo ${month})`;
    }

    function formatHeroValue(mode, amount) {
      return mode === "payment"
        ? formatCurrency(amount) + "/mo"
        : formatCurrency(amount);
    }

    function triggerCalmSettle(el) {
      el.classList.remove("value-updated");
      void el.offsetWidth;
      el.classList.add("value-updated");
      el.addEventListener("animationend", () => el.classList.remove("value-updated"), {
        once: true,
      });
    }

    function setMetricText(el, nextText, animate) {
      if (el.textContent === nextText) {
        return;
      }
      el.textContent = nextText;
      if (animate) {
        triggerCalmSettle(el);
      }
    }

    function setSlotLayerVisible(el, visible) {
      el.classList.toggle("is-hidden-slot", !visible);
      if (visible) {
        el.removeAttribute("aria-hidden");
        el.inert = false;
      } else {
        el.setAttribute("aria-hidden", "true");
        el.inert = true;
      }
    }

    function setStatusSlot(normalEl, alertEl, alertTextEl, errorMessage) {
      if (!errorMessage) {
        alertTextEl.textContent = "";
        alertEl.classList.add("is-hidden-slot");
        setSlotLayerVisible(normalEl, true);
        return;
      }
      if (normalEl.contains(document.activeElement)) {
        const fallbackFocus =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        fallbackFocus.focus();
      }
      setSlotLayerVisible(normalEl, false);
      alertTextEl.textContent = errorMessage;
      alertEl.classList.remove("is-hidden-slot");
    }

    function setFormStatus(message, canJump) {
      formStatusText.textContent = message;
      jumpToSummaryBtn.disabled = !canJump;
    }

    function showError(message) {
      setStatusSlot(formStatusNormal, errorBanner, errorBannerText, message);
    }

    function showExtraError(message) {
      setStatusSlot(extraStatusNote, extraPaymentError, extraPaymentErrorText, message);
    }

    function buildSummaryStatusText(state, { isInitial, dismissed }) {
      if (isInitial) {
        return "Showing default assumptions. Edit any field and select Calculate to update.";
      }
      if (dismissed) {
        return "PMI notice dismissed for this estimate.";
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
        return "VA loan active. Private Mortgage Insurance does not apply.";
      }
      if (state.monthly_breakdown && Number(state.monthly_breakdown.pmi || 0) > 0) {
        return "Estimated PMI is included in the monthly breakdown. See drop-off milestones below.";
      }
      if (state.down_payment_percent !== null && Number(state.down_payment_percent) >= 20) {
        return "Down payment is 20% or more. Conventional PMI is typically not required.";
      }
      return "Estimate updated for your current loan assumptions.";
    }

    function setSummaryFooter({
      showNotice = false,
      warningMessage = "",
      saleAlert = null,
      fallbackText = "",
      announce = false,
    }) {
      const preservedWarning = warningMessage || DEFAULT_PMI_WARNING;
      if (pmiNoticeMessage.textContent !== preservedWarning) {
        pmiNoticeMessage.textContent = preservedWarning;
      }

      const showSaleAlert = Boolean(saleAlert);
      const showPmi = !showSaleAlert && Boolean(showNotice);

      if (!showPmi && pmiNotice.contains(document.activeElement)) {
        const fallbackFocus =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        fallbackFocus.focus();
      }
      if (!showSaleAlert && saleNotice.contains(document.activeElement)) {
        const fallbackFocus =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        fallbackFocus.focus();
      }

      if (showSaleAlert) {
        const wasHidden = saleNotice.classList.contains("is-hidden-slot");
        saleNotice.classList.toggle("callout-danger", saleAlert.severity === "danger");
        saleNotice.classList.toggle("callout-warn", saleAlert.severity !== "danger");
        saleNoticeTitle.textContent = saleAlert.title;
        saleNoticeMessage.textContent = saleAlert.message;
        saleNoticeUseProceedsBtn.classList.toggle("hidden", !saleAlert.canUseProceeds);
        saleNoticeUseVaBtn.classList.toggle("hidden", !saleAlert.canUseVa);
        saleNoticeActions.classList.toggle(
          "hidden",
          !saleAlert.canUseProceeds && !saleAlert.canUseVa
        );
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

      if (showPmi) {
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
      pmiNoticeAnnouncer.textContent = "";
      lastAnnouncedPmi = "";
      summaryEmptyState.textContent = fallbackText;
      setSlotLayerVisible(summaryEmptyState, true);
    }

    function buildSaleAlert(state) {
      const hs = state.home_sale;
      if (!hs) {
        return null;
      }
      const pmiSuffix = state.pmi_warning
        ? " Conventional PMI also typically applies below 20% down."
        : "";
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
        };
      }

      if (hs.cash_shortfall > 0) {
        return {
          severity: "warn",
          title: "Cash Shortfall:",
          message: `You need ${formatCurrency(hs.cash_shortfall)} more in cash to cover down payment and closing costs.${limitNote}${pmiSuffix}`,
          canUseProceeds,
          canUseVa,
        };
      }

      if (hs.reserve_shortfall > 0) {
        return {
          severity: "warn",
          title: "Reserve Shortfall:",
          message: `${formatCurrency(hs.cash_left_after_closing)} remains after closing, ${formatCurrency(hs.reserve_shortfall)} below your ${formatCurrency(hs.cash_reserve_target)} reserve goal.${limitNote}${pmiSuffix}`,
          canUseProceeds,
          canUseVa,
        };
      }

      return null;
    }

    function renderHomeSaleSummary(state, animate) {
      const hs = state.home_sale;
      const showHandoff = state.mode === "affordability" && Number(state.home_price) > 0;
      if (showHandoff) {
        handoffPriceBtn.textContent = `Test ${formatCurrency(state.home_price)} in Monthly Payment \u2192`;
        handoffPriceBtn.classList.remove("hidden");
      } else {
        handoffPriceBtn.classList.add("hidden");
      }

      if (!hs) {
        paymentDeltaBadge.classList.add("hidden");
        homeSaleSummary.classList.add("hidden");
        heroSubRow.classList.toggle("hidden", !showHandoff);
        return;
      }

      const showDelta = hs.monthly_payment_delta !== null && hs.current_monthly_payment !== null;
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

      setMetricText(saleCashToCloseEl, formatCurrency(hs.total_cash_to_close), animate);
      saleCashToCloseSubEl.textContent =
        `${formatCompactCurrency(hs.down_payment_applied)} down + ${formatCompactCurrency(hs.buyer_closing_costs)} (${hs.buyer_closing_cost_percent}%)`;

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
      if (state.home_price > 0 && hs.current_equity_percent !== null && hs.down_payment_percent !== null) {
        contextItems.push(
          `Equity: ${formatCompactCurrency(hs.gross_equity)} (${hs.current_equity_percent}%) \u2192 ${formatCompactCurrency(hs.down_payment_applied)} (${hs.down_payment_percent}%)`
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

    function createSvgEl(tag, attrs) {
      const el = document.createElementNS(SVG_NS, tag);
      for (const [key, value] of Object.entries(attrs)) {
        el.setAttribute(key, String(value));
      }
      return el;
    }

    function computeNiceMax(rawMax) {
      if (rawMax <= 0) {
        return 100;
      }
      const rawStep = rawMax / 4;
      const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
      const normalized = rawStep / magnitude;
      let niceNorm = 10;
      if (normalized <= 1) {
        niceNorm = 1;
      } else if (normalized <= 1.25) {
        niceNorm = 1.25;
      } else if (normalized <= 1.5) {
        niceNorm = 1.5;
      } else if (normalized <= 2) {
        niceNorm = 2;
      } else if (normalized <= 2.5) {
        niceNorm = 2.5;
      } else if (normalized <= 5) {
        niceNorm = 5;
      }
      return niceNorm * magnitude * 4;
    }

    function setLegendPlaceholder(text) {
      monthlyBreakdownLegend.replaceChildren();
      const item = document.createElement("li");
      item.className = "legend-placeholder";
      item.textContent = text;
      monthlyBreakdownLegend.appendChild(item);
    }

    function renderMonthlyBreakdown(state) {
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
      for (const [key, label, color] of BREAKDOWN_PARTS) {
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

    function buildChartSeries(state) {
      const amort = state.amortization;
      const accel = amort.accelerated;
      const points = [
        {
          year: 0,
          balance: Number(state.total_principal),
          cumPrincipal: 0,
          cumInterest: 0,
          equity: Number(state.down_payment_amount),
          equityPct:
            state.home_price > 0
              ? Number(((state.down_payment_amount / state.home_price) * 100).toFixed(1))
              : 0,
          accelBalance: accel ? Number(state.total_principal) : null,
        },
      ];
      amort.yearly.forEach((row, idx) => {
        points.push({
          year: row.period,
          balance: row.ending_balance,
          cumPrincipal: row.cumulative_principal,
          cumInterest: row.cumulative_interest,
          equity: row.equity,
          equityPct: row.equity_percent,
          accelBalance: accel ? accel.yearly_balances[idx] : null,
        });
      });
      return points;
    }

    function computeBaseChartKey(state) {
      const amort = state.amortization;
      const pmiMonth =
        amort.pmi_dropoff && amort.pmi_dropoff.request_80_month
          ? amort.pmi_dropoff.request_80_month
          : 0;
      return [
        state.total_principal,
        state.total_interest,
        state.down_payment_amount,
        state.home_price,
        amort.loan_term_years,
        pmiMonth,
      ].join("|");
    }

    function buildPathD(points, xForYear, yForValue, getter) {
      return points
        .map(
          (pt, idx) =>
            `${idx === 0 ? "M" : "L"} ${xForYear(pt.year).toFixed(1)} ${yForValue(getter(pt)).toFixed(1)}`
        )
        .join(" ");
    }

    function updateChartCursor(yearIndex) {
      if (!activeChartLayout) {
        return;
      }
      const { points, xForYear, yForValue } = activeChartLayout;
      const clamped = Math.max(0, Math.min(points.length - 1, yearIndex));
      activeChartYear = clamped;
      const pt = points[clamped];
      const x = xForYear(pt.year);

      amortCursorLayer.replaceChildren();
      amortCursorLayer.appendChild(
        createSvgEl("line", {
          x1: x.toFixed(1),
          x2: x.toFixed(1),
          y1: CHART_BOX.top,
          y2: CHART_BOX.height - CHART_BOX.bottom,
          stroke: THEME.vizCursor,
          "stroke-width": 1,
          "stroke-dasharray": "3 3",
        })
      );
      const markers = [
        [pt.balance, THEME.vizBalance],
        [pt.cumPrincipal, THEME.vizPrincipal],
        [pt.cumInterest, THEME.vizInterest],
      ];
      if (pt.accelBalance !== null) {
        markers.push([pt.accelBalance, THEME.vizAccelerated]);
      }
      for (const [val, color] of markers) {
        amortCursorLayer.appendChild(
          createSvgEl("circle", {
            cx: x.toFixed(1),
            cy: yForValue(val).toFixed(1),
            r: 4,
            fill: color,
            stroke: THEME.surface,
            "stroke-width": 1.5,
          })
        );
      }

      readoutYearVal.textContent = `${pt.year} of ${points.length - 1}`;
      readoutBalanceVal.textContent = formatCurrency(pt.balance);
      readoutEquityVal.textContent = `${formatCurrency(pt.equity)} (${pt.equityPct}%)`;
      readoutInterestVal.textContent = formatCurrency(pt.cumInterest);
      if (pt.accelBalance !== null) {
        readoutAccelVal.textContent = formatCurrency(pt.accelBalance);
        readoutAccelCell.classList.remove("is-inactive");
      } else {
        readoutAccelVal.textContent = "\u2014";
        readoutAccelCell.classList.add("is-inactive");
      }
    }

    function renderAmortizationChart(state, { extraOnly = false, animate = false } = {}) {
      const amort = state.amortization;
      const accel = amort.accelerated;
      const points = buildChartSeries(state);
      const totalYears = amort.loan_term_years;
      const baseKey = computeBaseChartKey(state);

      let desc =
        `Amortization over ${totalYears} years starting from ${formatCurrency(state.total_principal)} principal and reaching ${formatCurrency(state.total_interest)} total interest.`;
      if (accel) {
        desc += ` Adding ${formatCurrency(accel.extra_monthly_principal)} per month saves ${formatCurrency(accel.interest_saved)} in interest and ${formatDuration(accel.months_saved)}.`;
      }
      amortChartDesc.textContent = desc;
      amortizationChart.tabIndex = 0;
      amortizationChart.classList.remove("is-static");

      if (extraOnly && activeChartLayout && activeChartLayout.baseKey === baseKey) {
        activeChartLayout.points = points;
        if (accel) {
          amortAccelSeriesLayer.replaceChildren(
            createSvgEl("path", {
              d: buildPathD(
                points,
                activeChartLayout.xForYear,
                activeChartLayout.yForValue,
                (pt) => pt.accelBalance
              ),
              fill: "none",
              stroke: THEME.vizAccelerated,
              "stroke-width": 2.25,
              "stroke-linecap": "round",
              "stroke-linejoin": "round",
              "stroke-dasharray": "6 4",
            })
          );
          amortAccelSeriesLayer.classList.add("is-visible");
        } else {
          amortAccelSeriesLayer.classList.remove("is-visible");
        }
        updateChartCursor(activeChartYear !== null ? activeChartYear : Math.min(5, totalYears));
        return;
      }

      const plotW = CHART_BOX.width - CHART_BOX.left - CHART_BOX.right;
      const plotH = CHART_BOX.height - CHART_BOX.top - CHART_BOX.bottom;
      const rawMax = Math.max(
        Number(state.total_principal || 0),
        Number(state.total_interest || 0),
        1
      );
      const maxY = computeNiceMax(rawMax);
      const xForYear = (yr) =>
        CHART_BOX.left + (totalYears > 0 ? (yr / totalYears) * plotW : 0);
      const yForValue = (val) =>
        CHART_BOX.top + plotH - (maxY > 0 ? (val / maxY) * plotH : 0);

      amortGridLayer.replaceChildren();
      for (let i = 0; i <= 4; i += 1) {
        const tickVal = (maxY / 4) * i;
        const y = yForValue(tickVal);
        amortGridLayer.appendChild(
          createSvgEl("line", {
            x1: CHART_BOX.left,
            x2: CHART_BOX.width - CHART_BOX.right,
            y1: y.toFixed(1),
            y2: y.toFixed(1),
            stroke: i === 0 ? THEME.vizAxis : THEME.vizGrid,
            "stroke-width": 1,
          })
        );
        const label = createSvgEl("text", {
          x: CHART_BOX.left - 8,
          y: (y + 4).toFixed(1),
          "text-anchor": "end",
          "font-size": 11,
          "font-weight": 500,
          fill: THEME.textMuted,
        });
        label.textContent = formatCompactCurrency(tickVal);
        amortGridLayer.appendChild(label);
      }

      const xStep = totalYears <= 15 ? 3 : 5;
      const xTicks = [];
      for (let yr = 0; yr <= totalYears; yr += xStep) {
        xTicks.push(yr);
      }
      if (xTicks[xTicks.length - 1] !== totalYears) {
        xTicks.push(totalYears);
      }
      for (const yr of xTicks) {
        const x = xForYear(yr);
        const label = createSvgEl("text", {
          x: x.toFixed(1),
          y: CHART_BOX.height - 10,
          "text-anchor": yr === 0 ? "start" : yr === totalYears ? "end" : "middle",
          "font-size": 11,
          "font-weight": 500,
          fill: THEME.textMuted,
        });
        label.textContent = `Yr ${yr}`;
        amortGridLayer.appendChild(label);
      }

      const pmiDropoff = amort.pmi_dropoff;
      if (pmiDropoff && pmiDropoff.request_80_month > 0) {
        const markerYear = pmiDropoff.request_80_month / 12;
        if (markerYear > 0 && markerYear <= totalYears) {
          const mx = xForYear(markerYear);
          amortGridLayer.appendChild(
            createSvgEl("line", {
              x1: mx.toFixed(1),
              x2: mx.toFixed(1),
              y1: CHART_BOX.top,
              y2: CHART_BOX.height - CHART_BOX.bottom,
              stroke: THEME.vizMilestone,
              "stroke-width": 1.25,
              "stroke-dasharray": "4 3",
              opacity: "0.85",
            })
          );
          const tag = createSvgEl("text", {
            x: Math.min(CHART_BOX.width - CHART_BOX.right - 2, mx + 4).toFixed(1),
            y: CHART_BOX.top + 11,
            "text-anchor": mx > CHART_BOX.width - 90 ? "end" : "start",
            "font-size": 10,
            "font-weight": 600,
            fill: THEME.vizMilestone,
          });
          tag.textContent = "80% LTV";
          amortGridLayer.appendChild(tag);
        }
      }

      amortBaseSeriesLayer.replaceChildren();
      const seriesDefs = [
        [buildPathD(points, xForYear, yForValue, (pt) => pt.cumInterest), THEME.vizInterest, 2],
        [buildPathD(points, xForYear, yForValue, (pt) => pt.cumPrincipal), THEME.vizPrincipal, 2],
        [buildPathD(points, xForYear, yForValue, (pt) => pt.balance), THEME.vizBalance, 2.25],
      ];
      for (const [d, stroke, width] of seriesDefs) {
        amortBaseSeriesLayer.appendChild(
          createSvgEl("path", {
            d,
            fill: "none",
            stroke,
            "stroke-width": width,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
          })
        );
      }
      if (animate) {
        triggerCalmSettle(amortBaseSeriesLayer);
      }

      if (accel) {
        amortAccelSeriesLayer.replaceChildren(
          createSvgEl("path", {
            d: buildPathD(points, xForYear, yForValue, (pt) => pt.accelBalance),
            fill: "none",
            stroke: THEME.vizAccelerated,
            "stroke-width": 2.25,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            "stroke-dasharray": "6 4",
          })
        );
        amortAccelSeriesLayer.classList.add("is-visible");
      } else {
        amortAccelSeriesLayer.replaceChildren();
        amortAccelSeriesLayer.classList.remove("is-visible");
      }

      activeChartLayout = { points, xForYear, yForValue, totalYears, baseKey };
      const defaultYear = Math.min(5, totalYears);
      updateChartCursor(
        activeChartYear !== null && activeChartYear <= totalYears
          ? activeChartYear
          : defaultYear
      );
    }

    function renderEmptyChartGrid(message) {
      const plotH = CHART_BOX.height - CHART_BOX.top - CHART_BOX.bottom;
      amortGridLayer.replaceChildren();
      amortBaseSeriesLayer.replaceChildren();
      amortAccelSeriesLayer.replaceChildren();
      amortAccelSeriesLayer.classList.remove("is-visible");
      amortCursorLayer.replaceChildren();

      for (let i = 0; i <= 4; i += 1) {
        const y = CHART_BOX.top + plotH - (i / 4) * plotH;
        amortGridLayer.appendChild(
          createSvgEl("line", {
            x1: CHART_BOX.left,
            x2: CHART_BOX.width - CHART_BOX.right,
            y1: y.toFixed(1),
            y2: y.toFixed(1),
            stroke: i === 0 ? THEME.vizAxis : THEME.vizGrid,
            "stroke-width": 1,
          })
        );
      }
      const label = createSvgEl("text", {
        x: ((CHART_BOX.left + CHART_BOX.width - CHART_BOX.right) / 2).toFixed(1),
        y: (CHART_BOX.top + plotH / 2 + 4).toFixed(1),
        "text-anchor": "middle",
        "font-size": 12,
        "font-weight": 500,
        fill: THEME.textMuted,
      });
      label.textContent = message;
      amortGridLayer.appendChild(label);
      amortChartDesc.textContent = message;
      amortizationChart.tabIndex = -1;
      amortizationChart.classList.add("is-static");
    }

    function renderPmiDropoff(amort, { animate = false } = {}) {
      const basePmi = amort.pmi_dropoff;
      if (!basePmi) {
        pmiDropoffBanner.classList.add("is-neutral");
        pmiDropoffText.textContent = "PMI Drop-Off: No conventional PMI active on this loan.";
        return;
      }
      pmiDropoffBanner.classList.remove("is-neutral");
      if (basePmi.request_80_month === 0) {
        const text =
          `PMI Drop-Off: Initial LTV is ${basePmi.initial_ltv_percent}% (already at or below 80% LTV; conventional PMI is typically not required).`;
        setMetricText(pmiDropoffText, text, animate);
        return;
      }
      const segments = [
        `PMI Drop-Off: 80% LTV in ${formatMilestoneMonth(basePmi.request_80_month)}`,
      ];
      if (basePmi.auto_78_month) {
        segments[0] += ` (78% auto in ${formatMilestoneMonth(basePmi.auto_78_month)})`;
      }
      segments.push(`Est. PMI: ${formatCurrency(basePmi.estimated_total_pmi)}`);
      segments.push(`After PMI: ${formatCurrency(basePmi.post_pmi_monthly_payment)}/mo`);

      const accelPmi = amort.accelerated ? amort.accelerated.pmi_dropoff : null;
      if (
        accelPmi &&
        accelPmi.request_80_month !== null &&
        basePmi.request_80_month !== null &&
        accelPmi.request_80_month < basePmi.request_80_month
      ) {
        const pmiMonthsSaved = basePmi.request_80_month - accelPmi.request_80_month;
        const pmiDollarsSaved = Math.max(
          0,
          basePmi.estimated_total_pmi - accelPmi.estimated_total_pmi
        );
        segments.push(
          `With extra: ${formatDuration(pmiMonthsSaved)} sooner (${formatCurrency(pmiDollarsSaved)} less PMI)`
        );
      }
      setMetricText(pmiDropoffText, segments.join(" \u00b7 "), animate);
    }

    function setExtraControlsEnabled(enabled, hasAccel, placeholderText) {
      extraMonthlyPrincipalInput.disabled = !enabled;
      extraMonthlyPrincipalInput.placeholder = placeholderText;
      applyExtraButton.disabled = !enabled;
      clearExtraButton.disabled = !(enabled && hasAccel);
      extraMonthlyControl.classList.toggle("field-control-disabled", !enabled);
      extraMonthlyLabel.classList.toggle("field-disabled", !enabled);
      extraMonthlyUnit.classList.toggle("field-disabled", !enabled);
    }

    function applyScheduleToggleUi({ hasAmort, hasAccel }) {
      if (!hasAccel) {
        activeScheduleSeries = "baseline";
      }
      scheduleGranularityRadios.forEach((radio) => {
        radio.disabled = !hasAmort;
        const selected = radio.dataset.granularity === activeScheduleGranularity;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = hasAmort && selected ? 0 : -1;
      });
      scheduleSeriesRadios.forEach((radio) => {
        const isAccelOption = radio.dataset.series === "accelerated";
        radio.disabled = !hasAmort || (isAccelOption && !hasAccel);
        const selected = radio.dataset.series === activeScheduleSeries;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = !radio.disabled && selected ? 0 : -1;
      });
    }

    function renderScheduleTable(amort) {
      const hasAccel = Boolean(amort.accelerated);
      const useAccel = hasAccel && activeScheduleSeries === "accelerated";
      const source = useAccel ? amort.accelerated : amort;
      const isMonthly = activeScheduleGranularity === "monthly";
      const rows = isMonthly ? source.monthly : source.yearly;
      const seriesLabel = useAccel ? "accelerated " : "";

      scheduleMeta.textContent =
        `${source.yearly.length} yearly \u00b7 ${source.monthly.length} monthly rows`;
      schedulePeriodHeader.textContent = isMonthly ? "Month" : "Year";
      scheduleCaption.textContent =
        `${isMonthly ? "Monthly" : "Yearly"} ${seriesLabel}amortization schedule`;

      const fragment = document.createDocumentFragment();
      for (const row of rows) {
        const tr = document.createElement("tr");
        const cells = [
          String(row.period),
          formatCurrency(row.principal),
          formatCurrency(row.interest),
          formatCurrency(row.ending_balance),
          `${formatCurrency(row.equity)} (${row.equity_percent}%)`,
        ];
        for (const text of cells) {
          const td = document.createElement("td");
          td.textContent = text;
          tr.appendChild(td);
        }
        fragment.appendChild(tr);
      }
      scheduleTableBody.replaceChildren(fragment);
    }

    function renderInactiveAmortization({
      subtitle,
      chartMessage,
      pmiMessage,
      scheduleMessage,
      extraPlaceholder,
      outflowText,
    }) {
      activeChartLayout = null;
      activeChartYear = null;
      amortizationSubtitle.textContent = subtitle;
      accelLegendItem.classList.add("is-inactive");
      readoutYearVal.textContent = "\u2014";
      readoutBalanceVal.textContent = "\u2014";
      readoutEquityVal.textContent = "\u2014";
      readoutInterestVal.textContent = "\u2014";
      readoutAccelVal.textContent = "\u2014";
      readoutAccelCell.classList.add("is-inactive");
      renderEmptyChartGrid(chartMessage);
      setExtraControlsEnabled(false, false, extraPlaceholder);
      extraSavingsSummary.classList.add("is-idle");
      extraInterestSaved.textContent = "$0";
      extraTotalInterestNote.textContent = "No financed interest";
      extraTimeSaved.textContent = "0 mos";
      extraPayoffNote.textContent = "No active loan term";
      extraMonthlyOutflow.textContent = outflowText;
      extraOutflowNote.textContent = "Base monthly housing cost";
      showExtraError("");
      pmiDropoffBanner.classList.add("is-neutral");
      pmiDropoffText.textContent = pmiMessage;
      applyScheduleToggleUi({ hasAmort: false, hasAccel: false });
      scheduleMeta.textContent = "No schedule rows";
      schedulePeriodHeader.textContent =
        activeScheduleGranularity === "monthly" ? "Month" : "Year";
      scheduleCaption.textContent = "Amortization schedule unavailable";
      const emptyRow = document.createElement("tr");
      emptyRow.className = "schedule-empty-row";
      const emptyCell = document.createElement("td");
      emptyCell.colSpan = 5;
      emptyCell.textContent = scheduleMessage;
      emptyRow.appendChild(emptyCell);
      scheduleTableBody.replaceChildren(emptyRow);
      scheduleDetails.open = false;
    }

    function renderAmortization(state, { extraOnly = false, animate = false } = {}) {
      const amort = state.amortization;
      if (!amort) {
        const isZeroHome = Number(state.home_price || 0) === 0;
        renderInactiveAmortization({
          subtitle: isZeroHome
            ? "No financed balance to amortize"
            : "No financed balance \u00b7 Paid in full at closing",
          chartMessage: "No mortgage balance to amortize",
          pmiMessage: "PMI Drop-Off: Not applicable (no financed loan).",
          scheduleMessage: "No loan balance to amortize for this estimate.",
          extraPlaceholder: "N/A",
          outflowText: `${formatCurrency(state.monthly_payment || 0)}/mo`,
        });
        return;
      }

      const subtitleParts = [`${amort.loan_term_years}-year loan`];
      if (amort.principal_exceeds_interest_month === 1) {
        subtitleParts.push("Majority principal from Month 1");
      } else if (amort.principal_exceeds_interest_month) {
        subtitleParts.push(
          `Principal exceeds interest at ${formatMilestoneMonth(amort.principal_exceeds_interest_month)}`
        );
      }
      amortizationSubtitle.textContent = subtitleParts.join(" \u00b7 ");

      renderPmiDropoff(amort, { animate });

      const accel = amort.accelerated;
      const hasAccel = Boolean(accel);
      accelLegendItem.classList.toggle("is-inactive", !hasAccel);
      setExtraControlsEnabled(true, hasAccel, "0");
      extraSavingsSummary.classList.toggle("is-idle", !hasAccel);
      if (accel) {
        setMetricText(extraInterestSaved, formatCurrency(accel.interest_saved), animate);
        extraTotalInterestNote.textContent =
          `New total interest: ${formatCurrency(accel.total_interest)}`;
        setMetricText(
          extraTimeSaved,
          accel.months_saved > 0 ? formatDuration(accel.months_saved) : "0 mos",
          animate
        );
        extraPayoffNote.textContent = `Payoff in ${formatDuration(accel.payoff_months)}`;
        setMetricText(
          extraMonthlyOutflow,
          `${formatCurrency(accel.total_monthly_outflow)}/mo`,
          animate
        );
        extraOutflowNote.textContent =
          `Base + ${formatCurrency(accel.extra_monthly_principal)} extra`;
      } else {
        setMetricText(extraInterestSaved, "$0", animate);
        extraTotalInterestNote.textContent =
          `Baseline total: ${formatCurrency(state.total_interest)}`;
        setMetricText(extraTimeSaved, "0 mos", animate);
        extraPayoffNote.textContent = `Payoff in ${formatDuration(amort.total_months)}`;
        setMetricText(
          extraMonthlyOutflow,
          `${formatCurrency(state.monthly_payment)}/mo`,
          animate
        );
        extraOutflowNote.textContent = "Base monthly payment";
      }

      renderAmortizationChart(state, { extraOnly, animate });
      applyScheduleToggleUi({ hasAmort: true, hasAccel });
      renderScheduleTable(amort);
    }

    function clearSummary({ statusMessage, summaryMessage, closeSchedule = false } = {}) {
      calcRequestSeq += 1;
      isShowingInitialDefault = false;
      summaryCard.classList.add("is-empty");
      heroLabel.textContent =
        activeMode === "payment"
          ? "Estimated Monthly Payment"
          : "Your Max House Price";
      heroValue.textContent = formatHeroValue(activeMode, 0);
      totalCostEl.textContent = "$0";
      principalEl.textContent = "$0";
      interestEl.textContent = "$0";
      downPaymentHeader.textContent = "Down Payment: \u2014";
      heroSubRow.classList.add("hidden");
      paymentDeltaBadge.classList.add("hidden");
      handoffPriceBtn.classList.add("hidden");
      homeSaleSummary.classList.add("hidden");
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
      lastCalculatedPayload = null;
      latestState = null;
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      activeScheduleGranularity = "yearly";
      activeScheduleSeries = "baseline";
      setSummaryFooter({
        showNotice: false,
        fallbackText:
          summaryMessage || "Enter your assumptions and select Calculate to update your estimate.",
        announce: false,
      });
      setFormStatus(
        statusMessage || "Select Calculate to update your estimate.",
        false
      );
      renderInactiveAmortization({
        subtitle: "Select Calculate to generate loan amortization",
        chartMessage: "Select Calculate to plot loan amortization",
        pmiMessage: "PMI Drop-Off: Select Calculate to view PMI milestones.",
        scheduleMessage: "Select Calculate to populate the amortization schedule.",
        extraPlaceholder: "0",
        outflowText: "$0/mo",
      });
      if (closeSchedule) {
        scheduleDetails.open = false;
      }
    }

    function applyModeUi(mode) {
      activeMode = mode === "payment" ? "payment" : "affordability";
      const isPayment = activeMode === "payment";
      modeTabs.forEach((tab) => {
        const selected = tab.dataset.mode === activeMode;
        tab.classList.toggle("active", selected);
        tab.setAttribute("aria-selected", selected ? "true" : "false");
        tab.tabIndex = selected ? 0 : -1;
        if (selected) {
          formFields.setAttribute("aria-labelledby", tab.id);
        }
      });
      affordabilityRow.forEach((el) => el.classList.toggle("hidden", isPayment));
      paymentRow.forEach((el) => el.classList.toggle("hidden", !isPayment));
      monthlyPaymentInput.disabled = isPayment;
      homePriceInput.disabled = !isPayment;
    }

    function switchMode(mode, shouldFocus) {
      if (mode !== "affordability" && mode !== "payment") {
        return;
      }
      if (mode === activeMode) {
        return;
      }
      applyModeUi(mode);
      showError("");
      pmiNoticeDismissed = false;
      clearSummary({
        statusMessage: "Switched mode. Select Calculate to update.",
        summaryMessage:
          mode === "payment"
            ? "Enter a home price and select Calculate to estimate your monthly payment."
            : "Enter a monthly budget and select Calculate to estimate your max home price.",
      });
      if (shouldFocus) {
        const targetTab = modeTabs.find((tab) => tab.dataset.mode === activeMode);
        if (targetTab) {
          targetTab.focus();
        }
      }
    }

    function applyDownPaymentSourceUi() {
      const proceedsOwned = isSellingHome && useSaleProceeds;
      useProceedsToggleWrap.classList.toggle("hidden", !isSellingHome);
      useSaleProceedsCheckbox.checked = useSaleProceeds;
      if (proceedsOwned) {
        if (!downPaymentInput.disabled) {
          downPaymentDrafts[activeDownPaymentUnit] = downPaymentInput.value;
        }
        downPaymentInput.value = "";
        downPaymentInput.dataset.lastValid = "";
        downPaymentInput.disabled = true;
        downPaymentInput.placeholder = "Auto from sale";
      } else {
        const wasDisabled = downPaymentInput.disabled;
        downPaymentInput.disabled = false;
        downPaymentInput.placeholder = DOWN_PAYMENT_PLACEHOLDERS[activeDownPaymentUnit];
        if (wasDisabled) {
          const restored = downPaymentDrafts[activeDownPaymentUnit] || "";
          downPaymentInput.value = restored;
          downPaymentInput.dataset.lastValid = restored;
        }
      }
      downPaymentUnitRadios.forEach((radio) => {
        radio.disabled = proceedsOwned;
      });
      downPaymentControl.classList.toggle("field-control-disabled", proceedsOwned);
      downPaymentLabel.classList.toggle("field-disabled", proceedsOwned);
    }

    function applySellingHomeUi(enabled) {
      isSellingHome = Boolean(enabled);
      sellingHomeSwitch.classList.toggle("active", isSellingHome);
      sellingHomeSwitch.setAttribute("aria-checked", isSellingHome ? "true" : "false");
      homeSalePanel.classList.toggle("hidden", !isSellingHome);
      if (isSellingHome) {
        homeSalePanel.removeAttribute("aria-hidden");
        homeSalePanel.inert = false;
        homeSaleInputs.forEach((input) => {
          input.disabled = false;
        });
      } else {
        homeSalePanel.setAttribute("aria-hidden", "true");
        homeSalePanel.inert = true;
        homeSaleInputs.forEach((input) => {
          input.disabled = true;
        });
      }
      applyDownPaymentSourceUi();
    }

    function toggleSellingHome(nextEnabled) {
      const target = Boolean(nextEnabled);
      if (target === isSellingHome) {
        return;
      }
      if (!target) {
        homeSaleInputs.forEach((input) => {
          homeSaleDrafts[input.id] = input.value;
          input.value = "";
          input.dataset.lastValid = "";
        });
        applySellingHomeUi(false);
      } else {
        applySellingHomeUi(true);
        homeSaleInputs.forEach((input) => {
          const restored = homeSaleDrafts[input.id] || "";
          input.value = restored;
          input.dataset.lastValid = restored;
        });
      }
      showError("");
      setFormStatus(
        target
          ? "Enter your current home sale details and select Calculate."
          : "Current home sale turned off. Select Calculate to update.",
        Boolean(latestState)
      );
      if (target && !salePriceInput.value.trim()) {
        salePriceInput.focus();
      }
    }

    function applyDownPaymentUnitUi(unit) {
      activeDownPaymentUnit = unit === "percent" ? "percent" : "dollars";
      downPaymentUnitRadios.forEach((radio) => {
        const selected = radio.dataset.unit === activeDownPaymentUnit;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
      if (!downPaymentInput.disabled) {
        downPaymentInput.placeholder = DOWN_PAYMENT_PLACEHOLDERS[activeDownPaymentUnit];
      }
    }

    function switchDownPaymentUnit(unit, shouldFocus) {
      if (unit !== "dollars" && unit !== "percent") {
        return;
      }
      if (unit === activeDownPaymentUnit) {
        return;
      }
      downPaymentDrafts[activeDownPaymentUnit] = downPaymentInput.value;
      applyDownPaymentUnitUi(unit);
      const restored = downPaymentDrafts[activeDownPaymentUnit] || "";
      downPaymentInput.value = restored;
      downPaymentInput.dataset.lastValid = restored;
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
      if (shouldFocus) {
        const targetRadio = downPaymentUnitRadios.find(
          (radio) => radio.dataset.unit === activeDownPaymentUnit
        );
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function applyLoanTypeUi(loanType) {
      activeLoanType = loanType === "va" ? "va" : "conventional";
      const isVa = activeLoanType === "va";
      loanTypeRadios.forEach((radio) => {
        const selected = radio.dataset.loanType === activeLoanType;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
      pmiInput.disabled = isVa;
      pmiInput.placeholder = isVa ? "N/A" : DEFAULT_PMI_PLACEHOLDER;
      pmiUnit.textContent = isVa ? "No PMI" : "%";
      pmiControl.classList.toggle("field-control-disabled", isVa);
      pmiLabel.classList.toggle("field-disabled", isVa);
      pmiUnit.classList.toggle("field-disabled", isVa);
    }

    function syncLoanTypeUi(loanType) {
      const normalized = loanType === "va" ? "va" : "conventional";
      if (normalized === activeLoanType) {
        return;
      }
      if (normalized === "va") {
        conventionalPmiDraft = pmiInput.value;
        pmiInput.value = "";
        pmiInput.dataset.lastValid = "";
        applyLoanTypeUi("va");
      } else {
        applyLoanTypeUi("conventional");
        pmiInput.value = conventionalPmiDraft;
        pmiInput.dataset.lastValid = conventionalPmiDraft;
      }
    }

    function switchLoanType(loanType, shouldFocus) {
      if (loanType !== "conventional" && loanType !== "va") {
        return;
      }
      if (loanType === activeLoanType) {
        return;
      }
      syncLoanTypeUi(loanType);
      showError("");
      pmiNoticeDismissed = false;
      if (!pmiNotice.classList.contains("is-hidden-slot")) {
        setSummaryFooter({
          showNotice: false,
          fallbackText:
            loanType === "va"
              ? "VA loan selected. Select Calculate to update."
              : "Conventional loan selected. Select Calculate to update.",
          announce: false,
        });
      }
      setFormStatus("Loan type changed. Select Calculate to update.", Boolean(latestState));
      if (shouldFocus) {
        const targetRadio = loanTypeRadios.find(
          (radio) => radio.dataset.loanType === activeLoanType
        );
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function applyLoanTermUi(term) {
      const normalized = String(term);
      const valid = loanTermRadios.some((radio) => radio.dataset.loanTerm === normalized);
      activeLoanTerm = valid ? normalized : DEFAULT_LOAN_TERM;
      loanTermSelect.value = activeLoanTerm;
      loanTermRadios.forEach((radio) => {
        const selected = radio.dataset.loanTerm === activeLoanTerm;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
    }

    function switchLoanTerm(term, shouldFocus) {
      const normalized = String(term);
      if (normalized === activeLoanTerm) {
        return;
      }
      applyLoanTermUi(normalized);
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
      if (shouldFocus) {
        const targetRadio = loanTermRadios.find(
          (radio) => radio.dataset.loanTerm === activeLoanTerm
        );
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function renderState(
      state,
      { isInitial = false, animate = false, extraOnly = false, suppressPmiNotice = false } = {}
    ) {
      const mode = state.mode === "payment" ? "payment" : "affordability";
      if (mode !== activeMode) {
        applyModeUi(mode);
      }
      const isProceedsOwned = Boolean(
        state.home_sale && state.home_sale.down_payment_source === "sale_proceeds"
      );
      if (
        !isProceedsOwned &&
        (state.down_payment_unit === "dollars" || state.down_payment_unit === "percent") &&
        state.down_payment_unit !== activeDownPaymentUnit
      ) {
        applyDownPaymentUnitUi(state.down_payment_unit);
      }
      if (
        (state.loan_type === "conventional" || state.loan_type === "va") &&
        state.loan_type !== activeLoanType
      ) {
        syncLoanTypeUi(state.loan_type);
      }
      summaryCard.classList.remove("is-empty");
      heroLabel.textContent =
        mode === "payment"
          ? "Estimated Monthly Payment"
          : "Your Max House Price";
      const primaryAmount =
        mode === "payment" ? state.monthly_payment : state.home_price;
      setMetricText(heroValue, formatHeroValue(mode, primaryAmount), animate && !extraOnly);
      setMetricText(totalCostEl, formatCurrency(state.total_loan_cost), animate && !extraOnly);
      setMetricText(principalEl, formatCurrency(state.total_principal), animate && !extraOnly);
      setMetricText(interestEl, formatCurrency(state.total_interest), animate && !extraOnly);
      downPaymentHeader.textContent = state.down_payment_label;

      latestState = state;
      if (!extraOnly) {
        renderHomeSaleSummary(state, animate);
        renderMonthlyBreakdown(state);
        renderLoanSplit(state);
      }
      renderAmortization(state, { extraOnly, animate });

      const saleAlert = !isInitial ? buildSaleAlert(state) : null;
      if (saleAlert) {
        setSummaryFooter({
          saleAlert,
          announce: !extraOnly,
        });
      } else if (state.pmi_warning) {
        const shouldShowNotice = !isInitial && !suppressPmiNotice && !pmiNoticeDismissed;
        setSummaryFooter({
          showNotice: shouldShowNotice,
          warningMessage: state.pmi_warning,
          fallbackText: buildSummaryStatusText(state, {
            isInitial: isInitial || suppressPmiNotice,
            dismissed: pmiNoticeDismissed,
          }),
          announce: !isInitial && !extraOnly,
        });
      } else {
        pmiNoticeDismissed = false;
        setSummaryFooter({
          showNotice: false,
          fallbackText: buildSummaryStatusText(state, { isInitial, dismissed: false }),
          announce: false,
        });
      }
    }

    function bindRadioGroup(container, radios, getCurrent, getValue, onSelect) {
      radios.forEach((radio) => {
        radio.addEventListener("click", () => {
          if (radio.disabled) {
            return;
          }
          onSelect(getValue(radio), false);
        });
      });
      container.addEventListener("keydown", (event) => {
        const enabledRadios = radios.filter((radio) => !radio.disabled);
        if (enabledRadios.length <= 1) {
          return;
        }
        const currentIndex = enabledRadios.findIndex(
          (radio) => getValue(radio) === getCurrent()
        );
        const startIndex = currentIndex === -1 ? 0 : currentIndex;
        let nextIndex = -1;
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          nextIndex = (startIndex + 1) % enabledRadios.length;
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          nextIndex = (startIndex - 1 + enabledRadios.length) % enabledRadios.length;
        } else if (event.key === "Home") {
          nextIndex = 0;
        } else if (event.key === "End") {
          nextIndex = enabledRadios.length - 1;
        }
        if (nextIndex !== -1) {
          event.preventDefault();
          onSelect(getValue(enabledRadios[nextIndex]), true);
        }
      });
    }

    modeTabs.forEach((tab) => {
      tab.addEventListener("click", () => switchMode(tab.dataset.mode, false));
    });

    modeSwitch.addEventListener("keydown", (event) => {
      const currentIndex = modeTabs.findIndex((tab) => tab.dataset.mode === activeMode);
      let nextIndex = -1;
      if (event.key === "ArrowRight") {
        nextIndex = (currentIndex + 1) % modeTabs.length;
      } else if (event.key === "ArrowLeft") {
        nextIndex = (currentIndex - 1 + modeTabs.length) % modeTabs.length;
      } else if (event.key === "Home") {
        nextIndex = 0;
      } else if (event.key === "End") {
        nextIndex = modeTabs.length - 1;
      }
      if (nextIndex !== -1) {
        event.preventDefault();
        switchMode(modeTabs[nextIndex].dataset.mode, true);
      }
    });

    bindRadioGroup(
      downPaymentUnitSwitch,
      downPaymentUnitRadios,
      () => activeDownPaymentUnit,
      (radio) => radio.dataset.unit,
      switchDownPaymentUnit
    );

    bindRadioGroup(
      loanTypeSwitch,
      loanTypeRadios,
      () => activeLoanType,
      (radio) => radio.dataset.loanType,
      switchLoanType
    );

    bindRadioGroup(
      loanTermSwitch,
      loanTermRadios,
      () => activeLoanTerm,
      (radio) => radio.dataset.loanTerm,
      switchLoanTerm
    );

    loanTermSelect.addEventListener("change", () => {
      applyLoanTermUi(loanTermSelect.value);
    });

    numericInputs.forEach((input) => {
      input.dataset.lastValid = "";
      input.addEventListener("input", () => {
        const cleaned = sanitizeNumericDraft(input.value);
        if (validPartialNumber.test(cleaned)) {
          if (input.value !== cleaned) {
            input.value = cleaned;
          }
          input.dataset.lastValid = cleaned;
        } else {
          input.value = input.dataset.lastValid || "";
        }
      });
    });

    sellingHomeSwitch.addEventListener("click", () => {
      toggleSellingHome(!isSellingHome);
    });

    useSaleProceedsCheckbox.addEventListener("change", () => {
      useSaleProceeds = useSaleProceedsCheckbox.checked;
      applyDownPaymentSourceUi();
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
    });

    formTextInputs.forEach((input) => {
      input.addEventListener("input", () => {
        showError("");
        setFormStatus("Inputs changed. Select Calculate to update.", Boolean(latestState));
      });
    });

    jumpToSummaryBtn.addEventListener("click", () => {
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      summaryCard.scrollIntoView({
        behavior: reduced ? "auto" : "smooth",
        block: "start",
      });
    });

    calculatorNavButton.addEventListener("click", () => {
      calculatorPage.classList.remove("hidden");
      guidePage.classList.add("hidden");
      calculatorNavButton.classList.add("active");
      calculatorNavButton.setAttribute("aria-current", "page");
      guideNavButton.classList.remove("active");
      guideNavButton.removeAttribute("aria-current");
      window.scrollTo(0, 0);
    });

    guideNavButton.addEventListener("click", () => {
      calculatorPage.classList.add("hidden");
      guidePage.classList.remove("hidden");
      guideNavButton.classList.add("active");
      guideNavButton.setAttribute("aria-current", "page");
      calculatorNavButton.classList.remove("active");
      calculatorNavButton.removeAttribute("aria-current");
      window.scrollTo(0, 0);
    });

    function buildFormPayload() {
      const basePayload = Object.fromEntries(new FormData(form).entries());
      basePayload.mode = activeMode;
      basePayload.down_payment_unit =
        isSellingHome && useSaleProceeds ? "dollars" : activeDownPaymentUnit;
      if (isSellingHome && useSaleProceeds) {
        basePayload.down_payment = "";
      }
      basePayload.loan_type = activeLoanType;
      basePayload.loan_term = activeLoanTerm;
      if (isSellingHome) {
        basePayload.home_sale = {
          sale_price: salePriceInput.value,
          mortgage_payoff: mortgagePayoffInput.value,
          current_monthly_payment: currentMonthlyPaymentInput.value,
          selling_cost_percent: sellingCostPercentInput.value,
          buyer_closing_cost_percent: buyerClosingCostPercentInput.value,
          cash_reserve: cashReserveInput.value,
          additional_cash: additionalCashInput.value,
          down_payment_source: useSaleProceeds ? "sale_proceeds" : "custom",
        };
      }
      return basePayload;
    }

    async function submitCalculation({
      basePayload = null,
      extraOverride = null,
      statusPrefix = "Updated",
      errorFallback = "Unable to calculate mortgage estimate.",
    } = {}) {
      showError("");
      showExtraError("");
      const resolvedBase = basePayload || buildFormPayload();
      const requestPayload = { ...resolvedBase };
      const extraDraft =
        extraOverride !== null ? extraOverride : extraMonthlyPrincipalInput.value.trim();
      if (extraDraft) {
        requestPayload.extra_monthly_principal = extraDraft;
      }
      const requestId = ++calcRequestSeq;
      try {
        const response = await fetch("/api/calculate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(requestPayload),
        });
        const data = await response.json();
        if (requestId !== calcRequestSeq) {
          return;
        }
        if (!response.ok) {
          showError(data.error || errorFallback);
          return;
        }
        isShowingInitialDefault = false;
        lastCalculatedPayload = resolvedBase;
        renderState(data, { animate: true });
        const heroSummary =
          data.mode === "payment"
            ? `${formatCurrency(data.monthly_payment)}/mo`
            : `${formatCurrency(data.home_price)} max price`;
        setFormStatus(`${statusPrefix}: ${heroSummary}.`, true);
      } catch (_err) {
        if (requestId === calcRequestSeq) {
          showError("Unable to reach the Affordable server.");
        }
      }
    }

    async function applyVaLoanAndRecalculate() {
      const vaRadio = loanTypeRadios.find((radio) => radio.dataset.loanType === "va");
      if (vaRadio) {
        vaRadio.focus();
      }
      syncLoanTypeUi("va");
      pmiNoticeDismissed = false;
      isShowingInitialDefault = false;

      const basePayload = {
        ...(lastCalculatedPayload || INITIAL_PAYLOAD),
        loan_type: "va",
        pmi: "0",
      };
      const activeExtra =
        latestState && latestState.amortization && latestState.amortization.accelerated
          ? String(latestState.amortization.accelerated.extra_monthly_principal)
          : extraMonthlyPrincipalInput.value.trim();
      await submitCalculation({
        basePayload,
        extraOverride: activeExtra,
        statusPrefix: "Updated (VA)",
        errorFallback: "Unable to update VA loan estimate.",
      });
    }

    pmiNoticeUseVaBtn.addEventListener("click", applyVaLoanAndRecalculate);
    saleNoticeUseVaBtn.addEventListener("click", applyVaLoanAndRecalculate);

    saleNoticeUseProceedsBtn.addEventListener("click", async () => {
      useSaleProceeds = true;
      applyDownPaymentSourceUi();
      pmiNoticeDismissed = false;
      const prior = lastCalculatedPayload || buildFormPayload();
      const basePayload = {
        ...prior,
        down_payment: "",
        down_payment_unit: "dollars",
        home_sale: {
          ...(prior.home_sale || {}),
          down_payment_source: "sale_proceeds",
        },
      };
      await submitCalculation({
        basePayload,
        statusPrefix: "Updated (Sale Proceeds)",
        errorFallback: "Unable to apply sale proceeds.",
      });
    });

    handoffPriceBtn.addEventListener("click", async () => {
      if (!latestState || latestState.mode !== "affordability" || latestState.home_price <= 0) {
        return;
      }
      const testedPrice = String(latestState.home_price);
      applyModeUi("payment");
      homePriceInput.value = testedPrice;
      homePriceInput.dataset.lastValid = testedPrice;
      pmiNoticeDismissed = false;
      await submitCalculation({
        statusPrefix: "Testing payment",
        errorFallback: "Unable to calculate monthly payment.",
      });
    });

    pmiNoticeDismissBtn.addEventListener("click", () => {
      const hadFocus = pmiNotice.contains(document.activeElement);
      if (hadFocus) {
        const targetInput =
          activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
        targetInput.focus();
      }
      pmiNoticeDismissed = true;
      setSummaryFooter({
        showNotice: false,
        fallbackText: "PMI notice dismissed for this estimate.",
        announce: false,
      });
    });

    bindRadioGroup(
      scheduleGranularitySwitch,
      scheduleGranularityRadios,
      () => activeScheduleGranularity,
      (radio) => radio.dataset.granularity,
      (value, shouldFocus) => {
        if (value !== "yearly" && value !== "monthly") {
          return;
        }
        activeScheduleGranularity = value;
        const hasAmort = Boolean(latestState && latestState.amortization);
        const hasAccel = Boolean(hasAmort && latestState.amortization.accelerated);
        applyScheduleToggleUi({ hasAmort, hasAccel });
        if (hasAmort) {
          renderScheduleTable(latestState.amortization);
        }
        if (shouldFocus) {
          const target = scheduleGranularityRadios.find(
            (radio) => radio.dataset.granularity === activeScheduleGranularity
          );
          if (target) {
            target.focus();
          }
        }
      }
    );

    bindRadioGroup(
      scheduleSeriesSwitch,
      scheduleSeriesRadios,
      () => activeScheduleSeries,
      (radio) => radio.dataset.series,
      (value, shouldFocus) => {
        if (value !== "accelerated" && value !== "baseline") {
          return;
        }
        activeScheduleSeries = value;
        const hasAmort = Boolean(latestState && latestState.amortization);
        const hasAccel = Boolean(hasAmort && latestState.amortization.accelerated);
        applyScheduleToggleUi({ hasAmort, hasAccel });
        if (hasAmort) {
          renderScheduleTable(latestState.amortization);
        }
        if (shouldFocus) {
          const target = scheduleSeriesRadios.find(
            (radio) => radio.dataset.series === activeScheduleSeries
          );
          if (target) {
            target.focus();
          }
        }
      }
    );

    function inspectChartAtClientX(clientX) {
      if (!activeChartLayout) {
        return;
      }
      const rect = amortizationChart.getBoundingClientRect();
      if (rect.width <= 0) {
        return;
      }
      const svgX = ((clientX - rect.left) / rect.width) * CHART_BOX.width;
      const plotW = CHART_BOX.width - CHART_BOX.left - CHART_BOX.right;
      const fraction = (svgX - CHART_BOX.left) / plotW;
      const year = Math.round(
        Math.max(0, Math.min(1, fraction)) * activeChartLayout.totalYears
      );
      updateChartCursor(year);
    }

    amortizationChart.addEventListener("pointermove", (event) => {
      inspectChartAtClientX(event.clientX);
    });

    amortizationChart.addEventListener("click", (event) => {
      inspectChartAtClientX(event.clientX);
    });

    amortizationChart.addEventListener("keydown", (event) => {
      if (!activeChartLayout) {
        return;
      }
      const maxYear = activeChartLayout.totalYears;
      let targetYear = -1;
      if (event.key === "ArrowRight") {
        targetYear = Math.min(maxYear, activeChartYear + 1);
      } else if (event.key === "ArrowLeft") {
        targetYear = Math.max(0, activeChartYear - 1);
      } else if (event.key === "Home") {
        targetYear = 0;
      } else if (event.key === "End") {
        targetYear = maxYear;
      }
      if (targetYear !== -1) {
        event.preventDefault();
        updateChartCursor(targetYear);
      }
    });

    async function runExtraPaymentUpdate(extraValue) {
      if (!lastCalculatedPayload) {
        return;
      }
      showExtraError("");
      const payload = { ...lastCalculatedPayload, extra_monthly_principal: extraValue };
      const requestId = ++calcRequestSeq;
      try {
        const response = await fetch("/api/calculate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (requestId !== calcRequestSeq) {
          return;
        }
        if (!response.ok) {
          showExtraError(data.error || "Unable to apply extra monthly principal.");
          return;
        }
        if (data.amortization && data.amortization.accelerated) {
          activeScheduleSeries = "accelerated";
        }
        renderState(data, {
          animate: true,
          extraOnly: true,
          suppressPmiNotice: isShowingInitialDefault,
        });
        if (data.amortization && data.amortization.accelerated) {
          const accel = data.amortization.accelerated;
          amortStatusAnnouncer.textContent =
            `Extra principal applied: saves ${formatCurrency(accel.interest_saved)} in interest and ${formatDuration(accel.months_saved)}.`;
        } else {
          amortStatusAnnouncer.textContent = "Extra monthly principal cleared.";
        }
      } catch (_err) {
        if (requestId === calcRequestSeq) {
          showExtraError("Unable to reach the Affordable server.");
        }
      }
    }

    extraPaymentForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      await runExtraPaymentUpdate(extraMonthlyPrincipalInput.value);
    });

    clearExtraButton.addEventListener("click", async () => {
      const hadFocus = document.activeElement === clearExtraButton;
      if (hadFocus) {
        extraMonthlyPrincipalInput.focus();
      }
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      await runExtraPaymentUpdate("0");
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      await submitCalculation();
    });

    resetButton.addEventListener("click", () => {
      showError("");
      pmiNoticeDismissed = false;
      form.reset();
      downPaymentDrafts.dollars = "";
      downPaymentDrafts.percent = "";
      Object.keys(homeSaleDrafts).forEach((key) => {
        homeSaleDrafts[key] = "";
      });
      conventionalPmiDraft = "";
      numericInputs.forEach((input) => {
        input.value = "";
        input.dataset.lastValid = "";
      });
      applyModeUi(activeMode);
      applyDownPaymentUnitUi(activeDownPaymentUnit);
      applyLoanTypeUi(activeLoanType);
      applyLoanTermUi(DEFAULT_LOAN_TERM);
      applySellingHomeUi(isSellingHome);
      clearSummary({
        statusMessage: "Inputs cleared. Select Calculate to estimate.",
        summaryMessage: isSellingHome
          ? "Inputs cleared. Enter your Expected Sale Price and select Calculate."
          : "Inputs cleared. Leave any field blank for defaults and select Calculate.",
        closeSchedule: true,
      });
    });

    lastCalculatedPayload = { ...INITIAL_PAYLOAD };
    renderState(INITIAL_STATE, { isInitial: true });
    setFormStatus("Default estimate shown. Edit fields and select Calculate.", true);
