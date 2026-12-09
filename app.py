# app.py
"""
FPGA StateCheck – Digital Circuit Verification Tool
Streamlit front-end with three tabs:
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
    page_title="FPGA StateCheck",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("🔬 FPGA StateCheck – Digital Circuit Verification Tool")
st.caption("Theory of Computation + Digital Electronics  |  Pure-Python FSM Auditor")


# ---------------------------------------------------------------------------
# Sidebar – global help / about
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("About")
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
# Helper: parse source with nice error display
# ---------------------------------------------------------------------------
def safe_parse(source: str, label: str = "circuit") -> Optional[Automaton]:
    if not source or not source.strip():
        st.warning(f"No source code provided for **{label}**. Please paste Verilog/JSON or select a sample.")
        return None
    try:
        auto = parse_any(source, name=label)
        return auto
    except Exception as e:
        st.error(f"Parse error in {label}: {e}")
        with st.expander("Full traceback"):
            st.code(traceback.format_exc())
        return None


def plt_close_fig(fig):
    """Avoid matplotlib memory warnings inside Streamlit."""
    plt.close(fig)


# ===========================================================================
# TAB 1 – Single Circuit Audit
# ===========================================================================
tab1, tab2, tab3 = st.tabs([
    "1. Single Circuit Audit",
    "2. DFA Optimization",
    "3. Equivalence Checker",
])

with tab1:
    st.subheader("Single Circuit Audit")
    st.markdown(
        "Paste a Verilog FSM (or JSON) or load a sample. "
        "The tool extracts the formal automaton and runs every verification algorithm."
    )

    # ----- Sample selector + auto-fill text area -----
    sample_options = ["(none)"] + list_samples()
    sample_name = st.selectbox(
        "Load sample",
        options=sample_options,
        index=1,                          # default to first real sample
        key="audit_sample",
    )

    # Dynamic key forces the text_area to refresh with the new sample content
    if sample_name != "(none)":
        default_code = get_sample(sample_name)
    else:
        default_code = ""

    source = st.text_area(
        "Verilog / JSON source",
        value=default_code,
        height=340,
        key=f"audit_source_{sample_name}",   # key changes → widget re-created with new value
    )

    run_audit = st.button("▶ Run Full Audit", type="primary", key="btn_audit")

    if run_audit:
        if not source or not source.strip():
            st.warning("The source box is empty. Select a sample or paste Verilog/JSON code first.")
        else:
            auto = safe_parse(source, label="audit_circuit")
            if auto is not None:
                st.success(
                    f"Parsed **{auto.name}**  –  "
                    f"|Q| = {len(auto.states)},  |Σ| = {len(auto.alphabet)}"
                )

                # Formal model
                with st.expander("Formal Automaton Model", expanded=False):
                    st.code(str(auto), language="text")

                # Run all checks
                audit = full_audit(auto)

                # 1. Reachability
                st.markdown("### 1. State Reachability")
                reach = audit["reachability"]
                c1, c2, c3 = st.columns(3)
                c1.metric("Reachable", reach["count_reachable"])
                c2.metric("Unreachable", reach["count_unreachable"])
                c3.metric("All reachable?", "Yes" if reach["all_reachable"] else "No")
                if reach["unreachable"]:
                    st.warning("Unreachable states: " + ", ".join(reach["unreachable"]))

                # 2. Completeness
                st.markdown("### 2. Transition Completeness")
                comp = audit["completeness"]
                if comp["complete"]:
                    st.success("Transition function is complete.")
                else:
                    st.error(f"{comp['count_missing']} missing transition(s)")
                    for s, a in comp["missing"]:
                        st.write(f"- δ({s}, {a}) is undefined")

                # 3. Validity
                st.markdown("### 3. Invalid Transitions")
                val = audit["validity"]
                if val["valid"]:
                    st.success("No invalid transitions.")
                else:
                    st.error(f"{val['count']} problem(s) found")
                    for p in val["problems"]:
                        st.write(f"- {p['message']}")

                # 4. Minimization preview
                st.markdown("### 4. Minimization Preview")
                mini_info = audit["minimization"]
                m1, m2, m3 = st.columns(3)
                m1.metric("Original |Q| (reachable)", mini_info["original_reachable_states"])
                m2.metric("Minimized |Q|", mini_info["minimized_states"])
                m3.metric("Reduction", mini_info["reduction"])

                # Graph
                st.markdown("### State Diagram")
                unreach = set(reach["unreachable"])
                fig = draw_automaton(
                    auto,
                    highlight_states=unreach,
                    title=f"State Diagram – {auto.name}",
                )
                st.pyplot(fig)
                plt_close_fig(fig)

                # PDF download
                st.markdown("### Download Report")
                pdf_bytes = generate_report(auto, audit)
                with st.expander("📄 Preview PDF Report", expanded=True):
                    st.pdf(pdf_bytes)
                st.download_button(
                    label="📄 Download PDF Report",
                    data=pdf_bytes,
                    file_name=f"{auto.name}_audit_report.pdf",
                    mime="application/pdf",
                    key="dl_audit_pdf",
                )


# ===========================================================================
# TAB 2 – DFA Optimization
# ===========================================================================
with tab2:
    st.subheader("DFA Optimization (Minimization)")
    st.markdown(
        "Load a circuit, compute the reachable part, then apply the "
        "table-filling minimization algorithm. Compare original vs minimised graphs."
    )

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
        height=300,
        key=f"opt_source_{sample2}",
    )

    if st.button("▶ Minimize DFA", type="primary", key="btn_min"):
        if not source2 or not source2.strip():
            st.warning("The source box is empty. Select a sample or paste code first.")
        else:
            auto = safe_parse(source2, label="opt_circuit")
            if auto is not None:
                st.write(f"**Original:** {auto.name}  (|Q|={len(auto.states)})")

                reach = reachable_states(auto)
                unreach = auto.states - reach
                if unreach:
                    st.info(
                        f"Discarding {len(unreach)} unreachable state(s): "
                        + ", ".join(sorted(unreach))
                    )

                mini = minimize_dfa(auto)
                st.success(
                    f"Minimized machine has **{len(mini.states)}** states "
                    f"(reduction of {len(reach) - len(mini.states)})"
                )

                # Side-by-side graphs
                st.markdown("#### Original (reachable) vs Minimized")
                reachable_auto = deepcopy(auto)
                reachable_auto.states = set(reach)
                reachable_auto.transitions = {
                    s: {a: d for a, d in mapping.items() if d in reach}
                    for s, mapping in auto.transitions.items() if s in reach
                }
                reachable_auto._normalize()

                fig = draw_side_by_side(
                    reachable_auto,
                    mini,
                    title_a=f"Original reachable ({len(reach)} states)",
                    title_b=f"Minimized ({len(mini.states)} states)",
                )
                st.pyplot(fig)
                plt_close_fig(fig)

                with st.expander("Minimized Automaton – formal model"):
                    st.code(str(mini), language="text")


# ===========================================================================
# TAB 3 – Equivalence Checker
# ===========================================================================
with tab3:
    st.subheader("Equivalence Checker")
    st.markdown(
        "Supply two FSMs. The tool builds the product automaton and searches "
        "for a shortest distinguishing word (counter-example)."
    )

    cA, cB = st.columns(2)

    with cA:
        st.markdown("**Machine A**")
        sample_optionsA = ["(none)"] + list_samples()
        sa = st.selectbox("Sample A", sample_optionsA, index=1, key="eq_sa")
        defaultA = get_sample(sa) if sa != "(none)" else ""
        sourceA = st.text_area(
            "Source A",
            value=defaultA,
            height=280,
            key=f"eq_srcA_{sa}",
        )

    with cB:
        st.markdown("**Machine B**")
        sample_optionsB = ["(none)"] + list_samples()
        sb = st.selectbox("Sample B", sample_optionsB, index=2, key="eq_sb")
        defaultB = get_sample(sb) if sb != "(none)" else ""
        sourceB = st.text_area(
            "Source B",
            value=defaultB,
            height=280,
            key=f"eq_srcB_{sb}",
        )

    if st.button("▶ Check Equivalence", type="primary", key="btn_eq"):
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
                    st.success("✅ The two machines are **EQUIVALENT**.")
                else:
                    st.error("❌ The two machines are **NOT equivalent**.")
                    if cex is not None:
                        word = " ".join(cex) if cex else "(empty word ε)"
                        st.markdown(f"**Shortest distinguishing word:** `{word}`")
                        st.caption(
                            "On this input the machines reach states with different "
                            "Moore outputs, or one becomes stuck while the other does not."
                        )

                # Side-by-side diagrams
                st.markdown("#### State Diagrams")
                fig = draw_side_by_side(
                    autoA,
                    autoB,
                    title_a=f"A: {autoA.name}",
                    title_b=f"B: {autoB.name}",
                )
                st.pyplot(fig)
                plt_close_fig(fig)

                # PDF
                report = equivalence_report(autoA, autoB)
                pdf_bytes = generate_equivalence_report(autoA, autoB, report)
                with st.expander("📄 Preview PDF Report", expanded=True):
                    st.pdf(pdf_bytes)
                st.download_button(
                    label="📄 Download Equivalence Report (PDF)",
                    data=pdf_bytes,
                    file_name="equivalence_report.pdf",
                    mime="application/pdf",
                    key="dl_eq_pdf",
                )