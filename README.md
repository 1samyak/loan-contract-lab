# Loan Contract Lab

A repayment engine should not hide its assumptions behind a single EMI number. This reference library turns a deliberately small fixed-rate contract into a dated, inspectable repayment schedule. It is designed for developers testing calendar, accrual and rounding logic, not for obtaining a quote or deciding whether to borrow.

Run against the included synthetic fixtures, without a server or third-party dependencies:

```sh
python -m loan_contract_lab examples/eom-leap.json
python -m loan_contract_lab examples/fixed-payment.json --compact
python -m unittest discover -s tests -v
```

Python 3.11+. If setuptools 77+ is available, install from this checkout using `python -m pip install .` and run `loan-contract-lab examples/eom-leap.json`. No package-index release is implied.

## Work through a date boundary

The first example opens at 30,000 minor units on January 31, 2024; annual rate 1,200 basis points, equal principal over three months, actual/365 fixed accrual, round half-even. Each interest line is opening balance × 0.12 × elapsed days / 365.

| Due date | Days | Opening | Interest | Principal | Closing |
|---|---:|---:|---:|---:|---:|
| 2024-02-29 | 29 | 30,000 | 286 | 10,000 | 20,000 |
| 2024-03-31 | 31 | 20,000 | 204 | 10,000 | 10,000 |
| 2024-04-30 | 30 | 10,000 | 99 | 10,000 | 0 |

Total interest is 589 minor units, not the result of rounding aggregate unrounded interest. The fixed denominator remains 365 even in a leap year. The trace includes exact reduced rational interest before rounding; no binary floating-point or context-dependent Decimal operations are involved.

The second example uses monthly-12 accrual at 12% annual, opening 10,000 minor units, fixed regular payment 3,400. Interest is 100, 67, 34 and final payment is 3,401. The contractual final true-up is explicit, not silently forced to the regular installment.

## Contract vocabulary (version 1)

All fields are required; extra fields are refused. See fixtures for JSON.

- `principal_minor`: positive integer, up to 10^15; no floats or implicit currency conversion. `currency`: three uppercase letters, descriptive only. `minor_scale`: caller-specified integer 0–6, not a currency registry.
- `annual_rate_bps`: integer 0–100,000; 1 basis point = 0.01 percentage point. Rate is fixed, nominal and nonnegative.
- `origination_date`: ISO Gregorian date; `periods`: 1–360 monthly periods. `date_policy`: `anchor_day` clips the original day in short months, then restores it; `end_of_month` requires month-end origination and always uses month ends. No business-day adjustments or holidays.
- `day_count`: `actual_365_fixed` (days/365), `actual_360` (days/360), or `monthly_12` (1/12 independent of actual days). Date differences count elapsed days between consecutive boundaries. No accrual before origination.
- `rounding`: `half_even` or `half_up`, once per period to integer minor units. Interest is not capitalized. The payment reduces opening principal only after interest accrual.
- `payment_policy`: `equal_principal` (floor principal/periods each non-final period, remaining balance in final period; `installment_minor` must be null); or `fixed_installment_final_trueup` (non-final payments equal positive integer `installment_minor`, every non-final payment must reduce but not retire principal; final payment is entire remaining balance plus accrued interest). A potentially large final true-up is allowed under that explicitly selected policy. No automatic EMI solver.

All output amounts use minor units. Exact rational numerators/denominators are exposed as integers; parsers must preserve arbitrary precision. A row balances opening minus principal = closing and principal plus interest = payment. All payments sum to original principal plus rounded period interest. There is no partial report on invalid terms. Exit status 0 means a schedule was produced; 2 means input/terms rejected. CLI bounds input to 64 KiB.

```python
import json
from pathlib import Path
from loan_contract_lab import schedule

terms = json.loads(Path("examples/eom-leap.json").read_text())
result = schedule(terms)
assert result["closing_minor"] == 0
assert result["total_payment_minor"] == 30589
```

## What this cannot model

No floating rates, reset or prepayment behavior, grace periods, delinquency, installments starting off-cycle, business holidays, charges, taxes, APR, underwriting or consumer advice. Unsupported fields and impossible non-final payments fail closed. This is not a servicing engine, a regulated contract interpretation, a production quote or certified lender calculation. Test against independently agreed contract terms and known answers before relying on any output. All examples are invented, with no real accounts, borrowers or payments.

Apache-2.0. Contributions with independently calculated synthetic counterexamples are welcome.
