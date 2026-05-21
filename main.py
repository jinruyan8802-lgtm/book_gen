"""Main CLI for knowledge graph builder."""
import argparse
import asyncio
import os
import sys
import subprocess
import webbrowser
from pathlib import Path

# Add parent dir to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import config
from pipeline.agent import KnowledgeGraphAgent
from visualization.html_renderer import render_graph_html
from visualization.book_generator import generate_book_html
from exceptions import GraphNotFoundError


def _open_in_browser(path: Path) -> None:
    """Open HTML file in browser, handling headless environments gracefully."""
    url = f"file://{path.absolute()}"
    browsers = [
        ("xdg-open", ["xdg-open", url]),
        ("gio", ["gio", "open", url]),
        ("wslview", ["wslview", url]),
        ("browser", None),  # fallback to webbrowser module
    ]
    for name, cmd in browsers:
        if cmd is None:
            try:
                webbrowser.open(url)
                return
            except Exception:
                continue
        try:
            subprocess.run(cmd, capture_output=True, timeout=5)
            return
        except (FileNotFoundError, subprocess.TimeoutExpired, Exception):
            continue
    print(f"  💡 无法自动打开浏览器，请手动访问: {url}")


def main():
    parser = argparse.ArgumentParser(description="知识图谱构建工具")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # build command
    build_parser = subparsers.add_parser("build", help="构建知识图谱")
    build_parser.add_argument("keyword", help="技术关键词")
    build_parser.add_argument("--view", action="store_true", help="构建后自动打开查看")

    # view command
    view_parser = subparsers.add_parser("view", help="查看现有知识图谱")
    view_parser.add_argument("keyword", help="技术关键词")

    # check command
    check_parser = subparsers.add_parser("check", help="检查并修复HTML中的Mermaid语法")
    check_parser.add_argument("html", type=Path, help="HTML文件路径")

    # expand command
    expand_parser = subparsers.add_parser("expand", help="扩展知识图谱")
    expand_parser.add_argument("keyword", help="技术关键词")
    expand_parser.add_argument("--node", help="指定要深挖的节点ID")
    expand_parser.add_argument("--book", action="store_true", help="展开为书籍")
    expand_parser.add_argument("--pdf", action="store_true", help="生成PDF格式书籍")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    agent = KnowledgeGraphAgent()

    if args.command == "build":
        asyncio.run(build_command(agent, args.keyword, args.view))
    elif args.command == "view":
        view_command(agent, args.keyword)
    elif args.command == "check":
        check_command(args.html)
    elif args.command == "expand":
        asyncio.run(expand_command(agent, args.keyword, args.node, args.book, args.pdf))


async def build_command(agent: KnowledgeGraphAgent, keyword: str, auto_view: bool):
    """Build a new knowledge graph."""
    print(f"🔍 开始构建知识图谱: {keyword}")

    print("  1/3 发现种子话题...")
    result = await agent.build(keyword)

    if result.get("error"):
        print(f"  ❌ 错误: {result['error']}")
        return

    kg = result.get("graph")
    if not kg:
        print("  ❌ 构建失败")
        return

    print(f"  ✅ 图谱构建完成: {kg.stats()['total_nodes']} 节点, {kg.stats()['total_edges']} 关系")

    # Render HTML
    output_dir = Path(config.GRAPH_OUTPUT_DIR) / keyword.replace("/", "_")
    output_dir.mkdir(parents=True, exist_ok=True)

    html_path = output_dir / "graph_viewer.html"
    render_graph_html(kg, html_path)
    print(f"  📊 视图已生成: {html_path}")

    if auto_view:
        _open_in_browser(html_path)


def view_command(agent: KnowledgeGraphAgent, keyword: str):
    """View an existing knowledge graph."""
    try:
        kg = agent.load(keyword)
        output_dir = Path(config.GRAPH_OUTPUT_DIR) / keyword.replace("/", "_")
        html_path = output_dir / "graph_viewer.html"

        render_graph_html(kg, html_path)
        print(f"  📊 视图已更新: {html_path}")

        _open_in_browser(html_path)
    except GraphNotFoundError:
        print(f"  ❌ 未找到关键词 '{keyword}' 的图谱。请先运行 'build' 命令。")
    except Exception as e:
        print(f"  ❌ 错误: {e}")


def check_command(html_path: Path):
    """Check and fix Mermaid syntax in HTML file (overwrites original)."""
    from visualization.mermaid_self_healer import MermaidSelfHealer

    if not html_path.exists():
        print(f"  ❌ 文件不存在: {html_path}")
        return

    print(f"🔍 检查并修复 Mermaid 语法: {html_path}")
    healer = MermaidSelfHealer()
    result = healer.heal_html(html_path, inplace=True)
    print(f"  ✅ 处理完成：{result['healed']} 已修复，{result['failed']} 回退到原文")
    print(f"  📄 文件已更新: {html_path}")


async def expand_command(agent: KnowledgeGraphAgent, keyword: str, node_id: str | None, to_book: bool, to_pdf: bool):
    """Expand the graph."""
    try:
        kg = agent.load(keyword)
    except GraphNotFoundError:
        print(f"  ❌ 未找到关键词 '{keyword}' 的图谱。请先运行 'build' 命令。")
        return

    if to_pdf:
        # PDF generation from debug chapters (sync, needs thread pool)
        from visualization.regenerate_book import load_chapters_from_debug, generate_outline_from_chapters
        keyword_dir = Path(config.BOOK_OUTPUT_DIR) / keyword.replace("/", "_")
        debug_chapters_dir = keyword_dir / "debug_chapters"
        chapters = load_chapters_from_debug(debug_chapters_dir)
        if not chapters:
            print(f"  ❌ 未找到debug_chapters或图谱数据")
            return
        outline = generate_outline_from_chapters(chapters)
        from visualization.book_generator import generate_book_pdf
        output_dir = Path(config.BOOK_OUTPUT_DIR)

        # Run sync PDF generation in thread pool to avoid asyncio loop conflict
        loop = asyncio.get_event_loop()
        pdf_path = await loop.run_in_executor(
            None, generate_book_pdf, outline, chapters, output_dir, keyword
        )
        print(f"  ✅ PDF已生成: {pdf_path}")

        # If --book also specified, generate HTML too
        if to_book:
            print(f"📚 开始将图谱展开为书籍...")
            from visualization.regenerate_book import regenerate_book_from_debug
            book_html_path = regenerate_book_from_debug(keyword)
            if book_html_path:
                print(f"  ✅ 书籍HTML已生成: {book_html_path}")

    elif to_book:
        print(f"📚 开始将图谱展开为书籍...")
        result = await agent.expand_all(kg)

        chapters = result.get("chapters", {})
        outline = result.get("outline", [])

        if chapters:
            output_dir = Path(config.BOOK_OUTPUT_DIR)
            book_html_path = generate_book_html(kg, outline, chapters, output_dir)
            print(f"  ✅ 书籍已生成: {book_html_path}")
            print(f"     已生成 {len(chapters)}/{len(outline)} 章")
        else:
            error = result.get('error', '未知错误')
            print(f"  ❌ 书籍生成失败: {error}")
            if not outline:
                print(f"     提示: 大纲生成可能失败了，请检查 LLM 服务是否正常运行")
    else:
        if not node_id:
            print("  ❌ 请指定要深挖的节点 ID (--node)")
            return

        print(f"🔍 深挖节点: {node_id}")
        result = await agent.expand_one(kg, node_id)

        if result.get("graph"):
            print(f"  ✅ 图谱已扩展: {result['graph'].stats()['total_nodes']} 节点")


if __name__ == "__main__":
    main()
