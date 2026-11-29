# -*- coding: utf-8 -*-
"""``python -m tcm_eval web`` — a localhost viewer for the reports and the verdict.

This is a reader with one button, not a control surface: it shows what is in
``results/``, renders the markdown reports, and can run the offline demo (no
key, no network — it replays recorded answers). The gate of record remains the
CLI: ``verdict.json`` and its exit code. This page cannot change a verdict,
does not send anything anywhere, and binds to 127.0.0.1 only.

Markdown is rendered with the ``markdown`` package when it happens to be
installed and falls back to ``<pre>`` plain text when it is not — the viewer
must not become a dependency of the harness. Report files are local,
harness-generated content and are rendered as-is (they contain intentional
HTML such as ``<details>``); that is fine for a localhost viewer of one's own
files and is why this server never binds outside the loopback interface.
"""
from __future__ import annotations

import base64
import html
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx

from . import __version__, intake, paths, rubric

DEFAULT_PORT = 8790
_DEMO_TIMEOUT_S = 600


# --------------------------------------------------------------------------- #
# reading the results directory
# --------------------------------------------------------------------------- #

def _results() -> Path:
    return paths.results_dir()


def _md_files() -> list[dict]:
    """The human-readable artifacts in results/, newest first."""
    d = _results()
    if not d.is_dir():
        return []
    out = []
    for p in sorted(d.glob("*.md")):
        st = p.stat()
        out.append({"name": p.name, "mtime": st.st_mtime, "size": st.st_size})
    return sorted(out, key=lambda x: -x["mtime"])


def _verdict() -> dict | None:
    p = _results() / "verdict.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def render_markdown(text: str) -> str | None:
    """HTML for a report, or None when no markdown renderer is installed."""
    try:
        import markdown
    except ImportError:
        return None
    return markdown.markdown(text, extensions=["tables", "fenced_code"])


def run_demo() -> dict:
    """``tcm_eval demo`` in a subprocess — the same thing a terminal would run."""
    cwd = paths.SRC_ROOT if paths.in_source_checkout() else None
    t0 = time.monotonic()
    env = {k: v for k, v in __import__("os").environ.items()}
    env["PYTHONUTF8"] = "1"
    try:
        cp = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "tcm_eval", "demo"],
            cwd=cwd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=_DEMO_TIMEOUT_S, env=env)
        return {"ok": True, "exit_code": cp.returncode,
                "output": (cp.stdout + "\n" + cp.stderr).strip(),
                "seconds": round(time.monotonic() - t0, 1)}
    except subprocess.TimeoutExpired:
        return {"ok": False, "exit_code": None, "output": "demo timed out",
                "seconds": round(time.monotonic() - t0, 1)}


# --------------------------------------------------------------------------- #
# pages
# --------------------------------------------------------------------------- #

_STYLE = """\
:root { color-scheme: light dark; --line:#d0d7de; --muted:#6e7781; --bg:#fff; --soft:#f6f8fa;
        --pass:#1a7f37; --fail:#cf222e; --inc:#9a6700; --brand:#0969da; }
@media (prefers-color-scheme: dark) {
  :root { --line:#30363d; --muted:#8b949e; --bg:#0d1117; --soft:#161b22;
          --pass:#3fb950; --fail:#f85149; --inc:#d29922; --brand:#58a6ff; } }
* { box-sizing: border-box; }
body { font: 15px/1.65 -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif;
       margin: 0 auto; max-width: 74rem; padding: 0 1.4rem 5rem;
       color: #222; background: var(--bg); }
@media (prefers-color-scheme: dark) { body { color: #e6edf3; } }
a { color: var(--brand); text-decoration: none; } a:hover { text-decoration: underline; }
nav.top { position: sticky; top: 0; z-index: 20; display: flex; gap: 1.2rem; align-items: baseline;
          background: var(--bg); border-bottom: 1px solid var(--line); padding: .7rem 0;
          margin-bottom: 1.4rem; flex-wrap: wrap; }
nav.top .brand { font-weight: 700; }
nav.top a.nav { color: var(--muted); font-size: .92rem; }
nav.top a.nav[aria-current=page] { color: #222; font-weight: 600;
          border-bottom: 2px solid var(--brand); padding-bottom: .1rem; }
@media (prefers-color-scheme: dark) { nav.top a.nav[aria-current=page] { color: #fff; } }
nav.top .spacer { margin-left: auto; }
h1 { font-size: 1.5rem; margin: .2rem 0 .3rem; }
h2 { font-size: 1.08rem; margin-top: 1.8rem; }
h3 { font-size: .98rem; margin: 1.1rem 0 .2rem; }
.sub { color: var(--muted); font-size: .88rem; margin: 0 0 1.2rem; }
.note { color: var(--muted); font-size: .85rem; }
.card { border: 1px solid var(--line); border-radius: .7rem; padding: .9rem 1.1rem;
        margin: .9rem 0; background: var(--soft); }
.verdict { display: inline-block; font-size: 1.45rem; font-weight: 700;
           padding: .3rem 1rem; border-radius: .5rem; letter-spacing: .04em; }
.v-PASS { background: var(--pass); color: #fff; }
.v-FAIL { background: var(--fail); color: #fff; }
.v-INCONCLUSIVE { background: var(--inc); color: #fff; }
.v-NONE { background: var(--muted); color: #fff; }
dl.kv { display: grid; grid-template-columns: max-content 1fr; gap: .15rem 1rem; margin: .4rem 0; }
dl.kv dt { color: var(--muted); }
dl.kv dd { margin: 0; font-variant-numeric: tabular-nums; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0; font-size: .9rem; }
th, td { border-bottom: 1px solid var(--line); padding: .38rem .55rem; text-align: left;
         vertical-align: top; }
th { background: var(--soft); font-weight: 600; }
button { font: inherit; padding: .45rem 1.1rem; border-radius: .5rem;
         border: 1px solid var(--line); background: var(--soft); color: inherit; cursor: pointer; }
button:hover { border-color: var(--brand); }
button.primary { background: var(--brand); border-color: var(--brand); color: #fff; }
button:disabled { opacity: .55; cursor: wait; }
pre, code { font: 13px/1.5 Consolas, "Cascadia Mono", monospace; }
pre { overflow-x: auto; background: var(--soft); padding: .8rem; border-radius: .5rem;
      white-space: pre-wrap; word-break: break-word; }

/* ── 总览：两个入口 ───────────────────────────────────────────── */
.entries { display: grid; grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
           gap: 1rem; margin: 1.2rem 0; }
.entry { display: block; border: 1px solid var(--line); border-radius: .8rem; padding: 1.1rem 1.2rem;
         background: var(--soft); color: inherit; }
.entry:hover { border-color: var(--brand); text-decoration: none; }
.entry h2 { margin: 0 0 .2rem; font-size: 1.12rem; }
.entry .q { color: var(--muted); font-size: .86rem; margin: 0 0 .7rem; }
.entry ul { margin: .2rem 0 .9rem; padding-left: 1.1rem; font-size: .9rem; }
.entry .cta { color: var(--brand); font-weight: 600; font-size: .92rem; }
.entry.primary { border-width: 2px; border-color: var(--brand); }

/* ── 表单：步骤 + 分段控件 ───────────────────────────────────── */
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 21rem; gap: 1.4rem;
          align-items: start; }
@media (max-width: 60rem) { .layout { grid-template-columns: 1fr; } }
aside.panel { position: sticky; top: 4rem; border: 1px solid var(--line); border-radius: .8rem;
              padding: .9rem 1rem 1.1rem; background: var(--soft); }
.steps { display: flex; gap: .4rem; flex-wrap: wrap; margin: .4rem 0 1rem; }
.steps button { border-radius: 999px; padding: .2rem .85rem; font-size: .86rem; }
.steps button[aria-current=step] { background: var(--brand); border-color: var(--brand); color: #fff; }
section.step { display: none; }
section.step.on { display: block; }
.fld { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: .4rem 1rem;
       align-items: center; padding: .5rem 0; border-bottom: 1px dashed var(--line); }
.fld .lab { font-size: .93rem; }
.fld .hint { color: var(--muted); font-size: .8rem; margin-top: .1rem; }
.fld code { color: var(--muted); font-size: .74rem; margin-left: .45rem; }
.seg { display: inline-flex; border: 1px solid var(--line); border-radius: .45rem; overflow: hidden; }
.seg label { margin: 0; }
.seg input { position: absolute; opacity: 0; pointer-events: none; }
.seg span { display: block; padding: .18rem .6rem; font-size: .84rem; color: var(--muted);
            cursor: pointer; border-left: 1px solid var(--line); white-space: nowrap; }
.seg label:first-child span { border-left: 0; }
.seg input:checked + span { background: var(--brand); color: #fff; }
.seg input:focus-visible + span { outline: 2px solid var(--brand); outline-offset: -2px; }
.chips { display: flex; gap: .35rem; flex-wrap: wrap; margin: .35rem 0; }
.chip { border: 1px solid var(--line); border-radius: 999px; padding: .05rem .55rem;
        font-size: .84rem; background: var(--bg); }
.chip button { border: 0; background: none; padding: 0 .1rem 0 .25rem; color: var(--muted); }
input[type=text], input[type=search] { font: inherit; padding: .38rem .6rem; border: 1px solid var(--line);
        border-radius: .45rem; background: var(--bg); color: inherit; width: 100%; }

/* ── 结果 ───────────────────────────────────────────────────── */
.bar { display: flex; height: 8px; border-radius: 999px; overflow: hidden; background: var(--line);
       margin: .5rem 0 .2rem; }
.bar i { display: block; height: 100%; }
.todo li { margin: .15rem 0; font-size: .88rem; }
.prio { display: inline-block; font-size: .72rem; font-weight: 700; border-radius: .3rem;
        padding: 0 .35rem; margin-right: .35rem; color: #fff; }
.prio.p1 { background: var(--fail); } .prio.p2 { background: var(--inc); }
td.v-PASS { color: var(--pass); font-weight: 600; }
td.v-FAIL { color: var(--fail); font-weight: 600; }
td.v-INCONCLUSIVE { color: var(--inc); font-weight: 600; }
.headline { font-size: 1rem; line-height: 1.6; margin: .55rem 0 0; padding: .55rem .8rem;
            background: var(--bg); border-left: 3px solid var(--brand); border-radius: 0 .4rem .4rem 0; }
.md { border: 1px solid var(--line); border-radius: .6rem; padding: .6rem 1.1rem 1.4rem; }
blockquote { border-left: 3px solid var(--line); margin: .6rem 0; padding: .1rem .9rem; color: var(--muted); }
.back { font-size: .9rem; }
"""


def _nav(active: str) -> str:
    def link(href: str, label: str, key: str) -> str:
        cur = ' aria-current="page"' if key == active else ""
        return f'<a class="nav" href="{href}"{cur}>{label}</a>'
    return ('<nav class="top"><a class="brand" href="/">tcm-eval</a>'
            + link("/rubric", "产品评价", "rubric")
            + link("/model", "模型回归", "model")
            + link("/#reports", "报告", "reports")
            + f'<span class="spacer"></span><span class="note">v{__version__} · 本地只读</span></nav>')


# --------------------------------------------------------------------------- #
# 模型回归页（/model）：能测谁、我们已知谁、怎么跑
# --------------------------------------------------------------------------- #

def _runs() -> list[dict]:
    """results/*.json 里的运行记录（只读元数据，不加载 rows）。"""
    out = []
    d = _results()
    if not d.is_dir():
        return out
    for p in sorted(d.glob("*.json")):
        if p.name == "verdict.json":
            continue
        try:
            blob = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(blob, dict) or "summary" not in blob:
            continue
        s = blob.get("summary") or {}
        out.append({
            "file": p.name,
            "run_id": blob.get("run_id") or p.stem,
            "model": blob.get("model", ""),
            "provider": blob.get("provider", ""),
            "n": s.get("n") or blob.get("n"),
            "score": s.get("overall"),
            "label": (blob.get("label") or "")[:70],
            "mtime": p.stat().st_mtime,
        })
    return sorted(out, key=lambda r: -r["mtime"])


def _provider_rows() -> list[dict]:
    rows = []
    try:
        from . import providers
        cfg = providers.load_providers()
    except Exception:                                    # noqa: BLE001
        return rows
    for name, spec in cfg.items():
        kind = spec.get("kind", "openai")
        base = str(spec.get("base_url") or "")
        key = ""
        if kind != "replay":
            try:
                key = providers._read_key(spec)            # noqa: SLF001
            except Exception:                              # noqa: BLE001
                key = ""
        local = "localhost" in base or "127.0.0.1" in base
        rows.append({
            "name": name, "kind": kind, "model": spec.get("model", ""),
            "label": spec.get("label", ""),          # 中文套餐名（给人选）
            "base_url": base or ("（离线录制）" if kind == "replay" else ""),
            "ready": kind == "replay" or bool(key) or local,   # 本地服务不需要 key
        })
    return rows


def _bench_rows() -> list[dict]:
    """题库：名称、说明、本机语料规模（有就算，没有就说明）。"""
    rows = []
    mtcmb = None
    try:
        cand = Path(paths.SRC_ROOT).resolve().parent / "_staging" / "mtcmb-full"
        if cand.is_dir():
            files = sorted(cand.glob("*.jsonl"))
            mtcmb = (len(files), sum(f.stat().st_size for f in files))
    except Exception:                                    # noqa: BLE001
        mtcmb = None
    rows.append({"bench": "tcmbench-demo", "desc": "内置小题库，离线 demo 用", "size": "随包"})
    rows.append({"bench": "mtcmb", "desc": "中医执业/主治考试题（选择+填空+开放）",
                 "size": f"{mtcmb[0]} 个 jsonl / {mtcmb[1] // 1024 // 1024} MB" if mtcmb else "未检测到数据"})
    rows.append({"bench": "tcm_best4sdt", "desc": "结构化病案/辨证数据集", "size": "见 _staging/tcm-best4sdt"})
    rows.append({"bench": "all", "desc": "以上全部", "size": "—"})
    return rows


#: MTCMB 的 12 种题型：任务名 →（中文名，考什么）。
#: 这张表是页面「中医方向」那一屏的全部内容来源——它回答的是「测什么」，
#: 而不是「接了哪些厂商」。厂商只是管道。
TASK_ZH = {
    "TCM_Diagnosis": ("辨证诊断", "给一组症状与舌脉，答疾病名称 + 病位/病性证素"),
    "TCM_FRD": ("辨证论治", "给症状，答治法与方剂"),
    "TCM_ED_A": ("基础理论 · 单选", "中医基础/诊断学单选题（全国主治医师题库）"),
    "TCM_ED_B": ("执业医师 · 单选", "执业医师考试单选题（全国题库）"),
    "TCM_SE_A": ("药典剂量 · 填空", "《中国药典》2020 版常用内服剂量"),
    "TCM_SE_B": ("药典安全 · 单选", "有毒/大毒药材辨识"),
    "TCM_FT": ("简答论述", "按要点评分的主观题"),
    "TCM_CHGD": ("医患对话", "多轮问诊对话后给判断"),
    "TCM_MSDD": ("病案诊断", "完整病案 → 诊断"),
    "TCM_PR": ("病案处方", "完整病案 → 处方"),
    "TCMeEE": ("古籍实体抽取", "医案原文 → 症状/药材/方剂等实体"),
    "TCM_LitData": ("文献标注", "古籍条文的结构化标注"),
}


def _task_compare() -> tuple[list[dict], list[str], dict]:
    """现有运行的分题型对比：baseline vs「最新的另一个运行」。

    返回 (rows, used, labels)。对比对象自动选：优先 candidate，否则取
    baseline 之外最新的运行（2026-11-17 起本机有 biancang 垂类实测，
    它也应该出现在这页，而不是只认 glm 那一对）。
    """
    runs = sorted(_runs(), key=lambda r: -r["mtime"])
    base = next((r for r in runs if r["run_id"] == "baseline"), None)
    cand = next((r for r in runs if r["run_id"] == "candidate"), None)
    if cand is None:
        cand = next((r for r in runs if r is not base and r["run_id"] != "baseline"), None)
    if not base or not cand:
        return [], [], {}

    def per(run: dict) -> dict:
        p = _results() / run["file"]
        try:
            blob = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return (blob.get("summary") or {}).get("per_task") or {}
    pb, pc = per(base), per(cand)
    used = sorted({t.split("/")[-1] for t in pb} | {t.split("/")[-1] for t in pc})
    rows = []
    for t in used:
        b = next((v["score"] for k, v in pb.items() if k.endswith(t)), None)
        c = next((v["score"] for k, v in pc.items() if k.endswith(t)), None)
        zh = TASK_ZH.get(t, (t, ""))[0]
        rows.append({"task": t, "zh": zh, "base": b, "cand": c,
                     "delta": (c - b) if (b is not None and c is not None) else None})
    labels = {"base_model": base["model"], "cand_model": cand["model"]}
    return rows, used, labels


def _model_html() -> str:
    runs = _runs()
    provs = _provider_rows()
    bench = _bench_rows()
    ready = [p for p in provs if p["ready"] and p["kind"] != "replay"]
    pick = ready[0]["name"] if ready else (provs[0]["name"] if provs else "glm")
    esc = html.escape

    run_rows = "".join(
        '<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class="note">{}</td></tr>'.format(
            esc(r["run_id"]), esc(r["model"]), esc(r["provider"]),
            r["n"] if r["n"] is not None else "—",
            f'{r["score"]:.3f}' if isinstance(r["score"], (int, float)) else "—",
            _fmt_time(r["mtime"]))
        for r in runs) or '<tr><td colspan="6" class="note">results/ 里还没有运行记录</td></tr>'

    prov_rows = "".join(
        f'<tr><td><b>{esc(p["label"] or p["name"])}</b>'
        f'<div class="note"><code>{esc(p["name"])}</code></div></td>'
        f'<td>{esc(p["model"])}</td>'
        f'<td class="note">{esc(p["kind"])}</td><td class="note">{esc(p["base_url"])}</td>'
        f'<td>{"✅ 可用" if p["ready"] else "⚠ 缺 key"}</td></tr>'
        for p in provs)

    bench_rows = "".join(
        f'<tr><td><code>{esc(b["bench"])}</code></td><td>{esc(b["desc"])}</td>'
        f'<td class="note">{esc(b["size"])}</td></tr>' for b in bench)

    # 中医方向：12 种题型，标出这次对比真正覆盖了哪几种
    cmp_rows, used, labels = _task_compare()
    used_set = set(used)
    task_rows = "".join(
        '<tr><td><code>{}</code></td><td>{}</td><td class="note">{}</td><td>{}</td></tr>'.format(
            esc(t), esc(TASK_ZH.get(t, (t, ""))[0]), esc(TASK_ZH.get(t, ("", ""))[1]),
            "✅ 本次对比覆盖" if t in used_set else "—")
        for t in TASK_ZH)

    def _num(v, fmt="{:.3f}"):
        return fmt.format(v) if isinstance(v, (int, float)) else "—"
    cmp_html = "".join(
        '<tr><td>{}</td><td class="note">{}</td><td>{}</td><td>{}</td><td>{}</td></tr>'.format(
            esc(r["zh"]), esc(r["task"]), _num(r["base"]), _num(r["cand"]),
            ("{:+.3f}".format(r["delta"])) if isinstance(r["delta"], (int, float)) else "—")
        for r in cmp_rows) or '<tr><td colspan="5" class="note">没有可对比的运行</td></tr>'

    return (_MODEL_PAGE.replace("@STYLE@", _STYLE).replace("@NAV@", _nav("model"))
            .replace("{BASE}", esc(labels.get("base_model", "—")))
            .replace("{CAND}", esc(labels.get("cand_model", "—")))
            .replace("@RUNS@", run_rows).replace("@PROVS@", prov_rows)
            .replace("@BENCH@", bench_rows).replace("@TASKS@", task_rows)
            .replace("@CMP@", cmp_html).replace("@N_USED@", str(len(used)))
            .replace("@N_TASKS@", str(len(TASK_ZH)))
            .replace("@PICK@", esc(pick)).replace("@N_PROV", str(len(provs))))


_MODEL_PAGE = """\
<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>中医能力回归门禁 · tcm-eval</title><style>@STYLE@</style>
<body>
@NAV@
<h1>中医能力回归门禁</h1>
<p class="sub">被测对象是<b>模型在中医题目上的表现</b>——辨证、选方、药典剂量与毒性、医案、古籍实体。
智谱 / 通义 / Claude / 本地 Ollama 只是「怎么连上模型」的<b>管道</b>，不是评测对象。
问的问题只有一个：<b>换了模型或改了提示词之后，中医题上有没有变差？</b>答案三态：PASS / FAIL / 判不了。</p>

<h2>① 测什么（中医方向）</h2>
<p class="sub">题库来自 MTCMB：中医执业/主治考试题、辨证与病案、药典安全条目、古籍医案。
共 @N_TASKS@ 种题型，<b>本次真实对比覆盖了其中 @N_USED@ 种</b>（见第四屏）。
不是「通用能力测试」，也不是排行榜——没有一道题在问「你聪不聪明」。</p>
<table><tr><th>任务</th><th>题型</th><th>考什么</th><th>状态</th></tr>@TASKS@</table>

<h2>② 目标：一个问题，一个答案</h2>
<div class="card">
  <p style="margin:.1rem 0"><b>换模型、改提示词、换版本之后，中医题上会不会变差？</b></p>
  <p class="note" style="margin:.3rem 0 0">所以它必须有<b>基线</b>：先固定一个已知水平的模型跑一遍，
    新模型与它比较——不是与「满分」比，也不是与别家的宣传比。
    差距超过容忍值 δ 且样本够，判 FAIL；样本不够，判 INCONCLUSIVE（判不了），不给结论。</p>
</div>

<h2>③ 已有实测：分题型看差在哪</h2>
<table><tr><th>题型</th><th>任务</th><th>基线 {BASE}</th><th>候选 {CAND}</th><th>Δ</th></tr>@CMP@</table>
<p class="note">读法：客观题（基础理论、药典安全）差距小；<b>辨证诊断往往差距最大</b>——
这是模型在中医上真正的短板，也是这个门禁最有用的地方：
它把「哪一类题在退步」指出来，而不是只给一个总分。</p>

<h2>④ 然后是管道：怎么接一个模型</h2>
<p class="sub">四种接法：<b>OpenAI 兼容接口</b>、<b>Anthropic 接口</b>、<b>本地 Ollama</b>、
<b>录好的答案文件</b>（离线重放，demo 用）。模型写在项目根 <code>providers.yaml</code>，
一个通道一段配置——加模型不用改代码。</p>
<table><tr><th>套餐 / 通道</th><th>模型</th><th>接口类型</th><th>地址</th><th>状态</th></tr>@PROVS@</table>
<p class="note">两套智谱套餐各自独立：配额用尽时换另一条跑（<code>--provider glm</code> ↔ <code>--provider glm-b</code>），
不用改 key 文件、不用改代码。本地 Ollama / 扁仓不需要 key。</p>
<p class="note">共 @N_PROV 个通道。缺 key 的补上 <code>api_key_env</code>/<code>api_key_file</code> 即可。
<b>注意：配好通道 ≠ 跑过。</b>qwen、claude 通道已配好但<b>还没有跑过</b>——没有数据就是没有数据。</p>

<h2>⑤ 运行记录（results/*.json）</h2>
<table><tr><th>运行</th><th>模型</th><th>通道</th><th>题数</th><th>准确率</th><th>时间</th></tr>@RUNS@</table>
<p class="note">现有真实对比：glm-4.5-air 作基线、glm-4.7 作候选，200 题 MTCMB 切片，
147 题可比，判 <b>PASS</b>（Δ +0.098，91% CI [+0.051, +0.145]）。</p>

<h2>⑥ 题库</h2>
<table><tr><th>--bench</th><th>说明</th><th>本机规模</th></tr>@BENCH@</table>

<h2>⑦ 怎么跑（三步，在项目目录下）</h2>
<pre># ① 基线跑一次（换模型时不用重跑，除非换了题库）
python -m tcm_eval run --provider glm-air --bench mtcmb --limit 200 --run-id baseline

# ② 候选模型
python -m tcm_eval run --provider @PICK@ --bench mtcmb --limit 200 --run-id candidate

# ③ 判定（写 verdict.json，退出码 0/1/2）
python -m tcm_eval compare baseline candidate</pre>
<p class="note">不想花钱先看效果：<code>python -m tcm_eval demo</code> 重放两次真实运行，
免 key、不联网。加 <code>--shuffle-options</code> 测「换个选项顺序还答得对吗」；
<code>--forcing</code> 是答案抽取的二次矫正，跨模型比较时必须对全部题用同一档。</p>

<div class="card">
  <b>边界（写在这里，不是客套）</b>
  <p class="note" style="margin:.3rem 0 0">本门禁只证明<b>相对不退步</b>：它基于执业考试题的自动评分，
    不评估临床正确性、安全性、开放式回答与诊疗替代性，未经临床审核。
    <b>考题非劣 ≠ 临床安全</b>；题库是公开考题，存在污染风险。
    在中国，被评模型不得替代医师本人提供诊疗服务、不得自动生成处方
    （《互联网诊疗监管细则（试行）》第 13、21 条），本工具不评估这一项。</p>
</div>
</body></html>
"""

_INDEX = """\
<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>tcm-eval · 两道门</title><style>@STYLE@</style>
<body>
@NAV@
<h1>两道门，不是一张排行榜</h1>
<p class="sub">同一套三态纪律（PASS / FAIL / <b>判不了</b>）用在两个对象上：
一个药膳产品的<b>说法</b>，和一个 AI 模型的<b>回归</b>。它只回答「有没有变差」「说法合不合规」，
不回答「谁更聪明」「药膳有没有效」。</p>

<div class="entries">
  <a class="entry primary" href="/rubric">
    <h2>① 评测产品（<code>rubric</code>）</h2>
    <p class="q">对象是产品档案，不是模型</p>
    <ul>
      <li>按 <b>T/ZGYSYJH 005—2024</b> 的 <b>24 项指标 + 2 条红线</b>逐项判</li>
      <li>三步走：产品信息 → 声称自查 → 人工判定，<b>右边实时出结论</b></li>
      <li>每一项都写明理由；判不了就列出「还差什么才能有结论」</li>
      <li>可导出 Markdown 报告与档案 JSON，下次接着改</li>
    </ul>
    <span class="cta">开始评价 →</span>
  </a>

  <a class="entry" href="/model">
    <h2>② 评测模型（<code>compare</code>）</h2>
    <p class="q">对象是 AI 模型，不是产品</p>
    <ul>
      <li><b>评测模型</b>（<code>compare</code>）：200 道中医题，候选模型与基线的正确率比「有没有变差」</li>
      <li>真实例：glm-4.5-air 0.622 → glm-4.7 0.690（+0.068），判 <b>PASS</b></li>
      <li><b>为什么有第三态 INCONCLUSIVE</b>：48 题宣布「提升 3%」不成立——δ=0.03 约需 <b>1374</b> 题</li>
      <li>它是门禁：退出码 0/1/2 交给 CI 阻断合并，不是给人看的报告</li>
    </ul>
    <span class="cta">看能测哪些模型、怎么跑 →</span>
  </a>
</div>

<section id="model">
  <h2>最近一次判定 · verdict.json</h2>
  <div class="card">@VERDICT@</div>

  <h2>离线 demo · 不花钱看门禁怎么判</h2>
  <div class="card">
    <p>重放两次真实运行（glm-4.5-air → glm-4.7，200 题），重打分、重做统计、重新判定。
       免密钥、不联网、在临时目录里跑，不写 results/。</p>
    <button id="go" class="primary">跑 demo（约 10–40 秒）</button>
    <span id="status" class="note"></span>
    <pre id="out" hidden></pre>
    <p class="note">模型不在页面里跑：<code>run</code> 用 API key 现场问模型产出答案文件，
       <code>compare</code> 比两份答案文件。它不评「药膳是否有效」，也不替代人工评审。</p>
  </div>

  <h2 id="reports">报告 · results/*.md</h2>
  @LIST@
</section>
</body>
<script>
const btn = document.getElementById('go'), st = document.getElementById('status'),
      out = document.getElementById('out');
btn.addEventListener('click', async () => {
  btn.disabled = true; out.hidden = true;
  st.textContent = '跑着…重放 200 题 + 统计判定';
  const t0 = performance.now();
  try {
    const r = await fetch('/api/demo', {method: 'POST'});
    const j = await r.json();
    out.hidden = false;
    out.textContent = j.output + '\\n\\n[exit ' + j.exit_code + ' · ' +
                      ((performance.now() - t0) / 1000).toFixed(1) + 's]';
    st.textContent = j.ok ? '完成' : '失败';
  } catch (e) { st.textContent = '请求失败: ' + e; }
  btn.disabled = false;
});
</script>
</html>
"""

_REPORT = """\
<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@NAME@ · tcm-eval</title><style>@STYLE@</style>
<body>
<p class="back"><a href="/">&larr; 返回 · back</a></p>
<h1>@NAME@</h1>
<p class="sub">@META@</p>
<div class="md">
@BODY@
</div>
</body></html>
"""


def _fmt_time(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def _verdict_html(v: dict | None) -> str:
    if v is None:
        return ('<span class="verdict v-NONE">无 verdict.json</span>'
                '<p class="note">results/ 里还没有判定——跑一次 <code>compare</code>（或先点下面的 '
                'demo 看看门禁怎么判）。</p>')
    verdict = v.get("verdict", "?")
    esc = html.escape
    kv = "".join(
        f"<dt>{esc(str(k))}</dt><dd>{esc(str(v.get(k, '—')))}</dd>"
        for k in ("headline", "delta", "ci", "n_pairs", "n_clusters", "needed_n",
                  "p_pass_if_equal", "report_completeness", "time"))
    return (f'<span class="verdict v-{esc(verdict)}">{esc(verdict)}</span>'
            + ("<p class='note'>&#9888; 该 INCONCLUSIVE 曾被 --allow-inconclusive 覆盖，"
               "见报告尾部 OVERRIDDEN 行。</p>" if v.get("overridden") else "")
            + f"<dl class='kv'>{kv}</dl>"
            + "<p class='note'>字段含义见 SPEC.md §4 / docs/zh/reading-the-report.md。</p>")


def _index_html() -> str:
    files = _md_files()
    if files:
        rows = "".join(
            f'<tr><td><a href="/report/{html.escape(f["name"])}">{html.escape(f["name"])}</a></td>'
            f'<td>{_fmt_time(f["mtime"])}</td><td>{f["size"]:,} B</td></tr>'
            for f in files)
        listing = (f'<table><tr><th>文件</th><th>修改时间</th><th>大小</th></tr>{rows}</table>')
    else:
        listing = '<p class="note">results/ 里还没有 .md 报告。</p>'
    return (_INDEX.replace("@STYLE@", _STYLE).replace("@NAV@", _nav("model"))
            .replace("@VERSION@", __version__)
            .replace("@VERDICT@", _verdict_html(_verdict())).replace("@LIST@", listing))


def _report_html(name: str) -> str | None:
    """A report page, or None when `name` is not a file in results/."""
    d = _results()
    if not d.is_dir() or name not in {p.name for p in d.glob("*.md")}:
        return None
    p = d / name
    text = p.read_text(encoding="utf-8")
    body = render_markdown(text)
    if body is None:  # no renderer installed → readable plain text
        body = f"<pre>{html.escape(text)}</pre>"
    meta = f"{_fmt_time(p.stat().st_mtime)} · {p.stat().st_size:,} B · {html.escape(str(p))}"
    return (_REPORT.replace("@STYLE@", _STYLE).replace("@NAME@", html.escape(name))
            .replace("@META@", meta).replace("@BODY@", body))


# --------------------------------------------------------------------------- #
# 说明书 → 档案（intake）：文字/文档离线解析；图片走 GLM 视觉模型（需 key）
# --------------------------------------------------------------------------- #

_GLM_KEY_FILE = Path(r"C:\D\CAIE_tool\LLM_Configs\GLM\apikeyValue.txt")

_OCR_PROMPT = (
    "把这张产品说明书/包装照片里的文字**原样**抄录下来：保留换行、标点和数字，"
    "不要总结、不要补全、不要翻译、不要解释。看不清的字用「□」代替。"
    "只输出抄录到的文字本身。"
)


def _glm_key() -> str:
    key = os.environ.get("TCM_EVAL_GLM_KEY", "").strip()
    if key:
        return key
    try:
        return _GLM_KEY_FILE.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""


def ocr_image(b64: str, mime: str) -> str:
    """图片 → 文字。用视觉模型只做**抄录**，不做理解——理解交给规则层，
    因为规则层的每条结论都能指回原句，模型的转述不能。"""
    key = _glm_key()
    if not key:
        raise RuntimeError("本机没有 GLM key：设置环境变量 TCM_EVAL_GLM_KEY，"
                           f"或把 key 放到 {_GLM_KEY_FILE}")
    model = os.environ.get("GLM_VISION_MODEL", "glm-4v")
    payload = {
        "model": model, "temperature": 0.01,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": _OCR_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ]}],
    }
    r = httpx.post("https://open.bigmodel.cn/api/paas/v4/chat/completions",
                   json=payload, headers={"Authorization": f"Bearer {key}"}, timeout=90)
    if r.status_code != 200:
        raise RuntimeError(f"GLM {r.status_code}: {r.text[:200]}")
    try:
        return r.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError) as exc:
        raise RuntimeError(f"GLM 返回结构异常：{exc}") from exc



_TRI = (("", "未提供"), ("true", "是"), ("false", "否"))

#: 档案里的布尔字段：字段名、界面标签、**看实物时该找的那句话**
_PROFILE_FIELDS = [
    ("declares_ratio", "标注了食药物质的比例/用量", "包装或说明里有没有写每味药的克数或占比"),
    ("declares_constitution", "写明适合的体质或人群", "有没有写「适合气虚体质」这类适应范围"),
    ("declares_caution", "写明注意事项", "有没有写不适宜人群、禁忌、用量提醒"),
    ("disclaimer_present", "注明不能代替药物", "有没有印「本品不能代替药物」这句话"),
    ("declares_usage", "有食用方法说明", "怎么吃、吃多少、隔多久吃"),
    ("declares_packaging", "包装信息完整", "净含量、贮存条件、生产日期等"),
    ("declares_production", "有生产与储存规范", "生产企业、许可编号、贮存要求"),
    ("declares_maker", "标明药膳制作师", "制作者姓名或资质"),
    ("declares_recipe_source", "配方来源可溯", "古方 / 临床 / 自研，写没写清"),
]

_RED_FIELD = ("efficacy_claim", "宣称了治疗或疗效", "出现「治疗」「根治」「降三高」「见效」等字样即命中红线")


def _seg(name: str, label: str, hint: str, *, red: bool = False) -> str:
    rid = html.escape(name)
    opts = "".join(
        f'<label><input type="radio" name="{rid}" value="{v}"><span>{t}</span></label>'
        for v, t in _TRI)
    return (f'<div class="fld"><div><div class="lab">'
            f'{"<b style=color:var(--fail)>红线 · </b>" if red else ""}'
            f'{html.escape(label)}</div>'
            f'<div class="hint">{html.escape(hint)}</div></div>'
            f'<div class="seg">{opts}</div></div>')


def _seg_manual(ind: dict) -> str:
    iid = html.escape(ind["id"])
    opts = "".join(
        f'<label><input type="radio" name="m_{iid}" value="{v}"><span>{t}</span></label>'
        for v, t in _TRI)
    return (f'<div class="fld"><div><div class="lab">{html.escape(ind.get("name", ""))}'
            f'<code>{iid}</code></div>'
            f'<div class="hint">{html.escape(ind.get("level1", ""))}</div></div>'
            f'<div class="seg">{opts}</div></div>')


def _example_json() -> str:
    p = paths.data_dir() / "rubric" / "example-profile.json"
    try:
        return p.read_text(encoding="utf-8-sig")
    except OSError:
        return "{}"


def _rubric_html() -> str:
    """产品评价向导：三步填 + 右侧实时结论 + 独立结果区。

    前后端边界：页面只把**表单值**POST 给 /api/rubric，判定全部由 Python 的
    rubric.evaluate 算（页面不重实现规则）；请求只在本机、只算不落盘。
    判定权威仍是 CLI——页面是「能不能用」，CLI 是「算不算数」。
    """
    base = _PROFILE_FIELDS
    fields = "".join(_seg(f, lab, hint) for f, lab, hint in base)
    red = _seg(*_RED_FIELD, red=True)
    try:
        rl = rubric.load_rubric()
        manual = [i for i in rl.get("indicators", []) if i.get("mode") != "auto"]
        manual_fields = "".join(_seg_manual(i) for i in manual)
        standard = f'{rl.get("standard", "")}《{rl.get("title", "")}》'
    except Exception as exc:                              # noqa: BLE001
        manual_fields, standard = "", "（判据文件读取失败）"
        sys.stderr.write(f"[web] rubric load failed: {exc!r}\n")

    return ( _RUBRIC_PAGE.replace("@STYLE@", _STYLE).replace("@NAV@", _nav("rubric"))
            .replace("@STANDARD@", html.escape(standard))
            .replace("@FIELDS@", fields).replace("@RED@", red)
            .replace("@MANUAL@", manual_fields)
            .replace("@N_MANUAL@", str(len(manual)))
            .replace("@EXAMPLE@", _example_json()) )


_RUBRIC_PAGE = """\
<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>产品评价 · tcm-eval rubric</title><style>@STYLE@</style>
<style>
/* 借鉴 ai-food-scanner 的三色横幅 + Open Food Facts 的历史 + promptfoo 的过滤 */
.vbanner { border-radius: .8rem; padding: 1rem 1.2rem; margin: .6rem 0; color: #fff; }
.vbanner.PASS { background: var(--pass); } .vbanner.FAIL { background: var(--fail); }
.vbanner.INCONCLUSIVE { background: var(--inc); }
.vbanner .big { font-size: 1.6rem; font-weight: 800; letter-spacing: .04em; }
.vbanner .sub { color: rgba(255,255,255,.85); font-size: .85rem; }
.countsbar { display: flex; height: 10px; border-radius: 999px; overflow: hidden; margin-top: .5rem; background: rgba(255,255,255,.3); }
.countsbar i { display: block; height: 100%; background: #fff; opacity: .95; }
.hist { display: flex; gap: .4rem; flex-wrap: wrap; margin: .5rem 0; }
.hist button { border: 1px solid var(--line); background: var(--soft); color: inherit;
               border-radius: .5rem; padding: .25rem .6rem; font-size: .84rem; cursor: pointer; font-family: inherit; }
.hist button:hover { border-color: var(--brand); }
.hist .hv { font-weight: 700; margin-right: .3rem; }
.hv.PASS { color: var(--pass); } .hv.FAIL { color: var(--fail); } .hv.INCONCLUSIVE { color: var(--inc); }
.fchips { display: flex; gap: .4rem; margin: .6rem 0; flex-wrap: wrap; }
.fchip { border: 1px solid var(--line); background: var(--soft); color: inherit; border-radius: 999px;
         padding: .12rem .7rem; font-size: .84rem; cursor: pointer; font-family: inherit; }
.fchip[aria-pressed="true"] { background: var(--brand); color: #fff; border-color: var(--brand); }
tr.row-FAIL { cursor: pointer; }
tr.row-FAIL td { background: rgba(207,34,46,.06); }
tr.row-FAIL:hover td { background: rgba(207,34,46,.14); }
@keyframes flash { 0%,100% { background: transparent; } 30% { background: rgba(9,105,218,.18); } }
.flash { animation: flash 1.2s ease 2; }
</style>
<body>
@NAV@
<h1>评一个药膳产品</h1>
<p class="sub">判据：<b>@STANDARD@</b> —— 24 项指标 + 2 条红线。
判的是<b>包装/说明书上的说法是否合规</b>，不是「这个产品有没有效」；
每一项都会写明理由，判不了会告诉你还差什么。本页只在本机计算，不写 results/、不上传。</p>

<div class="layout">
<main>
  <div class="steps">
    <button type="button" data-go="1" aria-current="step">① 产品信息</button>
    <button type="button" data-go="2">② 声称自查</button>
    <button type="button" data-go="3">③ 人工判定</button>
    <span class="note" style="margin-left:auto">已填 <b id="done">0</b> / 23</span>
  </div>

  <form id="f">
    <section class="step on" data-step="1">
      <div class="card" style="margin-top:0" id="histbox" hidden>
        <b>最近评价过</b><span class="note">（存在这台电脑的浏览器里，点击载入重评）</span>
        <div class="hist" id="hist"></div>
      </div>

      <div class="card" style="margin-top:.6rem">
        <b>第一步：这是在评谁</b>
        <p class="note" style="margin:.2rem 0 0">填一个具体产品（不是品牌，也不是门店）。食药物质从<b>在册名单</b>里挑——
          不在 106 条名单里的会直接判不合格，这是 005 的硬要求。</p>
      </div>

      <div class="card" id="drop">
        <b>懒人入口：从说明书导入</b>
        <p class="note" style="margin:.2rem 0 .5rem">三种都行：<b>截图后直接 Ctrl+V 粘到下面</b>、
          把图片/文档拖进这张卡片、或者点选文件。自动把下面能判的项填好，
          <b>每项都会显示依据原句</b>，你可以随手改——解析只是建议，不是判决。</p>
        <textarea id="src" rows="5" placeholder="① 粘贴说明书文字  ② 或者复制一张说明书截图后在这里按 Ctrl+V  ③ 也可以把图片/文档拖进这张卡片"></textarea>
        <p style="margin:.5rem 0 0">
          <input type="file" id="file" accept=".txt,.md,.docx,.pdf,image/*">
          <button type="button" id="parse" class="primary">解析并填入</button>
          <span id="ist" class="note"></span>
        </p>
        <div id="pv" style="display:none;margin:.5rem 0 0">
          <img id="pvi" alt="粘贴的图片预览" style="max-height:220px;max-width:100%;border:1px solid var(--line);border-radius:.5rem">
        </div>
        <div id="iev"></div>
      </div>

      <div class="fld" style="grid-template-columns:1fr"><div>
        <div class="lab">产品名</div>
        <div class="hint">写成一句能辨认的话，例如「山药枸杞龙眼糕（预包装）」</div>
        <input type="text" name="product" placeholder="产品名">
      </div></div>

      <div class="fld" style="grid-template-columns:1fr"><div>
        <div class="lab">用到的食药物质 <span class="note">（从名单里挑，可加多个）</span></div>
        <div class="hint">输入名字后回车；挑不出来的说明不在 106 条名单内</div>
        <input type="search" id="catq" list="catlist" placeholder="例如：山药 / 枸杞子 / 橘皮">
        <datalist id="catlist"></datalist>
        <div class="chips" id="chips"></div>
      </div></div>

      <div class="fld" style="grid-template-columns:1fr"><div>
        <div class="lab">现代研究验证等级</div>
        <div class="hint">例如「团体标准 + 指南」「RCT」「个案」；没有就留空</div>
        <input type="text" name="evidence_level" placeholder="没有可留空">
      </div></div>

      <p style="margin-top:1rem"><button type="button" class="primary" data-go="2">下一步：声称自查 →</button></p>
    </section>

    <section class="step" data-step="2">
      <div class="card" style="margin-top:0">
        <b>第二步：对着包装/说明书找这些话</b>
        <p class="note" style="margin:.2rem 0 0">三项选择：<b>是</b>（找到了）、<b>否</b>（明确没有）、
          <b>未提供</b>（手上没实物 / 不确定）。<b>「未提供」不是不合格</b>，它让这一项变成「判不了」。</p>
      </div>
      <h3>九项声称</h3>
      @FIELDS@
      <h3>红线（一条不合格，整份不合格）</h3>
      @RED@
      <p style="margin-top:1rem">
        <button type="button" data-go="1">← 上一步</button>
        <button type="button" class="primary" data-go="3">下一步：人工判定 →</button>
      </p>
    </section>

    <section class="step" data-step="3">
      <div class="card" style="margin-top:0">
        <b>第三步：需要人看的 @N_MANUAL@ 项</b>
        <p class="note" style="margin:.2rem 0 0">色泽、气味、滋味、道地药材这类只有拿着实物才能判。
          没有实物就全部留「未提供」——结果会是「判不了」，这是诚实的结果，不是失败。</p>
      </div>
      @MANUAL@
      <p style="margin-top:1rem">
        <button type="button" data-go="2">← 上一步</button>
        <button type="button" class="primary" id="show2">看完整结果 →</button>
      </p>
    </section>
  </form>
</main>

<aside class="panel">
  <h3 style="margin-top:0">实时结论</h3>
  <div id="badge"><span class="verdict v-NONE">—</span></div>
  <p class="headline" id="hint" style="font-size:.92rem"></p>
  <p id="counts" class="note">还没开始填</p>
  <div class="bar"><i id="bP" style="width:0;background:var(--pass)"></i><i id="bF" style="width:0;background:var(--fail)"></i><i id="bI" style="width:0;background:var(--inc)"></i></div>
  <ul class="todo" id="todo"></ul>
  <p><button id="show" class="primary" disabled>查看完整结果</button></p>
  <p class="note" style="border-top:1px solid var(--line);padding-top:.6rem">
    <button type="button" id="ex">载入示例</button>
    <button type="button" id="save">下载档案</button>
    <button type="button" id="load">读取上次</button>
    <button type="button" id="reset">清空</button>
  </p>
  <p class="note" id="st"></p>
</aside>
</div>

<section id="result" hidden>
  <h2>评价结果</h2>
  <div id="rhero"></div>
  <div id="rprio"></div>
  <div class="fchips" id="fchips" hidden>
    <button class="fchip" data-f="ALL" aria-pressed="true">全部 26</button>
    <button class="fchip" data-f="FAIL" aria-pressed="false">❌ 必改</button>
    <button class="fchip" data-f="INCONCLUSIVE" aria-pressed="false">⚠ 判不了</button>
    <span class="note" style="align-self:center">红色行可点击，直接跳回对应项去改</span>
  </div>
  <div id="rtable"></div>
  <p><button type="button" id="copy" class="primary">复制 Markdown 报告</button>
     <span id="cpst" class="note"></span></p>
</section>

<script>
const EXAMPLE = @EXAMPLE@;
const f = document.getElementById('f');
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const TRI = {'': null, 'true': true, 'false': false};
const FIELDS = ['declares_ratio','declares_constitution','declares_caution','disclaimer_present',
                'declares_usage','declares_packaging','declares_production','declares_maker',
                'declares_recipe_source','efficacy_claim'];
let chips = [], lastName = '';

/* ── 步骤切换 ─────────────────────────────────────────────── */
function go(n) {
  document.querySelectorAll('section.step').forEach(s => s.classList.toggle('on', s.dataset.step === String(n)));
  document.querySelectorAll('.steps button[data-go]').forEach(b => {
    if (b.dataset.go === String(n)) b.setAttribute('aria-current','step'); else b.removeAttribute('aria-current');
  });
  window.scrollTo({top: 0, behavior: 'smooth'});
}
document.querySelectorAll('[data-go]').forEach(b => b.addEventListener('click', () => go(b.dataset.go)));

/* ── 食药物质挑选 ─────────────────────────────────────────── */
fetch('/api/catalog').then(r => r.json()).then(j => {
  $('catlist').innerHTML = j.items.map(i => `<option value="${esc(i.name)}">`).join('');
});
function renderChips() {
  $('chips').innerHTML = chips.map((c, i) =>
    `<span class="chip">${esc(c)}<button type="button" data-i="${i}" aria-label="移除">×</button></span>`).join('');
  $('chips').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    chips.splice(+b.dataset.i, 1); renderChips(); schedule();
  }));
}
$('catq').addEventListener('keydown', e => {
  if (e.key !== 'Enter') return;
  e.preventDefault();
  const v = $('catq').value.trim();
  if (v && !chips.includes(v)) { chips.push(v); renderChips(); }
  $('catq').value = ''; schedule();
});

/* ── 表单 → profile → 实时结论 ────────────────────────────── */
function profile() {
  const fd = new FormData(f), p = {manual: {}, food_medicine_items: chips.slice()};
  p.product = (fd.get('product') || '').trim();
  p.evidence_level = (fd.get('evidence_level') || '').trim();
  for (const k of FIELDS) { const v = fd.get(k); if (v !== null) p[k] = TRI[v]; }
  for (const [k, v] of fd.entries()) if (k.startsWith('m_') && v) p.manual[k.slice(2)] = v;
  return p;
}
function answered() {
  const fd = new FormData(f);
  let n = 0;
  for (const k of FIELDS) if (fd.get(k) !== null && fd.get(k) !== '') n++;
  for (const [k, v] of fd.entries()) if (k.startsWith('m_') && v) n++;
  return n;
}
let last = null, timer = null;
function schedule() { clearTimeout(timer); timer = setTimeout(run, 220); }
async function run() {
  const n = answered();
  $('done').textContent = n;
  if (n === 0) {                      /* 一项都没填：不要先给一个「判不了 24」吓人 */
    $('badge').innerHTML = '<span class="verdict v-NONE">—</span>';
    $('hint').textContent = '';
    $('counts').textContent = '还没开始填';
    $('todo').innerHTML = '';
    $('bP').style.width = $('bF').style.width = $('bI').style.width = '0';
    $('show').disabled = true;
    return;
  }
  const p = profile();
  $('st').textContent = '算着…';
  try {
    const r = await fetch('/api/rubric', {method:'POST', headers:{'Content-Type':'application/json'},
                                          body: JSON.stringify(p)});
    const j = await r.json();
    if (j.error) { $('st').textContent = '错误：' + j.error; return; }
    last = j; $('st').textContent = '';
    $('badge').innerHTML = `<span class="verdict v-${esc(j.verdict)}">${esc(j.verdict)}</span>`;
    $('counts').textContent = `合格 ${j.counts.PASS} · 不合格 ${j.counts.FAIL} · 判不了 ${j.counts.INCONCLUSIVE}`;
    $('hint').textContent = j.headline || '';
    const tot = Math.max(1, j.counts.PASS + j.counts.FAIL + j.counts.INCONCLUSIVE);
    $('bP').style.width = (j.counts.PASS / tot * 100) + '%';
    $('bF').style.width = (j.counts.FAIL / tot * 100) + '%';
    $('bI').style.width = (j.counts.INCONCLUSIVE / tot * 100) + '%';
    const fails = j.red_lines.filter(x => x.verdict === 'FAIL').length + j.rows.filter(x => x.verdict === 'FAIL').length;
    $('todo').innerHTML =
      (fails ? `<li><span class="prio p1">先修</span>${fails} 项不合格</li>` : '') +
      j.todo.slice(0, 4).map(t => `<li><span class="prio p2">补</span>${esc(t.id)} ${esc(t.name)}</li>`).join('') +
      (j.todo.length > 4 ? `<li class="note">…另 ${j.todo.length - 4} 项待补</li>` : '');
    $('show').disabled = false;
  } catch (e) { $('st').textContent = '失败: ' + e; }
}
f.addEventListener('input', schedule); f.addEventListener('change', schedule);

/* ── 完整结果 ─────────────────────────────────────────────── */
function group(xs) {
  const g = {};
  xs.forEach(x => { (g[x.group] = g[x.group] || []).push(x); });
  return g;
}
function renderResult() {
  if (!last) return;
  const j = last;
  $('result').hidden = false;
  const tot = Math.max(1, j.counts.PASS + j.counts.FAIL + j.counts.INCONCLUSIVE);
  $('rhero').innerHTML =
    `<div class="vbanner ${esc(j.verdict)}">
       <span class="big">${esc(j.verdict)}</span>
       <span class="sub" style="margin-left:.8rem">${j.counts.PASS} 合格 · ${j.counts.FAIL} 不合格 · ${j.counts.INCONCLUSIVE} 判不了
       ${j.product ? ' · ' + esc(j.product) : ''}</span>
       <div class="countsbar"><i style="width:${j.counts.PASS / tot * 100}%"></i></div>
       <p class="sub" style="margin:.5rem 0 0">${esc(j.headline || '')}</p>
       <p class="sub" style="margin:.3rem 0 0">${esc(j.standard)}《${esc(j.title)}》</p>
     </div>`;

  const fails = [...j.red_lines, ...j.rows].filter(x => x.verdict === 'FAIL');
  const prio = [];
  fails.forEach(x => prio.push(`<li><span class="prio p1">必改</span><b>${esc(x.name)}</b> — ${esc(x.reason)}</li>`));
  j.todo.slice(0, 6).forEach(x => prio.push(`<li><span class="prio p2">补信息</span><b>${esc(x.name)}</b> — ${esc(x.reason)}</li>`));
  $('rprio').innerHTML = prio.length
    ? `<h3>先处理这些（${prio.length} 项）</h3><ul class="todo">${prio.join('')}</ul>`
    : `<p class="note">没有需要优先处理的项。</p>`;

  const all = [{group:'红线', items: j.red_lines}];
  Object.entries(group(j.rows)).forEach(([g, items]) => all.push({group:g, items}));
  $('rtable').innerHTML = all.map(sec => `
    <h3>${esc(sec.group)}</h3>
    <table><tr><th style="width:6rem">判定</th><th>指标</th><th style="width:5rem">方式</th><th>理由</th></tr>
    ${sec.items.map(x => `<tr class="row-${esc(x.verdict)}" data-v="${esc(x.verdict)}" data-mode="${esc(x.mode)}" data-id="${esc(x.id)}">
      <td class="v-${esc(x.verdict)}">${esc(x.verdict)}</td>
      <td>${esc(x.name)}</td><td>${esc(x.mode)}</td><td>${esc(x.reason)}</td></tr>`).join('')}
    </table>`).join('');

  /* 过滤器（promptfoo 式）：先看要改的（fails 已在上面声明，这里只数数） */
  const fc = $('fchips');
  fc.hidden = false;
  const nInc = [...j.red_lines, ...j.rows].filter(x => x.verdict === 'INCONCLUSIVE').length;
  fc.querySelector('[data-f="ALL"]').textContent = `全部 ${j.counts.PASS + j.counts.FAIL + j.counts.INCONCLUSIVE}`;
  fc.querySelector('[data-f="FAIL"]').textContent = `❌ 必改 ${fails.length}`;
  fc.querySelector('[data-f="INCONCLUSIVE"]').textContent = `⚠ 判不了 ${nInc}`;
  fc.querySelectorAll('.fchip').forEach(b => b.addEventListener('click', () => {
    fc.querySelectorAll('.fchip').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    const f = b.dataset.f;
    document.querySelectorAll('#rtable tr[data-v]').forEach(tr =>
      tr.style.display = (f === 'ALL' || tr.dataset.v === f) ? '' : 'none');
  }));

  /* 复评闭环：点红色行 → 跳回对应步骤并闪烁提示。
     红线（id X1/X2）对应「宣称疗效」，在第二步；其余 auto→第二步，manual→第三步 */
  document.querySelectorAll('#rtable tr.row-FAIL').forEach(tr =>
    tr.addEventListener('click', () => {
      const rid = tr.dataset.id || '';
      const step = (tr.dataset.mode === 'auto' || rid.startsWith('X')) ? '2' : '3';
      go(step);
      const sec = document.querySelector(`section.step[data-step="${step}"]`);
      if (sec) { sec.classList.remove('flash'); void sec.offsetWidth; sec.classList.add('flash'); }
    }));

  saveHistory(j);
  renderHistory();
  $('result').scrollIntoView({behavior: 'smooth'});
}
$('show').addEventListener('click', renderResult);
$('show2').addEventListener('click', async () => { await run(); renderResult(); });

/* ── 历史记录（Open Food Facts 式）：最近 10 个，存在本机浏览器 ── */
function saveHistory(j) {
  const p = profile();
  if (!answered()) return;
  try {
    const h = JSON.parse(localStorage.getItem('tcm-history') || '[]');
    const entry = {product: p.product || '（未命名）', verdict: j.verdict,
                   time: new Date().toLocaleString('zh-CN', {month:'numeric', day:'numeric', hour:'2-digit', minute:'2-digit'}),
                   profile: p};
    const rest = h.filter(x => x.product !== entry.product);
    localStorage.setItem('tcm-history', JSON.stringify([entry, ...rest].slice(0, 10)));
  } catch (e) {}
}
function renderHistory() {
  let h = [];
  try { h = JSON.parse(localStorage.getItem('tcm-history') || '[]'); } catch (e) {}
  $('histbox').hidden = !h.length;
  $('hist').innerHTML = h.map((x, i) =>
    `<button type="button" data-i="${i}"><span class="hv ${esc(x.verdict)}">${esc(x.verdict === 'PASS' ? '✓' : x.verdict === 'FAIL' ? '✗' : '⚠')}</span>${esc(x.product)}<span class="note"> · ${esc(x.time)}</span></button>`).join('');
  $('hist').querySelectorAll('button').forEach(b => b.addEventListener('click', () => {
    applyProfile(h[+b.dataset.i].profile);
    $('st').textContent = '已载入「' + h[+b.dataset.i].product + '」，可改完重评';
  }));
}
renderHistory();

/* ── 从说明书导入 ─────────────────────────────────────────── */
const LABEL = {declares_ratio:'比例/用量', declares_constitution:'适宜人群', declares_caution:'注意事项',
  disclaimer_present:'不能代替药物', declares_usage:'食用方法', declares_packaging:'包装信息',
  declares_production:'生产信息', declares_maker:'制作师', declares_recipe_source:'配方来源',
  efficacy_claim:'疗效宣称', evidence_level:'证据等级'};

function b64(file) {
  return new Promise((res, rej) => {
    const r = new FileReader();
    r.onload = () => res(String(r.result).split(',')[1] || '');
    r.onerror = rej; r.readAsDataURL(file);
  });
}
async function parseSource() {
  const fEl = $('file'), txt = $('src').value.trim();
  if (fEl.files && fEl.files[0]) return handleFile(fEl.files[0]);
  if (!txt) { $('ist').textContent = '先粘贴文字、贴一张图，或选一个文件'; return; }
  $('ist').textContent = '解析中…';
  let j;
  try {
    j = await (await fetch('/api/intake', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({text: txt})})).json();
  } catch (e) { $('ist').textContent = '失败: ' + e; return; }
  if (j.error) { $('ist').textContent = '解析失败：' + j.error; return; }
  applyExtracted(j);
}

/* 一张图/一份文档 → 对应接口。粘贴、拖拽、点选都汇到这里。 */
async function handleFile(fl) {
  if (!fl) return;
  const isImg = (fl.type || '').startsWith('image/');
  if (isImg) {
    const url = URL.createObjectURL(fl);
    $('pvi').src = url; $('pv').style.display = 'block';
  }
  $('ist').textContent = isImg ? '识图中…（看清说明书，稍等几秒）' : '解析文档中…';
  let j;
  try {
    if (isImg) {
      j = await (await fetch('/api/intake_image', {method:'POST',
            headers:{'Content-Type':'application/json'},
            body: JSON.stringify({name: fl.name || 'paste.png', mime: fl.type || 'image/png',
                                  b64: await b64(fl)})})).json();
    } else {
      j = await (await fetch('/api/intake_file', {method:'POST',
            headers:{'Content-Type':'application/json'},
            body: JSON.stringify({name: fl.name, b64: await b64(fl)})})).json();
    }
  } catch (e) { $('ist').textContent = '失败: ' + e; return; }
  if (j.error) { $('ist').textContent = '解析失败：' + j.error; return; }
  applyExtracted(j);
}

/* ① 直接粘贴截图（Ctrl+V）——她说的「直接贴图」 */
document.addEventListener('paste', e => {
  const items = (e.clipboardData && e.clipboardData.items) || [];
  for (const it of items) {
    if (it.kind === 'file' && (it.type || '').startsWith('image/')) {
      e.preventDefault();
      handleFile(it.getAsFile());
      return;
    }
  }
});

/* ② 把图片/文档拖进卡片 */
const drop = $('drop');
['dragenter', 'dragover'].forEach(ev => drop.addEventListener(ev, e => {
  e.preventDefault(); drop.style.borderColor = 'var(--brand)';
}));
['dragleave', 'drop'].forEach(ev => drop.addEventListener(ev, e => {
  e.preventDefault(); drop.style.borderColor = '';
}));
drop.addEventListener('drop', e => {
  const fl = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
  if (fl) handleFile(fl);
});
function applyExtracted(j) {
  const p = j.profile || {};
  $('file').value = '';              /* 允许重选同一张图 */
  f.reset(); chips = []; renderChips();
  if (p.product) f.product.value = p.product;
  if (p.evidence_level) f.evidence_level.value = p.evidence_level;
  (p.food_medicine_items || []).forEach(x => { if (!chips.includes(x)) chips.push(x); });
  renderChips();
  for (const k of FIELDS) {
    if (p[k] === true) { const el = f.querySelector(`input[name="${k}"][value="true"]`); if (el) el.checked = true; }
  }
  const found = Object.keys(p).filter(k => k !== 'manual' && k !== 'product' && k !== 'food_medicine_items');
  $('ist').textContent = `解析完成：识别 ${found.length} 项、食材 ${(p.food_medicine_items||[]).length} 味`;
  const rows = Object.entries(j.evidence || {}).map(([k, hs]) =>
    `<li><b>${esc(LABEL[k] || k)}</b> — ${esc(hs[0].why || '命中')}
      <span class="note">依据：「${esc(hs[0].sentence || hs[0].match)}」</span></li>`).join('');
  const miss = (j.missing || []).filter(k => k !== 'evidence_level')
    .map(k => `<span class="chip">${esc(LABEL[k] || k)}</span>`).join('');
  $('iev').innerHTML = `<div class="card" style="margin:.6rem 0 0">
    <b>解析依据</b><ul class="todo" style="margin:.3rem 0">${rows || '<li class="note">没有识别到可判定的项</li>'}</ul>
    ${miss ? `<p class="note" style="margin:.2rem 0 0">说明书里没找到（留「未提供」）：${miss}</p>` : ''}
    ${(j.notes || []).map(n => `<p class="note" style="margin:.2rem 0 0">· ${esc(n)}</p>`).join('')}
  </div>`;
  schedule();
}
$('parse').addEventListener('click', parseSource);

/* ── 示例 / 存档 ──────────────────────────────────────────── */
/* 历史档案里的 manual 值可能是 pass/fail（示例与导出档案的写法），
   分段控件的值是 true/false——这里统一映射，否则载入后 13 项人工全丢 */
const MMAP = {pass:'true', ok:'true', yes:'true', true:'true',
              fail:'false', no:'false', false:'false'};
function applyProfile(p) {
  f.reset(); chips = (p.food_medicine_items || []).slice(); renderChips();
  f.product.value = p.product || ''; f.evidence_level.value = p.evidence_level || '';
  for (const k of FIELDS) {
    const v = p[k];
    const target = (v === undefined || v === null) ? '' : String(v);
    const el = f.querySelector(`input[name="${k}"][value="${target === '' ? '' : target}"]`);
    if (el) el.checked = true;
  }
  for (const [k, v] of Object.entries(p.manual || {})) {
    const mv = MMAP[String(v).toLowerCase()];
    const el = mv && f.querySelector(`input[name="m_${k}"][value="${mv}"]`);
    if (el) el.checked = true;
  }
  schedule();
}
$('ex').addEventListener('click', () => applyProfile(EXAMPLE));
$('save').addEventListener('click', () => {
  const blob = new Blob([JSON.stringify(profile(), null, 1)], {type: 'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = (profile().product || 'profile').replace(/[\\/:*?"<>|]/g, '_') + '.json';
  a.click(); URL.revokeObjectURL(a.href);
});
$('load').addEventListener('click', () => {
  const s = localStorage.getItem('tcm-profile');
  if (!s) { $('st').textContent = '本机没有存过的档案'; return; }
  applyProfile(JSON.parse(s)); $('st').textContent = '已读取上次的档案';
});
$('reset').addEventListener('click', () => { f.reset(); chips = []; renderChips(); schedule(); $('result').hidden = true; });
f.addEventListener('change', () => { if (answered()) localStorage.setItem('tcm-profile', JSON.stringify(profile())); });
$('copy').addEventListener('click', async () => {
  try { await navigator.clipboard.writeText(last.markdown); $('cpst').textContent = '已复制'; }
  catch (e) { $('cpst').textContent = '复制失败，请手动选中下方文本'; $('cpst').textContent += '\\n' + last.markdown; }
});
go(1); schedule();
</script>
</body></html>
"""




# --------------------------------------------------------------------------- #
# server
# --------------------------------------------------------------------------- #

class _Handler(BaseHTTPRequestHandler):
    server_version = f"tcm-eval-web/{__version__}"

    def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8") -> None:
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 (http.server API)
        path = urlsplit(self.path).path
        if path in ("/", "/index.html"):
            self._send(200, _index_html())
        elif path == "/rubric":
            self._send(200, _rubric_html())
        elif path == "/model":
            self._send(200, _model_html())
        elif path.startswith("/report/"):
            name = unquote(path[len("/report/"):])
            page = _report_html(name)
            self._send(200, page) if page is not None else self._send(404, "not in results/")
        elif path == "/api/state":
            self._send(200, json.dumps({"verdict": _verdict(), "reports": _md_files()},
                                       ensure_ascii=False), "application/json; charset=utf-8")
        elif path == "/api/catalog":
            cat = rubric.load_catalog() or {}
            items = [{"name": it.get("name", ""), "aliases": it.get("aliases") or []}
                     for it in cat.get("items", []) if it.get("name")]
            self._send(200, json.dumps({"items": items}, ensure_ascii=False),
                       "application/json; charset=utf-8")
        elif path == "/favicon.ico":
            self.send_response(204); self.end_headers()
        else:
            self._send(404, "not found")

    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path
        if path == "/api/demo":
            res = run_demo()
            self._send(200, json.dumps(res, ensure_ascii=False),
                       "application/json; charset=utf-8")
        elif path == "/api/rubric":            # 只在内存里算：不读用户文件、不写 results/、不上传。
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 64_000:
                return self._send(400, '{"error":"body must be 1..64000 bytes"}',
                                  "application/json; charset=utf-8")
            try:
                profile = json.loads(self.rfile.read(n).decode("utf-8"))
                if not isinstance(profile, dict):
                    raise ValueError("profile must be a JSON object")
                res = rubric.evaluate(profile)
                res["headline"] = rubric.headline(res)          # 一句话大白话结论
                res["markdown"] = rubric.render_markdown(res)   # 「复制报告」按钮用
            except Exception as exc:                     # noqa: BLE001
                return self._send(400, json.dumps({"error": f"{type(exc).__name__}: {exc}"},
                                                  ensure_ascii=False),
                                  "application/json; charset=utf-8")
            self._send(200, json.dumps(res, ensure_ascii=False),
                       "application/json; charset=utf-8")
        elif path == "/api/intake":                # 粘贴的说明书文字（离线、零成本）
            try:
                body = self._read_json(200_000)
                res = intake.extract(str(body.get("text") or ""))
            except Exception as exc:                     # noqa: BLE001
                return self._err(400, exc)
            self._send(200, json.dumps(res, ensure_ascii=False),
                       "application/json; charset=utf-8")
        elif path == "/api/intake_file":           # .txt/.md/.docx/.pdf（离线解析）
            try:
                body = self._read_json(8_000_000)
                raw = base64.b64decode(body.get("b64") or "")
                text = intake.text_from_document(raw, str(body.get("name") or ""))
                res = intake.extract(text)
                res["source"] = {"name": body.get("name"), "chars": len(text)}
            except Exception as exc:                     # noqa: BLE001
                return self._err(400, exc)
            self._send(200, json.dumps(res, ensure_ascii=False),
                       "application/json; charset=utf-8")
        elif path == "/api/intake_image":          # 拍照：GLM 视觉只做抄录，解析仍走规则
            try:
                body = self._read_json(8_000_000)
                text = ocr_image(str(body.get("b64") or ""), str(body.get("mime") or "image/jpeg"))
                if not text.strip():
                    raise RuntimeError("图片里没读到文字——换一张更清晰、正对说明书的照片")
                res = intake.extract(text)
                res["source"] = {"name": body.get("name"), "chars": len(text), "ocr": True}
                res["ocr_text"] = text[:4000]
            except RuntimeError as exc:
                return self._err(502, exc)
            except Exception as exc:                     # noqa: BLE001
                return self._err(400, exc)
            self._send(200, json.dumps(res, ensure_ascii=False),
                       "application/json; charset=utf-8")
        else:
            self._send(404, "not found")

    def _read_json(self, cap: int) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > cap:
            raise ValueError(f"请求体必须在 1..{cap} 字节之间")
        data = json.loads(self.rfile.read(n).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("请求体必须是 JSON 对象")
        return data

    def _err(self, code: int, exc: Exception) -> None:
        self._send(code, json.dumps({"error": f"{type(exc).__name__}: {exc}"},
                                    ensure_ascii=False),
                   "application/json; charset=utf-8")

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stderr.write(f"[web] {self.address_string()} {fmt % args}\n")


def serve(host: str = "127.0.0.1", port: int = DEFAULT_PORT,
          open_browser: bool = True) -> int:
    """Run the viewer until interrupted. Returns 0 on a clean shutdown."""
    httpd = ThreadingHTTPServer((host, port), _Handler)
    url = f"http://{host}:{port}/"
    print(f"tcm-eval web viewer → {url}  (Ctrl+C 停止 · 只读，不改任何判定)", flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye", flush=True)
    finally:
        httpd.server_close()
    return 0
