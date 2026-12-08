#!/usr/bin/env python3
# Generates synthetic.bin: one encoding of each AVX2/FMA/BMI2 instruction form that is
# unlikely to appear in the game code files jaguarTest usually scans, so the test
# exercises every replacement path regardless of which games are available.
#
# All encodings use register-only operands (no memory) and the lowest-numbered registers
# to keep the ModRM byte simple (mod=11, reg=0, rm=0 → 0xC0 for most forms).
#
# Reference: Intel® 64 and IA-32 Architectures Software Developer's Manual, Vol. 2.
# VEX encoding: C4 {R̃X̃B̃ map} {W̃ vvvv L pp} opcode ModRM [imm]
#   map: 0F38=0x02, 0F3A=0x03
#   pp:  none=0, 66=1, F3=2, F2=3
#   byte2 (no REX extension): R̃=1,X̃=1,B̃=1 → high bits = 0xE0 | map
#   byte3: (W̃=not-W) << 7 | (complement-of-vvvv) << 3 | L << 2 | pp
#
# When vvvv is not used (e.g. VPERMQ) the field is set to 1111 (complement=0).

import struct, sys, pathlib

def byte3(W: int, vvvv: int, L: int, pp: int) -> int:
    return ((1 - W) << 7) | ((0xF ^ vvvv) << 3) | (L << 2) | pp

MAP38, MAP3A = 0xE2, 0xE3

def vex256(W, vvvv, pp, opcode, modrm, *extra):
    b3 = byte3(W, vvvv, 1, pp)
    return bytes([0xC4, MAP38 if pp != 99 else MAP3A, b3, opcode, modrm] + list(extra))

def vex256_3a(W, vvvv, pp, opcode, modrm, *extra):
    b3 = byte3(W, vvvv, 1, pp)
    return bytes([0xC4, MAP3A, b3, opcode, modrm] + list(extra))

def vexlz(W, vvvv, pp, opcode, modrm, *extra):
    b3 = byte3(W, vvvv, 0, pp)
    return bytes([0xC4, MAP38, b3, opcode, modrm] + list(extra))

def vexlz_3a(W, vvvv, pp, opcode, modrm, *extra):
    b3 = byte3(W, vvvv, 0, pp)
    return bytes([0xC4, MAP3A, b3, opcode, modrm] + list(extra))

PP_66, PP_F3, PP_F2 = 1, 2, 3
VMRM = 0xC0  # mod=11, reg=0, rm=0

insns = bytearray()

# ── Variable-count integer shifts (all in 0F38, W0=32-bit lanes, W1=64-bit lanes) ──
for opcode, name in [(0x47, "VPSLLV"), (0x45, "VPSRLV"), (0x46, "VPSRAV")]:
    insns += vex256(0, 0, PP_66, opcode, VMRM)   # D (W0, 32-bit)
    if opcode != 0x46:                             # VPSRAVD has no Q form
        insns += vex256(1, 0, PP_66, opcode, VMRM)  # Q (W1, 64-bit)

# ── FMA 213 and 231 families (132 forms are in game binaries; 213/231 are rarer) ──
# VFMADD{132,213,231}{PS,PD,SS,SD}
FMA_GROUPS = [
    # (base_opcode_132, name, has_scalar)
    (0x98, "VFMADD",    True),
    (0x9A, "VFMSUB",    True),
    (0x9C, "VFNMADD",   True),
    (0x9E, "VFNMSUB",   True),
    (0x96, "VFMADDSUB", False),
    (0x97, "VFMSUBADD", False),
]
for base, name, has_scalar in FMA_GROUPS:
    for offset, suffix in [(0x10, "213"), (0x20, "231")]:
        op = base + offset
        # PS (W0, 256-bit), PD (W1, 256-bit)
        insns += vex256(0, 0, PP_66, op, VMRM)
        insns += vex256(1, 0, PP_66, op, VMRM)
        if has_scalar:
            # SS (W0, L=0), SD (W1, L=0)
            insns += vexlz(0, 0, PP_66, op + 1, VMRM)  # SS opcode = PD+1? No.
            # Scalar opcodes: FMADD132SS=99, 213SS=A9, 231SS=B9; SD=99+1,A9+1,B9+1 for W1
            # Actually scalar opcodes differ from packed: 99/A9/B9 for SS, 99/A9/B9 for SD(W1)
            # SS: opcode = 0x99 + offset (0x10 or 0x20), W0
            # SD: opcode = 0x99 + offset, W1
            ss_op = (base & 0xF0) | 0x09 | (offset & 0xF0)  # 0x99/0xA9/0xB9 from 0x98 group
            insns += vexlz(0, 0, PP_66, ss_op, VMRM)   # SS
            insns += vexlz(1, 0, PP_66, ss_op, VMRM)   # SD

# ── BMI2 ──
# SARX r32,r32,r32 / r64,r64,r64 (VEX.LZ.F3.0F38.W0/W1 F7)
# SHRX r32,r32,r32 / r64,r64,r64 (VEX.LZ.F2.0F38.W0/W1 F7)
# SHLX r32,r32,r32 / r64,r64,r64 (VEX.LZ.66.0F38.W0/W1 F7)
for pp, name in [(PP_F3, "SARX"), (PP_F2, "SHRX"), (PP_66, "SHLX")]:
    insns += vexlz(0, 0, pp, 0xF7, VMRM)   # r32
    insns += vexlz(1, 0, pp, 0xF7, VMRM)   # r64

# RORX r32,r32,imm8 / r64,r64,imm8 (VEX.LZ.F2.0F3A.W0/W1 F0 /r ib)
insns += vexlz_3a(0, 0xF, PP_F2, 0xF0, VMRM, 0x07)   # rorx eax,eax,7
insns += vexlz_3a(1, 0xF, PP_F2, 0xF0, VMRM, 0x07)   # rorx rax,rax,7

# BZHI r32,r32,r32 / r64,r64,r64 (VEX.LZ.0F38.W0/W1 F5; no mandatory prefix)
insns += vexlz(0, 0, 0, 0xF5, VMRM)   # r32
insns += vexlz(1, 0, 0, 0xF5, VMRM)   # r64

# PEXT r32,r32,r32 / r64 (VEX.LZ.F3.0F38.W0/W1 F5)
insns += vexlz(0, 0, PP_F3, 0xF5, VMRM)
insns += vexlz(1, 0, PP_F3, 0xF5, VMRM)

# PDEP r32,r32,r32 / r64 (VEX.LZ.F2.0F38.W0/W1 F5)
insns += vexlz(0, 0, PP_F2, 0xF5, VMRM)
insns += vexlz(1, 0, PP_F2, 0xF5, VMRM)

# MULX r32,r32,r32 / r64,r64,r64 (VEX.LZ.F3.0F38.W0/W1 F6)
insns += vexlz(0, 0, PP_F3, 0xF6, VMRM)
insns += vexlz(1, 0, PP_F3, 0xF6, VMRM)

# ── Permute instructions ──
# VPERMQ ymm,ymm,imm8 (VEX.256.66.0F3A.W1 00 /r ib) — vvvv unused → 1111
for imm in (0x00, 0x4E, 0x93, 0xFF):   # broadcast-lo, rotate, mixed, broadcast-hi
    insns += vex256_3a(1, 0xF, PP_66, 0x00, VMRM, imm)

# VPERMPD ymm,ymm,imm8 (VEX.256.66.0F3A.W1 01 /r ib)
for imm in (0x00, 0x4E, 0xFF):
    insns += vex256_3a(1, 0xF, PP_66, 0x01, VMRM, imm)

# VPERMD ymm,ymm,ymm (VEX.256.66.0F38.W0 36 /r)
insns += vex256(0, 0, PP_66, 0x36, VMRM)

# VPERMPS ymm,ymm,ymm (VEX.256.66.0F38.W0 16 /r)
insns += vex256(0, 0, PP_66, 0x16, VMRM)

# VPERM2I128 ymm,ymm,ymm,imm8 (VEX.256.66.0F3A.W0 46 /r ib)
for imm in (0x00, 0x01, 0x02, 0x03, 0x81, 0x08, 0x20, 0x31):
    insns += vex256_3a(0, 0, PP_66, 0x46, VMRM, imm)

# VPERM2F128 ymm,ymm,ymm,imm8 (VEX.256.66.0F3A.W0 06 /r ib)
for imm in (0x00, 0x20, 0x31, 0x81):
    insns += vex256_3a(0, 0, PP_66, 0x06, VMRM, imm)

# VINSERTI128 ymm,ymm,xmm,imm8 (VEX.256.66.0F3A.W0 38 /r ib)
insns += vex256_3a(0, 0, PP_66, 0x38, VMRM, 0x00)
insns += vex256_3a(0, 0, PP_66, 0x38, VMRM, 0x01)

# VEXTRACTI128 xmm,ymm,imm8 (VEX.256.66.0F3A.W0 39 /r ib) — vvvv unused
insns += vex256_3a(0, 0xF, PP_66, 0x39, VMRM, 0x00)
insns += vex256_3a(0, 0xF, PP_66, 0x39, VMRM, 0x01)

# INSERTF128 / EXTRACTF128 (float equivalents: 18/19)
insns += vex256_3a(0, 0, PP_66, 0x18, VMRM, 0x01)
insns += vex256_3a(0, 0xF, PP_66, 0x19, VMRM, 0x01)

# ── Broadcast ──
# VPBROADCASTB/W/D/Q ymm,xmm (VEX.256.66.0F38.W0 78/79/58/59 /r)
for opcode in (0x78, 0x79, 0x58, 0x59):
    insns += vex256(0, 0xF, PP_66, opcode, VMRM)

# VBROADCASTSS ymm,xmm (VEX.256.66.0F38.W0 18)
insns += vex256(0, 0xF, PP_66, 0x18, VMRM)
# VBROADCASTSD ymm,xmm (VEX.256.66.0F38.W0 19)
insns += vex256(0, 0xF, PP_66, 0x19, VMRM)

out = pathlib.Path(__file__).parent / "synthetic.bin"
out.write_bytes(bytes(insns))
print(f"Wrote {len(insns)} bytes ({len(insns)} instruction bytes) to {out}")
