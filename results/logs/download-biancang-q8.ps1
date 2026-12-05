# Download BianCang Q8_0 (mradermacher GGUF), verify size and SHA256 against the
# upstream LFS record, log every attempt. Launched detached (WMI Win32_Process.Create)
# so a harness restart cannot kill it. Resume-safe: six byte-range parts, each appended
# only by what actually arrived and never past its own end.
#
# Upstream record (HF API, tree/main, read 2026-12-05):
#   BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf
#   size 8098525504  lfs.sha256 b8c7fb4098ea64dfc3ed4c37af69a2a681863efa49d755098dabdcd432f4baae
#   repo revision be1ca328d0da08c795ceec6791a3db9189e2defd (last modified 2025-04-05)
$ErrorActionPreference = 'Continue'
$name = 'BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf'
$repo = 'mradermacher/BianCang-Qwen2.5-7B-Instruct-GGUF'
$want = 8098525504
$sha  = 'b8c7fb4098ea64dfc3ed4c37af69a2a681863efa49d755098dabdcd432f4baae'
$dst  = "D:\models\$name"
$part = "D:\models\$name.parts"
$log  = 'results\logs\download-biancang-q8.log'
$marker = 'results\logs\download-biancang-q8.done.txt'
Set-Location 'C:\D\CAIE_tool\MyAIProduct2\findPos\tcm-projects\01-eval-harness'
Remove-Item $marker -Force -ErrorAction SilentlyContinue

function L($m) { Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format s), $m) -Encoding UTF8 }

$sources = @(
    @{ tag = 'mirror-direct'; base = "https://hf-mirror.com/$repo/resolve/main/$name";       proxy = $null },
    @{ tag = 'hf-proxy';      base = "https://huggingface.co/$repo/resolve/main/$name"; proxy = 'http://127.0.0.1:7897' }
)
# Route choice is measured, not guessed (data/runs/spd-probe.ps1, 2026-12-05 22:45): hf-mirror
# direct serves ~1 MB/s per stream; huggingface.co via the proxy ~0.09 MB/s; everything
# else fails. So every part goes to the mirror for the first two rounds and the proxy is
# only a fallback. Each curl call is time-bounded (--max-time) so one slow stream can never
# hold the round open; the part resumes from where it stopped.
$nparts = 12
$len = [long][math]::Ceiling($want / $nparts)

function Finish($ok, $why) {
    L ("DONE allOk={0} {1}" -f $ok, $why)
    [System.IO.File]::WriteAllText((Join-Path (Get-Location).Path $marker), ("allOk={0} {1}" -f $ok, $why))
    exit 0
}

L "start $name want=$want parts=$nparts sha256(expected)=$sha"

if (Test-Path $dst) {
    $sz = (Get-Item $dst).Length
    if ($sz -eq $want) {
        $h = (Get-FileHash $dst -Algorithm SHA256).Hash.ToLower()
        L "existing file size OK, sha256=$h"
        if ($h -eq $sha) { Finish $true 'already present and verified' } else { L 'existing file hash mismatch, deleting'; Remove-Item $dst -Force }
    } else { L "existing file wrong size $sz, deleting"; Remove-Item $dst -Force }
}

New-Item -ItemType Directory -Force $part | Out-Null
$complete = $false
for ($round = 1; $round -le 80 -and -not $complete; $round++) {
    $jobs = @()
    $allDone = $true
    for ($i = 0; $i -lt $nparts; $i++) {
        $b = [long]$i * $len
        $e = [math]::Min($b + $len, [long]$want) - 1          # inclusive end
        $pf = Join-Path $part ('p{0:d2}' -f $i)
        $cur = 0; if (Test-Path $pf) { $cur = (Get-Item $pf).Length }
        $need = ($e - $b + 1) - $cur
        if ($need -le 0) { continue }
        $allDone = $false
        if ($round -le 2) { $s = $sources[0] } else { $s = $sources[($i + $round) % 2] }
        $tmp = "$pf.tmp"
        Remove-Item $tmp, "$tmp.err" -Force -ErrorAction SilentlyContinue
        $a = @('-sS', '-L', '--fail', '--connect-timeout', '20', '--max-time', '300', '--noproxy', '*',
               '--speed-time', '40', '--speed-limit', '20000',
               '-r', ('{0}-{1}' -f ($b + $cur), $e), '-o', $tmp, '-A', 'Mozilla/5.0')
        if ($s.proxy) { $a = $a | Where-Object { $_ -ne '--noproxy' -and $_ -ne '*' }; $a += @('-x', $s.proxy) }
        $a += $s.base
        L ("round {0} part {1}: {2} bytes from {3} via {4}" -f $round, $i, $need, ($b + $cur), $s.tag)
        $jobs += @{ i = $i; pf = $pf; tmp = $tmp; need = $need; cap = ($e - $b + 1)
                    proc = (Start-Process -FilePath 'curl.exe' -ArgumentList $a -WindowStyle Hidden -PassThru -RedirectStandardError "$tmp.err") }
    }
    if ($allDone) { $complete = $true; break }
    foreach ($j in $jobs) {
        $j.proc.WaitForExit()
        $got = 0; if (Test-Path $j.tmp) { $got = (Get-Item $j.tmp).Length }
        $err = ''; if (Test-Path "$($j.tmp).err") { $err = (Get-Content "$($j.tmp).err" -Raw) }
        if ($got -gt 0 -and $got -le $j.need) {
            $fs = [System.IO.File]::Open($j.pf, [System.IO.FileMode]::Append)
            $in = [System.IO.File]::OpenRead($j.tmp); $in.CopyTo($fs); $in.Close(); $fs.Close()
        } elseif ($got -gt $j.need) { $err = 'SERVER IGNORED RANGE (discarded) ' + $err }
        Remove-Item $j.tmp, "$($j.tmp).err" -Force -ErrorAction SilentlyContinue
        $now = 0; if (Test-Path $j.pf) { $now = (Get-Item $j.pf).Length }
        L ("   part {0}: curl exit {1}, +{2} of {3} bytes, now {4}/{5} {6}" -f $j.i, $j.proc.ExitCode, [math]::Min($got, $j.need), $j.need, $now, $j.cap, $err.Trim())
    }
}
if (-not $complete) { Finish $false 'parts incomplete after 80 rounds' }

# assemble
L 'assembling'
$out = [System.IO.File]::Create($dst)
for ($i = 0; $i -lt $nparts; $i++) {
    $pf = Join-Path $part ('p{0:d2}' -f $i)
    $in = [System.IO.File]::OpenRead($pf); $in.CopyTo($out); $in.Close()
}
$out.Close()
$sz = (Get-Item $dst).Length
L ("assembled size={0} want={1}" -f $sz, $want)
if ($sz -ne $want) { Finish $false "size mismatch $sz" }
$h = (Get-FileHash $dst -Algorithm SHA256).Hash.ToLower()
L "sha256=$h"
if ($h -ne $sha) { Remove-Item $dst -Force; Finish $false 'SHA256 MISMATCH (file deleted)' }
L 'SHA256 OK'
Remove-Item $part -Recurse -Force
Finish $true "size and sha256 match the upstream LFS record"
