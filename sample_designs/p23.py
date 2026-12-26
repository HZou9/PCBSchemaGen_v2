from skidl import *

# Task 23: INV_GRID_1PH - Single-Phase Grid-Tied Full-Bridge Inverter
# 2 half-bridge legs + LCL output filter
# VIN(400V DC) -> Full Bridge -> L + C + L -> GRID_L / GRID_N

# ==============================================================================
# 1. Define Nets
# ==============================================================================
vcc_pri = Net("VCC_PRI")
gnd_pri = Net("GND_PRI")

vbus    = Net("VBUS")
pgnd    = Net("PGND")
vsw_1   = Net("VSW_1")
vsw_2   = Net("VSW_2")
grid_l  = Net("GRID_L")
grid_n  = Net("GRID_N")

pwm_1h = Net("PWM_1_H"); pwm_1l = Net("PWM_1_L")
pwm_2h = Net("PWM_2_H"); pwm_2l = Net("PWM_2_L")

# Per-switch isolated domains (2 legs × 2 switches = 4)
iso_nets = {}
for leg in (1, 2):
    for hl in ("H", "L"):
        tag = f"{leg}{hl}"
        iso_nets[f"VDD_{tag}"]  = Net(f"VDD_{tag}")
        iso_nets[f"VEE_{tag}"]  = Net(f"VEE_{tag}")
        iso_nets[f"COM_{tag}"]  = Net(f"COM_{tag}")
        iso_nets[f"GATE_{tag}"] = Net(f"GATE_{tag}")
        iso_nets[f"GDRV_{tag}"] = Net(f"GDRV_{tag}")

# ==============================================================================
# 2. Templates
# ==============================================================================
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")
D_SMA  = Part("test", "D", TEMPLATE, footprint="test:D_SMA")

# ==============================================================================
# 3. DC Link Caps
# ==============================================================================
for i in range(8):
    c = C_0805(value="100nF"); c[1] += vbus; c[2] += pgnd

# ==============================================================================
# Helper: one switch channel
# ==============================================================================
def build_switch(ref_tag, v_drain, v_source, sw_node, is_hs, pwm_net):
    vdd = iso_nets[f"VDD_{ref_tag}"]
    vee = iso_nets[f"VEE_{ref_tag}"]
    com = iso_nets[f"COM_{ref_tag}"]
    gate = iso_nets[f"GATE_{ref_tag}"]
    gdrv_out = iso_nets[f"GDRV_{ref_tag}"]

    iso = Part("test", "MGJ2D121505SC", footprint="test:MGJ2D121505SC",
               ref=f"U_ISO_{ref_tag}")
    iso[1] += vcc_pri; iso[2] += gnd_pri
    iso[7] += vdd; iso[6] += com; iso[5] += vee
    c = C_0805(value="100nF"); c[1] += vcc_pri; c[2] += gnd_pri
    c = C_0805(value="100nF"); c[1] += vdd; c[2] += com
    c = C_0805(value="100nF"); c[1] += com; c[2] += vee
    c = C_0805(value="1uF"); c[1] += vdd; c[2] += vee

    drv = Part("test", "UCC5390E", footprint="test:UCC5390E",
               ref=f"U_GDRV_{ref_tag}")
    drv[1] += vcc_pri; drv[2] += pwm_net; drv[3] += gnd_pri; drv[4] += gnd_pri
    drv[5] += vdd; drv[6] += gdrv_out; drv[7] += com; drv[8] += vee
    c = C_0805(value="100nF"); c[1] += vcc_pri; c[2] += gnd_pri
    c = C_0805(value="100nF"); c[1] += vdd; c[2] += com

    rg = R_0805(value="10"); rg[1] += gdrv_out; rg[2] += gate
    d = D_SMA(); d["K"] += gdrv_out
    rg = R_0805(value="4.7"); d["A"] += rg[1]; rg[2] += gate

    q = Part("test", "IMZA65R015M2H", footprint="test:IMZA65R015M2H",
             ref=f"Q_{ref_tag}")
    if is_hs:
        q[1] += v_drain; q[2] += sw_node; q[3] += com; q[4] += gate
    else:
        q[1] += sw_node; q[2] += v_source; q[3] += com; q[4] += gate

# ==============================================================================
# 4. Build 2 Legs
# ==============================================================================
build_switch("1H", vbus, pgnd, vsw_1, True,  pwm_1h)
build_switch("1L", vbus, pgnd, vsw_1, False, pwm_1l)
build_switch("2H", vbus, pgnd, vsw_2, True,  pwm_2h)
build_switch("2L", vbus, pgnd, vsw_2, False, pwm_2l)

# ==============================================================================
# 5. Output LCL Filter
# ==============================================================================
l1 = Part("test", "L", footprint="test:L_1210", value="1mH")
l1[1] += vsw_1; l1[2] += grid_l

l2 = Part("test", "L", footprint="test:L_1210", value="1mH")
l2[1] += vsw_2; l2[2] += grid_n

c_filt = C_0805(value="2.2uF")
c_filt[1] += grid_l; c_filt[2] += grid_n

# Output caps to PGND
for i in range(4):
    c = C_0805(value="100nF"); c[1] += grid_l; c[2] += pgnd
for i in range(4):
    c = C_0805(value="100nF"); c[1] += grid_n; c[2] += pgnd

ERC()
