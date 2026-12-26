from skidl import *

# Task 22: DRIVE_3PH_MOTOR - 3-Phase Motor Drive
# 3 half-bridges: Leg A/B/C -> VSW_1/2/3
# VIN(400V), 6 MOSFETs, each with isolated gate driver + supply

# ==============================================================================
# 1. Define Nets
# ==============================================================================
vcc_pri = Net("VCC_PRI")
gnd_pri = Net("GND_PRI")

vin  = Net("VIN")
pgnd = Net("PGND")
vsw_1 = Net("VSW_1")
vsw_2 = Net("VSW_2")
vsw_3 = Net("VSW_3")

pwm_1h = Net("PWM_1_H"); pwm_1l = Net("PWM_1_L")
pwm_2h = Net("PWM_2_H"); pwm_2l = Net("PWM_2_L")
pwm_3h = Net("PWM_3_H"); pwm_3l = Net("PWM_3_L")

# Per-switch isolated domains (3 legs × 2 switches = 6)
iso_nets = {}
for leg in (1, 2, 3):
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
    c = C_0805(value="100nF"); c[1] += vin; c[2] += pgnd

# ==============================================================================
# Helper: one switch channel (ISO + driver + gate R + MOSFET)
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
# 4. Build 3 Legs
# ==============================================================================
build_switch("1H", vin, pgnd, vsw_1, True,  pwm_1h)
build_switch("1L", vin, pgnd, vsw_1, False, pwm_1l)
build_switch("2H", vin, pgnd, vsw_2, True,  pwm_2h)
build_switch("2L", vin, pgnd, vsw_2, False, pwm_2l)
build_switch("3H", vin, pgnd, vsw_3, True,  pwm_3h)
build_switch("3L", vin, pgnd, vsw_3, False, pwm_3l)

ERC()
