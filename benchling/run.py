# /// script
# requires-python = ">=3.9"
# dependencies = ["boat-sdk"]
# ///
"""Run this workbook's autoresearch loop in a boat.dev sandbox and download the results.

    uv run run.py               # default rounds, then delete the sandbox
    uv run run.py -n 24 --keep  # 24 rounds, then stop the sandbox and keep its snapshot

Needs BOAT_API_KEY and FLUX_API_KEY in the environment. Results land in ./results/.
With the four BENCHLING_* variables set (see harness/benchling.py), the entry is created in
Benchling; without them, the run is a dry run that records the request instead.
"""
import argparse
import json
import os
import time
from datetime import date
from pathlib import Path

from boat_sdk import ApiClient, Configuration, pull_dir, push_dir, run_command, wait_until_ready
from boat_sdk.api.boat_api import BoatApi
from boat_sdk.models import CreateSandboxRequest

HERE = Path(__file__).parent
ROUNDS = 10
SANDBOX_TYPE = "small"  # small: 2 vCPU, default: 4 vCPU (see docs.boat.dev/machines)
OUTPUTS = "entry.json results.jsonl benchling.json"
BENCHLING = ("BENCHLING_TENANT", "BENCHLING_CLIENT_ID", "BENCHLING_CLIENT_SECRET", "BENCHLING_FOLDER_ID")

ap = argparse.ArgumentParser()
ap.add_argument("-n", "--rounds", type=int, default=ROUNDS)
ap.add_argument("--keep", action="store_true", help="stop and keep a snapshot instead of deleting")
args = ap.parse_args()

# The harness uses the standard library only, so the sandbox's own python3 runs it.
command = f"set -e; python3 loop.py {args.rounds}; mkdir -p results && cp {OUTPUTS} results/"
config = Configuration(host="https://boat.dev/api/v1", access_token=os.environ["BOAT_API_KEY"])
start = time.monotonic()
code = None

with ApiClient(config) as client:
    boat = BoatApi(client)
    sandbox_id = boat.create(create_sandbox_request=CreateSandboxRequest(
        type=SANDBOX_TYPE,
        ttl_seconds=3600,  # boat stops the sandbox after this, even if this script dies
        snapshots=args.keep,
        env={k: os.environ[k] for k in ("FLUX_API_KEY", *BENCHLING) if os.environ.get(k)},
        labels={"workbook": HERE.name},
    )).sandbox.id
    try:
        wait_until_ready(boat, sandbox_id)
        ready = time.monotonic() - start
        push_dir(boat, sandbox_id, str(HERE / "harness"), "harness")
        for frame in run_command(boat, sandbox_id, command, cwd="harness"):
            if frame["type"] in ("stdout", "stderr"):
                print(frame["data"], end="")
            elif frame["type"] == "exit":
                code = frame["exitCode"]
        if code == 0:
            pull_dir(boat, sandbox_id, "harness/results", str(HERE / "results"))
    finally:
        if args.keep:
            boat.stop(sandbox_id)
        else:
            boat.delete_sandbox(sandbox_id=sandbox_id, x_ascii_confirm_delete=sandbox_id)

    usage = boat.usage(sandbox_id)  # answers for 30 days after a delete
    run = {"date": date.today().isoformat(), "rounds": args.rounds, "exit_code": code,
           "sandbox_type": usage.sandbox_type, "ready_seconds": round(ready),
           "total_seconds": round(time.monotonic() - start), "billed_seconds": usage.seconds,
           "dollars": usage.dollars}
    print(json.dumps(run, indent=1))
    if code == 0:
        (HERE / "results" / "run.json").write_text(json.dumps(run, indent=1) + "\n")

raise SystemExit(code if isinstance(code, int) else 1)
