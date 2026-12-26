import json
from pathlib import Path
import subprocess
import sys
import unittest
from loan_contract_lab import schedule, ContractError

ROOT = Path(__file__).resolve().parents[1]
BASE = json.loads((ROOT / "examples/eom-leap.json").read_text())
FIXED = json.loads((ROOT / "examples/fixed-payment.json").read_text())


class ContractLabTests(unittest.TestCase):
    def test_leap_eom_actual365_golden(self):
        report = schedule(BASE)
        rows = report["rows"]
        self.assertEqual([r["days_elapsed"] for r in rows], [29, 31, 30])
        self.assertEqual([r["due_date"] for r in rows], ["2024-02-29", "2024-03-31", "2024-04-30"])
        # 30000*.12*29/365, 20000*.12*31/365, 10000*.12*30/365.
        self.assertEqual([r["interest_minor"] for r in rows], [286, 204, 99])
        self.assertEqual(report["total_payment_minor"], 30589)

    def test_actual360(self):
        rows = schedule({**BASE, "day_count": "actual_360"})["rows"]
        self.assertEqual([r["interest_minor"] for r in rows], [290, 207, 100])

    def test_fixed_payment_golden(self):
        report = schedule(FIXED)
        self.assertEqual([r["payment_minor"] for r in report["rows"]], [3400, 3400, 3401])
        self.assertEqual([r["closing_minor"] for r in report["rows"]], [6700, 3367, 0])
        self.assertEqual(report["total_interest_minor"], 201)

    def test_anchor_does_not_drift(self):
        self.assertEqual([r["due_date"] for r in schedule(FIXED)["rows"]],
                         ["2025-02-28", "2025-03-30", "2025-04-30"])

    def test_half_ties(self):
        c = {**BASE, "principal_minor": 250, "day_count": "monthly_12", "periods": 1}
        self.assertEqual(schedule(c)["total_interest_minor"], 2)
        self.assertEqual(schedule({**c, "rounding": "half_up"})["total_interest_minor"], 3)

    def test_final_remainder(self):
        rows = schedule({**BASE, "principal_minor": 100, "annual_rate_bps": 0})["rows"]
        self.assertEqual([r["principal_paid_minor"] for r in rows], [33, 33, 34])

    def test_zero_interest(self):
        r = schedule({**BASE, "annual_rate_bps": 0})
        self.assertEqual(r["total_payment_minor"], BASE["principal_minor"])

    def test_conservation(self):
        for n in [1, 3, 12, 360]:
            for bps in [0, 1, 1200, 9999, 100000]:
                for basis in ["actual_365_fixed", "actual_360", "monthly_12"]:
                    with self.subTest(n=n,bps=bps,basis=basis):
                        c = {**BASE,"periods":n,"principal_minor":100003,"annual_rate_bps":bps,"day_count":basis}
                        r = schedule(c)
                        self.assertEqual(sum(x["principal_paid_minor"] for x in r["rows"]), c["principal_minor"])
                        self.assertEqual(sum(x["payment_minor"] for x in r["rows"]), r["total_payment_minor"])
                        self.assertEqual(r["closing_minor"], 0)
                        self.assertEqual(r, schedule(c))
                        for x in r["rows"]:
                            self.assertEqual(x["opening_minor"] - x["principal_paid_minor"], x["closing_minor"])
                            self.assertEqual(x["interest_minor"] + x["principal_paid_minor"], x["payment_minor"])

    def test_no_negative_amortization(self):
        with self.assertRaisesRegex(ContractError,"does not reduce"):
            schedule({**FIXED,"installment_minor":100})

    def test_no_early_payoff(self):
        with self.assertRaisesRegex(ContractError,"before maturity"):
            schedule({**FIXED,"installment_minor":10100})

    def test_date_and_bounds(self):
        changes = [{"origination_date":"2025-02-29"},{"origination_date":"2025-02-27"},
                   {"origination_date":"9999-12-31"},{"periods":0},{"periods":361},{"periods":True},
                   {"principal_minor":2},{"principal_minor":1.0},{"annual_rate_bps":-1},
                   {"annual_rate_bps":100001},{"minor_scale":7},{"currency":"inr"}]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ContractError):
                schedule({**BASE,**change})

    def test_fail_closed_vocabulary(self):
        changes=[{"prepayment_minor":100},{"reset":[1]},{"holiday":"next_business_day"},
                 {"day_count":"actual_actual"},{"rounding":"ceiling"},{"date_policy":"business_day"},
                 {"payment_policy":"amortize"},{"installment_minor":10},{"version":True}]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ContractError):
                schedule({**BASE,**change})
        with self.assertRaises(ContractError):
            schedule({k:v for k,v in BASE.items() if k!="day_count"})

    def test_cli(self):
        p = subprocess.run([sys.executable,"-m","loan_contract_lab","examples/eom-leap.json","--compact"],
                           cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout),schedule(BASE))

    def test_cli_invalid(self):
        for raw in ['{"version":1,"version":1}','{"version":NaN}', '{', ' ' * 65537]:
            p = subprocess.run([sys.executable,"-m","loan_contract_lab","-"],input=raw,
                               cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(p.returncode,2)
            self.assertEqual(p.stdout,"")
            self.assertIn("loan-contract-lab:",p.stderr)
