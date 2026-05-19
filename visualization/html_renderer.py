"""HTML graph renderer."""
from pathlib import Path

from graph.models import KnowledgeGraph, NodeCategory, RelationshipType
from graph.networkx_helpers import topological_layers, find_ancestors, find_descendants


def render_graph_html(kg: KnowledgeGraph, output_path: Path) -> None:
    """Render the knowledge graph as an interactive HTML file."""

    # Group nodes by category
    categories: dict[str, list] = {}
    for node in kg.nodes:
        cat = node.category.value if hasattr(node.category, 'value') else node.category
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(node)

    # Build mermaid graph
    mermaid_lines = ["graph TD"]

    # Add category subgraphs
    for cat, nodes in categories.items():
        # Always quote subgraph names - Chinese chars and spaces need quoting in Mermaid
        safe_cat = cat.replace(" ", "_")
        mermaid_lines.append(f'    subgraph "{safe_cat}"')
        for node in nodes:
            # Escape problematic characters in node name
            safe_name = node.name.replace('"', "'").replace('\\', '\\\\')
            mermaid_lines.append(f'        {node.id}["{safe_name}"]')
        mermaid_lines.append("    end")

    # Add edges
    for edge in kg.edges:
        rel_symbol = {
            RelationshipType.DEPENDS_ON: "-->",
            RelationshipType.RELATED_TO: "---",
            RelationshipType.EVOLVED_FROM: "-.->",
            RelationshipType.ALTERNATIVE_TO: "-.->",
            RelationshipType.IMPLEMENTS: "-->"
        }.get(edge.rel_type, "---")

        reason = (edge.reason or "").replace('"', "'").replace('\\', '\\\\').replace('\n', ' ').replace('\r', '')
        source_id = edge.source.replace('"', "'").replace('\\', '\\\\')
        target_id = edge.target.replace('"', "'").replace('\\', '\\\\')
        mermaid_lines.append(f"    {source_id} {rel_symbol} |\"{reason}\"| {target_id}")

    mermaid_graph = "\n".join(mermaid_lines)

    # Build node details JSON
    import json
    node_details = {}
    for node in kg.nodes:
        # Find connections
        outgoing = [(e.target, e.rel_type.value if hasattr(e.rel_type, 'value') else e.rel_type)
                    for e in kg.edges if e.source == node.id]
        incoming = [(e.source, e.rel_type.value if hasattr(e.rel_type, 'value') else e.rel_type)
                    for e in kg.edges if e.target == node.id]

        sources = [{"title": s.title, "url": s.url} for s in node.sources[:3]]

        node_details[node.id] = {
            "name": node.name,
            "category": node.category.value if hasattr(node.category, 'value') else node.category,
            "description": node.description,
            "outgoing": outgoing,
            "incoming": incoming,
            "sources": sources,
            "layer": node.layer
        }

    node_details_json = json.dumps(node_details, ensure_ascii=False)

    # History timeline
    history_html = ""
    if kg.history:
        history_items = []
        for h in kg.history[:10]:
            year = h.year if hasattr(h, 'year') else h.get('year', '')
            event = h.event if hasattr(h, 'event') else h.get('event', '')
            desc = h.description if hasattr(h, 'description') else h.get('description', '')
            history_items.append(f'<li><strong>{year}</strong>: {event}<br/><em>{desc}</em></li>')
        history_html = f"<ul>{''.join(history_items)}</ul>"

    # Latest developments
    latest_html = ""
    if kg.latest_node_ids:
        latest_names = []
        for nid in kg.latest_node_ids:
            node = kg.get_node(nid)
            if node:
                latest_names.append(f'<span class="node-badge">{node.name}</span>')
        latest_html = "<div class='latest-nodes'>" + " ".join(latest_names) + "</div>"

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>知识图谱: {kg.keyword}</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.6/dist/mermaid.min.js"></script>
<style>
:root {{
    --bg: #0f172a;
    --surface: #1e293b;
    --border: #334155;
    --text: #e2e8f0;
    --text-muted: #94a3b8;
    --accent: #38bdf8;
    --accent-hover: #0ea5e9;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        background: var(--bg); color: var(--text); min-height: 100vh; }}
.header {{ padding: 2rem; border-bottom: 1px solid var(--border); }}
.header h1 {{ font-size: 1.75rem; margin-bottom: 0.5rem; }}
.header .meta {{ color: var(--text-muted); font-size: 0.875rem; }}
.main {{ display: flex; min-height: calc(100vh - 80px); }}
.sidebar {{ width: 320px; border-right: 1px solid var(--border); padding: 1.5rem; overflow-y: auto; }}
.content {{ flex: 1; padding: 1.5rem; overflow: auto; }}
.mermaid {{ background: var(--surface); border-radius: 8px; padding: 1rem; margin-bottom: 1.5rem; }}
.node-detail {{ display: none; background: var(--surface); border-radius: 8px; padding: 1.5rem; }}
.node-detail.active {{ display: block; }}
.node-detail h3 {{ font-size: 1.25rem; margin-bottom: 0.75rem; }}
.badge {{ display: inline-block; padding: 0.25rem 0.5rem; border-radius: 4px;
          background: var(--accent); color: #000; font-size: 0.75rem; font-weight: 600; margin-bottom: 1rem; }}
.connections {{ margin: 1rem 0; }}
.connections h4 {{ font-size: 0.875rem; color: var(--text-muted); margin-bottom: 0.5rem; }}
.connections ul {{ list-style: none; }}
.connections li {{ padding: 0.5rem 0; border-bottom: 1px solid var(--border); font-size: 0.875rem; }}
.actions {{ display: flex; gap: 0.5rem; margin-top: 1rem; }}
.btn {{ padding: 0.5rem 1rem; border: none; border-radius: 4px; cursor: pointer;
       font-size: 0.875rem; transition: opacity 0.2s; }}
.btn:hover {{ opacity: 0.8; }}
.btn-primary {{ background: var(--accent); color: #000; }}
.btn-secondary {{ background: var(--border); color: var(--text); }}
.stats {{ display: grid; grid-template-columns: 1fr 1fr; gap: 0.75rem; margin-bottom: 1.5rem; }}
.stat {{ background: var(--surface); padding: 0.75rem; border-radius: 6px; }}
.stat-value {{ font-size: 1.5rem; font-weight: 600; color: var(--accent); }}
.stat-label {{ font-size: 0.75rem; color: var(--text-muted); }}
.history ul {{ list-style: none; }}
.history li {{ padding: 0.75rem 0; border-bottom: 1px solid var(--border); }}
.history strong {{ color: var(--accent); }}
.latest-nodes {{ display: flex; flex-wrap: wrap; gap: 0.5rem; }}
.node-badge {{ background: var(--surface); padding: 0.5rem 0.75rem; border-radius: 4px;
               border: 1px solid var(--accent); font-size: 0.875rem; }}
.section {{ margin-bottom: 2rem; }}
.section h2 {{ font-size: 1.125rem; margin-bottom: 1rem; color: var(--accent); }}
</style>
</head>
<body>
<div class="header">
    <h1>📚 知识图谱: {kg.keyword}</h1>
    <div class="meta">节点: {kg.stats()['total_nodes']} | 关系: {kg.stats()['total_edges']} | 生成时间: {kg.generated_at[:10] if kg.generated_at else 'N/A'}</div>
</div>
<div class="main">
    <div class="sidebar">
        <div class="stats">
            <div class="stat"><div class="stat-value">{kg.stats()['total_nodes']}</div><div class="stat-label">节点</div></div>
            <div class="stat"><div class="stat-value">{kg.stats()['total_edges']}</div><div class="stat-label">关系</div></div>
        </div>

        <div class="section">
            <h2>📊 分类统计</h2>
            <div id="category-list"></div>
        </div>

        <div class="section">
            <h2>🕐 发展历史</h2>
            <div class="history">{history_html or '<p style="color:var(--text-muted)">暂无历史数据</p>'}</div>
        </div>

        <div class="section">
            <h2>🆕 最新发展</h2>
            {latest_html or '<p style="color:var(--text-muted)">暂无最新发展数据</p>'}
        </div>
    </div>

    <div class="content">
        <div class="mermaid">
{mermaid_graph}
        </div>

        <div class="node-detail" id="node-detail">
            <h3 id="detail-title"></h3>
            <span class="badge" id="detail-category"></span>
            <p id="detail-desc"></p>
            <div class="connections" id="detail-connections"></div>
            <div class="actions">
                <button class="btn btn-primary" onclick="expandNode()">深挖此方向</button>
                <button class="btn btn-secondary" onclick="closeDetail()">关闭</button>
            </div>
        </div>
    </div>
</div>

<script>
mermaid.initialize({{ startOnLoad: true, theme: 'dark', securityLevel: 'loose' }});

const nodeDetails = {node_details_json};
const keyword = "{kg.keyword}";

function showNode(nodeId) {{
    const detail = document.getElementById('node-detail');
    const node = nodeDetails[nodeId];
    if (!node) return;

    document.getElementById('detail-title').textContent = node.name;
    document.getElementById('detail-category').textContent = node.category;
    document.getElementById('detail-desc').textContent = node.description || '暂无描述';

    const connDiv = document.getElementById('detail-connections');
    let connHtml = '';

    if (node.incoming.length > 0) {{
        connHtml += '<h4>前置依赖</h4><ul>';
        node.incoming.forEach(([id, rel]) => {{
            connHtml += `<li><a href="#" onclick="showNode('{{id}}');return false;">{{id}}</a> - {{rel}}</li>`;
        }});
        connHtml += '</ul>';
    }}

    if (node.outgoing.length > 0) {{
        connHtml += '<h4>相关话题</h4><ul>';
        node.outgoing.forEach(([id, rel]) => {{
            connHtml += `<li><a href="#" onclick="showNode('{{id}}');return false;">{{id}}</a> - {{rel}}</li>`;
        }});
        connHtml += '</ul>';
    }}

    connDiv.innerHTML = connHtml || '<p style="color:var(--text-muted)">无连接</p>';
    detail.classList.add('active');
    window.selectedNodeId = nodeId;
}}

function closeDetail() {{
    document.getElementById('node-detail').classList.remove('active');
}}

function expandNode() {{
    if (window.selectedNodeId) {{
        window.location.href = `?action=expand&keyword=${{keyword}}&node=${{window.selectedNodeId}}`;
    }}
}}

// Show category stats
const categories = {json.dumps(kg.stats()['categories'], ensure_ascii=False)};
const catList = document.getElementById('category-list');
Object.entries(categories).forEach(([cat, count]) => {{
    catList.innerHTML += `<div style="display:flex;justify-content:space-between;padding:0.5rem 0;border-bottom:1px solid var(--border)">
        <span>${{cat}}</span><span style="color:var(--accent)">${{count}}</span></div>`;
}});

// Make nodes clickable
document.querySelectorAll('.nodeDetail').forEach(el => {{
    el.style.cursor = 'pointer';
}});
</script>
</body>
</html>"""

    output_path.write_text(html, encoding="utf-8")