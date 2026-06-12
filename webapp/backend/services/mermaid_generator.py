"""Mermaid flowchart generator for pharmaceutical process flow diagrams.

Generates Mermaid `flowchart TD` (top-down) syntax from extracted process data.
The output can be rendered by Mermaid.js in the frontend.

Usage:
    from webapp.backend.services.mermaid_generator import generate_mermaid, verify_mermaid

    mermaid_text = generate_mermaid(process_data)
    verification = verify_mermaid(mermaid_text)
"""

import re
import logging

logger = logging.getLogger(__name__)


def _sanitize_label(text: str) -> str:
    """Sanitize text for use in Mermaid node labels.

    Escapes characters that have special meaning in Mermaid syntax.
    """
    if not text:
        return ""
    # Replace double quotes with single quotes (double quotes break Mermaid label syntax)
    text = text.replace('"', "'")
    # Replace # which can trigger Mermaid heading parsing
    text = text.replace("#", "No.")
    # Replace semicolons which act as statement terminators in Mermaid
    text = text.replace(";", ",")
    # Replace angle brackets that would be interpreted as HTML tags in some renderers
    text = text.replace("<", "(")
    text = text.replace(">", ")")
    # Replace curly braces used in Mermaid for special node shapes
    text = text.replace("{", "(")
    text = text.replace("}", ")")
    # Replace square brackets used for node shape syntax
    text = text.replace("[", "(")
    text = text.replace("]", ")")
    return text.strip()


def _format_params_label(params: dict, max_items: int = 4) -> str:
    """Format parameters dict into a multi-line Mermaid label using <br/>."""
    if not params:
        return ""
    items = list(params.items())[:max_items]
    lines = [f"{k}: {v}" for k, v in items]
    if len(params) > max_items:
        lines.append(f"외 {len(params) - max_items}건")
    return "<br/>".join(_sanitize_label(line) for line in lines)


def _format_materials_label(materials: list, max_items: int = 3) -> str:
    """Format materials list into a multi-line label."""
    if not materials:
        return ""
    items = materials[:max_items]
    lines = []
    for item in items:
        # Show material name only (drop the amount after the colon) to keep labels compact
        name = item.split(":")[0].strip() if ":" in item else item
        if len(name) > 15:
            name = name[:14] + "…"
        lines.append(_sanitize_label(name))
    if len(materials) > max_items:
        lines.append(f"외 {len(materials) - max_items}종")
    return "<br/>".join(lines)


def detect_loop_groups(steps: list) -> dict:
    """Detect which steps belong to loop/repeat groups.

    Strategies:
    1. Explicit loop_group field from Claude extraction.
    2. Pattern matching: (1)/(2), ①/②, 1차/2차 in step names.

    Returns:
        Dict mapping group_id (str) to list of step indices (0-based).
    """
    groups: dict = {}

    # Strategy 1: Use explicit loop_group field
    for i, step in enumerate(steps):
        group_id = step.get("loop_group")
        if group_id:
            groups.setdefault(str(group_id), []).append(i)

    if groups:
        return groups

    # Strategy 2: Pattern matching on step names.
    # Match suffixes like (1), ①, 1차, -1 attached to a common base name.
    name_pattern = re.compile(
        r'^(.+?)[\s\-]*(?:[\(（①②③④⑤]?\s*(\d+)\s*[\)）]?|[①②③④⑤])$'
    )
    # Also match Korean ordinals: 1차, 2차 / 1회, 2회
    ordinal_pattern = re.compile(r'^(.+?)[\s\-]*(\d+)\s*(?:차|회)\s*$')

    base_names: dict = {}

    for i, step in enumerate(steps):
        name = step.get("name", "")
        matched = False
        for pat in (name_pattern, ordinal_pattern):
            m = pat.match(name)
            if m:
                base = m.group(1).strip()
                base_names.setdefault(base, []).append(i)
                matched = True
                break
        # Also match circled numbers: ①②③ embedded anywhere
        if not matched:
            circled = re.sub(r'[①②③④⑤⑥⑦⑧⑨]', '', name).strip()
            if circled != name:
                base_names.setdefault(circled, []).append(i)

    # Only treat groups with 2+ steps as repeat loops
    group_counter = 1
    for base, indices in base_names.items():
        if len(indices) >= 2:
            groups[str(group_counter)] = sorted(indices)
            group_counter += 1

    return groups


def _detect_repeat_label(steps: list, group_indices: list) -> str:
    """Detect the repeat label for a loop group (e.g., '2회반복').

    The repeat count is determined by:
    1. Explicit 'N회반복' text in step names.
    2. Counting distinct iteration markers (①/②, -1/-2) across steps.
    3. Fallback: 2 (most common pharma case).
    """
    # Check step names for explicit repeat-count hints like "5회반복"
    for idx in group_indices:
        name = steps[idx].get("name", "")
        repeat_match = re.search(r'(\d+)\s*회\s*반복', name)
        if repeat_match:
            return f"{repeat_match.group(1)}회반복"

    # Count distinct iteration markers (①②③ or -① -② etc.)
    circled = {'①': 1, '②': 2, '③': 3, '④': 4, '⑤': 5, '⑥': 6, '⑦': 7, '⑧': 8, '⑨': 9}
    markers: set[int] = set()
    for idx in group_indices:
        name = steps[idx].get("name", "")
        for ch, num in circled.items():
            if ch in name:
                markers.add(num)
                break
        else:
            # Check (1), (2) suffix
            m = re.search(r'[\(（]\s*(\d+)\s*[\)）]', name)
            if m:
                markers.add(int(m.group(1)))

    if len(markers) >= 2:
        return f"{max(markers)}회반복"

    # Fallback: assume 2 repeats (most common in pharma)
    return "2회반복"


def generate_mermaid(process_data: dict) -> str:
    """Generate Mermaid flowchart TD syntax from process data.

    Args:
        process_data: Extracted process data dict with steps[], materials[], etc.

    Returns:
        Mermaid flowchart text string.
    """
    steps = process_data.get("steps", [])
    if not steps:
        return 'flowchart TD\n    EMPTY["공정 데이터 없음"]'

    lines = ["flowchart TD"]

    # ── Style definitions ──────────────────────────────────────────────────────
    lines.append("")
    lines.append("    %% Style definitions")
    lines.append(
        "    classDef stepNode fill:#fff,stroke:#333,stroke-width:2px,"
        "font-weight:bold,color:#333"
    )
    lines.append(
        "    classDef paramNode fill:#FFFDE7,stroke:#FBC02D,stroke-width:1px,"
        "font-size:12px,color:#555"
    )
    lines.append(
        "    classDef materialNode fill:#E3F2FD,stroke:#1976D2,stroke-width:1px,"
        "font-size:12px,color:#333"
    )
    lines.append(
        "    classDef controlNode fill:#FFF3E0,stroke:#E65100,stroke-width:1px,"
        "font-size:11px,color:#555"
    )
    lines.append(
        "    classDef outputNode fill:#E8F5E9,stroke:#388E3C,stroke-width:2px,"
        "font-weight:bold,color:#333"
    )
    lines.append("")

    # ── Loop/repeat group detection ────────────────────────────────────────────
    loop_groups = detect_loop_groups(steps)

    # Invert to: step_index -> group_id
    step_to_group: dict = {}
    for gid, indices in loop_groups.items():
        for idx in indices:
            step_to_group[idx] = gid

    # Track which groups we have already opened so we don't open them twice
    opened_groups: set = set()

    # ── Main process flow ──────────────────────────────────────────────────────
    lines.append("    %% Process flow")

    for i, step in enumerate(steps):
        node_id = f"S{i + 1}"
        step_name = _sanitize_label(step.get("name", f"공정 {i + 1}"))
        equipment = step.get("equipment", "")
        params = step.get("parameters", {}) or {}
        materials_in = step.get("materials_in", []) or []
        controls = step.get("controls", []) or []

        # ── Open subgraph for loop group ───────────────────────────────────────
        group_id = step_to_group.get(i)
        if group_id and group_id not in opened_groups:
            group_indices = loop_groups[group_id]
            repeat_label = _detect_repeat_label(steps, group_indices)
            lines.append(f'    subgraph loop{group_id} ["{repeat_label}"]')
            lines.append("    direction TD")
            opened_groups.add(group_id)

        # ── Step node (rectangle) ──────────────────────────────────────────────
        lines.append(f'    {node_id}["{step_name}"]')
        lines.append(f"    class {node_id} stepNode")

        # ── Equipment + parameters annotation (dotted link, right side) ────────
        if equipment or params:
            ann_id = f"{node_id}_ann"
            ann_parts = []
            if equipment:
                ann_parts.append(_sanitize_label(equipment))
            if params:
                param_str = _format_params_label(params)
                if param_str:
                    ann_parts.append(param_str)
            ann_label = "<br/>".join(ann_parts)
            lines.append(f'    {ann_id}["{ann_label}"]')
            lines.append(f"    class {ann_id} paramNode")
            lines.append(f"    {node_id} -.- {ann_id}")

        # ── Materials input (rounded rectangle, left side) ─────────────────────
        if materials_in:
            mat_id = f"{node_id}_mat"
            mat_label = _format_materials_label(materials_in)
            lines.append(f'    {mat_id}("{mat_label}")')
            lines.append(f"    class {mat_id} materialNode")
            lines.append(f"    {mat_id} --> {node_id}")

        # ── IPC / control checks (parallelogram) ───────────────────────────────
        if controls:
            ctrl_id = f"{node_id}_ctrl"
            ctrl_lines = [_sanitize_label(c) for c in controls[:3]]
            ctrl_label = "<br/>".join(ctrl_lines)
            lines.append(f'    {ctrl_id}[/"{ctrl_label}"/]')
            lines.append(f"    class {ctrl_id} controlNode")
            lines.append(f"    {node_id} -.- {ctrl_id}")

        # ── Close subgraph when we reach its last step ─────────────────────────
        if group_id:
            group_indices = loop_groups[group_id]
            if i == group_indices[-1]:
                lines.append("    end")

        # ── Arrow to next step ─────────────────────────────────────────────────
        if i < len(steps) - 1:
            next_id = f"S{i + 2}"
            lines.append(f"    {node_id} --> {next_id}")

    # ── Final output node (stadium/pill shape) ─────────────────────────────────
    last_step = steps[-1]
    output_name = last_step.get("materials_out") or "반제품"
    output_name = _sanitize_label(str(output_name))

    lines.append("")
    lines.append(f'    OUTPUT(["{output_name}"])')
    lines.append("    class OUTPUT outputNode")
    lines.append(f"    S{len(steps)} --> OUTPUT")

    return "\n".join(lines)


def verify_mermaid(mermaid_text: str) -> dict:
    """Basic verification of generated Mermaid text.

    Returns:
        Dict with verification results:
        - valid: bool
        - node_count: int
        - has_subgraphs: bool
        - has_styles: bool
        - arrow_count: int
        - issues: list[str]
    """
    issues = []

    if not mermaid_text:
        return {
            "valid": False,
            "node_count": 0,
            "has_subgraphs": False,
            "has_styles": False,
            "arrow_count": 0,
            "issues": ["Empty Mermaid text"],
        }

    # Check flowchart declaration
    if not mermaid_text.strip().startswith("flowchart"):
        issues.append("Missing 'flowchart' declaration")

    # Count unique node IDs (pattern: WORD[ or WORD( at the start of an indented line)
    node_pattern = re.compile(r'^\s+(\w+)[\[\(]', re.MULTILINE)
    raw_nodes = node_pattern.findall(mermaid_text)
    # Exclude Mermaid keywords that match the pattern
    _keywords = {"classDef", "class", "direction", "subgraph", "end"}
    unique_nodes = {n for n in raw_nodes if n not in _keywords}
    node_count = len(unique_nodes)

    if node_count == 0:
        issues.append("No nodes found")

    # Check for subgraphs
    has_subgraphs = "subgraph" in mermaid_text

    # Check for style definitions
    has_styles = "classDef" in mermaid_text

    # Check balanced subgraphs (each subgraph must have a matching end)
    subgraph_opens = mermaid_text.count("subgraph ")
    subgraph_closes = len(re.findall(r'^\s+end\s*$', mermaid_text, re.MULTILINE))
    if subgraph_opens != subgraph_closes:
        issues.append(
            f"Unbalanced subgraphs: {subgraph_opens} opens, {subgraph_closes} closes"
        )

    # Check arrows exist
    arrow_count = len(re.findall(r'-->', mermaid_text))
    if arrow_count == 0:
        issues.append("No arrows (-->) found")

    # Check for unclosed double-quote strings (very rough heuristic)
    for lineno, line in enumerate(mermaid_text.splitlines(), start=1):
        stripped = line.strip()
        # Skip comments and keyword lines
        if stripped.startswith("%%") or stripped.startswith("classDef"):
            continue
        # Count unescaped double quotes — should be even
        quote_count = stripped.count('"')
        if quote_count % 2 != 0:
            issues.append(f"Odd number of double-quotes on line {lineno}: {stripped!r}")

    return {
        "valid": len(issues) == 0,
        "node_count": node_count,
        "has_subgraphs": has_subgraphs,
        "has_styles": has_styles,
        "arrow_count": arrow_count,
        "issues": issues,
    }
