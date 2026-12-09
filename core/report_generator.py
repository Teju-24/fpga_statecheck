# core/report_generator.py
"""
PDF report generator for FPGA StateCheck.
Uses fpdf to produce a clean, printable verification report.

All user-facing strings are passed through _clean() so that
Unicode characters (en-dash, arrows, Greek letters, subscripts)
are replaced by ASCII equivalents before fpdf's latin-1 encoder
sees them.
"""

from __future__ import annotations

from typing import Dict, Any, Optional, List
from datetime import datetime
import io

from fpdf import FPDF

from .automaton import Automaton


# ---------------------------------------------------------------------------
# Unicode → ASCII sanitiser (required by fpdf's default latin-1 encoding)
# ---------------------------------------------------------------------------

def _clean(text: Any) -> str:
    """
    Replace common Unicode symbols with ASCII equivalents and
    force the result into latin-1 (replacing anything that still
    cannot be encoded).
    """
    if text is None:
        return ""
    s = str(text)

    # Explicit replacements for the symbols we know appear in the app
    replacements = {
        "\u2013": "-",    # en-dash –
        "\u2014": "--",   # em-dash —
        "\u2192": "->",   # arrow →
        "\u03a3": "Sigma",  # Σ
        "\u03b4": "delta",  # δ
        "\u03bb": "lambda", # λ
        "\u2080": "_0",   # subscript ₀
        "\u03b5": "epsilon",  # ε (sometimes used for empty word)
        "\u2260": "!=",   # ≠
        "\u2264": "<=",   # ≤
        "\u2265": ">=",   # ≥
        "\u00d7": "x",    # ×
        "\u2022": "*",    # bullet •
        "\u2018": "'",    # ‘
        "\u2019": "'",    # ’
        "\u201c": '"',    # “
        "\u201d": '"',    # ”
    }
    for uni, asc in replacements.items():
        s = s.replace(uni, asc)

    # Final safety net: encode to latin-1, replacing anything left over
    return s.encode("latin-1", errors="replace").decode("latin-1")


class StateCheckReport(FPDF):
    """Thin wrapper around FPDF with a few helpers for this project."""

    def header(self) -> None:
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(30, 60, 120)
        self.cell(
            0, 10,
            _clean("FPGA StateCheck - Digital Circuit Verification Report"),
            ln=True, align="C"
        )
        self.set_draw_color(30, 60, 120)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(4)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        self.cell(
            0, 10,
            _clean(
                f"Page {self.page_no()}/{{nb}}  |  Generated "
                f"{datetime.now().strftime('%Y-%m-%d %H:%M')}"
            ),
            align="C"
        )

    def section_title(self, title: str) -> None:
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(20, 80, 160)
        self.cell(0, 8, _clean(title), ln=True)
        self.set_draw_color(20, 80, 160)
        self.line(10, self.get_y(), 80, self.get_y())
        self.ln(3)

    def body_text(self, text: str) -> None:
        self.set_font("Helvetica", "", 10)
        self.set_text_color(0, 0, 0)
        self.multi_cell(0, 5, _clean(text))
        self.ln(1)

    def key_value(self, key: str, value: str) -> None:
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(0, 0, 0)
        self.cell(55, 6, _clean(key + ":"), border=0)
        self.set_font("Helvetica", "", 10)
        self.cell(0, 6, _clean(str(value)), ln=True)

    def bullet(self, text: str, indent: int = 5) -> None:
        self.set_font("Helvetica", "", 10)
        self.set_x(self.l_margin + indent)
        self.multi_cell(0, 5, _clean(f"* {text}"))


def generate_report(
    auto: Automaton,
    audit: Dict[str, Any],
    extra_notes: Optional[str] = None,
) -> bytes:
    """
    Build a complete PDF report for a single-circuit audit and
    return the PDF as raw bytes (suitable for st.download_button).
    """
    pdf = StateCheckReport()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # ---- Overview ----
    pdf.section_title("1. Circuit Overview")
    pdf.key_value("Module / Name", auto.name)
    pdf.key_value("States |Q|", str(len(auto.states)))
    pdf.key_value("Alphabet |Sigma|", str(len(auto.alphabet)))
    pdf.key_value("Initial state q0", str(auto.initial_state))
    pdf.key_value("Moore outputs defined", str(len(auto.outputs)))
    pdf.ln(2)

    # ---- State list ----
    pdf.section_title("2. State Set Q")
    pdf.body_text(", ".join(sorted(auto.states)) if auto.states else "(none)")
    pdf.ln(1)

    # ---- Alphabet ----
    pdf.section_title("3. Input Alphabet Sigma")
    pdf.body_text(", ".join(sorted(auto.alphabet)) if auto.alphabet else "(none)")
    pdf.ln(1)

    # ---- Transitions ----
    pdf.section_title("4. Transition Function delta")
    if not auto.transitions:
        pdf.body_text("(no transitions defined)")
    else:
        for src in sorted(auto.transitions):
            for sym in sorted(auto.transitions[src]):
                dst = auto.transitions[src][sym]
                line = auto.get_line(src, sym)
                ln_str = f"  (Verilog line {line})" if line is not None else ""
                pdf.bullet(f"delta({src}, {sym}) -> {dst}{ln_str}")
    pdf.ln(2)

    # ---- Reachability ----
    pdf.section_title("5. State Reachability Analysis")
    reach = audit.get("reachability", {})
    pdf.key_value("Reachable states", str(reach.get("count_reachable", 0)))
    pdf.key_value("Unreachable states", str(reach.get("count_unreachable", 0)))
    if reach.get("unreachable"):
        pdf.body_text("Unreachable: " + ", ".join(reach["unreachable"]))
        pdf.body_text(
            "WARNING: Unreachable states may indicate dead code or a design error."
        )
    else:
        pdf.body_text("All states are reachable from the initial state.")
    pdf.ln(2)

    # ---- Completeness ----
    pdf.section_title("6. Transition Completeness")
    comp = audit.get("completeness", {})
    if comp.get("complete"):
        pdf.body_text(
            "The transition function is complete - every state has a defined "
            "successor for every input symbol."
        )
    else:
        pdf.body_text(
            f"INCOMPLETE: {comp.get('count_missing', 0)} missing transition(s):"
        )
        for s, a in comp.get("missing", []):
            pdf.bullet(f"delta({s}, {a}) is undefined")
    pdf.ln(2)

    # ---- Validity ----
    pdf.section_title("7. Invalid Transition Check")
    val = audit.get("validity", {})
    if val.get("valid"):
        pdf.body_text("No invalid transitions detected.")
    else:
        pdf.body_text(f"{val.get('count', 0)} problem(s) found:")
        for p in val.get("problems", []):
            pdf.bullet(p.get("message", str(p)))
    pdf.ln(2)

    # ---- Minimization ----
    pdf.section_title("8. DFA Minimization Summary")
    mini = audit.get("minimization", {})
    pdf.key_value(
        "Original reachable states",
        str(mini.get("original_reachable_states", "-")),
    )
    pdf.key_value(
        "States after minimization",
        str(mini.get("minimized_states", "-")),
    )
    pdf.key_value("State reduction", str(mini.get("reduction", "-")))
    pdf.ln(2)

    # ---- Extra notes ----
    if extra_notes:
        pdf.section_title("9. Additional Notes")
        pdf.body_text(extra_notes)

    # ---- Footer disclaimer ----
    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(100, 100, 100)
    pdf.multi_cell(
        0, 4,
        _clean(
            "This report was generated automatically by FPGA StateCheck, "
            "a Theory of Computation + Digital Electronics educational tool. "
            "Results are based on the formal model extracted from the supplied "
            "Verilog / JSON."
        ),
    )

    # Output as bytes
    return pdf.output(dest="S").encode("latin-1")



def generate_equivalence_report(
    auto_a: Automaton,
    auto_b: Automaton,
    eq_result: Dict[str, Any],
) -> bytes:
    """PDF report specialised for the Equivalence Checker tab."""
    pdf = StateCheckReport()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.section_title("Equivalence Checking Report")
    pdf.key_value("Machine A", auto_a.name)
    pdf.key_value("Machine B", auto_b.name)
    pdf.ln(2)

    if eq_result.get("equivalent"):
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(0, 130, 0)
        pdf.cell(
            0, 8,
            _clean("RESULT: The two machines are EQUIVALENT"),
            ln=True,
        )
        pdf.set_text_color(0, 0, 0)
        pdf.body_text(
            "They produce identical Moore outputs on every input word "
            "and have the same language."
        )
    else:
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(180, 0, 0)
        pdf.cell(
            0, 8,
            _clean("RESULT: The two machines are NOT equivalent"),
            ln=True,
        )
        pdf.set_text_color(0, 0, 0)
        cex = eq_result.get("counterexample")
        if cex is not None:
            word = " ".join(cex) if cex else "(empty word)"
            pdf.body_text(f"Shortest distinguishing word: {word}")
            pdf.body_text(
                "On this input the two machines reach states that differ "
                "in their Moore output (or one machine becomes stuck)."
            )
        else:
            pdf.body_text("A distinguishing behaviour was found.")

    pdf.ln(4)
    pdf.section_title("Machine A - Summary")
    pdf.key_value("States", str(len(auto_a.states)))
    pdf.key_value("Alphabet", ", ".join(sorted(auto_a.alphabet)))
    pdf.key_value("Initial", str(auto_a.initial_state))

    pdf.ln(2)
    pdf.section_title("Machine B - Summary")
    pdf.key_value("States", str(len(auto_b.states)))
    pdf.key_value("Alphabet", ", ".join(sorted(auto_b.alphabet)))
    pdf.key_value("Initial", str(auto_b.initial_state))

    return pdf.output(dest="S").encode("latin-1")
