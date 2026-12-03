"""Graphviz DOT coordinate extractor and BFS fallback layout for interactive Petri nets."""

from __future__ import annotations

import json
import shutil
import subprocess
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

NodeType = Literal["place", "transition", "silent_transition"]

_PLACE_SIZE = 54.0
_SILENT_WIDTH = 28.0
_SILENT_HEIGHT = 56.0
_TRANSITION_MIN_WIDTH = 148.0
_TRANSITION_HEIGHT = 56.0
_DOT_SCALE = 1.25


@dataclass(frozen=True)
class LayoutNode:
    """Positioned Petri net node ready for rendering in QGraphicsScene."""

    node_id: str
    pm4py_name: str
    node_type: NodeType
    label: str
    x: float
    y: float
    width: float
    height: float
    initial_tokens: int = 0
    final_tokens: int = 0
    frequency: int = 0


@dataclass(frozen=True)
class LayoutEdge:
    """Directed arc connecting two LayoutNode IDs."""

    source_id: str
    target_id: str
    weight: int = 1


@dataclass(frozen=True)
class PetriGraphLayout:
    """Complete pure-Python layout graph for an interactive Petri net canvas."""

    nodes: list[LayoutNode]
    edges: list[LayoutEdge]
    used_graphviz: bool
    warning: str | None = None


def find_graphviz_dot() -> str | None:
    """Locate Graphviz dot binary via PATH or standard Windows install paths."""
    found = shutil.which("dot")
    if found:
        return found

    for candidate in (
        Path(r"C:\Program Files\Graphviz\bin\dot.exe"),
        Path(r"C:\Program Files (x86)\Graphviz\bin\dot.exe"),
    ):
        if candidate.exists() and candidate.is_file():
            return str(candidate)
    return None


def compute_petri_net_layout(
    net: Any,
    initial_marking: Any,
    final_marking: Any,
    *,
    activity_frequencies: dict[str, int] | None = None,
    dot_executable: str | None = None,
) -> PetriGraphLayout:
    """Compute non-overlapping coordinates for a PM4Py Petri net via Graphviz dot -Tjson.

    Falls back to a deterministic layered BFS grid layout if Graphviz ``dot`` is unavailable.
    """
    freqs = activity_frequencies or {}
    id_map, node_specs, edges = _extract_deterministic_graph(
        net, initial_marking, final_marking, freqs
    )
    if not node_specs:
        return PetriGraphLayout(nodes=[], edges=[], used_graphviz=False, warning=None)

    dot_bin = dot_executable if dot_executable is not None else find_graphviz_dot()
    if dot_bin:
        dot_source = _build_dot_source(node_specs, edges)
        try:
            proc = subprocess.run(
                [dot_bin, "-Tjson"],
                input=dot_source,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                nodes = _parse_graphviz_json_positions(proc.stdout, node_specs)
                return PetriGraphLayout(
                    nodes=nodes,
                    edges=edges,
                    used_graphviz=True,
                    warning=None,
                )
            err_detail = (proc.stderr or f"exit code {proc.returncode}").strip()
            warning_msg = (
                f"Graphviz 'dot -Tjson' failed ({err_detail}); using layered fallback layout."
            )
        except Exception as exc:
            warning_msg = (
                f"Graphviz layout execution failed ({type(exc).__name__}: {exc}); "
                "using layered fallback layout."
            )
    else:
        warning_msg = (
            "Graphviz 'dot' binary was not found in PATH; using layered fallback layout. "
            "Install Graphviz and add its bin folder to PATH for optimal layout."
        )

    fallback_nodes = _fallback_bfs_layout(node_specs, edges, id_map, initial_marking)
    return PetriGraphLayout(
        nodes=fallback_nodes,
        edges=edges,
        used_graphviz=False,
        warning=warning_msg,
    )


def _extract_deterministic_graph(
    net: Any,
    initial_marking: Any,
    final_marking: Any,
    activity_frequencies: dict[str, int],
) -> tuple[dict[Any, str], dict[str, dict[str, Any]], list[LayoutEdge]]:
    sorted_places = sorted(net.places, key=lambda p: str(p.name))
    sorted_transitions = sorted(
        net.transitions,
        key=lambda t: ("" if t.label is None else str(t.label), str(t.name)),
    )

    id_map: dict[Any, str] = {}
    node_specs: dict[str, dict[str, Any]] = {}

    for idx, place in enumerate(sorted_places):
        nid = f"p_{idx}"
        id_map[place] = nid
        node_specs[nid] = {
            "node_id": nid,
            "pm4py_name": str(place.name),
            "node_type": "place",
            "label": "",
            "width": _PLACE_SIZE,
            "height": _PLACE_SIZE,
            "initial_tokens": int(initial_marking.get(place, 0)) if initial_marking else 0,
            "final_tokens": int(final_marking.get(place, 0)) if final_marking else 0,
            "frequency": 0,
        }

    for idx, trans in enumerate(sorted_transitions):
        nid = f"t_{idx}"
        id_map[trans] = nid
        if trans.label is None:
            node_specs[nid] = {
                "node_id": nid,
                "pm4py_name": str(trans.name),
                "node_type": "silent_transition",
                "label": "",
                "width": _SILENT_WIDTH,
                "height": _SILENT_HEIGHT,
                "initial_tokens": 0,
                "final_tokens": 0,
                "frequency": 0,
            }
        else:
            lbl = str(trans.label)
            est_width = max(_TRANSITION_MIN_WIDTH, min(260.0, len(lbl) * 9.5 + 36.0))
            node_specs[nid] = {
                "node_id": nid,
                "pm4py_name": str(trans.name),
                "node_type": "transition",
                "label": lbl,
                "width": est_width,
                "height": _TRANSITION_HEIGHT,
                "initial_tokens": 0,
                "final_tokens": 0,
                "frequency": int(activity_frequencies.get(lbl, 0)),
            }

    edges: list[LayoutEdge] = []
    sorted_arcs = sorted(
        net.arcs,
        key=lambda a: (id_map.get(a.source, ""), id_map.get(a.target, "")),
    )
    for arc in sorted_arcs:
        src_id = id_map.get(arc.source)
        tgt_id = id_map.get(arc.target)
        if src_id and tgt_id:
            edges.append(
                LayoutEdge(
                    source_id=src_id,
                    target_id=tgt_id,
                    weight=int(getattr(arc, "weight", 1)),
                )
            )

    return id_map, node_specs, edges


def _build_dot_source(
    node_specs: dict[str, dict[str, Any]],
    edges: list[LayoutEdge],
) -> str:
    lines = [
        "digraph PetriNet {",
        '  graph [rankdir=LR, nodesep=0.35, ranksep=0.55, pad=0.25];',
        '  node [fixedsize=true];',
    ]
    for nid, spec in node_specs.items():
        w_in = max(0.3, spec["width"] / 72.0)
        h_in = max(0.3, spec["height"] / 72.0)
        shape = "circle" if spec["node_type"] == "place" else "box"
        lines.append(f'  "{nid}" [shape={shape}, width={w_in:.3f}, height={h_in:.3f}];')

    for edge in edges:
        lines.append(f'  "{edge.source_id}" -> "{edge.target_id}";')

    lines.append("}")
    return "\n".join(lines)


def _parse_graphviz_json_positions(
    json_text: str,
    node_specs: dict[str, dict[str, Any]],
) -> list[LayoutNode]:
    data = json.loads(json_text)
    bb_str = str(data.get("bb", "0,0,800,600"))
    bb_parts = [float(x) for x in bb_str.split(",")]
    bb_height = bb_parts[3] if len(bb_parts) == 4 else 600.0

    positions: dict[str, tuple[float, float]] = {}
    for obj in data.get("objects", []):
        name = str(obj.get("name", ""))
        pos_str = obj.get("pos")
        if name in node_specs and pos_str:
            parts = str(pos_str).split(",")
            if len(parts) >= 2:
                gx = float(parts[0])
                gy = float(parts[1])
                # Flip Y-axis from Graphviz bottom-up to Qt top-down coordinates
                positions[name] = (gx * _DOT_SCALE, (bb_height - gy) * _DOT_SCALE)

    nodes: list[LayoutNode] = []
    for idx, (nid, spec) in enumerate(node_specs.items()):
        x, y = positions.get(nid, (idx * 120.0, 0.0))
        nodes.append(
            LayoutNode(
                node_id=nid,
                pm4py_name=spec["pm4py_name"],
                node_type=spec["node_type"],
                label=spec["label"],
                x=x,
                y=y,
                width=spec["width"],
                height=spec["height"],
                initial_tokens=spec["initial_tokens"],
                final_tokens=spec["final_tokens"],
                frequency=spec["frequency"],
            )
        )
    return nodes


def _fallback_bfs_layout(
    node_specs: dict[str, dict[str, Any]],
    edges: list[LayoutEdge],
    id_map: dict[Any, str],
    initial_marking: Any,
) -> list[LayoutNode]:
    adj: dict[str, list[str]] = {nid: [] for nid in node_specs}
    indeg: dict[str, int] = {nid: 0 for nid in node_specs}
    for edge in edges:
        adj[edge.source_id].append(edge.target_id)
        indeg[edge.target_id] += 1

    seeds: list[str] = []
    if initial_marking:
        for place, tokens in initial_marking.items():
            if int(tokens) > 0 and place in id_map:
                seeds.append(id_map[place])
    if not seeds:
        seeds = [nid for nid, deg in indeg.items() if deg == 0]
    if not seeds:
        seeds = [next(iter(node_specs))]

    layer: dict[str, int] = {}
    queue: deque[str] = deque()
    for s in sorted(set(seeds)):
        layer[s] = 0
        queue.append(s)

    while queue:
        curr = queue.popleft()
        next_layer = layer[curr] + 1
        for nxt in adj.get(curr, []):
            if nxt not in layer:
                layer[nxt] = next_layer
                queue.append(nxt)

    max_layer = max(layer.values(), default=0)
    for nid in node_specs:
        if nid not in layer:
            max_layer += 1
            layer[nid] = max_layer

    layers_grouped: dict[int, list[str]] = {}
    for nid, lv in layer.items():
        layers_grouped.setdefault(lv, []).append(nid)

    nodes: list[LayoutNode] = []
    x_step = 190.0
    y_step = 100.0
    for lv in sorted(layers_grouped):
        ids_in_col = sorted(layers_grouped[lv])
        y_offset = -((len(ids_in_col) - 1) * y_step) / 2.0
        for row_idx, nid in enumerate(ids_in_col):
            spec = node_specs[nid]
            nodes.append(
                LayoutNode(
                    node_id=nid,
                    pm4py_name=spec["pm4py_name"],
                    node_type=spec["node_type"],
                    label=spec["label"],
                    x=lv * x_step + 80.0,
                    y=y_offset + row_idx * y_step + 240.0,
                    width=spec["width"],
                    height=spec["height"],
                    initial_tokens=spec["initial_tokens"],
                    final_tokens=spec["final_tokens"],
                    frequency=spec["frequency"],
                )
            )
    return nodes
