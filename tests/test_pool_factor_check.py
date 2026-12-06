import contextlib
import io
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from pool_factor_check import cli
from pool_factor_check.averages import check_aggregate, weighted
from pool_factor_check.checks import audit
from pool_factor_check.coupons import check_coupons
from pool_factor_check.formulas import balance_factor, base_cpr, cpr_of, psa_month
from pool_factor_check.load import build, load_pool
from pool_factor_check.model import InputError, rnd

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLES = os.path.join(os.path.dirname(HERE), "samples")
D = Decimal


def loan(ident: str, rate: str, gfee: str = "0", sfee: str = "25", upb: int = 100000, term: int = 300, age: int = 60) -> Dict[str, Any]:
    return {"id": ident, "note_rate": rate, "guaranty_fee_bps": gfee, "servicing_fee_bps": sfee, "upb": upb,
            "remaining_term": term, "loan_age": age}


def row(period: str, begin: int, end: int, sched: int, unsched: int, wac: str = "6.000", wam: int = 300, wala: int = 5,
        stated: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"period": period, "begin_upb": begin, "end_upb": end, "scheduled_principal": sched, "unscheduled_principal": unsched,
            "gross_wac": wac, "wam": wam, "wala": wala, "stated": stated}


def pool_raw(loans: List[Dict[str, Any]], months: List[Dict[str, Any]], program: str = "fannie_fixed", issue: str = "2026-01-15",
             pt: str = "5.500", face: int = 100000000, term: int = 360, conc: bool = False) -> Dict[str, Any]:
    return {"program": program, "issue_date": issue, "original_face": face, "pass_through_rate": pt, "original_term": term,
            "same_month_concentration_gt_50pct": conc, "loans": loans, "months": months, "aggregate": None}


def findings(raw: Dict[str, Any], check: Optional[str] = None) -> List[str]:
    pool = build(raw, SAMPLES, True)
    return [f.line() for f in audit("t", pool) if check is None or f.check == check]


def errors(raw: Dict[str, Any], check: Optional[str] = None) -> List[str]:
    return [line for line in findings(raw, check) if " error: " in line]


def coupon_errors(program: str, pt: str, loans: List[Dict[str, Any]], issue: str = "2026-01-15") -> List[str]:
    raw = pool_raw(loans, [row("2026-03", 100000, 99000, 500, 500)], program=program, issue=issue, pt=pt)
    return [f.message for f in check_coupons("t", build(raw, SAMPLES, True)) if f.severity == "error"]


def run_cli(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(args)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(SAMPLES, name)


class PoolFactorCheckTests(unittest.TestCase):
    def test_sf_worked_example_gnma_i_9pct(self) -> None:
        self.assertEqual(rnd(balance_factor(D("9.5"), 344, 359), 8), D("0.99213300"))
        self.assertEqual(rnd(balance_factor(D("9.5"), 343, 359), 8), D("0.99157471"))
        stated = {"factor": "0.84732282", "smm": "0.435270", "cpr": "5.1000", "psa": "150.00", "wac": None, "wam": None, "wala": None}
        raw = pool_raw([loan("L1", "9.000", upb=84732282)], [row("2026-05", 85150625, 84732282, 100000, 318343, wac="9.5", wam=344, wala=16, stated=stated)],
                       pt="9.000", term=359)
        self.assertEqual(errors(raw, "factor-smm") + errors(raw, "psa-speed"), [])
        text = " ".join(findings(raw))
        self.assertIn("scheduled 0.85102709", text)
        self.assertIn("PSA 150.00 at MONTH 17", text)
        wrong = dict(stated, cpr="5.2000")
        raw["months"][0]["stated"] = wrong
        self.assertEqual(len(errors(raw, "factor-smm")), 1)

    def test_smm_cpr_round_trip(self) -> None:
        for smm in (D("0"), D("0.0043527049"), D("0.02"), D("0.5")):
            back = 1 - (1 - cpr_of(smm)) ** (D(1) / 12)
            self.assertLess(abs(back - smm), D("1e-20"))

    def test_psa_month_1_29_30_31(self) -> None:
        self.assertEqual([base_cpr(m) for m in (1, 29, 30, 31)], [D("0.2"), D("5.8"), D("6.0"), D("6.0")])

    def test_psa_month_zero_uses_month_1(self) -> None:
        self.assertEqual(base_cpr(0), base_cpr(1))
        self.assertEqual(psa_month(0, False), 1)

    def test_same_month_concentration_first_two_months(self) -> None:
        self.assertEqual([psa_month(age, True) for age in (0, 1, 2, 3)], [1, 1, 3, 4])
        self.assertEqual([psa_month(age, False) for age in (0, 1, 2, 3)], [1, 2, 3, 4])

    def test_factor_rounds_not_truncates(self) -> None:
        def run(factor: str) -> List[str]:
            stated = {"factor": factor, "smm": None, "cpr": None, "psa": None, "wac": None, "wam": None, "wala": None}
            raw = pool_raw([loan("L1", "6.000", upb=296000000)], [row("2026-03", 300000000, 296000000, 1000000, 3000000, stated=stated)], face=300000000)
            return errors(raw, "factor-smm")
        self.assertEqual(run("0.98666667"), [])
        self.assertEqual(len(run("0.98666666")), 1)

    def test_monthly_cpr_mislabel_flagged(self) -> None:
        base = {"factor": None, "smm": "0.435270", "cpr": "0.4353", "psa": None, "wac": None, "wam": None, "wala": None}
        raw = pool_raw([loan("L1", "9.000", upb=84732282)], [row("2026-05", 85150625, 84732282, 100000, 318343, wac="9.5", wam=344, wala=16, stated=base)], pt="9.000", term=359)
        found = errors(raw, "factor-smm")
        self.assertEqual(len(found), 1)
        self.assertIn("is the monthly SMM", found[0])

    def test_principal_split_must_sum(self) -> None:
        good = pool_raw([loan("L1", "6.000", upb=99000)], [row("2026-03", 100000, 99000, 400, 600)])
        bad = pool_raw([loan("L1", "6.000", upb=99000)], [row("2026-03", 100000, 99000, 400, 601)])
        self.assertEqual(errors(good, "factor-smm"), [])
        self.assertEqual(len(errors(bad, "factor-smm")), 1)

    def test_weighted_wac_wam_wala(self) -> None:
        loans = [{"rate": D("6.000"), "term": 300, "age": 60, "upb": 300000}, {"rate": D("5.000"), "term": 340, "age": 20, "upb": 100000}]
        self.assertEqual((weighted(loans, "rate"), weighted(loans, "term"), weighted(loans, "age")), (D("5.75"), D("310"), D("50")))
        stated = {"factor": None, "smm": None, "cpr": None, "psa": None, "wac": "5.750", "wam": "310", "wala": "50"}
        raw = pool_raw([loan("L1", "6.000", upb=300000), loan("L2", "5.000", upb=100000, term=340, age=20)], [row("2026-03", 410000, 400000, 5000, 5000, stated=stated)])
        self.assertEqual([x for x in errors(raw, "pool-averages")], [])
        raw["months"][0]["stated"] = dict(stated, wam="320")
        self.assertEqual(len(errors(raw, "pool-averages")), 1)

    def test_aggregate_psa_weighted_average_rejected(self) -> None:
        pools = [load_pool(sample("ok_a.json"), False), load_pool(sample("ok_b.json"), False)]
        balance = {"pools": pools, "stated": {"smm": None, "cpr": None, "psa_method": "balance"}}
        weighted_psa = {"pools": pools, "stated": {"smm": None, "cpr": None, "psa_method": "weighted_psa"}}
        self.assertEqual([f for f in check_aggregate("t", balance) if f.severity == "error"], [])
        self.assertEqual(len([f for f in check_aggregate("t", weighted_psa) if f.severity == "error"]), 1)
        wrong = {"pools": pools, "stated": {"smm": "0.100000", "cpr": None, "psa_method": "balance"}}
        self.assertEqual(len([f for f in check_aggregate("t", wrong) if f.severity == "error"]), 1)

    def test_fannie_window_and_servicing_floor(self) -> None:
        self.assertEqual(coupon_errors("fannie_fixed", "5.500", [loan("A", "5.875", "12.5", "25")]), [])
        self.assertEqual(coupon_errors("fannie_fixed", "5.500", [loan("A", "6.625", "62.5", "50")]), [])
        self.assertEqual(len(coupon_errors("fannie_fixed", "5.500", [loan("A", "5.700", "0", "20")])), 2)
        self.assertEqual(len(coupon_errors("fannie_fixed", "5.500", [loan("A", "6.750", "62.5", "50")])), 2)
        self.assertEqual(len(coupon_errors("fannie_fixed", "5.500", [loan("A", "5.850", "5", "25")])), 1)

    def test_ginnie_i_exact_50bps(self) -> None:
        self.assertEqual(coupon_errors("ginnie_i", "5.500", [loan("A", "6.000")]), [])
        self.assertEqual(len(coupon_errors("ginnie_i", "5.500", [loan("A", "6.005")])), 1)
        self.assertEqual(len(coupon_errors("ginnie_i", "5.500", [loan("A", "5.995")])), 1)

    def test_ginnie_ii_25_75_and_spread_100(self) -> None:
        self.assertEqual(coupon_errors("ginnie_ii", "5.000", [loan("A", "5.250"), loan("B", "5.750")]), [])
        self.assertEqual(len(coupon_errors("ginnie_ii", "5.000", [loan("A", "5.760")])), 1)
        self.assertEqual(len(coupon_errors("ginnie_ii", "5.000", [loan("A", "5.240")])), 1)
        self.assertEqual(len(coupon_errors("ginnie_ii", "5.000", [loan("A", "4.700"), loan("B", "5.800")])), 2)
        self.assertEqual(coupon_errors("ginnie_ii", "5.000", [loan("A", "5.500")], issue="2003-06-30"), [])
        self.assertEqual(len(coupon_errors("ginnie_ii", "5.000", [loan("A", "5.250")], issue="2003-06-30")), 1)
        self.assertEqual([f.severity for f in check_coupons("t", build(pool_raw([loan("A", "5.0")], [row("2026-03", 100000, 99000, 500, 500)], program="other"), SAMPLES, True))], ["info"])

    def test_bad_balance_exit_2(self) -> None:
        code, out, err = run_cli([sample("bad_balance.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("end_upb must not exceed begin_upb", err)
        self.assertEqual(err.count(chr(10)), 1)

    def test_invalid_inputs_exit_2(self) -> None:
        good = pool_raw([loan("L1", "6.000", upb=99000)], [row("2026-03", 100000, 99000, 500, 500)])
        build(good, SAMPLES, True)
        gap = pool_raw([loan("L1", "6.000")], [row("2026-03", 100000, 99000, 500, 500), row("2026-05", 99000, 98000, 500, 500)])
        unknown = dict(good, program="freddie")
        negative = pool_raw([loan("L1", "6.000")], [row("2026-03", 100000, 99000, -1, 1001)])
        outside = dict(good, aggregate={"pools": ["../x.json"], "stated": {"smm": None, "cpr": None, "psa_method": None}})
        for raw in (gap, unknown, negative, outside):
            with self.assertRaises(InputError):
                build(raw, SAMPLES, True)
        for args in ([], ["--bogus", "x"], ["--json", "--json", "x"], [""]):
            code, out, err = run_cli(args)
            self.assertEqual((code, out, err), (2, "", "error: expected [--json] FILE..." + chr(10)))

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run_cli([sample("ok_a.json"), sample("ok_b.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 2, errors: 0, warnings: 0" + chr(10)))
        self.assertTrue(all(ord(ch) < 127 for ch in out))

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run_cli([sample("bad.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertIn("psa-speed error: stated 2026-05 psa 100.00 but expected 119.34 (at 2 decimals)", out)
        code, out, _ = run_cli(["--json", sample("bad.json")])
        self.assertEqual(code, 1)
        self.assertIn('"errors": 10', out)


if __name__ == "__main__":
    unittest.main()
