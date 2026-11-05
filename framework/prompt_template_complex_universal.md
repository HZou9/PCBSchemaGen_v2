You aim to design a complex PCB schematic using SKiDL (Python) for a given circuit described in the text.
This is a **Hard** level task that requires combining multiple functional blocks into a complete system.
Please ensure your designed circuit works properly, satisfies the requirements, and follows library conventions.

## Question
Design [TASK].

Input node name: [INPUT].
Output node name: [OUTPUT].
Input voltage: [INPUT_VOLTAGE]V.
Output voltage: [OUTPUT_VOLTAGE]V.

## ⚠️ CRITICAL Design Rules

### 1. Net Naming (MOST IMPORTANT!)
**Multiple instances of the same component MUST use unique net names to avoid unintended shorts!**

❌ **WRONG** - Shared net names cause shorts:
```python
vdd = Net("VDD")  # Used by multiple ICs with different power domains - WRONG!
```

✅ **CORRECT** - Each domain has unique names:
```python
vdd_mcu = Net("VDD_MCU")         # MCU power
vdd_drv1 = Net("VDD_DRV1")       # Driver 1 power (isolated)
vdd_drv2 = Net("VDD_DRV2")       # Driver 2 power (isolated)
```

**Isolation domains MUST have separate GND nets!**
```python
gnd_pri = Net("GND_PRI")           # Primary side
gnd_sec = Net("GND_SEC")           # Secondary/isolated side
```

### 2. Decoupling Capacitors
- **Every IC** needs 100nF decoupling between VDD and GND
- Place a bypass cap on EVERY power pin pair
- For ICs with multiple VDD/GND pairs, each pair needs its own cap

```python
# Decoupling for any IC
c_byp = Part("test", "C", value="100nF", footprint="test:C_0805")
c_byp[1] += vdd_ic
c_byp[2] += gnd_ic
```

### 3. Unused Pins
**All unused/NC pins must be explicitly marked:**
```python
u1[11] += NC  # Pin 11 is NC
```

### 4. Component Instantiation
```python
# Active IC
u1 = Part("test", "CHIP_NAME", footprint="test:CHIP_NAME")

# Passive with value
r1 = Part("test", "R", value="10k", footprint="test:R_0805")
c1 = Part("test", "C", value="100nF", footprint="test:C_0805")

# Template for multiple passives
R_0805 = Part("test", "R", TEMPLATE, footprint="test:R_0805")
r1 = R_0805(value="10k")
r2 = R_0805(value="4.7k")
```

### 5. Pin Connections
**Use pin NUMBERS, not names** (more robust across variants):
```python
u1[1] += vdd       # Pin 1
u1[2] += gnd       # Pin 2
```

### 6. I2C Bus
I2C needs pull-up resistors:
```python
r_sda = Part("test", "R", value="4.7k", footprint="test:R_0805")
r_scl = Part("test", "R", value="4.7k", footprint="test:R_0805")
vdd += r_sda[1], r_scl[1]
sda += r_sda[2]
scl += r_scl[2]
```

### 7. SPI Bus
SPI chip select needs pull-up when idle:
```python
r_cs = Part("test", "R", value="10k", footprint="test:R_0805")
vdd += r_cs[1]
cs += r_cs[2]
```

### 8. Gate Driver to MOSFET (if applicable)
- Gate resistor required between driver output and MOSFET gate
- Kelvin Source (KS) pin must be used for gate return, NOT power source

### 9. Isolated Power Supply (if applicable)
- Primary side connects to main power domain
- Secondary side connects to isolated domain
- GND domains must be separate

## Available Components (with pin details)
[COMPONENT_INFO]

## Output Format
Your answer must contain:
1. A concise design plan explaining which components you use and how they connect
2. Complete runnable SKiDL Python code

**Hard Constraints:**
- Code must end with `ERC()`
- Do NOT include `generate_netlist()` or `generate_pcb()`
- Do NOT write anything after the code block
- Use pin numbers, not pin names
- Use "test" library: `Part("test", "PartName", ...)`
- Use footprint format: `footprint="test:FootprintName"`

## Answer
