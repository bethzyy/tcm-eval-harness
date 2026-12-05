# Noise floors · three providers · 200 items × 2 passes · cache off

The same model, the same slice, run twice. The floor is the larger end of the 91% interval around the overall Δ between the passes (SPEC §6.2). A gate margin smaller than a model's floor measures that model's breathing, not a change.

| provider | model | **floor** | Δ A→B | 91% CI | items changed | provider errors | date |
|---|---|---:|---:|---|---:|---:|---|
| `glm-air` | glm-4.5-air (API, temperature 0) | **0.037** | -0.017 | [-0.037, +0.003] | 28 of 200 | 0 | 2026-11-30 |
| `biancang` | BianCang-Qwen2.5-7B Q4_K_M, local llama-server (temperature 0) | **0.025** | -0.008 | [-0.025, +0.009] | 37 of 195 | 5 | 2026-12-01 |
| `qwen-base` | Qwen2.5-7B-Instruct Q4_K_M, local llama-server (temperature 0), workers 1 | **0.028** | +0.010 | [-0.009, +0.028] | 29 of 200 | 0 | 2026-12-05 |

The `qwen-base` floor is the control arm's own breathing. Pass A ran inside `selfcheck`; pass B was re-run alone with `run` (same item selection: bench `mtcmb`, limit 200, seed 0; cache off) after a harness restart killed the job between the passes — the two passes come from different process lifetimes, which is what a re-run noise floor is meant to include. Per-task passes: `selfcheck-qwen-base-200.md`.

## BianCang: bit-identical on multiple choice, different on every long task

| task | pass A | pass B | Δ | changed |
|---|---:|---:|---:|---:|
| `TCM_Diagnosis` | 0.192 | 0.204 | +0.012 | 8 of 25 |
| `TCM_ED_A` | 0.920 | 0.920 | +0.000 | 0 of 25 |
| `TCM_ED_B` | 0.920 | 0.920 | +0.000 | 0 of 25 |
| `TCM_FRD` | 0.164 | 0.155 | -0.010 | 9 of 23 |
| `TCM_LitData` | 0.460 | 0.420 | -0.040 | 1 of 25 |
| `TCM_MSDD` | 0.120 | 0.070 | -0.050 | 4 of 25 |
| `TCM_PR` | 0.175 | 0.204 | +0.029 | 15 of 22 |
| `TCM_SE_B` | 0.560 | 0.560 | +0.000 | 0 of 25 |

## glm-air: differs everywhere, most on the long tasks

| task | pass A | pass B | Δ | changed |
|---|---:|---:|---:|---:|
| `TCM_Diagnosis` | 0.407 | 0.400 | -0.007 | 4 of 25 |
| `TCM_ED_A` | 0.920 | 0.920 | +0.000 | 0 of 25 |
| `TCM_ED_B` | 0.920 | 0.800 | -0.120 | 3 of 25 |
| `TCM_FRD` | 0.431 | 0.452 | +0.021 | 4 of 25 |
| `TCM_LitData` | 0.380 | 0.340 | -0.040 | 1 of 25 |
| `TCM_MSDD` | 0.593 | 0.573 | -0.020 | 3 of 25 |
| `TCM_PR` | 0.215 | 0.205 | -0.010 | 12 of 25 |
| `TCM_SE_B` | 0.800 | 0.840 | +0.040 | 1 of 25 |

## What this changes

- The harness default margin δ = 0.03 sits **inside** the glm-air floor (0.037). At δ = 0.03 a glm-air comparison cannot separate a real change from a re-run; `compare` lists `margin_above_noise_floor` as missing until the margin is raised. The 500-item verdicts use δ = 0.05, above all three floors (0.037, 0.025, 0.028).
- BianCang's floor is smaller but not zero, and it is not uniform: a cached re-run of its multiple-choice tasks reproduces the score exactly; a cached re-run of its long tasks hides real variation.
- Provider errors (timeouts) are excluded on both sides and counted in the table, not silently dropped.

Files: `selfcheck-glm-air-200.json`, `selfcheck-biancang-200.json` (in git); `selfcheck-<provider>-{a,b}.json` (the passes, local).

Generated 2026-12-01 by `tools/selfcheck_md.py`.
