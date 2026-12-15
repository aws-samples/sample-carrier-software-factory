#!/usr/bin/env python3
"""Run every model of the forge event path and compare with the expected results.

  python3 tlarun.py                 # everything: every model with TLC (invariants and Live), then Apalache
  python3 tlarun.py --safety        # TLC invariants only (faster, no liveness)
  python3 tlarun.py --only R15      # models whose name contains R15
  python3 tlarun.py --no-apalache   # skip the Apalache part

Tools (see README.md): Java 11 or later on PATH (or JAVA), tla2tools.jar 1.8.0 (TLA2TOOLS_JAR, default
./tla2tools.jar next to this file), Apalache 0.63.0 (APALACHE_MC, default apalache-mc on PATH).
Exit 0 when every result is the expected one (expected.tsv), 1 otherwise. One checker runs at a time.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, "models")
JAR = os.environ.get("TLA2TOOLS_JAR", os.path.join(HERE, "tla2tools.jar"))
JAVA = os.environ.get("JAVA", "java")
APALACHE = os.environ.get("APALACHE_MC", "apalache-mc")
CONSTS = ("N Kind Name Parent Target HeadOf HistEmpty Created0 Hist0 InitT S0 SeedChange Recon Script Modes0 "
          "System Lost Dup Stale StaleKinds Restarts Flips StaleListMerg CacheOn PageCap ApprMovesUpd Lag404 "
          "GhGone StreamStops ReplayStream MixAppr LongLag Mix MixBack DateAfterPage SplitAtt Lag404Base R Bait").split()
TIE_CONSTS = ("K", "D", "Rule")  # models that EXTEND TieBlock (E5's GitHub rule for one second)
APALACHE_RUNS = [  # configuration of LagMC.tla, expected outcome
    ("CInitRecordAny", "PASS"), ("CInitSettledAnswerBound", "PASS"), ("CInitSignalAny", "PASS"),
    ("CInitSettledAnswerAny", "FAIL"), ("CInitSettledSendBound", "FAIL"), ("CInitBaitOlderAny", "FAIL"),
    ("CInitNoDateSettledBound", "PASS"), ("CInitNoDateSignalAny", "PASS"), ("CInitNoDateSettledAny", "FAIL"),
    ("CInitNoDateAtOnceBound", "FAIL"),
]


def cfg(live, tie=False):
    body = "CONSTANTS\n" + "".join(f"  {c} <- {c}_v\n" for c in (TIE_CONSTS if tie else CONSTS))
    if tie:
        return body + ("SPECIFICATION FairSpec\nINVARIANT AllRead\nPROPERTY Ends\n" if live
                       else "INIT Init\nNEXT Next\nINVARIANT AllRead\n")
    if live:
        return body + "SPECIFICATION FairSpec\nINVARIANT NoBad ConsumerOK\nPROPERTY Live\n"
    return body + "INIT Init\nNEXT Next\nINVARIANT NoBad ConsumerOK\n"


def tlc(model, live, work, timeout):
    tie = "EXTENDS TieBlock" in open(os.path.join(MODELS, model + ".tla"), encoding="utf-8").read()
    c = os.path.join(work, ("tie-" if tie else "") + ("live.cfg" if live else "safety.cfg"))
    cmd = ["timeout", str(timeout), JAVA, "-Xmx3g", "-XX:+UseParallelGC", f"-DTLA-Library={HERE}", "-cp", JAR,
           "tlc2.TLC", "-workers", "4", "-deadlock", "-nowarning", "-noGenerateSpecTE", "-metadir", os.path.join(work, "states", model),
           "-config", c, os.path.join(MODELS, model + ".tla")]
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=work)
    out = p.stdout + p.stderr
    m = re.findall(r"(\d+) distinct states found", out)
    states = int(m[-1]) if m else None
    if "Model checking completed. No error has been found." in out:
        res = "PASS"
    elif re.search(r"Invariant \w+ is violated", out):
        res = "FAIL"
    elif re.search(r"Temporal propert(y \w+ was|ies were) violated", out):
        res = "FAIL-LIVE"
    else:
        res = "TIMEOUT" if p.returncode == 124 else "ERROR"
        sys.stderr.write(out[-2000:])
    return res, states, time.time() - t0


def apalache(conf, work, timeout):
    cmd = ["timeout", str(timeout), APALACHE, "check", f"--out-dir={os.path.join(work, 'apa', conf)}",
           f"--cinit={conf}", "--inv=Safety", "--length=14", os.path.join(HERE, "LagMC.tla")]
    t0 = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=HERE, env={**os.environ, "JVM_ARGS": "-Xmx3g"})
    out = p.stdout + p.stderr
    if "Checker reports no error up to computation length 14" in out:
        res = "PASS"
    elif re.search(r"Found \d+ error", out):
        res = "FAIL"
    else:
        res = "ERROR"
        sys.stderr.write(out[-2000:])
    return res, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--safety", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--no-apalache", action="store_true")
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args()
    if not os.path.exists(JAR):
        sys.exit(f"tla2tools.jar not found at {JAR}; set TLA2TOOLS_JAR (README.md)")
    expected = {}
    for line in open(os.path.join(HERE, "expected.tsv"), encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        name, verdict, states, live = line.rstrip("\n").split("\t")
        expected[name] = (verdict, int(states) if states else None, live)
    work = tempfile.mkdtemp(prefix="forge-model-")
    bad = 0
    try:
        for live in (False, True):
            for tie in (False, True):
                name = ("tie-" if tie else "") + ("live.cfg" if live else "safety.cfg")
                open(os.path.join(work, name), "w").write(cfg(live, tie))
        for name, (verdict, states, live_exp) in expected.items():
            if a.only not in name:
                continue
            live = not a.safety
            res, st, secs = tlc(name, live, work, a.timeout)
            want = live_exp if live else verdict
            ok = res == want and (want != "PASS" or st == states)
            bad += not ok
            print(f"{'ok  ' if ok else 'DIFF'} {name:58s} {res:9s} states={st} (expected {want}"
                  f"{f' {states}' if want == 'PASS' else ''}) {secs:.1f}s", flush=True)
        if not a.no_apalache and not a.only:
            for conf, want in APALACHE_RUNS:
                res, secs = apalache(conf, work, a.timeout)
                ok = res == want
                bad += not ok
                print(f"{'ok  ' if ok else 'DIFF'} apalache {conf:46s} {res:9s} (expected {want}) {secs:.1f}s", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("ALL AS EXPECTED" if not bad else f"{bad} RESULT(S) DIFFER")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
