"""Map the model's reconstruction of the selected images to editable PowerPoint objects."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from io import BytesIO
from math import isfinite
from pathlib import Path
from xml.sax.saxutils import escape

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rgb(value):
    return RGBColor.from_string(value.lstrip("#").upper())


def bounds(coords, line=False):
    require(len(coords) == 4 and all(type(x) in (float, int) and isfinite(x)
                                   and 0 <= x <= 1000 for x in coords), f"坐标超出画布 {coords}")
    a, b, c, d = coords
    require((a != c or b != d) if line else (a < c and b < d), f"无效的矩形或线段 {coords}")
    return coords


def write_text(frame, content, style):
    require(str(content).strip(), "文字不能为空")
    frame.clear()
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = True
    frame.margin_top = frame.margin_bottom = Pt(0)
    frame.margin_left = frame.margin_right = Pt(0)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.text = str(content)
    for paragraph in frame.paragraphs:
        paragraph.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
                               "right": PP_ALIGN.RIGHT}[style.get("align", "left")]
        paragraph.space_before = paragraph.space_after = Pt(0)
        for run in paragraph.runs:
            run.font.name = style.get("font", "Arial")
            run.font.size = Pt(style.get("pt", 16))
            run.font.bold = style.get("bold", False)
            run.font.color.rgb = rgb(style.get("color", "111827"))
            ea = OxmlElement("a:ea")
            ea.set("typeface", style.get("east_asian", "Microsoft YaHei"))
            run._r.get_or_add_rPr().append(ea)


def add(slide, obj, job, win, width, height):
    kind = obj["type"]
    a, b, c, d = bounds(obj["box"], line=kind == "line")
    x, y, x2, y2 = [round(v * extent / 1000)
                    for v, extent in zip([a, b, c, d], [width, height] * 2)]
    box = x, y, x2 - x, y2 - y
    shapes = slide.shapes
    if kind in ("text", "title"):
        shape = shapes.add_textbox(*box)
        if kind == "title":
            write_text(shape.text_frame, win["brief"]["title"], {"bold": True, "pt": 30, **obj})
        else:
            write_text(shape.text_frame, obj["text"], obj)
    elif kind == "line":
        shape = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x, y, x2, y2)
        shape.line.width = Pt(obj.get("pt", 1.5))
        shape.line.color.rgb = rgb(obj.get("color", "0D48CE"))
    elif kind == "table":
        rows = obj["rows"]
        require(rows and rows[0] and all(len(r) == len(rows[0]) for r in rows), "表格行宽不一致")
        shape = shapes.add_table(len(rows), len(rows[0]), *box)
        for i, row in enumerate(rows):
            for j, text in enumerate(row):
                cell = shape.table.cell(i, j)
                cell.fill.solid()
                cell.fill.fore_color.rgb = rgb("0D48CE" if i == 0 else ("EFF5FF" if i % 2 else "FFFFFF"))
                if str(text).strip():
                    write_text(cell.text_frame, text, {"align": "center", "pt": obj.get("pt", 14),
                               "bold": i == 0, "color": "FFFFFF" if i == 0 else "111827"})
    elif kind == "chart":
        data = CategoryChartData()
        data.categories = obj["categories"]
        require(obj["series"] and obj["categories"], "图表需具备数据及分类")
        for series in obj["series"]:
            require(len(series["values"]) == len(obj["categories"]), "图表数值与分类数量不符")
            data.add_series(series["name"], series["values"])
        chart_type = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "bar": XL_CHART_TYPE.BAR_CLUSTERED,
                      "line": XL_CHART_TYPE.LINE_MARKERS}[obj.get("kind", "column")]
        shape = shapes.add_chart(chart_type, *box, data)
        chart = shape.chart
        chart.has_legend = len(obj["series"]) > 1
        chart.font.name, chart.font.size = "Microsoft YaHei", Pt(obj.get("pt", 12))
        caption = obj.get("caption") or (obj["series"][0]["name"] if not chart.has_legend else "")
        chart.has_title = bool(caption)
        if caption:
            chart.chart_title.text_frame.text = caption
        plot = chart.plots[0]
        plot.has_data_labels = True
        labels = plot.data_labels
        labels.show_value = True
        labels.font.size = Pt(obj.get("pt", 12))
        for i, series in enumerate(chart.series):
            color = rgb(obj["series"][i].get("color", ("0D48CE", "00A0A0", "1D78FA")[i % 3]))
            series.format.fill.solid()
            series.format.fill.fore_color.rgb = color
            series.format.line.color.rgb = color
    elif kind == "picture":
        # Crop inside PowerPoint so the object remains independently positionable.
        if "crop" in obj:
            l, t, r, btm = bounds(obj["crop"])
            require((r - l) * (btm - t) < 800000, "禁止将整页截图作为素材")
            shape = shapes.add_picture(str(job / win["image"]), *box)
            shape.crop_left, shape.crop_top = l / 1000, t / 1000
            shape.crop_right, shape.crop_bottom = 1 - r / 1000, 1 - btm / 1000
        else:
            source = job / obj["file"]
            require(hashlib.sha256(source.read_bytes()).hexdigest() != win["sha256"],
                    "整页候选图需限定无字素材的 crop 区域")
            shape = shapes.add_picture(str(source), *box)
    else:
        typ = {"rect": MSO_SHAPE.RECTANGLE, "ellipse": MSO_SHAPE.OVAL,
               "arrow": MSO_SHAPE.RIGHT_ARROW, "chevron": MSO_SHAPE.CHEVRON}[kind]
        shape = shapes.add_shape(typ, *box)
        shape.fill.solid()
        shape.fill.fore_color.rgb = rgb(obj.get("fill", "0D48CE"))
        shape.line.fill.background()
        shape.shadow.inherit = False
        if "text" in obj:
            write_text(shape.text_frame, obj["text"], {"align": "center", "color": "FFFFFF", **obj})
    if obj.get("name"):
        shape.name = obj["name"]


def build(args, winners):
    scenes = json.loads(args.scene.read_text(encoding="utf-8"))
    require(len(scenes) == len(winners), "重建页数与入选页数不符")
    require(args.pptx.suffix.lower() == ".pptx" and not args.pptx.exists(), "请指定新的 .pptx 输出文件")
    deck = Presentation(str(args.template))
    # Detach example slides in memory only. Preserve the master, layouts and theme.
    ids = deck.slides._sldIdLst
    for sid in list(ids):
        deck.part.drop_rel(sid.rId)
        ids.remove(sid)
    package = deck.part.package
    for rel in list(package._rels.values()):
        if rel.reltype.endswith(("/thumbnail", "/extended-properties")):
            package.drop_rel(rel.rId)
    deck.core_properties.title = winners[0]["brief"]["title"]
    deck.core_properties.keywords = deck.core_properties.subject = deck.core_properties.comments = ""
    deck.core_properties.author = deck.core_properties.last_modified_by = ""
    for scene, win in zip(scenes, winners):
        require((scene["page"], scene["round"]) == (win["page"], win["round"]),
                f"第 {win['page']} 页未使用入选轮次")
        if win["blockers"]:
            require(str(scene.get("repairs", "")).strip(), "入选稿存在阻断问题，须说明原生重建时如何纠正")
        slide = deck.slides.add_slide(deck.slide_layouts[scene.get("layout", 0)])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = rgb(scene.get("background", "FFFFFF"))
        require(sum(o["type"] == "title" for o in scene["elements"]) == 1, "每页需一个可编辑标题")
        for obj in scene["elements"]:
            add(slide, obj, args.job, win, deck.slide_width, deck.slide_height)
    buf = BytesIO()
    deck.save(buf)
    buf.seek(0)
    check(buf, winners)
    args.pptx.parent.mkdir(parents=True, exist_ok=True)
    with args.pptx.open("xb") as f:
        f.write(buf.getvalue())


def includes_phrase(items, phrase):
    """Never join unrelated objects or accept a substring of a different number."""
    phrase = "".join(str(phrase).split())
    require(phrase, "必需文字不能为空")
    prefix = r"(?<![\d.+−-])(?<!\d,)" if phrase[0].isdigit() else ""
    suffix = r"(?!\d|[.,]\d|[%％])" if phrase[-1].isdigit() else ""
    pattern = re.compile(prefix + re.escape(phrase) + suffix)
    return any(pattern.search("".join(str(item).split())) for item in items)


def chart_text(chart):
    if chart.has_title and chart.chart_title.has_text_frame:
        yield chart.chart_title.text_frame.text
    if chart.has_legend:
        for series in chart.series:
            yield series.name
    for plot in chart.plots:
        for category in plot.categories:
            yield category.label
        if plot.has_data_labels and plot.data_labels.show_value:
            for series in plot.series:
                for value in series.values:
                    if value is not None:
                        yield format(value, ".15g")


def check(path, winners):
    deck = Presentation(path)
    require(len(deck.slides) == len(winners), "PPT 页数与入选稿不符")
    report = []
    for slide, win in zip(deck.slides, winners):
        text = []
        counts = {"texts": 0, "charts": 0, "tables": 0, "pictures": 0, "shapes": 0}
        for obj in slide.shapes:
            if obj.is_placeholder and not getattr(obj, "text", "").strip():
                continue
            if obj.left is not None:
                require(obj.left >= -1000 and obj.top >= -1000
                        and obj.left + obj.width <= deck.slide_width + 1000
                        and obj.top + obj.height <= deck.slide_height + 1000,
                        f"第 {win['page']} 页对象越界 {obj.name}")
            if obj.has_table:
                counts["tables"] += 1
                text.extend(c.text for c in obj.table.iter_cells())
            elif obj.has_chart:
                counts["charts"] += 1
                text.extend(chart_text(obj.chart))
            elif obj.shape_type == MSO_SHAPE_TYPE.PICTURE:
                counts["pictures"] += 1
                require(obj.width * obj.height < .85 * deck.slide_width * deck.slide_height,
                        f"第 {win['page']} 页存在近整页位图，请拆分图文")
                require(obj.image.blob, "缺少嵌入图片")
            else:
                counts["shapes"] += 1
            if obj.has_text_frame and obj.text.strip():
                counts["texts"] += 1
                text.append(obj.text)
        brief = win["brief"]
        for phrase in [brief["title"], *brief.get("required_text", [])]:
            require(includes_phrase(text, phrase), f"第 {win['page']} 页缺少原生文字或数据 {phrase}")
        require(counts["texts"] > 0, "缺少可编辑文字")
        report.append({"page": win["page"], "round": win["round"], **counts})
    return {"pptx": str(path), "slides": report}


def proof(path, folder, count, bench, report):
    """Render the actual output. Keep the final deck benchmark separate from page selection."""
    import pymupdf
    office = shutil.which("soffice") or shutil.which("libreoffice")
    require(office, "未找到 soffice，请使用 PowerPoint 或兼容工具导出整稿并逐页验收")
    path, folder = path.resolve(), folder.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    # Headless LibreOffice on macOS may see only bundled Latin fonts.
    if sys.platform == "darwin" and not env.get("FONTCONFIG_FILE"):
        fonts = list(Path("/System/Library/Fonts").glob("STHeiti*.ttc"))
        if fonts:
            local = folder / "fonts"
            local.mkdir()
            for font in fonts:
                (local / font.name).symlink_to(font)
            config = folder / "fonts.conf"
            config.write_text('<fontconfig><dir>' + escape(str(local)) +
                              '</dir><cachedir>' + escape(str(folder / "cache")) +
                              '</cachedir><alias binding="strong"><family>Microsoft YaHei</family>'
                              '<prefer><family>Heiti SC</family></prefer></alias></fontconfig>', encoding="utf-8")
            env["FONTCONFIG_FILE"] = str(config)
    subprocess.run([office, "-env:UserInstallation=" + (folder / "office").as_uri(),
                    "--headless", "--convert-to", "pdf", "--outdir", str(folder), str(path)],
                   check=True, env=env, timeout=180, stdout=sys.stderr)
    target = folder / "Inspur"
    deck = target / path.stem
    images = deck / "slide_images"
    images.mkdir(parents=True)
    (deck / "detection").mkdir()
    no_text = []
    with pymupdf.open(folder / path.with_suffix(".pdf").name) as pdf:
        require(len(pdf) == count, "渲染页数与入选稿不符")
        for i, page in enumerate(pdf, 1):
            scale = 1600 / page.rect.width
            stem = f"slide_{i:04d}"
            page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).save(images / (stem + ".png"))
            boxes = [{"label": "text", "coordinate": [round(v * scale) for v in word[:4]]}
                     for word in page.get_text("words") if word[4].strip()]
            if boxes:
                (deck / "detection" / (stem + ".json")).write_text(json.dumps({"boxes": boxes}))
            else:
                no_text.append(i)
    result = {"proof_images": str(images), "pages_without_text_boxes": no_text}
    if report:
        require(not no_text, f"第 {no_text} 页未提取到文字框，先检查渲染和可编辑性")
        output = folder / "benchmark"
        metrics = output / "deck.json"
        config = bench / "eval/aesthetics_config.json"
        if (bench / "eval/html_report.py").is_file():
            command = [str(bench / "eval/quantitative_eval.py"), "--eval-mode", "aesthetics_only",
                       "--target-folder", str(target), "--aesthetics-config", str(config),
                       "--output-dir", str(output), "--output-file", metrics.name]
        else:
            # Stock SlidesGen-Bench can score rendered images without a quiz database.
            command = [str(bench / "eval/aesthetics_metrics.py"), str(images),
                       "--config", str(config), "--compute-score", "--output", str(metrics)]
        subprocess.run([sys.executable, "-B", *command, "--workers", "1"],
                       check=True, cwd=bench, stdout=sys.stderr)
        require(metrics.is_file(), "整稿评测未生成结果")
        data = json.loads(metrics.read_text(encoding="utf-8"))
        rows = data.get("results", [data])
        require(len(rows) == 1 and rows[0].get("num_slides") == count
                and (rows[0].get("aesthetics_score") or {}).get("total") is not None,
                "整稿页数或评分不完整，请检查评测日志")
        result["benchmark_json"] = str(metrics)
        if (output / "index.html").exists():
            result["benchmark_html"] = str(output / "index.html")
    return result
