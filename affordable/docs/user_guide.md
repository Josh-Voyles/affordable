# Affordable User Guide

## Introduction

Affordable is a dual-mode mortgage calculator built with Python's standard library. Switch between **Find Home Price** (start from a target monthly housing budget to estimate the maximum home price) and **Find Monthly Payment** (start from a home price to estimate your monthly payment). Both modes show a monthly cost breakdown alongside total loan cost, principal, and interest.

## About Affordable

Affordable runs a local server on your machine and opens in your web browser with no external packages required. Choose a mode at the top of the calculator card, enter your target monthly payment or home price along with loan assumptions, and select **Calculate**. The header displays your estimate, monthly breakdown (`P&I`, `Tax`, `Insurance`, `HOA`, `PMI`), complementary down payment summary (percentage in `$` mode or dollar amount in `%` mode), total loan cost, principal, and total interest.

## Usage

### Controls

- **Calculator**: Open the mortgage calculator.
- **Guide**: Open this user guide.
- **Quit**: Exit the application.
- **Find Home Price / Find Monthly Payment**: Switch between reverse affordability mode and standard monthly payment mode while keeping shared loan inputs, your selected loan type, and your selected down payment unit.
- **Loan Type `Conventional` / `VA` toggle**: Switch between a conventional loan and a VA loan. Selecting **VA** disables the PMI input (preserving any entered conventional PMI rate if you switch back) and suppresses PMI charges and PMI notices.
- **Down Payment `$` / `%` toggle**: Switch between entering a fixed dollar down payment or a percentage of the home price. Each unit keeps its own draft value while you compare options.
- **Reset**: Clear all inputs, reset results to `$0`, and stay in the active mode, loan type, and down payment unit.
- **Calculate**: Compute your home price or monthly payment estimate and loan totals.

### Allowed Inputs

- **Numeric fields**: Enter digits (`0`-`9`) and an optional decimal point. Leaving a field blank uses its placeholder default value. When Down Payment is in `%` mode, enter a value from `0` to `100`.

### Inputs

Mode-specific primary input (defaults apply when left blank):

- **Desired Monthly Payment** in **Find Home Price** mode (default `$3000/mo`)
- **Home Price** in **Find Monthly Payment** mode (default `$425000`)

Shared loan assumptions (persist when switching modes):

- Loan Type (`Conventional` or `VA`, default `Conventional`)
- Down Payment (default `$85000` in `$` mode, or `20%` in `%` mode)
- Interest Rate (default `6.125%`)
- Loan Term (`30` or `15` years, default `30`)
- Expected HOA fee (default `$350/mo`)
- Property Tax Rate (default `0.74%/yr`)
- Private Mortgage Insurance (PMI, default `0.00%`; disabled and set to `0` for VA loans)
- Homeowner's Insurance (default `0.74%/yr`)

## Step-by-Step Guide

1. Open Affordable. The **Calculator** view loads in **Find Home Price** mode with Loan Type set to **Conventional** and Down Payment set to `$` by default.
2. Select **Find Home Price** to estimate maximum home price from a monthly budget, or **Find Monthly Payment** to estimate monthly cost from a home price.
3. Choose **Conventional** or **VA** for Loan Type, then enter your desired monthly payment or home price along with your down payment (choosing `$` or `%`), interest rate, loan term, HOA fee, property tax rate, PMI rate (for conventional loans), and homeowner's insurance rate, or leave fields blank to use defaults.
4. Select **Calculate**. The header updates with your headline estimate, down payment percentage or dollar amount, monthly cost breakdown, total loan cost, principal, and interest. On conventional loans with less than 20% down and `0%` PMI, an inline PMI notice appears above the form with a quick **Use VA Loan** action and a dismiss button.
5. Select **Reset** to clear all inputs and start over in the active mode, loan type, and down payment unit.
6. Select **Guide** to open this user guide inside the application.
7. Select **Quit** when you finish.

## FAQ

### What is Affordable?

Affordable helps you plan a mortgage from either a target monthly budget or a target home price. By combining principal and interest, property taxes, homeowner's insurance, HOA fees, and PMI, it estimates:

- Maximum house price (or estimated monthly payment)
- Monthly payment breakdown (`P&I`, `Tax`, `Insurance`, `HOA`, `PMI`)
- Total loan cost (principal plus interest)
- Loan principal and total interest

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

### How accurate are mortgage calculators?

Mortgage calculators produce planning estimates, not exact lender quotes. Property tax assessments, insurance rates, adjustable-rate changes, closing costs, utilities, and home maintenance are not fully captured here. Consult a licensed lender or financial advisor before making financing decisions.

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

- **Further expenses**: Affordable does not include appraisal fees, title searches, closing costs, or ongoing maintenance.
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
