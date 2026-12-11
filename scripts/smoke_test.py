#!/usr/bin/env python3
"""Smoke test for a running Stu-Vis stack.

Waits for the dashboard to come up, then checks the page and every API route
through NGINX. Exits 1 if anything fails, so CI or a deploy step can stop.

Usage:
    python scripts/smoke_test.py                       # local, http://localhost:8080
    python scripts/smoke_test.py http://<ec2-dns>:8080 # after terraform apply
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080").rstrip("/")
WAIT_SECONDS = 180

# path -> check run on the parsed JSON body (None = just expect HTTP 200)
CHECKS = {
    "/": None,
    "/api/health": lambda b: b["status"] == "ok",
    "/api/ready": lambda b: b["status"] == "ready",
    "/api/summary": lambda b: b["total_students"] > 0,
    "/api/students": lambda b: len(b) > 0,
    "/api/top?limit=5": lambda b: len(b) == 5,
    "/api/gpa-by-major": lambda b: len(b) > 0,
    "/api/gpa-distribution": lambda b: len(b) > 0,
    "/api/students-per-major": lambda b: len(b) > 0,
}


def fetch(path):
    with urllib.request.urlopen(BASE + path, timeout=5) as resp:
        return resp.status, resp.read()


def wait_until_ready():
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        try:
            if fetch("/api/ready")[0] == 200:
                return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(3)
    return False


def main():
    print(f"Waiting up to {WAIT_SECONDS}s for {BASE} ...")
    if not wait_until_ready():
        print(f"FAIL: {BASE}/api/ready never returned 200")
        return 1

    failures = 0
    for path, check in CHECKS.items():
        start = time.monotonic()
        try:
            status, body = fetch(path)
            ok = status == 200 and (check is None or check(json.loads(body)))
            detail = status
        except Exception as e:  # report any failure, keep checking the rest
            ok, detail = False, f"{e.__class__.__name__}: {e}"
        ms = (time.monotonic() - start) * 1000
        print(f"{'OK  ' if ok else 'FAIL'} {path} ({detail}, {ms:.0f} ms)")
        failures += not ok

    print(f"{len(CHECKS) - failures}/{len(CHECKS)} checks passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
