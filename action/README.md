# tcm-eval gate · GitHub Action (v1)

> **Not published.** Prepared for a separate repository (`tcm-eval-action`, with `action.yml` at its
> root and a floating `v1` tag, as GitHub Marketplace requires). The harness is not on PyPI yet, so
> the action cannot run until the first release. 尚未发布；harness 上 PyPI 之前无法使用。

Runs `tcm-eval compare` on two result files and turns the three-state verdict into a CI step.
The comparison is **offline** — no API key, no model call — so it is safe on pull requests,
including from forks. Run the models (`tcm-eval run`, which needs keys) somewhere else: on `main`
or on a schedule, never on a PR.

## Usage · 用法

```yaml
- uses: <org>/tcm-eval-action@v1
  id: gate
  with: { version: "0.4.0", baseline: results/baseline.json, candidate: results/candidate.json }
```

Then `${{ steps.gate.outputs.verdict }}` is `PASS`, `FAIL` or `INCONCLUSIVE`.

Releasing an INCONCLUSIVE with a written reason (recorded in the report and in verdict.json):

```yaml
- uses: <org>/tcm-eval-action@v1
  with:
    version: "0.4.0"
    baseline: results/baseline.json
    candidate: results/candidate.json
    delta: "0.05"
    allow-inconclusive: "true"
    reason: "Hotfix for a tokenizer crash; 200-item slice; signed off by <name>"
```

## Inputs · 输入

| input | default | meaning |
|---|---|---|
| `version` | *(required)* | exact harness version from PyPI. Pinned on purpose: a gate whose code floats is not a gate |
| `baseline` | *(required)* | path to the baseline run result JSON |
| `candidate` | *(required)* | path to the candidate run result JSON |
| `delta` | `0.03` | non-inferiority margin δ; must exceed the model's `selfcheck` noise floor (SPEC §6.2) |
| `allow-inconclusive` | `false` | `true` = exit 0 on INCONCLUSIVE; requires `reason`. PASS/FAIL cannot be overridden |
| `reason` | `""` | written justification (who signs off, why) |
| `redact-gold` | `true` | keep gold answers and predictions out of compare.md (it lands in the job summary) |
| `package` | `tcm-eval-harness` | PyPI distribution name (the pyproject name; change only if renamed) |
| `python-version` | `3.12` | Python for pipx; the harness needs ≥ 3.11 |

## Outputs · 输出

| output | value |
|---|---|
| `verdict` | `PASS` · `FAIL` · `INCONCLUSIVE` · `ERROR` (tool failed, no verdict) |
| `exit-code` | `0` PASS or overridden INCONCLUSIVE · `1` FAIL · `2` INCONCLUSIVE · `3` tool failure |
| `overridden` | `true` when an INCONCLUSIVE was released |
| `verdict-json` | path of verdict.json (schema `verdict-1.x`, see SPEC.md §4) |
| `report` | path of compare.md, also appended to `$GITHUB_STEP_SUMMARY` |

## Exit codes, unchanged · 退出码原样

The step exits with the harness's own code, so the job goes red on FAIL (1) and on INCONCLUSIVE (2).
INCONCLUSIVE **blocks**: "not shown to be worse" is not "shown not to be worse".
A bad input or a harness crash exits **3** and sets `verdict=ERROR`: that is a broken pipeline, not a
regression. To act on the verdict in a later step, set `continue-on-error: true` on this step and read
`steps.gate.outputs.verdict`.

## What it does, step by step

1. `actions/setup-python` with `python-version`.
2. Deletes any previous `verdict.json` / `compare.md` in `$RUNNER_TEMP/tcm-eval` — a harness crash
   writes no verdict, and a stale one must not be read as this run's.
3. Validates inputs (`allow-inconclusive: true` without a non-blank `reason` → exit 3).
4. `pipx run --spec tcm-eval-harness==<version> tcm-eval compare <baseline> <candidate> --delta … --out … --verdict-out …`
   (the task text writes this as `pipx run tcm-eval==<version>`; that spelling works only if the PyPI
   distribution is renamed to `tcm-eval` — see the `package` input).
5. Reads `verdict.json` (authoritative; a mismatch with the process exit code is warned), sets the
   outputs, appends compare.md to the job summary, exits with the verdict's exit code.

Security: inputs reach the script only as environment variables, never spliced into its text, so a
`reason` containing `$(…)` or backticks stays literal text (checked locally with a pipx shim).

## Publishing checklist (future) · 发布清单

- [ ] first harness release on PyPI (trusted publishing job in `eval.yml.proposed`)
- [ ] new repository `tcm-eval-action`; this directory's `action.yml` at its root
- [ ] release `v1.0.0`, move the floating `v1` tag; Marketplace listing
- [ ] run the action once against the recorded `results/baseline.json` / `results/candidate.json`
      on a real runner (Linux and Windows) — so far it has only been run locally through a shim
