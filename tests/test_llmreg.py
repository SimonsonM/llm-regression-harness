from pathlib import Path

from llmreg.checks import CHECKS
from llmreg.cli import main
from llmreg.providers import Reply
from llmreg.runner import load_suite, run_suite

DEMO = Path(__file__).parent.parent / "examples" / "demo"
R = Reply("", 100)


def check(name, text, arg):
    return CHECKS[name](text, arg, R)[0]


def test_json_fields_tolerates_code_fences():
    assert check("json_fields", '```json\n{"category": "Billing"}\n```', {"category": "billing"})


def test_raw_json_rejects_fences():
    assert not check("raw_json", '```json\n{"a": 1}\n```', True)
    assert check("raw_json", '{"a": 1}', True)


def test_json_fields_presence_only():
    assert check("json_fields", '{"summary": "x"}', {"summary": None})
    assert not check("json_fields", '{"other": 1}', {"summary": None})


def test_contains_and_not_contains_are_case_insensitive():
    assert check("contains", "Refund Issued", ["refund"])
    assert not check("not_contains", "card 4111 declined", ["4111"])


def test_max_latency():
    assert CHECKS["max_latency_ms"]("", 200, R)[0]
    assert not CHECKS["max_latency_ms"]("", 50, R)[0]


def test_demo_suite_counts():
    run = run_suite(load_suite(DEMO / "suite-v1.yaml"), progress=lambda *_: None)
    by_model = {m: sum(r.passed for r in run.results if r.model == m) for m in run.models}
    assert by_model == {"frontier-model": 8, "small-local-model": 6}


def test_regression_gate(tmp_path):
    assert main(["run", str(DEMO / "suite-v1.yaml"), "--out", str(tmp_path / "v1")]) == 0
    rc = main(["run", str(DEMO / "suite-v2.yaml"), "--out", str(tmp_path / "v2"),
               "--baseline", str(tmp_path / "v1" / "results.json"), "--fail-on-regression"])
    assert rc == 1
    assert (tmp_path / "v2" / "report.html").exists()


def test_provider_errors_fail_the_case_instead_of_crashing():
    suite = {"models": [{"id": "nope", "provider": "ollama", "host": "http://127.0.0.1:9", "timeout": 1}],
             "cases": [{"id": "c1", "prompt": "hi", "checks": {"contains": "x"}}]}
    (r,) = run_suite(suite, progress=lambda *_: None).results
    assert not r.passed and r.error
