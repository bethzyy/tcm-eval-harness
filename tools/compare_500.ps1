# Run after biancang-500 finishes. Compares the three 500-item runs pairwise
# with the gate's defaults (delta 0.03, cluster_t, alpha 0.045) and tabulates.
# Exit codes from compare are the gate's: 0 PASS / 1 FAIL / 2 INCONCLUSIVE.
$ErrorActionPreference = "Continue"
$env:PYTHONUTF8 = "1"
Set-Location "$PSScriptRoot\.."

if (-not (Test-Path "results\biancang-500.json")) {
    Write-Host "results\biancang-500.json not present — run is not finished."
    exit 3
}

$pairs = @(
    @("glm-air-500",  "biancang-500f"),
    @("deepseek-500", "biancang-500f"),
    @("glm-air-500",  "deepseek-500")
)
foreach ($p in $pairs) {
    $b, $c = $p
    if (-not (Test-Path "results\$c.json") -or -not (Test-Path "results\$b.json")) {
        Write-Host "skip $b vs $c (run file missing)"; continue
    }
    Write-Host "`n=== $b  →  $c ==="
    python -m tcm_eval compare $b $c `
        --interval-method cluster_t `
        --out "results\compare-500-$c-vs-$b.md" `
        --verdict-out "results\verdict-500-$c-vs-$b.json"
    Write-Host "exit $LASTEXITCODE  (0 PASS / 1 FAIL / 2 INCONCLUSIVE)"
}

Write-Host "`n=== table ==="
python tools\compare_table.py --out "results\compare-2026-11-29.md"
