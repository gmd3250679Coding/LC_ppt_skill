"""Standalone local reports. No JS, remote resources, or server."""
from base64 import b64encode
from html import escape
from io import BytesIO
import json
from statistics import fmean

LABELS = {"fidelity": "内容保真", "layout": "版式", "readability": "可读性", "brand": "品牌",
          "contrast": "文字对比", "harmony": "色彩和谐", "colorfulness": "色彩丰富度", "entropy": "视觉复杂度"}

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f2f5fa;color:#182b47;font:15px/1.6 system-ui,sans-serif;
font-variant-numeric:tabular-nums}main{max-width:1100px;margin:auto;padding:28px 18px}h1,h2,p{margin:0}
header,article{border-radius:16px;margin-bottom:20px;padding:24px}header{background:#103a91;color:white}
header p{color:#daebff}h1{font-size:26px}h2{font-size:19px}strong{font-size:32px}
article{background:white;border:1px solid #dfe6f0}section{display:grid;grid-template-columns:43% 1fr;gap:24px}
img{display:block;width:100%;border:1px solid #e0e7ef;border-radius:8px}aside{color:#075dcc;font-weight:650}
.warn{color:#a64b07}.bar{display:grid;grid-template-columns:7em auto 3em;gap:10px;align-items:center;margin:4px 0}
progress{accent-color:#2669cf;width:100%;height:13px}b{text-align:right}details{margin-top:10px;border-top:1px solid #e0e7ef}
summary{cursor:pointer;color:#184c9e;padding-top:10px}p,summary,h2{overflow-wrap:anywhere}
details p{color:#40536b;white-space:pre-wrap;margin-top:6px}small{color:#62748b}nav{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
a{color:white;text-decoration:none;background:#2556ad;padding:4px 10px;border-radius:6px}a:hover{background:#2469dd}
@media(max-width:720px){section{grid-template-columns:1fr;gap:12px}header,article{padding:16px}}
"""


def preview(path):
    from PIL import Image
    from visual_metrics import on_white
    buffer = BytesIO()
    with Image.open(path) as image:
        image.thumbnail((900, 540))
        on_white(image).save(buffer, "JPEG", quality=82)
    return b64encode(buffer.getvalue()).decode("ascii")


def bars(values):
    return "".join(f'<div class="bar">{LABELS[k]}<progress max="100" value="{v:.2f}"></progress>'
                   f'<b>{v:.1f}</b></div>' for k, v in values.items())


def history(page, winner):
    parts = []
    for item in page["rounds"]:
        label = f'第 {item["round"]} 轮'
        if "failure" in item:
            parts.append(f'<details><summary>{label} · 生成失败</summary><p>{escape(item["failure"])}</p></details>')
            continue
        if item["round"] == winner["round"]:
            label += " · 入选"
        if item["blockers"]:
            label += f' · 有阻断问题，原分 {item["unpenalized"]:.1f}'
        issues = "、".join(item["blockers"])
        hints = "".join(f'<li>{LABELS[x["metric"]]} · {escape(x["hint"])}</li>'
                        for x in item.get("issues", []))
        parts.append(f'<details><summary>{label} · {item["score"]:.1f} 分</summary>'
                     f'{bars(item["subscores"])}<p class="warn">{escape(issues)}</p>'
                     f'<p>{escape(item["review"]["evidence"])}</p>'
                     f'<ul>{hints}</ul><p>生成提示词　{escape(item["prompt"])}</p></details>')
    return "".join(parts)


def document(folder, filename, title, note, rows, pages=None):
    mean = fmean(row["score"] for row in rows)
    links = "".join(f'<a href="#p{r["page"]}">{r["page"]:02d}　{r["score"]:.1f}</a>' for r in rows)
    with (folder / filename).open("w", encoding="utf-8") as out:
        out.write(f'<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                  f'<meta name="viewport" content="width=device-width,initial-scale=1">'
                  f'<title>{title}</title><style>{STYLE}</style><main><header><h1>{title}</h1>'
                  f'<strong>{mean:.1f}</strong> / 100　·　{len(rows)} 页均分<p>{note}</p>'
                  f'<nav>{links}</nav></header>')
        for row in rows:
            i = row["page"]
            more = ""
            if pages is not None:
                heading = row["brief"]["title"]
                passed = row["stop"] == "passed"
                status = "已达标" if passed else "达到上限，未达标"
                tag = f'第 {row["round"]} 轮入选，共 {row["attempts"]} 轮 · {status}'
                more = (f'<p>{escape(row["review"]["evidence"])}</p>'
                        f'<small>材料来源　{escape(row["brief"]["source"])}</small>'
                        f'<p class="warn">{escape("、".join(row["blockers"]))}</p>'
                        + history(pages[i-1], row))
            else:
                heading = row["title"]
                passed = True
                tag = f'成稿视觉分 · {row["text_boxes"]} 个文字区域'
                more = f'<small>最低文字对比得分　{row["raw"]["contrast_min"] * 100:.1f} / 100</small>'
            color = "" if passed else "warn"
            data = preview(folder / row["image"])
            out.write(f'<article id="p{i}"><section><div><img src="data:image/jpeg;base64,{data}" '
                      f'alt="第 {i} 页预览"></div><div><h2>{i:02d}　{escape(heading)}</h2>'
                      f'<aside class="{color}">{row["score"]:.1f} 分 · {tag}</aside>'
                      f'{bars(row["subscores"])}</div></section>{more}</article>')
        out.write("</main></html>")


def write_review(job, state, winners):
    passed = sum(w["stop"] == "passed" for w in winners)
    attempts = sum(w["attempts"] for w in winners)
    note = (f'v{escape(state["version"])}　达标 {passed}/{len(winners)} 页　·　共尝试 {attempts} 次　·　'
            f'阈值 {state["threshold"]:g} 分　·　模型审稿 65% + 图片实测 35%')
    document(job, "review.html", "逐页选稿报告", note, winners, state["pages"])


def write_proof(folder, rows):
    scores = [row["score"] for row in rows]
    delta = [abs(a-b) for a, b in zip(scores, scores[1:])]
    data = {"method": "inspur-visual-v2.1", "num_slides": len(rows), "pages": rows,
            "visual_mean": round(fmean(scores), 4),
            "mean_adjacent_difference": round(fmean(delta), 4) if delta else None}
    path = folder / "deck.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    note = "基于 PPTX 实际渲染图，仅汇总四项视觉指标。内容、数据和版式仍需人工或模型核对。"
    if delta:
        note += f' 相邻页平均分差 {fmean(delta):.1f} 分。'
    document(folder, "index.html", "成稿视觉检查", note, rows)
    return {"report_json": str(path), "report_html": str(folder / "index.html"),
            "visual_mean": data["visual_mean"]}
