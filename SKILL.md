---
name: inspur-ppt-skill
description: 生成浪潮、海岳风格的公司汇报、客户方案、产品介绍、转正述职和技术分享 PPT。原生 PPTX 先由模型出整页图，直接评测、针对低分项重绘并择优，再重建成可编辑元素。用户明确要求网页、HTML 或横向翻页演示时也支持网页 PPT。
metadata:
  version: "2.1"
---

# Inspur PPT Skill v2.1

保留同名调用 `$inspur-ppt-skill`。默认交付可编辑的 `.pptx`。用户只要求修改技能、分析材料、写大纲或局部改字时按所需范围完成，避免启动无关的批量生图。

## 安装后自检

按 [运行环境](README.md#运行环境) 选择装有依赖的 Python。优先使用 `$HOME/.local/share/inspur-ppt-skill/venv/bin/python`，缺依赖时在技能目录外准备环境。图片计分和 HTML 报告在本进程完成，无需启动后台评测服务。候选图、任务文件和预览放到工作目录。

## 准备材料

1. 从用户材料确定受众、场景、页数、必须保留的内容和来源。关键信息缺失才问 1–3 个问题。时间可按 10 分钟 8–10 页、20 分钟 12–16 页估算。
2. 读 [品牌与版式](references/style-guide.md)。通用汇报以 `templates/汇报模板.pptx` 为准，按需在工作目录渲染参考页。转正述职用 `templates/新员工转正汇报模板.pptx`。优先用户指定的模板与素材。使用深蓝 #0D48CE、亮蓝 #1D78FA、白底和少量青绿，中文优先微软雅黑，英文数字优先 Arial。
3. 按需要组织封面、目录、问题、方案、证据、行动。每页确定一个结论和核验依据，保存标题、正文、数字、单位、图表数据、图文关系及来源。未提供的信息不要捏造。
4. 按 [模板页映射](references/template-map.md) 和 [示例风格归纳](references/example-style-summary.md) 选版式。约 10 页的 ChatBI 或 AI 产品介绍参照 [产品介绍结构](references/native-pptx-workflow.md#ai-产品功能介绍-10-页默认结构)。安装包无需 `examples/`，有本地示例时仅作参考。

## 原生 PPTX 主流程

先读 [逐页生成与评测](references/image-review-loop.md) 和 [原生元素重建](references/native-pptx-workflow.md)。由当前模型负责调用生图工具、看图审稿、撰写改图提示词、分析元素。`scripts/inspur.py` 负责计分、状态、选稿、构建和检查。按以下顺序执行到交付。

1. **模型出图**。初始化一次任务，逐页登记提示词，依据事实清单、参考图和模板调用图像生成模型，每次生成一张含真实文字和图表的完整 16:9 页面。
2. **直接审图**。查看实际生成图，逐项核对来源，给出文字区域和模型审稿依据。运行 `grade` 在原图上测量文字对比、色彩和谐、色彩丰富度和视觉复杂度。保留每轮原图、提示词、分项、问题和综合分。
3. **低分重绘**。本页未达标且有额度时，以历史最佳图为底稿，模型根据低分项和具体位置写出可执行的新提示词，调用模型重绘并回到第 2 步。达标页锁定。不要只给用户改图建议就结束。
4. **停止并择优**。默认每页综合分达到 **85/100** 且无阻断问题即停止。**每页最多 20 次生成，含首稿和失败调用**。按用户指定的更小预算执行。所有页面停止后运行 `select`，选出各页历史综合分最高稿并生成离线 `review.html`，明确标出未达标页。不要强取最后一轮、重置计数或事后改阈值。
5. **元素化并交付**。逐页查看 `selected.json` 指向的图，依据原始资料重建原生文字、图形、连线、可编辑表格和图表，独立嵌入图片素材。保留模板母版和页脚。执行 `build`、`check` 并检查实际渲染图和整稿节奏。最终给出 PPTX 和本地评测报告链接，说明迭代结果、未达标页和实际限制。不可将整页图片平铺交付。

如图像工具或本地依赖不可用，先恢复所需能力并从已记录状态继续。无法恢复时说明哪一步未完成、已保存的进度和可用交付物，不得声称已生成或达标。

按需查看 [可编辑组件](references/pptx-components.md)。模板内部元素无法稳定编辑时，按 [artifact-tool 重建指南](references/artifact-tool-pptx.md) 从已选稿还原可编辑对象。交付前执行 [PPTX 质量检查](references/pptx-quality-gates.md) 中的压缩包、页数、文本层和预览检查。

## 明确要求 HTML 演示时

按 [网页工作流](references/html-layouts.md) 使用 `assets/template-inspur.html` 并运行 `node "<SKILL_ROOT>/scripts/validate-inspur-deck.mjs" "<输出目录>/index.html"`。HTML 评测报告与网页 PPT 是不同交付物。

所有交付前均读 [检查清单](references/checklist.md)，只执行适用部分。

## 参考来源

本 skill 的组织方式参考 `op7418/guizang-ppt-skill` 的分层方法: `SKILL.md` 放核心流程, `references/` 放可按需加载的细则, `assets/` 放模板, `scripts/` 放校验脚本, `README.md` 面向安装和触发说明。不要把参考项目的品牌、赞助信息或视觉风格写进浪潮/海岳输出物。
