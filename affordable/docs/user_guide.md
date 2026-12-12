# Affordable User Guide

## Introduction

Most mortgage calculators start with a house price and work backward to a payment. Affordable starts with the monthly payment you want to pay and estimates the maximum house price that fits your budget. It also reports estimated total loan cost, principal, and interest.

## About Affordable

Affordable is a Python mortgage affordability calculator built with Python's standard library. It runs a local server on your machine and opens in your web browser with no external packages required. Enter your target monthly housing budget and loan assumptions, then select **Calculate** to see your estimated maximum home price, down payment percentage, total loan cost, principal, and total interest.

## Usage

### Controls

- **Calculator**: Open the home affordability calculator.
- **Guide**: Open this user guide.
- **Quit**: Exit the application.
- **Reset**: Clear all inputs and reset results to `$0`.
- **Calculate**: Compute maximum house price and loan totals from your inputs.

### Allowed Inputs

- **Numeric fields**: Enter digits (`0`-`9`) and an optional decimal point. Leaving a field blank uses its placeholder default value.

### Inputs

Required assumptions (defaults apply when left blank):

- Desired Monthly Payment (default `$3000`)
- Down Payment (default `$85000`)
- Interest Rate (default `6.125%`)
- Loan Term (`30` or `15` years, default `30`)
- Property Tax Rate (default `0.74%/yr`)
- Homeowner's Insurance (default `0.74%/yr`)

Optional inputs:

- Expected HOA fee (default `$350/mo`)
- Private Mortgage Insurance (PMI, default `0.00%`)

## Step-by-Step Guide

1. Open Affordable. The **Calculator** view loads by default.
2. Enter your desired monthly payment. This should represent the maximum monthly amount you want to spend on housing expenses (often kept at or below 28 percent of gross monthly income).
3. Enter your down payment, interest rate, loan term, HOA fee, property tax rate, PMI rate, and homeowner's insurance rate, or leave fields blank to use defaults.
4. Select **Calculate**. The header updates with your estimated maximum house price, down payment percentage, total loan cost, principal, and interest.
5. Select **Reset** to clear all inputs and start over.
6. Select **Guide** to open this user guide inside the application.
7. Select **Quit** when you finish.

## FAQ

### What is Affordable?

Affordable estimates how much house you can buy based on a target monthly payment. By combining your monthly budget with down payment, interest rate, loan term, property taxes, homeowner's insurance, HOA fees, and PMI, it estimates:

- Maximum house price
- Total loan cost (principal plus interest)
- Loan principal and total interest

### What information do I need?

- **Desired Monthly Payment**: Maximum monthly housing payment you want to spend.
- **Down Payment**: Upfront cash payment applied toward the purchase price.
- **Interest Rate**: Annual percentage rate on the mortgage loan.
- **Loan Term**: Repayment period (`15` or `30` years).
- **Property Tax Rate**: Annual property tax percentage for the home's location.
- **Homeowner's Insurance**: Annual insurance rate as a percentage of home price.
- **Expected HOA Fee (optional)**: Monthly homeowners association fee.
- **Private Mortgage Insurance (optional)**: Annual PMI percentage, typically charged when the down payment is below 20 percent.

### How accurate are mortgage calculators?

Mortgage calculators produce planning estimates, not exact lender quotes. Property tax assessments, insurance rates, adjustable-rate changes, closing costs, utilities, and home maintenance are not fully captured here. Consult a licensed lender or financial advisor before making financing decisions.

### What is Private Mortgage Insurance (PMI)?

Lenders often require PMI when a buyer puts down less than 20 percent (loan-to-value ratio above 80 percent). National averages typically range from 0.19% to 2.25% of the loan amount per year, depending on loan size and credit score. Once your loan-to-value ratio drops below 80 percent, you can usually request PMI removal.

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
