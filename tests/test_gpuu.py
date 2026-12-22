"""Run with: python3 -m unittest discover -s tests -p test_gpuu.py"""

import contextlib
import ctypes
import importlib.util
import io
import json
import multiprocessing
import os
import pwd
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "fish/functions/__gpuu.py"
spec = importlib.util.spec_from_file_location("gpuu", SCRIPT)
gpuu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gpuu)


def device(index=0, users=()):
    return dict(
        index=index,
        uuid="GPU-a",
        name="Test GPU",
        processes=[
            dict(pid=100 + i, user=user, start_ticks=10 + i, memory=1024, name="job")
            for i, user in enumerate(users)
        ],
    )


def run_collector(directory):
    class FakeNVML:
        def sample(self):
            value = json.loads((directory / "input.json").read_text())
            if isinstance(value, str):
                raise RuntimeError(value)
            return value

        def close(self):
            pass

    gpuu.collect(directory, factory=FakeNVML)


class CollectorTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="gpuu-test-")
        self.directory = Path(self.temporary.name)
        self.children = []

    def tearDown(self):
        for child in self.children:
            if child.is_alive():
                child.terminate()
            child.join(timeout=4)
            if child.is_alive():
                child.kill()
                child.join()
        self.temporary.cleanup()

    def input(self, value):
        target = self.directory / "next-input.json"
        target.write_text(json.dumps(value))
        target.replace(self.directory / "input.json")

    def start(self):
        child = multiprocessing.get_context("fork").Process(
            target=run_collector, args=(self.directory,)
        )
        child.start()
        self.children.append(child)
        return child

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            state = gpuu.read_state(self.directory)
            if predicate(state):
                return state
            time.sleep(0.03)
        self.fail("Collector state did not converge: %r" % state)

    def test_background_collection_records_jobs_without_report_calls(self):
        self.input([device(users=("alice", "bob"))])
        child = self.start()
        active = self.wait_for(lambda s: "GPU-a" in s["history"])
        self.assertEqual(active["history"]["GPU-a"]["users"], ["alice", "bob"])
        self.assertTrue(gpuu.collector_running(self.directory))

        self.input([device(index=3)])
        idle = self.wait_for(
            lambda s: s["devices"] and not s["devices"][0]["processes"]
        )
        self.assertEqual(idle["devices"][0]["index"], 3)
        self.assertEqual(idle["history"]["GPU-a"]["users"], ["alice", "bob"])
        self.assertGreaterEqual(
            idle["history"]["GPU-a"]["time"], active["history"]["GPU-a"]["time"]
        )

        with contextlib.redirect_stdout(io.StringIO()) as output:
            gpuu.show(self.directory)
        self.assertIn("idle", output.getvalue())
        self.assertIn("by alice, bob", output.getvalue())
        self.assertIn("GPU 3", output.getvalue())

        child.terminate()
        child.join(timeout=4)
        stopped = gpuu.read_state(self.directory)
        self.assertTrue(stopped["stopped"])
        self.assertFalse(gpuu.collector_running(self.directory))
        self.start()
        restarted = self.wait_for(lambda s: not s.get("stopped", True))
        self.assertEqual(restarted["history"], stopped["history"])
        self.assertEqual(restarted["collection_started"], stopped["collection_started"])

    def test_root_processes_are_ignored(self):
        self.input([device(users=("root",))])
        self.start()
        idle = self.wait_for(lambda s: s["devices"])
        self.assertEqual(idle["devices"][0]["processes"], [])
        self.assertNotIn("GPU-a", idle["history"])
        self.input([device(users=("root", "alice"))])
        active = self.wait_for(lambda s: "GPU-a" in s["history"])
        self.assertEqual(active["history"]["GPU-a"]["users"], ["alice"])
        self.assertEqual(
            [p["user"] for p in active["devices"][0]["processes"]], ["alice"]
        )

    def test_query_failure_does_not_erase_history_or_report_idle(self):
        self.input([device(users=("alice",))])
        self.start()
        self.wait_for(lambda s: "GPU-a" in s["history"])
        self.input("driver unavailable")
        failed = self.wait_for(lambda s: s.get("error") == "driver unavailable")
        self.assertEqual(failed["history"]["GPU-a"]["users"], ["alice"])
        with contextlib.redirect_stdout(io.StringIO()) as output:
            gpuu.show(self.directory)
        self.assertIn("current activity unknown", output.getvalue())
        self.assertNotIn("  idle", output.getvalue())
        self.input([device(users=("bob",))])
        recovered = self.wait_for(
            lambda s: (
                s.get("error") is None
                and s["history"].get("GPU-a", {}).get("users") == ["bob"]
            )
        )
        self.assertGreater(recovered["updated"], failed["updated"])

    def test_usage_seconds_are_split_and_flushed_on_stop(self):
        self.input([device(users=("alice", "bob"))])
        child = self.start()
        self.wait_for(lambda s: s.get("usage", {}).get("gpus", {}).get("GPU-a", {}).get("observed", 0) > 0.6)
        child.terminate()
        child.join(timeout=4)
        self.assertNotIn("usage", gpuu.read_state(self.directory))
        lines = (self.directory / "usage.jsonl").read_text().splitlines()
        entry = json.loads(lines[-1])
        self.assertEqual(entry["gpu"], "GPU-a")
        self.assertAlmostEqual(entry["users"]["alice"], entry["users"]["bob"])
        self.assertAlmostEqual(entry["users"]["alice"] * 2, entry["observed"], places=3)

    def test_usage_separates_computing_from_holding(self):
        state = {}
        busy = dict(pid=1, user="alice", start_ticks=1, memory=1, name="job", sm=80)
        idle = dict(pid=2, user="bob", start_ticks=1, memory=1, name="job", sm=0)
        unknown = dict(pid=3, user="carol", start_ticks=1, memory=1, name="job", sm=None)
        gpuu.record_usage(self.directory, state, [dict(device(), processes=[busy, idle, unknown])], 3600.0, 3.0)
        gpu = state["usage"]["gpus"]["GPU-a"]
        self.assertEqual(gpu["users"], {"alice": 1.0, "bob": 1.0, "carol": 1.0})
        self.assertEqual(gpu["measured"], {"alice": 1.0, "bob": 1.0})
        self.assertEqual(gpu["active"], {"alice": 1.0})

    def test_duplicate_collectors_exit_without_replacing_running_one(self):
        self.input([device()])
        first = self.start()
        self.wait_for(lambda s: s.get("pid") == first.pid)
        duplicate = self.start()
        duplicate.join(timeout=2)
        self.assertEqual(duplicate.exitcode, 0)
        self.assertEqual(gpuu.read_state(self.directory)["pid"], first.pid)
        self.assertTrue(first.is_alive())

    def test_corrupt_history_is_not_silently_overwritten(self):
        (self.directory / "state.json").write_text("broken")
        with self.assertRaises(RuntimeError):
            gpuu.read_state(self.directory)
        self.assertEqual((self.directory / "state.json").read_text(), "broken")

    def test_live_and_exited_process_identity(self):
        identity = gpuu.process_identity(os.getpid())
        self.assertEqual(identity["user"], pwd.getpwuid(os.getuid()).pw_name)
        self.assertGreater(identity["start_ticks"], 0)
        self.assertIsNone(gpuu.process_identity(999999999))

    def test_unreadable_but_live_process_is_kept_as_unknown(self):
        with mock.patch("builtins.open", side_effect=FileNotFoundError):  # /proc hidepid
            self.assertEqual(gpuu.process_identity(os.getpid())["user"], "?")

    def test_collector_running_older_code_is_restarted(self):
        running = mock.Mock(return_value=True)
        states = [dict(code="older"), dict(code=gpuu.CODE, stopped=False, updated=time.time())]
        with (mock.patch.object(gpuu, "collector_running", running),
              mock.patch.object(gpuu, "read_state", side_effect=states),
              mock.patch.object(gpuu, "preflight"),
              mock.patch.object(gpuu, "managed_service_exists", return_value=False),
              mock.patch.object(gpuu, "stop_collector") as stop,
              mock.patch.object(gpuu.subprocess, "Popen") as launch):
            gpuu.ensure_running(self.directory)
        stop.assert_called_once_with(self.directory)
        launch.assert_called_once()

    def test_collector_running_current_code_is_left_alone(self):
        self.input([device()])
        self.start()
        self.wait_for(lambda s: s["devices"])
        with mock.patch.object(gpuu, "stop_collector") as stop:
            gpuu.ensure_running(self.directory)
        stop.assert_not_called()


class FakeSystem:
    """systemctl/loginctl for one user; records which commands ran."""

    def __init__(self, linger=False, enabled=False, may_linger=True):
        self.linger, self.enabled, self.may_linger, self.ran = linger, enabled, may_linger, []

    def __call__(self, *command):
        self.ran.append(command)
        code, out, err = 0, "", ""
        if command[:2] == ("loginctl", "show-user"):
            out = "yes\n" if self.linger else "no\n"
        elif "enable-linger" in command:
            code, err = (0, "") if self.may_linger else (1, "Access denied")
            self.linger = self.linger or self.may_linger
        elif command[:3] == ("systemctl", "--user", "is-enabled"):
            code = 0 if self.enabled else 1
        elif command[:3] == ("systemctl", "--user", "enable"):
            self.enabled = True
        return mock.Mock(returncode=code, stdout=out, stderr=err)


class BootTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="gpuu-test-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        for patch in (mock.patch.dict(os.environ, XDG_CONFIG_HOME=temporary.name),
                      mock.patch.object(gpuu, "preflight"),
                      mock.patch.object(gpuu, "stop_collector"),
                      mock.patch.object(gpuu, "ensure_running")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_setup_makes_the_collector_start_at_boot(self):
        with mock.patch.object(gpuu, "run", FakeSystem()):
            self.assertFalse(gpuu.starts_at_boot(self.directory))
            gpuu.start_at_boot(self.directory)
            self.assertTrue(gpuu.starts_at_boot(self.directory))
        # A driver that loads late must delay the collector, not cancel it.
        self.assertNotIn("Condition", gpuu.unit_file().read_text())

    def test_each_missing_piece_means_not_set_up(self):
        with mock.patch.object(gpuu, "run", FakeSystem()):
            gpuu.start_at_boot(self.directory)
        for system in (FakeSystem(linger=False, enabled=True), FakeSystem(linger=True, enabled=False)):
            with mock.patch.object(gpuu, "run", system):
                self.assertFalse(gpuu.starts_at_boot(self.directory))
        gpuu.unit_file().write_text("# Managed by ,gpuu\nolder version")
        with mock.patch.object(gpuu, "run", FakeSystem(linger=True, enabled=True)):
            self.assertFalse(gpuu.starts_at_boot(self.directory))

    def test_refused_linger_names_the_command_to_run(self):
        with mock.patch.object(gpuu, "run", FakeSystem(may_linger=False)):
            with self.assertRaisesRegex(RuntimeError, "sudo loginctl enable-linger"):
                gpuu.start_at_boot(self.directory)
        self.assertFalse(gpuu.unit_file().exists())


class FakeDriver:
    """NVML entry points returning fixed process lists and utilization samples."""

    def __init__(self):
        self.compute, self.graphics, self.samples = [], [], []

    def fill(self, pids, count, entries):
        for i, pid in enumerate(pids):
            entries[i].pid = pid
        count._obj.value = len(pids)
        return 0

    def nvmlDeviceGetComputeRunningProcesses_v3(self, handle, count, entries):
        return self.fill(self.compute, count, entries)

    def nvmlDeviceGetGraphicsRunningProcesses_v3(self, handle, count, entries):
        return self.fill(self.graphics, count, entries)

    def nvmlDeviceGetProcessUtilization(self, handle, buffer, count, since):
        if buffer is None:
            count._obj.value = len(self.samples)
            return 7 if self.samples else 6
        for i, (pid, timestamp, sm) in enumerate(self.samples):
            buffer[i].pid, buffer[i].timestamp, buffer[i].sm = pid, timestamp, sm
        count._obj.value = len(self.samples)
        return 0


class NVMLTest(unittest.TestCase):
    def setUp(self):
        self.nvml = gpuu.NVML.__new__(gpuu.NVML)
        self.nvml.lib = self.driver = FakeDriver()
        self.nvml.readings = {}
        self.nvml.devices = [(ctypes.c_void_p(), 0, "GPU-a", "Test GPU")]

    def test_only_compute_processes_count_as_use(self):
        me, desktop = os.getpid(), os.getppid()
        self.driver.compute, self.driver.graphics = [me], [desktop, me]
        self.assertEqual([p["pid"] for p in self.nvml.sample()[0]["processes"]], [me])

    def test_exited_process_is_not_use(self):
        self.driver.compute = [999999999]
        self.assertEqual(self.nvml.sample()[0]["processes"], [])

    def test_utilization_does_not_depend_on_the_driver_clock(self):
        # Desktop drivers stamp samples with wall time; the GB10's clock has its own zero.
        for epoch in (int(time.time() * 1e6), 327_089_980_000):
            self.nvml.readings = {}
            read = lambda now: self.nvml.process_utilization(None, "GPU-a", now)
            self.driver.samples = [(7, epoch, 40)]
            self.assertIsNone(read(100.0))  # Could be left over from long ago.
            self.driver.samples = [(7, epoch + 250_000, 42)]
            self.assertEqual(read(100.25), {7: 42})
            self.assertEqual(read(100.75), {7: 42})  # Same sample, still recent.
            self.assertEqual(read(103.0), {})  # No new sample: no longer computing.


if __name__ == "__main__":
    unittest.main()
