import { createAmortizationChart } from "./amortization_chart.js";
import {
  bindRadioGroup,
  formatCurrency,
  formatCurrencyWithCents,
  formatDuration,
  formatMilestoneMonth,
  formatSignedCurrency,
  setMetricText,
  setStatusSlot,
} from "./utils.js";

export function createAmortizationController({
  theme,
  getFallbackFocus,
  getLatestState,
  bindNumericSanitizer,
  onExtraInput,
  onApplyExtra,
}) {
  const amortizationSubtitle = document.getElementById("amortizationSubtitle");
  const pmiDropoffBanner = document.getElementById("pmiDropoffBanner");
  const pmiDropoffText = document.getElementById("pmiDropoffText");
  const accelLegendItem = document.getElementById("accelLegendItem");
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

  const chart = createAmortizationChart({ theme });
  let activeScheduleGranularity = "yearly";
  let activeScheduleSeries = "baseline";

  function showExtraError(message) {
    setStatusSlot(
      extraStatusNote,
      extraPaymentError,
      extraPaymentErrorText,
      message,
      getFallbackFocus
    );
  }

  function getExtraDraft() {
    return extraMonthlyPrincipalInput.value.trim();
  }

  function announceStatus(message) {
    amortStatusAnnouncer.textContent = message;
  }

  function selectAcceleratedSeries() {
    activeScheduleSeries = "accelerated";
  }

  function renderInsurance(amort, { animate = false } = {}) {
    if (amort.total_fha_mip != null) {
      pmiDropoffBanner.classList.remove("is-neutral");
      const extra = amort.accelerated
        ? ` With extra principal: ${formatCurrencyWithCents(amort.accelerated.total_fha_mip)}.`
        : "";
      setMetricText(pmiDropoffText,
        `Scheduled FHA MIP: ${formatCurrencyWithCents(amort.total_fha_mip)} in monthly premiums, recalculated annually.${extra}`,
        animate
      );
      return;
    }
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
        `${formatSignedCurrency(row.equity)} (${row.equity_percent}%)`,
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

  function renderInactive({
    subtitle,
    chartMessage,
    pmiMessage,
    scheduleMessage,
    extraPlaceholder,
    outflowText,
  }) {
    amortizationSubtitle.textContent = subtitle;
    accelLegendItem.classList.add("is-inactive");
    chart.renderEmpty(chartMessage);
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

  function render(state, { extraOnly = false, animate = false } = {}) {
    const amort = state.amortization;
    if (!amort) {
      const isZeroHome = Number(state.home_price || 0) === 0;
      renderInactive({
        subtitle: isZeroHome
          ? "No financed balance to amortize"
          : "No financed balance \u00b7 Paid in full at closing",
        chartMessage: "No mortgage balance to amortize",
        pmiMessage: "No mortgage insurance applies without a financed loan.",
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

    renderInsurance(amort, { animate });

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

    chart.render(state, { extraOnly, animate });
    applyScheduleToggleUi({ hasAmort: true, hasAccel });
    renderScheduleTable(amort);
  }

  function clear({ closeSchedule = false } = {}) {
    extraMonthlyPrincipalInput.value = "";
    extraMonthlyPrincipalInput.dataset.lastValid = "";
    activeScheduleGranularity = "yearly";
    activeScheduleSeries = "baseline";
    renderInactive({
      subtitle: "Select Calculate to generate loan amortization",
      chartMessage: "Select Calculate to plot loan amortization",
      pmiMessage: "Select Calculate to view mortgage insurance details.",
      scheduleMessage: "Select Calculate to populate the amortization schedule.",
      extraPlaceholder: "0",
      outflowText: "$0/mo",
    });
    if (closeSchedule) {
      scheduleDetails.open = false;
    }
  }

  function bindEvents() {
    bindNumericSanitizer(extraMonthlyPrincipalInput);
    extraMonthlyPrincipalInput.addEventListener("input", onExtraInput);
    chart.bindEvents();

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
        const latestState = getLatestState();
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
        const latestState = getLatestState();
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

    extraPaymentForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      await onApplyExtra();
    });

    clearExtraButton.addEventListener("click", async () => {
      if (document.activeElement === clearExtraButton) {
        extraMonthlyPrincipalInput.focus();
      }
      extraMonthlyPrincipalInput.value = "";
      extraMonthlyPrincipalInput.dataset.lastValid = "";
      await onApplyExtra();
    });
  }

  return {
    render,
    clear,
    getExtraDraft,
    showExtraError,
    announceStatus,
    selectAcceleratedSeries,
    bindEvents,
  };
}
