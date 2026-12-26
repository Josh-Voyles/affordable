export const VALID_PARTIAL_NUMBER = /^\d*(\.\d*)?$/;

export function readCssVar(name, fallback) {
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return value || fallback;
}

export function readTheme() {
  return {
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
}

export function formatCurrency(value) {
  return "$" + Number(value).toLocaleString("en-US");
}

export function formatPmiRate(value) {
  return Number(value).toFixed(2);
}

export const formatCurrencyWithCents = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
}).format;

export function formatSignedCurrency(value, { alwaysSign = false } = {}) {
  const num = Number(value);
  if (num < 0) {
    return `-${formatCurrency(Math.abs(num))}`;
  }
  if (alwaysSign && num > 0) {
    return `+${formatCurrency(num)}`;
  }
  return formatCurrency(num);
}

export function formatCompactCurrency(value) {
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

export function sanitizeNumericDraft(raw) {
  return String(raw).replace(/[$,\s]/g, "");
}

export function formatDuration(totalMonths) {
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

export function formatMilestoneMonth(month) {
  return `${formatDuration(month)} (Mo ${month})`;
}

export function formatHeroValue(mode, amount) {
  return mode === "payment"
    ? formatCurrency(amount) + "/mo"
    : formatCurrency(amount);
}

export function triggerCalmSettle(el) {
  el.classList.remove("value-updated");
  void el.offsetWidth;
  el.classList.add("value-updated");
  el.addEventListener("animationend", () => el.classList.remove("value-updated"), {
    once: true,
  });
}

export function setMetricText(el, nextText, animate) {
  if (el.textContent === nextText) {
    return;
  }
  el.textContent = nextText;
  if (animate) {
    triggerCalmSettle(el);
  }
}

export function setSlotLayerVisible(el, visible) {
  el.classList.toggle("is-hidden-slot", !visible);
  if (visible) {
    el.removeAttribute("aria-hidden");
    el.inert = false;
  } else {
    el.setAttribute("aria-hidden", "true");
    el.inert = true;
  }
}

export function setStatusSlot(
  normalEl,
  alertEl,
  alertTextEl,
  errorMessage,
  getFallbackFocus
) {
  if (!errorMessage) {
    alertTextEl.textContent = "";
    alertEl.classList.add("is-hidden-slot");
    setSlotLayerVisible(normalEl, true);
    return;
  }
  if (normalEl.contains(document.activeElement)) {
    const fallbackFocus = getFallbackFocus();
    if (fallbackFocus) {
      fallbackFocus.focus();
    }
  }
  setSlotLayerVisible(normalEl, false);
  alertTextEl.textContent = errorMessage;
  alertEl.classList.remove("is-hidden-slot");
}

export function bindRadioGroup(container, radios, getCurrent, getValue, onSelect) {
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
