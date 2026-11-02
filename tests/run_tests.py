#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# ///
"""Run powerup_check.py on every design in tests/ and compare the verdict with the expected one.

    tests/run_tests.py WORKDIR [powerup_check.py options, e.g. --runner podman]
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import powerup_check  # noqa: E402

# design: (expected verdict prefix, extra arguments, text the verdict must contain)
EXPECT = {
    "good": ("**Deterministic**", []),
    "dead": ("**Deterministic**", []),
    "ram": ("**Deterministic for", []),
    "bbram": ("**Deterministic**", ["--lib", str(HERE / "bb_macro.v")]),
    "leaky": ("**Not deterministic**", [], "`mode` alone"),
    "initval": ("**Not deterministic**", []),
    "async_leak": ("**Not deterministic**", []),
    "partial": ("**Not deterministic**", [], "`r` alone"),
    "divclk": ("**Not deterministic**", []),
    "inreset": ("**Not deterministic**", []),
    "late": ("**Not deterministic**", [], "comes from undriven signals"),
    "combo": ("**Not deterministic**", [], "alone"),
    "shiftx": ("**Deterministic**", []),
}


def one(name, work):
    want, extra, *contains = EXPECT[name]
    r = subprocess.run([sys.executable, str(HERE.parent / "powerup_check.py"), str(HERE / f"{name}.v"),
                        *sys.argv[2:],
                        "--top", name, "--work", str(work / name), "--timeout", "600", *extra],
                       capture_output=True, text=True)
    lines = r.stdout.splitlines()
    got = lines[2] if len(lines) > 2 else f"(no report; rc={r.returncode}) {r.stderr[-300:]}"
    return name, got.startswith(want) and all(c in got for c in contains), want, got


def combination(work):
    """The solver's trace for combo needs one register; rewrite its start values so that a = b = 0
    in copy_a and 1 in copy_b, which only both together can explain, and check that blame says so."""
    d = work / "combo"
    yw = d / "pins" / "engine_0" / "trace.yw"
    if not yw.exists():
        return "combination", False, "both a and b", "(no combo trace)"
    w = json.loads(yw.read_text())
    bits, at = list(w["steps"][0]["bits"][::-1]), 0  # first signal last, as in blame()
    for x in w["signals"]:
        if x["init_only"]:
            bits[at:at + x["width"]] = ("0" if x["path"][0] == "\\copy_a" else "1") * x["width"]
        at += x["width"]
    w["steps"][0]["bits"] = "".join(bits)[::-1]
    yw.write_text(json.dumps(w))
    opts = sys.argv[2:]
    runner = opts[opts.index("--runner") + 1] if "--runner" in opts else "host"
    cpus = int(opts[opts.index("--cpus") + 1]) if "--cpus" in opts else 4
    need, note = powerup_check.blame(SimpleNamespace(work=d, runner=runner, cpus=cpus), yw.parent)
    return "combination", need == [("\\a",), ("\\b",)], "both a and b", f"{need} {note}"


work = Path(sys.argv[1]).resolve()
with ThreadPoolExecutor(max_workers=3) as ex:
    results = list(ex.map(lambda n: one(n, work), EXPECT))
results.append(combination(work))
for name, ok, want, got in results:
    print(f"{'ok  ' if ok else 'FAIL'} {name}: {got}" + ("" if ok else f"  (expected {want})"))
sys.exit(0 if all(ok for _, ok, *_ in results) else 1)
