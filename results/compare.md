# Regression check

baseline **baseline** (glm-air:glm-4.5-air)  →  candidate **candidate** (glm:glm-4.7)
shared items: 46 · only-in-baseline 2 · only-in-candidate 0 · provider errors excluded: 2

| task | n | baseline | candidate | Δ | |
|---|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 6 | 0.396 | 0.458 | +0.062 | 🟢 |
| mtcmb/TCM_ED_A | 17 | 0.765 | 0.765 | +0.000 |  |
| mtcmb/TCM_SE_A | 5 | 0.600 | 0.600 | +0.000 |  |
| mtcmb/TCM_SE_B | 2 | 0.500 | 0.500 | +0.000 |  |
| tcmbench/CBF | 1 | 0.000 | 0.000 | +0.000 |  |
| tcmbench/CVR | 1 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/DDST | 1 | 1.000 | 0.000 | -1.000 | 🔴 |
| tcmbench/DDST_hard | 1 | 1.000 | 0.000 | -1.000 | 🔴 |
| tcmbench/FKU | 1 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/KHC | 2 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/PF | 1 | 1.000 | 0.000 | -1.000 | 🔴 |
| tcmbench/SCF | 1 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/SDDT | 1 | 0.000 | 0.000 | +0.000 |  |
| tcmbench/SDDT_hard | 1 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/SDT | 2 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/SDT_reverse | 1 | 1.000 | 1.000 | +0.000 |  |
| tcmbench/SDT_shuffle | 2 | 1.000 | 1.000 | +0.000 |  |
| **overall** | 46 | **0.726** | **0.668** | **-0.057** | 🔴 |

flipped ✓→✗: 8   ✗→✓: 7   threshold 0.05   → **FAIL**

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:195` gold {'疾病名称': '传染性单核细胞增多症', '病位证素': '脾、肺', '病性证素': '气虚、阴虚', '证名': '正虚邪恋'} · base {'疾病名称': '瘰疬', '病位证素': '肝、肺、脾', '病性证素': '阴虚、气虚、热毒', '证名': '阴虚火旺，气阴两虚'} → cand {'疾病名称': '瘰疬', '病位证素': '肺、肝、肾', '病性证素': '阴虚、气虚、热', '证名': '气阴两虚'}
- `mtcmb:TCM_Diagnosis:197` gold {'疾病名称': '紫癜', '病位证素': '表、营血', '病性证素': '风、热', '证名': '风热伤络'} · base {'疾病名称': '紫癜', '病位证素': '血分、肌肤、下焦', '病性证素': '热、风、血热', '证名': '风热伤络'} → cand {'疾病名称': '紫癜', '病位证素': '血络、肌肤', '病性证素': '风热、血热', '证名': '风热伤络'}
- `mtcmb:TCM_ED_A:1063` gold D · base D → cand E
- `mtcmb:TCM_ED_A:281` gold E · base E → cand D
- `mtcmb:TCM_SE_A:11` gold 禁用 · base 禁用 → cand 禁止使用
- `tcmbench:second_level:DDST:0` gold C · base C → cand A
- `tcmbench:second_level:PF:0` gold A · base A → cand E
- `tcmbench:third_level:DDST_hard:0` gold 3 · base 3 → cand 2

</details>
