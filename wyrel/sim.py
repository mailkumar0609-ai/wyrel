"""Run a Verilog design against a self-checking testbench with Icarus Verilog."""
import subprocess
import tempfile
from pathlib import Path


def simulate(design_src: str, tb_path: Path, timeout: int = 20) -> dict:
    """Return {'compiled': bool, 'passed': bool, 'log': str}."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        dut = tmp / "design.v"
        dut.write_text(design_src, encoding="utf-8")
        out = tmp / "sim.out"
        comp = subprocess.run(
            ["iverilog", "-g2012", "-o", str(out), str(dut), str(tb_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
        if comp.returncode != 0:
            return {"compiled": False, "passed": False, "log": comp.stderr[-2000:]}
        try:
            run = subprocess.run(["vvp", "-n", str(out)], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"compiled": True, "passed": False, "log": "simulation timeout"}
        log = run.stdout + run.stderr
        return {"compiled": True, "passed": "WYREL_PASS" in log, "log": log[-2000:]}


def ref_cycles(design_src: str, tb_path: Path, timeout: int = 300) -> int:
    """Simulated length of a testbench on the correct design, in 10 ns clock cycles."""
    import re
    probe = ('\n`timescale 1ns/1ps\nmodule wyrel_len; final $display("WYREL_LEN %0t", $realtime); endmodule\n')
    with tempfile.TemporaryDirectory() as tmp:
        tb = Path(tmp) / "tb_len.v"
        tb.write_text(Path(tb_path).read_text(encoding="utf-8") + probe, encoding="utf-8")
        r = simulate(design_src, tb, timeout=timeout)
    m = re.search(r"WYREL_LEN (\d+)", r["log"])
    return -(-int(m.group(1)) // 10000) if m else 0      # ps -> cycles, rounded up
