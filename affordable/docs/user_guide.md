# Affordable User Guide

## Introduction

Affordable is a dual-mode mortgage calculator built with Python's standard library. Switch between **Find Home Price** (start from a target monthly housing budget to estimate the maximum home price) and **Find Monthly Payment** (start from a home price to estimate your monthly payment). If you already own a home, turn on **Selling a current home?** to estimate net sale proceeds, cash to close, cash left over or shortfall, and your monthly payment change. Both modes also show a proportional monthly cost bar, lifetime loan totals, an interactive loan amortization graph, an extra monthly principal simulator, and a collapsible amortization schedule.

## About Affordable

Affordable runs as a web application with no external packages required. Open it in your web browser to see a live default estimate across both the summary panel and the **Loan Amortization** section, then choose a mode at the top of the calculator card, enter your target monthly payment or home price along with loan assumptions, and select **Calculate**. The summary panel updates in place with your estimate, complementary down payment summary (percentage in `$` mode or dollar amount in `%` mode), a color-coded monthly breakdown bar (`P&I`, `Tax`, `Insurance`, `HOA`, `PMI`) with whole-dollar and percentage shares, total loan cost, principal, total interest, and a lifetime principal-versus-interest split bar. Below the workspace, the **Loan Amortization** card updates in place with a balance and equity graph, key payoff milestones, an optional extra monthly principal simulator, and a collapsible **Amortization Schedule**.

## Usage

### Controls

- **Calculator**: Open the mortgage calculator.
- **Guide**: Open this user guide.
- **Find Home Price / Find Monthly Payment**: Switch between reverse affordability mode and standard monthly payment mode while keeping shared loan inputs, your current home sale inputs, your selected loan type, and your selected down payment unit. When **Find Home Price** produces a price, use the inline **Test ... in Monthly Payment** link to evaluate that exact price directly in payment mode.
- **Selling a current home? toggle**: Reveal optional current-home sale fields (sale price, mortgage payoff, current monthly payment, selling costs, buyer closing costs, cash to keep in reserve, and additional cash). Turning it off preserves your entered sale values if you turn it back on.
- **Use proceeds checkbox** (when selling a home): Automatically rolls available net sale proceeds (after selling costs, buyer closing costs, and any cash reserve) into your down payment. Uncheck it to enter a fixed `$` or `%` down payment target (such as `20%`) and see the exact cash left over or shortfall.
- **Loan Type `Conventional` / `VA` toggle**: Switch between a conventional loan and a VA loan. Selecting **VA** disables the PMI input (preserving any entered conventional PMI rate if you switch back) and suppresses PMI charges and PMI notices.
- **Down Payment `$` / `%` toggle**: Switch between entering a fixed dollar down payment or a percentage of the home price. Each unit keeps its own draft value while you compare options.
- **Reset**: Clear all inputs, reset results to `$0` in place without collapsing panels, and stay in the active mode, loan type, and down payment unit.
- **Calculate**: Compute your home price or monthly payment estimate, visual cost breakdowns, and loan amortization timeline.
- **Loan Amortization graph**: Hover, tap, or use the left and right arrow keys (`Home` and `End` jump to Year 0 or payoff) to inspect remaining balance, equity, and cumulative interest for any year.
- **Extra Monthly Principal**: Inside the **Loan Amortization** card, enter an optional extra monthly dollar amount toward principal and select **Apply** to compare interest saved, time saved, accelerated balance, and earlier PMI drop-off without changing your base qualifying payment or maximum home price. Select **Clear** to return to the baseline schedule.
- **Amortization Schedule**: Expand the collapsible table at the bottom of the **Loan Amortization** card to view **Yearly** or **Monthly** principal, interest, ending balance, and equity rows. When extra principal is active, switch between **With Extra** and **Baseline**.

### Allowed Inputs

- **Numeric fields**: Enter digits (`0`-`9`) and an optional decimal point (pasted `$` signs and commas are stripped automatically). Leaving a default-backed field blank uses its placeholder default value. When Down Payment is in `%` mode, enter a value from `0` to `100`. When selling a home, enter an **Expected Sale Price** (`Selling Costs` accepts `0` to `100%`; `Buyer Closing Costs` must be below `100%`).

### Inputs

Mode-specific primary input (defaults apply when left blank):

- **Desired Monthly Payment** in **Find Home Price** mode (default `$3000/mo`)
- **Home Price** in **Find Monthly Payment** mode (default `$425000`)

Shared loan assumptions (persist when switching modes):

- Loan Type (`Conventional` or `VA`, default `Conventional`)
- Down Payment (default `$0` in `$` mode, or `0%` in `%` mode)
- Interest Rate (default `6.125%`)
- Loan Term (`30` or `15` years, default `30`)
- Expected HOA fee (default `$350/mo`)
- Property Tax Rate (default `0.74%/yr`)
- Private Mortgage Insurance (PMI, default `0.00%`; disabled and set to `0` for VA loans)
- Homeowner's Insurance (default `0.74%/yr`)

Optional current-home sale inputs (shown when **Selling a current home?** is enabled):

- Expected Sale Price (required when selling is enabled)
- Mortgage Payoff (default `$0`)
- Current Payment (optional monthly total `PITI + HOA`; leave blank to omit the monthly change badge)
- Selling Costs (default `7%` of sale price for agent fees, seller closing costs, and prep)
- Buyer Closing Costs (default `3%` of new home price for lender, title, escrow, and prepaids)
- Cash to Keep (default `$0` reserve held back from proceeds for moving costs or emergencies)
- Additional Cash (default `$0` extra savings brought toward closing)

## Step-by-Step Guide

1. Open Affordable. The **Calculator** view loads in **Find Home Price** mode with Loan Type set to **Conventional**, Down Payment set to `$`, and default assumptions pre-calculated in place.
2. Select **Find Home Price** to estimate maximum home price from a monthly budget, or **Find Monthly Payment** to estimate monthly cost from a home price.
3. Choose **Conventional** or **VA** for Loan Type, then enter your desired monthly payment or home price along with your down payment (choosing `$` or `%`), interest rate, loan term, HOA fee, property tax rate, PMI rate (for conventional loans), and homeowner's insurance rate, or leave fields blank to use defaults.
4. Select **Calculate**. The summary panel updates smoothly in place with your headline estimate, down payment percentage or dollar amount, proportional monthly cost bar, total loan cost, principal, interest, and lifetime principal-versus-interest bar. On conventional loans with less than 20% down and `0%` PMI, an inline PMI notice swaps into the summary footer with a one-click **Use VA Loan** action and a dismiss button.
5. Review the **Loan Amortization** card below the workspace for any financed loan. Inspect individual years on the graph, review key milestones (including 80% and 78% LTV PMI drop-off dates beneath the chart when conventional PMI is active), optionally apply an **Extra Monthly Principal** payment, or expand **Amortization Schedule** to browse **Yearly** and **Monthly** rows.
6. Select **Reset** to clear all inputs and start over in the active mode, loan type, and down payment unit.
7. Select **Guide** to open this user guide inside the application.

## FAQ

### What is Affordable?

Affordable helps you plan a mortgage from either a target monthly budget or a target home price. By combining principal and interest, property taxes, homeowner's insurance, HOA fees, and PMI, it estimates:

- Maximum house price (or estimated monthly payment)
- Proportional monthly payment breakdown (`P&I`, `Tax`, `Insurance`, `HOA`, `PMI`)
- Total loan cost, loan principal, total interest, and principal-versus-interest share
- Loan amortization balance and equity curve, payoff milestones (including conventional 80% and 78% LTV PMI drop-off when PMI is active), extra monthly principal savings, and yearly or monthly amortization schedules

### What information do I need?

- **Desired Monthly Payment**: Maximum monthly housing payment you want to spend (**Find Home Price** mode).
- **Home Price**: Purchase price of the home (**Find Monthly Payment** mode).
- **Down Payment**: Upfront cash payment applied toward the purchase price, entered as a dollar amount (`$`) or a percentage of the home price (`%`).
- **Interest Rate**: Annual percentage rate on the mortgage loan.
- **Loan Term**: Repayment period (`15` or `30` years).
- **Property Tax Rate**: Annual property tax percentage for the home's location.
- **Homeowner's Insurance**: Annual insurance rate as a percentage of home price.
- **Expected HOA Fee (optional)**: Monthly homeowners association fee.
- **Private Mortgage Insurance (optional)**: Annual PMI percentage, typically charged when the down payment is below 20 percent.

### How does "Selling a current home?" work?

Turn on **Selling a current home?** to connect your existing home equity to your next purchase in either **Find Home Price** or **Find Monthly Payment** mode:

- **Net Sale Proceeds**: `Expected Sale Price - Mortgage Payoff - Selling Costs`. Negative proceeds are preserved when payoff and selling costs exceed the sale price so an underwater sale is never hidden.
- **Cash to Close**: `Down Payment + Buyer Closing Costs`. By default (**Use proceeds** checked), Affordable rolls your net proceeds plus any **Additional Cash**, minus **Cash to Keep** and **Buyer Closing Costs**, directly into your down payment. In **Find Home Price** mode, buyer closing costs scale simultaneously with the estimated purchase price.
- **Custom Down Payment Target**: Uncheck **Use proceeds** to test a specific `$` or `%` down payment (for example, `20%` down to avoid PMI). The summary panel shows whether you have cash left over, a reserve shortfall, or a cash shortfall at closing (along with a one-click **Use Sale Proceeds** action when short).
- **Stay vs. Move Snapshot**: Entering your **Current Payment** adds your monthly and annual payment change directly under the headline figure, alongside total round-trip switching costs, mortgage balance shift, equity shift, and a cash-flow break-even timeline when your new monthly payment is lower than your current one.

### What are typical selling costs and buyer closing costs?

Home sellers commonly spend **6% to 9%** of the sale price on real estate agent commissions, transfer taxes, title and escrow fees, concessions, or prep repairs (default `7%`). Home buyers commonly spend **2% to 5%** of the purchase price on loan origination, appraisal, title, escrow, and prepaids (default `3%`). Both percentages are editable (enter `0` to exclude them) and are itemized in the summary panel.

### How accurate are mortgage calculators?

Mortgage calculators produce planning estimates, not exact lender quotes. Property tax assessments, insurance rates, adjustable-rate changes, capital gains taxes, bridge loans or temporary dual-mortgage overlap, utilities, and home maintenance are not captured here. Consult a licensed lender, tax professional, or financial advisor before making financing decisions.

### What is Private Mortgage Insurance (PMI)?

Lenders often require PMI on conventional loans when a buyer puts down less than 20 percent (loan-to-value ratio above 80 percent). National averages typically range from 0.19% to 2.25% of the loan amount per year, depending on loan size and credit score. Once your loan-to-value ratio drops below 80 percent, you can usually request PMI removal. VA loans do not require PMI, so selecting **VA** disables PMI and suppresses the inline PMI notice.

### Does Affordable include the VA funding fee?

No. VA funding fees depend on first or subsequent use, down payment tier, whether the fee is financed, and disability or service exemptions. Affordable models VA loans without PMI and excludes upfront loan fees, consistent with other closing costs.

### What is an HOA fee?

Homeowners associations (HOAs) maintain shared amenities and common areas and enforce community rules. If a home is inside an HOA, membership and dues are mandatory. Fees vary by location, property type, and amenities.

### What are property taxes?

Local governments levy property taxes annually or semi-annually to fund public schools, emergency services, libraries, and infrastructure. Typical state effective rates range from 0.31% to 1.64%. For example, a 0.5% annual tax rate on a $200,000 home equals $1,000 per year.

Reference state tables at https://www.tax-rates.org/taxtables/property-tax-by-state.

## Additional Considerations

- **Further expenses**: Buy-only mode excludes closing costs; sell-and-buy mode estimates selling and buyer closing costs as editable percentages. Both modes exclude capital gains taxes, bridge loans, moving costs, and ongoing maintenance.
- **Input accuracy**: Output estimates depend on accurate, current rate assumptions.
- **Financial decisions**: Do not base purchase decisions solely on calculator output. Seek qualified professional advice for your situation.
- **Responsibility**: Developers and contributors are not responsible for inaccuracies or decisions made from these estimates.

## Disclaimer

- **Estimates only**: Figures are estimates and do not constitute financial advice.
- **No guarantee of loan approval**: Using Affordable does not guarantee financing approval.
- **Illustrative rates**: Default rates are illustrative only and may not reflect current market rates.

## Acknowledgements

Original contributors:

- Jose (Joey) Garcia
- Zaria Gibbs
- Randy Shreeves
- Josh Voyles

## License

Affordable is licensed under the GNU General Public License v3.0 (GPL-3.0). See the `LICENSE` file in the repository root for full terms.
