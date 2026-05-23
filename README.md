# book_gen - 交互式知识图谱生成工具

将技术主题转换为交互式知识图谱和完整技术书籍。

给定一个主题（如"分布式系统"），自动发现相关概念，通过 LLM 提取关系，生成交互式 HTML 图谱浏览器，并可展开为完整的技术书籍。

## 快速开始

```bash
cd book_gen
source venv/bin/activate

# 构建知识图谱
python main.py build "分布式系统"

# 展开为完整书籍（HTML + PDF）
python main.py expand "分布式系统" --book

# 仅生成 PDF（需已有书籍 HTML）
python main.py expand "分布式系统" --rawpdf

# 深入研究特定节点
python main.py expand "分布式系统" --node node_002
```

## 命令详解

### build - 构建图谱

```bash
python main.py build "主题词"
```

Pipeline: `seed_discovery → search_topics → build_graph`

1. `seed_discovery`: LLM 生成 5-8 个种子主题（含分类和搜索关键词）
2. `search_topics`: DuckDuckGo 并行搜索各主题
3. `build_graph`: LLM 从搜索结果中提取节点、边、历史事件 → `KnowledgeGraph`

### expand - 展开图谱

**完整书籍模式**（推荐）:

```bash
python main.py expand "分布式系统" --book
```

Pipeline: `build_outline → write_chapters`

1. `build_outline`: LLM 根据图谱拓扑设计书籍章节
2. `write_chapters`: LLM 顺序撰写所有章节（顺序执行避免 LLM 超时）

**深入节点模式**:

```bash
python main.py expand "分布式系统" --node node_002
```

Pipeline: `subgraph_focus → search_topics → expand_graph`

### Mermaid 检查与修复

```bash
# 检查 Mermaid 语法
python main.py check output/分布式系统/book/index.html

# 检查并自动修复（生成新文件，不修改原文件）
python main.py check output/分布式系统/book/index.html --fix
```

### 测试

```bash
pytest                          # 运行所有测试
pytest tests/test_mermaid_fixer.py  # 运行单个测试文件
pytest -v                       # 详细输出
```

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `LLM_BASE_URL` | `http://127.0.0.1:1234/v1` | OpenAI 兼容端点 |
| `LLM_API_KEY` | `not-needed` | API 密钥（本地端点通常不需要）|
| `LLM_MODEL` | `local-model` | 模型标识符 |

## 项目架构

### 三个 LangGraph Pipeline

```
build           → seed_discovery → search_topics → build_graph
expand_all      → build_outline → write_chapters
expand_one      → subgraph_focus → search_topics → expand_graph
```

### 核心状态

`ExpansionState`（`pipeline/state.py`）承载所有状态：模式、关键词、图谱、主题、搜索结果、大纲、章节、选中节点 ID。

### 数据模型（graph/models.py）

- **NodeCategory**: BASE_CONCEPT, CORE_COMPONENT, KEY_TECHNOLOGY, APPLICATION, HISTORY, LATEST_DEV
- **RelationshipType**: DEPENDS_ON, RELATED_TO, EVOLVED_FROM, ALTERNATIVE_TO, IMPLEMENTS
- **KnowledgeGraph**: nodes[], edges[], history[], latest_node_ids[], stats()
- `normalize_category()` / `normalize_relationship()`: 模糊映射，处理 LLM 输出的别名（如"基础设施层" → CORE_COMPONENT）

### LLM 客户端（llm/client.py）

`LocalLLM` 封装 `AsyncOpenAI`，读取 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。Prompt 为中文。

### 存储（graph/storage.py）

JSON 持久化至 `output/{keyword}/graph.json`，通过 `GraphStore`。无数据库依赖。

### 可视化模块

- `book_generator.py`: 生成 `book/index.html`，包含目录和章节内容。使用 `mistune`（Markdown → HTML），Mermaid 语法清理委托给 `MermaidFixer.fix()`
- `html_to_pdf.py`: 使用 Playwright + pypdf 将 HTML 书籍转换为带目录/书签的 PDF
- `mermaid_checker_cli.py`: 无头 Playwright + Mermaid 10.9.6 CDN 验证器

### Mermaid Fixer（visualization/mermaid_fixer.py）

`MermaidFixer` 清理 LLM 生成的 Mermaid 语法。**关键顺序**：`_fix_mindmap_root()` 必须在 `_fix_parentheses_as_labels()` **之前**执行。

修复内容：
1. 合并连续换行（最多 2 个）
2. 去除行尾空格
3. `_fix_mindmap_root()`: `root[(text)]` → `root((text))`
4. `_fix_edge_label_splits()`: `|-->|label\nmore| -->` → 连接边标签
5. `_fix_newlines_in_brackets()`: `[a\nb]` → `[a b]`
6. `_fix_parentheses_as_labels()`: `B(中文)` → `B[中文]`
7. `_fix_string_concat()`: `["a" + "b"]` → `["a b"]`

### 书籍再生流程（visualization/regenerate_book.py）

使用 `--skip-llm` 时，Pipeline 跳过 LLM 调用，从 `output/{keyword}/debug_chapters/chapter_*.md` 读取现有章节 Markdown。

- `load_chapters_from_debug()`: 按章节号分组，每个章节选最大文件，过滤占位符/错误标题
- `_extract_chapter_num()`: 处理混合格式（如 第十二12章 → 12）
- `generate_outline_from_chapters()`: 按章节号排序构建大纲 JSON
- `generate_book_html()`: 通过 `MermaidHTMLRenderer` 渲染最终 HTML

## 输出结构

```
output/
  {keyword}/
    graph.json              # 序列化的 KnowledgeGraph
    debug_chapters/         # LLM 生成的原始章节 Markdown
      chapter_001_前言.md
      chapter_002_第一章xxx.md
      ...
    book/                   # 生成的 HTML 书籍 + PDF
      {keyword}_{timestamp}.html
      {keyword}_{timestamp}.pdf
```

## 依赖

| 模块 | 主要依赖 |
|---|---|
| LLM 调用 | `openai` (AsyncOpenAI) |
| 搜索 | `ddgs` (DuckDuckGo) |
| 图谱操作 | `networkx` |
| Pipeline | `langgraph` (StateGraph) |
| 书籍渲染 | `mistune` |
| 书籍 PDF | `playwright` |
| Mermaid 验证 | `playwright` + Mermaid 10.9.6 CDN |
| 持久化 | JSON（无 DB）|

## 核心模式

- **LLM 响应解析**: 使用 `normalize_category()` 和 `normalize_relationship()` 而非直接使用枚举 —— LLM 输出常含别名
- **异步并发**: `search_batch()` 和 `write_chapters()` 使用 `asyncio.gather` 并行执行
- **Pipeline 节点**: 每个节点为独立的 async 函数，返回 dict，在 `agent.py` 中导入和连接
- **Mermaid 渲染**: `MermaidHTMLRenderer.block_code()` 对每个 `mermaid` 代码块调用 `MermaidFixer.fix()` 后再输出 HTML