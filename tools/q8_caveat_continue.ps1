# BianCang Q8_0 caveat run: continuation after the chain stopped at the integrity gate.
#
# Why this exists (plan revision 3, docs/q8-caveat-run-plan-2026-12-05.md, 2026-12-07): the chain
# (tools/q8_caveat_chain.ps1) finished the 500-item run on 2026-12-07 13:15 and then stopped, as the
# plan requires, because one integrity check failed. That check expected the model file's path in the
# run document's `served_models`; the field holds the names the server reports in its answers, which
# is the alias. The check was wrong, the data was not. The check is corrected in
# tools/q8_integrity_check.py and the correction is recorded in the plan before this script runs.
#
# Steps 1-4 of the chain are done. The run document results/biancang-q8-500f.json is not touched.
# This script does only what the chain would have done next, with its commands and its wording:
#
#   1. refuse to start unless the plan, providers.yaml, the weights index, the integrity
#      script and this script are committed
#   2. verify the model file's size and sha256 against the upstream LFS record (as the chain did)
#   3. the corrected integrity check on the finished run document; stop if anything fails
#   4. one llama-server with the control's args, alias biancang-q8; logs go to new files so the
#      main run's server log stays as it is; one smoke request sent directly over HTTP
#   5. selfcheck 200 x 2, cache off                  -> results/selfcheck-biancang-q8-200.json
#   6. compare R1 (base Q4 -> BianCang Q8) and R2 (BianCang Q4 -> BianCang Q8), each with
#      the Q8 noise floor attached and a rationale that says what is and is not matched
#   7. stop the server
#
# Exit codes: 0 = every step ran (the verdicts are data, not a process result: 0 means the
# two comparisons were produced, whatever they say); 3 = refused to start; 4 = stopped after
# a step failed. Every exit path writes the marker file, so a watcher never has to guess.
$ErrorActionPreference = 'Continue'
$root = 'C:\D\CAIE_tool\MyAIProduct2\findPos\tcm-projects\01-eval-harness'
Set-Location $root
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
$srv = 'D:\tools\llama-cpp\llama-server.exe'
$alias = 'biancang-q8'
$model = 'D:\models\BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf'
$want = 8098525504
$sha = 'b8c7fb4098ea64dfc3ed4c37af69a2a681863efa49d755098dabdcd432f4baae'
$log = 'results\logs\q8-caveat-continue.log'
$marker = 'results\logs\q8-caveat-continue.done.txt'
$chainMarker = 'results\logs\q8-caveat-chain.done.txt'
$plan = 'docs/q8-caveat-run-plan-2026-12-05.md'
$prereg = @($plan, 'providers.yaml', 'data/models/index.json', 'tools/q8_caveat_chain.ps1', 'tools/q8_integrity_check.py', 'tools/q8_caveat_continue.ps1')
$serverErr = 'results\logs\llama-server-biancang-q8.continue.err.log'
$serverOut = 'results\logs\llama-server-biancang-q8.continue.out.log'

Remove-Item $marker -Force -ErrorAction SilentlyContinue
function L($m) { Add-Content -Path $log -Value ("[{0}] {1}" -f (Get-Date -Format s), $m) -Encoding UTF8 }

function Wait-Ready {
    for ($i = 0; $i -lt 120; $i++) {
        Start-Sleep -Seconds 5
        try {
            $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8080/v1/models' -TimeoutSec 3
            if ($r.data[0].id -eq $alias) { return $true }
        } catch { }
    }
    return $false
}

function Compare-Runs($b, $c, $why) {
    $stem = "compare-500-$b-vs-$c"
    & $py -m tcm_eval compare $b $c --delta 0.05 --margin-rationale $why `
        --selfcheck results\selfcheck-biancang-q8-200.json `
        --out "results\$stem.md" --verdict-out "results\$stem.verdict.json" 2>&1 |
        ForEach-Object { "$_" } | Out-File -FilePath "results\logs\$stem.log" -Encoding utf8
    L "compare $b -> $c exit $LASTEXITCODE (0 PASS / 1 FAIL / 2 INCONCLUSIVE)"
}

function Invoke-Continue {
    # 1. the pre-registration, with its revision record, must be in git, untouched
    $dirty = (& git status --porcelain -- @prereg 2>&1) -join ' '
    if ($dirty) { L "STOP: pre-registration files are not committed: $dirty"; return 3 }
    L ("plan committed: " + ((& git log -1 --format='%h %cI %s' -- $plan 2>&1) -join ' '))

    # the finished run must be there, and the chain must have been the one that stopped
    if (-not (Test-Path 'results\biancang-q8-500f.json')) { L 'STOP: run document missing'; return 3 }
    if (-not (Test-Path $chainMarker)) { L 'STOP: the chain has not written its marker'; return 3 }
    L ("chain marker: " + ((Get-Content $chainMarker -Encoding UTF8) -join ' '))

    # 2. the weights must be what the upstream says they are
    if (-not (Test-Path $model)) { L 'STOP: model file missing'; return 3 }
    $sz = (Get-Item $model).Length
    if ($sz -ne $want) { L "STOP: model file size $sz, expected $want"; return 3 }
    $h = (Get-FileHash $model -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $sha) { L "STOP: model sha256 $h, expected $sha"; return 3 }
    L "model verified: size $sz, sha256 $h"

    # 3. integrity before interpretation (corrected check, plan revision 3)
    $check = & $py tools\q8_integrity_check.py results\biancang-q8-500f.json results\logs\llama-server-biancang-q8.err.log 2>&1
    foreach ($line in $check) { L "  $line" }
    if ($LASTEXITCODE -ne 0) { L 'STOP: integrity checks failed; no comparison will be made'; return 4 }

    # 4. one server, the control's arguments
    $busy = (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count
    if ($busy -gt 0) { L 'STOP: port 8080 already in use'; return 3 }
    $p = $null
    try {
        $p = Start-Process -FilePath $srv -ArgumentList @('-m', $model, '--port', '8080', '--host', '127.0.0.1',
                '-c', '4096', '-ngl', '99', '--parallel', '1', '--alias', $alias) -WindowStyle Hidden -PassThru `
                -RedirectStandardOutput $serverOut -RedirectStandardError $serverErr
        if (-not (Wait-Ready)) { L 'STOP: server not ready after 10 min'; return 3 }
        L "server ready (pid $($p.Id))"
        try {
            $body = @{ model = $alias; messages = @(@{ role = 'user'; content = '请只回答一个字：好' }); max_tokens = 8; temperature = 0 } | ConvertTo-Json -Depth 5 -Compress
            $smoke = Invoke-RestMethod -Uri 'http://127.0.0.1:8080/v1/chat/completions' -Method Post -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 300
            $tps = $smoke.timings.predicted_per_second
            L ("smoke: model={0} answer={1} predicted tok/s={2:N2}" -f $smoke.model, $smoke.choices[0].message.content, $tps)
        } catch { L "smoke request failed: $($_.Exception.Message)" }

        # 5. the Q8 noise floor, measured before it is quoted (the chain's step 6)
        $t1 = Get-Date
        L 'selfcheck started: 200 items x 2 passes, cache off'
        & $py -m tcm_eval selfcheck --provider $alias --bench mtcmb --limit 200 --workers 1 `
            --prompt-variant zero --forcing all --out results\selfcheck-biancang-q8-200.json 2>&1 |
            ForEach-Object { "$_" } | Out-File -FilePath results\logs\selfcheck-biancang-q8-200.log -Encoding utf8
        $scExit = $LASTEXITCODE
        L ("selfcheck exit {0} after {1:N0} min" -f $scExit, ((Get-Date) - $t1).TotalMinutes)
        if ($scExit -ne 0 -or -not (Test-Path 'results\selfcheck-biancang-q8-200.json')) { L 'STOP: no noise floor for biancang-q8; no comparison will be made'; return 4 }

        # 6. the two comparisons named in the plan (the chain's step 7, same rationale strings)
        $r1 = 'delta=0.05 is the smallest round margin above all three measured noise floors: glm-air 0.037, biancang 0.025 and qwen-base 0.028 (selfcheck 200 items each, zero+all, cache off; 2026-11-30, 12-01, 12-05). The harness default 0.03 sits inside the glm-air floor, so it cannot separate a real change from re-run noise on that baseline; 0.05 clears all three. This is the quantisation caveat run planned in docs/q8-caveat-run-plan-2026-12-05.md before the data existed: same server args, same provider settings, same 500 items; the candidate is BianCang at Q8_0 and the baseline is the base model at Q4_K_M, so quantisation is deliberately NOT matched here - the comparison asks whether the Q4_K_M deficit survives at higher precision. The base model was not run at Q8_0. Margin set by bethz on 2026-12-01 for every 500-item verdict and kept unchanged here.'
        $r2 = 'delta=0.05 is the smallest round margin above all three measured noise floors: glm-air 0.037, biancang 0.025 and qwen-base 0.028 (selfcheck 200 items each, zero+all, cache off; 2026-11-30, 12-01, 12-05). The harness default 0.03 sits inside the glm-air floor, so it cannot separate a real change from re-run noise on that baseline; 0.05 clears all three. This is the within-model comparison of the quantisation caveat run planned in docs/q8-caveat-run-plan-2026-12-05.md: the same BianCang weights from the same upstream revision and the same quantiser, Q4_K_M as baseline and Q8_0 as candidate; only the quantisation differs. It describes what changing the quantisation did to this model and is not the control comparison against the base model. Margin set by bethz on 2026-12-01 for every 500-item verdict and kept unchanged here.'
        Compare-Runs 'qwen-base-500f' 'biancang-q8-500f' $r1
        Compare-Runs 'biancang-500f' 'biancang-q8-500f' $r2
        return 0
    }
    finally {
        if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Start-Sleep -Seconds 5 }
        L 'server stopped'
    }
}

L 'continuation start (chain stopped at the integrity gate; plan revision 3)'
$code = Invoke-Continue
L "continuation done (exit $code)"
[System.IO.File]::WriteAllText((Join-Path $root $marker), ("exit={0} at {1}" -f $code, (Get-Date -Format s)))
exit $code
