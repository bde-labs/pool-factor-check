# pool-factor-check

Recheck the pool factor, SMM, CPR and PSA numbers that a data feed or spreadsheet gives for a mortgage-backed security pool, before you trust them.

[![Checks](https://github.com/bde-labs/pool-factor-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/pool-factor-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

A teaching and regression aid on made-up data. It is not investment advice and not a replacement for agency factor files. It only reads files: no network, no real pools, CUSIPs or loans.

`pool-factor-check` reads one made-up mortgage-backed security pool's monthly records (a JSON file) and the numbers a data feed or spreadsheet says are right, and rechecks them against the SIFMA (Bond Market Association) Standard Formulas for pool factor, SMM, CPR and PSA, and against the agencies' coupon and servicing windows. The formulas are restated here from the published definitions (SF-3 to SF-12); nothing is copied from the PDF or its tables. The prior art `crmerrill/bma-standard-formulas` (GPL-2.0) is a cash-flow projection engine and was not copied.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/pool-factor-check pool-factor-check pool.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/pool-factor-check
pool-factor-check --json pool.json

# Or clone the repository and run the module on bundled samples
git clone https://github.com/bde-labs/pool-factor-check.git && cd pool-factor-check
python3 -B -m pool_factor_check samples/ok_a.json samples/ok_b.json
python3 -B -m pool_factor_check samples/bad.json
bash check
```

Example output for `python3 -B -m pool_factor_check samples/bad.json` (exit status 1; the two `ok` samples end with `files: 2, errors: 0, warnings: 0` and exit 0):

```text
samples/bad.json: factor-smm error: 2026-04 scheduled 310870 plus unscheduled 119876 principal is not begin minus end 429746
samples/bad.json: factor-smm error: stated 2026-04 factor 0.9985675 but expected 0.99856751 (at 8 decimals)
samples/bad.json: factor-smm info: 2026-04 factor 1.00000000 to 0.99856751, scheduled 0.99896710, SMM 0.040000%, CPR 0.4789%
samples/bad.json: psa-speed info: 2026-04 PSA 59.87 at MONTH 4 (base CPR 0.8%)
samples/bad.json: factor-smm info: 2026-05 factor 0.99856751 to 0.99653242, scheduled 0.99752995, SMM 0.100000%, CPR 1.1934%
samples/bad.json: factor-smm error: 2026-05 stated cpr 0.1000 is the monthly SMM; CPR is the annualized rate 1.1934
samples/bad.json: psa-speed info: 2026-05 PSA 119.34 at MONTH 5 (base CPR 1.0%)
samples/bad.json: psa-speed error: stated 2026-05 psa 100.00 but expected 119.34 (at 2 decimals)
samples/bad.json: pool-averages info: balance-weighted WAC 6.223, WAM 355, WALA 5 over 2 loans as of 2026-05
samples/bad.json: pool-averages error: stated wac 6.000 but expected 6.223 (at 3 decimals)
samples/bad.json: pool-averages info: aggregate SMM 0.150000% and CPR 1.7852% for 2026-05 from 1 pools (balances summed, not speeds averaged)
samples/bad.json: pool-averages error: an aggregate PSA must be computed from summed balances, not as a weighted average of pool PSA speeds
samples/bad.json: coupon-window info: program fannie_fixed: 2 loans against pass-through rate 5.500
samples/bad.json: coupon-window error: loan C1 note rate is 20 bps above the pass-through rate; the window is 25 to 112.5
samples/bad.json: coupon-window error: loan C1 servicing fee is 20 bps; the window is 25 to 50
samples/bad.json: coupon-window error: loan C2 note rate is 125 bps above the pass-through rate; the window is 25 to 112.5
samples/bad.json: coupon-window error: loan C2 note rate is 125 bps above the pass-through rate but guaranty plus servicing is 112.5
files: 1, errors: 10, warnings: 0
```

## Use

```
python3 -B -m pool_factor_check [--json] FILE...
```

A file has `program` (`fannie_fixed`, `ginnie_i`, `ginnie_ii` or `other`), `issue_date`, `original_face` (cents), `pass_through_rate`, `original_term`, `same_month_concentration_gt_50pct`, `loans`, `months` (consecutive `YYYY-MM`, with balances in cents, gross WAC, WAM, WALA and a `stated` object of the values to check, where null means not stated) and an optional `aggregate` naming other pool files in the same folder. Exit 1 if any finding is an `error`, else 0, and 2 for invalid input (bad JSON, a negative balance, an end balance above the begin balance, an unknown program, a gap in the months, an unknown key).

The coupon and servicing windows restate the Fannie Mae Selling Guide and the Ginnie Mae Mortgage-Backed Securities Guide (HUD Handbook 5500.3, Rev. 1).

## Checks

- `factor-smm`: factor is end balance over original face, rounded half up to 8 decimals. The scheduled factor is the begin factor times BAL2 over BAL1, where BAL(k) is the level-payment balance factor from gross WAC, remaining term k and original term. SMM is (scheduled - actual) over scheduled and CPR is 1 - (1 - SMM)^12. Scheduled plus unscheduled principal must equal begin minus end, and a stated CPR equal to the SMM is flagged as a monthly-CPR mislabel. A CPR below 0 or above 100 percent is a `warning`.
- `psa-speed`: base CPR at 100 PSA is 0.2 percent times MONTH, with MONTH from 1 to 30. MONTH comes from loan age and is 1 for any age below 1, and for the first two months when more than half the pool is same-month originated. PSA is 100 times CPR over the base CPR.
- `pool-averages`: WAC, WAM and WALA weighted by each loan's current balance. An aggregate over several pools is computed from summed scheduled and actual balances. A `weighted_psa` method is an `error`.
- `coupon-window`: Fannie Mae fixed-rate loans are 25 to 112.5 bps above the pass-through rate with 25 to 50 bps servicing, and the spread equals guaranty plus servicing. Ginnie Mae I loans are exactly 50 bps above the certificate rate. Ginnie Mae II certificates are 25 to 75 bps below the highest loan rate (50 to 100 before 2003-07-01) with loan rates within 100 bps. Program `other` reports `info: window not configured`.

Stated values are compared at the decimals they are written with, using the full-precision value rounded half up.

## Limits

Not modeled: cash flows, yields, durations, OAS, CMO tranching, default and loss speeds, TBA good-delivery rules, Freddie Mac windows, Fannie ARM windows, agency factor-file layouts, guaranty-fee buyups and buydowns.

## Contributing

Bug reports and new made-up pool edge cases are welcome. Open an issue at https://github.com/bde-labs/pool-factor-check/issues or start a conversation at https://github.com/bde-labs/pool-factor-check/discussions. Run `bash check` before you send a pull request.
