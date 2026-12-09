# core/visualizer.py
"""
State-diagram visualizer for FPGA StateCheck.
Builds a directed graph with networkx and renders it with matplotlib
so the figure can be passed directly to st.pyplot().

Designed for a modern dark-slate EDA dashboard look.
"""

from __future__ import annotations

from typing import Optional, Set, Dict, Any, Tuple
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import networkx as nx

from .automaton import Automaton


# Dark EDA palette
BG_COLOR = "#0E1117"
NODE_START = "#10B981"       # emerald – initial
NODE_NORMAL = "#06B6D4"      # cyan – reachable
NODE_HIGHLIGHT = "#EF4444"   # red – unreachable / highlighted
EDGE_COLOR = "#94A3B8"
EDGE_HIGHLIGHT = "#F472B6"
LABEL_COLOR = "#F1F5F9"
TITLE_COLOR = "#E2E8F0"
LEGEND_FACE = "#1E293B"


def draw_automaton(
    auto: Automaton,
    highlight_states: Optional[Set[str]] = None,
    highlight_edges: Optional[Set[Tuple[str, str, str]]] = None,
    title: Optional[str] = None,
    figsize: Tuple[float, float] = (9.5, 6.5),
    node_size: int = 2600,
    font_size: int = 10,
) -> plt.Figure:
    """
    Draw a directed state graph of the given Automaton with a dark
    engineering theme suitable for the Streamlit dashboard.
    """
    if highlight_states is None:
        highlight_states = set()
    if highlight_edges is None:
        highlight_edges = set()

    G = nx.DiGraph()
    for s in auto.states:
        G.add_node(s)

    edge_labels: Dict[Tuple[str, str], str] = {}
    for src, mapping in auto.transitions.items():
        for sym, dst in mapping.items():
            key = (src, dst)
            if key in edge_labels:
                edge_labels[key] += f", {sym}"
            else:
                edge_labels[key] = sym
            G.add_edge(src, dst, symbol=sym)

    try:
        pos = nx.spring_layout(G, seed=42, k=1.9 / max(1, len(G.nodes) ** 0.5))
    except Exception:
        pos = nx.circular_layout(G)

    fig, ax = plt.subplots(1, 1, figsize=figsize, dpi=180)
    fig.patch.set_facecolor(BG_COLOR)
    ax.set_facecolor(BG_COLOR)
    ax.set_axis_off()

    # Node colours
    node_colors = []
    for n in G.nodes:
        if n == auto.initial_state:
            node_colors.append(NODE_START)
        elif n in highlight_states:
            node_colors.append(NODE_HIGHLIGHT)
        else:
            node_colors.append(NODE_NORMAL)

    nx.draw_networkx_nodes(
        G, pos, ax=ax,
        node_color=node_colors,
        node_size=node_size,
        edgecolors="#0F172A",
        linewidths=1.8,
        alpha=0.95,
    )

    normal_edges = []
    hi_edges = []
    for u, v, data in G.edges(data=True):
        sym = data.get("symbol", "")
        if (u, sym, v) in highlight_edges:
            hi_edges.append((u, v))
        else:
            normal_edges.append((u, v))

    nx.draw_networkx_edges(
        G, pos, ax=ax,
        edgelist=normal_edges,
        edge_color=EDGE_COLOR,
        arrows=True,
        arrowstyle="-|>",
        arrowsize=20,
        width=1.6,
        connectionstyle="arc3,rad=0.09",
        min_source_margin=18,
        min_target_margin=18,
    )
    if hi_edges:
        nx.draw_networkx_edges(
            G, pos, ax=ax,
            edgelist=hi_edges,
            edge_color=EDGE_HIGHLIGHT,
            arrows=True,
            arrowstyle="-|>",
            arrowsize=22,
            width=2.8,
            connectionstyle="arc3,rad=0.09",
            min_source_margin=18,
            min_target_margin=18,
        )

    labels = {}
    for n in G.nodes:
        out = auto.outputs.get(n, "")
        labels[n] = f"{n}\n[{out}]" if out else n

    nx.draw_networkx_labels(
        G, pos, labels=labels, ax=ax,
        font_size=font_size,
        font_color=LABEL_COLOR,
        font_weight="bold",
        font_family="sans-serif",
    )

    nx.draw_networkx_edge_labels(
        G, pos, edge_labels=edge_labels, ax=ax,
        font_size=8,
        font_color="#CBD5E1",
        label_pos=0.32,
        bbox=dict(boxstyle="round,pad=0.15", fc="#1E293B", ec="none", alpha=0.85),
    )

    legend_handles = [
        mpatches.Patch(color=NODE_START, label="Start State"),
        mpatches.Patch(color=NODE_NORMAL, label="Reachable"),
    ]
    if highlight_states:
        legend_handles.append(
            mpatches.Patch(color=NODE_HIGHLIGHT, label="Unreachable")
        )
    leg = ax.legend(
        handles=legend_handles,
        loc="upper left",
        framealpha=0.92,
        facecolor=LEGEND_FACE,
        edgecolor="#334155",
        labelcolor=LABEL_COLOR,
        fontsize=9,
    )
    leg.get_frame().set_linewidth(0.8)

    if title is None:
        title = f"State Diagram – {auto.name}"
    ax.set_title(
        title,
        fontsize=13,
        fontweight="bold",
        color=TITLE_COLOR,
        pad=14,
        fontfamily="sans-serif",
    )

    fig.tight_layout()
    return fig


def draw_side_by_side(
    auto_a: Automaton,
    auto_b: Automaton,
    title_a: str = "Machine A",
    title_b: str = "Machine B",
    figsize: Tuple[float, float] = (13, 5.8),
) -> plt.Figure:
    """Draw two automata side-by-side with the dark EDA theme."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize, dpi=180)
    fig.patch.set_facecolor(BG_COLOR)

    for ax, auto, title in ((ax1, auto_a, title_a), (ax2, auto_b, title_b)):
        ax.set_facecolor(BG_COLOR)
        G = nx.DiGraph()
        for s in auto.states:
            G.add_node(s)

        edge_labels = {}
        for src, mapping in auto.transitions.items():
            for sym, dst in mapping.items():
                key = (src, dst)
                edge_labels[key] = (
                    edge_labels.get(key, "") + (f", {sym}" if key in edge_labels else sym)
                )
                G.add_edge(src, dst)

        try:
            pos = nx.spring_layout(G, seed=42)
        except Exception:
            pos = nx.circular_layout(G)

        node_colors = [
            NODE_START if n == auto.initial_state else NODE_NORMAL
            for n in G.nodes
        ]
        nx.draw_networkx_nodes(
            G, pos, ax=ax,
            node_color=node_colors,
            node_size=2000,
            edgecolors="#0F172A",
            linewidths=1.5,
        )
        nx.draw_networkx_edges(
            G, pos, ax=ax,
            edge_color=EDGE_COLOR,
            arrows=True,
            arrowstyle="-|>",
            arrowsize=17,
            width=1.4,
            connectionstyle="arc3,rad=0.08",
            min_source_margin=15,
            min_target_margin=15,
        )
        labels = {
            n: f"{n}\n[{auto.outputs[n]}]" if n in auto.outputs else n
            for n in G.nodes
        }
        nx.draw_networkx_labels(
            G, pos, labels=labels, ax=ax,
            font_size=9,
            font_color=LABEL_COLOR,
            font_weight="bold",
        )
        nx.draw_networkx_edge_labels(
            G, pos, edge_labels=edge_labels, ax=ax,
            font_size=7,
            font_color="#CBD5E1",
            bbox=dict(boxstyle="round,pad=0.12", fc="#1E293B", ec="none", alpha=0.85),
        )
        ax.set_title(title, fontsize=11, fontweight="bold", color=TITLE_COLOR, pad=10)
        ax.set_axis_off()

    fig.tight_layout()
    return fig