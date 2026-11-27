"""Tests for archfetch. Run with: python3 -m unittest -v"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import archfetch


FAKE_OS_RELEASE = '''NAME="Arch Linux"
PRETTY_NAME="Arch Linux"
ID=arch
BUILD_ID=rolling
'''

FAKE_MEMINFO = '''MemTotal:        8000000 kB
MemFree:         1000000 kB
MemAvailable:    2000000 kB
Buffers:          100000 kB
'''

FAKE_UPTIME = '90061.42 123456.78\n'

FAKE_CPUINFO = '''processor\t: 0
vendor_id\t: GenuineIntel
model name\t: Intel(R) Core(TM) i7-8550U CPU @ 1.80GHz
'''


def make_fake_root(base: Path) -> Path:
    (base / "etc").mkdir(parents=True)
    (base / "proc").mkdir(parents=True)
    (base / "etc" / "os-release").write_text(FAKE_OS_RELEASE)
    (base / "proc" / "meminfo").write_text(FAKE_MEMINFO)
    (base / "proc" / "uptime").write_text(FAKE_UPTIME)
    (base / "proc" / "cpuinfo").write_text(FAKE_CPUINFO)
    return base


class ParseTests(unittest.TestCase):
    def test_parse_os_release_strips_quotes(self):
        data = archfetch.parse_os_release(FAKE_OS_RELEASE)
        self.assertEqual(data["PRETTY_NAME"], "Arch Linux")
        self.assertEqual(data["ID"], "arch")

    def test_parse_os_release_ignores_comments_and_blank_lines(self):
        data = archfetch.parse_os_release("# comment\n\nNAME=Test\n")
        self.assertEqual(data, {"NAME": "Test"})

    def test_parse_meminfo(self):
        data = archfetch.parse_meminfo(FAKE_MEMINFO)
        self.assertEqual(data["MemTotal"], 8000000)
        self.assertEqual(data["MemAvailable"], 2000000)

    def test_parse_uptime(self):
        self.assertAlmostEqual(archfetch.parse_uptime(FAKE_UPTIME), 90061.42)

    def test_parse_uptime_rejects_empty(self):
        with self.assertRaises(ValueError):
            archfetch.parse_uptime("   ")

    def test_parse_cpu_model(self):
        self.assertEqual(
            archfetch.parse_cpu_model(FAKE_CPUINFO),
            "Intel(R) Core(TM) i7-8550U CPU @ 1.80GHz",
        )

    def test_parse_cpu_model_fallback(self):
        self.assertEqual(archfetch.parse_cpu_model("nothing here"), "unknown")


class FormatTests(unittest.TestCase):
    def test_uptime_seconds(self):
        self.assertEqual(archfetch.format_uptime(42), "42s")

    def test_uptime_minutes(self):
        self.assertEqual(archfetch.format_uptime(38 * 60), "38m")

    def test_uptime_hours(self):
        self.assertEqual(archfetch.format_uptime(3661), "1h 1m")

    def test_uptime_days(self):
        self.assertEqual(archfetch.format_uptime(90061.42), "1d 1h 1m")

    def test_bytes(self):
        self.assertEqual(archfetch.format_bytes(512), "512 B")
        self.assertEqual(archfetch.format_bytes(1024), "1.0 KiB")
        self.assertEqual(archfetch.format_bytes(5 * 1024 ** 3), "5.0 GiB")


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_fake_root(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_collect_reads_fake_root(self):
        info = archfetch.collect(
            root=self.root,
            env={"USER": "ammar", "SHELL": "/bin/zsh", "TERM": "alacritty",
                 "XDG_CURRENT_DESKTOP": "Hyprland"},
            packages=1234,
            check_pacman=False,
        )
        self.assertEqual(info["os"], "Arch Linux")
        self.assertEqual(info["user"], "ammar")
        self.assertEqual(info["shell"], "zsh")
        self.assertEqual(info["desktop"], "Hyprland")
        self.assertEqual(info["packages"], 1234)
        self.assertEqual(info["uptime"], "1d 1h 1m")
        self.assertEqual(info["cpu"], "Intel(R) Core(TM) i7-8550U CPU @ 1.80GHz")
        self.assertEqual(info["memory_total_bytes"], 8000000 * 1024)
        self.assertEqual(info["memory_percent"], 75.0)

    def test_collect_tolerates_missing_files(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        info = archfetch.collect(root=empty, env={}, check_pacman=False)
        self.assertEqual(info["packages"], None)
        self.assertEqual(info["uptime"], "unknown")
        self.assertEqual(info["memory_percent"], 0.0)

    def test_collect_handles_malformed_uptime(self):
        (self.root / "proc" / "uptime").write_text("not-a-number\n")
        info = archfetch.collect(root=self.root, env={}, check_pacman=False)
        self.assertEqual(info["uptime"], "unknown")


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.info = archfetch.collect(
            root=make_fake_root(Path(self.tmp.name)), env={"USER": "ammar"}, packages=99,
            check_pacman=False,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_render_contains_header_and_fields(self):
        out = archfetch.render(self.info, logo=True, color=False)
        self.assertIn("ammar@", out)
        self.assertIn("Arch Linux", out)
        self.assertIn("Packages", out)
        self.assertIn("99", out)
        self.assertIn("/_/    \\_\\", out)

    def test_render_without_logo(self):
        out = archfetch.render(self.info, logo=False, color=False)
        self.assertNotIn("/\\", out)
        self.assertIn("Kernel", out)

    def test_render_color_adds_ansi(self):
        out = archfetch.render(self.info, logo=False, color=True)
        self.assertIn("\033[", out)

    def test_main_json_output(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = archfetch.main(["--json"])
        self.assertEqual(code, 0)
        data = json.loads(buffer.getvalue())
        for key in ("os", "kernel", "uptime", "memory_percent", "python"):
            self.assertIn(key, data)


if __name__ == "__main__":
    unittest.main()
