import { createAmortizationController } from "./amortization.js";
import { createFormController } from "./form.js";
import { createSummaryController } from "./summary.js";
import { formatCurrency, formatDuration, readTheme } from "./utils.js";

const bootstrapEl = document.getElementById("appBootstrap");
const BOOTSTRAP = JSON.parse(bootstrapEl.textContent || "{}");

const DEFAULT_LOAN_TERM = BOOTSTRAP.default_loan_term;
const DEFAULT_PMI_PLACEHOLDER = BOOTSTRAP.default_pmi_placeholder;
const DEFAULT_PMI_WARNING = BOOTSTRAP.default_pmi_warning;
const DOWN_PAYMENT_PLACEHOLDERS = BOOTSTRAP.down_payment_placeholders;
const PROPERTY_TAX_PLACEHOLDERS = BOOTSTRAP.property_tax_placeholders;
const HOUSE_INSURANCE_PLACEHOLDERS = BOOTSTRAP.house_insurance_placeholders;

const calculatorPage = document.getElementById("calculatorPage");
const guidePage = document.getElementById("guidePage");
const calculatorNavButton = document.getElementById("calculatorNavButton");
const guideNavButton = document.getElementById("guideNavButton");

const theme = readTheme();
let formState = "manual";
let calculationTimer;
let latestState = null;
let calcRequestSeq = 0;

function cancelPendingCalculation() {
  clearTimeout(calculationTimer);
  calcRequestSeq += 1;
}

function scheduleCalculation(calculate) {
  cancelPendingCalculation();
  calculationTimer = setTimeout(calculate, 250);
}

async function fetchCalculation(payload) {
  cancelPendingCalculation();
  const requestId = calcRequestSeq;
  try {
    const response = await fetch("/api/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (requestId !== calcRequestSeq) {
      return { stale: true };
    }
    if (!response.ok) {
      return { stale: false, ok: false, error: data.error || "" };
    }
    return { stale: false, ok: true, data };
  } catch (_err) {
    if (requestId !== calcRequestSeq) {
      return { stale: true };
    }
    return {
      stale: false,
      ok: false,
      error: "Unable to reach the Affordable server.",
    };
  }
}

const formController = createFormController({
  defaultLoanTerm: DEFAULT_LOAN_TERM,
  defaultPmiPlaceholder: DEFAULT_PMI_PLACEHOLDER,
  downPaymentPlaceholders: DOWN_PAYMENT_PLACEHOLDERS,
  propertyTaxPlaceholders: PROPERTY_TAX_PLACEHOLDERS,
  houseInsurancePlaceholders: HOUSE_INSURANCE_PLACEHOLDERS,
  onChange: ({ mode, loanOptionsChanged, statusMessage } = {}) => {
    formController.showError("");
    if (mode || loanOptionsChanged) {
      summaryController.resetPmiDismissed();
    }
    if (formState !== "manual") {
      formState = "dirty";
      formController.setFormStatus("Updating estimate…", Boolean(latestState));
      scheduleCalculation(submitCalculation);
    } else if (mode) {
      clearAll({
        summaryMessage:
          mode === "payment"
            ? "Enter a home price and select Calculate to estimate your monthly payment."
            : "Enter a monthly budget and select Calculate to estimate your max home price.",
      });
    } else {
      formController.setFormStatus(statusMessage);
    }
  },
  onSubmit: submitCalculation,
  onReset: ({ isSellingHome }) => {
    summaryController.resetPmiDismissed();
    clearAll({
      statusMessage: "Inputs cleared. Select Calculate to estimate.",
      summaryMessage: isSellingHome
        ? "Inputs cleared. Enter your Expected Sale Price and select Calculate."
        : "Inputs cleared. Leave any field blank for defaults and select Calculate.",
    });
  },
  onJumpToSummary: () => {
    summaryController.scrollIntoView();
  },
});

const summaryController = createSummaryController({
  theme,
  defaultPmiWarning: DEFAULT_PMI_WARNING,
  getFallbackFocus: () => formController.getFallbackFocus(),
  onUseVa: applyVaLoanAndRecalculate,
  onApplyPmi: applySuggestedPmiAndRecalculate,
  onUseSaleProceeds: applySaleProceedsAndRecalculate,
  onHandoffMode: handoffBetweenModes,
});

const amortizationController = createAmortizationController({
  theme,
  getFallbackFocus: () => formController.getFallbackFocus(),
  getLatestState: () => latestState,
  bindNumericSanitizer: (input) => formController.bindNumericSanitizer(input),
  onExtraInput: () => {
    if (formState !== "manual") {
      scheduleCalculation(runExtraPaymentUpdate);
    }
  },
  onApplyExtra: runExtraPaymentUpdate,
});

function renderState(state, options) {
  latestState = state;
  summaryController.render(state, options);
  amortizationController.render(state, options);
  if (!options?.extraOnly) {
    formController.updatePmiHint(state);
  }
}

function clearAll({ statusMessage, summaryMessage } = {}) {
  cancelPendingCalculation();
  formState = "manual";
  latestState = null;
  summaryController.clear({
    activeMode: formController.getActiveMode(),
    summaryMessage,
  });
  formController.setFormStatus(statusMessage);
  formController.updatePmiHint(null);
  amortizationController.clear();
}

async function submitCalculation({
  statusPrefix = "Updated",
  errorFallback = "Unable to calculate mortgage estimate.",
} = {}) {
  formState = "dirty";
  formController.showError("");
  amortizationController.showExtraError("");
  const requestPayload = formController.buildFormPayload();
  const extraDraft = amortizationController.getExtraDraft();
  if (extraDraft) {
    requestPayload.extra_monthly_principal = extraDraft;
  }

  const result = await fetchCalculation(requestPayload);
  if (result.stale) {
    return;
  }
  if (!result.ok) {
    formController.showError(result.error || errorFallback);
    return;
  }

  formState = "current";
  renderState(result.data, { animate: true });
  const heroSummary =
    result.data.mode === "payment"
      ? `${formatCurrency(result.data.monthly_payment)}/mo`
      : `${formatCurrency(result.data.home_price)} max price`;
  formController.setFormStatus(`${statusPrefix}: ${heroSummary}.`, true);
}

async function applyVaLoanAndRecalculate() {
  formController.focusLoanType("va");
  formController.syncLoanTypeUi("va");
  summaryController.resetPmiDismissed();
  await submitCalculation({
    statusPrefix: "Updated (VA)",
    errorFallback: "Unable to update VA loan estimate.",
  });
}

async function applySuggestedPmiAndRecalculate(rate) {
  if (!rate) {
    return;
  }
  formController.setPmiInput(rate);
  formController.focusPmi();
  summaryController.resetPmiDismissed();
  await submitCalculation({
    statusPrefix: `Updated (${rate}% PMI)`,
    errorFallback: "Unable to apply PMI estimate.",
  });
}

async function applySaleProceedsAndRecalculate() {
  formController.setUseSaleProceeds(true);
  summaryController.resetPmiDismissed();
  await submitCalculation({
    statusPrefix: "Updated (Sale Proceeds)",
    errorFallback: "Unable to apply sale proceeds.",
  });
}

const MODE_HANDOFF = {
  affordability: {
    targetMode: "payment",
    valueKey: "home_price",
    statusPrefix: "Updated (Find Monthly Payment)",
    errorFallback: "Unable to calculate monthly payment.",
  },
  payment: {
    targetMode: "affordability",
    valueKey: "monthly_payment",
    statusPrefix: "Updated (Find Home Price)",
    errorFallback: "Unable to calculate home price.",
  },
};

async function handoffBetweenModes() {
  const handoff = latestState ? MODE_HANDOFF[latestState.mode] : null;
  const value = handoff ? Number(latestState[handoff.valueKey]) : 0;
  if (!handoff || !(value > 0)) {
    return;
  }
  formController.applyModeUi(handoff.targetMode);
  formController.setPrimaryInput(handoff.targetMode, value);
  summaryController.resetPmiDismissed();
  await submitCalculation({
    statusPrefix: handoff.statusPrefix,
    errorFallback: handoff.errorFallback,
  });
}

async function runExtraPaymentUpdate() {
  if (!latestState?.amortization) {
    return;
  }
  if (formState === "dirty") {
    return submitCalculation();
  }
  amortizationController.showExtraError("");
  const payload = formController.buildFormPayload();
  payload.extra_monthly_principal = amortizationController.getExtraDraft();
  const result = await fetchCalculation(payload);
  if (result.stale) {
    return;
  }
  if (!result.ok) {
    amortizationController.showExtraError(
      result.error || "Unable to apply extra monthly principal."
    );
    return;
  }

  const data = result.data;
  if (data.amortization && data.amortization.accelerated) {
    amortizationController.selectAcceleratedSeries();
  }
  renderState(data, { animate: true, extraOnly: true });
  if (data.amortization && data.amortization.accelerated) {
    const accel = data.amortization.accelerated;
    amortizationController.announceStatus(
      `Extra principal applied: saves ${formatCurrency(accel.interest_saved)} in interest and ${formatDuration(accel.months_saved)}.`
    );
  } else {
    amortizationController.announceStatus("Extra monthly principal cleared.");
  }
}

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

formController.bindEvents();
summaryController.bindEvents();
amortizationController.bindEvents();

clearAll();
