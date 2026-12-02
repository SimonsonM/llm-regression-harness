from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .checks import CHECKS
from .providers import PROVIDERS


@dataclass
class CaseResult:
    case: str
    model: str
    passed: bool
    checks: list[dict]
    latency_ms: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    output: str
    error: str = ""
    status: str = ""  # filled in by compare(): regression / fixed / new / ""


@dataclass
class Run:
    suite: str
    started: str
    models: list[str]
    results: list[CaseResult] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def load(cls, path: Path) -> "Run":
        d = json.loads(path.read_text())
        return cls(d["suite"], d["started"], d["models"], [CaseResult(**r) for r in d["results"]])


def load_suite(path: Path) -> dict:
    suite = yaml.safe_load(path.read_text())
    # Lets several suites share one set of cases (e.g. same tests, different model lineups).
    if "cases_from" in suite:
        shared = yaml.safe_load((path.parent / suite["cases_from"]).read_text())
        suite.setdefault("system", shared.get("system", ""))
        suite["cases"] = shared["cases"]
    for m in suite["models"]:
        # Mock answers live in a separate file so the suite itself stays real.
        if m.get("provider") == "mock" and "answers_file" in m:
            m["answers"] = yaml.safe_load((path.parent / m["answers_file"]).read_text())
    ids = [c["id"] for c in suite["cases"]]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate case ids: {sorted(dupes)}")
    for c in suite["cases"]:
        unknown = set(c.get("checks", {})) - set(CHECKS)
        if unknown:
            raise ValueError(f"case {c['id']}: unknown checks {sorted(unknown)}")
    return suite


def run_suite(suite: dict, only_models: list[str] | None = None, progress=print) -> Run:
    models = [m for m in suite["models"] if not only_models or m["id"] in only_models]
    run = Run(suite.get("name", "suite"), datetime.now(timezone.utc).isoformat(timespec="seconds"),
              [m["id"] for m in models])
    for m in models:
        call = PROVIDERS[m.get("provider", "ollama")]
        price = m.get("price", {})  # USD per 1M tokens; leave out for local models
        for c in suite["cases"]:
            cfg = {**m, "_case_id": c["id"]}
            reply = call(m.get("model", m["id"]), c.get("system", suite.get("system", "")), c["prompt"], cfg)
            checks = []
            if reply.error:
                checks.append({"name": "call", "passed": False, "msg": reply.error})
            else:
                for name, arg in c.get("checks", {}).items():
                    ok, msg = CHECKS[name](reply.text, arg, reply)
                    checks.append({"name": name, "passed": ok, "msg": "ok" if ok else msg})
            cost = (reply.input_tokens * price.get("input", 0) + reply.output_tokens * price.get("output", 0)) / 1e6
            r = CaseResult(c["id"], m["id"], all(x["passed"] for x in checks), checks, reply.latency_ms,
                           reply.input_tokens, reply.output_tokens, round(cost, 6), reply.text, reply.error)
            run.results.append(r)
            progress(f"  {'PASS' if r.passed else 'FAIL'}  {m['id']:<28} {c['id']}")
    return run


def compare(current: Run, baseline: Run) -> dict:
    """Marks each current result as regression / fixed / new and returns counts."""
    before = {(r.case, r.model): r.passed for r in baseline.results}
    counts = {"regression": 0, "fixed": 0, "new": 0}
    for r in current.results:
        prev = before.get((r.case, r.model))
        if prev is None:
            r.status = "new"
        elif prev and not r.passed:
            r.status = "regression"
        elif not prev and r.passed:
            r.status = "fixed"
        else:
            continue
        counts[r.status] += 1
    return counts
