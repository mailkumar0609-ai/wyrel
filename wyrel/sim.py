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
                                 text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"compiled": True, "passed": False, "log": "simulation timeout"}
        log = run.stdout + run.stderr
        return {"compiled": True, "passed": "WYREL_PASS" in log, "log": log[-2000:]}
