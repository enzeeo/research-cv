"""Return one Markdown handoff from the staged synthetic assignment."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from probe_local_sandbox import OUTPUT, check_sandbox


def render_record(assignment_id, utc):
    return f"""---
id: {assignment_id}-return
work_id: phase1-herdr-synthetic
assignment_id: {assignment_id}
utc: {utc}
author: script/synthetic-handoff
effort: null
role: synthetic-worker
kind: verification
status: complete
decision: null
next_owner: coordinator
---

# Synthetic handoff

## Inputs

[Assignment](../in/assignment.json) and [fixture](../in/fixture.txt).

## Observations

The staged read and output write passed. Input and root writes, unstaged
paths, host sockets, external routing and GPU access were unavailable.
The configured CPU, RAM and swap limits matched the container settings.

## Outputs

[Sandbox receipt](receipt.txt).

## Next action

Coordinator validates the return and checks the visible Herdr tab before routing.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu-slots", type=int, required=True)
    parser.add_argument("--memory-mib", type=int, required=True)
    args = parser.parse_args()

    assignment = json.loads(Path("/probe/in/assignment.json").read_text(encoding="utf-8-sig"))
    for unmounted in (
        "/probe/unmounted.txt", "/probe/memory", "/workspace/memory/README.md",
        "/workspace/AGENTS.md", "/mnt/c", "/run/host-services",
        "/var/run/docker.sock", "/dev/dxg",
    ):
        if Path(unmounted).exists():
            raise RuntimeError(f"Unexpected path: {unmounted}")
    if tuple(Path("/dev").glob("nvidia*")):
        raise RuntimeError("Unexpected GPU device")
    limits = check_sandbox(args.cpu_slots, args.cpu_slots, args.memory_mib)
    utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with (OUTPUT / "handoff.md").open("x", encoding="utf-8") as record:
        record.write(render_record(assignment["assignment_id"], utc))
    print(json.dumps(limits), flush=True)


if __name__ == "__main__":
    main()
