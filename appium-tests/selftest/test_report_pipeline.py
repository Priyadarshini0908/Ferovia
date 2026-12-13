"""Unit tests of the reporting code itself. They use tiny synthetic INPUT fixtures to prove the gate math and the
generators work; their output is discarded and is never published as an application test result."""
import json

import pytest

from reports import build_reports, gate


def R(i, status, critical=False, module="M"):
    return {"id": f"TC_X_{i:03d}", "module": module, "name": f"t{i}", "priority": "P1", "critical": critical, "status": status,
            "duration_s": 1.0, "reason": "boom" if status == "Failed" else "", "screenshot": "", "reruns": 0, "metrics": {}}


def test_pass_percentage_excludes_skipped_and_blocked():
    c = gate.counts([R(1, "Passed"), R(2, "Failed"), R(3, "Skipped"), R(4, "Blocked")])
    assert c["executed"] == 2 and c["pass_pct"] == 50.0


def test_gate_passes_at_exactly_95_percent():
    rs = [R(i, "Passed") for i in range(19)] + [R(99, "Failed")]
    assert gate.evaluate(rs)["verdict"] == "PASS"


def test_gate_fails_below_95_percent():
    rs = [R(i, "Passed") for i in range(18)] + [R(98, "Failed"), R(99, "Failed")]
    out = gate.evaluate(rs)
    assert out["verdict"] == "FAIL" and any("Pass rate" in r for r in out["reasons"])


def test_gate_fails_when_critical_failures_exceed_5_percent():
    rs = [R(i, "Passed", critical=True) for i in range(19)] + [R(50, "Failed", critical=True)] + [R(100 + i, "Passed") for i in range(200)]
    assert gate.evaluate(rs)["counts"]["critical_fail_pct"] == 5.0 and gate.evaluate(rs)["verdict"] == "PASS"
    rs.append(R(300, "Failed", critical=True))
    assert any("Critical" in r for r in gate.evaluate(rs)["reasons"])


@pytest.mark.parametrize("flag", ["emulator", "apk_install", "appium"])
def test_gate_fails_on_infrastructure(flag):
    out = gate.evaluate([R(1, "Passed")], {flag: False})
    assert out["verdict"] == "FAIL"


def test_gate_fails_when_nothing_executed():
    assert gate.evaluate([R(1, "Skipped")])["verdict"] == "FAIL"


def test_build_reports_writes_all_artifacts(tmp_path):
    shards = tmp_path / "shards"
    shards.mkdir()
    (shards / "a.json").write_text(json.dumps({"shard": "a", "duration_s": 3, "exit_status": 0,
                                               "results": [R(1, "Passed"), R(2, "Failed"), R(3, "Skipped")]}))
    cat = tmp_path / "cat.json"
    cat.write_text(json.dumps([{"id": "TC_X_004", "module": "M", "name": "never ran", "priority": "P1", "critical": False}]))
    out = tmp_path / "out"

    class A:  # noqa: D401
        pass
    a = A()
    a.shards, a.out, a.catalog, a.meta = str(shards), str(out), str(cat), None
    a.history_in, a.history_out = None, str(tmp_path / "hist.json")
    build_reports.build(a)
    for f in ["Excel/Automation_Test_Report.xlsx", "Excel/Passed_Test_Cases.xlsx", "Excel/Failed_Test_Cases.xlsx",
              "Excel/Execution_Summary.xlsx", "HTML/execution-report.html", "HTML/dashboard.html", "HTML/trends.html",
              "JSON/execution-results.json", "Summary/summary.md"]:
        assert (out / f).exists(), f
    data = json.loads((out / "JSON/execution-results.json").read_text())
    st = {r["id"]: r["status"] for r in data["results"]}
    assert st["TC_X_004"] == "Blocked"  # catalog entry with no result is Blocked, never Passed
    assert data["counts"]["passed"] == 1
    from openpyxl import load_workbook
    wb = load_workbook(out / "Excel/Automation_Test_Report.xlsx")
    details = {row[0]: row[6] for row in wb["Details"].iter_rows(min_row=2, values_only=True)}
    assert len(details) == 4 and details["TC_X_004"] == "Not executed"
    assert wb.sheetnames == ["Summary", "Details", "Executed Test Cases", "Passed Tests", "Failed Tests", "Skipped Tests", "Execution Metrics",
                             "Defect Summary", "Pass Rate Summary"]
