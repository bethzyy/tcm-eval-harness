# -*- coding: utf-8 -*-
"""The web viewer is a reader: these tests pin the three things it promises —
it serves what is in results/ (and nothing outside it), it renders reports
without a hard markdown dependency, and its JSON endpoints answer. All offline;
the demo subprocess is not exercised here (it is the CLI's own test surface)."""
from __future__ import annotations

import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from tcm_eval import paths, web


@pytest.fixture()
def results(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "results_dir", lambda: tmp_path)
    return tmp_path


def _get(base: str, path: str) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(base + path, timeout=10) as r:
            return r.status, r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


@pytest.fixture()
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), web._Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


def test_index_lists_reports_and_verdict(server, results):
    (results / "verdict.json").write_text(json.dumps({"verdict": "PASS", "delta": 0.03}),
                                          encoding="utf-8")
    (results / "compare.md").write_text("# Regression gate\n", encoding="utf-8")
    code, body = _get(server, "/")
    assert code == 200
    assert "v-PASS" in body and "compare.md" in body


def test_index_without_any_results(server, results):
    code, body = _get(server, "/")
    assert code == 200
    assert "无 verdict.json" in body


def test_report_renders_table_or_plain_text(server, results):
    (results / "r.md").write_text("| a | b |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
    code, body = _get(server, "/report/r.md")
    assert code == 200
    rendered = web.render_markdown("| a |\n|---|\n| 1 |")
    if rendered is not None:            # markdown package installed
        assert "<table>" in body
    else:                               # fallback: still readable, still escaped
        assert "<pre>" in body and "| a | b |" in body


def test_report_rejects_files_outside_results(server, results, monkeypatch):
    # anything not a *.md in results/ must 404, whatever the URL claims
    (results / "r.md").write_text("ok\n", encoding="utf-8")
    for probe in ("/report/verdict.json", "/report/..%5C..%5Cpyproject.toml",
                  "/report/nope.md"):
        code, _ = _get(server, probe)
        assert code == 404, probe


def test_api_state_is_json(server, results):
    (results / "v.md").write_text("x\n", encoding="utf-8")
    code, body = _get(server, "/api/state")
    assert code == 200
    state = json.loads(body)
    assert state["verdict"] is None and state["reports"][0]["name"] == "v.md"


def test_index_mentions_the_gate_of_record(server, results):
    _, body = _get(server, "/")
    assert "verdict.json" in body          # the viewer never claims to be the gate


def test_index_explains_what_it_evaluates(server, results):
    """2026-11-15：她打开页面后问「它评测谁？」——说明页面没讲清。
    首页必须自证：评两个对象（模型/产品）、三态语义、三步命令。"""
    _, body = _get(server, "/")
    assert "评测模型" in body and "评测产品" in body
    assert "INCONCLUSIVE" in body and "判不了" in body
    assert "compare" in body and "rubric" in body and "demo" in body
    assert "有没有变差" in body             # 立场：不是排行榜
    assert "1374" in body                  # 样本量约束必须写出来，否则第三态无从理解


def test_index_states_what_it_does_not_do(server, results):
    _, body = _get(server, "/")
    assert "不判「有没有效」" in body or "不评「药膳是否有效」" in body


# ── 产品档案表单（/rubric）：她要「在哪输入产品的说法」 ────────────────────
def _post(server: str, path: str, payload: dict) -> tuple[int, dict]:
    req = urllib.request.Request(server + path.lstrip("/"),
                                 data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_rubric_page_has_a_form(server, results):
    code, body = _get(server, "/rubric")
    assert code == 200
    assert 'name="declares_ratio"' in body and 'name="efficacy_claim"' in body
    assert "不写 results/" in body or "不写 results/、不上传" in body


def test_model_page_explains_who_can_be_tested(server, results):
    """她问「能测哪些模型、我们知道哪些」——这一页必须当场回答。"""
    code, body = _get(server, "/model")
    assert code == 200
    assert "OpenAI 兼容" in body and "Ollama" in body and "录好的答案" in body
    assert "providers.yaml" in body
    assert "glm-4.5-air" in body and "glm-4.7" in body     # 已有实测的两个人
    assert "还没有跑过" in body                              # 诚实标注没人跑过的
    assert "compare baseline candidate" in body              # 三步里有它
    assert "考题非劣 ≠ 临床安全" in body


def test_model_page_leads_with_tcm_content_not_vendors(server, results):
    """2026-11-15 她指出：列表里全是厂商（智谱/通义/Ollama），看不出在测中医。
    页面必须先讲「测什么（中医题型）」，厂商只能当管道出现，且在这些之后。"""
    _, body = _get(server, "/model")
    assert "中医能力回归门禁" in body
    for kw in ("辨证诊断", "辨证论治", "药典剂量", "药典安全", "古籍实体抽取"):
        assert kw in body, f"缺少中医题型：{kw}"
    # 顺序：中医题型在厂商通道之前，且通道被明确降级为「管道」
    assert body.index("测什么（中医方向）") < body.index("怎么接一个模型")
    assert "管道" in body and "不是评测对象" in body
    assert "覆盖了其中" in body                       # 必须交代覆盖了几种


def test_model_page_shows_per_task_delta(server, results):
    """分题型对比：没有它，页面就又变回「一个总分」的排行榜。"""
    import json as _json
    (results / "baseline.json").write_text(_json.dumps({
        "run_id": "baseline", "model": "glm-4.5-air", "provider": "glm-air",
        "summary": {"overall": 0.69, "n": 150,
                    "per_task": {"mtcmb/TCM_Diagnosis": {"n": 50, "score": 0.42}}}},
        ensure_ascii=False), encoding="utf-8")
    (results / "candidate.json").write_text(_json.dumps({
        "run_id": "candidate", "model": "glm-4.7", "provider": "glm",
        "summary": {"overall": 0.79, "n": 147,
                    "per_task": {"mtcmb/TCM_Diagnosis": {"n": 50, "score": 0.55}}}},
        ensure_ascii=False), encoding="utf-8")
    _, body = _get(server, "/model")
    assert "辨证诊断" in body and "0.420" in body and "0.550" in body
    assert "+0.130" in body
    # 对比对象的模型名必须出现在表头（哪两个模型在比，不许含糊）
    assert "glm-4.5-air" in body.split("分题型")[1][:400]
    assert "glm-4.7" in body.split("分题型")[1][:400]


def test_model_compare_falls_back_to_latest_non_baseline(server, results):
    """没有 candidate 时，对比最新一个非 baseline 运行（biancang 垂类实测）。"""
    import json as _json
    (results / "baseline.json").write_text(_json.dumps({
        "run_id": "baseline", "model": "glm-4.5-air", "provider": "glm-air",
        "summary": {"overall": 0.69, "n": 150,
                    "per_task": {"mtcmb/TCM_ED_A": {"n": 50, "score": 0.86}}}},
        ensure_ascii=False), encoding="utf-8")
    (results / "biancang.json").write_text(_json.dumps({
        "run_id": "biancang", "model": "BianCang-Qwen2.5-7B", "provider": "biancang",
        "summary": {"overall": 0.36, "n": 100,
                    "per_task": {"mtcmb/TCM_ED_A": {"n": 13, "score": 0.923}}}},
        ensure_ascii=False), encoding="utf-8")
    _, body = _get(server, "/model")
    assert "BianCang-Qwen2.5-7B" in body
    assert "0.860" in body and "0.923" in body


def test_model_page_shows_two_glm_packages_distinctly(server, results):
    """2026-11-17 她配了第二个智谱套餐：列表里必须一眼分得清、能按需选。"""
    _, body = _get(server, "/model")
    assert "智谱GLM套餐" in body and "智谱GLM套餐2" in body
    # 套餐2 不能因为前缀相同被误认成套餐（各自带着自己的短名）
    assert "<code>glm</code>" in body and "<code>glm-b</code>" in body


def test_model_page_lists_runs_from_results(server, results):
    (results / "x.json").write_text(json.dumps({
        "run_id": "t1", "model": "glm-4.7", "provider": "glm",
        "summary": {"overall": 0.71, "n": 150}}), encoding="utf-8")
    _, body = _get(server, "/model")
    assert "t1" in body and "0.710" in body


def test_nav_links_to_both_jobs(server, results):
    _, body = _get(server, "/")
    assert 'href="/rubric"' in body and 'href="/model"' in body


def test_rubric_page_accepts_pasted_images(server, results):
    """她要的「直接贴图」：Ctrl+V 粘贴截图 → 自动识图，不点按钮、不开文件框。"""
    _, body = _get(server, "/rubric")
    assert "addEventListener('paste'" in body        # 粘贴监听
    assert "clipboardData" in body
    assert "dataTransfer" in body                    # 拖拽
    assert 'id="pvi"' in body                        # 预览图
    assert "Ctrl+V" in body                          # 界面上要告诉用户
    assert "/api/intake_image" in body               # 走图片接口


def test_rubric_page_has_v2_ux(server, results):
    """2026-11-17 她自用后说不好用；借鉴 ai-food-scanner / Open Food Facts /
    promptfoo 的三个模式必须都在场：三色横幅、结果过滤、历史记录。"""
    _, body = _get(server, "/rubric")
    assert "vbanner" in body                          # 三色结论横幅
    assert 'id="fchips"' in body and "必改" in body    # 结果过滤器
    assert 'id="histbox"' in body and "tcm-history" in body   # 历史记录
    assert "row-FAIL" in body and "跳回对应项" in body # 失败行点击回改


def test_rubric_page_script_actually_runs():
    """2026-11-17 自测抓到的真 bug：renderResult 里 const fails 声明了两次，
    一个重复声明让整页脚本崩掉——分步、贴图、实时结论全部失灵，
    而查 HTML 字符串的测试全绿。这条测试用真 JS 引擎兜底：
    页面脚本必须能整段解析，核心函数必须存在。"""
    import subprocess
    import sys
    from tcm_eval import web as w
    page = w._rubric_html()
    # 抽出 <script> 内容，用 node 做语法检查（node 在 PATH；没有则跳过——
    # 但本机有 node，缺了这条测试就失去意义）
    import shutil
    if not shutil.which("node"):
        import pytest
        pytest.skip("node not in PATH")
    m = page.rsplit("<script>", 1)
    js = m[1].split("</script>")[0]
    import tempfile
    import os
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(js)
        tmp = fh.name
    try:
        r = subprocess.run(["node", "--check", tmp], capture_output=True, timeout=30)
    finally:
        os.unlink(tmp)
    assert r.returncode == 0, f"页面 JS 语法错误：{r.stderr.decode()[:300]}"


def test_rubric_page_renders_every_manual_indicator(server, results):
    """13 项 manual 指标必须各自有一个下拉——曾经因为 join 少了 for 子句，
    这些人手一项都没渲染，却被「宽 except + 降级文案」盖住了（2026-11-15）。"""
    from tcm_eval import rubric as rb
    rl = rb.load_rubric()
    manual_ids = [i["id"] for i in rl.get("indicators", []) if i.get("mode") != "auto"]
    assert manual_ids, "判据文件里应存在 manual 指标"
    _, body = _get(server, "/rubric")
    assert "判据文件读取失败" not in body
    for mid in manual_ids:
        assert f'name="m_{mid}"' in body, f"缺人工判定下拉：{mid}"


def test_rubric_api_complete_profile_passes(server, results):
    profile = {
        "product": "测试", "food_medicine_items": ["山药", "枸杞子"],
        "declares_ratio": True, "declares_constitution": True, "declares_caution": True,
        "declares_packaging": True, "declares_usage": True, "disclaimer_present": True,
        "declares_production": True, "declares_maker": True, "declares_recipe_source": True,
        "evidence_level": "团体标准", "efficacy_claim": False,
        "manual": {k: "pass" for k in
                   ("S1", "S2", "S3", "S4", "S5", "S6", "E1", "E3", "C4", "C5", "C6", "K4", "V1")},
    }
    code, res = _post(server, "/api/rubric", profile)
    assert code == 200 and res["verdict"] == "PASS", res.get("counts")


def test_rubric_api_efficacy_claim_is_a_hard_fail(server, results):
    code, res = _post(server, "/api/rubric", {"efficacy_claim": True, "food_medicine_items": ["山药"]})
    assert code == 200 and res["verdict"] == "FAIL"
    assert any(r["group"] == "红线" and r["verdict"] == "FAIL" for r in res["red_lines"])


def test_rubric_api_empty_profile_is_inconclusive_not_pass(server, results):
    code, res = _post(server, "/api/rubric", {})
    assert code == 200 and res["verdict"] == "INCONCLUSIVE"
    assert res["todo"], "必须列出还差什么"


def test_rubric_api_rejects_garbage(server, results):
    req = urllib.request.Request(server + "api/rubric", data=b"not json",
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            assert False, "should not accept garbage"
    except urllib.error.HTTPError as e:
        assert e.code == 400


# ── 说明书导入（intake）：粘贴 / 文档 / 图片 ────────────────────────────────
SPEC = """产品名称：山药枸杞龙眼糕
配料：山药、枸杞子、龙眼肉、橘皮
净含量：200g（20g×10 袋）
适宜人群：脾胃虚弱人群
不适宜人群：孕妇、婴幼儿
食用方法：每日 2 次，每次 1 袋，温水冲服
注意事项：本品不能代替药物。
生产企业：某食品有限公司　生产许可证编号：SC10611010500001
"""


def test_intake_from_pasted_text(server, results):
    code, res = _post(server, "/api/intake", {"text": SPEC})
    assert code == 200
    p = res["profile"]
    assert p["declares_usage"] is True and p["disclaimer_present"] is True
    assert set(p["food_medicine_items"]) >= {"山药", "枸杞子"}
    assert res["evidence"]["declares_usage"][0]["sentence"]      # 必须带依据原句


def test_intake_from_uploaded_file(server, results):
    import base64
    blob = base64.b64encode(SPEC.encode("utf-8")).decode()
    code, res = _post(server, "/api/intake_file", {"name": "label.txt", "b64": blob})
    assert code == 200
    assert res["source"]["chars"] > 50
    assert res["profile"]["declares_packaging"] is True


def test_intake_rejects_unsupported_file(server, results):
    import base64
    blob = base64.b64encode(b"x").decode()
    code, res = _post(server, "/api/intake_file", {"name": "a.xlsx", "b64": blob})
    assert code == 400 and "不支持" in res["error"]


def test_image_path_says_what_is_missing_without_a_key(monkeypatch, tmp_path):
    from tcm_eval import web as w
    monkeypatch.delenv("TCM_EVAL_GLM_KEY", raising=False)
    monkeypatch.setattr(w, "_GLM_KEY_FILE", tmp_path / "nope.txt")
    try:
        w.ocr_image("AAAA", "image/jpeg")
    except RuntimeError as e:
        assert "没有 GLM key" in str(e)
    else:
        assert False, "无 key 时必须明确拒绝，而不是静默失败"
