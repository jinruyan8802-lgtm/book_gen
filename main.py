"""Main CLI for knowledge graph builder."""
import argparse
import asyncio
import sys
from pathlib import Path

# Add parent dir to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import config
from pipeline.agent import KnowledgeGraphAgent
from visualization.book_generator import generate_book_html
from visualization.html_to_pdf import html_to_pdf_with_outline
from exceptions import GraphNotFoundError


def main():
    parser = argparse.ArgumentParser(description="知识图谱构建工具")
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # build command
    build_parser = subparsers.add_parser("build", help="构建知识图谱")
    build_parser.add_argument("keyword", help="技术关键词")

    # check command
    check_parser = subparsers.add_parser("check", help="检查并修复HTML中的Mermaid语法")
    check_parser.add_argument("html", type=Path, help="HTML文件路径")

    # expand command
    expand_parser = subparsers.add_parser("expand", help="扩展知识图谱")
    expand_parser.add_argument("keyword", help="技术关键词")
    expand_parser.add_argument("--node", help="指定要深挖的节点ID")
    expand_parser.add_argument("--book", action="store_true", help="展开为书籍并生成PDF")
    expand_parser.add_argument("--rawpdf", action="store_true", help="生成PDF格式书籍")
    expand_parser.add_argument("--mdpdf", action="store_true", help="生成Markdown后直接转为PDF（不经过HTML）")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    agent = KnowledgeGraphAgent()

    if args.command == "build":
        asyncio.run(build_command(agent, args.keyword))
    elif args.command == "check":
        check_command(args.html)
    elif args.command == "expand":
        asyncio.run(expand_command(agent, args.keyword, args.node, args.book, args.rawpdf, args.mdpdf))


async def build_command(agent: KnowledgeGraphAgent, keyword: str):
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


async def expand_command(agent: KnowledgeGraphAgent, keyword: str, node_id: str | None, to_book: bool, to_rawpdf: bool, to_mdpdf: bool):
    """Expand the graph."""
    try:
        kg = agent.load(keyword)
    except GraphNotFoundError:
        print(f"  ❌ 未找到关键词 '{keyword}' 的图谱。请先运行 'build' 命令。")
        return

    if to_rawpdf:
        print(f"  ❌ PDF生成需要先有书籍内容，请先使用 --book 生成书籍")
        return

    if to_mdpdf:
        print(f"📚 开始将图谱展开为书籍 (Markdown→PDF)...")
        result = await agent.expand_all(kg)

        chapters = result.get("chapters", {})
        outline = result.get("outline", [])

        if chapters:
            output_dir = Path(config.BOOK_OUTPUT_DIR)
            from visualization.book_generator import generate_book_markdown, markdown_to_pdf

            print(f"  ✅ 章节内容已生成 ({len(chapters)}/{len(outline)}章)")

            md_path, full_md = generate_book_markdown(outline, chapters, output_dir, kg.keyword)
            print(f"  ✅ Markdown已生成: {md_path}")

            pdf_path = markdown_to_pdf(full_md, output_dir, kg.keyword)
            print(f"  ✅ PDF已生成: {pdf_path}")
        else:
            error = result.get('error', '未知错误')
            print(f"  ❌ 书籍生成失败: {error}")
            if not outline:
                print(f"     提示: 大纲生成可能失败了，请检查 LLM 服务是否正常运行")
        return

    elif to_book:
        print(f"📚 开始将图谱展开为书籍...")
        result = await agent.expand_all(kg)

        chapters = result.get("chapters", {})
        outline = result.get("outline", [])

        if chapters:
            output_dir = Path(config.BOOK_OUTPUT_DIR)
            interview_chapter = result.get("interview_chapter", "")
            book_html_path = generate_book_html(kg, outline, chapters, output_dir, interview_chapter)
            print(f"  ✅ 书籍已生成: {book_html_path}")
            print(f"     已生成 {len(chapters)}/{len(outline)} 章")

            # Convert HTML to PDF in a separate thread to avoid event loop issues
            print(f"  📄 正在转换为PDF...")
            import threading
            pdf_result_holder = [None]
            def generate_pdf():
                pdf_path = book_html_path.with_suffix(".pdf")
                pdf_result_holder[0] = (pdf_path, html_to_pdf_with_outline(book_html_path, pdf_path))
            t = threading.Thread(target=generate_pdf)
            t.start()
            t.join()
            pdf_path, pdf_result = pdf_result_holder[0]
            print(f"  ✅ PDF已生成: {pdf_path}")
            print(f"     共 {pdf_result['pages']} 页, {len(pdf_result['outline'])} 个书签")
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
