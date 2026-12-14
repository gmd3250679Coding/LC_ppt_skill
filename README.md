# LC-ppt-skill v2.1

在 Codex 中生成浪潮和海岳风格的可编辑 PPTX，也支持按需制作网页演示。v2.1 先用参考资料生成整页图片，直接审图并针对低分项重绘，最后把入选稿重建为可编辑的文字、形状、表格和图表。

默认每页 **85/100 分且无阻断问题** 时停止，**每页最多生成 20 次**，首稿与失败调用都计入。到达上限后选取历史最佳稿，标明未达标页。可以在请求中指定阈值及更小的轮次上限。

## 适用场景

- LC风格公司汇报。
- 客户方案、产品介绍、AI 产品发布。
- ChatBI、大模型平台、智能体平台、数据智能类介绍。
- 新员工转正、述职和内部分享。
- 明确要求浏览器打开的网页 PPT。

## 运行环境

将安装包解压为 `~/.codex/skills/inspur-ppt-skill/`，确认该目录下直接包含 `SKILL.md`。也可下载仓库的当前分支 ZIP 或浅克隆仓库。避免把 Git 历史、项目虚拟环境、生成记录和旧压缩包一起打包。

v2.1 内置图片计分和离线报告，无需安装或运行 SlidesGen-Bench，无需题库、后台服务或评测 API 密钥。生成图片、看图审稿和拟定重绘提示词仍由具备这些能力的模型完成。安装依赖后，脚本在本机处理图片和任务数据。

| 工作 | 所需工具 |
|---|---|
| 任务管理和打包 | macOS 或 Linux 上的 Python 3.10+ |
| 图片计分、选稿与离线 HTML | Pillow |
| 原生 PPTX 构建和结构检查 | python-pptx |
| 可选的成稿渲染与视觉复测 | PyMuPDF 和 PATH 中的 LibreOffice `soffice` |
| 网页演示及额外的 PPTX 检查 | Node.js 和 unzip |

在技能目录外创建独立环境。已有满足依赖的 Python 时可直接使用。

```bash
S="$HOME/.codex/skills/inspur-ppt-skill"
V="$HOME/.local/share/inspur-ppt-skill/venv"
python3 -m venv "$V"
"$V/bin/python" -m pip install -r "$S/requirements.txt"
```

## 安装后自检

```bash
S="$HOME/.codex/skills/inspur-ppt-skill"
PY="$HOME/.local/share/inspur-ppt-skill/venv/bin/python"
"$PY" "$S/scripts/inspur.py" --help
"$PY" -c 'import PIL, pptx'
test -f "$S/templates/汇报模板.pptx"
test -f "$S/templates/新员工转正汇报模板.pptx"
```

如需自动复测成稿，另运行 `"$PY" -c 'import pymupdf'` 和 `command -v soffice`。缺少渲染器时可正常选稿、生成 HTML、构建和检查 PPTX 的文档结构。

## 生成轻量安装包

在仓库根目录执行下列命令，使用尚不存在的输出文件名。

```bash
python3 scripts/package_skill.py "$HOME/Downloads/inspur-ppt-skill-v2.1.zip"
```

安装包按清单收录运行脚本、说明、品牌资源和两份 PPTX。脚本将 ZIP 与解压后的文件总大小都限制在 1,000,000 字节以内。通用模板保留 17 页，转正模板提供 12 页可复用版式，已去除个人照片与项目截图，背景图经过压缩。需要完整原稿时，可通过 `build --template` 指定自己的 PPTX。


## 使用方式

在 Codex 中可直接描述需求。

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
2. 按 [逐页评测流程](references/image-review-loop.md) 登记提示词，由模型出图并审稿。综合分包含模型审稿 65% 和图片实测 35%。这是技能的单页选稿分，成稿的视觉均分另行计算。v2.1 的色相统计和复杂度算法已变更，避免跨版本比较分数。
3. 对未达标页，模型根据历史最佳图、具体问题和低分项生成新提示词并重绘。可用 `status` 恢复进度，`select` 汇总入选稿到 `selected.json` 并生成单文件 `review.html`，可展开各轮评分与改图提示词。
4. 按 [元素重建步骤](references/native-pptx-workflow.md) 创建可编辑对象。优先复用汇报或转正模板的母版，复杂版式可用 artifact-tool 适配。
5. 执行 `build` 和 `check`，按 [质量检查](references/pptx-quality-gates.md) 复核。使用 `check --render <新目录> --report` 可从实际渲染图生成 `deck.json` 和离线 `index.html`，显示逐页视觉分与相邻页分差。选稿和成稿报告均无需联网。

### 10 页 AI 产品介绍默认结构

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
