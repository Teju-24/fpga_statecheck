# core/automaton.py
"""
Formal DFA / FSM representation for FPGA StateCheck.
Supports Moore-style outputs and preserves Verilog source line numbers
for every transition (used by the verifier and report generator).
"""

from typing import Dict, Set, List, Optional, Tuple, Any
import copy


class Automaton:
    """
    Deterministic Finite Automaton / Finite-State Machine.

    Attributes
    ----------
    states : Set[str]
        Finite set of state names (Q).
    alphabet : Set[str]
        Input alphabet (Σ).
    transitions : Dict[str, Dict[str, str]]
        Transition function δ : Q × Σ → Q
        transitions[state][symbol] = next_state
    initial_state : str
        Start state q₀.
    outputs : Dict[str, str]
        Moore output function λ : Q → Output
        (empty dict if the machine has no outputs).
    line_numbers : Dict[Tuple[str, str], int]
        Maps (state, symbol) → original Verilog source line number.
        Used for diagnostics and PDF reports.
    name : str
        Optional human-readable name (usually the module name).
    """

    def __init__(
        self,
        states: Optional[Set[str]] = None,
        alphabet: Optional[Set[str]] = None,
        transitions: Optional[Dict[str, Dict[str, str]]] = None,
        initial_state: Optional[str] = None,
        outputs: Optional[Dict[str, str]] = None,
        line_numbers: Optional[Dict[Tuple[str, str], int]] = None,
        name: str = "unnamed",
    ):
        self.states: Set[str] = set(states) if states is not None else set()
        self.alphabet: Set[str] = set(alphabet) if alphabet is not None else set()
        self.transitions: Dict[str, Dict[str, str]] = (
            copy.deepcopy(transitions) if transitions is not None else {}
        )
        self.initial_state: Optional[str] = initial_state
        self.outputs: Dict[str, str] = (
            copy.deepcopy(outputs) if outputs is not None else {}
        )
        self.line_numbers: Dict[Tuple[str, str], int] = (
            copy.deepcopy(line_numbers) if line_numbers is not None else {}
        )
        self.name: str = name

        # Keep internal structures consistent
        self._normalize()

    # ------------------------------------------------------------------
    # Construction helpers
    # ------------------------------------------------------------------

    def add_state(self, state: str, output: Optional[str] = None) -> None:
        """Add a state (and optional Moore output)."""
        self.states.add(state)
        if output is not None:
            self.outputs[state] = output
        if state not in self.transitions:
            self.transitions[state] = {}

    def add_symbol(self, symbol: str) -> None:
        """Add a symbol to the alphabet."""
        self.alphabet.add(symbol)

    def add_transition(
        self,
        src: str,
        symbol: str,
        dst: str,
        line: Optional[int] = None,
    ) -> None:
        """
        Add (or overwrite) a transition δ(src, symbol) = dst.
        Optionally record the Verilog line number that produced it.
        """
        self.states.add(src)
        self.states.add(dst)
        self.alphabet.add(symbol)

        if src not in self.transitions:
            self.transitions[src] = {}
        self.transitions[src][symbol] = dst

        if line is not None:
            self.line_numbers[(src, symbol)] = line

    def set_initial(self, state: str) -> None:
        """Set the initial state (must already exist or will be added)."""
        self.states.add(state)
        self.initial_state = state
        if state not in self.transitions:
            self.transitions[state] = {}

    def set_output(self, state: str, output: str) -> None:
        """Assign a Moore output to a state."""
        self.states.add(state)
        self.outputs[state] = output

    # ------------------------------------------------------------------
    # Query helpers
    # ------------------------------------------------------------------

    def delta(self, state: str, symbol: str) -> Optional[str]:
        """Return δ(state, symbol) or None if undefined."""
        return self.transitions.get(state, {}).get(symbol)

    def is_complete(self) -> bool:
        """True iff every state has a transition for every symbol."""
        for s in self.states:
            for a in self.alphabet:
                if self.delta(s, a) is None:
                    return False
        return True

    def missing_transitions(self) -> List[Tuple[str, str]]:
        """Return list of (state, symbol) pairs that have no defined transition."""
        missing = []
        for s in sorted(self.states):
            for a in sorted(self.alphabet):
                if self.delta(s, a) is None:
                    missing.append((s, a))
        return missing

    def get_line(self, state: str, symbol: str) -> Optional[int]:
        """Return the Verilog line number of the transition, or None."""
        return self.line_numbers.get((state, symbol))

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def _normalize(self) -> None:
        """Ensure every state appears in the transitions dict."""
        for s in self.states:
            if s not in self.transitions:
                self.transitions[s] = {}
        # Guarantee initial state is present
        if self.initial_state is not None:
            self.states.add(self.initial_state)
            if self.initial_state not in self.transitions:
                self.transitions[self.initial_state] = {}

    def copy(self) -> "Automaton":
        """Deep copy of the automaton."""
        return Automaton(
            states=self.states,
            alphabet=self.alphabet,
            transitions=self.transitions,
            initial_state=self.initial_state,
            outputs=self.outputs,
            line_numbers=self.line_numbers,
            name=self.name,
        )

    def __str__(self) -> str:
        lines = [
            f"Automaton '{self.name}'",
            f"  States (Q)     : {sorted(self.states)}",
            f"  Alphabet (Σ)   : {sorted(self.alphabet)}",
            f"  Initial (q0)   : {self.initial_state}",
            f"  Outputs (λ)    : {self.outputs}",
            "  Transitions (δ):",
        ]
        for s in sorted(self.transitions):
            for a in sorted(self.transitions[s]):
                dst = self.transitions[s][a]
                ln = self.get_line(s, a)
                ln_str = f"  (line {ln})" if ln is not None else ""
                lines.append(f"    δ({s}, {a}) → {dst}{ln_str}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        return (
            f"Automaton(name={self.name!r}, "
            f"|Q|={len(self.states)}, |Σ|={len(self.alphabet)}, "
            f"q0={self.initial_state!r})"
        )


# Convenience factory used by the parser
def empty_automaton(name: str = "unnamed") -> Automaton:
    """Return a completely empty Automaton instance."""
    return Automaton(name=name)