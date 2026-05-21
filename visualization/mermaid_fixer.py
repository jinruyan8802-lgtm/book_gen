"""Mermaid syntax fixer - extracted and testable."""
import re
import logging

logger = logging.getLogger(__name__)


class MermaidFixer:
    """Fixes common LLM-generated Mermaid syntax errors."""

    def __init__(self, *, strict: bool = True):
        self.strict = strict

    def fix(self, code: str) -> str:
        """Apply all Mermaid syntax fixes to input code."""
        if not code or not code.strip():
            return code

        code = code.strip()

        # Normalize newlines - keep max 2 consecutive
        code = re.sub(r'\n{3,}', '\n\n', code)

        # Strip trailing whitespace from each line
        code = '\n'.join(line.rstrip() for line in code.split('\n'))

        # Fix mindmap root FIRST: root((text\nmore)) -> root((text more))
        # This must happen before parentheses fix since newlines in ()
        # get joined, then parentheses fix incorrectly matches
        code = self._fix_mindmap_root(code)

        # Fix edge labels split across lines: -->|label\nmore| -->
        code = self._fix_edge_label_splits(code)

        # Fix newlines inside node labels
        code = self._fix_newlines_in_brackets(code)

        # Fix parentheses used as node label containers: B(中文) -> B[中文]
        code = self._fix_parentheses_as_labels(code)

        # Fix string concatenation in node labels: ["a" + "b"] -> ["a b"]
        code = self._fix_string_concat(code)

        # Fix style node IDs with Chinese characters
        code = self._fix_style_node_ids(code)

        # Fix pie chart with 3-part syntax
        code = self._fix_pie_three_parts(code)

        return code

    def _fix_edge_label_splits(self, code: str) -> str:
        """Fix edge labels that got split across lines."""
        lines = code.split('\n')
        fixed_lines = []
        i = 0
        while i < len(lines):
            line = lines[i]
            # Check if line has opening edge label -->| without closing |
            if '-->|' in line:
                after_arrow = line.split('-->|', 1)[1]
                if '|' not in after_arrow:  # opening but no closing
                    if i + 1 < len(lines):
                        next_line = lines[i + 1].strip()
                        # Look for closing | followed by edge operator: text| --> edge_op
                        m = re.search(r'([^|]+)\|(\s*-->|\s*-\.->|\s*==>)', next_line)
                        if m:
                            label_content = m.group(1).strip()
                            edge_op = m.group(2)
                            after_op = next_line[m.end():].strip()
                            # Reconstruct: A -->|label content| edge_op B
                            line = line.rstrip() + ' ' + label_content + '|' + edge_op + ' ' + after_op
                            logger.debug(f"Fixed split edge label: {line[:50]}...")
                            i += 1
            fixed_lines.append(line)
            i += 1
        return '\n'.join(fixed_lines)

    def _fix_newlines_in_brackets(self, code: str) -> str:
        """Fix newlines inside node labels: [a\nb] -> [a b]."""

        def fix_brackets(m):
            before, after = m.group(1), m.group(2)
            # Preserve spacing if already intentional
            if after and after[0] in ' \t':
                return m.group(0)
            # Skip if it looks like a flowchart decision
            if after and re.match(r'^[\s]*[+\-]', after):
                return m.group(0)
            # Skip if after looks like flowchart operators
            if after and after.lstrip().startswith('('):
                stripped = after.lstrip()
                if len(stripped) > 1 and (re.search(r'[一-鿿]', stripped) or stripped[1].isalpha()):
                    pass
                else:
                    return m.group(0)
            return '[' + before + ' ' + after + ']'

        def fix_braces(m):
            before, after = m.group(1), m.group(2)
            if after and (after[0] in ' \t' or re.match(r'^[\s]*(class|void|int|string|public|private|\+|\-)', after, re.I)):
                return m.group(0)
            if after and re.match(r'^[\s]*\(', after):
                return m.group(0)
            return '{' + before + ' ' + after + '}'

        code = re.sub(r'\[([^\]]*)\n([^\]]*)\]', fix_brackets, code)
        code = re.sub(r'\{([^}]*)\n([^}]*)\}', fix_braces, code)
        return code

    def _fix_parentheses_as_labels(self, code: str) -> str:
        """Fix B(text) -> B[text] where parentheses were used as node label containers."""
        # Mermaid interprets (text) after node ID as edge label, not node label
        # Only fix if NOT followed by an edge operator OR a closing )
        return re.sub(
            r'(\w)\(([^)]+)\)(?!\s*-->|\s*---|\s*-\.->|\s*<-->|\s*==>|\s*-.->|\s*\))',
            r'\1[\2]',
            code
        )

    def _fix_string_concat(self, code: str) -> str:
        """Fix "a" + "b" -> "a b" in node labels."""
        code = re.sub(r'\["([^"]+)"\s*\+\s*"([^"]+)"\]', r'["\1 \2"]', code)
        code = re.sub(r'\["([^"]+)"\s*\+\s*\'([^\']+)\'\]', r'["\1 \2"]', code)
        return code

    def _fix_style_node_ids(self, code: str) -> str:
        """Remove Chinese characters from node IDs in style statements.

        Mermaid style syntax is 'style <nodeId> fill:...'.
        Chinese in node ID causes parse errors. Strip Chinese chars.
        Skip if stripping leaves empty or single-char ID.
        """
        lines = code.split('\n')
        result = []
        for line in lines:
            m = re.search(r'(style\s+.+?\bfill:[^:]+:[^:]+)', line)
            if m:
                style_part = m.group(1)
                # style_part looks like 'style NodeID fill:color:stroke'
                # Find 'style ' and ' fill:' positions
                style_kw_end = style_part.index('style ') + 6
                fill_start = style_part.index(' fill:')
                node_id = style_part[style_kw_end:fill_start]
                clean = re.sub(r'[一-鿿]+', '', node_id).strip()
                if len(clean) >= 2:
                    result.append('style ' + clean + ' fill:' + style_part[fill_start + 6:])
                # else: skip (don't append line)
            else:
                result.append(line)
        return '\n'.join(result)

    def _fix_pie_three_parts(self, code: str) -> str:
        """Fix pie chart with 3-part lines: "label" : value : description.

        Mermaid pie syntax only supports "label" : value pairs.
        Merge description into label: "label (description)" : value.
        """
        def fix_line(m):
            label = m.group(1)
            value = m.group(2)
            desc = m.group(3).strip()
            return f'"{label} ({desc})" : {value}'
        return re.sub(r'"([^"]+)"\s*:\s*(\d+)\s*:\s*([^\n]+)', fix_line, code)

    def _fix_mindmap_root(self, code: str) -> str:
        """Fix root[(text)] -> root((text)) for mindmap root nodes.

        Also handles newlines inside root((text\nmore)) by joining them first.
        """
        # First, fix newlines inside root((text\nmore)) -> root((text more))
        code = re.sub(r'root\(\(([^)]*)\s*\n\s*([^)]*)\)\)', r'root((\1 \2))', code)
        # Then fix the standard root[(text)] -> root((text)) pattern
        # Handle both ]) and )] orderings - try )] first (more specific)
        code = re.sub(r'root\[\(([^)]+)\)\]', r'root((\1))', code)
        code = re.sub(r'root\[\(([^)]+)\]\)', r'root((\1))', code)
        return code

    def validate(self, code: str) -> tuple[bool, str | None]:
        """Validate fixed Mermaid code using mermaid.parse if available."""
        try:
            import mermaid
            result = mermaid.parse(code, html_id="test")
            return True, None
        except ImportError:
            logger.warning("mermaid-js not installed, skipping validation")
            return True, None
        except Exception as e:
            return False, str(e)