import {
  VALID_PARTIAL_NUMBER,
  bindRadioGroup,
  sanitizeNumericDraft,
  setStatusSlot,
} from "./utils.js";

export function createFormController({
  defaultLoanTerm,
  defaultPmiPlaceholder,
  downPaymentPlaceholders,
  hasLatestState,
  onModeSwitch,
  onLoanTypeChanged,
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
  const vaClosingHint = document.getElementById("vaClosingHint");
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

  let activeMode = "affordability";
  let activeDownPaymentUnit = "dollars";
  let activeLoanType = "conventional";
  let activeLoanTerm = defaultLoanTerm;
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

  function getActiveMode() {
    return activeMode;
  }

  function getFallbackFocus() {
    return activeMode === "payment" ? homePriceInput : monthlyPaymentInput;
  }

  function setFormStatus(message, canJump) {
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
    showError("");
    onModeSwitch(activeMode);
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
      hasLatestState()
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
    showError("");
    setFormStatus("Inputs changed. Select Calculate to update.", hasLatestState());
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
    vaClosingHint.classList.toggle("hidden", vaFields.disabled);
    if (vaFields.disabled) {
      buyerClosingCostPercentInput.removeAttribute("aria-describedby");
    } else {
      buyerClosingCostPercentInput.setAttribute("aria-describedby", vaClosingHint.id);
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
    showError("");
    onLoanTypeChanged();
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
    showError("");
    setFormStatus("Inputs changed. Select Calculate to update.", hasLatestState());
    if (shouldFocus) {
      const targetRadio = loanTermRadios.find(
        (radio) => radio.dataset.loanTerm === activeLoanTerm
      );
      if (targetRadio) {
        targetRadio.focus();
      }
    }
  }

  function setHomePriceInput(value) {
    const text = String(value);
    homePriceInput.value = text;
    homePriceInput.dataset.lastValid = text;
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
    if (activeLoanType === "va") {
      basePayload.va_use = vaFirstUse.checked ? "first" : "subsequent";
      basePayload.va_fee_mode = vaFeeMode();
    }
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

  function resetForm() {
    showError("");
    form.reset();
    downPaymentDrafts.dollars = "";
    downPaymentDrafts.percent = "";
    Object.keys(homeSaleDrafts).forEach((key) => {
      homeSaleDrafts[key] = "";
    });
    conventionalPmiDraft = "";
    formTextInputs.forEach((input) => {
      input.value = "";
      input.dataset.lastValid = "";
    });
    applyModeUi(activeMode);
    applyDownPaymentUnitUi(activeDownPaymentUnit);
    applyLoanTypeUi(activeLoanType);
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

    vaFields.addEventListener("change", () => {
      updateVaOptions();
      showError("");
      onLoanTypeChanged();
    });

    formTextInputs.forEach((input) => {
      bindNumericSanitizer(input);
      input.addEventListener("input", () => {
        showError("");
        setFormStatus("Inputs changed. Select Calculate to update.", hasLatestState());
      });
    });

    sellingHomeSwitch.addEventListener("click", () => {
      toggleSellingHome(!isSellingHome);
    });

    useSaleProceedsCheckbox.addEventListener("change", () => {
      setUseSaleProceeds(useSaleProceedsCheckbox.checked);
      showError("");
      setFormStatus("Inputs changed. Select Calculate to update.", hasLatestState());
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
    setHomePriceInput,
    buildFormPayload,
    bindEvents,
  };
}
