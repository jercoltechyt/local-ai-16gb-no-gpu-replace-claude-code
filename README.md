# Local AI on a 16GB PC (No GPU) — Benchmark Kit & Reality Check

![Video Thumbnail](assets/thumbnail.jpg)

A zero-dependency benchmark kit to test offline local LLMs (`llama.cpp` v1.1.1) on an everyday **16GB RAM laptop with no dedicated GPU** — and measure honestly where an 8B CPU model shines vs. where it hits a wall compared to cloud coding agents like **Claude Code**.

---

## Verified Hardware & Empirical Results (December 15, 2026)

Tested on a standard consumer laptop with **zero GPU offloading (`-ngl 0`)**:
- **Machine:** Lenovo laptop, **AMD Ryzen 5 7520U** (Zen 2, 4 cores / 8 threads, 15W TDP, LPDDR5)
- **Memory:** 16 GB physical RAM (**13.8 GB OS-usable** in Windows after integrated Radeon 610M allocation)
- **Runtime:** [`ggml-org/llama.cpp`](https://github.com/ggml-org/llama.cpp/releases) `v1.1.1` (Windows CPU build, `llama-server`)

| Model & Quant | Architecture | Disk Size | CPU Speed (`-ngl 0`) | Peak RAM (of 13.8 GB) | OBS + Multitasking |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`unsloth/Qwen3-8B-GGUF`** (`Q4_K_M`) | 8.2B dense (`32K` native / `131K` YaRN) | `~5.03 GB` | **`~1.7 t/s`** | **`~10.5 GB` (`76%`)** | **Stable** (OBS + Chrome + Python) |
| **`unsloth/Qwen4-35B-A3B-GGUF`** (`UD-IQ2_XXS`, 2-bit) | 35B MoE (`~3B` active/tok + `~20B` n-gram table) | `~23.4 GB` | **`~3.5 t/s` (`2× faster`)** | **`~13.5 GB` (`98%`)** | **Dead on arrival** (CLI only, vision off, 1 slot) |

### Why RAM Usage Does Not Equal Speed
A common misconception when testing local LLMs on CPU is assuming a bigger file automatically generates slower:
1. **`Qwen4-35B-A3B`** only activates **~3 billion parameters per token** (Mixture-of-Experts), versus **~8 billion dense parameters** on `Qwen3-8B` — which is why `Qwen4-35B-A3B` ran **~2× faster (`~3.5 t/s` vs `~1.7 t/s`)** on the exact same 4-core CPU.
2. However, `Qwen4-35B-A3B` also carries a massive **~20B-parameter n-gram (Engram) embedding table** alongside MoE weights. Even quantized down to 2-bit (`UD-IQ2_XXS`), the file sits at **`~23.4 GB`** on disk and pegs **`98%`** of usable RAM (`13.5 / 13.8 GB`) via memory mapping — leaving zero headroom for screen recording, browser tabs, or an agent loop.

---

## Quick Start (Windows CPU, Zero Third-Party Python Dependencies)

### 1. Start `llama-server` on CPU (`-ngl 0`)
Run the exact verified command (or use [`scripts/run_qwen3_8b_cpu.ps1`](scripts/run_qwen3_8b_cpu.ps1)):

```powershell
llama-server -hf unsloth/Qwen3-8B-GGUF:Q4_K_M -ngl 0 -np 1 -c 8192 -ctk q8_0 -ctv q8_0 --port 8080
```

> **Tip (Skipping Qwen3 Thinking Overhead on CPU):** `Qwen3-8B` enables `<think>` reasoning blocks by default. On CPU (`1.7 t/s`), disabling thinking cuts wait times dramatically:
> ```powershell
> powershell -ExecutionPolicy Bypass -File scripts\run_qwen3_8b_cpu.ps1 -NoThink
> ```
> *(Or disable Thinking in the `llama-server` Web UI settings at `http://127.0.0.1:8080/`.)*

### 2. Launch the Compact English Live RAM Monitor
Uses pure Python standard library (`ctypes` Win32 `GlobalMemoryStatusEx` + `GetSystemTimes`, with Linux `/proc/meminfo` fallback) — useful on non-English Windows installations where Task Manager cannot be switched to English:

```powershell
python scripts\ram_monitor.py --port 8080 --model "Qwen3-8B (Q4_K_M)"
```

Single JSON snapshot:
```powershell
python scripts\ram_monitor.py --json --no-net-probe
```

### 3. Launch the 70/30 Split-Screen Offline Layout (Windows)
Opens clean English Google Chrome (`--lang=en-US`) with `https://www.google.com` (Tab 1, offline check) + `http://127.0.0.1:8080/` (Tab 2, dark mode) on the left 70%, and the live English RAM monitor on the right 30%:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\launch_demo_layout.ps1
```

### 4. Run the Automated Prompt Benchmark
Tests both self-contained prompts ([`prompts/prompt_01_python_invoices.txt`](prompts/prompt_01_python_invoices.txt) and [`prompts/prompt_02_html_calculator.txt`](prompts/prompt_02_html_calculator.txt)) against your local `llama-server` OpenAI-compatible API:

```powershell
# Against live local llama-server:
python scripts\benchmark_local_server.py

# Offline smoke check (no model required):
python scripts\benchmark_local_server.py --mock
```

---

## Clearing Up the OpenCode / Claude Code Local Myth

Seeing **"Claude"** inside a local terminal agent menu (such as OpenCode) does **not** mean Claude runs on your laptop:
- **Claude is closed-weight and cloud-only.** Requests sent to a Claude model always leave your machine to Anthropic's servers.
- **OpenCode** *can* connect to your local OpenAI-compatible endpoint (`http://127.0.0.1:8080/v1`), bringing runtime cost to `$0` and keeping data 100% offline.
- **The Agent Prefill Wall:** Modern agent harnesses (Claude Code, OpenCode) inject **`~30,000–40,000 tokens`** of system prompts, tool schemas, and repo context before your first turn. Prefilling 30K+ tokens on a 4-core CPU laptop turns iterative multi-file tool loops into a severe bottleneck.

---

## Honest Boundary: Where 8B Shines vs. Where It Hits a Wall

| Where `Qwen3-8B` on 16GB (No GPU) Shines | Where It Hits a Wall |
| :--- | :--- |
| Isolated Python / Bash / PowerShell scripts | Multi-file repository refactors |
| Private local parsing (invoices, CSVs, regex, logs) | Iterative tool-calling agent loops |
| Compact single-file HTML/JS utilities offline | Large context prefills (`30K–40K+` tokens on CPU) |
| **`$0` cost, zero telemetry, 100% offline privacy** | Daily Claude Code replacement (needs `32B+` + dedicated VRAM or `32–64 GB+` unified memory) |

---

## Repository Layout

```text
.
├── prompts/
│   ├── prompt_01_python_invoices.txt   # Self-contained Python paid invoice summator
│   └── prompt_02_html_calculator.txt   # <45-line dark-mode offline HTML calculator
├── reference_outputs/
│   ├── sum_paid_invoices.py            # Verified Python reference implementation
│   └── invoice_calculator.html         # Verified offline dark-mode HTML reference
├── scripts/
│   ├── ram_monitor.py                  # Zero-dep Dark Editorial English RAM/CPU monitor
│   ├── launch_demo_layout.ps1          # Windows 70/30 Chrome (--lang=en-US) + RAM monitor layout
│   ├── run_qwen3_8b_cpu.ps1            # Reproducible llama-server CPU launcher (-ngl 0)
│   └── benchmark_local_server.py       # OpenAI-compatible local speed & peak RAM runner
├── tests/
│   └── test_benchmark_kit.py           # Standard-library unittest suite
└── LICENSE                             # MIT License
```

## Run Verification Tests

```powershell
python -m unittest discover -s tests -v
```

---

## Sources & Pricing Note (Verified December 15, 2026)

- **Steam Hardware & Software Survey (November 2026):** `41.39%` of surveyed PCs run 16 GB system RAM (#1 configuration).
- **Models & Runtime:** `unsloth/Qwen3-8B-GGUF` (`Q4_K_M`, ~5.03 GB, 32K native / 131K YaRN), `Qwen/Qwen4-35B-A3B` / `unsloth/Qwen4-35B-A3B-GGUF` (`UD-IQ2_XXS`, ~23.4 GB, Apache 2.0), `ggml-org/llama.cpp` `v1.1.1`.
- **Pricing Note (as of December 15, 2026):** Local execution with `llama.cpp` + Qwen open weights is `$0` (excluding electricity). Anthropic Claude plans bundling Claude Code are Pro (`$20/month` or `$17/month` billed annually), Max 5x (`$100/month`), Max 20x (`$200/month`), or API pay-as-you-go (the `$0` Free tier does not include Claude Code). All pricing is accurate as of December 15, 2026 and subject to change.
