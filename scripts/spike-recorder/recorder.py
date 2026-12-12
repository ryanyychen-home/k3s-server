#!/usr/bin/env python3
"""Temporary, bounded host diagnostics. Reads procfs, never process arguments."""

import argparse
from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import signal
import socket
import time


MIB = 1024 * 1024
HZ = os.sysconf("SC_CLK_TCK")
PAGE = os.sysconf("SC_PAGE_SIZE")


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def notify_ready():
    address = os.environ.get("NOTIFY_SOCKET")
    if address:
        if address.startswith("@"):
            address = "\0" + address[1:]
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            channel.connect(address)
            channel.sendall(b"READY=1")


def read_stat(path):
    text = path.read_text()
    end = text.rindex(")")
    fields = text[end + 2:].split()
    return {
        "name": text[text.index("(") + 1:end],
        "state": fields[0],
        "ppid": int(fields[1]),
        "ticks": int(fields[11]) + int(fields[12]),
        "threads": int(fields[17]),
        "start_ticks": int(fields[19]),
        "rss_bytes": int(fields[21]) * PAGE,
    }


def pressure():
    result = {}
    for resource in ("cpu", "io", "memory"):
        try:
            for line in Path(f"/proc/pressure/{resource}").read_text().splitlines():
                parts = line.split()
                if parts[0] == "some":
                    values = dict(item.split("=") for item in parts[1:])
                    result[resource] = {
                        "total_us": int(values["total"]),
                        "avg10_percent": float(values["avg10"]),
                    }
        except (OSError, ValueError):
            pass
    return result


def system_sample(previous=None):
    now = time.monotonic()
    counters = {}
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith(("procs_running ", "procs_blocked ")):
            key, value = line.split()
            counters[key] = int(value)
    psi = pressure()
    for name, values in psi.items():
        old = (previous or {}).get("pressure", {}).get(name)
        values["interval_percent"] = (
            min(100, max(0, 100 * (values["total_us"] - old["total_us"])
                         / ((now - previous["monotonic"]) * 1_000_000)))
            if old and now > previous["monotonic"] else None
        )
    # The recorder itself is running when it reads procs_running.
    return {
        "utc": utc(), "monotonic": now,
        "load": list(os.getloadavg()),
        "runnable_raw": counters.get("procs_running", 0),
        "runnable_excluding_recorder": max(0, counters.get("procs_running", 0) - 1),
        "blocked": counters.get("procs_blocked", 0), "pressure": psi,
    }


class Triggers:
    def __init__(self, cores):
        self.cores = cores
        self.queue_streak = 0

    def check(self, sample):
        self.queue_streak = (self.queue_streak + 1
                             if sample["runnable_excluding_recorder"] > self.cores else 0)
        reasons = []
        if self.queue_streak >= 2:
            reasons.append("runnable_tasks_above_cpu_count")
        if sample["blocked"] > 0:
            reasons.append("blocked_tasks")
        for name, threshold in (("cpu", 20), ("io", 5), ("memory", 2)):
            value = sample["pressure"].get(name, {}).get("interval_percent")
            if value is not None and value >= threshold:
                reasons.append(f"{name}_pressure")
        if sample["load"][0] > self.cores:
            reasons.append("load_average_fallback")
        return reasons


def workload_names():
    """Log filenames supply Kubernetes names without API calls or credentials."""
    result = {}
    try:
        for entry in Path("/var/log/containers").iterdir():
            parts = entry.name.removesuffix(".log").split("_", 2)
            if len(parts) != 3 or "-" not in parts[2]:
                continue
            container, container_id = parts[2].rsplit("-", 1)
            if re.fullmatch(r"[a-f0-9]{64}", container_id):
                result[container_id] = {
                    "pod": parts[0], "namespace": parts[1], "container": container,
                }
    except OSError:
        pass
    return result


class ProcessSampler:
    def __init__(self):
        self.previous = {}
        self.last_time = None
        self.groups = {}
        self.names = {}
        self.next_names = 0

    def sample(self, detailed=False):
        now = time.monotonic()
        elapsed = now - self.last_time if self.last_time else None
        uptime = float(Path("/proc/uptime").read_text().split()[0])
        if now >= self.next_names:
            self.names = workload_names()
            self.next_names = now + 30
        names = self.names
        current, rows, blocked_threads = {}, [], []
        for directory in Path("/proc").iterdir():
            if not directory.name.isdigit():
                continue
            try:
                stat = read_stat(directory / "stat")
                pid = int(directory.name)
                identity = (pid, stat["start_ticks"])
                old = self.previous.get(identity)
                io = {}
                try:
                    for line in (directory / "io").read_text().splitlines():
                        key, value = line.split(":", 1)
                        if key in ("read_bytes", "write_bytes"):
                            io[key] = int(value)
                except OSError:
                    pass
                current[identity] = {"ticks": stat["ticks"], **io}
                row = {"pid": pid, **stat, "recorder": pid == os.getpid()}
                age = max(1 / HZ, uptime - stat["start_ticks"] / HZ)
                born_since_last_sample = bool(elapsed and age <= elapsed)
                row["cpu_percent_one_core"] = (
                    max(0, stat["ticks"] - old["ticks"]) / HZ / elapsed * 100
                    if old and elapsed else
                    stat["ticks"] / HZ / age * 100 if born_since_last_sample else None
                )
                row["born_since_last_sample"] = born_since_last_sample
                for key in ("read_bytes", "write_bytes"):
                    row[key + "_per_second"] = (
                        max(0, io[key] - old[key]) / elapsed
                        if old and elapsed and key in io and key in old else
                        io[key] / age if born_since_last_sample and key in io else None
                    )
                group = self.groups.get(identity)
                if group is None:
                    try:
                        lines = (directory / "cgroup").read_text().strip().splitlines()
                        group = next((g.split(":", 2)[2] for g in lines if g.startswith("0::")), "")
                    except OSError:
                        group = ""
                    self.groups[identity] = group
                row["cgroup"] = group
                match = re.search(r"cri-containerd-([a-f0-9]{64})", group)
                if match:
                    row["container_id"] = match[1]
                    row.update(names.get(match[1], {}))
                rows.append(row)
                if detailed:
                    for task in (directory / "task").iterdir():
                        try:
                            thread = read_stat(task / "stat")
                            if thread["state"] == "D" and len(blocked_threads) < 64:
                                blocked_threads.append({
                                    "pid": pid, "tid": int(task.name), "name": thread["name"],
                                    "wait_channel": (task / "wchan").read_text().strip(),
                                    "cgroup": group,
                                })
                        except (OSError, ValueError, IndexError):
                            pass
            except (OSError, ValueError, IndexError):
                continue
        self.previous, self.last_time = current, now
        self.groups = {identity: self.groups[identity] for identity in current if identity in self.groups}
        # Keep leaders and blocked processes, not hundreds of idle rows per second.
        cpu = sorted(rows, key=lambda r: r["cpu_percent_one_core"] or 0, reverse=True)[:15]
        disk = sorted(rows, key=lambda r: (r["read_bytes_per_second"] or 0)
                      + (r["write_bytes_per_second"] or 0), reverse=True)[:15]
        selected = {r["pid"]: r for r in cpu + disk + [
            r for r in rows if r["state"] == "D" or r["born_since_last_sample"]]}
        return {"utc": utc(), "interval_seconds": elapsed,
                "process_count": len(rows), "processes": list(selected.values())[:64],
                "blocked_threads_sampled": detailed, "blocked_threads": blocked_threads}


def prune(directory, budget, max_age=7 * 86400):
    now = time.time()
    files = []
    for path in directory.glob("capture-*.jsonl"):
        if path.is_symlink() or not path.is_file():
            continue
        info = path.stat()
        if now - info.st_mtime > max_age:
            path.unlink()
        else:
            files.append((info.st_mtime, info.st_size, path))
    total = sum(size for _, size, _ in files)
    for _, size, path in sorted(files):
        if total <= budget:
            break
        path.unlink()
        total -= size


def extension_deadline(start, now, minimum=30, maximum=120):
    return min(start + maximum, now + minimum)


class Capture:
    LIMIT = 4 * MIB

    def __init__(self, directory, sample, reasons, history, cores):
        prune(directory, 50 * MIB - self.LIMIT)
        name = datetime.now(timezone.utc).strftime("capture-%Y%m%dT%H%M%S-%fZ.jsonl")
        self.path = directory / name
        self.stream = self.path.open("x", encoding="utf-8")
        self.size = 0
        self.started = sample["monotonic"]
        self.deadline = extension_deadline(self.started, self.started)
        self.write({"type": "header", "version": 1, "utc": sample["utc"],
                    "cpu_count": cores, "triggers": reasons,
                    "cpu_units": "100 percent = one full CPU core",
                    "prebuffer_seconds": 120, "process_interval_seconds": 5})
        for entry in history:
            if not self.write({"type": "before", **entry}):
                break

    def write(self, data):
        line = json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n"
        if self.size + len(line.encode()) > self.LIMIT - 2048:
            return False
        self.stream.write(line)
        self.stream.flush()
        self.size += len(line.encode())
        return True

    def close(self, reason):
        self.write({"type": "end", "utc": utc(), "reason": reason})
        self.stream.close()


def summarize(directory, selection):
    paths = sorted(p for p in directory.glob("capture-*.jsonl") if not p.is_symlink())
    if not paths:
        print("No captures yet.")
        return
    path = paths[-1] if selection == "latest" else directory / selection
    if path.resolve().parent != directory.resolve() or path.is_symlink():
        raise ValueError("Select a capture filename in the output directory")
    header, peak, leaders, waits = {}, {}, {}, set()
    incomplete_lines = 0
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            incomplete_lines += 1
            continue
        if row["type"] == "header":
            header = row
        if "load" in row:
            peak["load1"] = max(peak.get("load1", 0), row["load"][0])
            peak["runnable"] = max(peak.get("runnable", 0), row["runnable_excluding_recorder"])
            peak["blocked"] = max(peak.get("blocked", 0), row["blocked"])
        for process in row.get("processes", []):
            identity = (process["pid"], process["start_ticks"])
            info = leaders.setdefault(identity, {
                "pid": process["pid"], "name": process["name"],
                "workload": "/".join(filter(None, [process.get("namespace"), process.get("pod"),
                                                   process.get("container")])),
                "cgroup": process["cgroup"], "recorder": process["recorder"],
                "max_cpu_percent_one_core": 0, "max_read_bytes_per_second": 0,
                "max_write_bytes_per_second": 0,
            })
            for source, target in (("cpu_percent_one_core", "max_cpu_percent_one_core"),
                                   ("read_bytes_per_second", "max_read_bytes_per_second"),
                                   ("write_bytes_per_second", "max_write_bytes_per_second")):
                info[target] = max(info[target], process[source] or 0)
        for thread in row.get("blocked_threads", []):
            waits.add((thread["pid"], thread["name"], thread["wait_channel"]))
    ranked = list(leaders.values())
    print(json.dumps({
        "capture": path.name, "started_utc": header.get("utc"),
        "triggers": header.get("triggers"), "peak": peak,
        "incomplete_lines_skipped": incomplete_lines,
        "cpu_units": "100 percent = one full CPU core; peaks identify candidates, not proof of causation",
        "top_cpu": sorted(ranked, key=lambda p: p["max_cpu_percent_one_core"], reverse=True)[:8],
        "top_disk": sorted(ranked, key=lambda p: p["max_read_bytes_per_second"]
                           + p["max_write_bytes_per_second"], reverse=True)[:8],
        "blocked_threads": sorted(waits)[:20],
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("/var/log/spike-recorder"))
    parser.add_argument("--summary", metavar="latest|FILENAME", help="Summarize a capture and exit")
    args = parser.parse_args()
    directory = args.output
    if args.summary:
        summarize(directory, args.summary)
        return
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.umask(0o077)
    cores = os.cpu_count() or 1
    triggers, sampler = Triggers(cores), ProcessSampler()
    history = deque()
    running, manual = True, False

    def stop(*_):
        nonlocal running
        running = False

    def request(*_):
        nonlocal manual
        manual = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGUSR1, request)
    previous, active = None, None
    cooldown_until = next_process = next_prune = next_threads = 0
    print(f"Ready: {cores} CPUs; 1s watch, 5s process buffer, 120s history", flush=True)
    notify_ready()
    try:
        while running:
            sample = system_sample(previous)
            previous = sample
            now = sample["monotonic"]
            reasons = triggers.check(sample)
            if manual:
                reasons = ["manual_test"]
                if active:
                    active.close("manual_capture_requested")
                    print(f"Capture completed: {active.path.name}; manual boundary", flush=True)
                    active = None
            while history and now - history[0]["monotonic"] > 120:
                history.popleft()
            if not active and reasons and (now >= cooldown_until or manual):
                active = Capture(directory, sample, reasons, history, cores)
                next_process = 0
                next_threads = 0
                print(f"Capture started: {active.path.name}; {','.join(reasons)}", flush=True)
            manual = False
            if active and reasons and "manual_test" not in reasons:
                active.deadline = extension_deadline(active.started, now)
            if now >= next_process:
                scan_threads = active is not None and (
                    now >= next_threads or sample["blocked"] > 0 or "io_pressure" in reasons)
                processes = sampler.sample(detailed=scan_threads)
                if scan_threads:
                    next_threads = now + 5
                frame = {**sample, **processes}
                if active:
                    if not active.write({"type": "during", "triggers": reasons, **frame}):
                        active.close("size_limit")
                        print(f"Capture completed: {active.path.name}; size limit", flush=True)
                        active = None
                        cooldown_until = now + 300
                if not history or now - history[-1]["monotonic"] >= 5:
                    history.append(frame)
                next_process = now + (1 if active else 5)
            if active and time.monotonic() >= active.deadline:
                active.close("quiet_or_duration_limit")
                print(f"Capture completed: {active.path.name}", flush=True)
                active = None
                cooldown_until = time.monotonic() + 300
            if now >= next_prune:
                prune(directory, 50 * MIB - (Capture.LIMIT if active else 0))
                next_prune = now + 3600
            time.sleep(max(0.05, 1 - (time.monotonic() - now)))
    finally:
        if active:
            active.close("service_stopped")
        print("Stopped", flush=True)


if __name__ == "__main__":
    main()
