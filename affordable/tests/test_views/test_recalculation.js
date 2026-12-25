(async function testRecalculation() {
  const field = (id) => document.getElementById(id);
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  function enter(id, value) {
    field(id).value = value;
    field(id).dispatchEvent(new Event("input", { bubbles: true }));
  }

  function enterPrincipalOnly(price) {
    enter("homePrice", price);
    for (const id of ["interestRate", "propertyTax", "houseInsurance", "hoaMonthly"]) {
      enter(id, "0");
    }
  }

  async function expectPayment(expected) {
    for (let i = 0; i < 40; i++) {
      if (field("heroValue").textContent === expected) return;
      await wait(50);
    }
    throw new Error(`Expected ${expected}, got ${field("heroValue").textContent}`);
  }

  if (!field("summaryCard").classList.contains("is-empty") || !field("extraMonthlyPrincipal").disabled) {
    throw new Error("Expected no estimate before the first calculation");
  }
  enter("monthlyPayment", "4000");
  await wait(500);
  await expectPayment("$0");
  field("paymentModeTab").click();
  const selling = field("sellingHomeSwitch");
  selling.click();
  enter("salePrice", "450000");
  selling.click();
  if (!field("salePrice").disabled) throw new Error("Hidden sale inputs must be disabled");
  selling.click();
  if (field("salePrice").value !== "450000") throw new Error("Lost the sale price draft");
  selling.click();
  enterPrincipalOnly("360000");
  await wait(500);
  await expectPayment("$0/mo");
  field("calculateButton").click();
  await expectPayment("$1,000/mo");
  enter("homePrice", "540000");
  await expectPayment("$1,500/mo");
  field("loanTerm15Btn").click();
  await expectPayment("$3,000/mo");

  field("scheduleDetails").open = true;
  enter("homePrice", "720000");
  field("resetButton").click();
  if (field("scheduleDetails").open) throw new Error("Reset left the schedule open");
  selling.click();
  if (field("salePrice").value) throw new Error("Reset kept a hidden sale price draft");
  selling.click();
  enterPrincipalOnly("450000");
  await wait(500);
  await expectPayment("$0/mo");
  field("calculateButton").click();
  await expectPayment("$1,250/mo");
  enter("homePrice", "720000");
  await expectPayment("$2,000/mo");
  return "Recalculation passed";
})();
