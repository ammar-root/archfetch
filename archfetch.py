#!/usr/bin/env python3
"""archfetch - a small, dependency-free system information tool for Linux.

Reads plain files under /proc and /etc, so it works on Arch Linux and on any
other Linux system without third-party packages.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional

__version__ = "1.0.0"

LOGO = r"""
    /\
   /  \
  / /\ \
 / /  \ \
/_/    \_\
"""

RESET = "\033[0m"
BOLD = "\033[1m"
CYAN = "\033[36m"
GREY = "\033[90m"


def read_text(root: Path, relative: str) -> Optional[str]:
    """Return the contents of a file under *root*, or None when it is absent."""
    try:
        return (root / relative.lstrip("/")).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def parse_os_release(text: str) -> Dict[str, str]:
    """Parse /etc/os-release (KEY=value lines, optionally quoted)."""
    data: Dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def parse_meminfo(text: str) -> Dict[str, int]:
    """Parse /proc/meminfo into a mapping of field name to kibibytes."""
    fields: Dict[str, int] = {}
    for line in text.splitlines():
        name, _, rest = line.partition(":")
        parts = rest.split()
        if not parts:
            continue
        try:
            fields[name.strip()] = int(parts[0])
        except ValueError:
            continue
    return fields


def parse_uptime(text: str) -> float:
    """Return the first field of /proc/uptime, in seconds."""
    parts = text.split()
    if not parts:
        raise ValueError("empty /proc/uptime")
    return float(parts[0])


def format_uptime(seconds: float) -> str:
    """Format seconds as e.g. '2d 4h 12m', '38m' or '42s'."""
    if seconds < 60:
        return f"{int(seconds)}s"
    total_minutes = int(seconds // 60)
    days, rem = divmod(total_minutes, 1440)
    hours, minutes = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m")
    return " ".join(parts)


def format_bytes(num_bytes: float) -> str:
    """Format a byte count with binary units."""
    units = ["B", "KiB", "MiB", "GiB", "TiB"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{value:.1f} TiB"


def parse_cpu_model(text: str) -> str:
    """Return the first 'model name' entry of /proc/cpuinfo."""
    for line in text.splitlines():
        if line.lower().startswith("model name"):
            _, _, value = line.partition(":")
            return " ".join(value.split())
    return "unknown"


def count_packages() -> Optional[int]:
    """Count installed pacman packages, or None when pacman is unavailable."""
    if shutil.which("pacman") is None:
        return None
    try:
        result = subprocess.run(
            ["pacman", "-Qq"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return len([line for line in result.stdout.splitlines() if line.strip()])


def collect(root: Path = Path("/"), env: Optional[Dict[str, str]] = None,
            packages: Optional[int] = None, check_pacman: bool = True) -> Dict[str, object]:
    """Collect system facts into a plain dictionary."""
    env = dict(os.environ if env is None else env)

    os_release_text = read_text(root, "/etc/os-release") or ""
    os_release = parse_os_release(os_release_text)
    distro = os_release.get("PRETTY_NAME") or os_release.get("NAME") or platform.system()

    meminfo_text = read_text(root, "/proc/meminfo") or ""
    meminfo = parse_meminfo(meminfo_text)
    total_kib = meminfo.get("MemTotal", 0)
    available_kib = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
    used_kib = max(total_kib - available_kib, 0)

    uptime_text = read_text(root, "/proc/uptime")
    try:
        uptime_seconds = parse_uptime(uptime_text) if uptime_text else None
    except ValueError:
        uptime_seconds = None

    cpuinfo_text = read_text(root, "/proc/cpuinfo") or ""
    cpu = parse_cpu_model(cpuinfo_text)

    if packages is None and check_pacman and root == Path("/"):
        packages = count_packages()

    try:
        disk = shutil.disk_usage("/")
        disk_used, disk_total = disk.used, disk.total
    except OSError:
        disk_used, disk_total = 0, 0

    shell = os.path.basename(env.get("SHELL", "")) or "unknown"
    desktop = (
        env.get("XDG_CURRENT_DESKTOP")
        or env.get("DESKTOP_SESSION")
        or env.get("XDG_SESSION_TYPE")
        or "tty"
    )

    return {
        "user": env.get("USER", "unknown"),
        "hostname": platform.node() or "unknown",
        "os": distro,
        "kernel": platform.release(),
        "uptime_seconds": round(uptime_seconds, 2) if uptime_seconds is not None else None,
        "uptime": format_uptime(uptime_seconds) if uptime_seconds is not None else "unknown",
        "packages": packages,
        "shell": shell,
        "desktop": desktop,
        "terminal": env.get("TERM", "unknown"),
        "cpu": cpu,
        "memory_used_bytes": used_kib * 1024,
        "memory_total_bytes": total_kib * 1024,
        "memory_percent": round(used_kib / total_kib * 100, 1) if total_kib else 0.0,
        "disk_used_bytes": disk_used,
        "disk_total_bytes": disk_total,
        "python": platform.python_version(),
    }


def render(info: Dict[str, object], logo: bool = True, color: bool = False) -> str:
    """Render collected facts as the lines archfetch prints."""
    def paint(text: str, code: str) -> str:
        return f"{code}{text}{RESET}" if color else text

    rows = [
        ("OS", info["os"]),
        ("Kernel", info["kernel"]),
        ("Uptime", info["uptime"]),
        ("Packages", info["packages"] if info["packages"] is not None else "n/a"),
        ("Shell", info["shell"]),
        ("Desktop", info["desktop"]),
        ("Terminal", info["terminal"]),
        ("CPU", info["cpu"]),
        ("Memory", (
            f"{format_bytes(info['memory_used_bytes'])} / {format_bytes(info['memory_total_bytes'])}"
            f" ({info['memory_percent']}%)"
        )),
        ("Disk", (
            f"{format_bytes(info['disk_used_bytes'])} / {format_bytes(info['disk_total_bytes'])}"
        )),
        ("Python", info["python"]),
    ]

    header = paint(f"{info['user']}@{info['hostname']}", BOLD)
    body = [f"{paint(label.ljust(9), CYAN)}{value}" for label, value in rows]

    logo_lines = LOGO.strip("\n").splitlines() if logo else []
    width = max((len(line) for line in logo_lines), default=0)

    lines = [header, paint("-" * (len(str(info['user'])) + len(str(info['hostname'])) + 1), GREY)]
    if logo_lines:
        for index, text_line in enumerate(body):
            art = logo_lines[index] if index < len(logo_lines) else ""
            lines.append(f"{paint(art.ljust(width), CYAN)}  {text_line}")
    else:
        lines.extend(body)
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="archfetch",
        description="Print a compact summary of the current Linux system.",
    )
    parser.add_argument("--json", action="store_true", help="print the collected data as JSON")
    parser.add_argument("--no-logo", action="store_true", help="hide the ASCII logo")
    parser.add_argument("--no-color", action="store_true", help="disable ANSI colors")
    parser.add_argument("--version", action="version", version=f"archfetch {__version__}")
    return parser


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    info = collect()
    if args.json:
        print(json.dumps(info, indent=2))
        return 0
    use_color = sys.stdout.isatty() and not args.no_color and os.environ.get("NO_COLOR") is None
    print(render(info, logo=not args.no_logo, color=use_color))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
