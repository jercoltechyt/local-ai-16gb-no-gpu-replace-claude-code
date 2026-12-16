<#
.SYNOPSIS
    Launches the clean 70/30 split-screen recording layout on Windows 10/11:
    - Left 70%  (x=0..1344, y=0..1032): Google Chrome (English UI --lang=en-US, clean profile)
      opening Tab 1 = https://www.google.com ("No internet" dinosaur) and Tab 2 = http://127.0.0.1:8080/
    - Right 30% (x=1344..1920, y=0..1032): Dark Editorial Python RAM Monitor (100% English)
    Keeps windows cleanly above the Windows taskbar (y=0..1032 on 1080p) so non-English
    taskbars can be cropped cleanly in OBS.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File scripts\launch_demo_layout.ps1
    powershell -ExecutionPolicy Bypass -File scripts\launch_demo_layout.ps1 -DryRun
#>
[CmdletBinding()]
param(
    [int]$ServerPort = 8080,
    [string]$ModelLabel = "Qwen3-8B (Q4_K_M)",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$MonitorScript = Join-Path $RepoRoot "scripts\ram_monitor.py"
$LlamaUrl = "http://127.0.0.1:$ServerPort/"
$OfflineCheckUrl = "https://www.google.com"
$ChromeProfile = Join-Path $RepoRoot "chrome_demo_profile"

$ChromeCandidates = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LocalAppData\Google\Chrome\Application\chrome.exe"
)
$ChromeExe = $ChromeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $ChromeExe) {
    throw "Google Chrome executable was not found in standard Program Files paths."
}

$PyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $PyCmd) {
    throw "Python executable was not found on PATH."
}
$PyExe = $PyCmd.Source

if (-not (Test-Path $MonitorScript)) {
    throw "RAM monitor script not found at $MonitorScript"
}

if ($DryRun) {
    Write-Output "DRY_RUN_OK: Chrome=$ChromeExe | Python=$PyExe | LlamaUrl=$LlamaUrl | Monitor=$MonitorScript"
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms
$work = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$leftW = [int][Math]::Floor($work.Width * 0.70)
$rightW = [int]($work.Width - $leftW)
$fullH = [int]$work.Height

Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class DemoLayoutWin32 {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Auto)]
    public static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool MoveWindow(IntPtr hWnd, int X, int Y, int nWidth, int nHeight, bool bRepaint);

    [DllImport("user32.dll")]
    public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

    [DllImport("user32.dll")]
    public static extern bool SetForegroundWindow(IntPtr hWnd);

    [DllImport("user32.dll", SetLastError = true)]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

    public static long[] GetVisibleChromeHwndIds() {
        var result = new List<long>();
        EnumWindows((hWnd, lParam) => {
            if (!IsWindowVisible(hWnd)) return true;
            var sb = new StringBuilder(256);
            GetClassName(hWnd, sb, sb.Capacity);
            if (sb.ToString() == "Chrome_WidgetWin_1") {
                result.Add(hWnd.ToInt64());
            }
            return true;
        }, IntPtr.Zero);
        return result.ToArray();
    }

    public static long FindMainWindowByPid(int targetPid) {
        long found = 0;
        EnumWindows((hWnd, lParam) => {
            if (!IsWindowVisible(hWnd)) return true;
            uint pid;
            GetWindowThreadProcessId(hWnd, out pid);
            if ((int)pid == targetPid) {
                found = hWnd.ToInt64();
                return false;
            }
            return true;
        }, IntPtr.Zero);
        return found;
    }

    public static void SnapWindow(long hWndId, int x, int y, int w, int h) {
        if (hWndId == 0) return;
        IntPtr hWnd = new IntPtr(hWndId);
        ShowWindow(hWnd, 9);
        MoveWindow(hWnd, x, y, w, h, true);
        SetForegroundWindow(hWnd);
    }
}
"@

New-Item -ItemType Directory -Force -Path $ChromeProfile | Out-Null

# 1. Launch clean English Chrome on left 70% with 2 tabs: google.com (offline dino) + 127.0.0.1:8080
[long[]]$beforeChrome = [DemoLayoutWin32]::GetVisibleChromeHwndIds()
$chromeArgs = @(
    "--user-data-dir=$ChromeProfile",
    "--lang=en-US",
    "--force-dark-mode",
    "--no-first-run",
    "--no-default-browser-check",
    "--new-window",
    "--window-position=$($work.X),$($work.Y)",
    "--window-size=$leftW,$fullH",
    $OfflineCheckUrl,
    $LlamaUrl
)
Start-Process -FilePath $ChromeExe -ArgumentList $chromeArgs -WindowStyle Normal | Out-Null

$existingSet = @{}
foreach ($id in $beforeChrome) { $existingSet[$id] = $true }
[long]$chromeHwnd = 0
for ($i = 0; $i -lt 50; $i++) {
    $nowIds = [DemoLayoutWin32]::GetVisibleChromeHwndIds()
    foreach ($id in $nowIds) {
        if (-not $existingSet.ContainsKey($id)) {
            $chromeHwnd = $id
            break
        }
    }
    if ($chromeHwnd -ne 0) { break }
    Start-Sleep -Milliseconds 150
}
if ($chromeHwnd -ne 0) {
    Start-Sleep -Milliseconds 250
    [DemoLayoutWin32]::SnapWindow($chromeHwnd, $work.X, $work.Y, $leftW, $fullH)
}

# 2. Launch Dark Editorial English RAM Monitor PowerShell console on right 30%
$psCmd = "chcp 65001 > `$null; `$env:PYTHONUTF8='1'; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; `$Host.UI.RawUI.WindowTitle='LOCAL AI TELEMETRY'; `$Host.UI.RawUI.BackgroundColor='Black'; Clear-Host; & '$PyExe' '$MonitorScript' --port $ServerPort --model '$ModelLabel'"
$monProc = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $psCmd) -WorkingDirectory $RepoRoot -PassThru

[long]$monHwnd = 0
for ($j = 0; $j -lt 40; $j++) {
    $monHwnd = [DemoLayoutWin32]::FindMainWindowByPid($monProc.Id)
    if ($monHwnd -ne 0) { break }
    Start-Sleep -Milliseconds 150
}
if ($monHwnd -ne 0) {
    [DemoLayoutWin32]::SnapWindow($monHwnd, ($work.X + $leftW), $work.Y, $rightW, $fullH)
}
if ($chromeHwnd -ne 0) {
    [DemoLayoutWin32]::SnapWindow($chromeHwnd, $work.X, $work.Y, $leftW, $fullH)
}

Write-Output "DEMO_LAYOUT_READY: Chrome(${leftW}x${fullH}) | RAM_Monitor(${rightW}x${fullH})"
Write-Output "TIP: Click the RAM monitor titlebar -> Properties -> Font -> 24pt Consolas/Cascadia Mono for razor-sharp mobile readability."
