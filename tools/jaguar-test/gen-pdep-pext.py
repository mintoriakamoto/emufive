#!/usr/bin/env python3
"""Writes pdep-pext.bin: PDEP and PEXT with many register choices (the replacement's own work
registers RAX, RCX, RDX and R8 among them, also as one register for all three operands) and
with the mask in memory. Needs binutils (as, objcopy).

    python3 gen-pdep-pext.py && ./jaguarTest -n 2000 pdep-pext.bin
"""
import itertools
import pathlib
import subprocess
import tempfile

R64 = ["rax", "rcx", "rdx", "r8", "rbx", "rsi", "r9"]
R32 = ["eax", "ecx", "edx", "r8d", "ebx", "esi", "r9d"]
MEMORY = ["[rbx]", "[rax+8]", "[rcx+16]", "[rdx]", "[r8+24]", "[rsi+rdi*4]", "[r8+rcx*8+32]", "[rax+rdx*2]"]

lines = [".intel_syntax noprefix"]
for op in ("pdep", "pext"):
    for regs, width in ((R64, "qword"), (R32, "dword")):
        for d, s, m in itertools.product(range(7), repeat=3):
            if (d + 2 * s + 3 * m) % 5 == 0 or d == s == m or (max(d, s, m) < 4 and (d + s + m) % 2 == 0):
                lines.append(f"{op} {regs[d]},{regs[s]},{regs[m]}")
        for d, s in ((0, 1), (1, 0), (2, 3), (3, 2), (0, 0), (4, 5), (3, 3), (2, 2)):
            for memory in MEMORY:
                lines.append(f"{op} {regs[d]},{regs[s]},{width} ptr {memory}")

here = pathlib.Path(__file__).parent
with tempfile.TemporaryDirectory() as work:
    source = pathlib.Path(work, "code.s")
    source.write_text("\n".join(lines) + "\n")
    subprocess.run(["as", str(source), "-o", f"{work}/code.o"], check=True)
    subprocess.run(["objcopy", "-O", "binary", "-j", ".text", f"{work}/code.o", str(here / "pdep-pext.bin")], check=True)
print(f"{len(lines) - 1} instructions, {(here / 'pdep-pext.bin').stat().st_size} bytes")
