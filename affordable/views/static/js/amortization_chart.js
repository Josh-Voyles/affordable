import {
  formatCompactCurrency,
  formatCurrency,
  formatDuration,
  formatSignedCurrency,
  triggerCalmSettle,
} from "./utils.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const CHART_BOX = { width: 640, height: 230, left: 62, right: 18, top: 16, bottom: 32 };

function createSvgEl(tag, attrs) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) {
    el.setAttribute(key, String(value));
  }
  return el;
}

export function computeNiceMax(rawMax) {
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

export function buildChartSeries(state) {
  const amort = state.amortization;
  const accel = amort.accelerated;
  const upfront = state.fha ?? state.va;
  const points = [
    {
      year: 0,
      balance: Number(state.total_principal),
      cumPrincipal: 0,
      cumInterest: 0,
      equity: upfront?.initial_equity ?? Number(state.down_payment_amount),
      equityPct:
        upfront?.initial_equity_percent ?? (state.home_price > 0
          ? Number(((state.down_payment_amount / state.home_price) * 100).toFixed(1))
          : 0),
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

export function computeBaseChartKey(state) {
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

export function buildPathD(points, xForYear, yForValue, getter) {
  return points
    .map(
      (pt, idx) =>
        `${idx === 0 ? "M" : "L"} ${xForYear(pt.year).toFixed(1)} ${yForValue(getter(pt)).toFixed(1)}`
    )
    .join(" ");
}

export function createAmortizationChart({ theme }) {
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

  let activeChartYear = null;
  let activeChartLayout = null;

  function updateCursor(yearIndex) {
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
        stroke: theme.vizCursor,
        "stroke-width": 1,
        "stroke-dasharray": "3 3",
      })
    );
    const markers = [
      [pt.balance, theme.vizBalance],
      [pt.cumPrincipal, theme.vizPrincipal],
      [pt.cumInterest, theme.vizInterest],
    ];
    if (pt.accelBalance !== null) {
      markers.push([pt.accelBalance, theme.vizAccelerated]);
    }
    for (const [val, color] of markers) {
      amortCursorLayer.appendChild(
        createSvgEl("circle", {
          cx: x.toFixed(1),
          cy: yForValue(val).toFixed(1),
          r: 4,
          fill: color,
          stroke: theme.surface,
          "stroke-width": 1.5,
        })
      );
    }

    readoutYearVal.textContent = `${pt.year} of ${points.length - 1}`;
    readoutBalanceVal.textContent = formatCurrency(pt.balance);
    readoutEquityVal.textContent = `${formatSignedCurrency(pt.equity)} (${pt.equityPct}%)`;
    readoutInterestVal.textContent = formatCurrency(pt.cumInterest);
    if (pt.accelBalance !== null) {
      readoutAccelVal.textContent = formatCurrency(pt.accelBalance);
      readoutAccelCell.classList.remove("is-inactive");
    } else {
      readoutAccelVal.textContent = "\u2014";
      readoutAccelCell.classList.add("is-inactive");
    }
  }

  function renderAcceleratedPath(points, xForYear, yForValue, accel) {
    if (accel) {
      amortAccelSeriesLayer.replaceChildren(
        createSvgEl("path", {
          d: buildPathD(points, xForYear, yForValue, (pt) => pt.accelBalance),
          fill: "none",
          stroke: theme.vizAccelerated,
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
  }

  function render(state, { extraOnly = false, animate = false } = {}) {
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
        renderAcceleratedPath(
          points,
          activeChartLayout.xForYear,
          activeChartLayout.yForValue,
          accel
        );
      } else {
        amortAccelSeriesLayer.classList.remove("is-visible");
      }
      updateCursor(activeChartYear !== null ? activeChartYear : Math.min(5, totalYears));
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
          stroke: i === 0 ? theme.vizAxis : theme.vizGrid,
          "stroke-width": 1,
        })
      );
      const label = createSvgEl("text", {
        x: CHART_BOX.left - 8,
        y: (y + 4).toFixed(1),
        "text-anchor": "end",
        "font-size": 11,
        "font-weight": 500,
        fill: theme.textMuted,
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
        fill: theme.textMuted,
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
            stroke: theme.vizMilestone,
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
          fill: theme.vizMilestone,
        });
        tag.textContent = "80% LTV";
        amortGridLayer.appendChild(tag);
      }
    }

    amortBaseSeriesLayer.replaceChildren();
    const seriesDefs = [
      [buildPathD(points, xForYear, yForValue, (pt) => pt.cumInterest), theme.vizInterest, 2],
      [buildPathD(points, xForYear, yForValue, (pt) => pt.cumPrincipal), theme.vizPrincipal, 2],
      [buildPathD(points, xForYear, yForValue, (pt) => pt.balance), theme.vizBalance, 2.25],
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

    renderAcceleratedPath(points, xForYear, yForValue, accel);

    activeChartLayout = { points, xForYear, yForValue, totalYears, baseKey };
    const defaultYear = Math.min(5, totalYears);
    updateCursor(
      activeChartYear !== null && activeChartYear <= totalYears
        ? activeChartYear
        : defaultYear
    );
  }

  function renderEmpty(message) {
    activeChartLayout = null;
    activeChartYear = null;
    readoutYearVal.textContent = "\u2014";
    readoutBalanceVal.textContent = "\u2014";
    readoutEquityVal.textContent = "\u2014";
    readoutInterestVal.textContent = "\u2014";
    readoutAccelVal.textContent = "\u2014";
    readoutAccelCell.classList.add("is-inactive");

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
          stroke: i === 0 ? theme.vizAxis : theme.vizGrid,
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
      fill: theme.textMuted,
    });
    label.textContent = message;
    amortGridLayer.appendChild(label);
    amortChartDesc.textContent = message;
    amortizationChart.tabIndex = -1;
    amortizationChart.classList.add("is-static");
  }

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
    updateCursor(year);
  }

  function bindEvents() {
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
        updateCursor(targetYear);
      }
    });
  }

  return {
    render,
    renderEmpty,
    bindEvents,
  };
}
