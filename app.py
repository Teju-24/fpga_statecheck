# app.py
"""
FPGA StateCheck – Digital Circuit Verification Tool
Modern EDA-style Streamlit dashboard with three tabs:
  1. Single Circuit Audit
  2. DFA Optimization
  3. Equivalence Checker
"""

from __future__ import annotations

import streamlit as st
import traceback
from typing import Optional
from copy import deepcopy
import matplotlib.pyplot as plt

from core.automaton import Automaton
from core.verilog_parser import parse_any
from core.verifier import (
    full_audit,
    reachable_states,
    minimize_dfa,
    are_equivalent,
    equivalence_report,
)
from core.visualizer import draw_automaton, draw_side_by_side
from core.report_generator import generate_report, generate_equivalence_report
from samples import SAMPLES, list_samples, get_sample


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="FPGA StateCheck | Formal FSM Verifier",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS – dark-slate + emerald-cyan engineering theme
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    /* Global */
    .stApp {
        background: linear-gradient(180deg, #0B0F14 0%, #0E1117 40%, #111827 100%);
        color: #E2E8F0;
    }
    h1, h2, h3, h4 {
        color: #F1F5F9 !important;
        font-weight: 700 !important;
        letter-spacing: -0.02em;
    }
    /* Hero banner */
    .hero-banner {
        background: linear-gradient(135deg, #0F172A 0%, #134E4A 50%, #0E7490 100%);
        border: 1px solid #334155;
        border-radius: 14px;
        padding: 1.4rem 1.8rem;
        margin-bottom: 1.4rem;
        box-shadow: 0 8px 24px rgba(0,0,0,0.35);
    }
    .hero-banner h1 {
        margin: 0 0 0.25rem 0;
        font-size: 1.85rem;
        color: #ECFDF5 !important;
    }
    .hero-banner p {
        margin: 0;
        color: #A7F3D0;
        font-size: 0.95rem;
    }
    /* Metric cards */
    div[data-testid="stMetric"] {
        background: #1E293B;
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 0.85rem 1rem;
        box-shadow: 0 4px 12px rgba(0,0,0,0.25);
    }
    div[data-testid="stMetric"] label {
        color: #94A3B8 !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        color: #F8FAFC !important;
        font-weight: 700;
    }
    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 6px;
        background: #1E293B;
        border-radius: 12px;
        padding: 6px;
        border: 1px solid #334155;
    }
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        color: #94A3B8;
        font-weight: 600;
    }
    .stTabs [aria-selected="true"] {
        background: linear-gradient(90deg, #059669, #0891B2) !important;
        color: #F0FDFA !important;
    }
    /* Buttons */
    .stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #059669, #0D9488);
        border: none;
        border-radius: 10px;
        font-weight: 700;
        color: #ECFDF5;
        box-shadow: 0 4px 14px rgba(5, 150, 105, 0.35);
    }
    .stButton > button[kind="primary"]:hover {
        background: linear-gradient(90deg, #047857, #0F766E);
        box-shadow: 0 6px 18px rgba(5, 150, 105, 0.45);
    }
    /* Code / text areas */
    .stTextArea textarea, .stCodeBlock {
        border-radius: 10px !important;
        border: 1px solid #334155 !important;
    }
    /* Sidebar */
    section[data-testid="stSidebar"] {
        background: #0F172A;
        border-right: 1px solid #1E293B;
    }
    /* Dataframe */
    .stDataFrame {
        border-radius: 10px;
        overflow: hidden;
        border: 1px solid #334155;
    }
    /* Success / error boxes */
    div[data-testid="stAlert"] {
        border-radius: 10px;
    }
    /* Download button */
    .stDownloadButton > button {
        border-radius: 10px;
        border: 1px solid #334155;
        background: #1E293B;
        color: #E2E8F0;
        font-weight: 600;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Hero banner
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="hero-banner">
        <h1>🔬 FPGA StateCheck</h1>
        <p>Formal FSM / DFA Verifier &nbsp;·&nbsp; Theory of Computation + Digital Electronics &nbsp;·&nbsp; Pure-Python EDA Dashboard</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### About")
    st.markdown(
        """
        **FPGA StateCheck** extracts a formal DFA/FSM from Verilog
        (or JSON) and runs classic Theory-of-Computation algorithms:

        - State Reachability (BFS/DFS)
        - Transition Completeness
        - Invalid Transition Detection
        - DFA Minimization (table-filling)
        - Language Equivalence (product automaton)

        All algorithms are implemented from scratch in pure Python.
        """
    )
    st.markdown("---")
    st.markdown("**Samples included**")
    for name in list_samples():
        st.code(name, language=None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def safe_parse(source: str, label: str = "circuit") -> Optional[Automaton]:
    if not source or not source.strip():
        st.warning(
            f"No source code provided for **{label}**. "
            "Please paste Verilog/JSON or select a sample."
        )
        return None
    try:
        return parse_any(source, name=label)
    except Exception as e:
        st.error(f"Parse error in {label}: {e}")
        with st.expander("Full traceback"):
            st.code(traceback.format_exc())
        return None


def plt_close_fig(fig):
    plt.close(fig)


def transitions_to_dataframe(auto: Automaton):
    """Build a tidy table of transitions for st.dataframe."""
    rows = []
    for src in sorted(auto.transitions):
        for sym in sorted(auto.transitions[src]):
            dst = auto.transitions[src][sym]
            line = auto.get_line(src, sym)
            rows.append({
                "Source": src,
                "Input": sym,
                "Destination": dst,
                "Verilog Line": line if line is not None else "–",
            })
    return rows


# ===========================================================================
# TABS
# ===========================================================================
tab1, tab2, tab3 = st.tabs([
    "1. Single Circuit Audit",
    "2. DFA Optimization",
    "3. Equivalence Checker",
])

# ---------------------------------------------------------------------------
# TAB 1 – Single Circuit Audit  (side-by-side)
# ---------------------------------------------------------------------------
with tab1:
    st.subheader("Single Circuit Audit")
    st.caption(
        "Load a sample or paste Verilog / JSON. The tool extracts the formal "
        "automaton and runs every verification algorithm."
    )

    col_code, col_results = st.columns([1, 1.15], gap="large")

    with col_code:
        st.markdown("#### Design Input")
        sample_options = ["(none)"] + list_samples()
        sample_name = st.selectbox(
            "Load sample",
            options=sample_options,
            index=1,
            key="audit_sample",
        )

        default_code = get_sample(sample_name) if sample_name != "(none)" else ""
        source = st.text_area(
            "Verilog / JSON source",
            value=default_code,
            height=280,
            key=f"audit_source_{sample_name}",
        )

        uploaded = st.file_uploader(
            "Or upload a .v / .json file",
            type=["v", "json", "txt"],
            key="audit_upload",
        )
        if uploaded is not None:
            source = uploaded.read().decode("utf-8", errors="replace")

        if source and source.strip():
            with st.expander("Syntax preview", expanded=False):
                st.code(source, language="verilog", line_numbers=True)

        run_audit = st.button(
            "▶ Run Full Audit",
            type="primary",
            use_container_width=True,
            key="btn_audit",
        )

    with col_results:
        st.markdown("#### Verification Results")

        if run_audit:
            if not source or not source.strip():
                st.warning(
                    "The source box is empty. Select a sample or paste "
                    "Verilog/JSON code first."
                )
            else:
                auto = safe_parse(source, label="audit_circuit")
                if auto is not None:
                    audit = full_audit(auto)
                    reach = audit["reachability"]
                    comp = audit["completeness"]
                    val = audit["validity"]
                    mini_info = audit["minimization"]

                    # KPI row
                    k1, k2, k3, k4 = st.columns(4)
                    k1.metric("States |Q|", len(auto.states))
                    k2.metric("Inputs |Σ|", len(auto.alphabet))
                    k3.metric("Reachable", reach["count_reachable"])
                    status = "PASS" if (
                        reach["all_reachable"] and comp["complete"] and val["valid"]
                    ) else "ISSUES"
                    k4.metric("Status", status)

                    # Colour-coded banners
                    if reach["all_reachable"]:
                        st.success("All states are reachable from the initial state.")
                    else:
                        st.error(
                            "Unreachable states: "
                            + ", ".join(reach["unreachable"])
                        )

                    if comp["complete"]:
                        st.success("Transition function is complete.")
                    else:
                        st.error(
                            f"{comp['count_missing']} missing transition(s): "
                            + ", ".join(
                                f"δ({s},{a})" for s, a in comp["missing"]
                            )
                        )

                    if val["valid"]:
                        st.success("No invalid transitions detected.")
                    else:
                        st.error(
                            f"{val['count']} invalid transition problem(s) found."
                        )

                    # Transition table
                    st.markdown("##### Transition Table")
                    rows = transitions_to_dataframe(auto)
                    if rows:
                        st.dataframe(rows, use_container_width=True, hide_index=True)
                    else:
                        st.info("No transitions extracted.")

                    # Minimization summary
                    m1, m2, m3 = st.columns(3)
                    m1.metric(
                        "Original reachable",
                        mini_info["original_reachable_states"],
                    )
                    m2.metric("Minimized |Q|", mini_info["minimized_states"])
                    m3.metric("Reduction", mini_info["reduction"])

                    # State diagram
                    st.markdown("##### State Diagram")
                    unreach = set(reach["unreachable"])
                    fig = draw_automaton(
                        auto,
                        highlight_states=unreach,
                        title=f"State Diagram – {auto.name}",
                    )
                    st.pyplot(fig, use_container_width=True)
                    plt_close_fig(fig)

                    # Formal model + PDF
                    with st.expander("Formal Automaton Model"):
                        st.code(str(auto), language="text")

                    pdf_bytes = generate_report(auto, audit)
                    st.download_button(
                        label="📄 Download PDF Report",
                        data=pdf_bytes,
                        file_name=f"{auto.name}_audit_report.pdf",
                        mime="application/pdf",
                        key="dl_audit_pdf",
                        use_container_width=True,
                    )
        else:
            st.info(
                "Select a sample (or paste / upload source) and click "
                "**Run Full Audit** to see results here."
            )


# ---------------------------------------------------------------------------
# TAB 2 – DFA Optimization
# ---------------------------------------------------------------------------
with tab2:
    st.subheader("DFA Optimization (Minimization)")
    st.caption(
        "Compute the reachable fragment, then apply table-filling minimization. "
        "Compare original vs minimised state graphs."
    )

    c_in, c_spacer = st.columns([1.2, 0.8])
    with c_in:
        sample_options2 = ["(none)"] + list_samples()
        sample2 = st.selectbox(
            "Load sample",
            options=sample_options2,
            index=1,
            key="opt_sample",
        )
        default_code2 = get_sample(sample2) if sample2 != "(none)" else ""
        source2 = st.text_area(
            "Verilog / JSON source",
            value=default_code2,
            height=220,
            key=f"opt_source_{sample2}",
        )

    if st.button("▶ Minimize DFA", type="primary", key="btn_min"):
        if not source2 or not source2.strip():
            st.warning("The source box is empty. Select a sample or paste code first.")
        else:
            auto = safe_parse(source2, label="opt_circuit")
            if auto is not None:
                reach = reachable_states(auto)
                unreach = auto.states - reach
                if unreach:
                    st.info(
                        f"Discarding {len(unreach)} unreachable state(s): "
                        + ", ".join(sorted(unreach))
                    )

                mini = minimize_dfa(auto)
                saved = len(reach) - len(mini.states)

                # Prominent delta badge
                b1, b2, b3 = st.columns(3)
                b1.metric("Original reachable |Q|", len(reach))
                b2.metric(
                    "Minimized |Q|",
                    len(mini.states),
                    delta=f"-{saved} states" if saved else "0 states",
                    delta_color="inverse" if saved else "off",
                )
                b3.metric("States saved", saved)

                st.markdown("#### Before / After State Graphs")
                reachable_auto = deepcopy(auto)
                reachable_auto.states = set(reach)
                reachable_auto.transitions = {
                    s: {a: d for a, d in mapping.items() if d in reach}
                    for s, mapping in auto.transitions.items()
                    if s in reach
                }
                reachable_auto._normalize()

                fig = draw_side_by_side(
                    reachable_auto,
                    mini,
                    title_a=f"Original reachable ({len(reach)} states)",
                    title_b=f"Minimized ({len(mini.states)} states)",
                )
                st.pyplot(fig, use_container_width=True)
                plt_close_fig(fig)

                with st.expander("Minimized Automaton – formal model"):
                    st.code(str(mini), language="text")


# ---------------------------------------------------------------------------
# TAB 3 – Equivalence Checker
# ---------------------------------------------------------------------------
with tab3:
    st.subheader("Equivalence Checker")
    st.caption(
        "Supply two FSMs. The tool builds the product automaton and searches "
        "for a shortest distinguishing word (counter-example)."
    )

    colA, colB = st.columns(2, gap="large")

    with colA:
        st.markdown("##### Design A")
        sample_optionsA = ["(none)"] + list_samples()
        sa = st.selectbox("Sample A", sample_optionsA, index=1, key="eq_sa")
        defaultA = get_sample(sa) if sa != "(none)" else ""
        sourceA = st.text_area(
            "Source A",
            value=defaultA,
            height=240,
            key=f"eq_srcA_{sa}",
        )

    with colB:
        st.markdown("##### Design B")
        sample_optionsB = ["(none)"] + list_samples()
        sb = st.selectbox("Sample B", sample_optionsB, index=2, key="eq_sb")
        defaultB = get_sample(sb) if sb != "(none)" else ""
        sourceB = st.text_area(
            "Source B",
            value=defaultB,
            height=240,
            key=f"eq_srcB_{sb}",
        )

    # Centered action button
    _, mid, _ = st.columns([1, 1.2, 1])
    with mid:
        run_eq = st.button(
            "▶ Verify Equivalence",
            type="primary",
            use_container_width=True,
            key="btn_eq",
        )

    if run_eq:
        emptyA = not sourceA or not sourceA.strip()
        emptyB = not sourceB or not sourceB.strip()
        if emptyA or emptyB:
            st.warning(
                "One or both source boxes are empty. "
                "Select samples or paste Verilog/JSON for both machines."
            )
        else:
            autoA = safe_parse(sourceA, label="machine_A")
            autoB = safe_parse(sourceB, label="machine_B")

            if autoA is not None and autoB is not None:
                eq, cex = are_equivalent(autoA, autoB, return_counterexample=True)

                if eq:
                    st.success(
                        "✅ **EQUIVALENT** — The two machines produce identical "
                        "Moore outputs on every input word."
                    )
                else:
                    st.error(
                        "❌ **NOT EQUIVALENT** — A distinguishing behaviour was found."
                    )
                    if cex is not None:
                        word = " ".join(cex) if cex else "(empty word ε)"
                        st.markdown(
                            f"**Shortest distinguishing word (counter-example):** `{word}`"
                        )
                        st.caption(
                            "On this input the machines reach states with different "
                            "Moore outputs, or one becomes stuck while the other does not."
                        )

                st.markdown("#### State Diagrams (Product view context)")
                fig = draw_side_by_side(
                    autoA,
                    autoB,
                    title_a=f"A: {autoA.name}",
                    title_b=f"B: {autoB.name}",
                )
                st.pyplot(fig, use_container_width=True)
                plt_close_fig(fig)

                report = equivalence_report(autoA, autoB)
                pdf_bytes = generate_equivalence_report(autoA, autoB, report)
                st.download_button(
                    label="📄 Download Equivalence Report (PDF)",
                    data=pdf_bytes,
                    file_name="equivalence_report.pdf",
                    mime="application/pdf",
                    key="dl_eq_pdf",
                )