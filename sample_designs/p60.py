from skidl import *

# Task 60: PCIE_X1_ENDPOINT
# PCIe x1 interface with differential pairs, reference clock, PERST#, power rails
# Uses resistors to model connector pins (no PCIe connector in library)

# --- Nets ---
vdd3v3 = Net("3V3")       # 3.3V power rail
vdd12v = Net("12V")       # 12V power rail
gnd    = Net("GND")       # ground

# PCIe differential TX pair (from endpoint to root complex)
petp0  = Net("PETp0")
petn0  = Net("PETn0")

# PCIe differential RX pair (from root complex to endpoint)
perp0  = Net("PERp0")
pern0  = Net("PERn0")

# Reference clock differential pair (100 MHz from root complex)
refclkp = Net("REFCLK+")
refclkn = Net("REFCLK-")

# PERST# (PCIe reset, active low)
perst  = Net("PERST")

# AC-coupled TX internal nets
petp0_ac = Net("PETp0_AC")
petn0_ac = Net("PETn0_AC")

# Templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# =============================================
# PCIe Connector Model (using resistors as pin stubs)
# Each "connector pin" is a small series resistor
# =============================================

# TX pair: AC coupling capacitors (100nF) on TX differential pair
# Endpoint TX -> AC cap -> Connector TX pins
c_txp = C_0805(value="100nF")
c_txn = C_0805(value="100nF")
petp0_ac += c_txp[1]
petp0    += c_txp[2]
petn0_ac += c_txn[1]
petn0    += c_txn[2]

# TX differential termination (100 ohm between P and N at AC side)
r_tx_term = R_0805(value="100")
petp0_ac += r_tx_term[1]
petn0_ac += r_tx_term[2]

# RX pair: differential termination (100 ohm between P and N)
r_rx_term = R_0805(value="100")
perp0 += r_rx_term[1]
pern0 += r_rx_term[2]

# Reference clock: differential termination (100 ohm between + and -)
r_clk_term = R_0805(value="100")
refclkp += r_clk_term[1]
refclkn += r_clk_term[2]

# Reference clock AC coupling caps
refclkp_ac = Net("REFCLK+_AC")
refclkn_ac = Net("REFCLK-_AC")
c_clkp = C_0805(value="100nF")
c_clkn = C_0805(value="100nF")
refclkp += c_clkp[1]
refclkp_ac += c_clkp[2]
refclkn += c_clkn[1]
refclkn_ac += c_clkn[2]

# Termination on AC-coupled clock side
r_clk_ac_term = R_0805(value="100")
refclkp_ac += r_clk_ac_term[1]
refclkn_ac += r_clk_ac_term[2]

# =============================================
# PERST# Reset with pullup
# =============================================
r_perst = R_0805(value="10k")
vdd3v3 += r_perst[1]
perst  += r_perst[2]

# RC filter on PERST# for debounce
c_perst = C_0805(value="100nF")
perst += c_perst[1]
gnd   += c_perst[2]

# =============================================
# Power Rails with bulk capacitors
# =============================================
# 3.3V rail bypass
c_3v3_1 = C_0805(value="10uF")
c_3v3_2 = C_0805(value="100nF")
vdd3v3 += c_3v3_1[1], c_3v3_2[1]
gnd    += c_3v3_1[2], c_3v3_2[2]

# 12V rail bypass
c_12v_1 = C_0805(value="10uF")
c_12v_2 = C_0805(value="100nF")
vdd12v += c_12v_1[1], c_12v_2[1]
gnd    += c_12v_1[2], c_12v_2[2]

# Additional bulk caps for power integrity
c_3v3_bulk = C_0805(value="100uF")
vdd3v3 += c_3v3_bulk[1]
gnd    += c_3v3_bulk[2]

c_12v_bulk = C_0805(value="100uF")
vdd12v += c_12v_bulk[1]
gnd    += c_12v_bulk[2]

ERC()
