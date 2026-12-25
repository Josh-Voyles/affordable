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
const INITIAL_STATE = BOOTSTRAP.initial_state;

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

const calculatorPage = document.getElementById("calculatorPage");
const guidePage = document.getElementById("guidePage");
const calculatorNavButton = document.getElementById("calculatorNavButton");
const guideNavButton = document.getElementById("guideNavButton");

const theme = readTheme();
let isShowingInitialDefault = true;
let lastCalculatedPayload = null;
let latestState = null;
let calcRequestSeq = 0;

async function fetchCalculation(payload) {
  const requestId = ++calcRequestSeq;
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
  hasLatestState: () => Boolean(latestState),
  onModeSwitch: (mode) => {
    summaryController.resetPmiDismissed();
    clearAll({
      statusMessage: "Switched mode. Select Calculate to update.",
      summaryMessage:
        mode === "payment"
          ? "Enter a home price and select Calculate to estimate your monthly payment."
          : "Enter a monthly budget and select Calculate to estimate your max home price.",
    });
  },
  onLoanTypeChanged: () => {
    summaryController.resetPmiDismissed();
    clearAll({ statusMessage: "Loan options changed. Select Calculate to update." });
  },
  onSubmit: async () => {
    await submitCalculation();
  },
  onReset: ({ isSellingHome }) => {
    summaryController.resetPmiDismissed();
    clearAll({
      statusMessage: "Inputs cleared. Select Calculate to estimate.",
      summaryMessage: isSellingHome
        ? "Inputs cleared. Enter your Expected Sale Price and select Calculate."
        : "Inputs cleared. Leave any field blank for defaults and select Calculate.",
      closeSchedule: true,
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
  onUseSaleProceeds: applySaleProceedsAndRecalculate,
  onHandoffPrice: handoffPriceToPayment,
});

const amortizationController = createAmortizationController({
  theme,
  getFallbackFocus: () => formController.getFallbackFocus(),
  getLatestState: () => latestState,
  bindNumericSanitizer: (input) => formController.bindNumericSanitizer(input),
  onApplyExtra: (extraValue) => runExtraPaymentUpdate(extraValue),
  onClearExtra: () => runExtraPaymentUpdate("0"),
});

function renderState(
  state,
  { isInitial = false, animate = false, extraOnly = false, suppressPmiNotice = false } = {}
) {
  latestState = state;
  summaryController.render(state, {
    isInitial,
    animate,
    extraOnly,
    suppressPmiNotice,
  });
  amortizationController.render(state, { extraOnly, animate });
}

function clearAll({ statusMessage, summaryMessage, closeSchedule = false } = {}) {
  calcRequestSeq += 1;
  isShowingInitialDefault = false;
  lastCalculatedPayload = null;
  latestState = null;
  summaryController.clear({
    activeMode: formController.getActiveMode(),
    summaryMessage,
  });
  formController.setFormStatus(
    statusMessage || "Select Calculate to update your estimate.",
    false
  );
  amortizationController.clear({ closeSchedule });
}

async function submitCalculation({
  basePayload = null,
  extraOverride = null,
  statusPrefix = "Updated",
  errorFallback = "Unable to calculate mortgage estimate.",
} = {}) {
  formController.showError("");
  amortizationController.showExtraError("");
  const resolvedBase = basePayload || formController.buildFormPayload();
  const requestPayload = { ...resolvedBase };
  const extraDraft =
    extraOverride !== null ? extraOverride : amortizationController.getExtraDraft();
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

  isShowingInitialDefault = false;
  lastCalculatedPayload = resolvedBase;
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
  isShowingInitialDefault = false;

  const { va_fee_mode, va_use } = formController.buildFormPayload();
  const basePayload = {
    ...(lastCalculatedPayload || INITIAL_PAYLOAD),
    loan_type: "va",
    va_fee_mode,
    va_use,
    pmi: "0",
  };
  const activeExtra =
    latestState && latestState.amortization && latestState.amortization.accelerated
      ? String(latestState.amortization.accelerated.extra_monthly_principal)
      : amortizationController.getExtraDraft();
  lastCalculatedPayload = null;
  await submitCalculation({
    basePayload,
    extraOverride: activeExtra,
    statusPrefix: "Updated (VA)",
    errorFallback: "Unable to update VA loan estimate.",
  });
}

async function applySaleProceedsAndRecalculate() {
  formController.setUseSaleProceeds(true);
  summaryController.resetPmiDismissed();
  const prior = lastCalculatedPayload || formController.buildFormPayload();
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
}

async function handoffPriceToPayment() {
  if (!latestState || latestState.mode !== "affordability" || latestState.home_price <= 0) {
    return;
  }
  formController.applyModeUi("payment");
  formController.setHomePriceInput(latestState.home_price);
  summaryController.resetPmiDismissed();
  await submitCalculation({
    statusPrefix: "Testing payment",
    errorFallback: "Unable to calculate monthly payment.",
  });
}

async function runExtraPaymentUpdate(extraValue) {
  if (!lastCalculatedPayload) {
    return;
  }
  amortizationController.showExtraError("");
  const payload = { ...lastCalculatedPayload, extra_monthly_principal: extraValue };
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
  renderState(data, {
    animate: true,
    extraOnly: true,
    suppressPmiNotice: isShowingInitialDefault,
  });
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

lastCalculatedPayload = { ...INITIAL_PAYLOAD };
renderState(INITIAL_STATE, { isInitial: true });
formController.setFormStatus("Default estimate shown. Edit fields and select Calculate.", true);
