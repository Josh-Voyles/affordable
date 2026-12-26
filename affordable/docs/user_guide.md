# Affordable User Guide

## Introduction

Affordable is a dual-mode mortgage calculator built with Python's standard library. Switch between **Find Home Price** (start from a target monthly housing budget to estimate the maximum home price) and **Find Monthly Payment** (start from a home price to estimate your monthly payment). If you already own a home, turn on **Selling a current home?** to estimate net sale proceeds, cash to close, cash left over or shortfall, and your monthly payment change. Both modes also show a proportional monthly cost bar, lifetime loan totals, an interactive loan amortization graph, an extra monthly principal simulator, and a collapsible amortization schedule.

## About Affordable

Affordable runs in your browser with a local Python server. Choose a mode, enter your monthly budget or home price, and select **Calculate**. The summary shows your down payment, **Est. Cash to Close**, monthly costs, and lifetime principal and interest (P&I). The **Loan Amortization** card shows your balance, equity, and payoff milestones. You can compare extra principal payments or expand the **Amortization Schedule**.

## Usage

### Controls

- **Calculator**: Open the mortgage calculator.
- **Guide**: Open this user guide.
- **Find Home Price / Find Monthly Payment**: Switch between reverse affordability mode and standard monthly payment mode while keeping shared loan inputs, your current home sale inputs, your selected loan type, and your selected unit toggles. After an estimate appears, use the inline **Open ... in Find Monthly Payment** or **Open ... in Find Home Price** link to carry that price or monthly payment directly into the other mode.
- **Selling a current home? toggle**: Reveal optional current-home sale fields (sale price, mortgage payoff, selling costs, current monthly payment, cash to keep in reserve, and additional cash). Turning it off preserves your entered sale values if you turn it back on.
- **Use proceeds checkbox** (when selling a home): Automatically rolls available net sale proceeds (after selling costs, buyer closing costs, and any cash reserve) into your down payment. Uncheck it to enter a fixed `$` or `%` down payment target (such as `20%`) and see the exact cash left over or shortfall.
- **Loan Type**: Choose **Conventional**, **VA**, or **FHA**. Only conventional loans use the private mortgage insurance (PMI) field. Affordable restores your PMI entry when you switch back.
- **Down Payment `$` / `%` toggle**: Switch between entering a fixed dollar down payment or a percentage of the home price. Each unit keeps its own draft value while you compare options.
- **Property Tax and Homeowner's Insurance `$/yr` / `%/yr` toggles**: Switch either field between an annual percentage of the home price (`%/yr`, default `0.74`) and an exact annual dollar amount (`$/yr`, default `$0` if blank). Each unit keeps its own draft value.
- **Reset**: Clear your inputs and results while keeping the active mode, loan type, and selected unit toggles. Select **Calculate** again to resume automatic updates.
- **Calculate**: Select once to get your first estimate. After that, changing a number or setting automatically updates the estimate, cost breakdown, and amortization schedule.
- **Loan Amortization graph**: Hover, tap, or use the left and right arrow keys (`Home` and `End` jump to Year 0 or payoff) to inspect remaining balance, equity, and cumulative interest for any year.
- **Extra Monthly Principal**: After calculating a financed loan, enter an extra monthly amount to compare interest savings, payoff dates, loan balances, and PMI drop-off dates. The comparison updates automatically. Your base qualifying payment and maximum home price stay the same. Select **Clear** to return to the baseline schedule.
- **Amortization Schedule**: Expand the collapsible table at the bottom of the **Loan Amortization** card to view **Yearly** or **Monthly** principal, interest, ending balance, and equity rows. When extra principal is active, switch between **With Extra** and **Baseline**.

### Allowed Inputs

- **Numeric fields**: Enter digits (`0`-`9`) and an optional decimal point. Affordable removes pasted dollar signs and commas. Blank fields use the displayed defaults. Down payment percentages range from 0% to 100%, with a 3.5% minimum for FHA. **Buyer Closing Costs** accepts 0% to below 100%. When selling a home, enter an **Expected Sale Price**. **Selling Costs** accepts 0% to 100%.

### Inputs

Mode-specific primary input (defaults apply when left blank):

- **Desired Monthly Payment** in **Find Home Price** mode (default `$3000/mo`)
- **Home Price** in **Find Monthly Payment** mode (default `$425000`)

Shared loan assumptions (persist when switching modes):

- Loan Type (`Conventional`, `VA`, or `FHA`, default `Conventional`)
- VA only: **First use** and **Finance fee** are checked by default.
- Down Payment (default 3.5% for FHA and zero for other loans, unless you use sale proceeds)
- Interest Rate (default `6.125%`)
- Loan Term (`30` or `15` years, default `30`)
- Property Tax (default `0.74%/yr`, or switch to `$/yr` to enter an annual dollar bill; blank in `$/yr` defaults to `$0/yr`)
- Homeowner's Insurance (default `0.74%/yr`, or switch to `$/yr` to enter an annual dollar quote; blank in `$/yr` defaults to `$0/yr`)
- Expected HOA fee (default `$350/mo`)
- Private Mortgage Insurance (PMI, default `0.00%` for conventional loans, disabled for VA and FHA)
- Buyer Closing Costs (default `3%` of purchase price for lender, title, escrow, and prepaids; enter `0` to exclude)

Optional current-home sale inputs (shown when **Selling a current home?** is enabled):

- Expected Sale Price (required when selling is enabled)
- Mortgage Payoff (default `$0`)
- Selling Costs (default `7%` of sale price for agent fees, seller closing costs, and prep)
- Current Payment (optional monthly total `PITI + HOA`; leave blank to omit the monthly change badge)
- Cash to Keep (default `$0` reserve held back from proceeds for moving costs or emergencies)
- Additional Cash (default `$0` extra savings brought toward closing)

## Step-by-Step Guide

1. Open Affordable. The calculator starts in **Find Home Price** mode with a **Conventional** loan and a down payment in dollars. Results stay empty until you select **Calculate**.
2. Select **Find Home Price** to estimate maximum home price from a monthly budget, or **Find Monthly Payment** to estimate monthly cost from a home price.
3. Choose **Conventional**, **VA**, or **FHA**. Enter your budget or price, down payment, and loan assumptions. Leave fields blank to use the defaults.
4. Select **Calculate**. Review **Est. Cash to Close**, the monthly breakdown, and **Total P&I**. For FHA purchases, check the upfront premium and monthly mortgage insurance premium (MIP). For conventional loans below 20% down with 0% PMI, review the PMI notice.
5. Review the **Loan Amortization** card below the workspace for any financed loan. Inspect individual years on the graph, review key milestones (including 80% and 78% LTV PMI drop-off dates beneath the chart when conventional PMI is active), optionally apply an **Extra Monthly Principal** payment, or expand **Amortization Schedule** to browse **Yearly** and **Monthly** rows.
6. Select **Reset** to clear all inputs and start over in the active mode, loan type, and selected unit toggles.
7. Select **Guide** to open this user guide inside the application.

## FAQ

### What is Affordable?

Affordable estimates these costs and balances for a monthly budget or home price:

- Maximum house price (or estimated monthly payment)
- Estimated upfront cash to close (down payment, buyer closing costs, and any VA funding fee paid at closing)
- Proportional monthly payment breakdown (`P&I`, `Tax`, `Insurance`, `HOA`, and either `PMI` or `FHA MIP` when applicable)
- Total P&I, loan principal, total interest, and principal-versus-interest share
- Loan amortization balance and equity curve, payoff milestones (including conventional 80% and 78% LTV PMI drop-off when PMI is active), extra monthly principal savings, and yearly or monthly amortization schedules

### What information do I need?

- **Desired Monthly Payment**: Maximum monthly housing payment you want to spend (**Find Home Price** mode).
- **Home Price**: Purchase price of the home (**Find Monthly Payment** mode).
- **Down Payment**: Upfront cash payment applied toward the purchase price, entered as a dollar amount (`$`) or a percentage of the home price (`%`).
- **Interest Rate**: Annual note interest rate on the mortgage loan. Enter the note interest rate rather than the APR, which folds upfront lender fees into an annualized comparison rate.
- **Loan Term**: Repayment period (`15` or `30` years).
- **Property Tax**: Annual property tax entered as a percentage of home price (`%/yr`) or an annual dollar amount (`$/yr`, divided by 12 for monthly payments). In **Find Home Price** mode, a fixed dollar tax stays constant across solved prices and does not model post-sale tax reassessment.
- **Homeowner's Insurance**: Annual insurance cost entered as a percentage of home price (`%/yr`) or an annual dollar quote (`$/yr`, divided by 12 for monthly payments).
- **Expected HOA Fee (optional)**: Monthly homeowners association fee. Mortgage lenders usually bill principal, interest, tax, and insurance together while the HOA bills its dues separately; Affordable includes HOA dues so your total monthly housing cost is visible in one place.
- **Private Mortgage Insurance (optional)**: Annual PMI percentage, typically charged when the down payment is below 20 percent.
- **Buyer Closing Costs**: Estimated buyer settlement expenses as a percentage of the purchase price (default `3%`, enter `0` to exclude). Exclude the VA funding fee and FHA upfront MIP because Affordable calculates those separately.

### How does "Selling a current home?" work?

Turn on **Selling a current home?** to connect your existing home equity to your next purchase in either **Find Home Price** or **Find Monthly Payment** mode:

- **Net Sale Proceeds**: `Expected Sale Price - Mortgage Payoff - Selling Costs`. Negative proceeds are preserved when payoff and selling costs exceed the sale price so an underwater sale is never hidden.
- **Cash to Close** includes the down payment, buyer closing costs, and any VA funding fee you pay at closing. With **Use proceeds** checked, Affordable sets aside your cash reserve and closing expenses before applying the remaining cash to your down payment.
- **Custom Down Payment Target**: Uncheck **Use proceeds** to test a specific `$` or `%` down payment (for example, `20%` down to avoid PMI). The summary panel shows whether you have cash left over, a reserve shortfall, or a cash shortfall at closing (along with a one-click **Use Sale Proceeds** action when short).
- **Stay vs. Move Snapshot**: Entering your **Current Payment** adds your monthly and annual payment change directly under the headline figure, alongside total round-trip switching costs, mortgage balance shift, equity shift, and a cash-flow break-even timeline when your new monthly payment is lower than your current one. Because aggregate buyer closing costs often include prepaid interest and initial escrow deposits (not purely unrecoverable fees), the estimated break-even period may be slightly conservative.

### What are typical selling costs, buyer closing costs, and Cash to Close?

Home sellers commonly spend **6% to 9%** of the sale price on real estate agent commissions, transfer taxes, title and escrow fees, concessions, or prep repairs (default `7%`).

Home buyers commonly spend **2% to 5%** of the purchase price on closing costs. Affordable defaults to **3%** as a midpoint planning estimate and lets you enter `0` to exclude closing costs. **Buyer Closing Costs** does not change your loan principal or monthly payment in buy-only mode.

**Est. Cash to Close** combines your down payment, estimated buyer closing costs, and any VA funding fee paid upfront at closing. Financed upfront fees (a financed VA funding fee or whole-dollar FHA upfront MIP) are rolled into your mortgage principal rather than added to cash to close.

That percentage estimate bundles many line-item expenses that Affordable intentionally does not split into separate inputs:

- Loan origination, underwriting, appraisal, inspection, and credit report fees
- Title searches, title insurance, recording fees, transfer taxes, and optional discount points
- Prepaid mortgage interest, prepaid homeowner's insurance, and initial escrow deposits
- One-time HOA or condo fees such as capital contributions, questionnaires, or assessments

When you receive a **Loan Estimate** or **Closing Disclosure** from a lender, your actual closing-day wire can differ for three common reasons:

- **Earnest money already paid**: An earnest money deposit counts toward your total cash required and lowers the remaining amount due at closing, without reducing total purchase cost.
- **Seller and lender credits**: Lender-approved seller or lender credits can offset allowable closing costs up to loan-program concession limits, though they cannot fund a minimum down payment or become cash back. Avoid double-counting lender credits already subtracted from a quoted closing-cost total. To model partial seller help roughly, lower **Buyer Closing Costs** (for example, from `3%` to `1%` or `0%`).
- **Prorations and reimbursements**: Property tax prorations, HOA adjustments, or fees already paid outside closing adjust your final settlement statement.

### How accurate are mortgage calculators?

Mortgage calculators produce planning estimates, not exact lender quotes. Property tax assessments, insurance rates, adjustable-rate changes, capital gains taxes, bridge loans or temporary dual-mortgage overlap, utilities, and home maintenance are not captured here. Consult a licensed lender, tax professional, or financial advisor before making financing decisions.

### What is Private Mortgage Insurance (PMI)?

Lenders typically require PMI on conventional loans when a buyer puts down less than 20 percent (loan-to-value ratio above 80 percent). Annual PMI rates depend on your down payment (LTV), credit score, and loan term (`30-year` vs. `15-year`). Typical annual rates (~740 credit midpoint; 680–760+ credit range) are:

- **15% to below 20% down**: about `0.20%` on a 30-year loan (`0.19%`–`0.32%` for 680–760+ credit), or `0.19%` on a 15-year loan (`0.17%`–`0.27%`).
- **10% to below 15% down**: about `0.41%` on a 30-year loan (`0.30%`–`0.73%`), or `0.27%` on a 15-year loan (`0.22%`–`0.46%`).
- **5% to below 10% down**: about `0.59%` on a 30-year loan (`0.41%`–`1.08%`), or `0.42%` on a 15-year loan (`0.30%`–`0.75%`).
- **3% to below 5% down**: about `0.75%` on a 30-year loan (`0.55%`–`1.40%`), or `0.53%` on a 15-year loan (`0.40%`–`1.01%`).

Standard conventional loans generally require at least 3% down, and credit scores below 680 can exceed these ranges (up to roughly `2.35%` at 3% down, where an **FHA** loan may compare favorably). Selecting **Calculate** with `0%` PMI below 20% down shows the matching rate guidance with a one-click **Use X.XX% PMI** action in the summary notice. Once your loan-to-value ratio drops to 80 percent, you can usually request PMI removal. VA loans do not require PMI, so selecting **VA** disables PMI and suppresses the inline PMI notice.

### How does Affordable estimate an FHA purchase?

The estimate assumes an owner-occupied purchase, a price equal to the adjusted value, and eligibility for maximum financing. Maximum financing generally requires a credit score of at least 580. Scores of 500 to 579 generally require 10% down. Affordable does not check credit, underwriting requirements, or [FHA loan limits by county](https://entp.hud.gov/idapp/html/hicostlook.cfm).

Leave **Down Payment** blank for 3.5% down or enter a larger amount. With **Use proceeds** checked, Affordable uses the cash available after costs and reserves. **Find Home Price** limits the price to what your monthly budget and available down payment dollars support. A custom down payment can still leave a cash shortfall on the sale.

Affordable rounds the base loan down to whole dollars. The difference between the price and the base loan is your down payment. The [upfront MIP](https://www.hud.gov/hud-partners/housing-upfront-late-charges) is 1.75% of the base loan, truncated to cents. Affordable finances the whole dollars and shows any remaining cents separately. Add those cents to the whole-dollar **Cash to Close** estimate.

For example, a $400,000 home with $14,000 down has a $386,000 base loan. Financing $6,755 of upfront MIP raises the principal to $392,755, so starting equity is $7,245. At 6% over 30 years, monthly P&I is $2,354.76 and first-year MIP is $175.93 per month. The monthly payment rounds to $2,531 before taxes, homeowner's insurance, or HOA fees.

The annual MIP rate depends on the original base loan, the loan term, and the original loan-to-value ratio (LTV). LTV is the base loan divided by the price. The $726,200 threshold separates premium rates. It does not cap the loan. At 90% LTV or below, MIP lasts up to 11 years. Above 90%, it lasts for the loan term. Reaching 20% equity later does not cancel FHA MIP. See [HUD Handbook 4000.1, Section II.A.2 and Appendix 1.0](https://www.hud.gov/sites/default/files/Housing/documents/40001-hsgh-Update-18.pdf) (August 12, 2026).

Both modes use the first year's monthly MIP. Affordable [recalculates the monthly premium each year](https://www.hud.gov/hud-partners/housing-premium-calculation) using the average of 12 beginning-of-month balances on the original payment schedule. **Loan Amortization** shows the sum of those monthly premiums separately from **Total P&I**. Extra principal payments can shorten the premium period by paying off the loan early.

### How does Affordable calculate the VA funding fee?

Select **VA**. If you've used a VA home loan before, uncheck **First use**. Leave it checked if your only prior VA purchase was a manufactured home. Ask your lender if you're unsure.

Affordable applies the [VA purchase rates effective April 7, 2023](https://www.va.gov/housing-assistance/home-loans/funding-fee-and-closing-costs/) to the base loan (price minus down payment). The rate depends on your down payment as a share of the purchase price, before rounding.

- Below 5% down, the fee is 2.15% for first use or 3.3% for subsequent use.
- From 5% to less than 10% down, the fee is 1.5% for either use.
- At 10% down or more, the fee is 1.25% for either use.

For example, a $200,000 purchase with $10,000 down has a $190,000 base loan and a $2,850 funding fee.

- Leave **Finance fee** checked to roll the fee into your $192,850 mortgage. You pay interest on the fee, and your starting equity is $7,150.
- Uncheck **Finance fee** to pay at closing. You borrow $190,000 and bring $12,850 plus other closing costs.
- Check **Fee exempt** if you qualify. You borrow $190,000 and bring $10,000 plus other closing costs. The other two boxes stay disabled until you uncheck it.

If you receive VA compensation for a service-connected disability, you qualify for an exemption. You also qualify if you're eligible for that compensation but receive retirement or active-duty pay instead. Other exemptions cover surviving spouses receiving Dependency and Indemnity Compensation, certain pre-discharge ratings, and active-duty Purple Heart recipients who provide evidence by closing. Confirm your status with your lender and review the [VA exemption and refund rules](https://www.va.gov/housing-assistance/home-loans/funding-fee-and-closing-costs/). A pending disability claim alone doesn't establish an exemption.

Leave the fee out of **Buyer Closing Costs**. Affordable counts it once in **Est. Cash to Close** (when paid upfront) and in sell-and-buy switching costs. The cash-flow break-even estimate uses only costs you pay upfront because your monthly payment already includes any financed fee.

With **Use proceeds** checked, paying the fee at closing leaves less cash for the down payment and can change your fee rate. Both calculator modes account for that change.

### What is an HOA fee?

Homeowners associations (HOAs) maintain shared amenities and common areas and enforce community rules. If a home is inside an HOA, membership and dues are mandatory. Fees vary by location, property type, and amenities.

### What are property taxes?

Local governments levy property taxes annually or semi-annually to fund public schools, emergency services, libraries, and infrastructure. Typical state effective rates range from 0.31% to 1.64%. For example, a 0.5% annual tax rate on a $200,000 home equals $1,000 per year.

Reference state tables at https://www.tax-rates.org/taxtables/property-tax-by-state.

## Additional Considerations

- **Further expenses**: Both buy-only and sell-and-buy modes estimate buyer closing costs as an editable percentage of purchase price. Settlement-level adjustments (such as earnest money timing, credits, and tax prorations), capital gains taxes, bridge loans, moving costs, and ongoing maintenance are not modeled separately.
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
