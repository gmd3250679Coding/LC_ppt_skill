#!/usr/bin/env python3
"""Package only the runtime and the two supported templates, never the working tree."""
import argparse
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "SKILL.md", "README.md", "requirements.txt", "agents/openai.yaml",
    "templates/汇报模板.pptx", "templates/新员工转正汇报模板.pptx",
    "assets/template-inspur.html", "scripts/inspur.py", "scripts/native_elements.py",
    "scripts/visual_metrics.py", "scripts/review_report.py", "scripts/package_skill.py",
    "scripts/inspect-inspur-pptx.mjs", "scripts/validate-inspur-deck.mjs",
    "references/artifact-tool-pptx.md", "references/checklist.md",
    "references/example-style-summary.md", "references/html-layouts.md",
    "references/image-review-loop.md", "references/native-pptx-workflow.md",
    "references/pptx-components.md", "references/pptx-quality-gates.md",
    "references/style-guide.md", "references/template-map.md",
]
LIMIT = 1_000_000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    dest = parser.parse_args().output.expanduser().resolve()
    if dest.suffix.lower() != ".zip" or dest.is_relative_to(ROOT):
        parser.error("请将 .zip 输出到技能目录之外")
    data = BytesIO()
    size = 0
    with ZipFile(data, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name in FILES:
            path = ROOT / name
            if not path.resolve().is_relative_to(ROOT) or not path.is_file():
                parser.error(f"资源缺失或位于技能目录之外：{name}")
            size += path.stat().st_size
            if size > LIMIT:
                parser.error(f"解压体积超过 {LIMIT} 字节，请检查 {name} 等资源")
            archive.write(path, "inspur-ppt-skill/" + name)
    if data.tell() > LIMIT:
        parser.error(f"压缩包超过 {LIMIT} 字节")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as output:
        output.write(data.getbuffer())
    print(f"{dest} · {len(FILES)} 个文件 · 压缩 {data.tell()} 字节 · 解压 {size} 字节")


if __name__ == "__main__":
    main()
