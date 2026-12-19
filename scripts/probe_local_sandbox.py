"""Exercise the local worker boundary using synthetic input only."""

import argparse
import errno
import json
import os
from pathlib import Path
import socket
import subprocess
import sys


CGROUP = Path("/sys/fs/cgroup")
INPUT = Path("/probe/in")
OUTPUT = Path("/probe/out")


def counters(file_name):
    return {
        key: int(value)
        for key, value in (line.split() for line in (CGROUP / file_name).read_text().splitlines())
    }


def check_sandbox(cpus, cpu_slots, memory_mib):
    assert os.geteuid() != 0, "Worker is running as root"
    status = Path("/proc/self/status").read_text()
    assert "NoNewPrivs:\t1" in status, "Privilege escalation is enabled"
    assert "CapEff:\t0000000000000000" in status, "Effective capabilities remain"

    assert (INPUT / "fixture.txt").read_text().strip() == "synthetic-only"
    assert not Path("/probe/unmounted.txt").exists(), "Unstaged host fixture is visible"
    assert not Path("/var/run/docker.sock").exists(), "Docker socket is visible"
    for target in (INPUT / "fixture.txt", Path("/probe/root-write.txt")):
        try:
            target.write_text("unexpected write")
        except OSError as error:
            assert error.errno == errno.EROFS, (target, error)
        else:
            raise AssertionError(f"Unexpected writable path: {target}")
    (OUTPUT / "receipt.txt").write_text("allowed staged read and output write\n")

    assert socket.if_nameindex() == [(1, "lo")], "A non-loopback interface is visible"
    # Connecting a UDP socket checks routing without sending a packet.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        try:
            connection.connect(("192.0.2.1", 9))
        except OSError as error:
            assert error.errno in {errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EACCES}
        else:
            raise AssertionError("An outbound route is available")

    quota, period = map(int, (CGROUP / "cpu.max").read_text().split())
    assert quota / period == cpus, (quota, period)
    assert len(os.sched_getaffinity(0)) == cpu_slots
    assert int((CGROUP / "memory.max").read_text()) == memory_mib * 1024**2
    assert (CGROUP / "memory.swap.max").read_text().strip() == "0"
    return {"cpu_quota": quota / period, "cpu_slots": cpu_slots, "memory_mib": memory_mib}


def check_limit_pressure():
    assert len(os.sched_getaffinity(0)) >= 2
    before = counters("cpu.stat")["nr_throttled"]
    burn = "import time\nend = time.process_time() + 1\nwhile time.process_time() < end: pass"
    workers = [subprocess.Popen([sys.executable, "-c", burn]) for _ in range(2)]
    try:
        for worker in workers:
            assert worker.wait(timeout=15) == 0
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
                worker.wait()
    throttled = counters("cpu.stat")["nr_throttled"] - before
    assert throttled > 0, "CPU quota did not show any throttling under pressure"

    before = counters("memory.events")["oom_kill"]
    child = subprocess.run(
        [sys.executable, "-c", "fixture = bytearray(192 * 1024**2)"],
        timeout=15,
    )
    killed = counters("memory.events")["oom_kill"] - before
    assert child.returncode == -9 and killed > 0, (child.returncode, killed)
    return {"cpu_throttle_events": throttled, "contained_memory_oom_kills": killed}


def check_gpu():
    import torch

    assert torch.cuda.device_count() == 1, "Expected one assigned GPU"
    torch.cuda.set_per_process_memory_fraction(0.10)
    sys.path.insert(0, "/workspace/tests")
    from test_smoke import test_gsplat_rasterization

    test_gsplat_rasterization()
    torch.cuda.synchronize()
    return {
        "device": torch.cuda.get_device_name(0),
        "pytorch_peak_reserved_mib": torch.cuda.max_memory_reserved() / 1024**2,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("isolated", "pressure", "gpu"))
    parser.add_argument("--cpu-quota", type=int, required=True)
    parser.add_argument("--cpu-slots", type=int, required=True)
    parser.add_argument("--memory-mib", type=int, required=True)
    args = parser.parse_args()
    result = check_sandbox(args.cpu_quota, args.cpu_slots, args.memory_mib)
    if args.mode != "gpu":
        assert not tuple(Path("/dev").glob("nvidia*")), "GPU device exposed to a CPU probe"
        assert not Path("/dev/dxg").exists(), "WSL GPU device exposed to a CPU probe"
    if args.mode == "pressure":
        assert args.cpu_quota == 1 and args.memory_mib == 128
        result.update(check_limit_pressure())
    elif args.mode == "gpu":
        result.update(check_gpu())
    print(json.dumps({"mode": args.mode, "status": "passed", **result}), flush=True)


if __name__ == "__main__":
    main()
