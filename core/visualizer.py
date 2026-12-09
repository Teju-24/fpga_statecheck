# core/visualizer.py
"""
State-diagram visualizer for FPGA StateCheck.
Builds a directed graph with networkx and renders it with matplotlib
so the figure can be passed directly to st.pyplot().
"""

from __future__ import annotations

from typing import Optional, Set, Dict, Any, Tuple
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import networkx as nx

from .automaton import Automaton


def draw_automaton(
    auto: Automaton,
    highlight_states: Optional[Set[str]] = None,
    highlight_edges: Optional[Set[Tuple[str, str, str]]] = None,
    title: Optional[str] = None,
    figsize: Tuple[float, float] = (10, 7),
    node_size: int = 2200,
    font_size: int = 10,
) -> plt.Figure:
    """
    Draw a directed state graph of the given Automaton.

    Parameters
    ----------
    auto : Automaton
        The machine to visualise.
    highlight_states : set of state names
        Drawn in a different colour (e.g. unreachable or accepting).
    highlight_edges : set of (src, symbol, dst)
        Drawn thicker / in accent colour.
    title : str
        Optional figure title.
    figsize, node_size, font_size
        Appearance knobs.

    Returns
    -------
    matplotlib.figure.Figure
        Ready for st.pyplot(fig).
    """
    if highlight_states is None:
        highlight_states = set()
    if highlight_edges is None:
        highlight_edges = set()

    G = nx.DiGraph()

    # Nodes
    for s in auto.states:
        G.add_node(s)

    # Edges – label is the input symbol (and optional output)
    edge_labels: Dict[Tuple[str, str], str] = {}
    for src, mapping in auto.transitions.items():
        for sym, dst in mapping.items():
            # Multiple symbols between same pair are combined
            key = (src, dst)
            if key in edge_labels:
                edge_labels[key] += f", {sym}"
            else:
                edge_labels[key] = sym
            G.add_edge(src, dst, symbol=sym)

    # Layout – spring works well for small FSMs; fall back to circular
    try:
        pos = nx.spring_layout(G, seed=42, k=1.8 / max(1, len(G.nodes) ** 0.5))
    except Exception:
        pos = nx.circular_layout(G)

    fig, ax = plt.subplots(1, 1, figsize=figsize)
    ax.set_axis_off()

    # Node colours
    node_colors = []
    for n in G.nodes:
        if n == auto.initial_state:
            node_colors.append("#4CAF50")          # green – initial
        elif n in highlight_states:
            node_colors.append("#F44336")          # red – highlighted
        else:
            node_colors.append("#2196F3")          # blue – normal

    # Draw nodes
    nx.draw_networkx_nodes(
        G, pos, ax=ax,
        node_color=node_colors,
        node_size=node_size,
        edgecolors="black",
        linewidths=1.2,
    )

    # Draw edges
    # Separate normal vs highlighted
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
        edge_color="#555555",
        arrows=True,
        arrowstyle="-|>",
        arrowsize=18,
        width=1.4,
        connectionstyle="arc3,rad=0.08",
    )
    if hi_edges:
        nx.draw_networkx_edges(
            G, pos, ax=ax,
            edgelist=hi_edges,
            edge_color="#E91E63",
            arrows=True,
            arrowstyle="-|>",
            arrowsize=20,
            width=2.6,
            connectionstyle="arc3,rad=0.08",
        )

    # Node labels (state name + Moore output if present)
    labels = {}
    for n in G.nodes:
        out = auto.outputs.get(n, "")
        if out:
            labels[n] = f"{n}\n[{out}]"
        else:
            labels[n] = n

    nx.draw_networkx_labels(
        G, pos, labels=labels, ax=ax,
        font_size=font_size,
        font_color="white",
        font_weight="bold",
    )

    # Edge labels
    nx.draw_networkx_edge_labels(
        G, pos, edge_labels=edge_labels, ax=ax,
        font_size=8,
        font_color="#333333",
        label_pos=0.35,
    )

    # Legend
    legend_handles = [
        mpatches.Patch(color="#4CAF50", label="Initial state"),
        mpatches.Patch(color="#2196F3", label="Normal state"),
    ]
    if highlight_states:
        legend_handles.append(
            mpatches.Patch(color="#F44336", label="Highlighted")
        )
    ax.legend(handles=legend_handles, loc="upper left", framealpha=0.9)

    if title is None:
        title = f"State Diagram – {auto.name}"
    ax.set_title(title, fontsize=13, fontweight="bold", pad=12)

    fig.tight_layout()
    return fig


def draw_side_by_side(
    auto_a: Automaton,
    auto_b: Automaton,
    title_a: str = "Machine A",
    title_b: str = "Machine B",
    figsize: Tuple[float, float] = (14, 6),
) -> plt.Figure:
    """Draw two automata side-by-side for visual comparison."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=figsize)

    for ax, auto, title in ((ax1, auto_a, title_a), (ax2, auto_b, title_b)):
        G = nx.DiGraph()
        for s in auto.states:
            G.add_node(s)
        edge_labels = {}
        for src, mapping in auto.transitions.items():
            for sym, dst in mapping.items():
                key = (src, dst)
                edge_labels[key] = edge_labels.get(key, "") + (f", {sym}" if key in edge_labels else sym)
                G.add_edge(src, dst)

        try:
            pos = nx.spring_layout(G, seed=42)
        except Exception:
            pos = nx.circular_layout(G)

        node_colors = [
            "#4CAF50" if n == auto.initial_state else "#2196F3"
            for n in G.nodes
        ]
        nx.draw_networkx_nodes(G, pos, ax=ax, node_color=node_colors,
                               node_size=1800, edgecolors="black")
        nx.draw_networkx_edges(G, pos, ax=ax, arrows=True, arrowstyle="-|>",
                               arrowsize=16, width=1.3,
                               connectionstyle="arc3,rad=0.08")
        labels = {
            n: f"{n}\n[{auto.outputs[n]}]" if n in auto.outputs else n
            for n in G.nodes
        }
        nx.draw_networkx_labels(G, pos, labels=labels, ax=ax,
                                font_size=9, font_color="white",
                                font_weight="bold")
        nx.draw_networkx_edge_labels(G, pos, edge_labels=edge_labels,
                                     ax=ax, font_size=7)
        ax.set_title(title, fontsize=11, fontweight="bold")
        ax.set_axis_off()

    fig.tight_layout()
    return fig