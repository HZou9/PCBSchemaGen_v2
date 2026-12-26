from skidl import *

# Task 20: CONV_DAB_ISOLATED - Dual Active Bridge
# Primary full-bridge + Secondary full-bridge + blocking caps + ext inductor
# 8 MOSFETs total, transformer ports left open

# ==============================================================================
# 1. Define Nets
# ==============================================================================
vcc_pri_ctrl = Net("VCC_PRI_CTRL")
gnd_pri_ctrl = Net("GND_PRI_CTRL")

vin   = Net("VIN")
pgnd  = Net("PGND")
vsw_1 = Net("VSW_1")   # Primary mid-point A
vsw_2 = Net("VSW_2")   # Secondary mid-point A

pwm_pri_h = Net("PWM_PRI_H"); pwm_pri_l = Net("PWM_PRI_L")
pwm_sec_h = Net("PWM_SEC_H"); pwm_sec_l = Net("PWM_SEC_L")

# Primary bridge switch nodes
pri_sw_a = Net("PRI_SW_A")
pri_sw_b = Net("PRI_SW_B")

# Secondary bridge switch nodes
sec_sw_a = Net("SEC_SW_A")
sec_sw_b = Net("SEC_SW_B")

# Blocking cap / inductor intermediate
pri_block = Net("PRI_BLOCK")  # after blocking cap

# Each switch gets its own isolated domain
nets = {}
for leg in ("PRI_A", "PRI_B", "SEC_A", "SEC_B"):
    for hl in ("H", "L"):
        tag = f"{leg}_{hl}"
        nets[f"VDD_{tag}"]  = Net(f"VDD_{tag}")
        nets[f"VEE_{tag}"]  = Net(f"VEE_{tag}")
        nets[f"COM_{tag}"]  = Net(f"COM_{tag}")
        nets[f"GATE_{tag}"] = Net(f"GATE_{tag}")
        nets[f"GDRV_{tag}"] = Net(f"GDRV_{tag}")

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
# Helper: build one half-bridge channel (HS + LS)
# ==============================================================================
def hb_channel(ref_prefix, v_pos, v_neg, sw_node,
               pwm_h_net, pwm_l_net, leg_tag):
    for hl, v_rail, pwm_net in [("H", v_pos, pwm_h_net), ("L", v_neg, pwm_l_net)]:
        tag = f"{leg_tag}_{hl}"
        vdd = nets[f"VDD_{tag}"]; vee = nets[f"VEE_{tag}"]; com = nets[f"COM_{tag}"]
        gate = nets[f"GATE_{tag}"]; gdrv = nets[f"GDRV_{tag}"]

        iso = Part("test", "MGJ2D121505SC", footprint="test:MGJ2D121505SC",
                    ref=f"U_ISO_{ref_prefix}{hl}")
        iso[1] += vcc_pri_ctrl; iso[2] += gnd_pri_ctrl
        iso[7] += vdd; iso[6] += com; iso[5] += vee
        c = C_0805(value="100nF"); c[1] += vcc_pri_ctrl; c[2] += gnd_pri_ctrl
        c = C_0805(value="100nF"); c[1] += vdd; c[2] += com
        c = C_0805(value="100nF"); c[1] += com; c[2] += vee
        c = C_0805(value="1uF"); c[1] += vdd; c[2] += vee

        drv = Part("test", "UCC5390E", footprint="test:UCC5390E",
                    ref=f"U_GDRV_{ref_prefix}{hl}")
        drv[1] += vcc_pri_ctrl; drv[2] += pwm_net; drv[3] += gnd_pri_ctrl; drv[4] += gnd_pri_ctrl
        drv[5] += vdd; drv[6] += gdrv; drv[7] += com; drv[8] += vee
        c = C_0805(value="100nF"); c[1] += vcc_pri_ctrl; c[2] += gnd_pri_ctrl
        c = C_0805(value="100nF"); c[1] += vdd; c[2] += com

        rg = R_0805(value="10"); rg[1] += gdrv; rg[2] += gate
        d = D_SMA(); d["K"] += gdrv
        rg = R_0805(value="4.7"); d["A"] += rg[1]; rg[2] += gate

        q = Part("test", "IMZA65R015M2H", footprint="test:IMZA65R015M2H",
                  ref=f"Q_{ref_prefix}{hl}")
        if hl == "H":
            q[1] += v_pos; q[2] += sw_node; q[3] += com; q[4] += gate
        else:
            q[1] += sw_node; q[2] += v_neg; q[3] += com; q[4] += gate

# ==============================================================================
# 4. Primary Bridge: Leg A + Leg B
# ==============================================================================
hb_channel("PA", vin, pgnd, pri_sw_a, pwm_pri_h, pwm_pri_l, "PRI_A")
hb_channel("PB", vin, pgnd, pri_sw_b, pwm_pri_h, pwm_pri_l, "PRI_B")

# ==============================================================================
# 5. Blocking cap + External inductor (PRI_SW_A -> Cblock -> Lext -> VSW_1)
# ==============================================================================
c_block = C_0805(value="1uF")
c_block[1] += pri_sw_a; c_block[2] += pri_block

l_ext = Part("test", "L", footprint="test:L_1210", value="10uH")
l_ext[1] += pri_block; l_ext[2] += vsw_1

# PRI_SW_B is the other transformer port
vsw_2 += pri_sw_b  # alias: VSW_2 = PRI_SW_B for output

# ==============================================================================
# 6. Secondary Bridge: Leg A + Leg B
# ==============================================================================
hb_channel("SA", vin, pgnd, sec_sw_a, pwm_sec_h, pwm_sec_l, "SEC_A")
hb_channel("SB", vin, pgnd, sec_sw_b, pwm_sec_h, pwm_sec_l, "SEC_B")

# Secondary output is between sec_sw_a and sec_sw_b (transformer ports)

ERC()
