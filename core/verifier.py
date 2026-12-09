# core/verifier.py
"""
Theory-of-Computation verification algorithms for FPGA StateCheck.

Implements from scratch:

  1. State Reachability          (BFS / DFS)
  2. Completeness Check          (missing transitions)
  3. Invalid Transition Check
  4. DFA Minimization            (table-filling / partition refinement)
  5. Language Equivalence        (product automaton + shortest counter-example)

All algorithms operate on the Automaton class defined in automaton.py.
"""

from __future__ import annotations

from collections import deque, defaultdict
from typing import Dict, List, Optional, Set, Tuple, Any

from .automaton import Automaton


# =====================================================================
# 1. State Reachability
# =====================================================================

def reachable_states(auto: Automaton, method: str = "bfs") -> Set[str]:
    """
    Return the set of states reachable from the initial state.

    method : "bfs" | "dfs"
    """
    if auto.initial_state is None:
        return set()

    visited: Set[str] = set()
    if method == "dfs":
        stack = [auto.initial_state]
        while stack:
            s = stack.pop()
            if s in visited:
                continue
            visited.add(s)
            for a in auto.alphabet:
                nxt = auto.delta(s, a)
                if nxt is not None and nxt not in visited:
                    stack.append(nxt)
    else:  # BFS (default)
        q = deque([auto.initial_state])
        visited.add(auto.initial_state)
        while q:
            s = q.popleft()
            for a in auto.alphabet:
                nxt = auto.delta(s, a)
                if nxt is not None and nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
    return visited


def unreachable_states(auto: Automaton) -> Set[str]:
    """States that can never be entered from the initial state."""
    return auto.states - reachable_states(auto)


def reachability_report(auto: Automaton) -> Dict[str, Any]:
    """Convenience wrapper returning a structured report."""
    reach = reachable_states(auto)
    unreach = auto.states - reach
    return {
        "reachable": sorted(reach),
        "unreachable": sorted(unreach),
        "all_reachable": len(unreach) == 0,
        "count_reachable": len(reach),
        "count_unreachable": len(unreach),
    }


# =====================================================================
# 2. Completeness Check
# =====================================================================

def missing_transitions(auto: Automaton) -> List[Tuple[str, str]]:
    """
    Return every (state, symbol) pair for which δ is undefined.
    """
    missing: List[Tuple[str, str]] = []
    for s in sorted(auto.states):
        for a in sorted(auto.alphabet):
            if auto.delta(s, a) is None:
                missing.append((s, a))
    return missing


def is_complete(auto: Automaton) -> bool:
    return len(missing_transitions(auto)) == 0


def completeness_report(auto: Automaton) -> Dict[str, Any]:
    miss = missing_transitions(auto)
    return {
        "complete": len(miss) == 0,
        "missing": miss,
        "count_missing": len(miss),
    }


# =====================================================================
# 3. Invalid Transition Check
# =====================================================================

def invalid_transitions(auto: Automaton) -> List[Dict[str, Any]]:
    """
    Detect transitions that point to a non-existent state or
    use a symbol that is not in the declared alphabet.
    """
    problems: List[Dict[str, Any]] = []

    for src, mapping in auto.transitions.items():
        if src not in auto.states:
            problems.append({
                "type": "unknown_source",
                "state": src,
                "message": f"Source state '{src}' is not in Q",
            })
            continue
        for sym, dst in mapping.items():
            if sym not in auto.alphabet:
                problems.append({
                    "type": "unknown_symbol",
                    "state": src,
                    "symbol": sym,
                    "dest": dst,
                    "message": f"Symbol '{sym}' not in Σ",
                    "line": auto.get_line(src, sym),
                })
            if dst not in auto.states:
                problems.append({
                    "type": "unknown_dest",
                    "state": src,
                    "symbol": sym,
                    "dest": dst,
                    "message": f"Destination '{dst}' is not in Q",
                    "line": auto.get_line(src, sym),
                })
    return problems


def invalid_report(auto: Automaton) -> Dict[str, Any]:
    probs = invalid_transitions(auto)
    return {
        "valid": len(probs) == 0,
        "problems": probs,
        "count": len(probs),
    }


# =====================================================================
# 4. DFA Minimization – Table-Filling Algorithm
# =====================================================================

def minimize_dfa(auto: Automaton) -> Automaton:
    """
    Hopcroft-style / table-filling minimization.

    Returns a new Automaton that is the minimal DFA accepting the
    same language (and producing the same Moore outputs).
    Unreachable states are discarded first.
    """
    # ---- 0. Work only on the reachable part ----
    reach = reachable_states(auto)
    if not reach:
        return empty_copy(auto)

    states = sorted(reach)
    n = len(states)
    idx = {s: i for i, s in enumerate(states)}

    # ---- 1. Initial distinction by outputs (Moore) ----
    # Two states are distinguishable if their outputs differ.
    dist = [[False] * n for _ in range(n)]

    for i in range(n):
        for j in range(i):
            out_i = auto.outputs.get(states[i], "")
            out_j = auto.outputs.get(states[j], "")
            if out_i != out_j:
                dist[i][j] = dist[j][i] = True

    # ---- 2. Fixed-point propagation ----
    changed = True
    while changed:
        changed = False
        for i in range(n):
            for j in range(i):
                if dist[i][j]:
                    continue
                # Check whether any symbol leads to a distinguished pair
                for a in auto.alphabet:
                    ni = auto.delta(states[i], a)
                    nj = auto.delta(states[j], a)
                    if ni is None or nj is None:
                        # treat missing as distinguishing
                        if ni != nj:
                            dist[i][j] = dist[j][i] = True
                            changed = True
                            break
                        continue
                    ii, jj = idx.get(ni), idx.get(nj)
                    if ii is None or jj is None:
                        continue
                    if dist[ii][jj]:
                        dist[i][j] = dist[j][i] = True
                        changed = True
                        break

    # ---- 3. Build equivalence classes ----
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x: int, y: int) -> None:
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[ry] = rx

    for i in range(n):
        for j in range(i):
            if not dist[i][j]:
                union(i, j)

    classes: Dict[int, List[str]] = defaultdict(list)
    for i, s in enumerate(states):
        classes[find(i)].append(s)

    # Representative of each class (the lexicographically smallest name)
    rep_of: Dict[str, str] = {}
    for members in classes.values():
        rep = sorted(members)[0]
        for m in members:
            rep_of[m] = rep

    # ---- 4. Construct the minimal automaton ----
    mini = Automaton(name=f"{auto.name}_min")
    mini.alphabet = set(auto.alphabet)

    for rep in set(rep_of.values()):
        mini.add_state(rep, output=auto.outputs.get(rep, ""))

    # Initial state
    if auto.initial_state in rep_of:
        mini.set_initial(rep_of[auto.initial_state])

    # Transitions (only from representatives)
    for src_rep in mini.states:
        for a in mini.alphabet:
            # Any member of the class may be used to look up the transition
            orig_src = src_rep          # representative itself is a member
            dst = auto.delta(orig_src, a)
            if dst is not None and dst in rep_of:
                mini.add_transition(src_rep, a, rep_of[dst])

    mini._normalize()
    return mini


def empty_copy(auto: Automaton) -> Automaton:
    """Return an empty automaton that keeps the original name."""
    a = Automaton(name=auto.name)
    a.alphabet = set(auto.alphabet)
    return a


def minimization_report(auto: Automaton) -> Dict[str, Any]:
    """Run minimization and return a comparison summary."""
    original_size = len(reachable_states(auto))
    mini = minimize_dfa(auto)
    return {
        "original_reachable_states": original_size,
        "minimized_states": len(mini.states),
        "reduction": original_size - len(mini.states),
        "minimized": mini,
    }


# =====================================================================
# 5. Equivalence Checking – Product Automaton
# =====================================================================

def are_equivalent(
    a: Automaton,
    b: Automaton,
    return_counterexample: bool = True,
) -> Tuple[bool, Optional[List[str]]]:
    """
    Decide whether two DFAs accept the same language
    (and produce identical Moore outputs on every reachable state).

    Returns
    -------
    (True, None)                         if equivalent
    (False, counterexample_word)         otherwise
        The counterexample is a shortest word that leads the two
        machines to states with different outputs (or one machine
        gets stuck while the other does not).
    """
    # Alphabet must be identical for a meaningful comparison
    if a.alphabet != b.alphabet:
        # We still proceed, using the union; missing symbols act as sinks
        pass

    sigma = sorted(a.alphabet | b.alphabet)

    if a.initial_state is None or b.initial_state is None:
        return (a.initial_state == b.initial_state, None)

    # BFS on the product graph, recording the path that reaches each pair
    start = (a.initial_state, b.initial_state)
    visited: Set[Tuple[str, str]] = set()
    parent: Dict[Tuple[str, str], Tuple[Tuple[str, str], str]] = {}
    q = deque([start])
    visited.add(start)

    def outputs_differ(p: str, q_: str) -> bool:
        return a.outputs.get(p, "") != b.outputs.get(q_, "")

    # Immediate difference already at the start
    if outputs_differ(*start):
        return (False, []) if return_counterexample else (False, None)

    while q:
        p, r = q.popleft()

        for sym in sigma:
            np = a.delta(p, sym)
            nr = b.delta(r, sym)

            # One machine can move, the other cannot → distinguishable
            if (np is None) != (nr is None):
                if return_counterexample:
                    # reconstruct word
                    word = _reconstruct_word(parent, (p, r), start) + [sym]
                    return False, word
                return False, None

            if np is None:          # both stuck – ignore
                continue

            pair = (np, nr)
            if pair in visited:
                continue
            visited.add(pair)
            parent[pair] = ((p, r), sym)

            if outputs_differ(np, nr):
                if return_counterexample:
                    word = _reconstruct_word(parent, pair, start)
                    return False, word
                return False, None

            q.append(pair)

    return True, None


def _reconstruct_word(
    parent: Dict[Tuple[str, str], Tuple[Tuple[str, str], str]],
    node: Tuple[str, str],
    start: Tuple[str, str],
) -> List[str]:
    """Walk the parent pointers backwards to recover the input word."""
    word: List[str] = []
    cur = node
    while cur != start:
        prev, sym = parent[cur]
        word.append(sym)
        cur = prev
    word.reverse()
    return word


def equivalence_report(a: Automaton, b: Automaton) -> Dict[str, Any]:
    """Structured result of an equivalence query."""
    eq, cex = are_equivalent(a, b, return_counterexample=True)
    return {
        "equivalent": eq,
        "counterexample": cex,
        "counterexample_str": "".join(cex) if cex is not None else None,
    }


# =====================================================================
# Master audit – runs every check and returns a single report dict
# =====================================================================

def full_audit(auto: Automaton) -> Dict[str, Any]:
    """
    Run all four verification algorithms on a single automaton
    and return a comprehensive report.
    """
    return {
        "name": auto.name,
        "reachability": reachability_report(auto),
        "completeness": completeness_report(auto),
        "validity": invalid_report(auto),
        "minimization": {
            k: v for k, v in minimization_report(auto).items()
            if k != "minimized"          # the Automaton object itself is large
        },
        "minimized_automaton": minimization_report(auto)["minimized"],
    }