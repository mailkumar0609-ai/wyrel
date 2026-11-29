"""Bug factory: inject realistic RTL bugs into a working design.

Each operator finds every match site and yields one mutant per site, so a
single design produces many candidate tasks. Comments and the module port
list are never mutated (the fix must not require changing the interface).
"""
import re
from dataclasses import dataclass


@dataclass
class Mutant:
    operator: str
    description: str
    line: int
    source: str


def _bump_const(m):
    """N'dV -> N'd(V+1), keeping the prefix (operator/whitespace) intact."""
    return f"{m.group(1)}{m.group(2)}'d{int(m.group(3)) + 1}"


def _hex_plus_one(m):
    w, v = int(m.group(1)), int(m.group(2), 16)
    return f"{w}'h{((v + 1) % (1 << w)):0{len(m.group(2))}X}"


def _hex_flip_msb(m):
    w, v = int(m.group(1)), int(m.group(2), 16)
    return f"{w}'h{(v ^ (1 << (w - 1))):0{len(m.group(2))}X}"


def _shrink_width(m):
    hi = int(m.group(1))
    return f"[{hi - 1}:0]" if hi > 0 else m.group(0)


# (name, regex, replacement: str template or function, description, flags)
OPERATORS = [
    # arithmetic / logic operators
    ("op_plus_minus",  r"(\w)\s*\+\s*(\d+'d\d+|\d+)", r"\1 - \2", "arithmetic + changed to -", 0),
    ("op_minus_plus",  r"(\w)\s*-\s*(\d+'d\d+|\d+)", r"\1 + \2", "arithmetic - changed to +", 0),
    ("eq_to_neq",      r"==", "!=", "equality inverted", 0),
    ("neq_to_eq",      r"!=", "==", "inequality inverted", 0),
    ("logic_and_or",   r"&&", "||", "logical AND changed to OR", 0),
    ("logic_or_and",   r"\|\|", "&&", "logical OR changed to AND", 0),
    ("bit_and_or",     r"(?<![&])&(?![&])", "|", "bitwise AND changed to OR", 0),
    ("bit_xor_or",     r"\^", "|", "XOR changed to OR", 0),
    ("shift_swap_l",   r"<<", ">>", "shift direction reversed (<< to >>)", 0),
    ("shift_swap_r",   r">>", "<<", "shift direction reversed (>> to <<)", 0),
    ("rel_lt_le",      r" < ", " <= ", "< changed to <= (boundary bug)", 0),
    ("rel_le_lt",      r"(?<=\w) <= (?=\d)", " < ", "<= changed to < (boundary bug)", 0),
    ("drop_negation",  r"!(?!=)(\w+)", r"\1", "logical negation removed", 0),
    ("drop_bitnot",    r"~(\w+)", r"\1", "bitwise NOT removed", 0),
    # constants
    ("reset_value",    r"(<=\s*)(\d+)'d0\b", r"\1\2'd1", "wrong reset/clear value", 0),
    ("bit_const_flip", r"1'b([01])", lambda m: "1'b" + ("0" if m.group(1) == "1" else "1"),
                       "single-bit constant flipped", 0),
    ("const_off_by_one", r"((?:==|!=|<|>)\s*)(\d+)'d(\d+)", _bump_const,
                       "off-by-one in comparison constant", 0),
    ("hex_off_by_one", r"(\d+)'h([0-9A-Fa-f]+)", _hex_plus_one, "hex constant off by one (address/code/magic value)", 0),
    ("hex_flip_msb",   r"(\d+)'h([0-9A-Fa-f]+)", _hex_flip_msb, "wrong high bit in hex constant", 0),
    ("var_off_by_one_up",   r"((?:==|!=|>=| > | < )\s*)([A-Za-z_]\w*)(?![\w\[(])", r"\1(\2 + 1)",
                            "comparison against a signal off by one (+1)", 0),
    ("var_off_by_one_down", r"((?:==|!=|>=| > | < )\s*)([A-Za-z_]\w*)(?![\w\[(])", r"\1(\2 - 1)",
                            "comparison against a signal off by one (-1)", 0),
    ("case_label",     r"(^\s*)(\d+)'d(\d+)(?=\s*:)", _bump_const, "wrong case label", re.M),
    # control flow / structure
    ("if_invert",      r"if \(((?:[^()\n]|\([^()\n]*\))*)\)", r"if (!(\1))", "if-condition inverted", 0),
    ("ternary_swap",   r"\? ([^:;?\n]+?) : ([^;\n]+);", r"? \2 : \1;", "ternary branches swapped", 0),
    ("width_trunc",    r"\[(\d+):0\]", _shrink_width, "bit width truncated by one", 0),
    ("blocking_assign", r"(\w+(?:\[\w+\])?)\s*<=\s*(?!\d)", r"\1 = ", "non-blocking changed to blocking", 0),
    ("edge_flip",      r"posedge clk", "negedge clk", "wrong clock edge", 0),
]


def _line_of(src: str, pos: int) -> int:
    return src.count("\n", 0, pos) + 1


def _protected_spans(src: str):
    """Comments and the module header/port list: never mutated."""
    spans = [m.span() for m in re.finditer(r"//[^\n]*|/\*.*?\*/", src, flags=re.S)]
    hdr = re.search(r"module\s+\w+\s*(?:#\s*\(.*?\)\s*)?\(.*?\);", src, flags=re.S)
    if hdr:
        spans.append(hdr.span())
    spans += [m.span() for m in re.finditer(r"^[ \t]*(?:input|output|inout)\b[^;]*;", src, flags=re.M)]
    return spans


def _in_parens(src: str, pos: int) -> bool:
    line_start = src.rfind("\n", 0, pos) + 1
    seg = src[line_start:pos]
    return seg.count("(") > seg.count(")")


COMPARISON_ONLY = {"rel_le_lt"}   # '<=' is also the non-blocking assignment operator


def generate_mutants(src: str):
    protected = _protected_spans(src)
    for name, pattern, repl, desc, flags in OPERATORS:
        for m in re.finditer(pattern, src, flags):
            if any(a <= m.start() < b for a, b in protected):
                continue
            if name in COMPARISON_ONLY and not _in_parens(src, m.start()):
                continue
            new = repl(m) if callable(repl) else m.expand(repl)
            mutated = src[:m.start()] + new + src[m.end():]
            if mutated != src:
                yield Mutant(name, desc, _line_of(src, m.start()), mutated)
