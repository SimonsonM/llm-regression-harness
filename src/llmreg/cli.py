from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .report import model_stats, write_html
from .runner import Run, compare, load_suite, run_suite


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="llmreg", description="Regression tests for prompts and models.")
    p.add_argument("--version", action="version", version=f"llmreg {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run a suite")
    r.add_argument("suite", type=Path)
    r.add_argument("--models", help="comma-separated model ids to run (default: all in the suite)")
    r.add_argument("--out", type=Path, default=Path("runs"))
    r.add_argument("--baseline", type=Path, help="previous results.json to diff against")
    r.add_argument("--fail-on-regression", action="store_true", help="exit 1 if anything that passed in the baseline now fails")

    c = sub.add_parser("compare", help="diff two results.json files without re-running")
    c.add_argument("baseline", type=Path)
    c.add_argument("current", type=Path)
    c.add_argument("--out", type=Path, default=Path("runs"))

    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)

    if a.cmd == "run":
        suite = load_suite(a.suite)
        print(f"{suite.get('name', a.suite.stem)}: {len(suite['cases'])} cases")
        run = run_suite(suite, a.models.split(",") if a.models else None)
    else:
        run = Run.load(a.current)

    base = a.baseline if a.cmd == "compare" or a.baseline else None
    diff = compare(run, Run.load(base)) if base else None

    (a.out / "results.json").write_text(run.to_json())
    write_html(run, a.out / "report.html", diff)

    print()
    for s in model_stats(run):
        print(f"{s['model']:<30} {s['passed']:>3}/{s['total']:<3} p50 {s['p50']:>6} ms  ${s['cost']:.4f}")
    if diff:
        print(f"\nvs baseline: {diff['regression']} regressed, {diff['fixed']} fixed, {diff['new']} new")
    print(f"report: {a.out / 'report.html'}")

    if getattr(a, "fail_on_regression", False) and diff and diff["regression"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
