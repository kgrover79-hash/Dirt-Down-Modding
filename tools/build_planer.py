r"""Build the Big Dig Cold Planer mod (mods\bigdig_planer) from scratch: no outside model.

A 2 m tracked cold planer (road milling machine) in the style of a Wirtgen W 210 / Cat PM620, CAT yellow to match the
Big Dig fleet. It mills concrete, asphalt or anything else under its drum down to the drum's bottom through the mod
loader's extended Luau (terrain.dig, one 0.25 m ground cell at a time, the exact amount), and sends what it takes up its
front loading conveyor:
  * with the "Tracked Crusher-Screener: boulders" code mod (crusher_rocks, volsa's) the millings ride the conveyor as
    the game's loose gravel and pour off its tip, into a truck standing under it or onto a pile;
  * without it, the millings are heaped on the ground under the conveyor's tip.

Everything here is made by this script, from the paver's (build_paver.py) model and file helpers:
  bigdig_planer.glb / .mesh      the model, boxes and cylinders, packed by the official mod_build.py
  bigdig_cold_planer.toml        the item: hull on four track pods, the drum unit on a slider, hidden conveyor dials
  bigdig_planer_rig.toml         one tiny hidden belt shoe a side (the pods carry their own drawn shoes)
  bigdig_planer_step.luau        the milling, the conveyor (belt or pile), the grade lock
  bigdig_planer_render.luau      the drum turning, the conveyor's swing and raise, the moving shoes and idlers
  bigdig_planer.walk.toml        the walk surface, fitted by the official mod_walk.py
  mod.toml + the example dozer's sounds (the game's own, from the modding zip)

Frames: the item's own, +x left, +y up, +z forward; the model is built in it. The ground under the tracks is y = G.

Run:  python tools\build_planer.py
"""
import math, os, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_paver import Part, write_glb, add, sub, mul, dot, cross, norm, arc   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "mods", "bigdig_planer")
ZIP = os.path.join(ROOT, "reference", "dirt_town_mods_zip_new")
DOZER = os.path.join(ZIP, "examples", "crawler_dozer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")

MOD_ID = "bigdig_planer"
ITEM = "bigdig_cold_planer"
VERSION = 13
MESH = "bigdig_planer"

# ---------------------------------------------------------------------------------------------------------------
# Dimensions (metres), after the Wirtgen W 250 XF's data sheet with its 3.8 m (FB3800) milling drum assembly:
# crawlers 2.2 x 0.37 x 0.79 m about 6.1 m apart, the drum 1.14 m across between them, 0 to 350 mm deep, the body
# 2.84 m wide and 8.3 m long, the canopy 3.96 m up, the discharge conveyor's 1.1 m belt swinging 65 deg either way
# with its tip about 4.6 m up and 16.6 m from the rear.
G = -1.30                  # ground under the tracks
XT = 1.05                  # crawlers' centre line, left; right mirrored
ZF, ZR = 3.05, -3.05       # front and rear crawlers' centres
A = 0.80                   # half the idler spacing in a crawler (2.2 m long over the shoes)
RP = 0.30                  # the shoe loop's radius round an idler
HUB = G + 0.04 + RP        # idler hubs
TOP = HUB + RP             # the shoe loop's top run
TW = 0.185                 # half the track width (0.37 m pads)
PITCH = 0.18               # shoe pitch
FRAME_B, FRAME_T = -0.05, 0.45   # the main frame's bottom and top (1.25 and 1.75 m up)
BODY_X = 1.42              # half the body's width (2.84 m)
BODY_ZR, BODY_ZF = -4.17, 4.05   # the body's rear and front
HALF_CUT = 1.90            # half the drum's cutting width (3.8 m)
DRUM_R = 0.57              # the drum's radius to its tooth tips (1.14 m cutting diameter)
DRUM_O = (0.0, G + DRUM_R, -0.15)  # the drum's axle at drum_lift 0, the drum unit's origin and the slider's anchor
HOUSE_X = HALF_CUT + 0.10  # the drum housing's side plates
PIVOT = (0.0, -0.10, 4.35) # the discharge conveyor's slew and raise pivot
CONV_L = 8.60              # the discharge conveyor's length, pivot to the head pulley
CONV_P0 = 22.0             # the conveyor's raise as modelled, degrees over level (the dial reads the change from it)
SWING = 65                 # the conveyor's swing either way, degrees
BELT_HALF = 0.55           # half the belt's width (1.1 m)
DECK = FRAME_T + 0.10      # the operator's platform
ROOF = G + 3.96            # the weather canopy's top

WHITE = (1.0, 1.0, 1.0)
DARK = (0.10, 0.10, 0.11)
STEEL = (0.55, 0.56, 0.58)
CHROME = (0.80, 0.81, 0.83)
RUBBER = (0.07, 0.07, 0.07)
LAMP = (1.0, 0.97, 0.88)
RED = (0.75, 0.08, 0.06)


# ---------------------------------------------------------------------------------------------------------------
# A crawler's shoe loop (side view: forward z, up y), run forward along the bottom
POD_LOOP = 4 * A + 2 * math.pi * RP


def pod_loop_at(zc, s):
    """A point s metres round a crawler's shoe loop and the loop's direction there, both as (y, z)."""
    s %= POD_LOOP
    half = math.pi * RP
    for kind in range(4):
        l = 2 * A if kind % 2 == 0 else half
        if s <= l or kind == 3:
            if kind == 0:
                return (HUB - RP, zc - A + s), (0.0, 1.0)
            if kind == 2:
                return (TOP, zc + A - s), (0.0, -1.0)
            th = s / RP + (-math.pi / 2 if kind == 1 else math.pi / 2)
            cz = zc + A if kind == 1 else zc - A
            return (HUB + RP * math.sin(th), cz + RP * math.cos(th)), (math.cos(th), -math.sin(th))
        s -= l


# ---------------------------------------------------------------------------------------------------------------
# The model. Slots: paint is the light grey-white body ([model] color), trim the dark grey chassis ([model] trim);
# paint areas: stripe (the orange pinstripes), red (crawler plates, chevrons), pad (the crawlers' shoe pads).
def build_model():
    frame = Part("frame")
    unit = Part("drum_unit", DRUM_O)
    roots = [frame, unit]
    P, T, S, D, R, L = "paint", "trim", "steel", "dark", "rubber", "lamp"
    STRIPE, REDP, PAD = "paint:stripe", "paint:red", "paint:pad"

    def chevrons(x, z0, z1, y0, y1, face_x):
        """A red and white chevron board on a side or end face: bands slanting across, alternately red and white."""
        n = 5
        for i in range(n):
            ya, yb = y0 + (y1 - y0) * i / n, y0 + (y1 - y0) * (i + 1) / n
            frame.span(REDP if i % 2 == 0 else P, WHITE, (x - 0.012 * face_x, ya, z0), (x + 0.012 * face_x, yb, z1))

    # --- the chassis: a dark grey frame the length of the machine, its wasp waists at the crawlers
    frame.span(T, WHITE, (-BODY_X + 0.10, FRAME_B, BODY_ZR + 0.05), (BODY_X - 0.10, FRAME_T, BODY_ZF))
    for zc in (ZF, ZR):     # the frame's horns over each crawler, out to the columns
        frame.span(T, WHITE, (-XT - 0.25, FRAME_B + 0.05, zc - 0.35), (XT + 0.25, FRAME_T - 0.05, zc + 0.35))
    for sx in (1, -1):
        x = sx * XT
        for zc in (ZF, ZR):
            # the height-adjusting column down to the crawler: a grey sleeve over a chrome rod
            frame.cyl(T, WHITE, (x, FRAME_B + 0.05, zc), (x, FRAME_B - 0.20, zc), 0.20, 16)
            frame.cyl(S, CHROME, (x, FRAME_B - 0.20, zc), (x, TOP + 0.02, zc), 0.13, 14)
            frame.span(D, DARK, (x - 0.22, TOP + 0.02, zc - 0.22), (x + 0.22, TOP + 0.10, zc + 0.22))

    # --- the engine house at the rear: white panels, a big cooling grille at the back, the orange pinstripe,
    #     chevron boards at the corners, two exhaust stacks
    EH_Y = G + 3.20
    frame.span(P, WHITE, (-BODY_X, FRAME_T, BODY_ZR), (BODY_X, EH_Y, -1.40))
    frame.span(T, WHITE, (-BODY_X - 0.02, FRAME_T, BODY_ZR - 0.02), (BODY_X + 0.02, FRAME_T + 0.25, -1.40))   # the skirt
    frame.span(T, WHITE, (-BODY_X + 0.05, EH_Y, BODY_ZR + 0.05), (BODY_X - 0.05, EH_Y + 0.06, -1.45))       # the roof
    frame.span(D, DARK, (-1.10, FRAME_T + 0.45, BODY_ZR - 0.04), (1.10, EH_Y - 0.25, BODY_ZR))               # grille
    for i in range(10):
        y = FRAME_T + 0.50 + i * 0.12
        frame.span(S, STEEL, (-1.08, y, BODY_ZR - 0.07), (1.08, y + 0.03, BODY_ZR - 0.03))
    for sx in (1, -1):
        x = sx * BODY_X
        frame.span(STRIPE, WHITE, (x - 0.01, EH_Y - 0.55, BODY_ZR), (x + 0.01, EH_Y - 0.50, -1.40))
        frame.span(STRIPE, WHITE, (x - 0.01, FRAME_T + 0.40, BODY_ZR), (x + 0.01, FRAME_T + 0.44, -2.40))
        for i in range(4):      # louvres
            z = -3.70 + i * 0.45
            frame.span(T, WHITE, (x - 0.015, FRAME_T + 0.70, z), (x + 0.015, FRAME_T + 1.30, z + 0.28))
        chevrons(sx * (BODY_X - 0.18), BODY_ZR - 0.02, BODY_ZR - 0.01, FRAME_T + 0.30, EH_Y - 0.30, 1)
    frame.span(STRIPE, WHITE, (-1.10, EH_Y - 0.15, BODY_ZR - 0.01), (1.10, EH_Y - 0.11, BODY_ZR))
    for x in (0.85, 0.55):
        frame.cyl(S, STEEL, (x, EH_Y, -3.85), (x, EH_Y + 0.75, -3.85), 0.10, 14)
        frame.cyl(D, DARK, (x, EH_Y + 0.75, -3.85), (x, EH_Y + 0.80, -3.85), 0.11, 14)

    # --- the front body over the water tank, sloping down to the conveyor's root
    frame.span(P, WHITE, (-BODY_X, FRAME_T, 1.75), (BODY_X, G + 2.55, 3.30))
    sl = norm((0.0, 1.0, 0.75))
    frame.box(P, WHITE, (0.0, G + 2.20, 3.62), (BODY_X, 0.28, 0.45), ((1, 0, 0), sl, norm((0.0, -0.75, 1.0))))
    frame.span(P, WHITE, (-BODY_X, FRAME_T, 3.30), (BODY_X, G + 2.05, BODY_ZF))
    for sx in (1, -1):
        x = sx * BODY_X
        frame.span(STRIPE, WHITE, (x - 0.01, G + 2.30, 1.75), (x + 0.01, G + 2.35, 3.40))
        frame.span(STRIPE, WHITE, (x - 0.01, FRAME_T + 0.15, 1.75), (x + 0.01, FRAME_T + 0.19, BODY_ZF))
        chevrons(x, BODY_ZF - 0.40, BODY_ZF - 0.05, FRAME_T + 0.05, G + 1.95, sx)
    frame.cyl(T, WHITE, (-0.80, G + 2.55, 2.50), (-0.80, G + 2.65, 2.50), 0.14, 12)          # the water filler

    # --- the operator's platform between them: deck, two consoles, standing seat, rails, the weather canopy
    frame.span(D, DARK, (-BODY_X, FRAME_T, -1.40), (BODY_X, DECK, 1.75))
    for sx in (1, -1):
        cx = sx * 0.95
        frame.span(T, WHITE, (cx - 0.28, DECK, 1.20), (cx + 0.28, DECK + 1.00, 1.60))
        dn, dup = norm((0, 0.8, -0.6)), norm((0, 0.6, 0.8))
        frame.box(T, WHITE, (cx, DECK + 1.05, 1.36), (0.30, 0.03, 0.22), ((1, 0, 0), dn, dup))
        frame.box("paint:screen", WHITE, add((cx, DECK + 1.05, 1.36), mul(dn, 0.035)), (0.16, 0.008, 0.11), ((1, 0, 0), dn, dup))
        for i in range(4):
            frame.cyl("paint:switch_red" if i == 0 else "paint:switch", WHITE,
                      (cx - 0.18 + i * 0.12, DECK + 1.07, 1.24), (cx - 0.18 + i * 0.12, DECK + 1.11, 1.21), 0.02, 8)
        frame.span(D, DARK, (cx - 0.20, DECK, 0.30), (cx + 0.20, DECK + 0.75, 0.55))        # standing seats
        frame.span(R, RUBBER, (cx - 0.24, DECK + 0.75, 0.25), (cx + 0.24, DECK + 0.85, 0.60))
    for x in (BODY_X - 0.03, -BODY_X + 0.03):
        for y in (DECK + 0.50, DECK + 1.05):
            frame.cyl(T, WHITE, (x, y, -1.35), (x, y, 1.70), 0.025, 8)
    for (x, z) in ((1.30, -1.30), (-1.30, -1.30), (1.30, 1.65), (-1.30, 1.65)):
        frame.span(T, WHITE, (x - 0.05, DECK, z - 0.05), (x + 0.05, ROOF - 0.08, z + 0.05))
    frame.span(T, WHITE, (-1.50, ROOF - 0.08, -1.55), (1.50, ROOF, 1.85))
    frame.span(P, WHITE, (-1.45, ROOF - 0.14, -1.50), (1.45, ROOF - 0.08, 1.80))
    frame.cyl("beacon", (1.0, 0.55, 0.05), (1.20, ROOF, -1.35), (1.20, ROOF + 0.18, -1.35), 0.09, 12)
    for (x, z, dz) in ((1.10, 1.85, 1), (-1.10, 1.85, 1), (1.10, -1.55, -1), (-1.10, -1.55, -1), (0.0, 1.85, 1)):
        frame.span(D, DARK, (x - 0.13, ROOF - 0.16, z - 0.04 * dz - 0.04), (x + 0.13, ROOF - 0.06, z + 0.04 * dz + 0.04))
        frame.span(L, LAMP, (x - 0.11, ROOF - 0.14, z + 0.08 * dz - 0.01), (x + 0.11, ROOF - 0.08, z + 0.08 * dz + 0.01))
    # ladders up the left and right, behind the front crawlers
    for sx in (1, -1):
        x = sx * (BODY_X + 0.03)
        for z in (1.25, 1.65):
            frame.span(T, WHITE, (x - 0.03, G + 0.35, z - 0.03), (x + 0.03, DECK, z + 0.03))
        for i in range(5):
            y = G + 0.50 + i * 0.37
            frame.span(S, STEEL, (x - 0.05, y, 1.23), (x + 0.05, y + 0.04, 1.67))

    # --- v11: the dashboard on the left console, facing the operator's eye: four dials over four indicators. Every
    #     part is "dash..." ([model] inside), drawn in the cab view and turned by the cab script.
    eye = (0.95, DECK + 1.65, 0.80)
    pc = (0.95, DECK + 1.28, 1.50)
    n = norm(sub(eye, pc))                       # the panel's face, toward the eye
    u = (0.0, -n[2], n[1])                       # up the panel
    pax = ((1, 0, 0), n, u)
    dash = Part("dash", pc, frame)
    dash.box(D, DARK, pc, (0.31, 0.02, 0.18), pax)                                              # the panel
    dash.box(T, WHITE, add(pc, mul(n, -0.03)), (0.33, 0.012, 0.20), pax)                        # its housing
    dash.span(T, WHITE, (0.95 - 0.08, DECK + 1.00, 1.50), (0.95 + 0.08, DECK + 1.14, 1.60))    # its stand on the console
    face = add(pc, mul(n, 0.021))
    def on_panel(x, y, out=0.0):
        """A point on the panel: x toward the machine's left (the operator's left), y up the panel."""
        return add(add(add(face, (x, 0.0, 0.0)), mul(u, y)), mul(n, out))
    def rdir(a):
        """Up the panel turned a degrees counterclockwise as the operator sees it."""
        r = math.radians(a)
        return add(mul(u, math.cos(r)), mul((1.0, 0.0, 0.0), math.sin(r)))
    for i, ring in enumerate(("dial_speed", "dial_depth", "dial_belt", "dial_rpm")):
        c = on_panel(0.21 - 0.14 * i, 0.05)
        dash.cyl("paint:" + ring, WHITE, c, add(c, mul(n, 0.006)), 0.062, 24)
        dash.cyl("paint:dial_face", WHITE, add(c, mul(n, 0.006)), add(c, mul(n, 0.008)), 0.054, 24)
        for k in range(7):                                                                      # the scale's ticks
            d = rdir(120 - 40 * k)
            dash.box("paint:tick", WHITE, add(add(c, mul(d, 0.044)), mul(n, 0.009)), (0.003, 0.001, 0.008 if k % 3 else 0.011),
                     (cross(n, d), n, d))
        ndl = Part("dash_needle_%d" % (i + 1), c, dash)
        Part(ndl.name + "_axis", add(c, n), ndl)
        ndl.box("paint:needle", WHITE, add(add(c, mul(u, 0.022)), mul(n, 0.011)), (0.0035, 0.0015, 0.027), (cross(n, u), n, u))
        ndl.cyl(D, DARK, add(c, mul(n, 0.008)), add(c, mul(n, 0.014)), 0.008, 10)
    for i, ind in enumerate(("ind_mill", "ind_grade", "ind_transport", "ind_full")):
        c = on_panel(0.21 - 0.14 * i, -0.11, 0.016)
        dash.box(T, WHITE, add(c, mul(n, -0.012)), (0.026, 0.004, 0.026), pax)                 # the bezel
        lamp = Part("dash_ind_%d" % (i + 1), c, dash)
        Part(lamp.name + "_axis", add(c, (1.0, 0.0, 0.0)), lamp)
        lamp.box(D, DARK, c, (0.016, 0.012, 0.016), pax)                                        # dark face out
        lamp.box("paint:" + ind, WHITE, add(c, mul(n, -0.0125)), (0.014, 0.001, 0.014), pax)    # the lit face, turned out when on

    # --- v11: detail after the W 250 XF's brochure
    # the lifting columns: a collar at the sleeve's foot, a boot at the crawler, the height sensor's rod beside each
    for sx in (1, -1):
        x = sx * XT
        for zc in (ZF, ZR):
            frame.cyl(T, WHITE, (x, FRAME_B - 0.20, zc), (x, FRAME_B - 0.27, zc), 0.215, 16)
            frame.cyl(R, RUBBER, (x, TOP + 0.10, zc), (x, TOP + 0.22, zc), 0.155, 14)
            frame.cyl(S, STEEL, (x + sx * 0.24, FRAME_B - 0.02, zc + 0.10), (x + sx * 0.24, TOP + 0.10, zc + 0.10), 0.022, 6)
            frame.span(T, WHITE, (x + sx * 0.18, FRAME_B - 0.06, zc + 0.05), (x + sx * 0.28, FRAME_B, zc + 0.15))
    # the suction duct (VCS): a corrugated hose from the front body's roof arching over to the conveyor's root
    def bez(t, p0, p1, p2):
        return tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2))
    h0, h1, h2 = (-0.95, G + 2.58, 2.75), (-0.85, G + 3.70, 4.30), (-0.25, 0.85, 4.95)
    nseg = 26
    for k in range(nseg):
        a, b = bez(k / nseg, h0, h1, h2), bez((k + 1) / nseg, h0, h1, h2)
        frame.cyl("paint:hose", WHITE, a, b, 0.16 if k % 2 == 0 else 0.14, 14)
    frame.cyl(T, WHITE, (h0[0], h0[1] - 0.05, h0[2]), (h0[0], h0[1] + 0.06, h0[2]), 0.20, 14)    # its flange on the roof
    # handrails round the front body's roof, the engine house's access doors and their handles, the air cleaners
    for sx in (1, -1):
        x = sx * (BODY_X - 0.06)
        yr = G + 2.55 + 0.45
        frame.cyl(T, WHITE, (x, yr, 1.85), (x, yr, 3.20), 0.022, 8)
        for z in (1.85, 2.55, 3.20):
            frame.cyl(T, WHITE, (x, G + 2.55, z), (x, yr, z), 0.02, 8)
        xd = sx * (BODY_X + 0.006)
        for z in (-3.95, -3.05, -2.15, -1.60):                                                  # door seams
            frame.span(D, DARK, (xd - 0.006, FRAME_T + 0.30, z - 0.006), (xd + 0.006, EH_Y - 0.62, z + 0.006))
        for z in (-3.20, -2.30):                                                                # handles
            frame.span(S, CHROME, (xd - 0.015, FRAME_T + 1.00, z - 0.07), (xd + 0.015, FRAME_T + 1.04, z + 0.07))
    for x in (-0.75, 0.0):
        frame.span(T, WHITE, (x - 0.30, EH_Y + 0.06, -3.40), (x + 0.30, EH_Y + 0.36, -2.40))      # the air cleaners
        frame.span(D, DARK, (x - 0.26, EH_Y + 0.36, -3.30), (x + 0.26, EH_Y + 0.38, -2.50))
    # mirrors on the canopy's front posts, work lights under the canopy's edge, the nose's bumper
    for sx in (1, -1):
        x0 = sx * 1.30
        frame.cyl(T, WHITE, (x0, ROOF - 0.70, 1.65), (sx * 1.78, ROOF - 0.62, 1.78), 0.02, 8)
        frame.span(D, DARK, (sx * 1.78 - 0.03, ROOF - 0.95, 1.70), (sx * 1.78 + 0.03, ROOF - 0.55, 1.86))
        frame.span("paint:mirror", WHITE, (sx * 1.78 - 0.035, ROOF - 0.92, 1.66), (sx * 1.78 + 0.035, ROOF - 0.58, 1.70))
    frame.span(S, STEEL, (-BODY_X + 0.05, FRAME_B + 0.30, BODY_ZF), (BODY_X - 0.05, FRAME_B + 0.42, BODY_ZF + 0.08))

    # --- the primary conveyor in its trough under the front body, from the drum housing up to the discharge belt's foot
    rise = norm((0.0, PIVOT[1] - (G + 0.55), PIVOT[2] - 0.80))
    up_r = (0.0, rise[2], -rise[1])
    mid = add((0.0, (G + 0.55 + PIVOT[1]) / 2, (0.80 + PIVOT[2]) / 2), mul(up_r, 0.10))
    half_len = math.dist((G + 0.55, 0.80), (PIVOT[1], PIVOT[2])) / 2
    frame.box(T, WHITE, mid, (0.62, 0.12, half_len), ((1, 0, 0), up_r, rise))
    frame.box(D, DARK, add(mid, mul(up_r, 0.125)), (0.55, 0.008, half_len - 0.05), ((1, 0, 0), up_r, rise))
    # the discharge conveyor's mount on the nose, and the suction duct (VCS) along the right side
    frame.span(T, WHITE, (-0.55, PIVOT[1] - 0.25, BODY_ZF - 0.10), (0.55, FRAME_T, PIVOT[2] + 0.15))
    frame.cyl(S, STEEL, (0.0, PIVOT[1] - 0.25, PIVOT[2]), (0.0, PIVOT[1] + 0.05, PIVOT[2]), 0.26, 18)
    frame.cyl(D, DARK, (-0.95, G + 1.10, 0.90), (-0.95, G + 1.40, 3.80), 0.16, 12)

    # --- clevises at the four tow points
    def clevis(x, z, dz):
        y = FRAME_B + 0.20
        frame.span(T, WHITE, (x - 0.16, y - 0.12, z), (x + 0.16, y + 0.12, z + 0.08 * dz))
        for i in range(8):
            a0, a1 = math.pi * i / 8, math.pi * (i + 1) / 8
            p0 = (x + 0.10 * math.cos(a0), y - 0.02, z + dz * (0.08 + 0.12 * math.sin(a0)))
            p1 = (x + 0.10 * math.cos(a1), y - 0.02, z + dz * (0.08 + 0.12 * math.sin(a1)))
            frame.cyl(D, DARK, p0, p1, 0.022, 8)
        frame.cyl(S, CHROME, (x - 0.13, y - 0.02, z + dz * 0.09), (x + 0.13, y - 0.02, z + dz * 0.09), 0.025, 8)
    tow = []
    for z, dz in ((BODY_ZF, 1), (BODY_ZR, -1)):
        for x in (1.00, -1.00):
            clevis(x, z, dz)
            tow.append((x, FRAME_B + 0.18, z + dz * 0.18))
    for x in (0.95, -0.95):
        frame.span(L, LAMP, (x - 0.12, FRAME_T + 0.25, BODY_ZF), (x + 0.12, FRAME_T + 0.38, BODY_ZF + 0.03))
        frame.span(L, RED, (x - 0.12, FRAME_T + 0.30, BODY_ZR - 0.05), (x + 0.12, FRAME_T + 0.42, BODY_ZR - 0.02))

    # --- the four crawlers: red side plates, idlers, rollers and the moving shoes with their pads
    idlers, track_shoes = [], []
    for zc, fr in ((ZF, "f"), (ZR, "r")):
        for sx, lr in ((1, "l"), (-1, "r")):
            x = sx * XT
            pod = Part("pod_%s%s" % (fr, lr), (x, HUB, zc), frame)
            pod.span(T, WHITE, (x - TW + 0.04, HUB - 0.18, zc - A), (x + TW - 0.04, HUB + 0.20, zc + A))
            for px in (x - TW - 0.005, x + TW + 0.005):       # the red side plates, both faces
                pod.span(REDP, WHITE, (px - 0.012, HUB - 0.12, zc - A + 0.05), (px + 0.012, HUB + 0.18, zc + A - 0.05))
            pod.span(T, WHITE, (x - TW, TOP - 0.10, zc - 0.30), (x + TW, TOP - 0.02, zc + 0.30))
            for k, z in enumerate((zc - A, zc + A)):
                idl = Part("pi_%s%s_%d" % (fr, lr, k), (x, HUB, z), pod)
                Part(idl.name + "_axis", (x + 1.0, HUB, z), idl)
                idl.cyl(S, STEEL, (x - TW + 0.04, HUB, z), (x + TW - 0.04, HUB, z), RP - 0.05, 18)
                idl.cyl(D, DARK, (x - TW + 0.02, HUB, z), (x + TW - 0.02, HUB, z), 0.09, 10)
                for b in range(6):
                    a = math.radians(60 * b)
                    for fx in (x - TW + 0.035, x + TW - 0.035):
                        idl.box(D, DARK, (fx, HUB + 0.15 * math.sin(a), z + 0.15 * math.cos(a)), (0.015, 0.03, 0.03))
                idlers.append((idl.name, 1 if lr == "l" else 2))
            for dz in (-0.40, 0.0, 0.40):
                ry = HUB - RP + 0.13
                pod.cyl(S, STEEL, (x - TW + 0.05, ry, zc + dz), (x + TW - 0.05, ry, zc + dz), 0.08, 12)
            n = int(round(POD_LOOP / PITCH))
            pitch = POD_LOOP / n
            poses = [pod_loop_at(zc, i * pitch) for i in range(n)]
            for i in range(n):
                (p0, t0), (p1, t1) = poses[i], poses[i - 1]
                d = math.atan2(t1[1], t1[0]) - math.atan2(t0[1], t0[0])
                d = (d + math.pi) % (2 * math.pi) - math.pi
                if abs(d) < 1e-4:
                    ty, tz = p1[0] - p0[0], p1[1] - p0[1]
                    d = math.hypot(ty, tz) / 15.0
                    cy, cz = p0[0] - tz / d, p0[1] + ty / d
                else:
                    c, s = math.cos(d), math.sin(d)
                    ry = p1[0] - (c * p0[0] - s * p0[1]); rz = p1[1] - (s * p0[0] + c * p0[1])
                    k = 1.0 / (2 - 2 * c)
                    cy, cz = k * ((1 - c) * ry - s * rz), k * (s * ry + (1 - c) * rz)
                sh = Part("ps_%s%s_%02d" % (fr, lr, i), (x, cy, cz), pod)
                Part(sh.name + "_axis", (x + 1.0, cy, cz), sh)
                y0, z0 = p0
                t = (0.0, t0[0], t0[1])
                inward = (0.0, t[2], -t[1])
                axes = ((1, 0, 0), inward, t)
                sh.box(D, DARK, add((x, y0, z0), mul(inward, 0.035)), (TW, 0.02, 0.075), axes)
                sh.box(PAD, WHITE, add((x, y0, z0), mul(inward, 0.0)), (TW - 0.01, 0.016, 0.065), axes)
                track_shoes.append((sh.name, 1 if lr == "l" else 2, math.degrees(d)))
    # one tiny belt shoe a side hidden in the frame, so the game draws no plain belts of its own
    shoes = []
    for side, sx in ((1, 1), (-1, -1)):
        y = (FRAME_B + FRAME_T) / 2
        sh = Part("shoe_%s" % ("l" if side > 0 else "r"), (sx * 1.0, y, -1.0), frame)
        sh.span(D, DARK, (sx * 1.0 - 0.02, y - 0.01, -1.02), (sx * 1.0 + 0.02, y + 0.01, -0.98))
        shoes.append((sh.name, side, 0.0))

    # --- the discharge conveyor, drawn only (no body: it would ride up on a truck's bed): a slew part about the
    #     pivot's upright, and the conveyor under it about the pivot's cross axis, as modelled CONV_P0 over level
    slew = Part("conv_slew", PIVOT, frame)
    Part("conv_slew_axis", add(PIVOT, (0.0, 1.0, 0.0)), slew)
    slew.cyl(T, WHITE, add(PIVOT, (0, 0.05, 0)), add(PIVOT, (0, 0.20, 0)), 0.36, 18)
    for sx in (1, -1):
        slew.span(T, WHITE, (sx * 0.70 - 0.05, PIVOT[1] + 0.05, PIVOT[2] - 0.25), (sx * 0.70 + 0.05, PIVOT[1] + 0.45, PIVOT[2] + 0.25))
    boom = Part("conv_boom", PIVOT, slew)
    Part("conv_boom_axis", add(PIVOT, (1.0, 0.0, 0.0)), boom)
    p0 = math.radians(CONV_P0)
    d0 = (0.0, math.sin(p0), math.cos(p0))
    u0 = (0.0, math.cos(p0), -math.sin(p0))
    ax = ((1, 0, 0), u0, d0)
    at = lambda s, up=0.0, x=0.0: add(add(add(PIVOT, mul(d0, s)), mul(u0, up)), (x, 0.0, 0.0))
    mid = CONV_L / 2 + 0.10
    CH = BELT_HALF + 0.08
    # v9: a closed housing, the belt inside it unseen: the millings ride hidden and pour out of the open head
    boom.box(P, WHITE, at(mid - 0.05, 0.30, 0.0), (CH + 0.06, 0.32, CONV_L / 2 + 0.05), ax)      # the cover
    for sx in (1, -1):
        boom.box(STRIPE, WHITE, at(mid, 0.38, sx * (CH + 0.063)), (0.003, 0.03, CONV_L / 2 - 0.30), ax)
    for k in range(int(CONV_L / 1.2)):                                                          # the cover's bands
        s = 0.7 + k * 1.2
        boom.box(T, WHITE, at(s, 0.30, 0.0), (CH + 0.08, 0.335, 0.03), ax)
    boom.cyl(S, STEEL, at(CONV_L, 0.12, -CH), at(CONV_L, 0.12, CH), 0.18, 16)                  # head pulley, in the open head
    boom.box(T, WHITE, at(0.60, 0.55, 0.0), (CH + 0.05, 0.22, 0.50), ax)                        # the foot's hopper
    boom.box(T, WHITE, at(mid, -0.30, 0.0), (0.06, 0.06, CONV_L / 2 - 0.60), ax)                 # the truss's lower chord
    for k in range(7):                                                                          # and its struts up to the frame
        s = 1.0 + k * (CONV_L - 2.0) / 6
        lean = norm(add(u0, mul(d0, 0.5 if k % 2 else -0.5)))
        boom.box(T, WHITE, add(at(s, -0.13, 0.0), mul(d0, 0.0)), (0.035, 0.19, 0.035), ((1, 0, 0), lean, norm(cross((1, 0, 0), lean))))
    boom.box(T, WHITE, at(CONV_L - 0.20, 0.45, 0.0), (CH + 0.04, 0.20, 0.40), ax)               # the head's hood
    boom.span("lamp", LAMP, sub(at(CONV_L + 0.15, 0.55, 0.0), (0.12, 0.05, 0.02)), add(at(CONV_L + 0.15, 0.55, 0.0), (0.12, 0.05, 0.02)))
    # the fold hinge part way up, as the real one folds for transport (drawn only)
    for sx in (1, -1):
        boom.cyl(S, STEEL, at(3.6, 0.15, sx * (CH + 0.09)), at(3.6, 0.15, sx * (CH + 0.18)), 0.09, 12)

    # --- the drum unit, hung on the slider: the 3.8 m housing (side plates, hood, moldboard), and the drum
    yb = G
    for sx in (1, -1):
        x = sx * HOUSE_X
        unit.span(T, WHITE, (x - 0.04, yb + 0.04, DRUM_O[2] - 0.85), (x + 0.04, FRAME_B - 0.04, DRUM_O[2] + 0.85))
        unit.span(S, STEEL, (x - 0.06, yb, DRUM_O[2] - 0.90), (x + 0.06, yb + 0.10, DRUM_O[2] + 0.90))   # side plate skids
        unit.span(REDP, WHITE, (x + sx * 0.04, yb + 0.25, DRUM_O[2] + 0.20), (x + sx * 0.05, yb + 0.55, DRUM_O[2] + 0.70))
        unit.cyl(T, WHITE, (x, DRUM_O[1], DRUM_O[2]), (x + sx * 0.10, DRUM_O[1], DRUM_O[2]), 0.32, 20)  # drum bearing
    for k in range(6):                                                                            # the hood's curve
        a0 = math.radians(15 + k * 30)
        cz, cy = DRUM_O[2] + 0.68 * math.cos(a0), DRUM_O[1] + 0.68 * math.sin(a0)
        unit.box(T, WHITE, (0.0, cy, cz), (HOUSE_X - 0.04, 0.04, 0.19), ((1, 0, 0), (0, math.sin(a0), math.cos(a0)), (0, -math.cos(a0), math.sin(a0))))
    unit.span(T, WHITE, (-HOUSE_X + 0.04, yb + 0.10, DRUM_O[2] - 0.85), (HOUSE_X - 0.04, DRUM_O[1] + 0.20, DRUM_O[2] - 0.77))   # moldboard
    unit.span(S, STEEL, (-HOUSE_X + 0.04, yb, DRUM_O[2] - 0.87), (HOUSE_X - 0.04, yb + 0.10, DRUM_O[2] - 0.79))   # its scraper blade
    for x in (-1.40, -0.45, 0.45, 1.40):                                                          # the scraper's rams
        unit.cyl(S, CHROME, (x, DRUM_O[1] + 0.20, DRUM_O[2] - 0.82), (x, FRAME_B - 0.04, DRUM_O[2] - 0.82), 0.05, 10)
    # v11: the edge protectors outside the side plates: a tall grey door with a round inspection port, red and white
    # warning bands along its foot, two rams that carry it, and the levelling sensor (Sonic-Ski) on an arm behind it
    for sx in (1, -1):
        x = sx * (HOUSE_X + 0.16)
        z0, z1 = DRUM_O[2] - 1.05, DRUM_O[2] + 1.05
        unit.span(T, WHITE, (x - 0.03, yb + 0.03, z0), (x + 0.03, FRAME_B - 0.10, z1))
        unit.cyl(D, DARK, (x + sx * 0.03, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), (x + sx * 0.036, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), 0.24, 22)
        unit.cyl(S, STEEL, (x + sx * 0.03, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), (x + sx * 0.045, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), 0.07, 10)
        for i in range(8):
            za, zb = z0 + (z1 - z0) * i / 8, z0 + (z1 - z0) * (i + 1) / 8
            unit.span(REDP if i % 2 == 0 else P, WHITE, (x + sx * 0.03 - 0.004, yb + 0.06, za), (x + sx * 0.03 + 0.004, yb + 0.22, zb))
        for z in (z0 + 0.30, z1 - 0.30):
            unit.cyl(T, WHITE, (x + sx * 0.08, FRAME_B - 0.12, z), (x + sx * 0.08, yb + 0.75, z), 0.055, 10)
            unit.cyl(S, CHROME, (x + sx * 0.08, yb + 0.75, z), (x + sx * 0.08, yb + 0.30, z), 0.03, 8)
        unit.span(S, STEEL, (x + sx * 0.04, yb + 0.70, z0 - 0.50), (x + sx * 0.08, yb + 0.76, z0 + 0.10))   # the sensor's arm
        unit.span("paint:sensor", WHITE, (x + sx * 0.02, yb + 0.48, z0 - 0.62), (x + sx * 0.12, yb + 0.70, z0 - 0.42))
        unit.span(D, DARK, (x + sx * 0.03, yb + 0.44, z0 - 0.58), (x + sx * 0.11, yb + 0.48, z0 - 0.46))

    drum = Part("drum", DRUM_O, unit)
    Part("drum_axis", add(DRUM_O, (1.0, 0.0, 0.0)), drum)
    drum.cyl(D, DARK, (-HALF_CUT, DRUM_O[1], DRUM_O[2]), (HALF_CUT, DRUM_O[1], DRUM_O[2]), DRUM_R - 0.12, 26)
    drum.cyl(S, STEEL, (-HALF_CUT - 0.02, DRUM_O[1], DRUM_O[2]), (HALF_CUT + 0.02, DRUM_O[1], DRUM_O[2]), 0.20, 12)
    # the picks: two helices from each end toward the middle, a holder and a carbide tip each
    per_side = int((HALF_CUT - 0.05) / 0.06)
    for side in (1, -1):
        for k in range(per_side):
            x = side * (HALF_CUT - 0.04 - k * 0.06)
            for start in (0, 180):
                a = math.radians(start + side * k * 14)
                rdir = (0.0, math.sin(a), math.cos(a))
                tdir = (0.0, -math.cos(a), math.sin(a))
                base = add((x, DRUM_O[1], DRUM_O[2]), mul(rdir, DRUM_R - 0.12))
                drum.box(S, STEEL, add(base, mul(rdir, 0.04)), (0.024, 0.04, 0.032), ((1, 0, 0), rdir, tdir))
                drum.box("paint:pick", WHITE, add(base, mul(rdir, 0.10)), (0.011, 0.02, 0.011), ((1, 0, 0), rdir, tdir))
    return roots, dict(shoes=shoes, path=[(-1.1, 0.17), (-0.9, 0.17), (-0.9, 0.23), (-1.1, 0.23)], length=0.52,
                       tow=tow, idlers=idlers, track_shoes=track_shoes, pitch=POD_LOOP / round(POD_LOOP / PITCH))


# ---------------------------------------------------------------------------------------------------------------
# The item file
def item_toml(info):
    DO = DRUM_O
    tows = "\n".join(
        '[[recovery]]\nbody = "hull"\nside = "%s"\nat = [%.3f, %.3f, %.3f]\nthrough = [1.0, 0.0, 0.0]\nface = [0.0, 0.0, %.1f]\ndrawn = false\nname = "clevis"\n'
        % ("front" if z > 0 else "rear", x, y, z, 1.0 if z > 0 else -1.0) for (x, y, z) in info["tow"])
    def span_shape(lo, hi):
        return "{ box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f] }" % tuple(
            [abs(b - a) / 2 for a, b in zip(lo, hi)] + [(a + b) / 2 for a, b in zip(lo, hi)])
    hull_shapes = [
        span_shape((-BODY_X + 0.10, FRAME_B, BODY_ZR), (BODY_X - 0.10, FRAME_T, BODY_ZF)),         # the chassis
        span_shape((-BODY_X, FRAME_T, BODY_ZR), (BODY_X, G + 3.20, -1.40)),                      # the engine house
        span_shape((-BODY_X, FRAME_T, 1.75), (BODY_X, G + 2.55, BODY_ZF)),                       # the front body
        span_shape((-1.50, ROOF - 0.14, -1.55), (1.50, ROOF, 1.85)),                             # the canopy
        span_shape((-0.55, PIVOT[1] - 0.25, BODY_ZF - 0.10), (0.55, FRAME_T, PIVOT[2] + 0.15)),  # the conveyor's mount
    ]
    for sx in (1, -1):
        x = sx * XT
        for zc in (ZF, ZR):
            hull_shapes.append("{ box = [0.17, %.3f, 0.17], at = [%.3f, %.3f, %.3f] }" % ((FRAME_B - TOP) / 2 + 0.06, x, (FRAME_B + TOP) / 2, zc))
            hull_shapes.append("{ box = [%.2f, 0.17, %.3f], at = [%.3f, %.3f, %.3f] }" % (TW, A + RP - 0.05, x, HUB + 0.02, zc))
    return f'''# Big Dig Cold Planer: a 3.8 m tracked cold milling machine, styled and sized after the Wirtgen W 250 XF with its
# FB3800 drum assembly (half the slipform paver's 7.3 m slab in one pass). Built by tools\\build_planer.py: the model
# is made in that script.
#
# The item's frame: +x left, +y up, +z forward, the origin in the main frame's middle {-G:.2f} m over the ground the tracks
# stand on. The drum unit (drum, housing, moldboard) is its own body hung on a vertical slider, the drum lift: at 0 the
# drum's teeth touch the track ground; down to -0.35 it mills that deep, up to +0.30 it clears the ground to travel.
#
# Milling is the step script's, through the mod loader's extended Luau (terrain.dig, the exact amount, one 0.25 m ground
# cell at a time): with Milling on and the machine creeping forward, every cell under the drum is cut down to the drum's
# bottom (or, with the grade lock, to the level it held when locked). What it takes goes up the front discharge conveyor:
# with the crusher_rocks code mod it rides the belt as gravel and pours off the tip (into a truck under it); without it,
# it is heaped on the ground under the tip. The conveyor is drawn only, its swing and raise kept on two hidden dials.

name = "Big Dig Cold Planer"

[scripts]
step = "bigdig_planer_step.luau"
render = "bigdig_planer_render.luau"
cab = "bigdig_planer_cab.luau"

[tune]
swell = {{ value = 1.3, min = 1.0, max = 2.0 }}               # loose millings per m3 of solid ground milled
crush = {{ value = 1, min = 0, max = 1 }}                     # 1: concrete, asphalt and rock leave as gravel (millings); 0: every material leaves as itself
belt_speed = {{ value = 4.0, min = 0.5, max = 10.0 }}         # m/s, the discharge conveyor at the start (4: keeps up with the full 3.8 m x 0.35 m cut at 0.4 m/s); Home / End change it in the seat
buffer = {{ value = 3.0, min = 0.5, max = 20.0 }}             # m3 of millings waiting for the belt before milling pauses
max_edits = {{ value = 40, min = 4, max = 200 }}              # ground cells milled a tick at most; the rest wait their turn
log = {{ value = 1, min = 0, max = 1 }}                       # 1: milling lines in mods\\modloader.log every few seconds

[model]
file = "{MESH}.mesh"
walk = "{MESH}.walk.toml"
rig = "{MESH}_rig.toml"
axes = ["left", "up", "forward"]
color = [0.92, 0.93, 0.92]           # the light grey-white body
trim = [0.30, 0.32, 0.34]            # the dark grey chassis
station_color = [0.16, 0.16, 0.17]
inside = ["dash"]                    # the dashboard's dials and indicators: drawn in the cab view, turned by the cab script

[model.paint]
hose = [0.58, 0.56, 0.50]            # the suction duct's corrugated hose
mirror = [0.55, 0.68, 0.78]
dial_speed = [0.20, 0.75, 0.30]      # the dashboard's dial rings: travel speed green,
dial_depth = [0.95, 0.45, 0.10]      #   depth of cut orange,
dial_belt = [0.20, 0.50, 0.95]       #   conveyor speed blue,
dial_rpm = [0.85, 0.85, 0.85]        #   engine revs white
dial_face = [0.04, 0.04, 0.05]
needle = [1.00, 0.25, 0.10]
tick = [0.95, 0.95, 0.95]
ind_mill = [0.15, 1.00, 0.25]        # indicators lit: milling green, grade lock blue, transport amber, conveyor full red
ind_grade = [0.20, 0.55, 1.00]
ind_transport = [1.00, 0.70, 0.05]
ind_full = [1.00, 0.10, 0.05]
sensor = [0.95, 0.80, 0.10]          # the levelling sensors
screen = [0.10, 0.28, 0.34]
switch = [0.55, 0.56, 0.58]
switch_red = [0.80, 0.08, 0.06]
stripe = [0.93, 0.33, 0.08]          # the orange pinstripes
red = [0.80, 0.12, 0.08]             # crawler plates and chevron boards
pad = [0.95, 0.62, 0.10]             # the crawlers' shoe pads
pick = [0.95, 0.45, 0.10]            # the picks' carbide tips

[[body]]
name = "hull"
part = "frame"
mass = 43000                         # the W 250 XF's 44 t operating weight, less its standard drum unit
center_of_mass = [0.0, 0.25, -0.60]  # the engines at the rear
inertia_box = [1.40, 1.30, 4.10]
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
hull = true
shape = [
  {(",\n  ").join(hull_shapes)},
]

[[body]]
name = "drum_unit"
origin = [{DO[0]:.3f}, {DO[1]:.3f}, {DO[2]:.3f}]
part = "drum_unit"
mass = 8000                          # the FB3800 drum assembly's 4.5 t, its drum's 2.45 t, and the housing's steel
inertia = "shapes"
friction = 0.6
sleeps = false
# Every shape off the ground: the drum rides over it (the milling is the script's), and still meets machines and rocks.
shape = [
  {{ box = [{HOUSE_X + 0.06:.2f}, {(FRAME_B - 0.04 - G) / 2:.3f}, 0.90], at = [0.0, {(FRAME_B - 0.04 + G) / 2:.3f}, {DO[2]:.3f}], ground = false }},
]

[[joint]]
name = "drum_lift"
kind = "slider"
parent = "hull"
child = "drum_unit"
at = [{DO[0]:.3f}, {DO[1]:.3f}, {DO[2]:.3f}]
axis = [0.0, 1.0, 0.0]
min = -0.35
max = 0.30

[[ram]]
name = "drum_ram"
joint = "drum_lift"
pump = "pump"
ask = "drum_height.value"
rate = 0.06
relief = 600000

# Two hidden dials the render and step scripts read, as the game saves and sends every hinge: the loading conveyor's swing
# (degrees, left positive) and its raise (degrees over the {CONV_P0:.0f} it is modelled at). Tiny boxes inside the frame.
[[body]]
name = "swing_dial"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{{ box = [0.02, 0.02, 0.02], at = [0.0, 0.0, 1.0], ground = false }}]

[[joint]]
name = "conv_swing"
kind = "hinge"
parent = "hull"
child = "swing_dial"
at = [0.0, 0.0, 1.0]
axis = [0.0, 1.0, 0.0]
min_deg = -{SWING}
max_deg = {SWING}

[[ram]]
name = "conv_swing_ram"
joint = "conv_swing"
pump = "pump"
ask = "conveyor_swing.value"
rate_deg = 12

[[body]]
name = "raise_dial"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{{ box = [0.02, 0.02, 0.02], at = [0.0, 0.0, 0.6], ground = false }}]

[[joint]]
name = "conv_raise"
kind = "hinge"
parent = "hull"
child = "raise_dial"
at = [0.0, 0.0, 0.6]
axis = [1.0, 0.0, 0.0]
min_deg = -10
max_deg = 10

[[ram]]
name = "conv_raise_ram"
joint = "conv_raise"
pump = "pump"
ask = "conveyor_raise.value"
rate_deg = 5

# A third hidden dial: milling's switch, so the render script (which cannot read levers) spins the drum on every game.
[[body]]
name = "mill_dial"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{{ box = [0.02, 0.02, 0.02], at = [0.0, 0.0, 0.2], ground = false }}]

[[joint]]
name = "mill_switch"
kind = "hinge"
parent = "hull"
child = "mill_dial"
at = [0.0, 0.0, 0.2]
axis = [0.0, 1.0, 0.0]
min_deg = -10
max_deg = 10

[[ram]]
name = "mill_switch_ram"
joint = "mill_switch"
pump = "pump"
rate_deg = 40

# Two more the step script turns itself, for the dashboard: the conveyor's belt speed (degrees = m/s) and its warning
# (10 while the conveyor is full or the machine runs ahead of it).
[[body]]
name = "belt_dial_body"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{{ box = [0.02, 0.02, 0.02], at = [0.0, 0.0, -0.2], ground = false }}]

[[joint]]
name = "belt_dial"
kind = "hinge"
parent = "hull"
child = "belt_dial_body"
at = [0.0, 0.0, -0.2]
axis = [0.0, 1.0, 0.0]
min_deg = -1
max_deg = 11

[[ram]]
name = "belt_dial_ram"
joint = "belt_dial"
pump = "pump"
rate_deg = 20

[[body]]
name = "warn_dial_body"
mass = 5
inertia = [0.05, 0.05, 0.05]
shape = [{{ box = [0.02, 0.02, 0.02], at = [0.0, 0.0, -0.6], ground = false }}]

[[joint]]
name = "warn_dial"
kind = "hinge"
parent = "hull"
child = "warn_dial_body"
at = [0.0, 0.0, -0.6]
axis = [0.0, 1.0, 0.0]
min_deg = -1
max_deg = 11

[[ram]]
name = "warn_dial_ram"
joint = "warn_dial"
pump = "pump"
rate_deg = 40

[[track_pair]]
name = "tracks"
x = {XT:.2f}
axle_y = {HUB:.3f}
stations = 10
spacing = 0.92
radius = {RP + 0.04:.2f}
width = {2 * TW:.2f}
seat = 0.002
friction = 1.0
keyed = 0.6
shear_gain = 0.5
wear = 2
flat_length = 0.92
longitudinal_friction = 2.0
lateral_friction = 0.55
rolling_resistance = 0.05
compact_depth = 0.3

[[engine]]
name = "engine"
seat = "cab"
start_s = 1.0
idle_rpm = 800
rated_rpm = 1900
power = 900000                       # two 627 kW diesels, 900 kW together
governor = {{ range = "range.position", range_rpm = [1500, 1700, 1900], load_rpm = 400, demand = "mill.value", demand_free = 0.0, demand_full = 1.0 }}   # milling on: full 1900 rpm

[[pump]]
name = "pump"
engine = "engine"

[[hydrostatic_drive]]
name = "drive"
engine = "engine"
tracks = "tracks"
left = "travel.left"
right = "travel.right"
brake = "brake.value"
range = {{ share = "range.value" }}
rimpull = 2000000                    # the game's most, about four times the machine's weight
top_speed = 1.47                     # 88 m/min, the W 250 XF's top travel and milling speed
stroke_s = 0.8
brake_rise_s = 0.15
pivot_speed = 0.45
turn_speed = 0.55
load_sense = 1.0

[[seat]]
name = "cab"
body = "hull"
eye = [0.95, {DECK + 1.65:.2f}, 0.80]
spring = {{ hz = 1.6, damping = 0.35, travel = 0.02 }}
fov_deg = 80
chase_focus = {{ body = "hull", at = [0.0, 0.0, 1.5], up = 2.0 }}

[[control]]
name = "throttle"
label = "Throttle"
kind = "axis"
ends = ["reverse", "forward"]
key = "W / S"
pad = "-LS y"
stick = "-left y"

[[control]]
name = "steer"
label = "Steer"
kind = "axis"
ends = ["left", "right"]
key = "D / A"
pad = "LS x"
stick = "left x"

[[control]]
name = "brake"
label = "Brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.10, 0.30, 1.0]
start = 0

[[control]]
name = "drum_height"
label = "Drum lower / raise"
kind = "axis"
ends = ["lower", "raise"]
key = "Up / Down"
pad = "LB + -RS y"
stick = "-right y"

[[control]]
name = "mill"
label = "Milling on / off"
kind = "toggle"
key = "N"
pad = "A"
stick = "right button 4"

[[control]]
name = "grade_lock"
label = "Grade lock (hold this level)"
kind = "toggle"
key = "G"
pad = "d-pad up"
stick = "right hat up"

[[control]]
name = "conveyor_swing"
label = "Conveyor swing"
kind = "axis"
ends = ["right", "left"]
key = "Left / Right"
pad = "RB + -RS x"

[[control]]
name = "conveyor_raise"
label = "Conveyor lower / raise"
kind = "axis"
ends = ["lower", "raise"]
key = "PageUp / PageDown"
pad = "RB + -RS y"

[[control]]
name = "transport_mode"
label = "Transport mode (drum up, no milling)"
kind = "toggle"
key = "Y"
pad = "d-pad down"
stick = "right hat down"

[[control]]
name = "belt_adjust"
label = "Conveyor belt speed"
kind = "axis"
ends = ["slower", "faster"]
key = "Home / End"

[[control]]
name = "horn"
label = "Horn"
kind = "hold"
key = "M"

[[filter]]
name = "travel"
throttle = "throttle.value"
steer = "steer.value"

{tows}
[[lamp]]
part = "frame"
at = [1.10, {ROOF - 0.11:.2f}, 1.95]
aim = [0.0, -0.45, 1.0]

[[lamp]]
part = "frame"
at = [-1.10, {ROOF - 0.11:.2f}, 1.95]
aim = [0.0, -0.45, 1.0]

[[lamp]]
part = "frame"
at = [0.95, {FRAME_T + 0.31:.2f}, {BODY_ZF + 0.05:.2f}]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "frame"
at = [-0.95, {FRAME_T + 0.31:.2f}, {BODY_ZF + 0.05:.2f}]
aim = [0.0, -0.10, 1.0]

[[lamp]]
kind = "backup"
part = "frame"
at = [1.10, {ROOF - 0.11:.2f}, -1.65]
aim = [0.0, -0.70, -1.0]

[[lamp]]
kind = "backup"
part = "frame"
at = [-1.10, {ROOF - 0.11:.2f}, -1.65]
aim = [0.0, -0.70, -1.0]

[[lamp]]
kind = "tail"
part = "frame"
at = [0.95, {FRAME_T + 0.36:.2f}, {BODY_ZR - 0.06:.2f}]
aim = [0.0, 0.0, -1.0]

[[lamp]]
kind = "tail"
part = "frame"
at = [-0.95, {FRAME_T + 0.36:.2f}, {BODY_ZR - 0.06:.2f}]
aim = [0.0, 0.0, -1.0]

[exhaust]
part = "frame"
at = [0.85, {G + 4.0:.2f}, -3.85]
aim = [0.0, 1.0, 0.0]

# Heard: the game's crawler dozer's engine, pump and belts (its recordings, from the modding zip's example).
[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.25
load_lift = 0.45
cylinders = 6
pipe_m = 1.4
muffler_m = 0.7
stack_m = 1.1
knock = 1.0
block_modes_hz = [520, 910, 1480, 2250, 3400]
valves = 1.0
turbo = 1.0
spool_s = 1.0
fan = 1.0
wander = 0.012
samples = [{{ file = "engine_dozer_1.wav", rpm = 850 }}, {{ file = "engine_dozer_2.wav", rpm = 966, at_rpm = 1300 }}, {{ file = "engine_dozer_3.wav", rpm = 982, at_rpm = 1800 }}, {{ file = "engine_dozer_4.wav", rpm = 1238 }}]
sample_gain = 1.38
sample_load_db = 3.0
start = {{ file = "dozer_start.wav", gain = 1.6, fade_s = 0.3 }}

[[pump_voice]]
pump = "pump"
relief = {{ file = "relief_valve_hiss.wav", gain = 2.9, pitch = 0.8 }}

[[track_voice]]
speeds = {{ left = "drive.left_speed", right = "drive.right_speed" }}
hits = [{", ".join('"track_hit_%d.wav"' % i for i in range(1, 25))}]
beds = [{{ file = "track_bed_1.wav", speed = 0.5 }}, {{ file = "track_bed_2.wav", speed = 1.0 }}, {{ file = "track_bed_3.wav", speed = 1.6 }}, {{ file = "track_bed_4.wav", speed = 2.4 }}]
hit_gain = 0.8
bed_gain = 1.6
bed_stretch = 1.25
full_speed = 1.0
pick_spread = 0.35
pitch_spread = 0.075
level_spread_db = 2.0
asphalt_hz = 20000
dirt_hz = 5000
grass_hz = 4500
gravel_hz = 8000
mud_hz = 2500
snow_hz = 3000
asphalt_gain = 2.0
gravel_gain = 1.4

[[horn]]
control = "horn"
file = "horn_2.wav"
release_s = 3.71
pitch = 0.954
'''


def rig_toml(info):
    pts = ", ".join("[%.5f, %.5f]" % p for p in info["path"])
    out = ["# The pods carry their own drawn shoes, so the belt here is only one tiny shoe a side hidden in the frame: with",
           "# a belt in the rig the game draws no plain tracks of its own.",
           "[path]", "points = [%s]" % pts, "length = %.6f" % info["length"], ""]
    for name, side, ph in info["shoes"]:
        out += ["[[track]]", 'node = "%s"' % name, "side = %d" % side, "phase_m = %.6f" % ph, ""]
    return "\n".join(out)


MOD_TOML = f'''format = 2
id = "{MOD_ID}"
name = "Big Dig Cold Planer"
author = "Big Dig (model and setup)"
version = {VERSION}

[[item]]
id = "{ITEM}"
file = "{ITEM}.toml"
'''

STEP_HEAD = f'''-- Big Dig Cold Planer: the milling (step script, on the game that simulates the machine).
--
-- With Milling on, the engine running and the machine creeping forward, every 0.25 m ground cell under the drum's line
-- is cut down to the drum's bottom through the mod loader's extended Luau: terrain.dig at the cell's middle with a
-- radius under one cell takes exactly the amount asked off that one cell, whatever it is made of (concrete, asphalt,
-- road mix, dirt). With the grade lock on, the cells are cut to the level the drum's bottom had when it was locked
-- instead, for a flat pad. Each cell is cut once as the drum passes (terrain.height lags its edits by some ticks).
--
-- What it takes goes up the loading conveyor: with the crusher_rocks code mod ("Tracked Crusher-Screener: boulders")
-- it rides the belt as the game's loose gravel and pours off the tip, into a truck standing under it or onto a pile;
-- without it, it is heaped on the ground under the tip (terrain.fill, the material it milled).

local DRUM_B = {G:.3f}                 -- the drum's bottom at drum_lift 0, item frame
local DRUM_Z = {DRUM_O[2]:.3f}                  -- the drum's line
local HALF_CUT = {HALF_CUT:.3f}
local PIVOT = {{ {PIVOT[0]:.3f}, {PIVOT[1]:.3f}, {PIVOT[2]:.3f} }}   -- the conveyor's slew and raise pivot
local CONV_L = {CONV_L:.3f}
local CONV_P0 = {CONV_P0:.1f}
local BELT_HALF = {BELT_HALF:.2f}
'''

STEP = r'''local CELL = 0.25                      -- the game's ground grid
local ONE_CELL = 0.13                  -- a dig radius that reaches one cell alone: the exact amount, no soft edge
local DONE_CAP = 3000
local QUEUE_CAP = 160                  -- cells waiting to be cut at most (about nine drum widths): past it the drum
                                       -- takes no more till the conveyor catches up, and the driver is told to slow down
local tooFast = 0                      -- seconds left of the SLOW DOWN warning

local hull = machine.body("hull")
local drumRam = machine.ram("drum_ram")
local beltDialRam = machine.ram("belt_dial_ram")
local warnDialRam = machine.ram("warn_dial_ram")
local millDialRam = machine.ram("mill_switch_ram")
local hasTerrain = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
local hasBelt = crusher_rocks ~= nil and crusher_rocks.belt ~= nil and crusher_rocks.open ~= nil

local done, old, doneCount = {}, {}, 0
local queue, qHead, qTail = {}, 1, 0
local held = 0              -- m3 of loose millings waiting for the belt (or the pile)
local heldId: number? = nil -- what they are: the site's gravel with the belt, else the milled material itself
local lastMilledId: number? = nil
local gravelId: number? = nil
local milledM3, pouredM3 = 0, 0
local cells, concreteCells = 0, 0
local slot: number? = nil
local slotWait = 0
local dropWait = 0
local wasMilling, wasOn = false, false
local lockOn, lockY = false, 0
local warned = {}
local showWait, logWait = 0, 0
local datum = 0
local full = false

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_planer:", ...)
    end
end

local function note(...)
    if loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "bigdig_planer:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if not warned[key] then
        warned[key] = true
        machine.toast(text)
        note(text)
    end
end

-- A point of the item frame (+x left, +y up, +z forward) to the site, by the main frame.
local function toWorld(lx: number, ly: number, lz: number)
    local p = hull:position()
    local u = hull:up()
    local f = hull:forward()
    local r = hull:right()
    return p.x - r.x * lx + u.x * ly + f.x * lz,
           p.y - r.y * lx + u.y * ly + f.y * lz + datum,
           p.z - r.z * lx + u.z * ly + f.z * lz
end

local function calibrate()
    local p = hull:position()
    local ok, th = pcall(terrain.height, p.x, p.z)
    local over = hull:height()
    if ok and th ~= nil and over ~= nil then
        datum = th - (p.y - over)
    end
end

local function materialAt(x: number, y: number, z: number)
    if terrain.material == nil then return nil, nil end
    local ok, name, id = pcall(terrain.material, x, y, z)
    if ok then return name, id end
    return nil, nil
end

local function drumY(): number
    return DRUM_B + machine.joint("drum_lift")
end

-- The conveyor's line in the item frame: its direction and its belt's up, from the two hidden dials.
local function conveyorAxes()
    local s = math.rad(machine.joint("conv_swing"))
    local p = math.rad(CONV_P0 + machine.joint("conv_raise"))
    local dx, dy, dz = math.sin(s) * math.cos(p), math.sin(p), math.cos(s) * math.cos(p)
    local ux, uy, uz = -math.sin(s) * math.sin(p), math.cos(p), -math.cos(s) * math.sin(p)
    return dx, dy, dz, ux, uy, uz
end

local function conveyorPoint(along: number, up: number)
    local dx, dy, dz, ux, uy, uz = conveyorAxes()
    return toWorld(PIVOT[1] + dx * along + ux * up, PIVOT[2] + dy * along + uy * up, PIVOT[3] + dz * along + uz * up)
end

-- Queues the cells under the drum's line that have not been queued lately, with the level each is cut to.
local function sample()
    local step = 0.2
    local n = math.ceil((2 * HALF_CUT - 0.1) / step)
    local ly = drumY()
    -- Level across: every cell is cut to the drum's middle height, so a machine leaning on one track still mills flat
    -- side to side (the real machine levels on its four legs).
    local _, midY, _ = toWorld(0, ly, DRUM_Z)
    for i = 0, n do
        local lx = -HALF_CUT + 0.05 + (2 * HALF_CUT - 0.1) * i / n
        local x, _, z = toWorld(lx, ly, DRUM_Z)
        local y = midY
        local ix, iz = math.floor(x / CELL), math.floor(z / CELL)
        local key = ix * 1000003 + iz
        if not done[key] and not old[key] then
            if qTail - qHead + 1 >= QUEUE_CAP then
                tooFast = 1.0          -- left uncut, so the drum still takes it if the machine is held back over it
                return
            end
            done[key] = true
            doneCount += 1
            if doneCount >= DONE_CAP then old, done, doneCount = done, {}, 0 end
            qTail += 1
            queue[qTail] = { (ix + 0.5) * CELL, (iz + 0.5) * CELL, if lockOn then lockY else y }
        end
    end
end

-- What waits for the belt, by what it leaves as: each material milled goes out as itself, but the hard ones (concrete,
-- asphalt, rock) come out crushed to gravel, as real millings do (tune crush = 0 sends them out as themselves too).
local CRUSHED = { concrete = "gravel", asphalt = "gravel", rock = "gravel", quartz = "quartz_gravel" }
local lots: { [string]: number } = {}
local beltIds: { [string]: number | boolean } = {}

local function outName(name: string?): string
    if name == nil then return "gravel" end
    if tune.crush >= 0.5 and CRUSHED[name] then return CRUSHED[name] end
    return name
end

-- the belt's id for a material's name, false where the belt knows no such material
local function beltId(name: string): number?
    local b = beltIds[name]
    if b == nil then
        local ok, id = false, nil
        if crusher_rocks ~= nil and crusher_rocks.material ~= nil then ok, id = pcall(crusher_rocks.material, name) end
        b = if ok and type(id) == "number" then id else false
        beltIds[name] = b
        note("conveyor: material", name, "is", tostring(b))
    end
    return if b == false then nil else b :: number
end

local function addLot(name: string?, m3: number)
    local out = outName(name)
    lots[out] = (lots[out] or 0) + m3
end

-- the largest lot waiting, its name and the belt's id for it (gravel stands in for one the belt cannot carry)
local function biggestLot(): (string?, number?, number)
    local best, most = nil, 0
    for n, m in lots do
        if m > most then best, most = n, m end
    end
    if best == nil then return nil, nil, 0 end
    return best, beltId(best) or gravelId, most
end

local function lotsText(): string
    local parts = {}
    for n, m in lots do table.insert(parts, string.format("%s %.2f", n, m)) end
    return if #parts > 0 then table.concat(parts, ", ") else "none"
end

local function takeLot(name: string, m3: number)
    local left = (lots[name] or 0) - m3
    lots[name] = if left > 0.0005 then left else nil
end

-- Loose material (grains: a pile poured, spill off a bucket) the turning drum meets: taken up from a box round the drum
-- by the crusher_rocks code mod, as the jaw crusher's hopper takes its loose soil, and sent up the belt as itself.
-- The box is the hull's frame (+x left, +y up, +z forward), the drum's 3.8 m across and a metre either side of it.
local GRAB_CALLS, GRAB_MAX = 4, 8      -- calls a tick, grains a call
local looseM3 = 0
local function pickLoose()
    if crusher_rocks == nil or crusher_rocks.grains == nil or slot == nil then return end
    local p, u, f = hull:position(), hull:up(), hull:forward()
    local y0 = drumY() - 0.15
    local y1 = drumY() + 1.0
    local x0, x1 = -HALF_CUT - 0.1, HALF_CUT + 0.1
    local z0, z1 = DRUM_Z - 1.0, DRUM_Z + 1.0
    for _ = 1, GRAB_CALLS do
        if held >= tune.buffer then return end
        local ok, name, id, m3 = pcall(crusher_rocks.grains, slot, p.x, p.y, p.z, u.x, u.y, u.z, f.x, f.y, f.z,
            x0, y0, z0, x1, y1, z1, y1, x0, z0, x1, z1, y1, GRAB_MAX)
        if not ok then
            warnOnce("grains", "Loose pickup: the crusher_rocks grains call refused: " .. tostring(name))
            return
        end
        if not name or (m3 or 0) <= 0 then return end
        held += m3
        looseM3 += m3
        addLot(name, m3)
    end
end

local flatTried: { [string]: boolean } = {}
local function mill()
    local budget = tune.max_edits
    while budget >= 1 and qHead <= qTail and held < tune.buffer do
        local q = queue[qHead]
        queue[qHead] = nil
        qHead += 1
        local ok, h = pcall(terrain.height, q[1], q[2])
        if ok and h ~= nil then
            local cut = h - q[3]
            if cut > 1.5 then
                log(string.format("skipped a cell %.2f m over the drum", cut))
            elseif cut > 0.005 then
                local name, id = materialAt(q[1], h - 0.02, q[2])
                local okd, v = pcall(terrain.dig, q[1], q[2], ONE_CELL, math.min(1.2, cut))
                local m3 = if okd then math.abs(v or 0) else 0
                if m3 <= 0 and name ~= nil and terrain.flatten ~= nil then
                    -- the dig took nothing (some ground will not dig): bring the cell down to the drum instead.
                    -- Only real ground (a named material): open air under a rock prop would be filled, not cut.
                    local okf, fv = pcall(terrain.flatten, q[1], q[2], ONE_CELL, math.max(q[3], h - 1.2))
                    if not flatTried[name] then
                        flatTried[name] = true
                        log(string.format("%s: dig took %s, flatten took %s", name, tostring(v), tostring(fv)))
                    end
                    if okf and type(fv) == "number" and fv < 0 then m3 = -fv end
                end
                if m3 > 0 then
                    milledM3 += m3
                    held += m3 * tune.swell
                    addLot(name, m3 * tune.swell)
                    cells += 1
                    if name == "concrete" then concreteCells += 1 end
                    if id ~= nil then lastMilledId = id end
                end
            end
        end
        budget -= 1
    end
    if qHead > qTail then queue, qHead, qTail = {}, 1, 0 end
end

-- The belt, with the crusher_rocks code mod: the millings ride it and pour off the tip as loose gravel.
local function openSlot(dt: number)
    if slot ~= nil or not hasBelt then return end
    slotWait -= dt
    if slotWait > 0 then return end
    slotWait = 1
    local p = hull:position()
    local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
    local name = "planer_" .. tostring(if okn and n then n else 0)
    local ok, s = pcall(crusher_rocks.open, name)
    if ok and s then
        slot = s
        note("conveyor: crusher_rocks slot", s, "as", name)
    end
    if gravelId == nil and crusher_rocks.material ~= nil then
        local okm, id = pcall(crusher_rocks.material, "gravel")
        if okm and id then
            gravelId = id
            note("conveyor: the site's gravel is material", id)
        end
    end
end

-- The belt's speed: starts at the tune's, Home / End change it in the seat, 0.5 to 10 m/s.
local BELT_MIN, BELT_MAX, BELT_RATE = 0.5, 10.0, 2.0
-- Where the millings land on the belt, metres from its foot: the belt takes only what finds room there.
local LAND_S0, LAND_S1 = 0.3, 3.0
local takenM3 = 0           -- m3 the belt took since the last log line, and its waiting count
local lastWaiting = 0
local beltSet: number? = nil
local function beltSpeed(): number
    if beltSet == nil then beltSet = math.clamp(tune.belt_speed, BELT_MIN, BELT_MAX) end
    return beltSet :: number
end
local function adjustBelt(dt: number)
    local a = machine.lever("belt_adjust")
    if math.abs(a) > 0.05 then
        beltSet = math.clamp(beltSpeed() + a * BELT_RATE * dt, BELT_MIN, BELT_MAX)
    end
end

-- v9: three lanes side by side under the cover, one slot's belts 0, 1 and 2 (as the jaw crusher runs three): one
-- belt took about 0.5 m3/s however fast it ran, so three carry the full cut.
local LANES = { -0.36, 0.0, 0.36 }      -- each lane's middle across the conveyor, m
local LANE_HALF = 0.14

-- A point along the conveyor (m from the pivot), up off its line and across it (+ to its left), in the site.
local function lanePoint(along: number, up: number, across: number)
    local dx, dy, dz, ux, uy, uz = conveyorAxes()
    local s = math.rad(machine.joint("conv_swing"))
    local cx, cz = math.cos(s), -math.sin(s)
    return toWorld(PIVOT[1] + dx * along + ux * up + cx * across, PIVOT[2] + dy * along + uy * up,
        PIVOT[3] + dz * along + uz * up + cz * across)
end

local function belt(dt: number)
    local speed = if machine.running() then beltSpeed() else 0
    local waitingAll = 0
    for k, across in LANES do
        local fx, fy, fz = lanePoint(0.5, 0.26, across)
        local tx, ty, tz = lanePoint(CONV_L, 0.26, across)
        local ux, uy, uz = lanePoint(0.5, 1.26, across)
        ux, uy, uz = ux - fx, uy - fy, uz - fz
        -- each lane takes from the largest lot waiting, as itself (or as gravel where the belt has no such material)
        local lot, id, most = biggestLot()
        local give = if id ~= nil then math.min(most / (#LANES - k + 1), 0.5) else 0
        local ok, taken, _, waiting, poured = pcall(crusher_rocks.belt, slot, k - 1, fx, fy, fz, tx, ty, tz, ux, uy, uz, LANE_HALF, speed, dt, 1,
            if give > 0 then id else -1, give, LAND_S0, LAND_S1, (fx + tx) / 2, (fy + ty) / 2, (fz + tz) / 2)
        if not ok then
            warnOnce("belt" .. k, "Conveyor: the crusher_rocks belt " .. tostring(k - 1) .. " refused: " .. tostring(taken))
            if k == 1 then hasBelt = false end
            return
        end
        if give > 0 and (taken or 0) > 0 then
            held = math.max(0, held - taken)
            takenM3 += taken
            if lot ~= nil then takeLot(lot, taken) end
        end
        waitingAll += waiting or 0
        pouredM3 += poured or 0
    end
    lastWaiting = waitingAll
    full = waitingAll > 120 and held >= tune.buffer * 0.9
end

-- Without the code mod: heap the millings on the ground under the tip, a little at a time.
local function heap(dt: number)
    dropWait -= dt
    if dropWait > 0 or held < 0.05 then return end
    dropWait = 0.25
    local id = lastMilledId
    if id == nil then return end
    local x, _, z = conveyorPoint(CONV_L + 0.2, 0)
    local r = 0.7
    local ask = math.min(0.25, held / (math.pi * r * r))
    local ok, v = pcall(terrain.fill, x, z, r, ask, id)
    local m3 = if ok and v ~= nil and v > 0 then v else ask * math.pi * r * r * 0.5
    held = math.max(0, held - m3)
    pouredM3 += m3
    if held <= 0 then lots = {} end
end

function step(dt)
    local transport = machine.lever("transport_mode") >= 0.5
    if transport and machine.occupied() and machine.joint("drum_lift") < 0.29 then
        drumRam:ask(1, 1)      -- transport carries the drum right up
    end
    adjustBelt(dt)
    -- the dashboard's two script-turned dials: belt speed (degrees = m/s, 0 while the engine is off) and the warning
    local beltShown = if machine.running() then beltSpeed() else 0
    beltDialRam:ask(math.clamp((beltShown - machine.joint("belt_dial")) * 0.5, -1, 1), 1)
    local warnOn = tooFast > 0 or (held >= tune.buffer and machine.lever("mill") >= 0.5)
    warnDialRam:ask(math.clamp(((if warnOn then 10 else 0) - machine.joint("warn_dial")) * 0.25, -1, 1), 1)
    local millShown = machine.running() and machine.lever("mill") >= 0.5
    millDialRam:ask(math.clamp(((if millShown then 10 else -10) - machine.joint("mill_switch")) * 0.25, -1, 1), 1)
    local on = machine.lever("mill") >= 0.5
    local lockLever = machine.lever("grade_lock") >= 0.5
    local lift = machine.joint("drum_lift")
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if hasTerrain then calibrate() end

    if lockLever and not lockOn then
        local _, y, _ = toWorld(0, drumY(), DRUM_Z)
        lockOn, lockY = true, y
        machine.toast(string.format("Grade lock on: milling to %.2f m", lockY))
        log(string.format("grade lock at %.3f", lockY))
    elseif not lockLever and lockOn then
        lockOn = false
        machine.toast("Grade lock off: milling follows the drum")
    end

    if on and not wasOn then
        if not hasTerrain then
            warnOnce("noloader", "Milling needs the mod loader's extended Luau")
        elseif not host then
            warnOnce("guest", "Milling works only on the host's game")
        else
            machine.toast(string.format("Milling on: drum %.2f m below the tracks", math.max(0, -lift)))
            if not hasBelt then warnOnce("nobelt", "No crusher_rocks code mod: the millings are heaped under the conveyor") end
        end
    end
    wasOn = on

    local milling = on and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < 0.05
    if milling ~= wasMilling then
        log(string.format("milling %s: %d cells, %.1f m3 milled, %.1f m3 out", if milling then "on" else "off", cells, milledM3, pouredM3))
    end
    wasMilling = milling

    if hasTerrain and host then
        if milling and held < tune.buffer then sample() end
        if qHead <= qTail then mill() end
        if hasBelt then
            openSlot(dt)
            -- the turning, lowered drum takes up loose material too, standing or driving
            if slot ~= nil and on and not transport and machine.running() and lift < 0.05 then pickLoose() end
            if slot ~= nil then belt(dt) end
        end
        if not hasBelt then heap(dt) end
    end

    showWait -= dt
    tooFast = math.max(0, tooFast - dt)
    -- the status slip only while someone is in the seat (it lapses on its own half a second after they get out)
    if showWait <= 0 and loader ~= nil and loader.show ~= nil and machine.occupied() then
        showWait = 0.25
        local state
        if transport then
            state = "TRANSPORT (Y for work)"
        elseif tooFast > 0 and on then
            state = "SLOW DOWN: the conveyor can't keep up"
        elseif not on then
            state = "Milling off (N)"
        elseif not hasTerrain then
            state = "Milling needs the mod loader"
        elseif held >= tune.buffer then
            state = if full then "CONVEYOR FULL: clear the pile" else "Conveyor catching up..."
        elseif lift >= 0.05 then
            state = "Lower the drum to mill"
        elseif milling then
            state = "MILLING"
        else
            state = "Milling on: drive forward"
        end
        local depth = if lockOn then string.format("grade locked at %.2f m", lockY)
            else string.format("drum %.2f m %s the tracks (G locks)", math.abs(lift), if lift <= 0 then "below" else "above")
        local out = if hasBelt then (if slot ~= nil then string.format("belt %.1f m/s, Home/End", beltSpeed()) else "belt starting") else "heap"
        pcall(loader.show, "bigdig_planer", string.format("%s | %s | conveyor %+.0f deg, %.0f deg up (%s) | %.1f m3 milled, %.1f m3 out",
            state, depth, machine.joint("conv_swing"), CONV_P0 + machine.joint("conv_raise"), out, milledM3, pouredM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if milling or held > 0.05 then
            log(string.format("milling: speed %.2f m/s, %d cells (%d concrete), %.2f m3 milled, held %.2f, out %.2f, queue %d, belt %s at %.1f m/s, took %.2f m3/s, waiting %d, loose %.2f m3, lots %s",
                machine.forward_speed(), cells, concreteCells, milledM3, held, pouredM3, qTail - qHead + 1, tostring(slot), beltSpeed(), takenM3 / 5, lastWaiting,
                looseM3, lotsText()))
        end
        takenM3 = 0
    end
end
'''

RENDER = r'''-- Big Dig Cold Planer: drawn motion (render script, on every game that has the machine).
--   * the drum turns while the engine runs and the drum is down;
--   * the loading conveyor swings and raises as its two hidden dials say;
--   * each pod's shoes creep round with its side's belt, and the idlers turn.
local drum = machine.part("drum")
local slew = machine.part("conv_slew")
local boom = machine.part("conv_boom")
local spin = 0
local rate = 0
for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0 }

function render(dt)
    -- the drum's clutch: in while milling is switched on and the engine runs, wherever the drum stands; it spins up and coasts down
    local want = if machine.running() and machine.joint("mill_switch") > 5 then 600 else 0
    rate += math.clamp(want - rate, -200 * dt, 300 * dt)
    if rate > 0 then
        spin = (spin + dt * rate) % 360
        drum:turn(-spin)
    end
    slew:turn(machine.joint("conv_swing"))
    boom:turn(-machine.joint("conv_raise"))

    local l, r = machine.track_speed()
    travel[1] += l * dt
    travel[2] += r * dt
    local share = { (travel[1] % PITCH) / PITCH, (travel[2] % PITCH) / PITCH }
    for _, s in SHOES do
        s.part:turn(share[s.side] * s.turn)
    end
    for _, s in IDLERS do
        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end
end
'''


CAB = r'''-- Big Dig Cold Planer: the dashboard (cab script, only on the game whose eye is in this cab).
--   Four dials, left to right: travel speed (0 to 90 m/min), depth of cut (0 to 35 cm), conveyor belt speed (0 to
--   10 m/s), engine revs (0 to 2200 rpm); each needle sweeps from lower left (nothing) round to lower right (full).
--   Four indicators under them, lit or dark: milling (green), grade lock (blue), transport mode (amber), conveyor full
--   or running ahead of it (red).
local SWEEP = 120
local NEEDLES = { machine.part("dash_needle_1"), machine.part("dash_needle_2"), machine.part("dash_needle_3"), machine.part("dash_needle_4") }
local LIGHTS = { machine.part("dash_ind_1"), machine.part("dash_ind_2"), machine.part("dash_ind_3"), machine.part("dash_ind_4") }
local shown = { 0, 0, 0, 0 }

local function frac(x: number, full: number): number
    return math.clamp(x / full, 0, 1)
end

function cab(dt, fresh)
    local values = {
        frac(math.abs(machine.forward_speed()) * 60, 90),
        frac(-machine.joint("drum_lift"), 0.35),
        frac(machine.joint("belt_dial"), 10),
        frac(machine.rpm(), 2200),
    }
    for i, p in NEEDLES do
        if fresh then
            shown[i] = values[i]
        else
            shown[i] += (values[i] - shown[i]) * math.min(1, dt * 6)
        end
        p:turn(SWEEP - 2 * SWEEP * shown[i])
    end
    local hands = machine.hands()
    local function lever(name: string): boolean
        if hands == nil then return false end
        local ok, v = pcall(hands.lever, hands, name)
        return ok and v >= 0.5
    end
    local lit = {
        machine.running() and machine.joint("mill_switch") > 5,
        lever("grade_lock"),
        lever("transport_mode"),
        machine.joint("warn_dial") > 5,
    }
    for i, p in LIGHTS do
        p:turn(if lit[i] then 180 else 0)
    end
end
'''


def render_luau(info):
    head = ["local PITCH = %.6f" % info["pitch"], "local IDLER_R = %.4f" % RP, "local SHOES = {"]
    head += ['    { name = "%s", side = %d, turn = %.4f },' % s for s in info["track_shoes"]]
    head += ["}", "local IDLERS = {"]
    head += ['    { name = "%s", side = %d },' % s for s in info["idlers"]]
    head += ["}", ""]
    lines = RENDER.split("\n")
    at = next(i for i, l in enumerate(lines) if not l.startswith("--"))
    return "\n".join(lines[:at] + head + lines[at:])


# ---------------------------------------------------------------------------------------------------------------
def main():
    os.makedirs(OUT, exist_ok=True)
    roots, info = build_model()
    glb = os.path.join(OUT, MESH + ".glb")
    tris, nparts = write_glb(glb, roots)
    print("model: %d triangles, %d parts" % (tris, nparts))
    files = {
        ITEM + ".toml": item_toml(info),
        MESH + "_rig.toml": rig_toml(info),
        "mod.toml": MOD_TOML,
        "bigdig_planer_step.luau": STEP_HEAD + "\n" + STEP,
        "bigdig_planer_render.luau": render_luau(info),
        "bigdig_planer_cab.luau": CAB,
    }
    for name, text in files.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    sounds = ["engine_dozer_%d.wav" % i for i in range(1, 5)] + ["dozer_start.wav", "relief_valve_hiss.wav", "horn_2.wav"]
    sounds += ["track_hit_%d.wav" % i for i in range(1, 25)] + ["track_bed_%d.wav" % i for i in range(1, 5)]
    for s in sounds:
        shutil.copyfile(os.path.join(DOZER, s), os.path.join(OUT, s))

    r = subprocess.run([sys.executable, "-I", os.path.join(ZIP, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip())
    if r.returncode:
        sys.exit(1)
    os.remove(glb)
    r = subprocess.run(["uv", "run", os.path.join(ZIP, "tools", "mod_walk.py"), OUT, "--skip", "^(shoe_|ps_|pi_|conv_|drum|dash)"],
                       capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1500:])
    if r.returncode:
        sys.exit(1)
    r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), OUT], capture_output=True, text=True)
    print("dt_check:", (r.stdout + r.stderr).strip())


if __name__ == "__main__":
    main()
