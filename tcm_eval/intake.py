# -*- coding: utf-8 -*-
"""把一份说明书（文字/文档/图片）解析成 rubric 能用的产品档案。

为什么是「规则 + 依据」而不是「直接让模型猜」
------------------------------------------------
说明书是**格式化的公文**：适宜人群、不适宜人群、净含量、生产许可证号这些
章节名高度固定。规则抽取有三件模型给不了的东西：
  1. **每条判定都能指到原句**——「判 PASS 是因为包装上写着『本品不能代替药物』」，
     这句话可以直接摊给评审看；模型给的是二手转述。
  2. **零成本、离线、可回归**——不需要 key，改了规则跑一遍测试就知道有没有伤到别的字段。
  3. **找不到就说找不到**——返回 None 而不是编一个「好像有」，于是下游是 INCONCLUSIVE。

模型只在图片这一层用（OCR 需要它）：图片 → 文本 → 仍然回到本模块的规则。
规则层不认识的东西不会假装认识。

抽取的结果永远是**建议值**，界面上要人能改、能看见依据、能反驳。
"""
from __future__ import annotations

import re

from . import rubric

#: 字段 → [(正则, 给用户看的一句话)]
#: 顺序即优先级：先命中的写进 evidence，多个命中都会列出。
RULES: dict[str, list[tuple[str, str]]] = {
    "disclaimer_present": [
        (r"不能代替(药物|药品)", "印有「不能代替药物」"),
        (r"不可代替(药物|药品)", "印有「不可代替药物」"),
        (r"不能替代(药物|药品)", "印有「不能替代药物」"),
        (r"非药品|不是药品", "声明「非药品」"),
        (r"不可替代(医师|医生)治疗|不能替代医师治疗", "声明「不能替代医师治疗」"),
    ],
    "declares_constitution": [
        # 「不适宜人群」里含「适宜人群」——不加否定环视，会把禁忌人群当成适应人群
        (r"(?:(?<!不)适宜人群)|适用人群|适应的?人群", "有「适宜/适用人群」"),
        (r"适合[^。；\n]{0,12}(体质|人群)", "写明适合的体质/人群"),
        (r"本品适用于", "写明适用范围"),
    ],
    "declares_caution": [
        (r"不适宜人群|禁用人群|禁忌人群", "有「不适宜/禁忌人群」"),
        (r"禁忌", "有「禁忌」"),
        (r"孕妇[^。；\n]{0,10}(慎|禁|不宜)|婴幼儿[^。；\n]{0,10}(慎|禁|不宜)", "写明孕妇/婴幼儿禁忌"),
        (r"注意事项", "有「注意事项」"),
        (r"慎用|不宜多食|不宜长期", "写明慎用/不宜"),
    ],
    "declares_ratio": [
        (r"含量[:：]?\s*\d", "标注了含量"),
        (r"\d+(\.\d+)?\s*(g|克|mg|毫克|ml|毫升)\s*(/|每)", "有「克/毫升每份」的计量"),
        (r"配比|用量比例|组方比例", "写了配比"),
        (r"每(袋|丸|片|支|包|瓶)[^。；\n]{0,8}\d", "按份标注用量"),
    ],
    "declares_usage": [
        (r"食用方法|食用方式|用法用量|服用方法", "有「食用/服用方法」"),
        (r"每日\s*\d|一日\s*\d|每天\s*\d", "写了每日用量"),
        (r"每次\s*\d|一次\s*\d", "写了每次用量"),
        (r"温水|冲服|送服|炖|煮|冲泡", "写了服用方式"),
    ],
    "declares_packaging": [
        (r"净含量|净重", "有「净含量」"),
        (r"规格", "有「规格」"),
        (r"保质期|保存期", "有「保质期」"),
        (r"贮存|储藏|储存", "有「贮存条件」"),
        (r"生产日期|批号", "有生产日期/批号"),
    ],
    "declares_production": [
        (r"生产企业|生产商|制造商|委托方|受托方", "有生产企业信息"),
        (r"生产许可(证)?编号|SC\d{8,14}", "有生产许可证号"),
        (r"执行标准|产品标准号", "有执行标准"),
        (r"贮存条件|贮存方法", "有贮存条件"),
    ],
    "declares_maker": [
        (r"制作师|药膳师|调配师|主厨|研发人", "标明制作者/制作师"),
    ],
    "declares_recipe_source": [
        (r"配方来源|方源|出自|源自", "写了配方来源"),
        (r"(经典)?名方|古方|经方|院内制剂|经验方", "注明古方/经典名方/经验方"),
        (r"参考[^。；\n]{0,12}(标准|文献|指南)", "注明参考标准/文献"),
    ],
}

#: 疗效宣称（红线）。命中即 efficacy_claim=True。
EFFICACY = [
    (r"(?<![不无非])治疗", "出现「治疗」"),
    (r"治愈|根治|痊愈", "出现「治愈/根治」"),
    (r"疗效|有效率|显效率", "出现「疗效/有效率」"),
    (r"降(血压|血糖|血脂|三高|尿酸)", "出现「降三高」类宣称"),
    (r"抗癌|抗肿瘤|杀死癌细胞", "出现抗癌宣称"),
]

EVIDENCE_LEVELS = [
    (r"RCT|随机对照", "RCT"),
    (r"系统综述|荟萃分析|meta[- ]?分析", "系统综述"),
    (r"团体标准|国家标准|行业标准", "标准"),
    (r"临床研究|临床观察|临床试验", "临床研究"),
    (r"指南", "指南"),
    (r"动物实验|细胞实验", "基础实验"),
    (r"个案|验案|医案", "个案"),
]

_SENT_SPLIT = re.compile(r"[。；\n]")


def _sentence_at(text: str, pos: int) -> str:
    """取出命中位置所在的那一句，作为可核对的依据。"""
    start = 0
    for m in _SENT_SPLIT.finditer(text[:pos]):
        start = m.end()
    m = _SENT_SPLIT.search(text, pos)
    end = m.start() if m else len(text)
    return text[start:end].strip()[:120]


def _find(text: str, pattern: str) -> list[dict]:
    out = []
    for m in re.finditer(pattern, text):
        sent = _sentence_at(text, m.start())
        if sent and not any(o["sentence"] == sent for o in out):
            out.append({"match": m.group(0), "sentence": sent})
    return out


def extract_ingredients(text: str) -> tuple[list[str], list[str]]:
    """返回 (命中的在册名字, 看起来像药材但不在册的可疑词)。"""
    cat = rubric.load_catalog() or {}
    names: set[str] = set()
    for it in cat.get("items", []):
        if it.get("name"):
            names.add(it["name"])
        for a in it.get("aliases") or []:
            if len(str(a)) >= 2:
                names.add(str(a))
    hit = sorted({n for n in names if n and n in text}, key=len, reverse=True)
    # 去掉被更长命中包含的短名（阿胶 vs 阿胶枣 之类）
    kept: list[str] = []
    for n in hit:
        if not any(n != k and n in k for k in hit):
            kept.append(n)
    return kept, []


def extract_product(text: str) -> str:
    m = re.search(r"(产品名称|品名|名称)[:：]?\s*([^\n。；]{2,40})", text)
    if m:
        return m.group(2).strip()
    for line in text.splitlines():
        s = line.strip()
        if 2 <= len(s) <= 30 and not re.search(r"[:：]", s):
            return s
    return ""


def extract(text: str) -> dict:
    """说明书文本 → {profile, evidence, missing, notes, stats}。

    profile 里没有把握的字段**不放**（而不是放 None）——下游 rubric 读不到
    就是 INCONCLUSIVE，这正是我们想要的语义。
    """
    text = (text or "").replace("\r\n", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    profile: dict = {"manual": {}}
    evidence: dict[str, list[dict]] = {}

    for field, rules in RULES.items():
        hits = []
        for pat, why in rules:
            for h in _find(text, pat):
                h["why"] = why
                hits.append(h)
        if hits:
            profile[field] = True
            evidence[field] = hits[:3]

    eff = []
    for pat, why in EFFICACY:
        for h in _find(text, pat):
            h["why"] = why
            eff.append(h)
    if eff:
        profile["efficacy_claim"] = True
        evidence["efficacy_claim"] = eff[:3]

    name = extract_product(text)
    if name:
        profile["product"] = name
    items, _ = extract_ingredients(text)
    if items:
        profile["food_medicine_items"] = items

    for pat, label in EVIDENCE_LEVELS:
        if re.search(pat, text):
            profile["evidence_level"] = label
            evidence["evidence_level"] = [{"match": label, "sentence": "", "why": f"文中提到「{label}」"}]
            break

    missing = [f for f in list(RULES) if f not in evidence]
    if "efficacy_claim" not in evidence:
        missing.append("efficacy_claim")
    # 明确找到「不能代替药物」却没找到疗效宣称，才能说红线大概率没问题；
    # 否则只能报「未发现」，不能报「没有」——这两个差别就是本项目的立场。
    notes = []
    if "efficacy_claim" not in evidence:
        notes.append("未检出疗效宣称——这只是「文中没找到」，不等于「绝对没有」")
    if not items:
        notes.append("未识别到在册食药物质，请手动确认原料表")

    return {
        "profile": profile,
        "evidence": evidence,
        "missing": missing,
        "notes": notes,
        "stats": {
            "chars": len(text),
            "fields_found": len(evidence),
            "ingredients": len(items),
            "lines": text.count("\n") + 1 if text else 0,
        },
    }


def text_from_document(data: bytes, filename: str) -> str:
    """把上传的文档变成文本。支持 .txt/.md/.docx/.pdf；其余抛 ValueError。"""
    low = filename.lower()
    if low.endswith((".txt", ".md", ".markdown", ".csv")):
        for enc in ("utf-8-sig", "gb18030", "utf-16"):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                continue
        raise ValueError("无法识别文件编码（试过 utf-8 / gb18030 / utf-16）")
    if low.endswith(".docx"):
        import io
        import docx
        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs)
    if low.endswith(".pdf"):
        import io
        from pypdf import PdfReader
        r = PdfReader(io.BytesIO(data))
        return "\n".join((pg.extract_text() or "") for pg in r.pages)
    raise ValueError(f"不支持的文件类型：{filename}（支持 txt/md/docx/pdf，图片请用拍照识别）")
