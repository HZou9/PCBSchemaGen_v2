from skidl import *

# Task 59: SDRAM_INTERFACE_W9825G6
# W9825G6KH 256Mbit SDRAM with 16-bit data bus
# All address, data, control signals connected to named nets
# Power supply decoupling on all VDD/VDDQ pins

# --- Nets ---
vdd  = Net("VDD")        # 3.3V core supply
gnd  = Net("GND")        # ground
vddq = Net("VDDQ")      # 3.3V I/O supply (tied to VDD)
vssq = Net("VSSQ")       # I/O ground (tied to GND)

# Address bus
a0  = Net("SDRAM_A0")
a1  = Net("SDRAM_A1")
a2  = Net("SDRAM_A2")
a3  = Net("SDRAM_A3")
a4  = Net("SDRAM_A4")
a5  = Net("SDRAM_A5")
a6  = Net("SDRAM_A6")
a7  = Net("SDRAM_A7")
a8  = Net("SDRAM_A8")
a9  = Net("SDRAM_A9")
a10 = Net("SDRAM_A10")
a11 = Net("SDRAM_A11")
a12 = Net("SDRAM_A12")

# Data bus
dq0  = Net("SDRAM_DQ0")
dq1  = Net("SDRAM_DQ1")
dq2  = Net("SDRAM_DQ2")
dq3  = Net("SDRAM_DQ3")
dq4  = Net("SDRAM_DQ4")
dq5  = Net("SDRAM_DQ5")
dq6  = Net("SDRAM_DQ6")
dq7  = Net("SDRAM_DQ7")
dq8  = Net("SDRAM_DQ8")
dq9  = Net("SDRAM_DQ9")
dq10 = Net("SDRAM_DQ10")
dq11 = Net("SDRAM_DQ11")
dq12 = Net("SDRAM_DQ12")
dq13 = Net("SDRAM_DQ13")
dq14 = Net("SDRAM_DQ14")
dq15 = Net("SDRAM_DQ15")

# Bank select
bs0  = Net("SDRAM_BS0")
bs1  = Net("SDRAM_BS1")

# Control signals
clk  = Net("SDRAM_CLK")
cke  = Net("SDRAM_CKE")
cs_n = Net("SDRAM_CSn")
ras_n = Net("SDRAM_RASn")
cas_n = Net("SDRAM_CASn")
we_n  = Net("SDRAM_WEn")

# Byte masks
ldqm = Net("SDRAM_LDQM")
udqm = Net("SDRAM_UDQM")

# Templates
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# --- W9825G6KH ---
# Pin mapping (54-pin TSOP-II):
#  1 VDD, 2 DQ0, 3 VDDQ, 4 DQ1, 5 DQ2, 6 VSSQ,
#  7 DQ3, 8 DQ4, 9 VDDQ, 10 DQ5, 11 DQ6, 12 VSSQ,
#  13 DQ7, 14 VDD, 15 LDQM, 16 ~{WE}, 17 ~{CAS}, 18 ~{RAS},
#  19 ~{CS}, 20 BS0, 21 BS1, 22 A10/AP, 23 A0, 24 A1,
#  25 A2, 26 A3, 27 VDD, 28 VSS, 29 A4, 30 A5,
#  31 A6, 32 A7, 33 A8, 34 A9, 35 A11, 36 A12,
#  37 CKE, 38 CLK, 39 UDQM, 40 NC, 41 VSS,
#  42 DQ8, 43 VDDQ, 44 DQ9, 45 DQ10, 46 VSSQ,
#  47 DQ11, 48 DQ12, 49 VDDQ, 50 DQ13, 51 DQ14,
#  52 VSSQ, 53 DQ15, 54 VSS

u1 = Part("test", "W9825G6KH", footprint="test:W9825G6KH")

# --- Power pins ---
# VDD pins: 1, 14, 27
vdd += u1[1], u1[14], u1[27]

# VSS pins: 28, 41, 54
gnd += u1[28], u1[41], u1[54]

# VDDQ pins: 3, 9, 43, 49
vddq += u1[3], u1[9], u1[43], u1[49]

# VSSQ pins: 6, 12, 46, 52
vssq += u1[6], u1[12], u1[46], u1[52]

# --- Data bus ---
dq0  += u1[2]
dq1  += u1[4]
dq2  += u1[5]
dq3  += u1[7]
dq4  += u1[8]
dq5  += u1[10]
dq6  += u1[11]
dq7  += u1[13]
dq8  += u1[42]
dq9  += u1[44]
dq10 += u1[45]
dq11 += u1[47]
dq12 += u1[48]
dq13 += u1[50]
dq14 += u1[51]
dq15 += u1[53]

# --- Control signals ---
ldqm  += u1[15]
we_n  += u1[16]
cas_n += u1[17]
ras_n += u1[18]
cs_n  += u1[19]
bs0   += u1[20]
bs1   += u1[21]
a10   += u1[22]    # A10/AP
a0    += u1[23]
a1    += u1[24]
a2    += u1[25]
a3    += u1[26]
a4    += u1[29]
a5    += u1[30]
a6    += u1[31]
a7    += u1[32]
a8    += u1[33]
a9    += u1[34]
a11   += u1[35]
a12   += u1[36]
cke   += u1[37]
clk   += u1[38]
udqm  += u1[39]

# Pin 40: NC
u1[40] += NC

# --- Bypass capacitors ---
# 4x 100nF for VDD (one near each VDD pin group)
c_vdd1 = C_0805(value="100nF")
c_vdd2 = C_0805(value="100nF")
c_vdd3 = C_0805(value="100nF")
c_vdd4 = C_0805(value="100nF")
vdd += c_vdd1[1], c_vdd2[1], c_vdd3[1], c_vdd4[1]
gnd += c_vdd1[2], c_vdd2[2], c_vdd3[2], c_vdd4[2]

# 4x 100nF for VDDQ (one near each VDDQ pin)
c_vddq1 = C_0805(value="100nF")
c_vddq2 = C_0805(value="100nF")
c_vddq3 = C_0805(value="100nF")
c_vddq4 = C_0805(value="100nF")
vddq += c_vddq1[1], c_vddq2[1], c_vddq3[1], c_vddq4[1]
vssq += c_vddq1[2], c_vddq2[2], c_vddq3[2], c_vddq4[2]

# Bulk bypass
c_bulk = C_0805(value="10uF")
vdd += c_bulk[1]
gnd += c_bulk[2]

# Tie VDDQ to VDD and VSSQ to GND (same 3.3V rail)
vdd += vddq
gnd += vssq

ERC()
