#!/usr/bin/env python3
"""Inspur 2.1: agent-driven image loop. The host model generates and reviews images."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
from tempfile import NamedTemporaryFile

VERSION = "2.1"
WEIGHTS = {"fidelity": 25, "layout": 15, "readability": 15, "brand": 10,
           "contrast": 15, "harmony": 10, "colorfulness": 5, "entropy": 5}
HINTS = {
    "fidelity": "按来源逐项比对标题、数字、单位、关系和限定词，移除无依据内容",
    "layout": "突出一个结论，缩短阅读路径，按共同基线对齐，留出母版页脚",
    "readability": "检查文字乱码、字号、行距、压线和截断，拆开粘连标签",
    "brand": "对照模板的蓝白主色、字重和强调色，移除伪造标识与多余装饰",
    "contrast": "找出低对比文字，采用深字浅底或白字深底，移走文字下方的纹理",
    "harmony": "统一色相，收敛到浪潮蓝和同一辅助色",
    "colorfulness": "对照色彩丰富度，过高则降低饱和面积，过低则突出一个重点",
    "entropy": "检查视觉复杂度，过密则合并装饰，过空则用有来源的图形表达关系",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(tmp.name, path)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def nonempty(s):
    return isinstance(s, str) and bool(s.strip())


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def score(raw, review, size):
    # Only candidate scores include the model's content and visual review.
    model = {k: review[k] for k in ("fidelity", "layout", "readability", "brand")}
    require(all(number(v) and 0 <= v <= 100 for v in model.values()), "审稿各项须为 0–100 的有限数值")
    require(nonempty(review["evidence"]), "写出对照原文和画面得到的审稿依据")
    blockers = review["blockers"]
    require(isinstance(blockers, list) and all(nonempty(b) for b in blockers), "blockers 应为字符串列表")
    blockers = list(blockers)
    if abs((size[0] / size[1]) / (16 / 9) - 1) > .04:
        blockers.append("画面不符合 16:9 模板比例，重排构图，禁止拉伸")
    if model["fidelity"] < 90:
        blockers.append("内容保真低于 90，按原始材料核对")
    if model["readability"] < 75:
        blockers.append("可读性低于 75，修复文字与遮挡")
    from visual_metrics import visual_scores
    subs = {**model, **visual_scores(raw)}
    total = round(sum(subs[k] * w for k, w in WEIGHTS.items()) / 100, 4)
    # Give hard violations zero eligibility. Keep the unpenalized value for diagnosis.
    order = sorted(WEIGHTS, key=lambda k: (100 - subs[k]) * WEIGHTS[k], reverse=True)
    issues = [{"metric": k, "value": round(subs[k], 2), "hint": HINTS[k]}
              for k in order if subs[k] < 80 or k in order[:2]]
    return {"raw": raw, "size": size, "review": review, "subscores": subs,
            "unpenalized": total, "score": 0 if blockers else total,
            "blockers": blockers, "issues": issues}


def status(page, state):
    history = page["rounds"]
    last = history[-1] if history else {}
    scored = [r for r in history if "score" in r]
    best = max(scored, key=lambda r: (r["score"], not r["blockers"], r["unpenalized"],
                                      r["subscores"]["fidelity"], r["subscores"]["readability"],
                                      -r["round"]), default=None)
    if last.get("pending"):
        action = "await_image_or_grade"
    elif best and not best["blockers"] and best["score"] >= state["threshold"]:
        action = "passed"
    elif len(history) >= state["max_rounds"]:
        action = "limit_best" if best else "no_image"
    else:
        action = "revise_prompt" if best else "initial_prompt"
    return {"page": page["page"], "action": action, "attempts": len(history),
            "remaining": state["max_rounds"] - len(history), "threshold": state["threshold"],
            "best": best, "latest": last if last != best else None}


def initialize(args):
    require(0 < args.threshold <= 100 and 1 <= args.max_rounds <= 20,
            "threshold 范围 (0,100]，max-rounds 范围 1–20")
    brief = read(args.brief)
    require(isinstance(brief, list) and brief, "brief 应为有序的页面数组")
    for p in brief:
        require(all(nonempty(p[k]) for k in ("title", "source", "content")), "每页需 title、source、content")
    state = {"version": VERSION, "metrics_sha256": digest(Path(__file__).with_name("visual_metrics.py")),
             "weights": WEIGHTS, "threshold": args.threshold, "max_rounds": args.max_rounds,
             "pages": [{"page": i, "brief": p, "rounds": []} for i, p in enumerate(brief, 1)]}
    args.job.mkdir(parents=True, exist_ok=True)
    with (args.job / "run.json").open("x", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    return {"job": str(args.job), "pages": len(brief), "threshold": args.threshold,
            "max_rounds": args.max_rounds, "action": "initial_prompt"}


def selected(job, state):
    winners = []
    for p in state["pages"]:
        info = status(p, state)
        require(info["action"] in ("passed", "limit_best"),
                f"第 {p['page']} 页尚未完成或无可用图像，当前状态 {info['action']}")
        best = info["best"]
        require(digest(job / best["image"]) == best["sha256"], "入选图片已改变，须恢复原文件")
        winners.append({"page": p["page"], "brief": p["brief"], "stop": info["action"],
                        "attempts": info["attempts"], **best})
    return winners


def advance(args, state):
    pages = state["pages"]
    if args.command == "select":
        winners = selected(args.job, state)
        from review_report import write_review
        write_review(args.job, state, winners)
        save(args.job / "selected.json", winners)
        return [{"page": w["page"], "image": w["image"], "score": w["score"],
                 "stop": w["stop"], "blockers": w["blockers"]} for w in winners]
    if args.command == "status" and args.page is None:
        return [{k: v for k, v in status(p, state).items() if k not in ("latest", "best")}
                for p in pages]
    require(1 <= args.page <= len(pages), "页码超出范围")
    p = pages[args.page - 1]
    history = p["rounds"]
    info = status(p, state)
    if args.command == "status":
        return info
    if args.command == "begin":
        require(info["action"] in ("revise_prompt", "initial_prompt"), "已有待处理轮次或此页已停止")
        prompt = args.prompt.read_text(encoding="utf-8").strip()
        require(prompt, "生成提示词不能为空")
        parent = info["best"]
        if parent:
            require(args.base == parent["round"], "基于当前最佳轮次生成修改提示词，并传 --base 轮次号")
            require(prompt != parent["prompt"], "修改提示词须针对低分项提出具体改动")
        history.append({"round": len(history) + 1, "prompt": prompt,
                        "base": parent["round"] if parent else None, "pending": True})
    else:
        require(info["action"] == "await_image_or_grade", "先用 begin 登记本轮提示词")
        record = history[-1]
        require(args.attempt == record["round"], "轮次不符，请先查询 status")
        if args.command == "fail":
            require(nonempty(args.reason), "须写明生成失败原因")
            record["failure"] = args.reason
        else:
            review = read(args.review)
            sha = digest(args.image)
            require(not any(r.get("sha256") == sha for r in history), "图片与旧轮次重复，使用 fail 登记")
            from visual_metrics import measure
            raw, size = measure(args.image, review["boxes"])
            graded = score(raw, review, size)
            from PIL import Image
            with Image.open(args.image) as im:
                ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}.get(im.format)
            require(ext, "仅支持 PNG、JPEG 或 WebP")
            dest = args.job / "candidates" / f"p{args.page:03d}-r{args.attempt:02d}.{ext}"
            dest.parent.mkdir(exist_ok=True)
            if not dest.exists():
                shutil.copyfile(args.image, dest)
            require(digest(dest) == sha, "候选文件冲突，检查工作目录")
            record.update(graded, image=str(dest.relative_to(args.job)), sha256=sha)
        record.pop("pending")
    save(args.job / "run.json", state)
    return status(p, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "begin", "grade", "fail", "select", "build", "check"):
        p = commands.add_parser(name)
        p.add_argument("job", type=lambda v: Path(v).resolve())
        if name == "init":
            p.add_argument("--brief", type=Path, required=True)
            p.add_argument("--threshold", type=float, default=85)
            p.add_argument("--max-rounds", type=int, default=20)
        if name in ("status", "begin", "grade", "fail"):
            p.add_argument("--page", type=int, required=name != "status")
        if name == "begin":
            p.add_argument("--prompt", type=Path, required=True)
            p.add_argument("--base", type=int)
        if name in ("grade", "fail"):
            p.add_argument("--attempt", required=True, type=int)
        if name == "grade":
            p.add_argument("--image", type=Path, required=True)
            p.add_argument("--review", type=Path, required=True)
        if name == "fail":
            p.add_argument("--reason", required=True)
        if name == "build":
            p.add_argument("--scene", type=Path, required=True)
            p.add_argument("--template", type=Path, default=Path(__file__).resolve().parents[1] / "templates/汇报模板.pptx")
        if name in ("build", "check"):
            p.add_argument("--pptx", type=Path, required=True)
        if name == "check":
            p.add_argument("--render", type=Path, help="Render proof images in a new directory")
            p.add_argument("--report", action="store_true", help="Score proof images locally and export JSON and offline HTML")
    args = parser.parse_args()
    if args.command == "init":
        return initialize(args)
    state_file = args.job / "run.json"
    # Serialize modifications even if multiple pages are being generated concurrently.
    import fcntl
    with (args.job / ".loop.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = read(state_file)
        require(state["weights"] == WEIGHTS, "任务权重不匹配")
        if state["version"] == "2.0":
            require(args.command in ("status", "select", "build", "check"),
                    "v2.0 任务仅可查询、选稿和重建，避免将不同版本的分数混入同一轮次历史")
        else:
            require(state["version"] == VERSION, "任务版本不匹配")
            if args.command in ("grade", "begin"):
                require(state["metrics_sha256"] == digest(Path(__file__).with_name("visual_metrics.py")),
                        "任务中途本地评分算法发生变化，请先恢复本任务使用的版本")
        if args.command in ("build", "check"):
            from native_elements import build, check
            winners = selected(args.job, state)
            require(winners == read(args.job / "selected.json"), "先运行 select 确认入选稿")
            if args.command == "build":
                build(args, winners)
            report = check(args.pptx, winners)
            if args.command == "check":
                require(not args.report or args.render, "--report 需要指定 --render 目录")
                if args.render:
                    from native_elements import proof
                    report.update(proof(args.pptx, args.render, winners, args.report))
            return report
        return advance(args, state)


if __name__ == "__main__":
    sys.dont_write_bytecode = True  # Keep the installed skill small and read-only.
    try:
        print(json.dumps(main(), ensure_ascii=False, indent=2, allow_nan=False))
    except (KeyError, ValueError, TypeError, OSError, ImportError) as error:
        sys.exit(f"inspur v{VERSION}: {error}")
