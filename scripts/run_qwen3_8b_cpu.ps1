<#
.SYNOPSIS
    Launches llama-server strictly on CPU (-ngl 0) for 16GB RAM laptops without a dedicated GPU.

.DESCRIPTION
    Runs the exact verified Qwen3-8B (Q4_K_M, ~5.03 GB) command on port 8080.
    Pass -NoThink to disable Qwen3's thinking block via --chat-template-kwargs so CPU
    streaming starts outputting code immediately without burning hidden reasoning tokens.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\run_qwen3_8b_cpu.ps1
    powershell -ExecutionPolicy Bypass -File scripts\run_qwen3_8b_cpu.ps1 -NoThink
    powershell -ExecutionPolicy Bypass -File scripts\run_qwen3_8b_cpu.ps1 -DryRun
#>
[CmdletBinding()]
param(
    [int]$Port = 8080,
    [int]$ContextSize = 8192,
    [switch]$NoThink,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$argsList = @(
    "-hf", "unsloth/Qwen3-8B-GGUF:Q4_K_M",
    "-ngl", "0",
    "-np", "1",
    "-c", "$ContextSize",
    "-ctk", "q8_0",
    "-ctv", "q8_0",
    "--port", "$Port"
)

if ($NoThink) {
    $argsList += @("--jinja", "--chat-template-kwargs", '{\"enable_thinking\": false}')
}

$cmdPreview = "llama-server " + ($argsList -join " ")
if ($DryRun) {
    Write-Output "DRY_RUN_CMD: $cmdPreview"
    exit 0
}

$llamaCmd = Get-Command llama-server -ErrorAction SilentlyContinue
if (-not $llamaCmd) {
    throw "llama-server not found on PATH. Download Windows CPU release from https://github.com/ggml-org/llama.cpp/releases"
}

Write-Host "Starting llama-server (CPU-only, -ngl 0) at http://127.0.0.1:$Port/" -ForegroundColor Cyan
Write-Host $cmdPreview -ForegroundColor DarkGray
& $llamaCmd.Source @argsList
