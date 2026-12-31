"""Bounded CPU reference for the hamiltonian action."""

import json

import math

import re

from fractions import Fraction

import numpy as np

VERSION = "0.3.0"

MAX_QUBITS = 6

UNITS = {"hartree", "eV", "rad/s", "dimensionless"}

PAULI = {
    "I": np.eye(2, dtype=complex),
    "X": np.array([[0, 1], [1, 0]], dtype=complex),
    "Y": np.array([[0, -1j], [1j, 0]], dtype=complex),
    "Z": np.diag([1, -1]).astype(complex),
}

def scalar(value, label):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{label}: finite real number required")
    return float(value)

def integer(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label}: integer in [{low}, {high}] required")
    return value

def complex_json(array):
    return {"real": array.real.tolist(), "imag": array.imag.tolist()}

INDEXED_TERM = re.compile(r"\s*(?:\(([^()\s]+)\)|([-+]?[0-9][0-9.eE+-]*))\s*\[([^\]]*)\]\s*(\+(?=\s*\S)|$)")

INDEXED_FACTOR = re.compile(r"([XYZ])([0-9]+)")

INDEXED_CONVENTION = "OpenFermion/HamLib index 0 is the leftmost (most significant) Pauli; index k is the k-th from the left"

def indexed_terms(text, n):
    """Strictly parse OpenFermion/HamLib text such as '-0.5 [Z0 Z1] +\\n(0.2+0j) []'."""
    if not isinstance(text, str) or not text.strip() or len(text) > 200_000:
        raise ValueError("terms text: nonempty bounded string required")
    terms, position = [], 0
    while position < len(text):
        match = INDEXED_TERM.match(text, position)
        if not match or match.end() == position:
            raise ValueError(f"terms text: cannot parse at character {position}")
        value = complex(match.group(1) or match.group(2))
        if value.imag != 0:
            raise ValueError("terms text: nonzero imaginary coefficient; Hermitian real form required")
        word = ["I"] * n
        for factor in match.group(3).split():
            parts = INDEXED_FACTOR.fullmatch(factor)
            if not parts or int(parts.group(2)) >= n:
                raise ValueError(f"terms text: factor {factor!r} needs X/Y/Z and index below n_qubits")
            index = int(parts.group(2))
            if word[index] != "I":
                raise ValueError(f"terms text: qubit {index} repeated within one term")
            word[index] = parts.group(1)
        terms.append({"pauli": "".join(word), "coefficient": scalar(value.real, "coefficient")})
        position = match.end()
    return terms

def normalize_text_terms(request):
    """Return a copy with indexed text converted to explicit Pauli words, plus provenance."""
    compare = request.get("compare")
    text_left = isinstance(request.get("terms"), str)
    text_right = isinstance(compare, dict) and isinstance(compare.get("terms"), str)
    if not (text_left or text_right):
        return request, None
    n = request.get("n_qubits")
    if isinstance(n, str) and re.fullmatch(r"[1-9]", n):
        n = int(n)  # typed transports substitute every field as a string
    n = integer(n, "n_qubits", 1, MAX_QUBITS)
    request = dict(request, n_qubits=n)
    source = {"format": "openfermion_indexed_text", "convention": INDEXED_CONVENTION}
    if text_left:
        request["terms"] = indexed_terms(request["terms"], n)
        source["terms_parsed"] = len(request["terms"])
        source["constant"] = math.fsum(t["coefficient"] for t in request["terms"] if set(t["pauli"]) == {"I"})
    if text_right:
        request["compare"] = {**compare, "terms": indexed_terms(compare["terms"], n)}
        source["compare_terms_parsed"] = len(request["compare"]["terms"])
    return request, source

def hamiltonian(request):
    n = integer(request["n_qubits"], "n_qubits", 1, MAX_QUBITS)
    if request["energy_unit"] not in UNITS:
        raise ValueError("energy_unit: unsupported; no implicit conversions")
    terms = request["terms"]
    if not isinstance(terms, list) or not 1 <= len(terms) <= 256:
        raise ValueError("terms: 1 to 256 Pauli terms required")
    matrix = np.zeros((2 ** n, 2 ** n), dtype=complex)
    for term in terms:
        if not isinstance(term, dict) or set(term) != {"pauli", "coefficient"}:
            raise ValueError("term: exactly pauli and coefficient required")
        word = term["pauli"]
        if not isinstance(word, str) or len(word) != n or set(word) - set(PAULI):
            raise ValueError("pauli: one I/X/Y/Z per qubit required")
        coefficient = scalar(term["coefficient"], "coefficient")
        product = np.array([[1]], dtype=complex)
        for letter in word:
            product = np.kron(product, PAULI[letter])
        matrix += coefficient * product
    return matrix

def exact_decimal(value):
    """Exact value of the decimal the user wrote, not its binary float approximation.

    repr() gives the shortest decimal that round-trips to the same float, so 0.1
    becomes 1/10 and 0.1 + 0.2 sums exactly to 3/10, the same as 0.3.
    """
    return Fraction(value) if type(value) is int else Fraction(repr(float(value)))

def parse_order(order):
    """Accept a list of labels, or 'a,b,c' from typed transports; 'unknown' means not supplied."""
    if isinstance(order, str):
        if order.strip().lower() == 'unknown':
            return None
        return [label.strip() for label in order.split(',')]
    return order

def difference_kind(left, right):
    if right == 0:
        return 'missing_on_right'
    if left == 0:
        return 'missing_on_left'
    if left == -right:
        return 'sign_flipped'
    return 'value_changed'

def compare_paulis(r, other):
    keys = {'energy_unit', 'terms', 'left_order', 'right_order'}
    if not isinstance(other, dict) or set(other) != keys:
        raise ValueError(f'compare requires exactly {sorted(keys)}; use null or "unknown" for unknown order')
    if other['energy_unit'] != r['energy_unit']:
        raise ValueError('comparison requires identical stated units; no implicit conversion')
    n = r['n_qubits']
    hamiltonian(dict(n_qubits=n, energy_unit=other['energy_unit'], terms=other['terms']))
    left, right = parse_order(other['left_order']), parse_order(other['right_order'])
    for order in (left, right):
        if order is not None and not (isinstance(order,list) and len(order)==n and
                all(isinstance(s,str) and s.strip()==s and 1<=len(s)<=64 for s in order) and len(set(order))==n):
            raise ValueError('order requires distinct nonempty physical wire labels from left to right')
    if left is None or right is None:
        return {'verdict':'underdetermined','reason':'physical wire order missing; do not infer it from a drawing'}
    if set(left)!=set(right):
        raise ValueError('both orders must name the same physical wires')
    def coefficients(terms, indices):
        values = {}
        for term in terms:
            word = ''.join(term['pauli'][i] for i in indices)
            values[word] = values.get(word, 0) + exact_decimal(term['coefficient'])
        return values
    a = coefficients(r['terms'], range(n))
    b = coefficients(other['terms'], [right.index(label) for label in left])
    diffs = [word for word in sorted(a.keys() | b.keys()) if a.get(word, 0) != b.get(word, 0)]
    if not diffs:
        return {'verdict':'equal','order':left}
    # Every difference is listed (at most 512 with 256 terms per side); the container's
    # chat summary may trim this list, but result.json always keeps all of it.
    listed = []
    for word in diffs:
        x, y = a.get(word, 0), b.get(word, 0)
        listed.append({'pauli': word, 'kind': difference_kind(x, y), 'left_coefficient': float(x),
                       'right_coefficient': float(y), 'left_coefficient_exact': str(x),
                       'right_coefficient_exact': str(y)})
    first = listed[0]
    return {'verdict':'different','order':left,
            'witness':{k: first[k] for k in ('pauli','left_coefficient_exact','right_coefficient_exact')},
            'difference_count': len(diffs), 'differences': listed,
            'difference_counts_by_kind': {k: sum(difference_kind(a.get(w,0), b.get(w,0)) == k for w in diffs)
                                          for k in ('missing_on_right','missing_on_left','sign_flipped','value_changed')}}

def with_term_source(result, source):
    # dispatch moves this private key into provenance.
    return {**result, "_term_source": source} if source else result

def inspect_hamiltonian(r):
    r, source = normalize_text_terms(r)
    h = hamiltonian(r)
    comparison = {'comparison':compare_paulis(r,r['compare'])} if 'compare' in r else {}
    return with_term_source({**comparison, "matrix": complex_json(h), "dimension": len(h),
            "trace": float(np.trace(h).real),
            "hermitian_residual": float(np.linalg.norm(h - h.conj().T))}, source)

OPERATIONS = {'hamiltonian': inspect_hamiltonian}

CONTRACTS = {'agents': [{'operation': 'hamiltonian', 'required': ['n_qubits', 'terms', 'energy_unit'], 'limits': 'At most six qubits; real coefficients; no molecular integrals or inferred unit conversions.'}], 'optional_fields': {'hamiltonian': ['compare']}}

def dispatch(request):
    """Return a bounded JSON envelope; invalid inputs cannot become success."""
    try:
        if not isinstance(request, dict) or request.get("operation") not in OPERATIONS:
            raise ValueError("known operation required")
        op = request["operation"]
        contract = next(c for c in CONTRACTS["agents"] if c["operation"] == op)
        allowed = {"operation", *contract["required"]}
        optional = set(CONTRACTS.get('optional_fields', {}).get(op, []))
        if not allowed <= set(request) or set(request) - allowed - optional:
            raise ValueError(f"exact fields required: {sorted(allowed)}")
        with np.errstate(all="raise"):
            result = OPERATIONS[op](request)
        term_source = result.pop("_term_source", None)
        envelope = {"status": "completed", "operation": op, "result": result,
                    "provenance": {"tool_version": VERSION, "numpy": np.__version__, "backend": "local_cpu",
                                   "basis_order": "leftmost Pauli is most significant qubit; lexicographic bitstrings",
                                   "energy_unit": request.get("energy_unit"), "limitations": contract["limits"]}}
        if term_source:
            envelope["provenance"]["term_source"] = term_source
        json.dumps(envelope, allow_nan=False)
        return envelope
    except (ValueError, KeyError, TypeError, OverflowError, FloatingPointError, np.linalg.LinAlgError) as exc:
        return {"status": "failed", "error": {"code": "INVALID_OR_UNSUPPORTED_INPUT", "message": str(exc)}}
