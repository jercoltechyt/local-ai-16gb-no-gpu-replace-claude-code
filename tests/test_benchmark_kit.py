#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zero-dependency unittest suite for the 16GB CPU Local AI Benchmark Kit."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
REFS_DIR = REPO_ROOT / "reference_outputs"
PROMPTS_DIR = REPO_ROOT / "prompts"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
if str(REFS_DIR) not in sys.path:
    sys.path.insert(0, str(REFS_DIR))

from ram_monitor import CpuSampler, format_frame, read_system_metrics  # noqa: E402
from sum_paid_invoices import sum_paid_invoices  # noqa: E402


class TestBenchmarkKit(unittest.TestCase):
    def test_sum_paid_invoices_handles_valid_and_invalid_entries(self) -> None:
        invoices = [
            {"id": "1", "status": "paid", "amount": 250.00},
            {"id": "2", "status": "unpaid", "amount": 180.00},
            {"id": "3", "status": "paid", "amount": 125.50},
            {"id": "4", "status": "paid", "amount": -40.00},
            {"id": "5", "status": "paid", "amount": "invalid"},
            {"id": "6", "status": "paid", "amount": True},
            "not-a-dict",
            None,
        ]
        self.assertEqual(sum_paid_invoices(invoices), 375.50)
        self.assertEqual(sum_paid_invoices([]), 0.0)

    def test_html_calculator_offline_and_modern_web_guidance(self) -> None:
        html_path = REFS_DIR / "invoice_calculator.html"
        html = html_path.read_text(encoding="utf-8")
        self.assertLessEqual(len(html.splitlines()), 60)
        self.assertIn('<meta name="color-scheme" content="dark">', html)
        self.assertIn("color-scheme: dark;", html)
        self.assertIn('<form id="invoice-form">', html)
        self.assertIn('<label for="amount">', html)
        self.assertIn('role="status"', html)
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("onclick=", html.lower())
        self.assertNotIn("http://", html.lower())
        self.assertNotIn("https://", html.lower())

    def test_prompts_are_concise_and_self_contained(self) -> None:
        p1 = (PROMPTS_DIR / "prompt_01_python_invoices.txt").read_text(encoding="utf-8").strip()
        p2 = (PROMPTS_DIR / "prompt_02_html_calculator.txt").read_text(encoding="utf-8").strip()
        self.assertIn("sum_paid_invoices", p1)
        self.assertIn("no explanation", p1.lower())
        self.assertLess(len(p1), 360)
        self.assertIn("under 45 lines", p2.lower())
        self.assertIn("zero external libraries", p2.lower())
        self.assertLess(len(p2), 360)

    def test_ram_monitor_metrics_and_cli_json(self) -> None:
        sampler = CpuSampler()
        metrics = read_system_metrics(sampler=sampler, probe_internet=False)
        self.assertGreater(metrics.ram_total_gb, 0.5)
        self.assertGreaterEqual(metrics.ram_used_gb, 0.0)
        self.assertLessEqual(metrics.ram_percent, 100.0)

        plain_frame = format_frame(metrics, plain=True)
        self.assertIn("LOCAL AI TELEMETRY", plain_frame)
        self.assertIn("RAM USED", plain_frame)
        self.assertIn("INTERNET : OFFLINE", plain_frame)

        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "ram_monitor.py"), "--json", "--no-net-probe"],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        parsed = json.loads(proc.stdout)
        self.assertIn("ram_used_gb", parsed)
        self.assertIn("ram_total_gb", parsed)

    def test_benchmark_runner_mock_mode(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "benchmark_local_server.py"), "--mock", "--json"],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
        rows = json.loads(proc.stdout)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["name"], "python_paid_invoices")
        self.assertEqual(rows[1]["name"], "html_dark_calculator")

    def test_powershell_scripts_dry_run_on_windows(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows PowerShell dry-run only.")
        for script_name, expected in [
            ("run_qwen3_8b_cpu.ps1", "DRY_RUN_CMD: llama-server -hf unsloth/Qwen3-8B-GGUF:Q4_K_M"),
            ("launch_demo_layout.ps1", "DRY_RUN_OK:"),
        ]:
            proc = subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(SCRIPTS_DIR / script_name),
                    "-DryRun",
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=20,
            )
            self.assertIn(expected, proc.stdout)

    def test_no_private_paths_or_channel_brand_leaks(self) -> None:
        forbidden = ("jercoltech", "jercoltechnologies", "c:\\users\\")
        for path in REPO_ROOT.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path.name == "test_benchmark_kit.py":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for token in forbidden:
                self.assertNotIn(
                    token,
                    text,
                    msg=f"Forbidden token '{token}' found in {path.relative_to(REPO_ROOT)}",
                )


if __name__ == "__main__":
    unittest.main()
