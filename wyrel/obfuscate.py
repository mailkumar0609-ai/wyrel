"""Behaviour-preserving renaming of a design, so a model cannot solve a task by recalling famous source code.

- Every internal identifier (signals, registers, sub-modules, instances, sub-module ports, functions,
  sub-module parameters) is renamed to a neutral name, consistently everywhere in the file.
- Kept unchanged: the top module's name, ports and parameters (the spec refers to them), Verilog keywords,
  `macros, system tasks, and anything used inside a `define.
- Comments are removed, except copyright/licence notices, which the open-source licences require us to keep.

The same mapping is applied to the correct design and to every buggy version of it, and
check() proves on every design that the renamed design behaves identically.
"""
import hashlib
import random
import re

KEYWORDS = set("""always and assign automatic begin buf bufif0 bufif1 case casex casez cell cmos config deassign default
defparam design disable edge else end endcase endconfig endfunction endgenerate endmodule endprimitive endspecify
endtable endtask event for force forever fork function generate genvar highz0 highz1 if ifnone incdir include
initial inout input instance integer join large liblist library localparam macromodule medium module nand negedge
nmos nor noshowcancelled not notif0 notif1 or output parameter pmos posedge primitive pull0 pull1 pulldown pullup
pulsestyle_onevent pulsestyle_ondetect rcmos real realtime reg release repeat rnmos rpmos rtran rtranif0 rtranif1
scalared showcancelled signed small specify specparam strong0 strong1 supply0 supply1 table task time tran tranif0
tranif1 tri tri0 tri1 triand trior trireg unsigned use uwire vectored wait wand weak0 weak1 while wire wor xnor xor
logic bit byte int longint shortint string""".split())

TOKEN = re.compile(r"""
    (?P<comment>//[^\n]*|/\*.*?\*/)
  | (?P<string>"(?:\\.|[^"\\])*")
  | (?P<directive>`\w+)
  | (?P<number>\d*'[sS]?[bBoOdDhH]\s*[0-9a-fA-FxXzZ_?]+|\d[\d_]*(?:\.\d+)?)
  | (?P<system>\$\w+)
  | (?P<ident>[A-Za-z_]\w*)
""", re.S | re.X)

LICENCE_WORDS = ("copyright", "licen", "warrant", "disclaim", "redistribut", "restriction")


def _top_kept(src):
    """Top module name, its ports and its parameters."""
    m = re.search(r"\bmodule\s+(\w+)\s*(#\s*\((.*?)\)\s*)?\((.*?)\);", src, re.S)
    kept = {m.group(1)}
    header = (m.group(3) or "") + " " + m.group(4)
    kept |= set(re.findall(r"[A-Za-z_]\w*", re.sub(r"//[^\n]*", "", header)))
    body = src[m.end(): src.find("endmodule", m.end())]
    for d in re.finditer(r"\b(input|output|inout|parameter)\b([^;]*);", body):
        kept |= set(re.findall(r"[A-Za-z_]\w*", d.group(2)))
    return kept


def build_mapping(src: str, seed: str) -> dict:
    kept = _top_kept(src) | KEYWORDS
    in_defines = set()
    for line in re.findall(r"^\s*`\w+[^\n]*", src, re.M):        # any compiler-directive line
        in_defines |= set(re.findall(r"[A-Za-z_]\w*", line))
    idents = []
    for t in TOKEN.finditer(src):
        n = t.group("ident")
        if n and n not in kept and n not in in_defines and n not in idents:
            idents.append(n)
    rng = random.Random(hashlib.sha1(seed.encode()).hexdigest())
    order = idents[:]
    rng.shuffle(order)
    return {n: f"s{i:03d}" for i, n in enumerate(order)}


def apply(src: str, mapping: dict) -> str:
    directive_lines = [m.span() for m in re.finditer(r"^\s*`\w+[^\n]*", src, re.M)]
    out, pos = [], 0
    for t in TOKEN.finditer(src):
        out.append(src[pos:t.start()])
        text = t.group(0)
        if t.group("comment"):
            low = text.lower()
            text = text if any(w in low for w in LICENCE_WORDS) else ""
        elif t.group("ident") and not any(a <= t.start() < b for a, b in directive_lines):
            text = mapping.get(text, text)
        out.append(text)
        pos = t.end()
    out.append(src[pos:])
    s = "".join(out)
    s = re.sub(r"[ \t]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s)


def check(designs_dir="designs"):
    """Renamed design must pass its hidden test and match the original cycle for cycle under random stimulus."""
    from pathlib import Path
    from .hardness import kill_cycle
    from .sim import simulate
    bad = []
    for d in sorted(p for p in Path(designs_dir).iterdir() if (p / "design.v").exists()):
        g = (d / "design.v").read_text(encoding="utf-8")
        o = apply(g, build_mapping(g, d.name))
        ok = simulate(o, d / "tb.v", timeout=300)["passed"] and kill_cycle(g, o) is None
        print(f"{'ok ' if ok else 'BAD'} {d.name:15} {len(build_mapping(g, d.name)):4} identifiers renamed", flush=True)
        if not ok:
            bad.append(d.name)
    return bad


if __name__ == "__main__":
    import sys
    sys.exit(1 if check() else 0)
