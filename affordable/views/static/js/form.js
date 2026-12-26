import {
  VALID_PARTIAL_NUMBER,
  bindRadioGroup,
  formatPmiRate,
  sanitizeNumericDraft,
  setStatusSlot,
} from "./utils.js";

export function createFormController({
  defaultLoanTerm,
  defaultPmiPlaceholder,
  downPaymentPlaceholders,
  propertyTaxPlaceholders,
  houseInsurancePlaceholders,
  onChange,
  onSubmit,
  onReset,
  onJumpToSummary,
}) {
  const form = document.getElementById("calculatorForm");
  const formFields = document.getElementById("calculatorFormFields");
  const formStatusNormal = document.getElementById("formStatusNormal");
  const formStatusText = document.getElementById("formStatusText");
  const jumpToSummaryBtn = document.getElementById("jumpToSummaryBtn");
  const errorBanner = document.getElementById("errorBanner");
  const errorBannerText = document.getElementById("errorBannerText");
  const sellingHomeSwitch = document.getElementById("sellingHomeSwitch");
  const homeSalePanel = document.getElementById("homeSalePanel");
  const homeSaleInputs = {
    sale_price: document.getElementById("salePrice"),
    mortgage_payoff: document.getElementById("mortgagePayoff"),
    current_monthly_payment: document.getElementById("currentMonthlyPayment"),
    selling_cost_percent: document.getElementById("sellingCostPercent"),
    cash_reserve: document.getElementById("cashReserve"),
    additional_cash: document.getElementById("additionalCash"),
  };
  const buyerClosingCostInput = document.getElementById("buyerClosingCostPercent");
  const closingCostHint = document.getElementById("closingCostHint");
  const downPaymentLabel = document.getElementById("downPaymentLabel");
  const downPaymentControl = document.getElementById("downPaymentControl");
  const useProceedsToggleWrap = document.getElementById("useProceedsToggleWrap");
  const useSaleProceedsCheckbox = document.getElementById("useSaleProceedsCheckbox");
  const resetButton = document.getElementById("resetButton");
  const modeSwitch = document.getElementById("modeSwitch");
  const modeTabs = Array.from(modeSwitch.querySelectorAll('[role="tab"]'));
  const monthlyPaymentInput = document.getElementById("monthlyPayment");
  const homePriceInput = document.getElementById("homePrice");
  const loanTypeSwitch = document.getElementById("loanTypeSwitch");
  const loanTypeRadios = Array.from(loanTypeSwitch.querySelectorAll('[role="radio"]'));
  const vaFields = document.getElementById("vaFields");
  const vaFirstUse = document.getElementById("vaFirstUse");
  const vaExempt = document.getElementById("vaExempt");
  const vaFinanceFee = document.getElementById("vaFinanceFee");
  const vaPaymentNote = document.getElementById("vaPaymentNote");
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
  const pmiHint = document.getElementById("pmiHint");
  const defaultPmiHint = pmiHint.textContent;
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

  let activeMode = "affordability";
  let activeDownPaymentUnit = "dollars";
  let activeLoanType = "conventional";
  let activeLoanTerm = defaultLoanTerm;
  let isSellingHome = false;
  let useSaleProceeds = true;
  const downPaymentDrafts = { dollars: "", percent: "" };
  let conventionalPmiDraft = "";

  function createAnnualUnitToggle(inputId, switchId, placeholders) {
    const input = document.getElementById(inputId);
    const unitSwitch = document.getElementById(switchId);
    const unitRadios = Array.from(unitSwitch.querySelectorAll('[role="radio"]'));
    const drafts = { percent: "", dollars: "" };
    let activeUnit = "percent";

    function applyUi(unit) {
      activeUnit = unit === "dollars" ? "dollars" : "percent";
      unitRadios.forEach((radio) => {
        const selected = radio.dataset.unit === activeUnit;
        radio.classList.toggle("active", selected);
        radio.setAttribute("aria-checked", selected ? "true" : "false");
        radio.tabIndex = selected ? 0 : -1;
      });
      input.placeholder = placeholders[activeUnit];
    }

    function switchUnit(unit, shouldFocus) {
      if ((unit !== "percent" && unit !== "dollars") || unit === activeUnit) {
        return;
      }
      drafts[activeUnit] = input.value;
      applyUi(unit);
      const restored = drafts[activeUnit] || "";
      input.value = restored;
      input.dataset.lastValid = restored;
      onChange();
      if (shouldFocus) {
        const targetRadio = unitRadios.find((radio) => radio.dataset.unit === activeUnit);
        if (targetRadio) {
          targetRadio.focus();
        }
      }
    }

    function reset() {
      drafts.percent = "";
      drafts.dollars = "";
      applyUi(activeUnit);
    }

    function bind() {
      bindRadioGroup(
        unitSwitch,
        unitRadios,
        () => activeUnit,
        (radio) => radio.dataset.unit,
        switchUnit
      );
    }

    return {
      getUnit: () => activeUnit,
      applyUi,
      reset,
      bind,
    };
  }

  const propertyTaxUnit = createAnnualUnitToggle(
    "propertyTax",
    "propertyTaxUnitSwitch",
    propertyTaxPlaceholders
  );
  const houseInsuranceUnit = createAnnualUnitToggle(
    "houseInsurance",
    "houseInsuranceUnitSwitch",
    houseInsurancePlaceholders
  );

  function getActiveMode() {
    return activeMode;
  }

  function getFallbackFocus() {
    return activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
  }

  function setFormStatus(message = "Select Calculate to see your estimate.", canJump = false) {
    formStatusText.textContent = message;
    jumpToSummaryBtn.disabled = !canJump;
  }

  function showError(message) {
    setStatusSlot(
      formStatusNormal,
      errorBanner,
      errorBannerText,
      message,
      getFallbackFocus
    );
  }

  function bindNumericSanitizer(input) {
    input.dataset.lastValid = "";
    input.addEventListener("input", () => {
      const cleaned = sanitizeNumericDraft(input.value);
      if (VALID_PARTIAL_NUMBER.test(cleaned)) {
        if (input.value !== cleaned) {
          input.value = cleaned;
        }
        input.dataset.lastValid = cleaned;
      } else {
        input.value = input.dataset.lastValid || "";
      }
    });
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
    onChange({ mode: activeMode });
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
      if (wasDisabled) {
        const restored = downPaymentDrafts[activeDownPaymentUnit] || "";
        downPaymentInput.value = restored;
        downPaymentInput.dataset.lastValid = restored;
      }
      applyDownPaymentUnitUi(activeDownPaymentUnit);
    }
    downPaymentUnitRadios.forEach((radio) => {
      radio.disabled = proceedsOwned;
    });
    downPaymentControl.classList.toggle("field-control-disabled", proceedsOwned);
    downPaymentLabel.classList.toggle("field-disabled", proceedsOwned);
  }

  function setUseSaleProceeds(enabled) {
    useSaleProceeds = Boolean(enabled);
    applyDownPaymentSourceUi();
  }

  function applySellingHomeUi(enabled) {
    isSellingHome = Boolean(enabled);
    if (!isSellingHome && homeSalePanel.contains(document.activeElement)) {
      sellingHomeSwitch.focus();
    }
    sellingHomeSwitch.classList.toggle("active", isSellingHome);
    sellingHomeSwitch.setAttribute("aria-checked", isSellingHome ? "true" : "false");
    homeSalePanel.classList.toggle("hidden", !isSellingHome);
    if (isSellingHome) {
      homeSalePanel.removeAttribute("aria-hidden");
    } else {
      homeSalePanel.setAttribute("aria-hidden", "true");
    }
    homeSalePanel.inert = !isSellingHome;
    for (const input of Object.values(homeSaleInputs)) {
      input.disabled = !isSellingHome;
    }
    applyDownPaymentSourceUi();
  }

  function toggleSellingHome() {
    applySellingHomeUi(!isSellingHome);
    onChange({
      statusMessage: isSellingHome ? "Enter your current home sale details and select Calculate." : undefined,
    });
    if (isSellingHome && !homeSaleInputs.sale_price.value.trim()) {
      homeSaleInputs.sale_price.focus();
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
      const fhaPercent = downPaymentInput.dataset.fhaPercent;
      downPaymentInput.placeholder = activeLoanType === "fha"
        ? (activeDownPaymentUnit === "percent" ? fhaPercent : `${fhaPercent}% if blank`)
        : downPaymentPlaceholders[activeDownPaymentUnit];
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
    onChange();
    if (shouldFocus) {
      const targetRadio = downPaymentUnitRadios.find(
        (radio) => radio.dataset.unit === activeDownPaymentUnit
      );
      if (targetRadio) {
        targetRadio.focus();
      }
    }
  }

  function vaFeeMode() {
    if (vaExempt.checked) return "exempt";
    return vaFinanceFee.checked ? "financed" : "upfront";
  }

  function updateVaOptions() {
    vaFirstUse.disabled = vaExempt.checked;
    vaFinanceFee.disabled = vaExempt.checked;
    vaPaymentNote.textContent = vaFeeMode() === "upfront" ? "Fee due at closing." : "";
  }

  function applyLoanTypeUi(loanType) {
    activeLoanType = loanType;
    const isFha = loanType === "fha";
    const disablePmi = loanType !== "conventional";
    vaFields.disabled = loanType !== "va";
    vaFields.classList.toggle("hidden", vaFields.disabled);
    const hintText = loanType === "va"
      ? "Exclude the VA funding fee."
      : isFha
        ? "Exclude the FHA upfront mortgage insurance premium."
        : "";
    closingCostHint.textContent = hintText;
    closingCostHint.classList.toggle("hidden", !hintText);
    if (hintText) {
      buyerClosingCostInput.setAttribute("aria-describedby", closingCostHint.id);
    } else {
      buyerClosingCostInput.removeAttribute("aria-describedby");
    }
    updateVaOptions();
    loanTypeRadios.forEach((radio) => {
      const selected = radio.dataset.loanType === activeLoanType;
      radio.classList.toggle("active", selected);
      radio.setAttribute("aria-checked", selected ? "true" : "false");
      radio.tabIndex = selected ? 0 : -1;
    });
    pmiInput.disabled = disablePmi;
    pmiLabel.textContent = isFha ? "FHA Mortgage Insurance" : "Private Mortgage Insurance";
    pmiInput.placeholder = isFha ? "Automatic" : disablePmi ? "N/A" : defaultPmiPlaceholder;
    pmiUnit.textContent = isFha ? "MIP" : disablePmi ? "No PMI" : "%";
    pmiControl.classList.toggle("field-control-disabled", disablePmi);
    pmiLabel.classList.toggle("field-disabled", disablePmi);
    pmiUnit.classList.toggle("field-disabled", disablePmi);
    pmiHint.classList.toggle("hidden", disablePmi);
    if (disablePmi) {
      pmiInput.removeAttribute("aria-describedby");
    } else {
      pmiInput.setAttribute("aria-describedby", pmiHint.id);
    }
  }

  function updatePmiHint(state) {
    if (activeLoanType !== "conventional") {
      return;
    }
    if (!state || Number(state.home_price) <= 0) {
      pmiHint.textContent = defaultPmiHint;
      return;
    }
    if (state.pmi_guidance) {
      const guidance = state.pmi_guidance;
      const suggested = formatPmiRate(guidance.suggested_rate);
      const low = formatPmiRate(guidance.range_low);
      const high = formatPmiRate(guidance.range_high);
      pmiHint.textContent = guidance.below_min_down
        ? `3%+ down; ~${suggested}% (${low}%\u2013${high}%)`
        : `Est. ${suggested}% (${low}%\u2013${high}%)`;
      return;
    }
    if (Number(state.total_principal || 0) <= 0) {
      pmiHint.textContent = "Not needed without a loan";
      return;
    }
    if (state.amortization?.pmi_dropoff?.request_80_month > 0) {
      pmiHint.textContent = "Drops at 80% LTV";
      return;
    }
    if (
      Number(state.monthly_breakdown?.pmi || 0) > 0 ||
      Number(pmiInput.value || 0) > 0
    ) {
      pmiHint.textContent = "Typically 0% at 20%+ down";
      return;
    }
    pmiHint.textContent = "Not needed at 20%+ down";
  }

  function setPmiInput(rateText) {
    const text = String(rateText);
    pmiInput.value = text;
    pmiInput.dataset.lastValid = text;
    conventionalPmiDraft = text;
  }

  function focusPmi() {
    pmiInput.focus();
  }

  function syncLoanTypeUi(loanType) {
    if (loanType === activeLoanType) {
      return;
    }
    if (activeLoanType === "conventional") {
      conventionalPmiDraft = pmiInput.value;
    }
    applyLoanTypeUi(loanType);
    pmiInput.value = pmiInput.disabled ? "" : conventionalPmiDraft;
    pmiInput.dataset.lastValid = pmiInput.value;
    if (loanType === "conventional") {
      pmiHint.textContent = defaultPmiHint;
    }
    const useFhaDefault = loanType === "fha" && !downPaymentInput.disabled &&
      !downPaymentInput.value && !downPaymentDrafts.percent;
    applyDownPaymentUnitUi(useFhaDefault ? "percent" : activeDownPaymentUnit);
  }

  function focusLoanType(loanType) {
    const targetRadio = loanTypeRadios.find(
      (radio) => radio.dataset.loanType === loanType
    );
    if (targetRadio) {
      targetRadio.focus();
    }
  }

  function switchLoanType(loanType, shouldFocus) {
    if (loanType === activeLoanType) {
      return;
    }
    syncLoanTypeUi(loanType);
    onChange({ loanOptionsChanged: true });
    if (shouldFocus) {
      focusLoanType(activeLoanType);
    }
  }

  function applyLoanTermUi(term) {
    const normalized = String(term);
    const valid = loanTermRadios.some((radio) => radio.dataset.loanTerm === normalized);
    activeLoanTerm = valid ? normalized : defaultLoanTerm;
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
    onChange();
    if (shouldFocus) {
      const targetRadio = loanTermRadios.find(
        (radio) => radio.dataset.loanTerm === activeLoanTerm
      );
      if (targetRadio) {
        targetRadio.focus();
      }
    }
  }

  function setPrimaryInput(mode, value) {
    const input = mode === "payment" ? homePriceInput : monthlyPaymentInput;
    const text = String(value);
    input.value = text;
    input.dataset.lastValid = text;
  }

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
    basePayload.property_tax_unit = propertyTaxUnit.getUnit();
    basePayload.house_insurance_unit = houseInsuranceUnit.getUnit();
    if (activeLoanType === "va") {
      basePayload.va_use = vaFirstUse.checked ? "first" : "subsequent";
      basePayload.va_fee_mode = vaFeeMode();
    }
    if (isSellingHome) {
      const homeSale = {};
      for (const [key, input] of Object.entries(homeSaleInputs)) {
        homeSale[key] = input.value;
      }
      homeSale.down_payment_source = useSaleProceeds ? "sale_proceeds" : "custom";
      basePayload.home_sale = homeSale;
    }
    return basePayload;
  }

  function resetForm() {
    showError("");
    form.reset();
    downPaymentDrafts.dollars = "";
    downPaymentDrafts.percent = "";
    conventionalPmiDraft = "";
    formTextInputs.forEach((input) => {
      input.value = "";
      input.dataset.lastValid = "";
    });
    applyModeUi(activeMode);
    applyDownPaymentUnitUi(activeDownPaymentUnit);
    propertyTaxUnit.reset();
    houseInsuranceUnit.reset();
    applyLoanTypeUi(activeLoanType);
    if (activeLoanType === "conventional") {
      pmiHint.textContent = defaultPmiHint;
    }
    applyLoanTermUi(defaultLoanTerm);
    applySellingHomeUi(isSellingHome);
    onReset({ activeMode, isSellingHome });
  }

  function bindEvents() {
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
    propertyTaxUnit.bind();
    houseInsuranceUnit.bind();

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
      switchLoanTerm(loanTermSelect.value, false);
    });

    vaFields.addEventListener("change", () => {
      updateVaOptions();
      onChange({ loanOptionsChanged: true });
    });

    formTextInputs.forEach((input) => {
      bindNumericSanitizer(input);
      input.addEventListener("input", () => onChange());
    });

    sellingHomeSwitch.addEventListener("click", toggleSellingHome);

    useSaleProceedsCheckbox.addEventListener("change", () => {
      setUseSaleProceeds(useSaleProceedsCheckbox.checked);
      onChange();
    });

    jumpToSummaryBtn.addEventListener("click", () => {
      onJumpToSummary();
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      await onSubmit();
    });

    resetButton.addEventListener("click", resetForm);
  }

  return {
    getActiveMode,
    getFallbackFocus,
    setFormStatus,
    showError,
    bindNumericSanitizer,
    applyModeUi,
    setUseSaleProceeds,
    syncLoanTypeUi,
    focusLoanType,
    setPmiInput,
    focusPmi,
    updatePmiHint,
    setPrimaryInput,
    buildFormPayload,
    bindEvents,
  };
}
