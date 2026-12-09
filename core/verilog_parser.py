# core/verilog_parser.py
"""
Verilog FSM / DFA parser for FPGA StateCheck.

Extracts a formal Automaton from:
  1. Standard Verilog modules that use `parameter` state encodings
     and `always` + `case(state)` next-state logic.
  2. A simple JSON representation of an automaton.

The parser is intentionally educational and robust enough for the
four sample designs shipped with the tool.  Complex nested
procedural code is outside its scope.
"""

from __future__ import annotations

import re
import json
from typing import Dict, List, Optional, Set, Tuple, Any

from .automaton import Automaton, empty_automaton


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_verilog(source: str, name: str = "parsed") -> Automaton:
    """
    Parse a Verilog FSM source string into an Automaton.

    Raises ValueError on fatal syntax problems that prevent
    construction of a usable machine.
    """
    if not source or not source.strip():
        raise ValueError("Empty Verilog source")

    auto = empty_automaton(name=name)

    # 1. Extract module name (optional, just for nicer naming)
    mod = re.search(r"module\s+(\w+)", source, re.IGNORECASE)
    if mod:
        auto.name = mod.group(1)

    # 2. Extract state parameters  (parameter NAME = value;)
    states = _extract_parameters(source)
    if not states:
        raise ValueError("No state parameters found (expected `parameter STATE = ...`)")

    for s in states:
        auto.add_state(s)

    # 3. Guess initial state (first parameter or explicit reset assignment)
    initial = _extract_initial_state(source, states)
    auto.set_initial(initial)

    # 4. Extract alphabet symbols from input ports and conditions
    alphabet = _extract_alphabet(source)
    for a in alphabet:
        auto.add_symbol(a)

    # 5. Extract next-state transitions from case(state) blocks
    transitions, line_map = _extract_transitions(source, states, alphabet)
    for (src, sym), (dst, lineno) in transitions.items():
        auto.add_transition(src, sym, dst, line=lineno)

    # 6. Extract Moore outputs (optional)
    outputs = _extract_outputs(source, states)
    for st, out in outputs.items():
        auto.set_output(st, out)

    auto._normalize()
    return auto


def parse_json(text: str, name: str = "from_json") -> Automaton:
    """
    Parse a JSON description of an automaton.

    Expected schema (all keys optional except states & transitions):
    {
      "name": "my_fsm",
      "states": ["S0", "S1", ...],
      "alphabet": ["0", "1", ...],
      "initial": "S0",
      "transitions": {
          "S0": {"0": "S0", "1": "S1"},
          ...
      },
      "outputs": {"S0": "00", "S1": "01"}
    }
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON: {e}") from e

    auto = empty_automaton(name=data.get("name", name))

    for s in data.get("states", []):
        auto.add_state(str(s))

    for a in data.get("alphabet", []):
        auto.add_symbol(str(a))

    init = data.get("initial")
    if init is not None:
        auto.set_initial(str(init))
    elif auto.states:
        auto.set_initial(sorted(auto.states)[0])

    for src, mapping in data.get("transitions", {}).items():
        for sym, dst in mapping.items():
            auto.add_transition(str(src), str(sym), str(dst))

    for st, out in data.get("outputs", {}).items():
        auto.set_output(str(st), str(out))

    auto._normalize()
    return auto


def parse_any(text: str, name: str = "parsed") -> Automaton:
    """
    Auto-detect format: if the text looks like JSON, use the JSON parser,
    otherwise treat it as Verilog.
    """
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        return parse_json(text, name=name)
    return parse_verilog(text, name=name)


# ---------------------------------------------------------------------------
# Internal helpers – parameter / state extraction
# ---------------------------------------------------------------------------

def _extract_parameters(source: str) -> List[str]:
    """Return ordered list of state names declared with `parameter`."""
    # Matches: parameter RED = 2'b00;   or   parameter S0 = 0;
    pattern = re.compile(
        r"parameter\s+(\w+)\s*=\s*[^;]+;",
        re.IGNORECASE,
    )
    states = []
    seen = set()
    for m in pattern.finditer(source):
        name = m.group(1)
        # Heuristic: skip obvious non-state constants
        if name.upper() in {"WIDTH", "SIZE", "DEPTH", "ADDR", "DATA"}:
            continue
        if name not in seen:
            states.append(name)
            seen.add(name)
    return states


def _extract_initial_state(source: str, states: List[str]) -> str:
    """
    Try to discover the reset / initial state.
    Looks for `state <= SOME_STATE` inside a reset clause.
    Falls back to the first declared parameter.
    """
    # Common patterns:
    #   if (rst) state <= RED;
    #   if (rst) curr <= S_RED;
    reset_pat = re.compile(
        r"(?:if\s*\(\s*(?:rst|reset|areset|rst_n)\s*\)\s*"
        r"(?:\w+\s*<=\s*(\w+)))",
        re.IGNORECASE,
    )
    m = reset_pat.search(source)
    if m and m.group(1) in states:
        return m.group(1)

    # Alternative: look for non-blocking assignment after rst
    alt = re.compile(
        r"(?:rst|reset).*?<=\s*(\w+)",
        re.IGNORECASE | re.DOTALL,
    )
    m = alt.search(source)
    if m and m.group(1) in states:
        return m.group(1)

    return states[0] if states else "S0"


def _extract_alphabet(source: str) -> Set[str]:
    """
    Collect candidate input symbols from:
      - input port declarations
      - identifiers used in if-conditions inside the next-state logic
    """
    alphabet: Set[str] = set()

    # input ports (ignore clk, rst, and outputs)
    port_pat = re.compile(
        r"input\s+(?:wire\s+|reg\s+)?(?:\[[^\]]+\]\s*)?(\w+)",
        re.IGNORECASE,
    )
    ignore = {"clk", "clock", "rst", "reset", "rst_n", "areset", "aresetn"}
    for m in port_pat.finditer(source):
        name = m.group(1)
        if name.lower() not in ignore:
            alphabet.add(name)

    # Also harvest identifiers that appear in conditions
    # (btn_1, car_present, …)
    cond_pat = re.compile(r"\bif\s*\(\s*(!?)\s*(\w+)", re.IGNORECASE)
    for m in cond_pat.finditer(source):
        alphabet.add(m.group(2))

    # Guarantee at least a default symbol so the machine is never empty
    if not alphabet:
        alphabet.add("1")          # conventional “tick” / enable
    return alphabet


# ---------------------------------------------------------------------------
# Transition extraction (the hard part)
# ---------------------------------------------------------------------------

def _extract_transitions(
    source: str,
    states: List[str],
    alphabet: Set[str],
) -> Tuple[Dict[Tuple[str, str], Tuple[str, int]], Dict]:
    """
    Walk every `case (state_var)` block and collect
    (src_state, symbol) → (dst_state, lineno) mappings.

    The algorithm is deliberately simple:
      • locate each case item  STATE: ...
      • inside that item collect every  next_state = DEST;
      • try to associate a guarding condition (symbol) with it.
      • when no guard is present, the transition is treated as
        “for every symbol” (or a default catch-all).
    """
    result: Dict[Tuple[str, str], Tuple[str, int]] = {}

    # Normalise line numbers (1-based)
    lines = source.splitlines()
    line_starts = [0]
    for ln in lines:
        line_starts.append(line_starts[-1] + len(ln) + 1)

    def lineno_of(pos: int) -> int:
        for i, start in enumerate(line_starts):
            if start > pos:
                return i
        return len(lines)

    # Find all case items of the form  STATE_NAME :
    case_item = re.compile(
        r"(\w+)\s*:\s*begin(.*?)end",
        re.IGNORECASE | re.DOTALL,
    )

    for m in case_item.finditer(source):
        src = m.group(1)
        if src not in states:
            continue
        body = m.group(2)
        body_start = m.start(2)

        # Collect every next_state / next = DEST assignment
        assign_pat = re.compile(
            r"(?:next_state|next|curr)\s*=\s*(\w+)",
            re.IGNORECASE,
        )
        # Also the ternary form: next = cond ? A : B;
        ternary_pat = re.compile(
            r"(?:next_state|next)\s*=\s*(\w+)\s*\?\s*(\w+)\s*:\s*(\w+)",
            re.IGNORECASE,
        )

        # First handle ternary expressions (common in optimised code)
        for tm in ternary_pat.finditer(body):
            cond_sym = tm.group(1)
            dst_true = tm.group(2)
            dst_false = tm.group(3)
            pos = body_start + tm.start()
            ln = lineno_of(pos)
            if cond_sym in alphabet or cond_sym not in states:
                # treat the condition identifier as the symbol
                result[(src, cond_sym)] = (dst_true, ln)
                # and the complementary transition
                # (we invent a complementary symbol only if needed)
                comp = f"!{cond_sym}"
                result[(src, comp)] = (dst_false, ln)
                alphabet.add(cond_sym)
                alphabet.add(comp)
            else:
                # fallback – treat as unconditional
                result[(src, "_")] = (dst_true, ln)

        # Plain assignments – try to find a surrounding if
        for am in assign_pat.finditer(body):
            dst = am.group(1)
            if dst not in states and dst not in {"next_state", "next", "curr"}:
                # might be a constant; skip
                if dst not in states:
                    continue
            pos = body_start + am.start()
            ln = lineno_of(pos)

            # Look backwards a short distance for an if (symbol)
            preceding = body[max(0, am.start() - 80) : am.start()]
            if_m = re.search(
                r"if\s*\(\s*(!?)\s*(\w+)\s*\)",
                preceding,
                re.IGNORECASE,
            )
            if if_m:
                neg = if_m.group(1)
                sym = if_m.group(2)
                key_sym = f"!{sym}" if neg else sym
                alphabet.add(sym)
                alphabet.add(key_sym)
                result[(src, key_sym)] = (dst, ln)
            else:
                # No guard → default / unconditional transition
                # We record it under a special symbol "_" and later
                # expand it to every alphabet symbol that is still missing.
                result[(src, "_")] = (dst, ln)

    # Expand default (“_”) transitions to every missing symbol
    expanded: Dict[Tuple[str, str], Tuple[str, int]] = {}
    for (src, sym), (dst, ln) in result.items():
        if sym != "_":
            expanded[(src, sym)] = (dst, ln)
        else:
            for a in alphabet:
                if (src, a) not in result:
                    expanded[(src, a)] = (dst, ln)

    return expanded, {}


# ---------------------------------------------------------------------------
# Output extraction (Moore)
# ---------------------------------------------------------------------------

def _extract_outputs(source: str, states: List[str]) -> Dict[str, str]:
    """
    Very lightweight Moore-output extractor.
    Looks for case(state) blocks that assign to an output register
    and records the constant / expression on the right-hand side.
    """
    outputs: Dict[str, str] = {}

    # Find case items that look like output assignments
    #   STATE: out = value;
    #   STATE: begin out = value; end
    item_pat = re.compile(
        r"(\w+)\s*:\s*(?:begin\s*)?(\w+)\s*=\s*([^;]+);",
        re.IGNORECASE,
    )
    for m in item_pat.finditer(source):
        st = m.group(1)
        lhs = m.group(2)
        rhs = m.group(3).strip()
        if st in states and lhs.lower() not in {"next_state", "next", "state", "curr"}:
            outputs[st] = rhs
    return outputs