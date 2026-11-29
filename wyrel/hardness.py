"""Bug hardness: how quickly does random stimulus expose a bug?

Runs the buggy design next to the correct design with identical random inputs
and compares every output each cycle (differential testing).
  easy   : exposed within EASY_CYCLES cycles
  medium : exposed later, within RANDOM_CYCLES
  hard   : never exposed by RANDOM_CYCLES of random stimulus -> needs directed testing
"""
import re
import tempfile
from pathlib import Path

from .sim import simulate

RANDOM_CYCLES = 5000
EASY_CYCLES = 100
SEEDS = (1, 7)


CLOCKS = ("clk", "wb_clk_i", "clk_i")


def clock_of(ports):
    return next((p[2] for p in ports if p[2] in CLOCKS), None)


def is_active_low_reset(n):
    return n.endswith("_n") or n.endswith("_ni") or n.endswith("_b")


def preprocess(src: str) -> str:
    """Resolve `ifdef/`ifndef/`else/`endif using the `define names present in the source."""
    defined = set(re.findall(r"`define\s+(\w+)", re.sub(r"//[^\n]*|/\*.*?\*/", "", src, flags=re.S)))
    out, stack = [], []
    for line in src.splitlines():
        m = re.match(r"\s*`(ifdef|ifndef|else|endif)\b\s*(\w*)", line)
        if m:
            kind, name = m.groups()
            if kind in ("ifdef", "ifndef"):
                cond = (name in defined) == (kind == "ifdef")
                stack.append([cond, all(c[0] for c in stack)])
            elif kind == "else" and stack:
                stack[-1][0] = not stack[-1][0]
            elif kind == "endif" and stack:
                stack.pop()
            continue
        if all(c[0] for c in stack):
            out.append(line)
    return "\n".join(out)


def parse_ports(src: str):
    src = preprocess(src)
    hdr = re.search(r"module\s+(\w+)\s*(?:#\s*\(.*?\)\s*)?\((.*?)\);", src, flags=re.S)
    name, body = hdr.group(1), hdr.group(2)
    body = re.sub(r"//[^\n]*|/\*.*?\*/", "", body, flags=re.S)          # comments
    body = re.sub(r"^\s*`(ifdef|ifndef|else|endif)\b[^\n]*$", "", body, flags=re.M)   # preprocessor lines
    if not re.search(r"\b(input|output)\b", body):
        # non-ANSI style: port directions are declared in the module body
        mod_end = src.find("endmodule", hdr.end())
        mod_body = re.sub(r"//[^\n]*", "", src[hdr.end():mod_end])
        clean = re.sub(r"//[^\n]*|/\*.*?\*/", "", body, flags=re.S)
        names = [n.strip() for n in clean.split(",") if n.strip()]
        decl = {}
        for m in re.finditer(r"\b(input|output|inout)\s+(?:wire|reg)?\s*(\[[^\]]+\])?\s*([\w\s,]+?);", mod_body):
            for n in m.group(3).split(","):
                decl[n.strip()] = (m.group(1), m.group(2) or "")
        return name, [(decl[n][0], decl[n][1], n) for n in names if n in decl]
    ports = []
    for m in re.finditer(r"\b(input|output)\s+(?:wire|reg)?\s*(\[[^\]]+\])?\s*([\w\s,]+?)(?=,\s*(?:input|output)\b|$)",
                         body.strip(), flags=re.S):
        for n in m.group(3).split(","):
            if n.strip():
                ports.append((m.group(1), m.group(2) or "", n.strip()))
    return name, ports


def rename_modules(src: str, suffix: str) -> str:
    """Give every module in a (multi-module) source a suffix, including instantiations."""
    code = re.sub(r"//[^\n]*|/\*.*?\*/", "", src, flags=re.S)
    keywords = {"wire", "reg", "input", "output", "inout", "begin", "end", "always", "assign", "integer", "parameter"}
    for n in dict.fromkeys(re.findall(r"^\s*module\s+(\w+)", code, flags=re.M)):
        if n not in keywords:
            src = re.sub(rf"\b{n}\b", f"{n}{suffix}", src)
    return src


def _diff_tb(name, ports, cycles, seed):
    clk = clock_of(ports)
    ins = [p for p in ports if p[0] == "input" and p[2] != clk]
    outs = [p for p in ports if p[0] == "output"]
    has_clk = clk is not None
    decl = ["    reg clk = 0;"] if has_clk else []
    decl += [f"    reg {w} in_{n} = 0;" for _, w, n in ins]
    decl += [f"    wire {w} g_{n}, m_{n};" for _, w, n in outs]
    conn = lambda pre: ", ".join([f".{n}(in_{n})" for _, _, n in ins] + ([f".{clk}(clk)"] if has_clk else [])
                                 + [f".{n}({pre}{n})" for _, _, n in outs])
    drive = []
    for _, w, n in ins:
        if is_active_low_reset(n):
            drive.append(f"        in_{n} = !((cyc < 3) || ($random(wseed) % 97 == 0));")
        elif n in ("rst", "reset") or "rst" in n:
            drive.append(f"        in_{n} = (cyc < 3) || ($random(wseed) % 97 == 0);")
        elif w:   # bus: new random value 25% of cycles
            drive.append(f"        if ($random(wseed) % 4 == 0) in_{n} = $random(wseed);")
        else:     # 1-bit control: toggle 25% of cycles so values persist for a while
            drive.append(f"        if ($random(wseed) % 4 == 0) in_{n} = ~in_{n};")
    cmp = " || ".join(f"(g_{n} !== m_{n})" for _, _, n in outs)
    tick = "        @(negedge clk);" if has_clk else "        #5;"
    return f"""`timescale 1ns/1ps
module tb;
{chr(10).join(decl)}
    integer wseed = {seed}, cyc;
    {name}_golden g({conn("g_")});
    {name} m({conn("m_")});
    {"always #5 clk = ~clk;" if has_clk else ""}
    initial begin
        for (cyc = 0; cyc < {cycles}; cyc = cyc + 1) begin
{chr(10).join(drive)}
{tick}
            if (cyc > 3 && ({cmp})) begin $display("WYREL_FAIL at %0d", cyc); $finish; end
        end
        $display("WYREL_PASS");
        $finish;
    end
endmodule
"""


def kill_cycle(golden: str, mutant: str, cycles=RANDOM_CYCLES):
    """First cycle where random stimulus exposes the bug, or None if it never does."""
    name, ports = parse_ports(golden)
    renamed = rename_modules(golden, "_golden")
    best = None
    for seed in SEEDS:
        with tempfile.TemporaryDirectory() as t:
            tb = Path(t) / "diff_tb.v"
            tb.write_text(_diff_tb(name, ports, cycles, seed), encoding="utf-8")
            r = simulate(renamed + "\n" + mutant, tb, timeout=30)
        m = re.search(r"WYREL_FAIL at (\d+)", r["log"])
        if m:
            c = int(m.group(1))
            best = c if best is None else min(best, c)
        elif not r["passed"]:          # hang/crash under random stimulus counts as exposed
            best = 0
    return best


def difficulty(golden: str, mutant: str) -> str:
    c = kill_cycle(golden, mutant)
    if c is None:
        return "hard"
    return "easy" if c <= EASY_CYCLES else "medium"
