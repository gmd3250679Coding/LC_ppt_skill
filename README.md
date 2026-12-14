# LC-ppt-skill v2.0

在 Codex 中生成浪潮和海岳风格的可编辑 PPTX，也支持按需制作网页演示。v2.0 先用参考资料生成整页图片，直接审图并针对低分项重绘，最后把入选稿重建为可编辑的文字、形状、表格和图表。

默认每页 **85/100 分且无阻断问题** 时停止，**每页最多生成 20 次**，首稿与失败调用都计入。到达上限后选取历史最佳稿，标明未达标页。可以在请求中指定阈值及更小的轮次上限。

## 适用场景

- LC风格公司汇报。
- 客户方案、产品介绍、AI 产品发布。
- ChatBI、大模型平台、智能体平台、数据智能类介绍。
- 新员工转正、述职和内部分享。
- 明确要求浏览器打开的网页 PPT。

## 运行环境

将完整仓库安装到 Codex 的 `skills/inspur-ppt-skill` 目录。原生演示稿的生图、看图审稿、修改提示词和分析页面元素由具备这些能力的模型执行。Python 脚本负责本地计分、状态记录、择优与构建。网页 PPT 沿用原来的 Node.js 流程。

在 macOS 或 Linux 上准备 Python 3.12、Node.js 和 unzip。实际渲染需要 PATH 中可用的 soffice。单页指标依赖 [SlidesGen-Bench](https://github.com/yunqiaoyang/SlidesGen-Bench) 的 `eval/aesthetics_metrics.py` 和 `eval/aesthetics_config.json`，不需要下载题库或配置模型 API 密钥。在技能仓库根目录为评测器配置环境，例如使用以下命令。

```bash
# 已有评测项目时，将此变量指向现有根目录，跳过克隆和已完成的环境创建。
export SLIDESGEN_BENCH="$HOME/SlidesGen-Bench"
git clone --depth 1 --filter=blob:none --sparse https://github.com/yunqiaoyang/SlidesGen-Bench.git "$SLIDESGEN_BENCH"
git -C "$SLIDESGEN_BENCH" sparse-checkout set eval
python3.12 -m venv "$SLIDESGEN_BENCH/.venv"
"$SLIDESGEN_BENCH/.venv/bin/python" -m pip install -r requirements.txt
```

确保 Codex 运行环境可读取 `SLIDESGEN_BENCH`，也可在初始化时传入 `--bench-root`。脚本优先使用评测项目的 `.venv/bin/python`。生成记录和候选图片保存在每个任务的工作目录中。

## 安装结构

安装包必须包含:

```text
inspur-ppt-skill/
├── SKILL.md
├── README.md
├── requirements.txt
├── agents/openai.yaml
├── templates/
│   ├── 汇报模板.pptx
│   └── 新员工转正汇报模板.pptx
├── assets/
│   └── template-inspur.html
├── references/
│   ├── style-guide.md
│   ├── image-review-loop.md
│   ├── native-pptx-workflow.md
│   ├── template-map.md
│   ├── pptx-components.md
│   ├── artifact-tool-pptx.md
│   ├── pptx-quality-gates.md
│   ├── example-style-summary.md
│   ├── html-layouts.md
│   └── checklist.md
└── scripts/
    ├── inspur.py
    ├── native_elements.py
    ├── inspect-inspur-pptx.mjs
    └── validate-inspur-deck.mjs
```

安装版不依赖 `examples/`。如果开发目录存在 `examples/`, 只能作为风格参考, 不要在生成流程里强依赖这些大 PPTX。

## 安装后自检

在 skill 根目录运行:

```bash
test -f SKILL.md
test -f templates/汇报模板.pptx
test -f templates/新员工转正汇报模板.pptx
test -f assets/template-inspur.html
test -f scripts/validate-inspur-deck.mjs
test -f scripts/inspect-inspur-pptx.mjs
test -f scripts/native_elements.py
test -f references/image-review-loop.md
python3 scripts/inspur.py --help
```

原生 PPTX 工作流还可验证评测环境。

```bash
test -f "$SLIDESGEN_BENCH/eval/aesthetics_config.json"
PYTHONPATH="$SLIDESGEN_BENCH/eval" "$SLIDESGEN_BENCH/.venv/bin/python" -c "import aesthetics_metrics, pptx, pymupdf, pyrtools"
```

检查失败时先核对相应文件、环境变量与 Python 依赖。

## 使用方式

在 Codex 中可以这样触发:

```text
使用 $inspur-ppt-skill 根据材料做一份 10 页左右的 ChatBI 功能介绍 PPT。每页 85 分达标，最多生成 4 次，交付可编辑 PPTX。
```

```text
用浪潮/海岳风格生成一份客户方案汇报 PPT, 15 页左右
```

```text
做一个单文件 HTML 网页 PPT, 海岳大模型产品发布风格
```

## 默认 PPTX 工作流

1. 依据模板与材料建立逐页事实清单，保留来源、准确文案和数字单位。
2. 按 [逐页评测流程](references/image-review-loop.md) 登记提示词，由模型出图并审稿。综合分包含模型审稿 65% 和图片实测 35%。这是技能的单页选稿分，整稿美学分另行计算。
3. 对未达标页，模型根据历史最佳图、具体问题和低分项生成新提示词并重绘。可用 `status` 恢复进度，`select` 汇总入选稿。
4. 按 [元素重建步骤](references/native-pptx-workflow.md) 创建可编辑对象。优先复用汇报或转正模板的母版，复杂版式可用 artifact-tool 适配。
5. 执行 `build` 和 `check`，按 [质量检查](references/pptx-quality-gates.md) 复核。使用 `check --render <新目录> --report` 可从成稿生成整稿评分 JSON。集成了 `eval/html_report.py` 的增强版评测项目还会生成离线 HTML。

10 页 AI 产品介绍默认结构:

1. 封面。
2. 目录。
3. 核心问题。
4. 功能总览。
5. 核心流程。
6. 技术底座。
7. 亮点能力。
8. 安全治理。
9. 典型场景。
10. 总结与建设路径。

## HTML 工作流

仅在用户明确要求网页 PPT、HTML、横向翻页或浏览器演示时使用:

```bash
cp assets/template-inspur.html index.html
node scripts/validate-inspur-deck.mjs index.html
```

HTML 页面结构和可用版式见 `references/html-layouts.md`。

## 质量检查

PPTX:

```bash
unzip -t "<output.pptx>"
node scripts/inspect-inspur-pptx.mjs "<output.pptx>"
```

HTML:

```bash
node scripts/validate-inspur-deck.mjs "<index.html>"
```

如果 Presentations/artifact-tool 的 contact sheet 因系统 Python 缺少 `PIL` 失败, 优先切换 Codex bundled Python; 不要把已生成的 PPTX 误判为失败。

## 设计原则

- 可编辑优先: 文本、形状、线条、表格都应可编辑。
- 蓝白科技风: 深蓝、亮蓝为主, 青绿和橙色少量强调。
- 一页一个中心观点: 不把长文档硬塞进单页。
- 不编造数据: 没有真实口径时标注 `待补充`、`示例` 或 `预估`。
- 不依赖大示例文件: 安装版以 `references/` 的轻量经验为准。

## 参考

项目组织参考 `op7418/guizang-ppt-skill` 的分层方式: `SKILL.md` 放核心流程, `references/` 放细则, `assets/` 放模板, `scripts/` 放校验脚本, `README.md` 放安装和使用说明。视觉和内容输出保持浪潮/海岳风格, 不复用参考项目的品牌信息。
