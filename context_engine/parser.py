"""Parser for ObjectGraph (.og) files with typed nodes, facets, and edges."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

NODE_HEADER_RE = re.compile(r"^::node\[(?P<attrs>[^\]]+)\]\s*$")
EDGE_RE = re.compile(r"^->\[:(?P<rel>[a-zA-Z0-9_-]+)\]\s+(?P<target>[a-zA-Z0-9_-]+)\s*$")
ATTR_RE = re.compile(r"([a-zA-Z0-9_-]+)=([^\s\]]+)")


@dataclass
class OGNode:
    id: str
    node_type: str
    entry: bool = False
    facets: dict[str, str] = field(default_factory=dict)
    dense: str = ""
    routes: list[str] = field(default_factory=list)
    tests: list[str] = field(default_factory=list)
    body_sections: dict[str, str] = field(default_factory=dict)
    requires: list[str] = field(default_factory=list)
    source_file: str = ""

    @property
    def full_text(self) -> str:
        parts = [f"[{self.id} | type={self.node_type}]"]
        if self.dense:
            parts.append(f"Summary: {self.dense}")
        for section, content in self.body_sections.items():
            if content.strip():
                parts.append(f"{section.capitalize()}:\n{content.strip()}")
        return "\n".join(parts)

    @property
    def searchable_text(self) -> str:
        chunks = [
            self.id.replace("-", " "),
            self.node_type,
            self.dense.replace("|", " "),
            " ".join(self.routes),
            " ".join(self.tests),
            " ".join(self.body_sections.values()),
        ]
        return " ".join(c for c in chunks if c).strip()

    @property
    def approx_tokens(self) -> int:
        return max(1, len(self.full_text) // 4)


@dataclass
class OGDocument:
    title: str
    version: str
    source_file: str
    nodes: dict[str, OGNode] = field(default_factory=dict)


def _parse_attrs(attr_str: str) -> tuple[str, str, bool, dict[str, str]]:
    attrs = dict(ATTR_RE.findall(attr_str))
    node_id = attrs.get("id", "").strip()
    node_type = attrs.get("type", "concept").strip()
    entry = attrs.get("entry", "false").lower() == "true"
    facets: dict[str, str] = {}
    if "facets" in attrs:
        for pair in attrs["facets"].split(","):
            if ":" in pair:
                k, v = pair.split(":", 1)
                facets[k.strip().lower()] = v.strip()
    return node_id, node_type, entry, facets


def parse_og_file(path: str | Path) -> OGDocument:
    """Parse a single .og file into an OGDocument."""
    file_path = Path(path)
    lines = file_path.read_text(encoding="utf-8").splitlines()

    title = file_path.stem
    version = "1.0"
    nodes: dict[str, OGNode] = {}

    in_meta = False
    current_node: OGNode | None = None
    current_section: str | None = None
    section_buffer: list[str] = []

    def _flush_section() -> None:
        nonlocal section_buffer
        if current_node is None or current_section is None:
            section_buffer = []
            return
        text = "\n".join(section_buffer).strip()
        if current_section == "dense":
            current_node.dense = text
        elif current_section == "route":
            current_node.routes = [ln.strip() for ln in section_buffer if ln.strip()]
        elif current_section == "tests":
            current_node.tests = [ln.strip() for ln in section_buffer if ln.strip()]
        elif current_section == "edges":
            for ln in section_buffer:
                m = EDGE_RE.match(ln.strip())
                if m and m.group("rel") == "requires":
                    current_node.requires.append(m.group("target"))
        else:
            current_node.body_sections[current_section] = text
        section_buffer = []

    for raw_line in lines:
        line = raw_line.rstrip()
        stripped = line.strip()

        if stripped == "::meta":
            in_meta = True
            continue

        if stripped == "::end":
            if in_meta:
                in_meta = False
            elif current_node is not None:
                _flush_section()
                nodes[current_node.id] = current_node
                current_node = None
                current_section = None
            continue

        if in_meta:
            if ":" in stripped:
                k, v = stripped.split(":", 1)
                if k.strip().lower() == "title":
                    title = v.strip()
                elif k.strip().lower() == "version":
                    version = v.strip()
            continue

        node_match = NODE_HEADER_RE.match(stripped)
        if node_match:
            node_id, node_type, entry, facets = _parse_attrs(node_match.group("attrs"))
            current_node = OGNode(
                id=node_id,
                node_type=node_type,
                entry=entry,
                facets=facets,
                source_file=file_path.name,
            )
            current_section = None
            section_buffer = []
            continue

        if current_node is not None and stripped.startswith("::"):
            _flush_section()
            current_section = stripped[2:].strip().lower()
            continue

        if current_node is not None and current_section is not None:
            section_buffer.append(line)

    return OGDocument(title=title, version=version, source_file=file_path.name, nodes=nodes)


def parse_og_directory(directory: str | Path) -> dict[str, OGNode]:
    """Load all .og files in a directory into a flat node map keyed by node ID."""
    dir_path = Path(directory)
    all_nodes: dict[str, OGNode] = {}
    for og_file in sorted(dir_path.glob("*.og")):
        doc = parse_og_file(og_file)
        all_nodes.update(doc.nodes)
    return all_nodes
