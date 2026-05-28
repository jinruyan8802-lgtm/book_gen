---
name: book-gen
description: 从技术关键词构建知识图谱，生成技术书籍（Markdown + HTML + PDF）。触发条件：用户提到"知识图谱"、"生成书籍"、"book-gen"、"技术书籍生成"。
---

# book-gen Skill

从一个技术关键词出发，构建知识图谱，然后生成完整的交互式技术书籍（Markdown + HTML + PDF）。零 Python 代码，全部由 Claude 执行。

## 核心替换方案

| Python 组件 | Skill 替代方案 |
|---|---|
| `LocalLLM` (AsyncOpenAI) | Claude 自身推理能力 |
| `DuckDuckGoSearch` | Claude `WebSearch` 工具 |
| `KnowledgeGraph` dataclass | JSON schema + Claude 结构化输出 |
| `build_outline` / `write_chapters` | Claude 直接生成 markdown |
| `book_generator.py` HTML 渲染 | Claude 合并 markdown + Node.js 转 PDF |
| `html_to_pdf.py` Playwright | Bash 调用 Node.js Playwright 脚本 |

## 输出目录

所有输出写入 `skill_output/{keyword}/`：

```
skill_output/{keyword}/
  graph.json                    # 知识图谱
  {keyword}_{timestamp}.md      # 合并后的完整书籍 Markdown
  {keyword}_{timestamp}.html    # 交互式 HTML 书籍
  {keyword}_{timestamp}.pdf     # PDF 书籍（含书签目录）
```

## 命令

| 命令 | 说明 |
|---|---|
| `/book-gen build <keyword>` | 构建知识图谱 |
| `/book-gen expand <keyword>` | 从图谱生成完整书籍 |
| `/book-gen expand-node <keyword> <node_id>` | 深入展开一个节点 |

## 前置条件

- Claude Code（本 Skill 的运行环境）
- Node.js 18+（用于 PDF 生成脚本）

---

## Graph JSON Schema

`graph.json` 必须严格遵循以下格式：

```json
{
  "keyword": "分布式系统",
  "version": "1.0",
  "generated_at": "2026-05-27T00:00:00+00:00",
  "nodes": [
    {
      "id": "node_000",
      "name": "CAP定理",
      "category": "基础概念",
      "description": "分布式系统中的基本一致性理论...",
      "search_query": "CAP theorem distributed system",
      "sources": [
        {"title": "CAP Theorem", "url": "https://example.com", "date": "2024-01-01"}
      ],
      "layer": 0,
      "is_expanded": false,
      "metadata": {}
    }
  ],
  "edges": [
    {
      "source": "node_000",
      "target": "node_001",
      "rel_type": "depends_on",
      "confidence": 0.9,
      "reason": "CAP定理是理解一致性的基础"
    }
  ],
  "history": [
    {
      "year": "2000",
      "event": "Eric Brewer提出CAP猜想",
      "description": "Brewer在PODC会议上提出CAP猜想"
    }
  ],
  "latest": ["node_005", "node_006"],
  "stats": {
    "total_nodes": 15,
    "total_edges": 22,
    "categories": {
      "基础概念": 3,
      "核心组件": 4,
      "关键技术": 5,
      "应用场景": 2,
      "发展历史": 1
    }
  }
}
```

### Node 字段说明

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `id` | string | 是 | 格式 `node_000`（三位数字补零） |
| `name` | string | 是 | 话题名称 |
| `category` | enum | 是 | NodeCategory 枚举值之一 |
| `description` | string | 是 | 简短描述（1-2句话） |
| `search_query` | string | 是 | 搜索引擎查询词 |
| `sources` | array | 是 | 引用来源列表 |
| `layer` | int | 是 | 拓扑层级（0=最基础） |
| `is_expanded` | bool | 是 | 是否已展开子话题 |
| `metadata` | object | 是 | 附加元数据（可为空 `{}`） |

### NodeCategory 枚举值

| 值 | 含义 |
|---|---|
| `基础概念` | 基本概念和定义 |
| `核心组件` | 核心组件和架构 |
| `关键技术` | 关键技术方案 |
| `应用场景` | 实际应用场景 |
| `发展历史` | 历史发展 |
| `最新发展` | 最新趋势 |

### Edge 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `source` | string | 起始节点 ID |
| `target` | string | 目标节点 ID |
| `rel_type` | enum | 关系类型枚举值 |
| `confidence` | float | 置信度 0.0-1.0 |
| `reason` | string | 关系原因说明 |

### RelationshipType 枚举值

| 值 | 含义 |
|---|---|
| `depends_on` | A 依赖 B（A 需要先了解 B） |
| `related_to` | A 与 B 相关 |
| `evolved_from` | A 从 B 演进而来 |
| `alternative_to` | A 是 B 的替代方案 |
| `implements` | A 实现了 B |

### HistoryEvent 字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `year` | string | 事件发生年份 |
| `event` | string | 事件名称 |
| `description` | string | 事件描述 |

---

## Command: `/book-gen build <keyword>`

### 步骤

#### 1. 创建输出目录

```bash
mkdir -p skill_output/{keyword}
```

#### 2. 生成种子话题（Seed Discovery）

使用 WebSearch 搜索关键词，然后用以下 prompt 生成 5-8 个种子话题。

**系统提示词：**

```
你是一个技术知识图谱专家。根据给定的技术关键词，生成5-8个相关的种子话题，用于构建知识图谱。

每个话题需要包含：
- name: 话题名称
- category: 类别（基础概念/核心组件/关键技术/应用场景/发展历史）
- search_query: 适合搜索引擎的中英文查询词
- why_important: 为什么这个话题重要

确保话题覆盖全面，从基础概念到高级应用，包括历史发展和最新趋势。
```

**用户提示词：**

```
技术关键词: {keyword}

请生成相关的种子话题，输出JSON数组格式。
```

#### 3. 搜索每个种子话题

对每个种子话题的 `search_query`，执行 `WebSearch`，每个话题获取 3-5 条搜索结果。收集所有结果，格式化为：

```
## {话题名}
- {标题}: {摘要片段}
- {标题}: {摘要片段}
...
```

#### 4. 提取图谱（Build Graph）

将搜索结果组合，使用以下 prompt 提取节点、边和历史事件。

**系统提示词：**

```
你是一个技术知识图谱专家。从搜索结果中提取技术话题之间的关系，构建知识图谱。

对于每个发现的话题，你需要：
1. 确定其类别（基础概念/核心组件/关键技术/应用场景/发展历史/最新发展）
2. 识别与其他话题的关系
3. 评估置信度（0-1）

关系类型：
- depends_on: A依赖B（A需要先了解B）
- related_to: A与B相关（A和B经常一起讨论）
- evolved_from: A从B演进而来（A是B的下一代）
- alternative_to: A是B的替代方案（A和B解决类似问题）
- implements: A实现了B（A是B的具体实现）

[重要] 历史事件中的"年份"是指事件发生的真实年份。"latest"列表中应填写当前时间（使用当前实际年份）仍然活跃的最新发展趋势相关话题，不要填写已过时的话题。

输出JSON格式：
{
  "nodes": [
    {"name": "话题名", "category": "类别", "description": "简述", "layer": 0-3}
  ],
  "edges": [
    {"source": "话题A", "target": "话题B", "rel_type": "关系类型", "confidence": 0.0-1.0, "reason": "为什么有关系"}
  ],
  "history": [
    {"year": "年份", "event": "事件", "description": "描述"}
  ],
  "latest": ["最新发展趋势相关的话题名"]
}
```

**用户提示词：**

```
技术关键词: {keyword}

搜索结果:
{search_results}

请提取话题关系，输出JSON。
```

#### 5. 构建 graph.json

将 LLM 返回的 JSON 转换为完整 graph.json 格式：

1. 为每个节点生成 ID：`node_000`, `node_001`, ..., `node_NNN`（三位数字补零）
2. 将节点名称映射到 ID（用于边的 source/target）
3. 添加 `keyword`, `version: "1.0"`, `generated_at`（当前时间 ISO 8601）
4. 计算 `stats`：`total_nodes`, `total_edges`, `categories`（按 category 统计）
5. 将 `latest` 数组中的名称转换为对应的节点 ID
6. 写入 `skill_output/{keyword}/graph.json`

---

## Command: `/book-gen expand <keyword>`

### 步骤

#### 0. 检查图谱文件

如果 `skill_output/{keyword}/graph.json` 不存在，提示用户先运行 `/book-gen build {keyword}` 并终止流程。

#### 1. 读取图谱

读取 `skill_output/{keyword}/graph.json`，解析 JSON。

#### 2. 设计书籍大纲

使用以下 prompt 设计章节大纲。

**系统提示词：**

```
你是一个技术书籍大纲设计专家。根据知识图谱的结构，设计一本技术书籍的章节目录。

设计步骤：
1. 【聚类】先将节点按主题相似度分组，每组覆盖单一主题（如：同一协议、同一技术栈、同一层次）
2. 【章节分配】每个主题分组对应一个章节，确保章节主题明确、不重复
3. 【章节结构】每个章节使用平行结构：优先 1.1, 1.2, 1.3，而非 1.1.1, 1.1.2, 1.1.1.1
4. 【均匀性】章节内容长度应相对均衡，避免一个章节过长、一个过短

要求：
1. 章节应该按照逻辑顺序排列（基础 -> 核心 -> 应用 -> 进阶）
2. 每个章节应该对应图谱中的一个或多个相关节点
3. 包含前言和总结章节
4. 输出JSON数组格式

章节格式：
{"chapter": "章节名", "section": "节次(1/2/3...)", "nodes": ["相关节点名"], "summary": "章节概述"}
```

**用户提示词：**

```
技术关键词: {keyword}

图谱节点（名称: 描述）：
{nodes}

图谱节点类别统计: {stats}
拓扑层级: {layers}

请设计书籍大纲。
```

其中 `{nodes}` 是所有节点的列表（每行一个节点，格式为 `name: description`），`{stats}` 是 stats 对象，`{layers}` 是按拓扑层级分组的节点列表。

#### 3. 撰写每个章节

对大纲中的每个章节，使用以下 prompt 撰写内容。

**系统提示词：**

```
你是一个专业的技术书籍作者。根据给定的章节大纲和知识图谱，撰写详细的技术书籍章节内容。

要求：
1. 直接撰写章节内容，绝对不要询问额外信息或要求用户提供更多细节
2. 如果章节信息不完整，根据章节标题和主题自行推断并撰写完整内容——这是你的核心能力，不要推卸
3. 内容深入浅出，包含原理、实践和代码示例
4. 使用中文写作
5. 适当使用Mermaid图表说明架构
6. 章节之间保持连贯性

[重要] 当前书籍撰写日期为使用当前实际年份，所有关于"最近"、"当前"、"最新"等描述以此时间为基准，请确保内容反映最新发展趋势，不要包含过时的信息。

[强制] 无论节点详情是否完整，都必须完成章节撰写。如果节点信息不足，基于章节标题和概述自行推断技术内容。绝对不要输出"请提供更多信息"类的回复。
```

**用户提示词：**

```
章节标题: {chapter_title}
章节编号: {section}
章节概述: {summary}
相关节点: {nodes}
图谱关键词: {keyword}

节点详细内容：
{node_details}

请撰写章节内容。确保内容与章节编号和标题对应，不要写其他章节的内容。
```

其中 `{node_details}` 是匹配节点的描述和关系信息。

#### 4. 生成面试题

使用以下 prompt 生成 30 道面试题。

**系统提示词：**

```
你是一个专业的技术面试专家。根据知识图谱和搜索结果，生成30道高质量的面试题和答案。

要求：
1. 题目分为三档：简单（10题）、中等（12题）、困难（8题）
2. 每道题包含：题目、考察点、答案
3. 答案详细且准确，适中长度（50-150字）
4. 涵盖图谱中的核心概念、关键技术和应用场景
5. 使用中文写作

输出Markdown格式。
```

**用户提示词：**

```
技术关键词：{keyword}

图谱节点：
{nodes}

网络搜索结果（面试相关）：
{search_context}

请生成30道面试题，按难度分组。
```

**注意**：在使用此 prompt 前，必须先对 `{keyword} 面试题` 执行 WebSearch，将搜索结果填入 `{search_context}` 变量中。

#### 5. 合并为完整 Markdown

将所有内容合并为一个 Markdown 文件，格式如下：

```markdown
# {keyword}

## 目录

- 1 前言
- 2 {第1章标题}
- 3 {第2章标题}
...

---

## 前言

本书围绕 **{keyword}** 这一技术主题，系统性地介绍了相关概念、核心组件、关键技术和应用场景。

本书的内容基于知识图谱构建，覆盖了该领域的完整知识体系。

---

## {第1章标题}

{章节内容 Markdown}

---

## {第2章标题}

{章节内容 Markdown}

---

## 总结

本书介绍了 {keyword} 的完整知识体系，包括基础概念、核心组件、关键技术和应用场景。

通过学习本书内容，读者可以建立起对该技术领域的系统性认知。

---

## 附录 面试题

{面试题 Markdown 内容}
```

写入 `skill_output/{keyword}/{keyword}_{timestamp}.md`。

#### 6. 生成 HTML

使用下方 [HTML Template](#html-template) 生成 HTML 文件。

将模板中的占位符替换为实际值：
- `{keyword}` — 书籍关键词
- `{timestamp}` — 当前时间戳 `YYYYMMDD_HHMMSS`
- `{total_nodes}` — 图谱节点总数
- `{total_edges}` — 图谱边总数
- `{toc_items}` — 目录 `<li>` 列表
- `{chapters_html}` — 所有章节的 `<section>` HTML
- `{interview_html}` — 面试题章节 HTML

Mermaid 代码块的转换规则：将 ` ```mermaid ` 代码块替换为 `<div class="mermaid">{内容}</div>`。

写入 `skill_output/{keyword}/{keyword}_{timestamp}.html`。

#### 7. 生成 PDF

使用下方 [Node.js PDF Generation Script](#nodejs-pdf-generation-script) 生成 PDF。

```bash
cd skill_output/{keyword} && node /path/to/md2pdf.js {keyword}_{timestamp}.md {keyword}_{timestamp}.pdf {keyword}
```

---

## Command: `/book-gen expand-node <keyword> <node_id>`

### 步骤

#### 0. 检查图谱文件

如果 `skill_output/{keyword}/graph.json` 不存在，提示用户先运行 `/book-gen build {keyword}` 并终止流程。

#### 1. 读取图谱

读取 `skill_output/{keyword}/graph.json`，解析 JSON。

#### 2. 找到目标节点

在 `nodes` 数组中找到 `id` 等于 `{node_id}` 的节点。

#### 3. 生成子话题

使用以下 prompt 生成 3-5 个子话题。

**系统提示词：**

```
给定一个技术话题，生成3-5个需要深入研究的子话题。

每个子话题需要：
- name: 子话题名称
- search_query: 适合搜索引擎的中英文查询词
- why_deep: 为什么需要深入这个子话题

输出JSON数组格式。
```

**用户提示词：**

```
选中的话题: {node_name}
话题描述: {description}

请生成需要深入研究的子话题。
```

#### 4. 搜索子话题

对每个子话题的 `search_query`，执行 `WebSearch`，每个话题获取 3-5 条搜索结果。

#### 5. 分析关系

使用以下 prompt 分析新子话题与现有节点的关系。

**系统提示词：**

```
分析新增子话题与现有图谱节点之间的关系。

对于每个新增话题，判断：
1. 与现有话题的依赖关系（depends_on, related_to, evolved_from）
2. 关系置信度（0-1）
3. 关系原因

输出JSON格式：
{
  "new_edges": [
    {"source": "现有话题名", "target": "新话题名", "rel_type": "关系类型", "confidence": 0.0-1.0, "reason": "原因"}
  ]
}
```

**用户提示词：**

```
现有图谱话题: {existing_node_names}
新增子话题: {new_topic_names}

请分析关系。
```

#### 6. 更新 graph.json

1. 为新节点生成 ID：从 `len(nodes)` 开始，`node_NNN` 格式
2. 添加新节点到 `nodes` 数组，`category` 默认 `关键技术`，`is_expanded` 设为 `false`
3. 将节点名称映射到 ID，添加新边到 `edges` 数组
4. 将原节点的 `is_expanded` 设为 `true`
5. 更新 `stats`
6. 写回 `skill_output/{keyword}/graph.json`

---

## HTML Template

以下是完整的 HTML 模板。使用时替换占位符 `{...}`。

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{keyword} - 技术书籍 {timestamp}</title>
<style>
:root {
    --bg: #fafafa;
    --surface: #fff;
    --text: #1a1a1a;
    --text-muted: #666;
    --accent: #2563eb;
    --border: #e5e5e5;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        background: var(--bg); color: var(--text); line-height: 1.8; max-width: 820px; margin: 0 auto; padding: 1.5rem; }
.book-header { text-align: center; padding: 2rem 0; border-bottom: 2px solid var(--border); margin-bottom: 1.5rem; }
.book-header h1 { font-size: 2.5rem; margin-bottom: 1rem; }
.book-header .meta { color: var(--text-muted); }
.toc { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1.5rem; margin-bottom: 2rem; }
.toc h2 { margin-bottom: 1rem; }
.toc ul { list-style: none; }
.toc li { padding: 0.5rem 0; border-bottom: 1px solid var(--border); }
.toc a { color: var(--accent); text-decoration: none; }
.toc a:hover { text-decoration: underline; }
.chapter { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 2rem; margin-bottom: 2rem; }
.chapter h2 { font-size: 1.75rem; color: var(--accent); margin-bottom: 1.5rem; padding-bottom: 0.5rem; border-bottom: 1px solid var(--border); }
.chapter-content { font-size: 1rem; }
.chapter-content h3 { font-size: 1.25rem; margin: 1.5rem 0 1rem; }
.chapter-content p { margin-bottom: 1rem; }
.chapter-content pre { background: #fffbe6; color: #333; padding: 1rem; border-radius: 4px; overflow-x: auto; margin: 1rem 0; border: 1px solid #ffe58f; word-break: break-all; white-space: pre-wrap; }
.chapter-content code { font-family: 'Fira Code', monospace; }
.chapter-content table { width: 100%; border-collapse: collapse; margin: 1rem 0; }
.chapter-content th, .chapter-content td { border: 1px solid var(--border); padding: 0.75rem; text-align: left; }
.chapter-content th { background: var(--bg); font-weight: 600; }
.chapter-content tr:nth-child(even) { background: #f9f9f9; }
.mermaid { background: #f8f8f8; padding: 1rem; border-radius: 8px; margin: 1rem 0; }
.chapter-content .math { display: block; text-align: center; margin: 1rem 0; overflow-x: auto; }
</style>
<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
</head>
<body>
<div class="book-header">
    <h1>{keyword}</h1>
    <p class="meta">技术书籍 | 生成时间: {timestamp} | 节点数: {total_nodes} | 关系数: {total_edges}</p>
</div>

<div class="toc">
    <h2>目录</h2>
    <ul>
        <li><a href="#intro">前言</a></li>
        {toc_items}
        <li><a href="#summary">总结</a></li>
        <li><a href="#interview">附录 面试题</a></li>
    </ul>
</div>

<section id="intro" class="chapter">
    <h2>前言</h2>
    <div class="chapter-content">
        <p>本书围绕 <strong>{keyword}</strong> 这一技术主题，系统性地介绍了相关概念、核心组件、关键技术和应用场景。</p>
        <p>本书的内容基于知识图谱构建，覆盖了该领域的完整知识体系。</p>
    </div>
</section>

{chapters_html}

<section id="summary" class="chapter">
    <h2>总结</h2>
    <div class="chapter-content">
        <p>本书介绍了 {keyword} 的完整知识体系，包括基础概念、核心组件、关键技术和应用场景。</p>
        <p>通过学习本书内容，读者可以建立起对该技术领域的系统性认知。</p>
    </div>
</section>

{interview_html}
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.min.js"></script>
<script>
mermaid.initialize({ startOnLoad: true, securityLevel: 'loose' });
console.log("Mermaid version:", mermaid.version || "10.9.6");
</script>
</body>
</html>
```

### 模板变量说明

| 变量 | 替换为 |
|---|---|
| `{keyword}` | 书籍关键词 |
| `{timestamp}` | `YYYYMMDD_HHMMSS` 格式时间戳 |
| `{total_nodes}` | 图谱节点总数 |
| `{total_edges}` | 图谱边总数 |
| `{toc_items}` | 每个章节生成一个 `<li><a href="#ch{N}">{section} {title}</a></li>` |
| `{chapters_html}` | 每个章节生成一个 `<section id="ch{N}" class="chapter"><h2>{title}</h2><div class="chapter-content">{content_html}</div></section>` |
| `{interview_html}` | `<section id="interview" class="chapter"><h2>面试题</h2><div class="chapter-content">{content_html}</div></section>` |

### Mermaid 处理

在生成 `{chapters_html}` 时，将 Markdown 中的 mermaid 代码块：

````
```mermaid
graph LR
  A --> B
```
````

转换为：

```html
<div class="mermaid">
graph LR
  A --> B
</div>
```

---

## Markdown Merge Format Specification

合并 Markdown 时的格式规则：

| Markdown 语法 | 含义 | PDF 书签层级 |
|---|---|---|
| `# {keyword}` | 书籍标题（全局唯一） | 无（封面） |
| `## 目录` | 目录标题 | 无 |
| `## 前言` | 前言标题 | 无 |
| `## 总结` | 总结标题 | 无 |
| `## {章节标题}` | 章节标题 | 书签层级 1 |
| `### {小节标题}` | 章节内小节 | 书签层级 2 |
| `#### {子小节标题}` | 小节内子节 | 书签层级 3 |
| `---` | 章节分隔线 | 无 |
| `## 附录 面试题` | 附录标题 | 书签层级 1 |

### 格式要点

- `#` 标题全局只出现一次（书籍标题）
- `##` 标题用于所有主要分区（前言、各章节、总结、附录）
- `###` 和 `####` 用于章节内的小节和子节
- 每个章节之间用 `---` 分隔
- 面试题附录放在总结之后

---

## Node.js PDF Generation Script

以下是一个完整的 Node.js 脚本，将 Markdown 转为 PDF（含 Mermaid 图表渲染和书签目录）。

用法：`node md2pdf.js <input.md> <output.pdf> [keyword]`

```javascript
#!/usr/bin/env node
/**
 * md2pdf.js — Markdown to PDF with Mermaid + MathJax + PDF bookmarks
 *
 * Usage: node md2pdf.js input.md output.pdf [keyword]
 *
 * Dependencies (auto-installed via npx on first run):
 *   - marked: Markdown to HTML
 *   - playwright: Headless Chromium for PDF rendering
 */

const fs = require('fs');
const path = require('path');

// --- Ensure dependencies are available ---
function ensureDeps() {
  const deps = { marked: false, playwright: false, 'pdf-lib': false };
  try { require.resolve('marked'); deps.marked = true; } catch {}
  try { require.resolve('playwright'); deps.playwright = true; } catch {}
  try { require.resolve('pdf-lib'); deps['pdf-lib'] = true; } catch {}

  const missing = Object.keys(deps).filter(k => !deps[k]);
  if (missing.length > 0) {
    console.log('Installing dependencies:', missing.join(', '));
    const { execSync } = require('child_process');
    execSync(`npm install --no-save ${missing.join(' ')}`, { stdio: 'inherit' });
    if (!deps.playwright) {
      console.log('Installing Playwright browsers...');
      execSync('npx playwright install chromium', { stdio: 'inherit' });
    }
  }
}

// --- Build full HTML document from markdown ---
function markdownToFullHtml(md, keyword) {
  const { marked } = require('marked');

  // Custom renderer: convert mermaid code blocks to <div class="mermaid">
  const renderer = new marked.Renderer();
  const origCode = renderer.code.bind(renderer);
  renderer.code = function(code, lang, escaped) {
    const text = typeof code === 'object' ? code.text : code;
    const language = typeof code === 'object' ? code.lang : lang;
    if (language === 'mermaid' || (language && language.startsWith('mermaid'))) {
      return `<div class="mermaid">${text}</div>\n`;
    }
    if (typeof code === 'object') return origCode(code);
    return origCode(code, lang, escaped);
  };

  const body = marked.parse(md, { renderer });
  const timestamp = new Date().toISOString().replace(/[-:.T]/g, '').slice(0, 14);

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>${keyword} - 技术书籍</title>
<style>
:root {
    --bg: #fafafa;
    --surface: #fff;
    --text: #1a1a1a;
    --text-muted: #666;
    --accent: #2563eb;
    --border: #e5e5e5;
}
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        background: var(--bg); color: var(--text); line-height: 1.8; max-width: 820px; margin: 0 auto; padding: 1.5rem; }
h1 { font-size: 2.5rem; text-align: center; margin: 2rem 0 1rem; }
h2 { font-size: 1.75rem; color: var(--accent); margin: 2rem 0 1rem; padding-bottom: 0.5rem; border-bottom: 1px solid var(--border); }
h3 { font-size: 1.25rem; margin: 1.5rem 0 1rem; }
h4 { font-size: 1.1rem; margin: 1.2rem 0 0.8rem; }
p { margin-bottom: 1rem; }
pre { background: #fffbe6; color: #333; padding: 1rem; border-radius: 4px; overflow-x: auto; margin: 1rem 0; border: 1px solid #ffe58f; word-break: break-all; white-space: pre-wrap; }
code { font-family: 'Fira Code', monospace; }
table { width: 100%; border-collapse: collapse; margin: 1rem 0; }
th, td { border: 1px solid var(--border); padding: 0.75rem; text-align: left; }
th { background: var(--bg); font-weight: 600; }
tr:nth-child(even) { background: #f9f9f9; }
hr { border: none; border-top: 1px solid var(--border); margin: 2rem 0; }
.mermaid { background: #f8f8f8; padding: 1rem; border-radius: 8px; margin: 1rem 0; }
</style>
<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js"></script>
</head>
<body>
${body}
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.min.js"></script>
<script>
mermaid.initialize({ startOnLoad: true, securityLevel: 'loose' });
</script>
</body>
</html>`;
}

// --- Extract headings from markdown for hierarchy logging ---
function extractHeadings(markdown) {
  const headings = [];
  const regex = /^(#{1,4})\s+(.+)$/gm;
  let match;
  while ((match = regex.exec(markdown)) !== null) {
    const level = match[1].length;
    const text = match[2].trim();
    if (text === '目录') continue;
    headings.push({ level, text: text.slice(0, 50) });
  }
  return headings;
}

// --- Render HTML to PDF via Playwright and add outlines ---
async function htmlToPdf(htmlPath, outputPath, headings) {
  const { chromium } = require('playwright');
  const browser = await chromium.launch();
  const page = await browser.newPage();

  await page.setViewportSize({ width: 960, height: 1600 });

  const fileUrl = 'file://' + path.resolve(htmlPath);
  await page.goto(fileUrl, { waitUntil: 'networkidle', timeout: 60000 });

  // Wait for Mermaid to render
  try {
    await page.waitForFunction(
      "Array.from(document.querySelectorAll('.mermaid')).every(m => m.querySelector('svg'))",
      { timeout: 20000 }
    );
  } catch (e) {
    console.log('Warning: Mermaid render timeout:', e.message);
  }

  // Fix code blocks for PDF
  await page.evaluate(() => {
    document.querySelectorAll('pre').forEach(el => {
      el.style.overflowX = 'visible';
      el.style.maxWidth = '100%';
    });
  });

  // Get heading Y positions BEFORE generating PDF
  const pageHeightPx = 1600; // viewport height
  const headingPositions = await page.evaluate((headingTexts) => {
    const results = [];
    const allHeadings = document.querySelectorAll('h2, h3, h4');
    for (const el of allHeadings) {
      const text = el.textContent.trim();
      // Prefer exact match, then longest substring match to avoid ambiguous short matches
      const candidates = headingTexts.filter(t => text.includes(t) || t.includes(text));
      const match = candidates.sort((a, b) => b.length - a.length)[0];
      if (match) {
        const rect = el.getBoundingClientRect();
        results.push({ text: match, y: rect.top + window.scrollY, level: parseInt(el.tagName[1]) });
      }
    }
    return results;
  }, headings.filter(h => h.level >= 2).map(h => h.text));

  const footerTemplate = `
    <div style="font-size: 10px; width: 100%; text-align: center; color: #666;">
        Page <span class="pageNumber"></span> of <span class="totalPages"></span>
    </div>`;

  await page.pdf({
    path: outputPath,
    format: 'A4',
    margin: { top: '1.5cm', bottom: '1.5cm', left: '1.5cm', right: '1.5cm' },
    printBackground: true,
    scale: 0.85,
    displayHeaderFooter: true,
    footerTemplate: footerTemplate,
  });

  await browser.close();

  // Calculate page numbers and add outlines
  const headWithPages = headingPositions.map(pos => {
    // Exact match by text AND level to avoid duplicates
    const h = headings.find(h => h.text === pos.text && h.level === pos.level);
    return h ? { ...h, page: Math.floor(pos.y / pageHeightPx) } : null;
  }).filter(Boolean);

  if (headWithPages.length > 0) {
    await addPdfOutlines(outputPath, headWithPages);
  }
}

// --- Add PDF bookmarks/outlines using pdf-lib low-level API ---
async function addPdfOutlines(pdfPath, headings) {
  if (headings.length === 0) return;

  const { PDFDocument, PDFName, PDFHexString, PDFNumber, PDFArray } = require('pdf-lib');
  const pdfBytes = fs.readFileSync(pdfPath);
  const pdfDoc = await PDFDocument.load(pdfBytes);
  const ctx = pdfDoc.context;
  const pageCount = pdfDoc.getPageCount();

  // Convert string to UTF-16BE hex for PDF Unicode support
  function textToUtf16BE(str) {
    let hex = 'FEFF'; // BOM
    for (let i = 0; i < str.length; i++) {
      const code = str.charCodeAt(i);
      hex += code.toString(16).padStart(4, '0');
    }
    return hex;
  }

  // Only include ## and ### headings as bookmarks (skip # book title)
  const bookmarkHeadings = headings.filter(h => h.level >= 2);
  if (bookmarkHeadings.length === 0) return;

  // Create outline root dictionary
  const outlineRoot = ctx.obj({
    'Type': PDFName.of('Outlines'),
    'Count': PDFNumber.of(bookmarkHeadings.length),
  });
  const outlineRootRef = ctx.register(outlineRoot);

  // Build outline tree with proper parent-child hierarchy
  // Stack tracks: { ref, entry, level, childCount } for each ancestor
  const stack = [{ ref: outlineRootRef, entry: outlineRoot, level: 1, childCount: 0 }];

  for (const h of bookmarkHeadings) {
    const pageNum = Math.min(h.page, pageCount - 1);
    const pageRef = pdfDoc.getPage(pageNum).ref;

    // Pop stack until we find a parent at a lower level
    while (stack.length > 1 && stack[stack.length - 1].level >= h.level) {
      stack.pop();
    }
    const parentFrame = stack[stack.length - 1];

    // Create entry with correct parent
    const entry = ctx.obj({
      'Title': PDFHexString.of(textToUtf16BE(h.text)),
      'Parent': parentFrame.ref,
      'Dest': ctx.obj([pageRef, PDFName.of('Fit')]),
    });
    const entryRef = ctx.register(entry);

    // Update parent's First/Last pointers
    if (!parentFrame.entry.get(PDFName.of('First'))) {
      parentFrame.entry.set(PDFName.of('First'), entryRef);
    }
    parentFrame.entry.set(PDFName.of('Last'), entryRef);
    parentFrame.childCount++;

    // Push onto stack (this entry may become a parent for deeper levels)
    stack.push({ ref: entryRef, entry, level: h.level, childCount: 0 });
  }

  // Link siblings using Prev/Next by traversing the tree
  function linkSiblings(parentRef, parentEntry) {
    const first = parentEntry.get(PDFName.of('First'));
    if (!first) return;
    let current = first;
    const siblings = [];
    while (current) {
      const e = ctx.lookup(current);
      siblings.push({ ref: current, entry: e });
      const next = e.get(PDFName.of('Next'));
      if (!next) break;
      current = next;
    }
    for (let i = 0; i < siblings.length; i++) {
      if (i > 0) siblings[i].entry.set(PDFName.of('Prev'), siblings[i - 1].ref);
      if (i < siblings.length - 1) siblings[i].entry.set(PDFName.of('Next'), siblings[i + 1].ref);
    }
    // Recurse into children
    for (const s of siblings) {
      linkSiblings(s.ref, s.entry);
    }
  }
  linkSiblings(outlineRootRef, outlineRoot);

  // Attach outline to catalog
  pdfDoc.catalog.set(PDFName.of('Outlines'), outlineRootRef);

  const modifiedBytes = await pdfDoc.save();
  fs.writeFileSync(pdfPath, modifiedBytes);
  console.log(`PDF outlines added: ${bookmarkHeadings.length} bookmarks (hierarchical)`);
}

// --- Main ---
async function main() {
  const args = process.argv.slice(2);
  if (args.length < 2) {
    console.error('Usage: node md2pdf.js <input.md> <output.pdf> [keyword]');
    process.exit(1);
  }

  const inputPath = args[0];
  const outputPath = args[1];
  const keyword = args[2] || path.basename(inputPath, '.md');

  ensureDeps();

  // Read markdown
  const md = fs.readFileSync(inputPath, 'utf-8');

  // Convert to HTML
  const html = markdownToFullHtml(md, keyword);

  // Write HTML (kept as output)
  const htmlOut = outputPath.replace(/\.pdf$/i, '.html');
  fs.writeFileSync(htmlOut, html, 'utf-8');
  console.log(`HTML written: ${htmlOut}`);

  // Render PDF and add outlines
  const headings = extractHeadings(md);
  await htmlToPdf(htmlOut, outputPath, headings);
  console.log(`PDF written: ${outputPath}`);
  console.log(`Headings found: ${headings.length}`);
  headings.forEach(h => console.log(`${'  '.repeat(h.level - 1)}${h.text}`));
}

main().catch(err => {
  console.error('Error:', err);
  process.exit(1);
});
```

---

## Dependencies Note

- **Node.js 18+** is required for the PDF generation script
- On first run of the PDF script, `marked` and `playwright` are auto-installed via `npm install` and Chromium browser is downloaded
- No global installation needed -- the script is self-contained
- The HTML output is self-contained and can be opened in any browser without Node.js
