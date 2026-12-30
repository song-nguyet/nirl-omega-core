"""Mathematical and formal verification adapters (spec 5.4).

Distinguishes three kinds of result and never conflates them:
- formal_proof: only from a real theorem prover (Lean/Z3 adapter; NOT_RUN
  when the tool is absent on this machine).
- symbolic: SymPy exact simplification/identity checks.
- numerical: floating-point verification with stated tolerance; this is
  evidence, not proof.
"""
from __future__ import annotations

import shutil
import subprocess


def symbolic_identity(lhs: str, rhs: str) -> dict:
    """Check an algebraic identity symbolically with SymPy."""
    import sympy

    diff = sympy.simplify(sympy.sympify(lhs) - sympy.sympify(rhs))
    return {"kind": "symbolic", "lhs": lhs, "rhs": rhs,
            "difference_simplified": str(diff),
            "status": "PASS" if diff == 0 else "FAIL",
            "note": "symbolic identity check, not a formal proof of a theorem"}


def numerical_check(fn, expected: float, tol: float = 1e-9) -> dict:
    value = float(fn())
    err = abs(value - expected)
    return {"kind": "numerical", "value": value, "expected": expected,
            "abs_error": err, "tolerance": tol,
            "status": "PASS" if err <= tol else "FAIL",
            "note": "numerical evidence only; not a proof"}


def counterexample_search(predicate, domain) -> dict:
    """Search a finite domain for a counterexample; absence is not proof."""
    for x in domain:
        if not predicate(x):
            return {"kind": "counterexample_search", "status": "FAIL",
                    "counterexample": repr(x),
                    "note": "one counterexample refutes the universal claim"}
    return {"kind": "counterexample_search", "status": "INCONCLUSIVE",
            "counterexample": None,
            "note": "no counterexample in searched finite domain; not a proof"}


def theorem_prover_adapter(name: str = "lean") -> dict:
    """Formal proof backend adapter. NOT_RUN when tool absent; never invents."""
    exe = {"lean": "lean", "z3": "z3", "coq": "coqc"}.get(name)
    if exe is None:
        return {"kind": "formal_proof", "tool": name, "status": "NOT_RUN",
                "reason": f"unknown theorem prover {name!r}"}
    path = shutil.which(exe)
    if path is None:
        return {"kind": "formal_proof", "tool": name, "status": "NOT_RUN",
                "reason": f"{exe} not installed on this machine"}
    try:
        out = subprocess.run([path, "--version"], capture_output=True,
                             text=True, timeout=15, check=False)
        version = (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"kind": "formal_proof", "tool": name, "status": "NOT_RUN",
                "reason": f"version probe failed: {exc}"}
    return {"kind": "formal_proof", "tool": name, "status": "AVAILABLE",
            "version": version,
            "note": "adapter available; no proof has been run by this call"}
