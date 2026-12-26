from skidl import *

# Task 61: REVERSE_POLARITY_PMOS
# P-MOSFET reverse polarity protection with gate bias, TVS, and indicator LED
# Since no P-MOS symbol in library, model using resistor network for gate bias
# and a diode (D) for TVS/body diode protection

# --- Nets ---
vin   = Net("VIN")        # 12V input
vout  = Net("VOUT")       # protected output
gnd   = Net("GND")        # ground

# Internal nets
gate  = Net("GATE")       # P-MOS gate node
led_a = Net("LED_A")      # LED anode

# Templates
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")

# =============================================
# P-MOS Reverse Polarity Protection
# =============================================
# In a P-MOS reverse polarity circuit:
# - Source connects to VIN
# - Drain connects to VOUT
# - Gate is pulled to GND via resistor (turns PMOS on when VIN is positive)
# - Rgs (gate-source) limits gate voltage
#
# We model the PMOS with its gate bias network:
# - Rgs: VIN to GATE (gate-source resistor, limits Vgs)
# - Rpd: GATE to GND (pulls gate low to turn on PMOS)
# - The PMOS channel itself: VIN -> VOUT (modeled conceptually,
#   we represent the current path with a small sense resistor)

# Gate bias network
# Rgs: 100k from VIN to GATE (limits gate current during transients)
r_gs = R_0805(value="100k")
vin  += r_gs[1]
gate += r_gs[2]

# Rpd: 10k from GATE to GND (pulls gate low = PMOS ON when VIN > 0)
r_pd = R_0805(value="10k")
gate += r_pd[1]
gnd  += r_pd[2]

# Gate-source Zener clamp (modeled as diode D): limits Vgs to safe level
# D: K=pin1 (cathode), A=pin2 (anode)
# Zener across gate-source: cathode to VIN, anode to GATE
d_zener = Part("test", "D", footprint="test:D_0805")
vin  += d_zener[1]   # K (cathode) to VIN (source of PMOS)
gate += d_zener[2]   # A (anode) to GATE

# Main current path: VIN -> VOUT
# Model the PMOS on-resistance as a very small resistor
r_ds = R_0805(value="0.01")
vin  += r_ds[1]
vout += r_ds[2]

# =============================================
# TVS Diode for Input Protection
# =============================================
# TVS diode across VIN to GND for transient voltage suppression
# Using D as TVS model: cathode to VIN, anode to GND
d_tvs = Part("test", "D", footprint="test:D_0805")
vin += d_tvs[1]   # K (cathode)
gnd += d_tvs[2]   # A (anode)

# =============================================
# Input Capacitor
# =============================================
c_in = C_0805(value="100nF")
vin += c_in[1]
gnd += c_in[2]

# =============================================
# Output Capacitor
# =============================================
c_out = C_0805(value="10uF")
vout += c_out[1]
gnd  += c_out[2]

# =============================================
# Power Indicator LED
# =============================================
# LED (modeled as diode): anode to VOUT via current-limiting resistor
r_led = R_0805(value="1k")
vout  += r_led[1]
led_a += r_led[2]

d_led = Part("test", "D", footprint="test:D_0805")
led_a += d_led[2]   # A (anode)
gnd   += d_led[1]   # K (cathode)

ERC()
