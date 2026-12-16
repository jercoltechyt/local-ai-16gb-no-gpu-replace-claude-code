#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zero-dependency OpenAI-compatible benchmark runner for local llama-server (CPU 16GB).

Sends the two self-contained prompts (Python invoice sum + dark-mode HTML calculator)
to http://127.0.0.1:8080/v1/chat/completions, tracks wall-clock latency, tokens/sec,
and live physical RAM peak via ram_monitor.read_system_metrics().

Pass --mock to verify the pipeline offline without running llama-server.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request

SCRIPTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from ram_monitor import CpuSampler, read_system_metrics  # noqa: E402


@dataclass
class PromptResult:
    name: str
    prompt_tokens: int
    completion_tokens: int
    elapsed_seconds: float
    tokens_per_second: float
    ram_peak_gb: float
    ram_total_gb: float
    output_chars: int


def run_prompt_live(
    endpoint: str,
    prompt_text: str,
    model_name: str,
    max_tokens: int,
    timeout_s: float,
    sampler: CpuSampler,
) -> tuple[PromptResult, str]:
    payload = {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt_text}],
        "temperature": 0.2,
        "max_tokens": max_tokens,
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    m_before = read_system_metrics(sampler=sampler, probe_internet=False)
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    elapsed = max(0.001, time.perf_counter() - t0)
    m_after = read_system_metrics(
        sampler=sampler, peak_gb=m_before.ram_peak_gb, probe_internet=False
    )

    content = (
        raw.get("choices", [{}])[0]
        .get("message", {})
        .get("content", "")
    )
    usage = raw.get("usage", {})
    prompt_toks = int(usage.get("prompt_tokens", max(1, len(prompt_text.split()))))
    comp_toks = int(usage.get("completion_tokens", max(1, len(content.split()))))
    timings = raw.get("timings", {})
    tps = float(
        timings.get("predicted_per_second")
        or (comp_toks / elapsed)
    )

    res = PromptResult(
        name=model_name,
        prompt_tokens=prompt_toks,
        completion_tokens=comp_toks,
        elapsed_seconds=round(elapsed, 2),
        tokens_per_second=round(tps, 2),
        ram_peak_gb=m_after.ram_peak_gb,
        ram_total_gb=m_after.ram_total_gb,
        output_chars=len(content),
    )
    return (res, content)


def run_prompt_mock(name: str, ref_file: Path, sampler: CpuSampler) -> tuple[PromptResult, str]:
    content = ref_file.read_text(encoding="utf-8")
    m = read_system_metrics(sampler=sampler, probe_internet=False)
    approx_tokens = max(1, len(content) // 4)
    simulated_tps = 1.70
    res = PromptResult(
        name=name,
        prompt_tokens=52,
        completion_tokens=approx_tokens,
        elapsed_seconds=round(approx_tokens / simulated_tps, 2),
        tokens_per_second=simulated_tps,
        ram_peak_gb=m.ram_peak_gb,
        ram_total_gb=m.ram_total_gb,
        output_chars=len(content),
    )
    return (res, content)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Benchmark local llama-server on 16GB CPU-only hardware."
    )
    parser.add_argument(
        "--endpoint",
        default="http://127.0.0.1:8080/v1/chat/completions",
        help="OpenAI-compatible chat completions URL.",
    )
    parser.add_argument("--model", default="Qwen3-8B-Q4_K_M", help="Model identifier.")
    parser.add_argument("--max-tokens", type=int, default=512, help="Max completion tokens.")
    parser.add_argument("--timeout", type=float, default=600.0, help="HTTP timeout in seconds.")
    parser.add_argument("--mock", action="store_true", help="Run offline mock validation.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary.")
    args = parser.parse_args(argv)

    prompts_dir = REPO_ROOT / "prompts"
    refs_dir = REPO_ROOT / "reference_outputs"
    suite = [
        (
            "python_paid_invoices",
            prompts_dir / "prompt_01_python_invoices.txt",
            refs_dir / "sum_paid_invoices.py",
        ),
        (
            "html_dark_calculator",
            prompts_dir / "prompt_02_html_calculator.txt",
            refs_dir / "invoice_calculator.html",
        ),
    ]

    sampler = CpuSampler()
    results: list[PromptResult] = []
    for task_name, prompt_path, ref_path in suite:
        prompt_text = prompt_path.read_text(encoding="utf-8").strip()
        if args.mock:
            res, _ = run_prompt_mock(task_name, ref_path, sampler)
        else:
            try:
                res, _ = run_prompt_live(
                    endpoint=args.endpoint,
                    prompt_text=prompt_text,
                    model_name=args.model,
                    max_tokens=args.max_tokens,
                    timeout_s=args.timeout,
                    sampler=sampler,
                )
                res.name = task_name
            except urllib.error.URLError as exc:
                print(
                    f"ERROR: Could not reach {args.endpoint} ({exc}). "
                    "Start llama-server first or run with --mock.",
                    file=sys.stderr,
                )
                return 1
        results.append(res)

    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
    else:
        print("LOCAL AI 16GB CPU BENCHMARK REPORT")
        print("-" * 68)
        for r in results:
            print(
                f"{r.name:<22} | {r.completion_tokens:>4} tok | "
                f"{r.tokens_per_second:>5.2f} t/s | "
                f"RAM {r.ram_peak_gb:.1f}/{r.ram_total_gb:.1f} GB"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
