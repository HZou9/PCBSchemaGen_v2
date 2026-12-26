from skidl import *

# Task 18: CONV_BOOST_SYNC - Synchronous Boost Converter
# VIN(100V) -> Half-bridge boost -> VOUT(200V)
# Structure: Same as p17 but boost topology
#   Q2(LS) is the main switch, Q1(HS) is sync rectifier
#   L_boost on input side: VIN -> L -> VSW -> Q1(HS) -> VOUT

# ==============================================================================
# 1. Define Nets
# ==============================================================================
vcc_pri = Net("VCC_PRI")
gnd_pri = Net("GND_PRI")
pwm_h   = Net("PWM_H")
pwm_l   = Net("PWM_L")

vin     = Net("VIN")
vout    = Net("VOUT")
vsw     = Net("VSW")
pgnd    = Net("PGND")

vdd_hs  = Net("VDD_HS"); vee_hs = Net("VEE_HS"); com_hs = Net("COM_HS")
gate_h  = Net("GATE_H"); gdrv_out_h = Net("GDRV_OUT_H")
vdd_ls  = Net("VDD_LS"); vee_ls = Net("VEE_LS"); com_ls = Net("COM_LS")
gate_l  = Net("GATE_L"); gdrv_out_l = Net("GDRV_OUT_L")

# ==============================================================================
# 2. Templates
# ==============================================================================
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
C_0805 = Part("test", "C", TEMPLATE, footprint="test:C_0805")
D_SMA  = Part("test", "D", TEMPLATE, footprint="test:D_SMA")

# ==============================================================================
# 3. Boost Inductor (input side: VIN -> L -> VSW)
# ==============================================================================
l_boost = Part("test", "Inductor_power", footprint="test:Inductor_power", ref="L1")
for p in range(1, 7):
    l_boost[p] += vin
for p in range(7, 13):
    l_boost[p] += vsw

# ==============================================================================
# 4. Input Capacitors (VIN/PGND)
# ==============================================================================
for i in range(8):
    c = C_0805(value="100nF"); c[1] += vin; c[2] += pgnd

# ==============================================================================
# 5. High-Side Channel (sync rectifier -> VOUT)
# ==============================================================================
iso_hs = Part("test", "MGJ2D121505SC", footprint="test:MGJ2D121505SC", ref="U_ISO_HS")
iso_hs[1] += vcc_pri; iso_hs[2] += gnd_pri
iso_hs[7] += vdd_hs; iso_hs[6] += com_hs; iso_hs[5] += vee_hs
c = C_0805(value="100nF"); c[1] += vcc_pri; c[2] += gnd_pri
c = C_0805(value="100nF"); c[1] += vdd_hs; c[2] += com_hs
c = C_0805(value="100nF"); c[1] += com_hs; c[2] += vee_hs
c = C_0805(value="1uF"); c[1] += vdd_hs; c[2] += vee_hs

gdrv_hs = Part("test", "UCC5390E", footprint="test:UCC5390E", ref="U_GDRV_HS")
gdrv_hs[1] += vcc_pri; gdrv_hs[2] += pwm_h; gdrv_hs[3] += gnd_pri; gdrv_hs[4] += gnd_pri
gdrv_hs[5] += vdd_hs; gdrv_hs[6] += gdrv_out_h; gdrv_hs[7] += com_hs; gdrv_hs[8] += vee_hs
c = C_0805(value="100nF"); c[1] += vcc_pri; c[2] += gnd_pri
c = C_0805(value="100nF"); c[1] += vdd_hs; c[2] += com_hs

rg_on = R_0805(value="10"); rg_on[1] += gdrv_out_h; rg_on[2] += gate_h
d_off = D_SMA(); d_off["K"] += gdrv_out_h
rg_off = R_0805(value="4.7"); d_off["A"] += rg_off[1]; rg_off[2] += gate_h

q1 = Part("test", "IMZA65R015M2H", footprint="test:IMZA65R015M2H", ref="Q1")
q1[1] += vout; q1[2] += vsw; q1[3] += com_hs; q1[4] += gate_h

# ==============================================================================
# 6. Low-Side Channel (main switch -> PGND)
# ==============================================================================
iso_ls = Part("test", "MGJ2D121505SC", footprint="test:MGJ2D121505SC", ref="U_ISO_LS")
iso_ls[1] += vcc_pri; iso_ls[2] += gnd_pri
iso_ls[7] += vdd_ls; iso_ls[6] += com_ls; iso_ls[5] += vee_ls
c = C_0805(value="100nF"); c[1] += vcc_pri; c[2] += gnd_pri
c = C_0805(value="100nF"); c[1] += vdd_ls; c[2] += com_ls
c = C_0805(value="100nF"); c[1] += com_ls; c[2] += vee_ls
c = C_0805(value="1uF"); c[1] += vdd_ls; c[2] += vee_ls

gdrv_ls = Part("test", "UCC5390E", footprint="test:UCC5390E", ref="U_GDRV_LS")
gdrv_ls[1] += vcc_pri; gdrv_ls[2] += pwm_l; gdrv_ls[3] += gnd_pri; gdrv_ls[4] += gnd_pri
gdrv_ls[5] += vdd_ls; gdrv_ls[6] += gdrv_out_l; gdrv_ls[7] += com_ls; gdrv_ls[8] += vee_ls
c = C_0805(value="100nF"); c[1] += vcc_pri; c[2] += gnd_pri
c = C_0805(value="100nF"); c[1] += vdd_ls; c[2] += com_ls

rg_on = R_0805(value="10"); rg_on[1] += gdrv_out_l; rg_on[2] += gate_l
d_off = D_SMA(); d_off["K"] += gdrv_out_l
rg_off = R_0805(value="4.7"); d_off["A"] += rg_off[1]; rg_off[2] += gate_l

q2 = Part("test", "IMZA65R015M2H", footprint="test:IMZA65R015M2H", ref="Q2")
q2[1] += vsw; q2[2] += pgnd; q2[3] += com_ls; q2[4] += gate_l

# ==============================================================================
# 7. Output Capacitors (VOUT/PGND)
# ==============================================================================
for i in range(8):
    c = C_0805(value="100nF"); c[1] += vout; c[2] += pgnd
for i in range(2):
    c = C_0805(value="10uF"); c[1] += vout; c[2] += pgnd

ERC()
