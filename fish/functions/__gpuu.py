#!/usr/bin/env python3
import argparse
import ctypes as ct
import datetime as dt
import fcntl
import hashlib
import json
import math
import os
import pwd
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

INTERVAL = 0.25
SCRIPT = Path(__file__).resolve()
CODE = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()[:12]  # Tells an outdated collector apart.
UNIT = "gpuu.service"
IGNORED_USERS = {"root"}
MIN_HUMAN_UID = 1000  # UIDs below this are system/service accounts on most Linux distros.
MAX_GAP = 2.0  # Longer gaps between samples (suspend, stalls) aren't counted as observed.
ACTIVE_SM = 5  # A process computing at >= this SM % is busy; below it, it only holds the GPU.
UTIL_STALE = 2.5  # Seconds without a new SM sample before a process counts as idle (busy ones: up to 1.6).


class ProcessInfo(ct.Structure):
    # nvmlProcessInfo_t, used by the v3 process query entry points.
    _fields_ = [
        ("pid", ct.c_uint),
        ("memory", ct.c_ulonglong),
        ("gpu_instance", ct.c_uint),
        ("compute_instance", ct.c_uint),
    ]


class UtilizationSample(ct.Structure):
    # nvmlProcessUtilizationSample_t
    _fields_ = [
        ("pid", ct.c_uint),
        ("timestamp", ct.c_ulonglong),
        ("sm", ct.c_uint),
        ("memory", ct.c_uint),
        ("encoder", ct.c_uint),
        ("decoder", ct.c_uint),
    ]


class NVML:
    def __init__(self):
        self.lib = ct.CDLL("libnvidia-ml.so.1")
        self.lib.nvmlErrorString.restype = ct.c_char_p
        self.readings = {}  # {uuid: {pid: (driver timestamp, SM %, when that sample was new)}}
        self.check(self.lib.nvmlInit_v2())
        try:
            count = ct.c_uint()
            self.check(self.lib.nvmlDeviceGetCount_v2(ct.byref(count)))
            self.devices = []
            for index in range(count.value):
                handle = ct.c_void_p()
                self.check(
                    self.lib.nvmlDeviceGetHandleByIndex_v2(index, ct.byref(handle)),
                )
                uuid, name = ct.create_string_buffer(96), ct.create_string_buffer(256)
                self.check(self.lib.nvmlDeviceGetUUID(handle, uuid, len(uuid)))
                self.check(self.lib.nvmlDeviceGetName(handle, name, len(name)))
                self.devices.append(
                    (handle, index, uuid.value.decode(), name.value.decode()),
                )
            if not self.devices:
                raise RuntimeError("No NVIDIA GPUs detected")
        except Exception:
            self.close()
            raise

    def check(self, result):
        if result:
            raise RuntimeError(self.lib.nvmlErrorString(result).decode())

    def close(self):
        self.lib.nvmlShutdown()

    def compute_pids(self, handle):
        """PIDs using the GPU to compute. Desktops (Xorg, gnome-shell) are graphics-only."""
        size = 32
        for _ in range(8):
            count = ct.c_uint(size)
            entries = (ProcessInfo * size)()
            result = self.lib.nvmlDeviceGetComputeRunningProcesses_v3(handle, ct.byref(count), entries)
            if result == 7:  # NVML_ERROR_INSUFFICIENT_SIZE; process count changed.
                size = max(size * 2, count.value + 16)
                continue
            self.check(result)
            return {
                entry.pid: None if entry.memory == 2**64 - 1 else entry.memory
                for entry in entries[: count.value]
            }
        raise RuntimeError("GPU process list kept changing; retrying")

    def process_utilization(self, handle, uuid, now):
        """Return {pid: SM %} for processes computing recently, or None if unknown.

        The driver keeps each process's newest sample, and its timestamps don't share a
        clock with us on every machine. So a sample is recent if its timestamp changed
        within UTIL_STALE seconds of `now`, our monotonic clock.
        """
        count = ct.c_uint(0)
        everything = ct.c_ulonglong(0)
        result = self.lib.nvmlDeviceGetProcessUtilization(handle, None, ct.byref(count), everything)
        samples = []
        if result == 7:  # NVML_ERROR_INSUFFICIENT_SIZE reports how many samples are waiting.
            count = ct.c_uint(count.value + 8)
            buffer = (UtilizationSample * count.value)()
            result = self.lib.nvmlDeviceGetProcessUtilization(handle, buffer, ct.byref(count), everything)
            samples = buffer[: count.value] if result == 0 else []
        if result in (3, 13):  # Not supported by this GPU or driver.
            return None
        if result not in (0, 6, 7):  # 6 = no samples; 7 = more arrived meanwhile.
            self.check(result)
        first = uuid not in self.readings
        readings = self.readings.setdefault(uuid, {})
        returned = set()
        for entry in samples:
            returned.add(entry.pid)
            if entry.pid not in readings or readings[entry.pid][0] != entry.timestamp:
                readings[entry.pid] = (entry.timestamp, entry.sm, now)
        recent = {}
        for pid, (_, sm, since) in list(readings.items()):
            if now - since < UTIL_STALE:
                recent[pid] = sm
            elif pid not in returned:
                del readings[pid]
        return None if first else recent  # The first samples may be left over from long ago.

    def sample(self):
        devices, identities = [], {}
        for handle, index, uuid, name in self.devices:
            try:
                utilization = self.process_utilization(handle, uuid, time.monotonic())
            except (RuntimeError, AttributeError):
                utilization = None
            processes = []
            for pid, memory in self.compute_pids(handle).items():
                if pid not in identities:
                    identities[pid] = process_identity(pid)
                if identities[pid] is None:
                    continue
                sm = None if utilization is None else utilization.get(pid, 0)
                processes.append(dict(identities[pid], pid=pid, memory=memory, sm=sm))
            devices.append(dict(index=index, uuid=uuid, name=name, processes=processes))
        return devices


def process_exited(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        pass  # Someone else's live process.
    return False


def process_identity(pid):
    """Owner and name of a live process ("?" if hidden from us), or None if it has exited."""
    try:
        with open("/proc/%s/stat" % pid) as handle:
            uid = os.fstat(handle.fileno()).st_uid
            text = handle.read()
        # comm can contain spaces or parentheses; split after its closing paren.
        name, fields = text[text.index("(") + 1 :].rsplit(")", 1)
        start_ticks = int(fields.split()[19])
        try:
            user = pwd.getpwuid(uid).pw_name
        except KeyError:
            user = str(uid)
        return dict(user=user, uid=uid, name=name, start_ticks=start_ticks)
    except (OSError, ValueError, IndexError):
        if process_exited(pid):
            return None
        return dict(user="?", uid=None, name="?", start_ticks=None)


def cache_directory():
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    host = re.sub(r"[^a-zA-Z0-9_.-]", "_", socket.gethostname())
    directory = root / "gpuu" / host
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def read_state(directory):
    try:
        with (directory / "state.json").open() as handle:
            state = json.load(handle)
        if state.get("version") != 1 or not isinstance(state.get("history"), dict):
            raise RuntimeError("Unrecognized GPU history format: %s" % directory)
        return state
    except FileNotFoundError:
        return dict(version=1, history={}, devices=[], collection_started=time.time())
    except (ValueError, AttributeError) as error:
        raise RuntimeError("Cannot read GPU history: %s" % error) from error


def write_state(directory, state):
    fd, temporary = tempfile.mkstemp(prefix="state-", dir=str(directory))
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(state, handle)
            handle.write("\n")
        os.replace(temporary, directory / "state.json")
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def collector_running(directory):
    with (directory / "collector.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


def without_ignored_users(devices):
    for device in devices:
        device["processes"] = [
            process for process in device["processes"]
            if process["user"] not in IGNORED_USERS
            and (process["uid"] is None or process["uid"] >= MIN_HUMAN_UID)
        ]
    return devices


def record_sample(state, devices, timestamp):
    for device in devices:
        if device["processes"]:
            users = sorted({process["user"] for process in device["processes"]})
            state["history"][device["uuid"]] = dict(time=timestamp, users=users)
    state.update(devices=devices, updated=timestamp, error=None)


def flush_usage(directory, state):
    """Append the in-progress hour bucket to usage.jsonl (read by ,gput)."""
    bucket = state.pop("usage", None)
    if not bucket or not bucket["gpus"]:
        return
    with (directory / "usage.jsonl").open("a") as log:
        for uuid, gpu in sorted(bucket["gpus"].items()):
            log.write(json.dumps(dict(gpu, id=bucket["id"], hour=bucket["hour"], gpu=uuid)) + "\n")


def record_usage(directory, state, devices, now, elapsed):
    """Credit elapsed seconds to each GPU; shared GPUs split time between users.

    "users" is time holding the GPU. Where SM utilization was measured, the same share
    also goes to "measured", and to "active" if any of that user's processes computed.
    """
    hour = int(now // 3600 * 3600)
    if state.get("usage") and state["usage"]["hour"] != hour:
        flush_usage(directory, state)
    bucket = state.setdefault("usage", dict(id=os.urandom(6).hex(), hour=hour, gpus={}))
    for device in devices:
        gpu = bucket["gpus"].setdefault(
            device["uuid"],
            dict(index=device["index"], name=device["name"], observed=0.0, users={}),
        )
        gpu.setdefault("measured", {})
        gpu.setdefault("active", {})
        gpu["observed"] += elapsed
        users = sorted({process["user"] for process in device["processes"]})
        for user in users:
            share = elapsed / len(users)
            gpu["users"][user] = gpu["users"].get(user, 0.0) + share
            readings = [p.get("sm") for p in device["processes"] if p["user"] == user]
            if any(sm is None for sm in readings):
                continue
            gpu["measured"][user] = gpu["measured"].get(user, 0.0) + share
            if max(readings) >= ACTIVE_SM:
                gpu["active"][user] = gpu["active"].get(user, 0.0) + share


def collect(directory, factory=NVML):
    with (directory / "collector.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        state = read_state(directory)
        flush_usage(directory, state)  # Leftover partial hour from a previous run.
        state.update(
            pid=os.getpid(),
            started=time.time(),
            interval=INTERVAL,
            stopped=False,
            code=CODE,
        )
        stopping = False

        def stop(signum, frame):
            nonlocal stopping
            stopping = True

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        monitor, last_write, previous, last_sample = None, 0, None, None
        try:
            while not stopping:
                began = time.monotonic()
                try:
                    if monitor is None:
                        monitor = factory()
                    devices = without_ignored_users(monitor.sample())
                    now, sampled = time.time(), time.monotonic()
                    record_sample(state, devices, now)
                    if last_sample is not None and sampled - last_sample <= MAX_GAP:
                        record_usage(directory, state, devices, now, sampled - last_sample)
                    last_sample = sampled
                    signature = [
                        (
                            d["uuid"],
                            [
                                (p["pid"], p["start_ticks"], p["user"],
                                 None if p.get("sm") is None else p["sm"] >= ACTIVE_SM)
                                for p in d["processes"]
                            ],
                        )
                        for d in devices
                    ]
                    delay = INTERVAL
                except (OSError, RuntimeError, AttributeError) as error:
                    state["error"] = str(error)
                    signature, delay, last_sample = str(error), 2, None
                    if monitor is not None:
                        monitor.close()
                        monitor = None
                state["heartbeat"] = time.time()
                # Persist transitions immediately, plus a heartbeat once per second.
                if signature != previous or began - last_write >= 1:
                    write_state(directory, state)
                    previous, last_write = signature, began
                time.sleep(max(0, delay - (time.monotonic() - began)))
        finally:
            if monitor is not None:
                monitor.close()
            flush_usage(directory, state)
            state["stopped"] = True
            write_state(directory, state)
    return 0


def run(*command):
    # Logins that bypass PAM lack XDG_RUNTIME_DIR, which systemctl --user needs.
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
    try:
        return subprocess.run(
            command,
            env=dict(os.environ, XDG_RUNTIME_DIR=runtime),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=10,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(str(error)) from error


def systemctl(*args):
    return run("systemctl", "--user", *args)


def unit_file():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "systemd" / "user" / UNIT


def managed_service_exists():
    target = unit_file()
    if not target.exists():
        return False
    if "# Managed by ,gpuu\n" not in target.read_text():
        raise RuntimeError("Unrelated service already exists: %s" % target)
    return True


def preflight():
    monitor = NVML()
    try:
        monitor.sample()
    finally:
        monitor.close()


def ensure_running(directory):
    """Start the collector, replacing one still running code from before an update."""
    if collector_running(directory):
        if read_state(directory).get("code") == CODE:
            return
        stop_collector(directory)
    preflight()  # Don't leave a failing daemon on machines without a GPU driver.
    managed = False
    if managed_service_exists():
        try:
            managed = systemctl("start", UNIT).returncode == 0
        except (OSError, RuntimeError):
            pass
    if not managed:
        # Detached fallback survives closing the calling shell.
        with (directory / "collector.log").open("a") as log:
            subprocess.Popen(
                [sys.executable, str(SCRIPT), "--collect"],
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                start_new_session=True,
                close_fds=True,
            )
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        state = read_state(directory)
        if collector_running(directory) and not state.get("stopped", True):
            if state.get("error"):
                raise RuntimeError("GPU collector: " + state["error"])
            if time.time() - state.get("updated", 0) < 3:
                return
        time.sleep(0.1)
    raise RuntimeError(
        "Collector did not start; see %s" % (directory / "collector.log"),
    )


def stop_collector(directory):
    if managed_service_exists():
        result = systemctl("stop", UNIT)
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
    if not collector_running(directory):
        return
    state = read_state(directory)
    pid = state.get("pid")
    try:
        # Verify the PID before signaling a detached collector; PIDs are reusable.
        args = Path("/proc/%s/cmdline" % pid).read_bytes().split(b"\0")
        if str(SCRIPT).encode() not in args or b"--collect" not in args:
            raise RuntimeError("Collector PID could not be verified")
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    deadline = time.monotonic() + 5
    while collector_running(directory) and time.monotonic() < deadline:
        time.sleep(0.1)
    if collector_running(directory):
        raise RuntimeError("Collector did not stop")


def unit_text(directory):
    def quote(value):
        return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'

    return (
        "# Managed by ,gpuu\n[Unit]\nDescription=GPU usage history for ,gput\n\n"
        "[Service]\nType=simple\nExecStart=/usr/bin/env python3 %s --collect\n"
        "Environment=%s\nRestart=on-failure\nRestartSec=5\nUMask=0077\n\n"
        "[Install]\nWantedBy=default.target\n"
        % (quote(SCRIPT), quote("XDG_CACHE_HOME=" + str(directory.parent.parent)))
    )


def lingers():
    """Whether the user's services start at boot instead of at login."""
    return run("loginctl", "show-user", str(os.getuid()), "-p", "Linger", "--value").stdout.strip() == "yes"


def starts_at_boot(directory):
    return (
        managed_service_exists()
        and unit_file().read_text() == unit_text(directory)
        and lingers()
        and systemctl("is-enabled", UNIT).returncode == 0
    )


def start_at_boot(directory):
    """Run the collector as a user service that starts at boot. Needs no administrator, usually."""
    preflight()
    managed_service_exists()  # Refuse to replace someone else's unit.
    if not lingers():
        user = pwd.getpwuid(os.getuid()).pw_name
        result = run("loginctl", "--no-ask-password", "enable-linger", user)
        if result.returncode:
            raise RuntimeError(
                "%s. Run 'sudo loginctl enable-linger %s' once, then ',gput --setup'"
                % (result.stderr.strip().rstrip("."), user)
            )
    deadline = time.monotonic() + 10  # Lingering has just started the service manager.
    while systemctl("show-environment").returncode and time.monotonic() < deadline:
        time.sleep(0.2)
    stop_collector(directory)
    target = unit_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(unit_text(directory))
    for args in (("daemon-reload",), ("enable", "--now", UNIT)):
        result = systemctl(*args)
        if result.returncode:
            raise RuntimeError(result.stderr.strip())
    ensure_running(directory)


def timestamp(value):
    return dt.datetime.fromtimestamp(value).astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


def show(directory, status_only=False):
    state = read_state(directory)
    running = collector_running(directory)
    healthy = running and not state.get("error") and time.time() - state.get("heartbeat", 0) < 5
    print(
        "Collector: %s; history since %s"
        % (
            "running (250 ms samples)" if healthy else "stopped or unavailable",
            timestamp(state["collection_started"]),
        ),
    )
    if state.get("error"):
        print("GPU query error: " + state["error"])
    if not healthy and state.get("updated"):
        print(
            "Last successful snapshot: %s (current activity unknown)" % timestamp(state["updated"]),
        )
    if status_only:
        print("History: %s" % (directory / "state.json"))
        return
    for device in state["devices"]:
        processes = device["processes"]
        print("GPU %s (%s):" % (device["index"], device["name"]))
        if healthy and processes:
            users = ", ".join(sorted({process["user"] for process in processes}))
            print("  in use by %s" % users)
            for process in processes:
                memory = "?" if process["memory"] is None else str(process["memory"] // 2**20)
                sm = process.get("sm")
                activity = "sm=?" if sm is None else "sm=%3d%% %s" % (
                    sm, "busy" if sm >= ACTIVE_SM else "IDLE (holding GPU)")
                print(
                    "  %-16s pid=%s  mem=%s MiB  %s  %s"
                    % (process["user"], process["pid"], memory, activity, process["name"]),
                )
        else:
            print("  %s" % ("idle" if healthy else "current activity unknown"))
        previous = state["history"].get(device["uuid"])
        if previous:
            print(
                "  last observed use: %s by %s"
                % (timestamp(previous["time"]), ", ".join(previous["users"])),
            )
        else:
            print("  no use recorded since collection began")


def positive_seconds(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("must be a positive number of seconds")
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a positive number of seconds")
    return value


def main():
    parser = argparse.ArgumentParser(
        prog=",gpuu",
        description="Show GPU users and last observed use; automatically start background collection.",
        epilog="History begins with collection. Sub-250 ms jobs can fall between samples. No administrator access required.",
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--start",
        action="store_true",
        help="start background collection",
    )
    modes.add_argument(
        "--stop",
        action="store_true",
        help="stop collection; retain history",
    )
    modes.add_argument(
        "--status",
        action="store_true",
        help="show collector status without starting it",
    )
    modes.add_argument(
        "--install",
        action="store_true",
        help="start collection at every boot",
    )
    modes.add_argument(
        "--watch",
        type=positive_seconds,
        metavar="SECONDS",
        help="refresh the report periodically",
    )
    modes.add_argument("--collect", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    directory = cache_directory()
    if args.collect:
        return collect(directory)
    if args.stop:
        stop_collector(directory)
        print("GPU collection stopped; history retained.")
        return 0
    if args.install:
        start_at_boot(directory)
    if not args.status:
        ensure_running(directory)
    while True:
        show(directory, status_only=args.status or args.start or args.install)
        if args.watch is None:
            return 0
        print()
        time.sleep(args.watch)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, RuntimeError) as error:
        print("Error: %s" % error, file=sys.stderr)
        sys.exit(1)
