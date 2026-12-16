#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compact Dark Editorial Live RAM & CPU Telemetry Monitor (100% English, Zero Deps).

Designed to sit cleanly beside Chrome (right ~30% split) on Windows 10/11 or Linux
without relying on localized OS tools (such as non-English Windows Task Manager).
Uses Win32 GlobalMemoryStatusEx + GetSystemTimes via ctypes on Windows (matches
OS-usable physical RAM, e.g. 13.8 GB on a 16 GB laptop with integrated graphics).
"""

from __future__ import annotations

import argparse
import ctypes
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import platform
import socket
import sys
import time


# ANSI TrueColor tokens (Dark Editorial 90-degree palette, zero neon green)
ESC = "\033["
RESET = f"{ESC}0m"
BOLD = f"{ESC}1m"
BG_DARK = f"{ESC}48;2;11;12;16m"
FG_WHITE = f"{ESC}38;2;255;255;255m"
FG_SILVER = f"{ESC}38;2;226;232;240m"
FG_MUTED = f"{ESC}38;2;143;156;174m"
FG_BLUE = f"{ESC}38;2;61;123;255m"
FG_ELECTRIC = f"{ESC}38;2;0;82;255m"
FG_ERROR = f"{ESC}38;2;217;56;58m"
BG_BLUE = f"{ESC}48;2;0;82;255m"
BG_ERROR = f"{ESC}48;2;217;56;58m"
BG_NAVY = f"{ESC}48;2;0;41;128m"
CLEAR_HOME = f"{ESC}2J{ESC}H"
HIDE_CURSOR = f"{ESC}?25l"
SHOW_CURSOR = f"{ESC}?25h"


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _FileTime(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", ctypes.c_uint32),
        ("dwHighDateTime", ctypes.c_uint32),
    ]


@dataclass
class SystemMetrics:
    ram_used_gb: float
    ram_total_gb: float
    ram_free_gb: float
    ram_percent: float
    ram_peak_gb: float
    cpu_percent: float
    server_online: bool
    internet_online: bool
    server_port: int
    timestamp_iso: str


class _Coord(ctypes.Structure):
    _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]


class _ConsoleFontInfoEx(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("nFont", ctypes.c_ulong),
        ("dwFontSize", _Coord),
        ("FontFamily", ctypes.c_uint),
        ("FontWeight", ctypes.c_uint),
        ("FaceName", ctypes.c_wchar * 32),
    ]


def _set_windows_console_font(height_px: int = 26, face: str = "Consolas") -> None:
    """Best-effort large font for classic Windows conhost (no-ops cleanly in WT/pipes)."""
    if os.name != "nt" or height_px <= 0:
        return
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        info = _ConsoleFontInfoEx()
        info.cbSize = ctypes.sizeof(_ConsoleFontInfoEx)
        info.nFont = 0
        info.dwFontSize = _Coord(0, height_px)
        info.FontFamily = 54  # FF_MODERN | FIXED_PITCH
        info.FontWeight = 700
        info.FaceName = face[:31]
        kernel32.SetCurrentConsoleFontEx(handle, False, ctypes.byref(info))
    except Exception:
        pass


def _enable_windows_ansi() -> None:
    """Enable Virtual Terminal Processing and UTF-8 console output on Windows."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


def _filetime_to_int(ft: _FileTime) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def _read_windows_cpu_ticks() -> tuple[int, int, int]:
    idle = _FileTime()
    kernel = _FileTime()
    user = _FileTime()
    ok = ctypes.windll.kernel32.GetSystemTimes(
        ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
    )
    if not ok:
        return (0, 0, 0)
    return (_filetime_to_int(idle), _filetime_to_int(kernel), _filetime_to_int(user))


def _read_linux_cpu_ticks() -> tuple[int, int]:
    try:
        first = Path("/proc/stat").read_text(encoding="utf-8").splitlines()[0]
        parts = [int(x) for x in first.split()[1:]]
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
        total = sum(parts)
        return (idle, total)
    except Exception:
        return (0, 0)


def read_memory_gb() -> tuple[float, float, float, float]:
    """Return (used_gb, total_gb, free_gb, percent) in GiB (matching Windows Task Manager)."""
    gib = float(1024 ** 3)
    if os.name == "nt":
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError("GlobalMemoryStatusEx failed")
        total_gb = status.ullTotalPhys / gib
        free_gb = status.ullAvailPhys / gib
        used_gb = max(0.0, total_gb - free_gb)
        pct = (used_gb / total_gb * 100.0) if total_gb > 0 else 0.0
        return (used_gb, total_gb, free_gb, pct)

    # Linux / POSIX fallback via /proc/meminfo
    meminfo: dict[str, int] = {}
    proc_path = Path("/proc/meminfo")
    if proc_path.exists():
        for line in proc_path.read_text(encoding="utf-8").splitlines():
            if ":" in line:
                key, raw = line.split(":", 1)
                tokens = raw.strip().split()
                if tokens and tokens[0].isdigit():
                    meminfo[key] = int(tokens[0]) * 1024
    total_b = meminfo.get("MemTotal", 0)
    avail_b = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
    total_gb = total_b / gib if total_b else 16.0
    free_gb = avail_b / gib if total_b else 8.0
    used_gb = max(0.0, total_gb - free_gb)
    pct = (used_gb / total_gb * 100.0) if total_gb > 0 else 0.0
    return (used_gb, total_gb, free_gb, pct)


def check_tcp_open(host: str, port: int, timeout: float = 0.20) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


class CpuSampler:
    """Stateful zero-dependency CPU utilization sampler."""

    def __init__(self) -> None:
        self._win_prev = _read_windows_cpu_ticks() if os.name == "nt" else None
        self._linux_prev = _read_linux_cpu_ticks() if os.name != "nt" else None

    def sample(self) -> float:
        if os.name == "nt":
            cur = _read_windows_cpu_ticks()
            prev = self._win_prev or cur
            self._win_prev = cur
            d_idle = cur[0] - prev[0]
            d_kernel = cur[1] - prev[1]
            d_user = cur[2] - prev[2]
            d_total = d_kernel + d_user
            if d_total <= 0:
                return 0.0
            busy = max(0.0, float(d_total - d_idle))
            return min(100.0, max(0.0, (busy / float(d_total)) * 100.0))

        cur_l = _read_linux_cpu_ticks()
        prev_l = self._linux_prev or cur_l
        self._linux_prev = cur_l
        d_total = cur_l[1] - prev_l[1]
        d_idle = cur_l[0] - prev_l[0]
        if d_total <= 0:
            return 0.0
        return min(100.0, max(0.0, ((d_total - d_idle) / float(d_total)) * 100.0))


def read_system_metrics(
    sampler: CpuSampler | None = None,
    peak_gb: float = 0.0,
    port: int = 8080,
    probe_internet: bool = True,
) -> SystemMetrics:
    used_gb, total_gb, free_gb, pct = read_memory_gb()
    new_peak = max(peak_gb, used_gb)
    cpu_pct = sampler.sample() if sampler is not None else 0.0
    server_ok = check_tcp_open("127.0.0.1", port, timeout=0.18)
    net_ok = check_tcp_open("1.1.1.1", 53, timeout=0.22) if probe_internet else False
    return SystemMetrics(
        ram_used_gb=round(used_gb, 2),
        ram_total_gb=round(total_gb, 2),
        ram_free_gb=round(free_gb, 2),
        ram_percent=round(pct, 1),
        ram_peak_gb=round(new_peak, 2),
        cpu_percent=round(cpu_pct, 1),
        server_online=server_ok,
        internet_online=net_ok,
        server_port=port,
        timestamp_iso=time.strftime("%H:%M:%S"),
    )


def _render_bar(percent: float, width: int, color_ansi: str) -> str:
    clamped = max(0.0, min(100.0, percent))
    filled = int(round((clamped / 100.0) * width))
    empty = max(0, width - filled)
    return f"{color_ansi}{'█' * filled}{FG_MUTED}{'░' * empty}{RESET}{BG_DARK}"


def format_frame(
    m: SystemMetrics,
    model_label: str = "Qwen3-8B Q4_K_M",
    cpu_label: str = "CPU ONLY (-ngl 0)",
    bar_width: int = 24,
    plain: bool = False,
) -> str:
    """Render a crisp, mobile-readable Dark Editorial telemetry frame (max 34 cols)."""
    if plain:
        net_txt = "ONLINE" if m.internet_online else "OFFLINE"
        srv_txt = f"ONLINE :{m.server_port}" if m.server_online else f"OFFLINE :{m.server_port}"
        return "\n".join(
            [
                "LOCAL AI TELEMETRY // 16GB",
                f"MODEL    : {model_label}",
                f"MODE     : {cpu_label}",
                f"RAM USED : {m.ram_used_gb:.1f} / {m.ram_total_gb:.1f} GB ({m.ram_percent:.1f}%)",
                f"RAM PEAK : {m.ram_peak_gb:.1f} GB | FREE: {m.ram_free_gb:.1f} GB",
                f"CPU LOAD : {m.cpu_percent:.1f}%",
                f"SERVER   : {srv_txt}",
                f"INTERNET : {net_txt}",
            ]
        )

    is_danger = m.ram_percent >= 85.0
    ram_accent = FG_ERROR if is_danger else FG_BLUE
    ram_badge_bg = BG_ERROR if is_danger else BG_BLUE
    ram_status = "NEAR CEILING" if is_danger else "STABLE"

    net_tag = (
        f"{BG_ERROR}{FG_WHITE}{BOLD} INTERNET: ONLINE {RESET}{BG_DARK}"
        if m.internet_online
        else f"{BG_BLUE}{FG_WHITE}{BOLD} INTERNET: OFFLINE {RESET}{BG_DARK}"
    )
    srv_tag = (
        f"{FG_BLUE}{BOLD}ONLINE (:{m.server_port}){RESET}{BG_DARK}"
        if m.server_online
        else f"{FG_ERROR}{BOLD}OFFLINE (:{m.server_port}){RESET}{BG_DARK}"
    )

    ram_bar = _render_bar(m.ram_percent, bar_width, ram_accent)
    cpu_bar = _render_bar(m.cpu_percent, bar_width, FG_BLUE)
    rule = f"{FG_MUTED}{'━' * 30}{RESET}{BG_DARK}"

    lines = [
        f"{BG_DARK}{FG_WHITE}",
        f" {BG_NAVY}{FG_WHITE}{BOLD} LOCAL AI // LIVE MONITOR {RESET}{BG_DARK}",
        f" {FG_MUTED}{model_label}{RESET}{BG_DARK}",
        f" {FG_SILVER}{cpu_label}{RESET}{BG_DARK}",
        f" {rule}",
        "",
        f" {ram_accent}{BOLD}▌ RAM USAGE{RESET}{BG_DARK}   {ram_badge_bg}{FG_WHITE}{BOLD} {ram_status} {RESET}{BG_DARK}",
        f" {FG_WHITE}{BOLD}  {m.ram_used_gb:4.1f} / {m.ram_total_gb:4.1f} GB{RESET}{BG_DARK}  {ram_accent}{BOLD}({m.ram_percent:4.1f}%){RESET}{BG_DARK}",
        f"   {ram_bar}",
        f" {FG_MUTED}  PEAK: {FG_SILVER}{m.ram_peak_gb:4.1f} GB{FG_MUTED}  FREE: {FG_SILVER}{m.ram_free_gb:4.1f} GB{RESET}{BG_DARK}",
        "",
        f" {FG_BLUE}{BOLD}▌ CPU LOAD (NO GPU){RESET}{BG_DARK}",
        f" {FG_WHITE}{BOLD}  {m.cpu_percent:5.1f}%{RESET}{BG_DARK}",
        f"   {cpu_bar}",
        "",
        f" {rule}",
        f" {FG_MUTED}LLAMA-SERVER : {srv_tag}",
        f" {net_tag}",
        f" {FG_MUTED}HOST: {platform.machine()}  CLOCK: {m.timestamp_iso}{RESET}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compact Dark Editorial English RAM & CPU monitor for local LLM benchmarks."
    )
    parser.add_argument("--interval", type=float, default=0.8, help="Refresh interval in seconds.")
    parser.add_argument("--port", type=int, default=8080, help="Local llama-server port to check.")
    parser.add_argument("--model", type=str, default="Qwen3-8B (Q4_K_M)", help="Model label.")
    parser.add_argument("--once", action="store_true", help="Print one frame and exit.")
    parser.add_argument("--json", action="store_true", help="Emit one JSON snapshot and exit.")
    parser.add_argument("--plain", action="store_true", help="Disable ANSI color sequences.")
    parser.add_argument(
        "--no-net-probe",
        action="store_true",
        help="Skip outbound 1.1.1.1:53 probe (instant offline check).",
    )
    parser.add_argument(
        "--font-size",
        type=int,
        default=24,
        help="Console font height in px on Windows conhost (0 disables).",
    )
    args = parser.parse_args(argv)

    _enable_windows_ansi()
    sampler = CpuSampler()

    if args.json or args.once:
        # Short warmup sleep so CPU sample delta is non-zero
        time.sleep(0.12)
        metrics = read_system_metrics(
            sampler=sampler,
            peak_gb=0.0,
            port=args.port,
            probe_internet=not args.no_net_probe,
        )
        if args.json:
            print(json.dumps(asdict(metrics), indent=2))
        else:
            print(format_frame(metrics, model_label=args.model, plain=args.plain))
        return 0

    if not args.plain and args.font_size > 0:
        _set_windows_console_font(height_px=args.font_size)

    peak_gb = 0.0
    try:
        sys.stdout.write(HIDE_CURSOR)
        sys.stdout.flush()
        while True:
            metrics = read_system_metrics(
                sampler=sampler,
                peak_gb=peak_gb,
                port=args.port,
                probe_internet=not args.no_net_probe,
            )
            peak_gb = metrics.ram_peak_gb
            frame = format_frame(metrics, model_label=args.model, plain=args.plain)
            if args.plain:
                sys.stdout.write("\n" + frame + "\n")
            else:
                sys.stdout.write(CLEAR_HOME + frame + "\n")
            sys.stdout.flush()
            time.sleep(max(0.25, args.interval))
    except KeyboardInterrupt:
        return 0
    finally:
        sys.stdout.write(SHOW_CURSOR + RESET + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    raise SystemExit(main())
