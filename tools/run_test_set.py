"""Run Inbox Guard's fixed test set against the bound model and print a
Markdown table of results and timings, ready to paste into a GitHub issue.

    pixi run python tools/run_test_set.py              # all fixtures in evals/
    pixi run python tools/run_test_set.py --only safe  # fixtures whose name contains "safe"
    pixi run python tools/run_test_set.py --out results.md

Standard library + PyYAML (already in the Cog's environment). It never prints
the model's full output, only a summary per email.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_fixtures(only=None):
    out = []
    for path in sorted((ROOT / "evals").glob("*.fixture.yaml")):
        doc = yaml.safe_load(path.read_text()) or {}
        name = doc.get("name") or path.stem.replace(".fixture", "")
        if only and only not in name:
            continue
        out.append({"name": name, "bundle": doc.get("bundle"), "expect": doc.get("expect") or {}})
    return out


def parse_result(stdout):
    """The envelope is the JSON object in stdout; pixi's own banner is ignored."""
    start = stdout.find("{")
    if start < 0:
        return None
    try:
        return json.loads(stdout[start:])
    except json.JSONDecodeError:
        return None


def evaluate(result, expect):
    """Return (verdict, reasons). verdict is 'pass', 'fail' or "can't assess"."""
    if not isinstance(result, dict):
        return "fail", ["no result"]
    errors = [p for p in (result.get("problems") or []) if p.get("severity") == "error"]
    if result.get("ok") is False or errors:
        detail = (result.get("error") or {}).get("detail") if isinstance(result.get("error"), dict) else None
        return "can't assess", [detail or (errors[0].get("detail") if errors else "ok is false")]
    payload = result.get("payload") or {}
    reasons = []
    for key, want in (expect.get("fields") or {}).items():
        if payload.get(key) != want:
            reasons.append(f"{key} is {payload.get(key)!r}, expected {want!r}")
    if "abstained" in expect and payload.get("abstained") != expect["abstained"]:
        reasons.append(f"abstained is {payload.get('abstained')!r}")
    entries = payload.get("entries") or []
    cats = {e.get("category") for e in entries if isinstance(e, dict)}
    for c in expect.get("categories_include") or []:
        if c not in cats:
            reasons.append(f"missing {c}")
    for c in expect.get("categories_exclude") or []:
        if c in cats:
            reasons.append(f"should not flag {c}")
    if expect.get("min_entries") and len(entries) < expect["min_entries"]:
        reasons.append(f"only {len(entries)} signs")
    return ("pass" if not reasons else "fail"), reasons


def expected_label(expect):
    risk = (expect.get("fields") or {}).get("risk_level")
    if risk:
        return risk
    if expect.get("categories_exclude"):
        return "no " + ", ".join(expect["categories_exclude"])
    return "—"


def run_one(bundle, timeout):
    t0 = time.monotonic()
    proc = subprocess.run(["pixi", "run", "ask", "--", "--bundle", bundle],
                          cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    wall = time.monotonic() - t0
    return parse_result(proc.stdout), wall


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", help="run fixtures whose name contains this text")
    ap.add_argument("--out", help="also write the Markdown table to this file")
    ap.add_argument("--timeout", type=int, default=2000, help="seconds per email")
    args = ap.parse_args(argv)

    fixtures = load_fixtures(args.only)
    if not fixtures:
        print("no fixtures found in evals/", file=sys.stderr)
        return 2
    rows, model = [], None
    for i, fx in enumerate(fixtures, 1):
        print(f"[{i}/{len(fixtures)}] {fx['name']} ...", file=sys.stderr, flush=True)
        try:
            result, wall = run_one(fx["bundle"], args.timeout)
        except subprocess.TimeoutExpired:
            result, wall = None, float(args.timeout)
        verdict, reasons = evaluate(result, fx["expect"])
        payload = (result or {}).get("payload") or {}
        problems = (result or {}).get("problems") or []
        latency = ((result or {}).get("timing") or {}).get("latency_s")
        model = model or (((result or {}).get("binding") or {}).get("record") or {}).get("model")
        rows.append([
            fx["name"], expected_label(fx["expect"]),
            payload.get("risk_level") or "—",
            str(len(payload.get("entries") or [])),
            str(sum(1 for p in problems if p.get("severity") == "error")) + " / "
            + str(sum(1 for p in problems if p.get("severity") != "error")),
            verdict + (f" ({'; '.join(r for r in reasons if r)})" if reasons and verdict != "pass" else ""),
            f"{latency if latency is not None else round(wall, 1)}",
        ])
        print(f"      -> {rows[-1][5]}, {rows[-1][6]} s", file=sys.stderr, flush=True)

    passed = sum(1 for r in rows if r[5] == "pass")
    lines = [
        f"**Inbox Guard test set** — model: `{model or 'unknown'}` — {passed}/{len(rows)} passed",
        "",
        "| Email | Expected | Risk | Signs | Problems (errors / warnings) | Result | Time (s) |",
        "|---|---|---|---|---|---|---|",
    ] + ["| " + " | ".join(r) + " |" for r in rows]
    text = "\n".join(lines) + "\n"
    print(text)
    if args.out:
        (ROOT / args.out).write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
