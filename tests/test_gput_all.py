import contextlib
import datetime as dt
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fish/functions"))
import __gput as gput


class AllMachinesTest(unittest.TestCase):
    def test_dotfiles_hosts(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / ".env"
            path.write_text('SSH_MACHINES="one user@two one" # hosts\n')
            self.assertEqual(gput.configured_hosts(path), ["one", "user@two"])
            path.write_text('SSH_MACHINES=""\n')
            with self.assertRaisesRegex(ValueError, "SSH_MACHINES"):
                gput.configured_hosts(path)

    def test_remote_report_and_partial_failure(self):
        lines = self.remote_report(["-g", "0", "--user", "alice"])
        self.assertIn("1/1 occupied now (alice)  |  0.5 GPU-h  50% used  3% recorded  alice 0.5h", lines[1])
        self.assertIn("GPU 0  occupied (alice)  |  0.5 GPU-h  50% used  3% recorded  alice 0.5h", lines[2])
        self.assertIn("offline  error: timed out", lines[3])
        self.assertIn("now unknown  |  0.5 GPU-h", lines[4])
        self.assertIn("GPU 0  now unknown", lines[5])
        self.assertNotIn("GPU 1", "".join(lines))

    def test_all_gpus(self):
        lines = self.remote_report([])
        self.assertIn("1/2 occupied now (alice)  |  1.5 GPU-h  75% used", lines[1])
        self.assertIn("GPU 0  occupied (alice)  |  0.5 GPU-h  50% used", lines[2])
        self.assertIn("GPU 1  free  |  1.0 GPU-h  100% used", lines[3])

    def remote_report(self, args):
        now = dt.datetime(2026, 11, 11, 12).timestamp()
        devices = [dict(uuid="a", index=0, processes=[dict(user="alice")]), dict(uuid="b", index=1, processes=[])]
        records = {
            (now - 86400, "a"): dict(index=0, name="GPU", observed=3600, users={"alice": 1800}),
            (now - 3600, "b"): dict(index=1, name="GPU", observed=3600, users={"bob": 3600}),
        }

        def ssh(command, *, input, **kwargs):
            host = command[-2]
            if host == "offline":
                raise subprocess.TimeoutExpired(command, 15)
            state = dict(devices=devices, updated=now if host == "one" else now - 60)
            with (mock.patch.object(gput.gpuu, "read_state", return_value=state),
                  contextlib.redirect_stdout(io.StringIO()) as out):
                exec(input, {})
            return subprocess.CompletedProcess(command, 0, stdout=out.getvalue(), stderr="")

        with (mock.patch.object(sys, "argv", [",gput", "--all", "2", *args]),
              mock.patch.object(gput, "configured_hosts", return_value=["one", "offline", "stale"]),
              mock.patch.object(gput, "ThreadPoolExecutor") as pool,
              mock.patch.object(gput.subprocess, "run", side_effect=ssh),
              mock.patch.object(gput.time, "time", return_value=now),
              mock.patch.object(gput.gpuu, "cache_directory"),
              mock.patch.object(gput.gpuu, "ensure_running") as start,
              mock.patch.object(gput, "load_usage", return_value=records),
              contextlib.redirect_stdout(io.StringIO()) as output):
            pool.return_value.__enter__.return_value.map = map
            self.assertEqual(gput.main(), 1)
            start.assert_not_called()
        return output.getvalue().splitlines()
