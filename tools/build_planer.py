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
from build_track_crusher import belt_loop, loop_length, loop_at                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "mods", "bigdig_planer")
ZIP = os.path.join(ROOT, "reference", "dirt_town_mods_zip_new")
DOZER = os.path.join(ZIP, "examples", "crawler_dozer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")

MOD_ID = "bigdig_planer"
ITEM = "bigdig_cold_planer"
VERSION = 45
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
R_BELT = 0.16              # v14: the kit belt's pulleys, centre to the belt's mid-line
DEFLECT_FRONT, DEFLECT_FOOT = 0.45, -0.60   # v16: the head's deflector plate along the belt, and its foot under the head (v43: back after v40-42)
BELT_UP = 0.12             # the pulleys' centres over the conveyor's line
TAIL_S = 0.45              # the tail pulley along the conveyor from the pivot
# v14: the drum's chisel teeth (the kit's cutting body): rows facing forward up the drum's front, each box's +z end
# a chisel (bevel), so the game itself cuts the ground the drum is driven into and the intake loads it on the belt
TOOTH_ROWS = (0.06, 0.20, 0.34)          # each row's middle over the drum's bottom (v19: three rows of narrow teeth)
TOOTH_N = 15                              # v19: a tooth a 0.25 m ground cell across the cutting width
TOOTH_HALF = (0.030, 0.020, 0.110)        # v20: thin blades, 4 cm thick and 22 cm long, so they slice rather than wedge
TOOTH_RAKE = 45.0                         # v23: each forward tooth points this far down (v20-22: 12)
TOOTH_MARGIN = 0.125                      # each tooth also cuts this far either side while it yields: a whole cell
DOWN_HALF_Z = 0.30                        # v19: the downward knives' half length along the drum's bottom
DOWN_LEAD = 0.01                          # how far their edges lead the rest of the drum down
TOOTH_SHARP, TOOTH_BEVEL = 0.005, 0.16      # v20: the game's sharpest edge, a long slim bevel (about 7 degrees)
DECK = FRAME_T + 0.10      # the operator's platform
# v22: four wheels in place of the crawlers, two to an axle at the crawlers' old corners, each axle steered on a
# turntable under its lifting column, the front one rocking on its pin
WR = 1.10                  # the wheels' radius (v23: 2.2 m across, twice v22's)
WW = 0.35                  # half a wheel's width (0.7 m)
XW = BODY_X + WW + 0.08    # v23: the wheels' centre line, outboard of the body
TYRE_FREQ = 2.5            # v25: the game's wheel loader's (v23-24's stiff 5 Hz shook the light axle bodies)
TYRE_SAG = 9.81 / (2 * math.pi * TYRE_FREQ) ** 2   # how far a tyre gives under its share
HUB_Y = G + WR - TYRE_SAG  # the hubs
PIV_Y = FRAME_B - 0.30     # the turntables' pivots under the frame, and the front axle's rocking pin
STEER_F, STEER_R = 25, 15  # the front and rear axles' lock, degrees (the rear counter-steers)
# v22: the hammering tooth bars: the forward teeth on two light bars, each on a short slide down and forward under
# the drum unit, driven back and forth against each other by the step script while milling (as the SR250's banks)
BANK_MASS = 300
BANK_AXIS = (0.0, -0.8, 0.6)    # v23: more down than forward
BANK_STROKE = 0.036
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
def rblock(part, mat, col, lo, hi, r, arc_n=5):
    """v45: a block from lo to hi with its top edges and its four upright corners rounded at radius r (a box
    grown round by a ball, its bottom left flat): slices along z, each a rounded section, capped at both ends."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    r = min(r, (x1 - x0) / 2 - 1e-4, (y1 - y0) - 1e-4, (z1 - z0) / 2 - 1e-4)
    xl, xr, yt = x0 + r, x1 - r, y1 - r
    ctr = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    def section(rho, z):
        pts = [(xr + rho, y0, z)]
        for k in range(arc_n + 1):
            a = (math.pi / 2) * k / arc_n
            pts.append((xr + rho * math.cos(a), yt + rho * math.sin(a), z))
        for k in range(arc_n + 1):
            a = math.pi / 2 + (math.pi / 2) * k / arc_n
            pts.append((xl + rho * math.cos(a), yt + rho * math.sin(a), z))
        pts.append((xl - rho, y0, z))
        return pts
    slices = []
    for k in range(arc_n + 1):
        t = (math.pi / 2) * k / arc_n
        slices.append(section(r * math.sin(t), z0 + r * (1 - math.cos(t))))
    for k in range(arc_n, -1, -1):
        t = (math.pi / 2) * k / arc_n
        slices.append(section(r * math.sin(t), z1 - r * (1 - math.cos(t))))
    def face(a, b, c, d):
        n = cross(sub(b, a), sub(d, a))
        if math.hypot(*n) < 1e-12:
            n = cross(sub(c, b), sub(a, b)) if math.hypot(*cross(sub(c, b), sub(a, b))) > 1e-12 else (0.0, 1.0, 0.0)
        n = norm(n)
        m = tuple((p + q + u + v) / 4 for p, q, u, v in zip(a, b, c, d))
        if dot(n, sub(m, ctr)) < 0:
            a, b, c, d, n = d, c, b, a, mul(n, -1)
        part.quad(mat, col, a, b, c, d, n)
    for A, B in zip(slices, slices[1:]):
        if A[0][2] == B[0][2]:
            continue
        m = len(A)
        for i in range(m):
            j = (i + 1) % m
            face(A[i], A[j], B[j], B[i])
    for S_ in (slices[0], slices[-1]):
        c = tuple(sum(p[k] for p in S_) / len(S_) for k in range(3))
        for i in range(len(S_)):
            j = (i + 1) % len(S_)
            if S_[i] != S_[j]:
                face(c, S_[i], S_[j], S_[j])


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

    # --- the engine house at the rear: white panels, a big cooling grille at the back, the orange pinstripe,
    #     chevron boards at the corners, two exhaust stacks
    EH_Y = G + 3.20
    rblock(frame, P, WHITE, (-BODY_X, FRAME_T, BODY_ZR), (BODY_X, EH_Y, -1.40), 0.16)          # v45: rounded
    frame.span(T, WHITE, (-BODY_X - 0.02, FRAME_T, BODY_ZR - 0.02), (BODY_X + 0.02, FRAME_T + 0.25, -1.40))   # the skirt
    rblock(frame, T, WHITE, (-BODY_X + 0.12, EH_Y - 0.01, BODY_ZR + 0.12), (BODY_X - 0.12, EH_Y + 0.06, -1.52), 0.03)   # the roof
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
    rblock(frame, P, WHITE, (-BODY_X, FRAME_T, 1.75), (BODY_X, G + 2.55, 3.30), 0.16)          # v45: rounded
    sl = norm((0.0, 1.0, 0.75))
    frame.box(P, WHITE, (0.0, G + 2.20, 3.62), (BODY_X, 0.28, 0.45), ((1, 0, 0), sl, norm((0.0, -0.75, 1.0))))
    rblock(frame, P, WHITE, (-BODY_X, FRAME_T, 3.20), (BODY_X, G + 2.05, BODY_ZF), 0.14)
    for sx in (1, -1):
        x = sx * BODY_X
        frame.span(STRIPE, WHITE, (x - 0.01, G + 2.30, 1.75), (x + 0.01, G + 2.35, 3.40))
        frame.span(STRIPE, WHITE, (x - 0.01, FRAME_T + 0.15, 1.75), (x + 0.01, FRAME_T + 0.19, BODY_ZF))
        chevrons(x, BODY_ZF - 0.50, BODY_ZF - 0.16, FRAME_T + 0.05, G + 1.85, sx)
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
    rblock(frame, T, WHITE, (-1.50, ROOF - 0.08, -1.55), (1.50, ROOF, 1.85), 0.06)
    rblock(frame, P, WHITE, (-1.45, ROOF - 0.14, -1.50), (1.45, ROOF - 0.08, 1.80), 0.05)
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
    # v22: more detail. A fire extinguisher on the platform's rear rail, a GPS mast on the canopy, amber side
    # reflectors along the body, a fan guard on the rear grille, grab handles over the ladders, the fuel filler
    frame.cyl(REDP, WHITE, (-1.22, DECK + 0.05, -1.22), (-1.22, DECK + 0.60, -1.22), 0.085, 14)
    frame.cyl(D, DARK, (-1.22, DECK + 0.60, -1.22), (-1.22, DECK + 0.68, -1.22), 0.03, 8)
    frame.cyl(D, DARK, (-1.22, DECK + 0.66, -1.22), (-1.12, DECK + 0.64, -1.18), 0.015, 6)
    frame.span(S, STEEL, (-1.32, DECK + 0.25, -1.28), (-1.30, DECK + 0.45, -1.16))
    frame.cyl(S, STEEL, (-1.10, ROOF, 0.60), (-1.10, ROOF + 0.55, 0.60), 0.02, 8)
    frame.cyl("paint:dial_face", WHITE, (-1.10, ROOF + 0.55, 0.60), (-1.10, ROOF + 0.62, 0.60), 0.09, 16)
    for sx in (1, -1):
        x = sx * (BODY_X + 0.006)
        for z in (-3.80, -2.60, -1.60, 2.00, 3.00, 3.90):
            frame.span("paint:reflector", WHITE, (x - 0.006, FRAME_T + 0.05, z - 0.05), (x + 0.006, FRAME_T + 0.12, z + 0.05))
        xg = sx * (BODY_X + 0.06)
        frame.cyl(S, CHROME, (xg, DECK + 0.10, 1.18), (xg, DECK + 0.95, 1.18), 0.018, 8)
        frame.cyl(S, CHROME, (xg, DECK + 0.10, 1.72), (xg, DECK + 0.95, 1.72), 0.018, 8)
    nfan = 20
    for k in range(nfan):
        a0, a1 = 2 * math.pi * k / nfan, 2 * math.pi * (k + 1) / nfan
        yc = (FRAME_T + 0.45 + G + 2.95) / 2
        frame.cyl(S, CHROME, (0.55 * math.cos(a0), yc + 0.55 * math.sin(a0), BODY_ZR - 0.09),
                  (0.55 * math.cos(a1), yc + 0.55 * math.sin(a1), BODY_ZR - 0.09), 0.02, 6)
    for k in range(4):
        a = math.radians(45 + 90 * k)
        yc = (FRAME_T + 0.45 + G + 2.95) / 2
        frame.cyl(S, CHROME, (0.0, yc, BODY_ZR - 0.09), (0.55 * math.cos(a), yc + 0.55 * math.sin(a), BODY_ZR - 0.09), 0.012, 6)
    frame.cyl(D, DARK, (0.80, G + 2.55, 3.60), (0.80, G + 2.62, 3.60), 0.10, 12)          # the fuel filler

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

    # --- v22: the wheels. Each axle hangs from the hull's lifting column on a turntable: the hull draws the column (a
    #     grey sleeve, a collar, the boot, the height sensor's rod, two hoses); the axle's own part, drawn where its
    #     body stands, the slewing ring, the yoke across, a leg and stub axle out to each wheel, the wheel motors, the
    #     fenders and mud flaps and the steering rams. The wheels are the rig's road wheels, spun by the game.
    #     v23: the wheels twice the size, outboard of the body; the turntables under the frame
    def bez3(t, p0, p1, p2):
        return tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2))
    trucks, wheels, wheel_parts = [], [], []
    XL = XW - WW - 0.10                       # the legs' inner face
    for zc, fr in ((ZF, "f"), (ZR, "r")):
        frame.cyl(T, WHITE, (0.0, FRAME_B + 0.05, zc), (0.0, PIV_Y + 0.20, zc), 0.30, 22)
        frame.cyl(T, WHITE, (0.0, PIV_Y + 0.27, zc), (0.0, PIV_Y + 0.20, zc), 0.33, 22)
        frame.cyl(R, RUBBER, (0.0, PIV_Y + 0.08, zc), (0.0, PIV_Y + 0.20, zc), 0.25, 18)            # the boot
        frame.cyl(S, STEEL, (0.40, FRAME_B - 0.02, zc + 0.14), (0.40, PIV_Y + 0.10, zc + 0.14), 0.022, 6)
        for hx in (0.20, -0.20):                                                                    # hoses
            h0, h1, h2 = (hx * 2.4, FRAME_B, zc - 0.55), (hx * 2.0, PIV_Y - 0.05, zc - 0.45), (hx, PIV_Y + 0.14, zc - 0.30)
            for j in range(10):
                frame.cyl(D, DARK, bez3(j / 10, h0, h1, h2), bez3((j + 1) / 10, h0, h1, h2), 0.025, 8)
        if fr == "r":                 # v34: the rear leg's chrome tube, on the leg body, out of the boot as it lowers
            leg = Part("leg_r", (0.0, PIV_Y, zc))
            leg.cyl(S, CHROME, (0.0, PIV_Y + 0.06, zc), (0.0, PIV_Y + 0.50, zc), 0.20, 20)
            trucks.append(leg)
        tk = Part("truck_" + fr, (0.0, PIV_Y, zc))
        trucks.append(tk)
        tk.cyl(D, DARK, (0.0, PIV_Y + 0.08, zc), (0.0, PIV_Y, zc), 0.42, 26)                        # the slewing ring
        tk.cyl(S, STEEL, (0.0, PIV_Y + 0.015, zc), (0.0, PIV_Y - 0.015, zc), 0.46, 26)
        tk.span(T, WHITE, (-XL, PIV_Y - 0.26, zc - 0.24), (XL, PIV_Y, zc + 0.24))                  # the yoke
        tk.span(REDP, WHITE, (-XL + 0.15, PIV_Y - 0.19, zc + 0.241), (XL - 0.15, PIV_Y - 0.07, zc + 0.246))
        tk.span(REDP, WHITE, (-XL + 0.15, PIV_Y - 0.19, zc - 0.246), (XL - 0.15, PIV_Y - 0.07, zc - 0.241))
        for sx in (1, -1):
            x = sx * XW
            xi = sx * (XW - WW)                                                                     # the wheel's inner face
            tk.span(T, WHITE, (sx * (XL - 0.18), PIV_Y - 0.26, zc - 0.22), (sx * XL, HUB_Y + 0.22, zc + 0.22))   # the leg
            tk.cyl(D, DARK, (sx * XL, HUB_Y, zc), (xi - sx * 0.01, HUB_Y, zc), 0.30, 20)          # the wheel motor
            tk.cyl(S, STEEL, (sx * (XL - 0.03), HUB_Y, zc), (sx * (XL + 0.03), HUB_Y, zc), 0.34, 20)
            for j in range(10):                                                                     # its bolts
                a = math.radians(36 * j + 18)
                tk.cyl(S, CHROME, (sx * (XL + 0.03), HUB_Y + 0.31 * math.sin(a), zc + 0.31 * math.cos(a)),
                       (sx * (XL + 0.055), HUB_Y + 0.31 * math.sin(a), zc + 0.31 * math.cos(a)), 0.016, 6)
            # the fender: an arc of plates over the wheel's top, a red and white band along each edge
            rf = WR + 0.10
            n_arc = 12
            for j in range(n_arc):
                a0 = math.radians(30 + 120 * j / n_arc)
                a1 = math.radians(30 + 120 * (j + 1) / n_arc)
                am = (a0 + a1) / 2
                rdir = (0.0, math.sin(am), math.cos(am))
                tdir = (0.0, -math.cos(am), math.sin(am))      # right-handed with x and rdir
                half = rf * math.sin((a1 - a0) / 2) + 0.004
                c = (x, HUB_Y + rf * math.sin(am), zc + rf * math.cos(am))
                tk.box(P, WHITE, c, (WW + 0.06, 0.014, half), ((1, 0, 0), rdir, tdir))
                for ex in (1, -1):
                    tk.box(REDP if j % 2 == 0 else P, WHITE, add(c, (ex * (WW + 0.06), -0.05 * rdir[1], -0.05 * rdir[2])),
                           (0.008, 0.06, half), ((1, 0, 0), rdir, tdir))
            tk.span(T, WHITE, (sx * (XL - 0.10), HUB_Y + 0.22, zc - 0.08), (xi, HUB_Y + rf - 0.02, zc + 0.08))   # its stay
            # the steering ram, lying along the yoke's front from the middle out toward the leg
            tk.cyl(T, WHITE, (sx * 0.15, PIV_Y - 0.13, zc + 0.33), (sx * 0.65, PIV_Y - 0.13, zc + 0.33), 0.065, 12)
            tk.cyl(S, CHROME, (sx * 0.65, PIV_Y - 0.13, zc + 0.33), (sx * (XL - 0.25), PIV_Y - 0.13, zc + 0.33), 0.035, 10)
            tk.span(T, WHITE, (sx * (XL - 0.30), PIV_Y - 0.20, zc + 0.24), (sx * (XL - 0.20), PIV_Y - 0.06, zc + 0.40))
        # the wheels, right (-x) before left as the game numbers its hubs: each a part at its hub
        for sx in (-1, 1):
            x = sx * XW
            w = Part("wheel_%d" % len(wheels), (x, HUB_Y, zc))
            wheels.append(w.name)
            wheel_parts.append(w)
            w.cyl(R, RUBBER, (x - WW, HUB_Y, zc), (x + WW, HUB_Y, zc), WR - 0.05, 48)             # the tyre's body
            nl = 40
            for i in range(nl):                                                                     # the tread: chevron lugs
                for side in (-1, 1):
                    a = 2 * math.pi * (i + (0.25 if side > 0 else -0.25)) / nl
                    rdir = (0.0, math.sin(a), math.cos(a))
                    tdir = (0.0, math.cos(a), -math.sin(a))
                    xa = norm(add((1.0, 0.0, 0.0), mul(tdir, 0.45 * side)))
                    za = norm(cross(xa, rdir))
                    c = (x + side * WW * 0.5, HUB_Y + (WR - 0.025) * math.sin(a), zc + (WR - 0.025) * math.cos(a))
                    w.box(R, RUBBER, c, (WW * 0.46, 0.025, 0.06), (xa, rdir, za))
            for f in (1, -1):                                                                       # the sidewalls and rims
                fx = x + f * WW
                w.cyl(D, DARK, (fx - f * 0.01, HUB_Y, zc), (fx + f * 0.004, HUB_Y, zc), WR - 0.08, 48)
                w.cyl("paint:rim", WHITE, (fx - f * 0.03, HUB_Y, zc), (fx + f * 0.008, HUB_Y, zc), 0.66, 36)
                w.cyl(S, STEEL, (fx + f * 0.008, HUB_Y, zc), (fx + f * 0.014, HUB_Y, zc), 0.66, 36)
                w.cyl("paint:rim", WHITE, (fx + f * 0.014, HUB_Y, zc), (fx + f * 0.02, HUB_Y, zc), 0.56, 36)
            fo = x + sx * WW                                                                        # the outer face
            w.cyl(D, DARK, (fo, HUB_Y, zc), (fo + sx * 0.08, HUB_Y, zc), 0.26, 22)                 # the hub
            w.cyl(S, CHROME, (fo + sx * 0.08, HUB_Y, zc), (fo + sx * 0.10, HUB_Y, zc), 0.16, 18)
            for j in range(12):                                                                     # wheel nuts
                a = math.radians(30 * j)
                p0 = (fo + sx * 0.02, HUB_Y + 0.38 * math.sin(a), zc + 0.38 * math.cos(a))
                w.cyl(S, CHROME, p0, add(p0, (sx * 0.04, 0.0, 0.0)), 0.026, 6)
            for j in range(8):                                                                      # the rim's holes
                a = math.radians(45 * j + 22.5)
                p0 = (fo + sx * 0.021, HUB_Y + 0.50 * math.sin(a), zc + 0.50 * math.cos(a))
                w.cyl(D, DARK, p0, add(p0, (sx * 0.002, 0.0, 0.0)), 0.06, 12)

    # --- the discharge conveyor, drawn only (no body: it would ride up on a truck's bed): a slew part about the
    #     pivot's upright, and the conveyor under it about the pivot's cross axis, as modelled CONV_P0 over level
    # v14: the conveyor is two real bodies (slew, boom) on two hinges, so the kit belt on the boom pours where it points
    slew = Part("conv_slew", PIVOT)
    slew.cyl(T, WHITE, add(PIVOT, (0, 0.05, 0)), add(PIVOT, (0, 0.20, 0)), 0.36, 18)
    for sx in (1, -1):
        slew.span(T, WHITE, (sx * 0.70 - 0.05, PIVOT[1] + 0.05, PIVOT[2] - 0.25), (sx * 0.70 + 0.05, PIVOT[1] + 0.45, PIVOT[2] + 0.25))
    boom = Part("conv_boom", PIVOT)
    p0 = math.radians(CONV_P0)
    d0 = (0.0, math.sin(p0), math.cos(p0))
    u0 = (0.0, math.cos(p0), -math.sin(p0))
    ax = ((1, 0, 0), u0, d0)
    at = lambda s, up=0.0, x=0.0: add(add(add(PIVOT, mul(d0, s)), mul(u0, up)), (x, 0.0, 0.0))
    mid = CONV_L / 2 + 0.10
    CH = BELT_HALF + 0.08
    # v16: an open trough, so the load shows on the belt: a skirt each side over the belt's edges, a pan under the
    # return run, and the side posts
    for sx in (1, -1):
        boom.box(P, WHITE, at(mid - 0.05, 0.31, sx * (BELT_HALF + 0.05)), (0.025, 0.21, CONV_L / 2 + 0.05), ax)   # skirt
        boom.box(STRIPE, WHITE, at(mid, 0.40, sx * (BELT_HALF + 0.077)), (0.003, 0.03, CONV_L / 2 - 0.30), ax)
    boom.box(T, WHITE, at(mid - 0.05, -0.08, 0.0), (CH + 0.02, 0.025, CONV_L / 2 + 0.05), ax)                 # pan
    # v22: "BIG DIG" along each skirt's outer face, in block letters, reading front to back on the left and back to
    # front on the right, as each reads from beside the machine
    FONT = {
        "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
        "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
        "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
        "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
        " ": ("00000",) * 7,
    }
    px = 0.034
    text = "BIG DIG"
    s_len = len(text) * 6 * px
    for sx in (1, -1):
        xo = sx * (BELT_HALF + 0.05 + 0.025 + 0.004)
        for ci, ch in enumerate(text):
            for row, bits in enumerate(FONT[ch]):
                up = 0.36 - (row + 0.5) * px
                c0 = None
                for col in range(6):
                    on = col < 5 and bits[col] == "1"
                    if on and c0 is None:
                        c0 = col
                    if not on and c0 is not None:
                        a0 = ci * 6 + c0                # run of lit pixels, in pixels from the text's start
                        a1 = ci * 6 + col
                        # the left side reads toward the root (down the conveyor), the right toward the head
                        s0 = 2.0 + (s_len - a1 * px if sx > 0 else a0 * px)
                        s1 = 2.0 + (s_len - a0 * px if sx > 0 else a1 * px)
                        boom.box(D, DARK, at((s0 + s1) / 2, up, xo), (0.005, px / 2, (s1 - s0) / 2), ax)
                        c0 = None
    for k in range(int(CONV_L / 1.2)):                                                          # the side posts
        s = 0.7 + k * 1.2
        for sx in (1, -1):
            boom.box(T, WHITE, at(s, 0.21, sx * (BELT_HALF + 0.09)), (0.03, 0.31, 0.03), ax)
    # v14: the kit belt's loop, pulleys and segments (inside the cover; the head pulley shows in the open head)
    tail_c, head_c = at(TAIL_S, BELT_UP), at(CONV_L, BELT_UP)
    lpts, _, _ = belt_loop((tail_c[2], tail_c[1]), (head_c[2], head_c[1]), R_BELT)
    for nm, c in (("load_tail", tail_c), ("load_head", head_c)):
        Part(nm, c, boom).cyl(S, STEEL, (BELT_HALF + 0.04, c[1], c[2]), (-BELT_HALF - 0.04, c[1], c[2]), R_BELT - 0.012, 16)
    load_len = loop_length(lpts)
    load_n = int(round(load_len / 0.10))
    for i in range(load_n):
        z, y = loop_at(lpts, load_len * i / load_n)
        Part("lbelt_%03d" % i, (0.0, y, z), boom).span(R, RUBBER, (-BELT_HALF, y - 0.01, z - 0.048), (BELT_HALF, y + 0.01, z + 0.048))
    boom.box(T, WHITE, at(0.60, 0.55, 0.0), (CH + 0.05, 0.22, 0.50), ax)                        # the foot's hopper
    boom.box(T, WHITE, at(mid, -0.30, 0.0), (0.06, 0.06, CONV_L / 2 - 0.60), ax)                 # the truss's lower chord
    for k in range(7):                                                                          # and its struts up to the frame
        s = 1.0 + k * (CONV_L - 2.0) / 6
        lean = norm(add(u0, mul(d0, 0.5 if k % 2 else -0.5)))
        boom.box(T, WHITE, add(at(s, -0.13, 0.0), mul(d0, 0.0)), (0.035, 0.19, 0.035), ((1, 0, 0), lean, norm(cross((1, 0, 0), lean))))
    # v16: the deflector hood over the head: a roof along the belt and a front plate hanging straight down ahead of
    # the head pulley, with cheeks either side, so the load drops off the head instead of being thrown (v43: back)
    hc = at(CONV_L, BELT_UP)
    boom.box(T, WHITE, at(CONV_L + 0.05, 0.64, 0.0), (CH + 0.04, 0.025, 0.50), ax)                 # roof
    fz = hc[2] + DEFLECT_FRONT * math.cos(p0)
    boom.span(T, WHITE, (-(CH + 0.04), hc[1] + DEFLECT_FOOT, fz), (CH + 0.04, hc[1] + 0.62 + DEFLECT_FRONT * math.sin(p0), fz + 0.05))
    for sx in (1, -1):
        boom.span(T, WHITE, (sx * (CH + 0.02) - 0.02, hc[1] + DEFLECT_FOOT + 0.15, hc[2] - 0.30), (sx * (CH + 0.02) + 0.02, hc[1] + 0.62, fz))
    boom.span("lamp", LAMP, sub(at(CONV_L + 0.15, 0.55, 0.0), (0.12, 0.05, 0.02)), add(at(CONV_L + 0.15, 0.55, 0.0), (0.12, 0.05, 0.02)))
    # the fold hinge part way up, as the real one folds for transport (drawn only)
    for sx in (1, -1):
        boom.cyl(S, STEEL, at(3.6, 0.15, sx * (CH + 0.09)), at(3.6, 0.15, sx * (CH + 0.18)), 0.09, 12)

    # --- the drum unit, hung on the slider: the 3.8 m housing (side plates, hood, moldboard), and the drum
    yb = G
    # v18: the side plates and edge protectors float: each side's are one part the render script slides up by the
    # drum's depth, so they ride on the ground beside the cut as the real ones do while the drum goes down
    floats = {}
    for sx in (1, -1):
        floats[sx] = Part("float_%s" % ("l" if sx > 0 else "r"), (sx * HOUSE_X, yb, DRUM_O[2]), unit)
    for sx in (1, -1):
        x = sx * HOUSE_X
        fl = floats[sx]
        fl.span(T, WHITE, (x - 0.04, yb + 0.04, DRUM_O[2] - 0.85), (x + 0.04, FRAME_B - 0.04, DRUM_O[2] + 0.85))
        fl.span(S, STEEL, (x - 0.06, yb, DRUM_O[2] - 0.90), (x + 0.06, yb + 0.10, DRUM_O[2] + 0.90))   # side plate skids
        fl.span(REDP, WHITE, (x + sx * 0.04, yb + 0.25, DRUM_O[2] + 0.20), (x + sx * 0.05, yb + 0.55, DRUM_O[2] + 0.70))
        unit.cyl(T, WHITE, (x, DRUM_O[1], DRUM_O[2]), (x + sx * 0.10, DRUM_O[1], DRUM_O[2]), 0.32, 20)  # drum bearing
    for k in range(5):                                                                            # the hood's curve
        a0 = math.radians(50 + k * 30)          # v26: from 50 degrees over the drum's front, so the front stands open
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
        fl = floats[sx]
        fl.span(T, WHITE, (x - 0.03, yb + 0.03, z0), (x + 0.03, FRAME_B - 0.10, z1))
        fl.cyl(D, DARK, (x + sx * 0.03, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), (x + sx * 0.036, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), 0.24, 22)
        fl.cyl(S, STEEL, (x + sx * 0.03, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), (x + sx * 0.045, DRUM_O[1] + 0.10, DRUM_O[2] + 0.15), 0.07, 10)
        for i in range(8):
            za, zb = z0 + (z1 - z0) * i / 8, z0 + (z1 - z0) * (i + 1) / 8
            fl.span(REDP if i % 2 == 0 else P, WHITE, (x + sx * 0.03 - 0.004, yb + 0.06, za), (x + sx * 0.03 + 0.004, yb + 0.22, zb))
        for z in (z0 + 0.30, z1 - 0.30):
            unit.cyl(T, WHITE, (x + sx * 0.08, FRAME_B - 0.12, z), (x + sx * 0.08, yb + 0.75, z), 0.055, 10)
            unit.cyl(S, CHROME, (x + sx * 0.08, yb + 0.75, z), (x + sx * 0.08, yb + 0.30, z), 0.03, 8)
        fl.span(S, STEEL, (x + sx * 0.04, yb + 0.70, z0 - 0.50), (x + sx * 0.08, yb + 0.76, z0 + 0.10))   # the sensor's arm
        fl.span("paint:sensor", WHITE, (x + sx * 0.02, yb + 0.48, z0 - 0.62), (x + sx * 0.12, yb + 0.70, z0 - 0.42))
        fl.span(D, DARK, (x + sx * 0.03, yb + 0.44, z0 - 0.58), (x + sx * 0.11, yb + 0.48, z0 - 0.46))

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
                mdir = (0.0, math.cos(a), -math.sin(a))           # the way the pick moves (up-cut: forward at the bottom)
                # v23: each pick leans 40 degrees into its travel, as real picks do, its tip leading
                pdir = norm(add(mul(rdir, math.cos(math.radians(40))), mul(mdir, math.sin(math.radians(40)))))
                tdir = (0.0, -pdir[2], pdir[1])
                base = add((x, DRUM_O[1], DRUM_O[2]), mul(rdir, DRUM_R - 0.13))
                drum.box(S, STEEL, add(base, mul(pdir, 0.04)), (0.024, 0.045, 0.032), ((1, 0, 0), pdir, tdir))
                drum.box("paint:pick", WHITE, add(base, mul(pdir, 0.10)), (0.011, 0.025, 0.011), ((1, 0, 0), pdir, tdir))
    # --- v44: a detail pass toward a real machine's finish (as the SR250 has): most of it on parts of its own,
    #     detail_body on the frame, so the walk surface (decks, roofs) stays as it was
    det = Part("detail_body", (0.0, 0.0, 0.0), frame)
    GLASS = (0.55, 0.66, 0.72)
    AMBER = (1.0, 0.55, 0.05)
    def ring(part, mat, col, c, a1, a2, r, t, seg=12):
        """A ring of radius r about c in the plane of the unit vectors a1 and a2, its bar t thick."""
        for k in range(seg):
            q0, q1 = 2 * math.pi * k / seg, 2 * math.pi * (k + 1) / seg
            part.cyl(mat, col, add(c, add(mul(a1, r * math.cos(q0)), mul(a2, r * math.sin(q0)))),
                     add(c, add(mul(a1, r * math.cos(q1)), mul(a2, r * math.sin(q1)))), t, 6, caps=False)

    # the engine house's sides: a seam over the doors, two hinges on each door, locks under the handles, a slatted
    # air inlet on the front door, service decals, tie-down eyes along the skirt
    for sx in (1, -1):
        x = sx * (BODY_X + 0.006)
        det.span(D, DARK, (x - 0.006, EH_Y - 0.625, -3.95), (x + 0.006, EH_Y - 0.615, -1.60))
        for z in (-3.95, -3.05, -2.15):
            for y in (FRAME_T + 0.45, EH_Y - 0.85):
                det.cyl(S, STEEL, (x + sx * 0.012, y, z + 0.05), (x + sx * 0.012, y + 0.10, z + 0.05), 0.016, 8)
        for z in (-3.20, -2.30):
            det.cyl(S, CHROME, (x, FRAME_T + 0.92, z), (x + sx * 0.02, FRAME_T + 0.92, z), 0.016, 8)
        det.span(D, DARK, (x - 0.004, FRAME_T + 0.55, -2.07), (x + 0.010 * sx if sx > 0 else x + 0.004, EH_Y - 0.72, -1.68))
        for i in range(10):
            y = FRAME_T + 0.58 + i * (EH_Y - 0.78 - FRAME_T - 0.58) / 9
            det.span(S, STEEL, (x - 0.016, y, -2.04), (x + 0.016, y + 0.018, -1.71))
        for (z, y) in ((-3.60, EH_Y - 0.40), (-2.75, EH_Y - 0.40), (-1.85, FRAME_T + 0.38)):
            det.span(STRIPE, WHITE, (x - 0.003, y, z - 0.10), (x + 0.003, y + 0.08, z + 0.10))
            det.span(D, DARK, (x - 0.004, y + 0.015, z - 0.08), (x + 0.004, y + 0.025, z + 0.08))
        for z in (-3.90, -2.00):
            ring(det, S, STEEL, (sx * (BODY_X + 0.05), FRAME_T + 0.10, z), (0, 1, 0), (0, 0, 1), 0.05, 0.012, 10)
    # the engine roof: fold-down rails round it, a lifting eye at each corner, the silencer under the stacks with its
    # heat shield, rain caps, pre-cleaner bowls on the air cleaners, the coolant tank, a grating forward of them
    ry = EH_Y + 0.06
    for sx in (1, -1):
        x = sx * (BODY_X - 0.08)
        for z in (-4.05, -3.10, -2.15, -1.52):
            det.cyl(S, STEEL, (x, ry, z), (x, ry + 0.62, z), 0.02, 8)
        for h in (0.32, 0.62):
            det.cyl(S, STEEL, (x, ry + h, -4.05), (x, ry + h, -1.52), 0.022, 8)
    for h in (0.32, 0.62):
        det.cyl(S, STEEL, (-(BODY_X - 0.08), ry + h, -4.05), (BODY_X - 0.08, ry + h, -4.05), 0.022, 8)
    for x in (-(BODY_X - 0.20), BODY_X - 0.20):
        for z in (BODY_ZR + 0.20, -1.60):
            det.span(S, STEEL, (x - 0.06, ry, z - 0.04), (x + 0.06, ry + 0.03, z + 0.04))
            ring(det, S, STEEL, (x, ry + 0.10, z), (1, 0, 0), (0, 1, 0), 0.07, 0.016, 10)
    det.cyl(S, STEEL, (0.30, ry + 0.20, -3.85), (1.10, ry + 0.20, -3.85), 0.17, 18)
    for k in range(4):
        xa = 0.36 + k * 0.19
        det.cyl(D, DARK, (xa, ry + 0.20, -3.85), (xa + 0.14, ry + 0.20, -3.85), 0.185, 18)
    for x in (0.85, 0.55):
        det.cyl(D, DARK, (x, EH_Y + 0.80, -3.85), (x, EH_Y + 0.83, -3.85), 0.115, 14)
        det.box(S, STEEL, (x, EH_Y + 0.86, -3.83), (0.11, 0.008, 0.11), ((1, 0, 0), norm((0, 0.94, 0.34)), norm((0, -0.34, 0.94))))
        for y in (EH_Y + 0.15, EH_Y + 0.55):
            ring(det, S, CHROME, (x, y, -3.85), (1, 0, 0), (0, 0, 1), 0.105, 0.008, 12)
    for x in (-0.75, 0.0):
        det.cyl(D, DARK, (x, EH_Y + 0.38, -2.60), (x, EH_Y + 0.46, -2.60), 0.09, 14)
        det.cyl("glass", GLASS, (x, EH_Y + 0.46, -2.60), (x, EH_Y + 0.62, -2.60), 0.11, 16)
        det.cyl(D, DARK, (x, EH_Y + 0.62, -2.60), (x, EH_Y + 0.66, -2.60), 0.115, 16)
        det.cyl(D, DARK, (x, EH_Y + 0.25, -3.40), (x, EH_Y + 0.25, -3.62), 0.10, 12)       # its intake elbow
    det.cyl(P, WHITE, (-1.10, ry + 0.18, -3.85), (-0.45, ry + 0.18, -3.85), 0.14, 16)
    det.cyl(D, DARK, (-0.62, ry + 0.30, -3.85), (-0.62, ry + 0.36, -3.85), 0.05, 10)
    det.cyl("glass", GLASS, (-1.02, ry + 0.10, -3.72), (-0.80, ry + 0.10, -3.72), 0.025, 8)
    for i in range(14):
        z = -2.30 + i * 0.056
        det.span(S, STEEL, (-1.25, ry, z), (1.25, ry + 0.03, z + 0.012))
    # the rear: a step bumper with treads, the number plate, indicator and reversing lamps beside the tail lamps,
    # a reversing camera, emergency stops at both rear corners
    det.span(S, STEEL, (-1.30, FRAME_B - 0.02, BODY_ZR - 0.30), (1.30, FRAME_B + 0.10, BODY_ZR))
    for i in range(10):
        z = BODY_ZR - 0.28 + i * 0.028
        det.span(D, DARK, (-1.25, FRAME_B + 0.10, z), (1.25, FRAME_B + 0.115, z + 0.010))
    det.span(D, DARK, (-0.27, FRAME_T + 0.13, BODY_ZR - 0.045), (0.27, FRAME_T + 0.27, BODY_ZR - 0.025))
    det.span(P, WHITE, (-0.25, FRAME_T + 0.145, BODY_ZR - 0.05), (0.25, FRAME_T + 0.255, BODY_ZR - 0.045))
    for sx in (1, -1):
        det.span(L, AMBER, (sx * 1.12 - 0.04, FRAME_T + 0.30, BODY_ZR - 0.05), (sx * 1.12 + 0.04, FRAME_T + 0.42, BODY_ZR - 0.02))
        det.span(L, LAMP, (sx * 0.78 - 0.04, FRAME_T + 0.30, BODY_ZR - 0.05), (sx * 0.78 + 0.04, FRAME_T + 0.42, BODY_ZR - 0.02))
        det.span(STRIPE, WHITE, (sx * 1.25 - 0.06, FRAME_T + 0.50, BODY_ZR - 0.10), (sx * 1.25 + 0.06, FRAME_T + 0.62, BODY_ZR))
        det.cyl(REDP, WHITE, (sx * 1.25, FRAME_T + 0.56, BODY_ZR - 0.10), (sx * 1.25, FRAME_T + 0.56, BODY_ZR - 0.15), 0.045, 12)
    det.span(D, DARK, (-0.08, EH_Y - 0.12, BODY_ZR - 0.10), (0.08, EH_Y + 0.02, BODY_ZR))
    det.cyl("glass", GLASS, (0.0, EH_Y - 0.05, BODY_ZR - 0.10), (0.0, EH_Y - 0.06, BODY_ZR - 0.12), 0.035, 10)
    # the platform: tread plate, seat backs, armrests with their joysticks, a windscreen with its frame and wiper, a sun
    # visor, a second beacon, side work lamps on the canopy, grab handles on its front posts
    for i in range(16):
        z = -1.30 + i * 0.15
        for j in range(9):
            x = -1.20 + j * 0.30 + (0.15 if i % 2 else 0.0)
            if abs(x) > 1.30:
                continue
            if i % 2:
                det.span(S, STEEL, (x - 0.05, DECK, z - 0.012), (x + 0.05, DECK + 0.006, z + 0.012))
            else:
                det.span(S, STEEL, (x - 0.012, DECK, z - 0.05), (x + 0.012, DECK + 0.006, z + 0.05))
    for sx in (1, -1):
        cx = sx * 0.95
        det.span(D, DARK, (cx - 0.22, DECK + 0.85, 0.18), (cx + 0.22, DECK + 1.40, 0.26))
        det.span(R, RUBBER, (cx - 0.20, DECK + 0.90, 0.26), (cx + 0.20, DECK + 1.36, 0.31))
        det.span(R, RUBBER, (cx - 0.12, DECK + 1.42, 0.20), (cx + 0.12, DECK + 1.58, 0.30))      # head rest
        det.cyl(S, STEEL, (cx, DECK + 1.40, 0.24), (cx, DECK + 1.42, 0.24), 0.02, 8)
        for side in (1, -1):
            ax_ = cx + side * 0.30
            det.span(D, DARK, (ax_ - 0.06, DECK + 0.95, 0.28), (ax_ + 0.06, DECK + 1.03, 0.78))
            det.span(R, RUBBER, (ax_ - 0.055, DECK + 1.03, 0.30), (ax_ + 0.055, DECK + 1.06, 0.62))
            det.span(D, DARK, (ax_ - 0.04, DECK + 0.75, 0.40), (ax_ + 0.04, DECK + 0.95, 0.48))
            det.cyl(R, RUBBER, (ax_, DECK + 1.06, 0.70), (ax_, DECK + 1.20, 0.73), 0.022, 10)
            det.cyl(D, DARK, (ax_, DECK + 1.20, 0.73), (ax_, DECK + 1.28, 0.75), 0.035, 12)
            det.cyl("paint:switch_red", WHITE, (ax_, DECK + 1.28, 0.75), (ax_, DECK + 1.29, 0.75), 0.012, 8)
            for b in range(3):
                det.cyl("paint:switch", WHITE, (ax_ - 0.03 + b * 0.03, DECK + 1.06, 0.66), (ax_ - 0.03 + b * 0.03, DECK + 1.075, 0.66), 0.01, 6)
    gz = 1.665
    det.span("glass", GLASS, (-1.25, DECK + 1.22, gz), (1.25, ROOF - 0.17, gz + 0.012))
    det.span(D, DARK, (-1.27, DECK + 1.19, gz - 0.01), (1.27, DECK + 1.23, gz + 0.02))
    det.span(D, DARK, (-1.27, ROOF - 0.18, gz - 0.01), (1.27, ROOF - 0.14, gz + 0.02))
    det.span(D, DARK, (-0.02, DECK + 1.22, gz - 0.005), (0.02, ROOF - 0.17, gz + 0.02))
    for sx in (1, -1):
        wb = (sx * 0.62, DECK + 1.26, gz + 0.02)
        wd = norm((-sx * 0.35, 1.0, 0.0))
        det.box(D, DARK, add(wb, mul(wd, 0.30)), (0.008, 0.30, 0.008), (norm(cross(wd, (0, 0, 1))), wd, (0, 0, 1)))
        det.cyl(D, DARK, wb, add(wb, (0, 0, 0.03)), 0.02, 8)
        det.cyl(S, CHROME, (sx * 1.36, DECK + 0.30, 1.72), (sx * 1.36, DECK + 1.20, 1.72), 0.018, 8)
        det.span(D, DARK, (sx * 1.50 - 0.02, ROOF - 0.16, -0.10), (sx * 1.50 + 0.02, ROOF - 0.06, 0.10))
        det.span(L, LAMP, (sx * 1.525 - 0.005, ROOF - 0.15, -0.08), (sx * 1.525 + 0.005, ROOF - 0.07, 0.08))
    vis = norm((0.0, -0.30, 1.0))
    det.box(D, DARK, (0.0, ROOF - 0.10, 1.98), (1.40, 0.012, 0.14), ((1, 0, 0), norm(cross(vis, (1, 0, 0))), vis))
    det.cyl("beacon", AMBER, (-1.20, ROOF, -1.35), (-1.20, ROOF + 0.18, -1.35), 0.09, 12)
    for bx in (1.20, -1.20):
        det.cyl(D, DARK, (bx, ROOF, -1.35), (bx, ROOF + 0.03, -1.35), 0.11, 12)
    det.cyl(S, STEEL, (1.25, ROOF, 0.90), (1.25, ROOF + 0.45, 0.90), 0.008, 6)              # radio aerial
    # the front body: the water tank's level glass, the toolbox door, a hydrant coupling for filling, two front work
    # lamps, warning decals, the filler's lid
    gx = -(BODY_X + 0.03)
    det.cyl("glass", GLASS, (gx, FRAME_T + 0.25, 2.10), (gx, G + 2.40, 2.10), 0.022, 10)
    for y in (FRAME_T + 0.22, G + 2.43):
        det.span(D, DARK, (gx - 0.03, y - 0.03, 2.06), (-BODY_X, y + 0.03, 2.14))
    for k in range(6):
        y = FRAME_T + 0.32 + k * (G + 2.30 - FRAME_T - 0.32) / 5
        det.span(D, DARK, (gx - 0.03, y, 2.14), (gx - 0.005, y + 0.01, 2.17))
    xt = BODY_X + 0.006
    for (lo, hi) in (((xt - 0.006, FRAME_T + 0.25, 1.90), (xt + 0.006, FRAME_T + 0.26, 2.70)),
                     ((xt - 0.006, FRAME_T + 0.75, 1.90), (xt + 0.006, FRAME_T + 0.76, 2.70)),
                     ((xt - 0.006, FRAME_T + 0.25, 1.90), (xt + 0.006, FRAME_T + 0.76, 1.91)),
                     ((xt - 0.006, FRAME_T + 0.25, 2.69), (xt + 0.006, FRAME_T + 0.76, 2.70))):
        det.span(D, DARK, lo, hi)
    for z in (2.05, 2.55):
        det.span(S, CHROME, (xt, FRAME_T + 0.66, z - 0.04), (xt + 0.02, FRAME_T + 0.70, z + 0.04))
    det.cyl(S, STEEL, (gx, FRAME_T + 0.40, 3.10), (gx - 0.12, FRAME_T + 0.40, 3.10), 0.06, 14)
    det.cyl(D, DARK, (gx - 0.12, FRAME_T + 0.40, 3.10), (gx - 0.15, FRAME_T + 0.40, 3.10), 0.075, 14)
    det.cyl(S, STEEL, (gx - 0.10, FRAME_T + 0.40, 3.17), (gx - 0.10, FRAME_T + 0.40, 3.25), 0.015, 6)
    for sx in (1, -1):
        det.span(D, DARK, (sx * 1.18 - 0.12, G + 2.03, BODY_ZF - 0.06), (sx * 1.18 + 0.12, G + 2.17, BODY_ZF))
        det.span(L, LAMP, (sx * 1.18 - 0.10, G + 2.05, BODY_ZF), (sx * 1.18 + 0.10, G + 2.15, BODY_ZF + 0.01))
        det.span(STRIPE, WHITE, (sx * (BODY_X + 0.003) - 0.003, G + 1.70, 3.45), (sx * (BODY_X + 0.003) + 0.003, G + 1.84, 3.75))
        det.span(STRIPE, WHITE, (sx * 1.25 - 0.06, FRAME_T + 0.20, BODY_ZF), (sx * 1.25 + 0.06, FRAME_T + 0.32, BODY_ZF + 0.08))
        det.cyl(REDP, WHITE, (sx * 1.25, FRAME_T + 0.26, BODY_ZF + 0.08), (sx * 1.25, FRAME_T + 0.26, BODY_ZF + 0.13), 0.045, 12)
    det.span(D, DARK, (-0.95, G + 2.65, 2.38), (-0.65, G + 2.67, 2.62))
    det.cyl(S, STEEL, (-0.80, G + 2.67, 2.42), (-0.80, G + 2.71, 2.42), 0.012, 6)
    det.cyl(S, STEEL, (-0.88, G + 2.71, 2.42), (-0.72, G + 2.71, 2.42), 0.012, 6)
    # the chassis: lightening holes and weld seams along the main frame's sides, hose bundles in clamps along the
    # left, the diesel tank along the right with its gauge
    for sx in (1, -1):
        xf = sx * (BODY_X - 0.10)
        for k in range(6):
            z = -1.10 + k * 0.48
            det.cyl(D, DARK, (xf, FRAME_B + 0.24, z), (xf + sx * 0.004, FRAME_B + 0.24, z), 0.085, 14)
        det.span(S, STEEL, (xf - 0.004, FRAME_B + 0.01, -1.40), (xf + 0.004, FRAME_B + 0.02, 1.70))
    for k, y in enumerate((FRAME_B + 0.07, FRAME_B + 0.12, FRAME_B + 0.17)):
        det.cyl(R if k != 1 else D, RUBBER, (-(BODY_X - 0.05), y, -1.80), (-(BODY_X - 0.05), y, 2.00), 0.022, 8)
    for z in (-1.60, -1.00, -0.40, 0.20, 0.80, 1.40):
        det.span(S, STEEL, (-(BODY_X - 0.01), FRAME_B + 0.04, z - 0.02), (-(BODY_X - 0.09), FRAME_B + 0.20, z + 0.02))
    det.span(P, WHITE, (BODY_X - 0.12, FRAME_B + 0.02, -1.30), (BODY_X - 0.02, FRAME_T - 0.02, 0.80))
    for z in (-1.00, -0.20, 0.50):
        det.span(D, DARK, (BODY_X - 0.025, FRAME_B + 0.02, z - 0.03), (BODY_X - 0.015, FRAME_T - 0.02, z + 0.03))
    det.cyl(D, DARK, (BODY_X - 0.02, FRAME_T - 0.15, 0.65), (BODY_X + 0.01, FRAME_T - 0.15, 0.65), 0.05, 12)
    det.cyl(P, WHITE, (BODY_X - 0.02, FRAME_T - 0.15, 0.65), (BODY_X + 0.012, FRAME_T - 0.15, 0.65), 0.04, 12)
    # the drum's lifting cylinders: barrels on the frame, rods on the drum unit (long enough to stay in them)
    for x in (1.20, -1.20):
        det.cyl(T, WHITE, (x, FRAME_B, DRUM_O[2] + 0.80), (x, FRAME_B - 0.50, DRUM_O[2] + 0.80), 0.075, 14)
        det.cyl(D, DARK, (x, FRAME_B - 0.50, DRUM_O[2] + 0.80), (x, FRAME_B - 0.53, DRUM_O[2] + 0.80), 0.085, 14)
        unit.cyl(S, CHROME, (x, DRUM_O[1] + 0.10, DRUM_O[2] + 0.80), (x, FRAME_B - 0.10, DRUM_O[2] + 0.80), 0.04, 10)
        unit.span(T, WHITE, (x - 0.07, DRUM_O[1] + 0.05, DRUM_O[2] + 0.45), (x + 0.07, DRUM_O[1] + 0.15, DRUM_O[2] + 0.88))
    # the drum unit: ribs across the hood, the water spray bar along its top with its nozzles, the feed hose
    for x in (-1.50, -0.75, 0.0, 0.75, 1.50):
        for k in range(5):
            a0 = math.radians(50 + k * 30)
            cz, cy = DRUM_O[2] + 0.73 * math.cos(a0), DRUM_O[1] + 0.73 * math.sin(a0)
            unit.box(T, WHITE, (x, cy, cz), (0.02, 0.02, 0.19), ((1, 0, 0), (0, math.sin(a0), math.cos(a0)), (0, -math.cos(a0), math.sin(a0))))
    sb = (DRUM_O[1] + 0.76, DRUM_O[2] + 0.12)
    unit.cyl(S, STEEL, (-HOUSE_X + 0.10, sb[0], sb[1]), (HOUSE_X - 0.10, sb[0], sb[1]), 0.035, 10)
    for k in range(13):
        x = -HOUSE_X + 0.25 + k * (2 * HOUSE_X - 0.50) / 12
        unit.cyl(S, CHROME, (x, sb[0], sb[1]), (x, sb[0] - 0.06, sb[1] + 0.06), 0.012, 6)
    unit.cyl("paint:hose", WHITE, (0.0, sb[0], sb[1]), (0.0, sb[0] + 0.30, sb[1] + 0.10), 0.03, 8)
    # the discharge conveyor: idler ends along the skirts, return rollers under the pan, hoses along the chord in
    # clamps, the head's belt scraper and a second lamp, the tail's take-up screws
    for k in range(int((CONV_L - 1.0) / 0.6)):
        s = 1.0 + k * 0.6
        for sx in (1, -1):
            boom.cyl(S, STEEL, at(s, 0.20, sx * (BELT_HALF + 0.075)), at(s, 0.20, sx * (BELT_HALF + 0.11)), 0.035, 10)
    for k in range(6):
        s = 1.2 + k * 1.3
        boom.cyl(S, STEEL, at(s, -0.15, -CH), at(s, -0.15, CH), 0.05, 10)
    for xo in (0.08, -0.08):
        boom.cyl(D, DARK, at(0.8, -0.38, xo), at(CONV_L - 0.30, -0.38, xo), 0.02, 8)
    for k in range(8):
        s = 1.0 + k * (CONV_L - 1.6) / 7
        boom.box(S, STEEL, at(s, -0.38, 0.0), (0.13, 0.035, 0.02), ax)
    boom.box(D, DARK, at(CONV_L - 0.05, -0.12, 0.0), (BELT_HALF, 0.02, 0.06), ax)
    boom.span("lamp", LAMP, sub(at(CONV_L - 1.5, 0.45, CH + 0.05), (0.02, 0.05, 0.10)), add(at(CONV_L - 1.5, 0.45, CH + 0.05), (0.02, 0.05, 0.10)))
    for sx in (1, -1):
        boom.cyl(S, CHROME, at(0.10, BELT_UP, sx * (BELT_HALF + 0.10)), at(0.90, BELT_UP, sx * (BELT_HALF + 0.10)), 0.018, 8)
        boom.box(S, STEEL, at(0.90, BELT_UP, sx * (BELT_HALF + 0.10)), (0.04, 0.05, 0.03), ax)
    roots += [slew, boom] + trucks + wheel_parts
    return roots, dict(load=(lpts, load_len, load_n), tow=tow, wheels=wheels)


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
    # v14: the drum unit's chisel teeth: TOOTH_N across, a row at each height, each box's +z end at the drum's front
    # v22: the forward teeth ride the two hammering bars, alternate teeth on each (a: the even ones, b: the odd)
    teeth = []
    bank_teeth = ([], [])
    for h in TOOTH_ROWS:
        zt = DO[2] + math.sqrt(max(0.0, DRUM_R ** 2 - (DRUM_R - h) ** 2))      # the drum's front at that height
        for k in range(TOOTH_N):
            x = -HALF_CUT + (2 * HALF_CUT) * (k + 0.5) / TOOTH_N
            rk = math.radians(TOOTH_RAKE)       # the tip on the drum's front at height h, the blade back along its rake
            cy, cz = G + h + TOOTH_HALF[2] * math.sin(rk), zt - TOOTH_HALF[2] * math.cos(rk)
            bank_teeth[k % 2].append("{ box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f], rot_deg = [%.1f, 0, 0], grains = true, sharpness = %.3f, bevel = %.3f, cut_margin = %.3f }"
                         % (TOOTH_HALF[0], TOOTH_HALF[1], TOOTH_HALF[2], x, cy, cz, TOOTH_RAKE, TOOTH_SHARP, TOOTH_BEVEL, TOOTH_MARGIN))
    # v18: three rows of teeth under the drum facing down (+z turned to -y), together the drum's whole footprint, their
    # edges DOWN_LEAD under everything else, so lowering the drum cuts its way down rather than pressing on blunt faces
    # v19: one row of thin knives along the drum's bottom, edge down: they cut down as it lowers and slice along the
    # cut as the machine drives on
    # v23: on the hammering bars too, so the hammer drives them down
    for k in range(TOOTH_N):
        x = -HALF_CUT + (2 * HALF_CUT) * (k + 0.5) / TOOTH_N
        bank_teeth[k % 2].append("{ box = [0.020, %.3f, 0.090], at = [%.3f, %.3f, %.3f], rot_deg = [90, 0, 0], grains = true, sharpness = %.3f, bevel = 0.120, cut_margin = %.3f }"
                     % (DOWN_HALF_Z, x, G - DOWN_LEAD + 0.09, DO[2] - 0.05, TOOTH_SHARP, TOOTH_MARGIN))
    # the drum's core, clear over the downward teeth (it bears on nothing as the drum goes down)
    teeth.append("{ box = [%.3f, %.3f, 0.250], at = [0.0, %.3f, %.3f], grains = true }"
                 % (HALF_CUT, (DO[1] - G - 0.20) / 2, (DO[1] + G + 0.20) / 2, DO[2] - 0.20))
    p0 = math.radians(CONV_P0)
    boom_com = add(PIVOT, mul((0.0, math.sin(p0), math.cos(p0)), CONV_L / 2))
    for zc in (ZF, ZR):     # v22: the lifting columns down to the turntables
        hull_shapes.append("{ box = [0.20, %.3f, 0.20], at = [0.0, %.3f, %.3f] }" % ((FRAME_B - (PIV_Y + 0.08)) / 2, (FRAME_B + PIV_Y + 0.08) / 2, zc))
    bank_at = (0.0, G + 0.20, DO[2] + 0.40)
    banks = ""
    for i, ab in enumerate("ab"):
        banks += f'''
[[body]]
name = "bank_{ab}"
origin = [{bank_at[0]:.3f}, {bank_at[1]:.3f}, {bank_at[2]:.3f}]
mass = {BANK_MASS}
cut = {{ sharpness = {TOOTH_SHARP:.3f} }}
shape = [
  {(",\n  ").join(bank_teeth[i])},
]

[[joint]]
name = "pulse_{ab}"
kind = "slider"
parent = "drum_unit"
child = "bank_{ab}"
at = [{bank_at[0]:.3f}, {bank_at[1]:.3f}, {bank_at[2]:.3f}]
axis = [{BANK_AXIS[0]:.1f}, {BANK_AXIS[1]:.1f}, {BANK_AXIS[2]:.1f}]
min = -{BANK_STROKE:.3f}
max = {BANK_STROKE:.3f}

[[ram]]
name = "striker_{ab}"
joint = "pulse_{ab}"
pump = "pump"
rate = 1.9
relief = 30000                       # v24: a chipping blow, never a jack (v22-23's 150 kN lifted the machine at every stroke)
damping = 1.2
yields = false
'''
    return f'''# Big Dig Cold Planer: a 3.8 m wheeled cold milling machine (v22: four steered wheels in place of the tracks), styled and sized after the Wirtgen W 250 XF with its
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
intake_max = {{ value = 3.0, min = 0.2, max = 5.0 }}          # m3/s, the most the drum takes onto the belt (v42: 3, the belt's own most at 10 m/s; the head queues what it can't pour and pours it on after a stop)
cut_depth = {{ value = 0.15, min = 0.0, max = 0.35 }}         # m, v30: the depth N cuts to at the start; Up / Down change it in the seat
belt_speed = {{ value = 8.0, min = 0.5, max = 10.0 }}         # m/s, the discharge conveyor at the start (4: keeps up with the full 3.8 m x 0.35 m cut at 0.4 m/s); Home / End change it in the seat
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
reflector = [1.00, 0.55, 0.05]       # v22: amber side reflectors
screen = [0.10, 0.28, 0.34]
switch = [0.55, 0.56, 0.58]
switch_red = [0.80, 0.08, 0.06]
stripe = [0.93, 0.33, 0.08]          # the orange pinstripes
red = [0.80, 0.12, 0.08]             # crawler plates and chevron boards
pick = [0.95, 0.45, 0.10]            # the picks' carbide tips
rim = [0.86, 0.86, 0.84]             # v22: the wheels' rims

[[body]]
name = "hull"
part = "frame"
mass = 30000                         # v27: 9 t of ballast on the wheels for grip (62 t in all); v25: 16 t of it on the two axle bodies, so the axles are no light bodies between the hull and the tyres
center_of_mass = [0.0, 0.25, -0.15]  # v21: over the drum, so its push up lifts the machine level rather than pitching the nose up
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
mass = 13400                         # v21: the drum's own weight bears on the cut without jacking the hull (v22: less its two tooth bars)
inertia = "shapes"
# (a cutting body takes the game's soil-tool friction, damping and sleep: it states none of them)
# v14: a cutting body. Its chisel teeth cut the ground the drum is driven into, as a blade's edge does, and the cut lies
# loose in front of them for the drum intake to load on the conveyor. Hard ground the teeth cannot cut is cut by the step
# script (the loader's terrain.dig) ahead of and under the drum, all but its last 3 cm, which the teeth are left to try.
cut = {{ sharpness = {TOOTH_SHARP:.3f}, face = {{ width = {2 * HALF_CUT:.2f}, height = 0.45, thickness = 0.10, at = [0.0, {G + 0.22:.3f}, {DO[2] + 0.45:.3f}] }} }}
shape = [
  {(",\n  ").join(teeth)},
]

# v14: the milled ground lying loose in front of the teeth, taken up onto the loading conveyor (hard ground as its fines).
[[intake]]
name = "drum"
body = "drum_unit"
at = [0.0, {G + 0.40:.3f}, {DO[2] + 0.60:.3f}]
half = [{HALF_CUT + 0.05:.2f}, 0.800, 0.900]   # v26: up 1.2 m and 1.5 m ahead of the drum, the whole pile the teeth push up
rate = 5000                          # v26: the kit's most (800 choked at a full-depth cut)
onto = "load"
crush = true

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
ask = "drum_height.value"           # v30: the step script asks it every tick (cut depth or full up); this is only its fallback
rate = 0.20                          # v30: fast up; the script feeds down into the cut at a share of it
relief = 150000                      # v17: under the front's weight, so pressing the drum down never jacks the machine up onto it

# v22: the hammering tooth bars, the forward teeth on two light bars on short slides down and forward under the drum
# unit. The step script drives them back and forth against each other while milling, so the teeth keep taking fresh
# bites of hard ground rather than pressing on it (as the SR250's banks).{banks}
# v16: the loading conveyor as two POSED parts of the hull on two posed hinges, its swing (degrees, left positive) and
# its raise (degrees over the {CONV_P0:.0f} it is modelled at): no mass and no physics joint of their own, so they stand
# where their rams put them and cannot shake the machine; the kit belt on the boom pours where the conveyor points. They
# have no shapes: the conveyor never rides up on a truck's bed.
[[body]]
name = "conv_slew"
part = "conv_slew"
origin = [{PIVOT[0]:.3f}, {PIVOT[1]:.3f}, {PIVOT[2]:.3f}]
drawn = "joint"

[[joint]]
name = "conv_swing"
kind = "hinge"
parent = "hull"
child = "conv_slew"
at = [{PIVOT[0]:.3f}, {PIVOT[1]:.3f}, {PIVOT[2]:.3f}]
axis = [0.0, 1.0, 0.0]
posed = true
min_deg = -{SWING}
max_deg = {SWING}

[[ram]]
name = "conv_swing_ram"
joint = "conv_swing"
pump = "pump"
ask = "conveyor_swing.value"
rate_deg = 12

[[body]]
name = "conv_boom"
part = "conv_boom"
origin = [{PIVOT[0]:.3f}, {PIVOT[1]:.3f}, {PIVOT[2]:.3f}]
drawn = "joint"

[[joint]]
name = "conv_raise"
kind = "hinge"
parent = "conv_slew"
child = "conv_boom"
at = [{PIVOT[0]:.3f}, {PIVOT[1]:.3f}, {PIVOT[2]:.3f}]
axis = [-1.0, 0.0, 0.0]
posed = true
min_deg = -10
max_deg = 10

[[ram]]
name = "conv_raise_ram"
joint = "conv_raise"
pump = "pump"
ask = "conveyor_raise.value"
rate_deg = 5

# v14: the loading conveyor's belt (the kit's): the drum intake lays the milled ground on it and it pours off the head,
# into a truck standing under it. Its share is the dashboard's belt speed over its full 10 m/s.
[[belt]]
name = "load"
body = "conv_boom"
loop = "load"
speed = 10.0
area = 0.30                          # v26: three times v14-25's, 3 m3/s at full speed
rider_lift = 0.05
hood = {{ front = {DEFLECT_FRONT:.2f}, foot = {DEFLECT_FOOT:.2f} }}     # the deflector: the load is let go at its foot
drop = 0.3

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

# v22: the wheels: two axles, each on a turntable under its lifting column, steered by its own rams; the rear
# counter-steers for a tight turn, the front axle rocks on its pin so all four stay down. Solid tyres, tyre-mounted.
[[body]]
name = "front_truck"
part = "truck_f"
origin = [0.0, {PIV_Y:.3f}, {ZF:.3f}]
mass = 8000
roll_mass = 26500
center_of_mass = [0.0, {HUB_Y:.3f}, {ZF:.3f}]
inertia_box = [1.60, 0.50, 0.60]
damping = {{ linear = 0.13, angular = 0.32 }}
shape = [{{ box = [0.74, 0.12, 0.22], at = [0.0, {PIV_Y - 0.12:.3f}, {ZF:.3f}], ground = false }}]

[[joint]]
name = "front_steer"
kind = "articulation"
parent = "hull"
child = "front_truck"
at = [0.0, {PIV_Y:.3f}, {ZF:.3f}]
axes = [
  {{ name = "roll", axis = [0.0, 0.0, 1.0], min_deg = 0, max_deg = 0 }},
  {{ name = "yaw", axis = [0.0, -1.0, 0.0], min_deg = -{STEER_F}, max_deg = {STEER_F}, hz = 2.8, damping = 1.08 }},
]

[[steer]]
name = "front_steering"
joint = "front_steer.yaw"
engine = "engine"
ask = "steer.value"
torque = 400000
rate_deg = 30

# v34: the rear leg: a body on a slider under the hull, the rear truck turning under it. The step script works its
# ram to keep the machine level, the rear wheels let down into the cut as they reach it.
[[body]]
name = "rear_leg"
part = "leg_r"
origin = [0.0, {PIV_Y:.3f}, {ZR:.3f}]
mass = 6000
inertia_box = [1.60, 0.60, 1.20]       # v35: broad, so the steering's 400 kN m does not twist it on its slide
sleeps = false
solver = {{ velocity_steps = 40, position_steps = 8 }}
shape = [{{ box = [0.20, 0.22, 0.20], at = [0.0, {PIV_Y + 0.28:.3f}, {ZR:.3f}], ground = false }}]

[[joint]]
name = "rear_lift"
kind = "slider"
parent = "hull"
child = "rear_leg"
at = [0.0, {PIV_Y:.3f}, {ZR:.3f}]
axis = [0.0, 1.0, 0.0]
min = -0.40
max = 0.05

[[ram]]
name = "rear_leg_ram"
joint = "rear_lift"
pump = "pump"
rate = 0.06
relief = 900000

[[body]]
name = "rear_truck"
part = "truck_r"
origin = [0.0, {PIV_Y:.3f}, {ZR:.3f}]
mass = 8000
roll_mass = 26500
center_of_mass = [0.0, {HUB_Y:.3f}, {ZR:.3f}]
inertia_box = [1.60, 0.50, 0.60]
damping = {{ linear = 0.13, angular = 0.32 }}
shape = [{{ box = [0.74, 0.12, 0.22], at = [0.0, {PIV_Y - 0.12:.3f}, {ZR:.3f}], ground = false }}]

[[joint]]
name = "rear_steer"
kind = "articulation"
parent = "rear_leg"
child = "rear_truck"
at = [0.0, {PIV_Y:.3f}, {ZR:.3f}]
axes = [
  {{ name = "roll", axis = [0.0, 0.0, 1.0], min_deg = 0, max_deg = 0 }},
  {{ name = "yaw", axis = [0.0, 1.0, 0.0], min_deg = -{STEER_R}, max_deg = {STEER_R}, hz = 2.8, damping = 1.08 }},
]

[[steer]]
name = "rear_steering"
joint = "rear_steer.yaw"
engine = "engine"
ask = "steer.value"
torque = 400000
rate_deg = 18

[wheels]
radius = {WR:.2f}
width = {2 * WW:.2f}
mass = 1200
rim_radius = 0.75
tyre_freq = {TYRE_FREQ:.1f}
tyre_damping = 1.0
ride_damping = 0.8
friction = 3.0                       # v27: the kit's most grip, the tread keyed into the ground (v26's slipped at a full-depth cut)
keyed = 1.0
longitudinal_friction = 5.0
lateral_friction = 1.3
rolling_resistance = 0.03
tyre_pressure = 900
shear_gain = 1.0
wear = 2
compact_depth = 0.3

[[axle]]
name = "front"
body = "front_truck"
z = {ZF:.3f}
y = {HUB_Y:.3f}
track = {2 * XW:.2f}
mount = "tyre"
oscillate = {{ pivot_y = {PIV_Y:.3f}, roll_max_deg = 6, roll_rate = 1.0, roll_friction = 0.03 }}

[[axle]]
name = "rear"
body = "rear_truck"
z = {ZR:.3f}
y = {HUB_Y:.3f}
track = {2 * XW:.2f}
mount = "tyre"

[[engine]]
name = "engine"
seat = "cab"
start_s = 1.0
idle_rpm = 800
rated_rpm = 1900
power = 900000                       # two 627 kW diesels, 900 kW together

[[pump]]
name = "pump"
engine = "engine"

# v22: the game's wheel drive to all four wheels. v28: its pedal is the step script's, a speed hold: the game's
# wheel drive cuts its push in a low range, so the select's positions all stand near the full range and the script
# asks the drive for the throttle's share of its own range speeds, 0.22, 0.66, 2.2 and 10 m/s (13 and 40 m/min for
# milling, 8 and 36 km/h to travel), pressing the pedal right down while the cut holds the machine back.
[[value]]
name = "pedal"

[[wheel_drive]]
name = "drive"
engine = "engine"
axles = ["front", "rear"]
throttle = "pedal.value"
brake = "brake.value"
rimpull = 2000000                    # v27: the kit's most, as the tracks had
top_speed = 10.0
rise_s = 0.6
brake_rise_s = 0.1
climb_boost = 3.0
engine_brake = 0.10
engine_drag = 80000
engine_drag_speed = 0.5
engine_drag_downshift = 0.1
shuttle_brake = 1.0
stall_rpm = 1500
gear_ratios = [1.0]
reverse_ratios = [-1.0]
differential_ratio = 22.0            # v28: rated revs at 10 m/s on the 2.2 m wheels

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
ends = ["right", "left"]
key = "A / D"
pad = "-LS x"
stick = "-left x"

[[control]]
name = "brake"
label = "Brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.97, 0.98, 0.99, 1.0]  # v28: the step script's ranges 1 to 4 (the drive itself runs at its full range in each)
start = 0

[[control]]
name = "drum_height"
label = "Cut depth deeper / shallower"
kind = "axis"
ends = ["deeper", "shallower"]
key = "Up / Down"
pad = "LB + -RS y"
stick = "-right y"

[[control]]
name = "mill"
label = "Cut on (drum to depth) / off (drum up)"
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
name = "conveyor_stop"
label = "Conveyor stop / run"
kind = "press"                       # v36: a press, so the script can start it again when the drum goes down
key = "B"

[[control]]
name = "cruise"
label = "Cruise (drive forward at the range's speed)"
kind = "press"
key = "J"

[[control]]
name = "hammer_off"
label = "Hammer teeth off"
kind = "toggle"
key = "H"

[[control]]
name = "horn"
label = "Horn"
kind = "hold"
key = "M"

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

[[horn]]
control = "horn"
file = "horn_2.wav"
release_s = 3.71
pitch = 0.954
'''


def rig_toml(info):
    out = ["# v22: the four road wheels at their hubs (front right, front left, rear right, rear left), spun by the game.", ""]
    for i, name in enumerate(info["wheels"]):
        out += ["[[road_wheel]]", 'part = "%s"' % name, "wheel = %d" % i, ""]
    # v14: the loading conveyor's kit belt, its points [z, y, 0] in the model's frame at the drawn pose
    lpts, llen, ln = info["load"]
    p0 = math.radians(CONV_P0)
    d0, u0 = (0.0, math.sin(p0), math.cos(p0)), (0.0, math.cos(p0), -math.sin(p0))
    at = lambda s_, up=0.0: add(add(PIVOT, mul(d0, s_)), mul(u0, up))
    out += ["[loop.load]", 'parts = ["conv_boom"]', "points = [" + ", ".join("[%.5f, %.5f, 0]" % p for p in lpts) + "]",
            "length = %.6f" % llen, "segments = %d" % ln, "thickness = 0.0200", "width = %.4f" % (2 * BELT_HALF), ""]
    for i in range(ln):
        out += ["[[load_segment]]", 'node = "lbelt_%03d"' % i, "index = %d" % i, ""]
    sup = [(at(TAIL_S, BELT_UP), R_BELT, "plain")]
    s_ = TAIL_S + 0.8
    while s_ < CONV_L - 0.5:
        sup.append((at(s_, BELT_UP + R_BELT - 0.07), 0.07, "idler"))
        s_ += 1.0
    sup.append((at(CONV_L, BELT_UP), R_BELT, "drive"))
    for c, r, kind in sup:
        out += ["[[load_support]]", "z = %.5f" % c[2], "y = %.5f" % c[1], "r = %.5f" % r, 'kind = "%s"' % kind, ""]
    for node in ("load_tail", "load_head"):
        out += ["[[load_pulley]]", 'node = "%s"' % node, "radius_m = %.4f" % R_BELT, ""]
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
local BELT_AREA = 0.30                 -- v26: the belt's load cross-section, m2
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
-- v14: the kit's own conveyor and cutting drum. The teeth cut soft ground loose and the drum intake lays it on the kit
-- belt. Hard ground (below) the script cuts ahead of and under the drum, all but the last LEAVE of it ahead, which the
-- chisels are left to try; once they are seen to cut a hard material it is left to them as well.
local loadBelt = machine.belt("load")
local wasBeltStopped = false
local movingWait = 0
local intakePaused = false
local beltStopped = false
local wasOnBelt = false
local drumIntake = machine.intake("drum")
local drumBody = machine.body("drum_unit")
-- v22: the hammering tooth bars and their rams, and the bodies whose teeth meet the ground
local banks = { machine.body("bank_a"), machine.body("bank_b") }
local strikers = { machine.ram("striker_a"), machine.ram("striker_b") }
local toothBodies = { drumBody, banks[1], banks[2] }
local PULSE_HZ, PULSE_AMP, PULSE_RATE = 8, 0.020, 1.9
local phase, pulseGain = 0, 0
local spanA, spanB = { 1, -1 }, { 1, -1 }      -- each bar's travel since the last log line, for the log
local HARD = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }
local LEAVE = 0.03
local BANDS = {
    { dz = 0.55, leave = LEAVE, hardOnly = true },    -- ahead of the teeth: hard ground cut to LEAVE over the drum
    { dz = 0.25, leave = 0, hardOnly = true },        -- under the drum's front and bottom: hard ground cut right down
    { dz = 0.0, leave = 0, hardOnly = true },
    { dz = -0.45, leave = 0, hardOnly = false },      -- behind it: whatever the teeth left, of any ground
}
local TRUST_YIELDS = 20     -- yields on a hard material before the script leaves it to the chisels
local teethSeen = {}
local teethCut = {}          -- hard materials the chisels are trusted with
local teethYields = {}       -- yields seen on each hard material
local contactWait = 0
local diagLeft = 6          -- v15: the first cells' ground calls, logged
local datumLogged = false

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
        if not datumLogged then
            datumLogged = true
            log(string.format("ground datum %.3f: terrain.height %.3f under the hull, hull at %.3f, %.3f over the ground", datum, th, p.y, over))
        end
    elseif not datumLogged then
        datumLogged = true
        log("terrain.height under the hull failed: " .. tostring(th))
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
    for b, band in BANDS do
        for i = 0, n do
            local lx = -HALF_CUT + 0.05 + (2 * HALF_CUT - 0.1) * i / n
            local x, _, z = toWorld(lx, ly, DRUM_Z + band.dz)
            local y = (if lockOn then lockY else midY) + band.leave
            local ix, iz = math.floor(x / CELL), math.floor(z / CELL)
            local key = (ix * 1000003 + iz) * 4 + b
            local prev = done[key] or old[key]
            if prev == nil or y < prev - 0.01 then     -- new, or the drum has gone deeper since
                if qTail - qHead + 1 >= QUEUE_CAP then
                    tooFast = 1.0      -- left uncut, so the drum still takes it if the machine is held back over it
                    return
                end
                done[key] = y
                doneCount += 1
                if doneCount >= DONE_CAP then old, done, doneCount = done, {}, 0 end
                qTail += 1
                queue[qTail] = { (ix + 0.5) * CELL, (iz + 0.5) * CELL, y, band.hardOnly }
            end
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
        if diagLeft > 0 and (not ok or h == nil) then
            diagLeft -= 1
            log(string.format("terrain.height at %.2f, %.2f failed: %s", q[1], q[2], tostring(h)))
        end
        if ok and h ~= nil then
            local cut = h - q[3]
            if diagLeft > 0 and cut <= 0.005 then
                diagLeft -= 1
                log(string.format("cell %.2f, %.2f: ground %.3f under the cut level %.3f, nothing to take (hull %.3f over the ground, datum %.3f)",
                    q[1], q[2], h, q[3], hull:height(), datum))
            end
            if cut > 1.5 then
                log(string.format("skipped a cell %.2f m over the drum", cut))
            elseif cut > 0.005 then
                local name, id = materialAt(q[1], h - 0.02, q[2])
                if q[4] and (name == nil or not HARD[name] or teethCut[name]) then
                    -- the teeth's ground: left to them (it goes up the kit belt)
                    budget -= 1
                    continue
                end
                local okd, v = pcall(terrain.dig, q[1], q[2], ONE_CELL, math.min(1.2, cut))
                local m3 = if okd then math.abs(v or 0) else 0
                if diagLeft > 0 then
                    diagLeft -= 1
                    log(string.format("cell %.2f, %.2f: ground %.3f, cut to %.3f (%.3f m), %s, dig %s %s", q[1], q[2], h, q[3], cut,
                        tostring(name), if okd then "took" else "failed:", tostring(v)))
                end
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

-- v14: what the chisel teeth meet: per material, how often the ground gave way under them and the least it could hold
local function teethWatch()
  for _, body in toothBodies do
    local ok, list = pcall(body.contacts, body)
    if not ok or list == nil then continue end
    for _, c in list do
        if c.against == "ground" and c.material ~= nil then
            local t = teethSeen[c.material]
            if t == nil then
                t = { n = 0, yielded = 0, cap = nil, total = 0 }
                teethSeen[c.material] = t
            end
            t.n += 1
            if c.cap ~= nil and c.cap >= 0 and (t.cap == nil or c.cap < t.cap) then t.cap = c.cap end
            if c.yielded then
                t.yielded += 1
                if HARD[c.material] and not teethCut[c.material] then
                    teethYields[c.material] = (teethYields[c.material] or 0) + 1
                end
            end
        end
    end
  end
    for name, n in teethYields do
        if not teethCut[name] and n >= TRUST_YIELDS then
            teethCut[name] = true
            log("the chisels cut " .. name .. ": the script leaves it to them")
            machine.toast("The chisel teeth cut " .. name)
        end
    end
end

-- v22: the tooth bars hammer: the two driven against each other, PULSE_HZ times a second, PULSE_AMP either way along
-- their slides, while the drum is down and milling; otherwise both are drawn back to the middle.
local function pulse(dt: number, active: boolean)
    local goal = 0
    if active and dt > 0 and dt <= 0.035 then
        phase = (phase + math.min(PULSE_HZ * dt, 0.24)) % 1
        pulseGain = math.min(1, pulseGain + dt / 0.15)
        goal = PULSE_AMP * pulseGain * math.sin(phase * 2 * math.pi)
    else
        phase, pulseGain = 0, 0
    end
    local t = PULSE_RATE * math.max(dt, 0.001)
    strikers[1]:ask(math.clamp((goal - strikers[1]:stroke()) / t, -1, 1), 1)
    strikers[2]:ask(math.clamp((-goal - strikers[2]:stroke()) / t, -1, 1), 1)
    local a, b = machine.joint("pulse_a"), machine.joint("pulse_b")
    spanA[1], spanA[2] = math.min(spanA[1], a), math.max(spanA[2], a)
    spanB[1], spanB[2] = math.min(spanB[1], b), math.max(spanB[2], b)
end

-- v22: the drum's down-feed. While milling, the driver's lower is slowed as the drum ram's load climbs and stopped
-- where it nears the relief or the machine's nose starts to lift; a lift past LIFT_RAISE raises the drum a touch.
-- The nose is the hull's pitch over a baseline that follows the ground's slope over several seconds.
local LOAD_SLOW, LOAD_STOP = 0.60, 0.85
local LIFT_SLOW, LIFT_STOP, LIFT_RAISE = 0.3, 0.6, 1.2       -- degrees of nose-up over the baseline
local pitchBase: number? = nil
local pitchF: number? = nil       -- v23: the pitch averaged over about half a second, so a bounce is not a lift
local feedState = "driver"
local feedPeakLoad, feedPeakNose = 0, 0
local bounceMax = 0             -- v24: the hull's fastest up or down speed since the last log line
local function hullPitch(): number
    local f = hull:forward()
    return math.deg(math.asin(math.clamp(f.y, -1, 1)))
end
-- v30: the drum servo. Up / Down set the cut depth (0 to 0.35 m below the wheels); N on drives the drum to it and holds
-- it there, pressing back down whenever the ground pushes it up; N off (or transport) takes the drum right up. Into
-- the ground the feed is slowed to a share of the ram's rate, and slowed or held while the machine's nose lifts.
local DEPTH_MAX, DEPTH_RATE = 0.35, 0.05     -- m, m/s while Up / Down is held
local GROUND_LIFT = 0.02                      -- the drum's joint below this is in the ground: feed slowly
local FEED_SHARE, FEED_SHARE_DEEP = 0.25, 0.15
local cutDepth: number? = nil
local depthShowWait = 0
local function feedDrum(dt: number, cutMode: boolean)
    local raw = hullPitch()
    if pitchF == nil then pitchF = raw end
    pitchF = (pitchF :: number) + (raw - (pitchF :: number)) * math.min(1, dt / 0.5)
    local pitch = pitchF :: number
    if pitchBase == nil then pitchBase = pitch end
    local nose = pitch - (pitchBase :: number)
    pitchBase = (pitchBase :: number) + (pitch - (pitchBase :: number)) * math.min(1, dt / (if nose > LIFT_SLOW then 8 else 3))

    if cutDepth == nil then cutDepth = math.clamp(tune.cut_depth, 0, DEPTH_MAX) end
    local adj = machine.lever("drum_height")       -- -1 deeper .. 1 shallower
    if math.abs(adj) > 0.05 then
        cutDepth = math.clamp((cutDepth :: number) - adj * DEPTH_RATE * dt, 0, DEPTH_MAX)
        depthShowWait = 0.6
    elseif depthShowWait > 0 then
        depthShowWait -= dt
        if depthShowWait <= 0 and machine.occupied() then
            machine.toast(string.format("Cut depth %.2f m", cutDepth :: number))
        end
    end

    local lift = machine.joint("drum_lift")
    if not machine.running() then
        feedState = "engine off"
        return
    end
    if not cutMode then
        feedState = "up"
        drumRam:ask(math.clamp((0.30 - lift) / 0.02, 0, 1))
        return
    end
    local load = machine.joint_load("drum_lift")
    feedPeakLoad = math.max(feedPeakLoad, load)
    feedPeakNose = math.max(feedPeakNose, nose)
    local err = -(cutDepth :: number) - lift        -- below zero: the drum is above its depth
    if err >= 0 then
        drumRam:ask(math.clamp(err / 0.02, 0, 1))
        feedState = if err > 0.01 then "up to depth" else "at depth"
        return
    end
    if nose > LIFT_RAISE then
        drumRam:ask(0.25)
        feedState = "raising (nose up)"
        return
    end
    local share = math.clamp(-err / 0.02, 0, 1)
    local cap = 1
    if lift < GROUND_LIFT then
        cap = if -lift > 0.20 then FEED_SHARE_DEEP else FEED_SHARE
        if nose > LIFT_SLOW then cap = math.min(cap, 0.1) end
        if nose > LIFT_STOP then cap = 0 end
    end
    share = math.min(share, cap)
    feedState = if err > -0.01 then "at depth" elseif cap == 0 then "held (nose up)" elseif lift < GROUND_LIFT then "feeding down" else "lowering"
    drumRam:ask(-share)
end

-- v35: what the drum may take, m3/s: the belt's pour or the tune's cap, the lesser
local function takeRate(): number
    return math.min(beltSpeed() * BELT_AREA, tune.intake_max)
end

-- v34: the rear leg levels the machine. With N on, the hull's pitch when the cut began is kept: as the rear wheels
-- drop into the cut (nose up) the leg lets them down, and back up as they climb out. N off brings the leg home slowly.
local rearRam = machine.ram("rear_leg_ram")
local levelRef: number? = nil
local levelState = "home"
local LEVEL_GAIN, LEVEL_BAND = 1.0, 0.05          -- share of the ram's rate a degree, degrees left alone
local function levelRear(cutMode: boolean)
    local leg = machine.joint("rear_lift")
    if not machine.running() then
        levelState = "engine off"
        return
    end
    if not cutMode then
        levelRef = nil
        rearRam:ask(math.clamp(-leg / 0.03, -0.3, 0.3))
        levelState = if math.abs(leg) < 0.01 then "home" else "going home"
        return
    end
    local pitch = pitchF or 0
    if levelRef == nil then levelRef = pitch end
    local err = pitch - (levelRef :: number)        -- above zero: the nose is up, the rear is low
    if math.abs(err) < LEVEL_BAND then
        rearRam:ask(0)
        levelState = "level"
        return
    end
    rearRam:ask(math.clamp(-err * LEVEL_GAIN, -1, 1))
    levelState = if err > 0 then "letting down" else "lifting"
end

-- v28: the travel speed hold. The select picks one of four speeds, the throttle a share of it; the script sets the
-- drive's pedal toward that speed, full down while the cut holds the machine back.
local pedal = machine.value("pedal")
local RANGE_SPEEDS = { 0.22, 0.66, 2.2, 10.0 }
local RANGE_NAMES = { "1: 13 m/min, milling", "2: 40 m/min", "3: 8 km/h", "4: 36 km/h, transport" }
local DRIVE_TOP = 10.0
local driveI = 0
local lastRange = 0
local function rangeIndex(): number
    local share = machine.lever("range")
    return math.clamp(math.floor((share - 0.97) / 0.01 + 0.5) + 1, 1, 4)
end
local cruiseOn = false
local speedCap: number? = nil         -- v36: the travel speed the cut is held to so the drum takes no more than intake_max
local function drive(dt: number)
    local r = rangeIndex()
    if machine.pressed("cruise") then
        cruiseOn = not cruiseOn and machine.running()
        if machine.occupied() then machine.toast(if cruiseOn then "Cruise on (J or brake or reverse to stop)" else "Cruise off") end
    end
    if cruiseOn and (not machine.running() or machine.lever("brake") > 0.1 or machine.lever("throttle") < -0.1) then
        cruiseOn = false
        if machine.occupied() then machine.toast("Cruise off") end
    end
    if r ~= lastRange then
        if lastRange ~= 0 and machine.occupied() then machine.toast("Range " .. RANGE_NAMES[r]) end
        lastRange = r
    end
    local lever = machine.lever("throttle")
    if cruiseOn then lever = 1 end
    if math.abs(lever) < 0.03 or not machine.running() then
        driveI = 0
        pedal:set(0)
        return
    end
    local want = lever * RANGE_SPEEDS[r]
    -- v36: while cutting, no faster than the drum may take what it cuts (1.3 times the solid, loose)
    speedCap = nil
    local depth = -machine.joint("drum_lift")
    if machine.lever("mill") >= 0.5 and machine.lever("transport_mode") < 0.5 and depth > 0.03 then
        local cap = math.max(0.03, takeRate() * 0.95 / (1.3 * 2 * HALF_CUT * depth))
        if want > cap then
            want = cap
            speedCap = cap
        end
    end
    local v = machine.forward_speed()
    local err = want - v
    driveI = math.clamp(driveI + err * dt * 1.5, -1, 1)
    local p = want / DRIVE_TOP + err * 3.0 + driveI
    if want > 0 then p = math.clamp(p, 0, 1) else p = math.clamp(p, -1, 0) end
    pedal:set(p)
end

function step(dt)
    drive(dt)
    local transport = machine.lever("transport_mode") >= 0.5
    adjustBelt(dt)
    -- the dashboard's two script-turned dials: belt speed (degrees = m/s, 0 while the engine is off) and the warning
    local beltShown = if machine.running() and not beltStopped and machine.lever("transport_mode") < 0.5 then beltSpeed() else 0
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
            warnOnce("noloader", "No mod loader: the drum mills soft ground only")
        elseif not host then
            warnOnce("guest", "Milling works only on the host's game")
        else
            machine.toast(string.format("Cutting to %.2f m (Up / Down sets the depth)", cutDepth or tune.cut_depth))
            if not hasBelt then warnOnce("nobelt", "No crusher_rocks: hard ground the script cuts is heaped at the tip") end
        end
    end
    if not on and wasOn and machine.occupied() then machine.toast("Cut off: drum up") end
    wasOn = on

    local milling = on and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < 0.05
    wasMilling = milling

    -- v14: the kit belt runs with the engine (out of transport) at the dashboard's speed; the intake takes while cutting
    local cutting = on and not transport and machine.running() and lift < 0.05
    -- v26: cutting more than the belt carries (a loose cut, 1.3 times the solid) says SLOW DOWN
    if cutting and -lift > 0.03 then
        local cutRate = 1.3 * 2 * HALF_CUT * (-lift) * math.max(0, machine.forward_speed())
        if cutRate > takeRate() * 0.9 then tooFast = 1.0 end
    end
    pulse(dt, cutting and machine.lever("hammer_off") < 0.5)
    local vy = hull:velocity().y
    bounceMax = math.max(bounceMax, math.abs(vy))
    feedDrum(dt, on and not transport)
    levelRear(on and not transport)
    -- v33: B stops the conveyor (its own toggle; N is the drum): what rides it waits there until B runs it again
    if machine.pressed("conveyor_stop") then beltStopped = not beltStopped end
    if on and not wasOnBelt then beltStopped = false end      -- the drum going down starts the conveyor
    wasOnBelt = on
    if beltStopped ~= wasBeltStopped and machine.occupied() then
        machine.toast(if beltStopped then "Conveyor stopped (B runs it)" else "Conveyor running")
    end
    wasBeltStopped = beltStopped
    loadBelt:run(if machine.running() and not transport and not beltStopped then math.clamp(beltSpeed() / 10, 0, 1) else 0)
    -- v31: the intake takes no faster than the belt pours (speed x area over its 5000 l/s); taking more queued a
    -- backlog that kept pouring long after the cut stopped
    -- v39: the intake takes only while the machine moves forward (and a second after): stood with the drum down it
    -- took the loose pile round the drum for as long as it stood, and the conveyor poured it out
    if machine.forward_speed() > 0.03 then movingWait = 1.0 else movingWait = math.max(0, movingWait - dt) end
    intakePaused = cutting and movingWait <= 0
    drumIntake:run(if cutting and not intakePaused then math.clamp(takeRate() / 5.0, 0, 1) else 0)
    if cutting then
        contactWait -= dt
        if contactWait <= 0 then
            contactWait = 0.25
            teethWatch()
        end
    end

    if hasTerrain and host then
        if cutting and held < tune.buffer then sample() end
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
            state = "SLOW DOWN: the conveyor can't keep up (low range)"
        elseif not on then
            state = "Cut off, drum up (N cuts)"
        elseif not hasTerrain then
            state = "Milling needs the mod loader"
        elseif held >= tune.buffer then
            state = if full then "CONVEYOR FULL: clear the pile" else "Conveyor catching up..."
        elseif lift >= 0.05 then
            state = "Drum going down to the cut depth"
        elseif intakePaused then
            state = "Stopped: drum intake paused till you drive on"
        elseif milling then
            state = if speedCap then string.format("MILLING, speed held to %.0f m/min (intake_max)", (speedCap :: number) * 60) else "MILLING"
        else
            state = "Milling on: drive forward"
        end
        local depth = if lockOn then string.format("grade locked at %.2f m", lockY)
            else string.format("cut %.2f m (Up/Down), drum %.2f m %s the wheels", cutDepth or 0, math.abs(lift), if lift <= 0 then "below" else "above")
        local out = if beltStopped then "conveyor STOPPED (B)" elseif hasBelt then (if slot ~= nil then string.format("belt %.1f m/s, Home/End", beltSpeed()) else "belt starting") else "heap"
        pcall(loader.show, "bigdig_planer", string.format("%s | %s | conveyor %+.0f deg, %.0f deg up (%s) | %.1f m3 milled, %.1f m3 out",
            state, depth, machine.joint("conv_swing"), CONV_P0 + machine.joint("conv_raise"), out, milledM3, pouredM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if milling or held > 0.05 or on then
            log(string.format("milling: drum %.2f m down, speed %.2f m/s, %d cells (%d concrete), %.2f m3 milled, held %.2f, out %.2f, queue %d, belt %s at %.1f m/s, took %.2f m3/s, waiting %d, loose %.2f m3, lots %s",
                -machine.joint("drum_lift"), machine.forward_speed(), cells, concreteCells, milledM3, held, pouredM3, qTail - qHead + 1, tostring(slot), beltSpeed(), takenM3 / 5, lastWaiting,
                looseM3, lotsText()))
        end
        if on then
            log(string.format("level: rear leg %.3f m (%s), pitch %.2f deg, held to %s", machine.joint("rear_lift"), levelState,
                pitchF or 0, if levelRef then string.format("%.2f", levelRef :: number) else "-"))
            log(string.format("hammer: bars travel A %.0f mm, B %.0f mm | feed %s, target %.2f m, peak ram load %.0f%%, peak nose %.2f deg",
                1000 * math.max(0, spanA[2] - spanA[1]), 1000 * math.max(0, spanB[2] - spanB[1]), feedState, cutDepth or 0,
                100 * feedPeakLoad, feedPeakNose))
        end
        if math.abs(machine.forward_speed()) > 0.05 or milling then
            log(string.format("bounce: hull up/down speed peak %.2f m/s, hammer %s", bounceMax,
                if machine.lever("hammer_off") >= 0.5 then "off (H)" else "on"))
        end
        bounceMax = 0
        spanA, spanB = { 1, -1 }, { 1, -1 }
        feedPeakLoad, feedPeakNose = 0, 0
        takenM3 = 0
        for name, t in teethSeen do
            log(string.format("teeth on %s: %d contacts, %d gave way, least cap %s N%s", name, t.n, t.yielded,
                if t.cap == nil then "-" else string.format("%.0f", t.cap), if teethCut[name] then " (chisels trusted)" else ""))
        end
        teethSeen = {}
    end
end
'''

RENDER = r'''-- Big Dig Cold Planer: drawn motion (render script, on every game that has the machine).
--   * the drum turns while the engine runs and milling is on;
--   * the side plates ride the ground beside the cut;
--   * (the loading conveyor is drawn by its own bodies, the wheels by the game).
local drum = machine.part("drum")
local floats = { machine.part("float_l"), machine.part("float_r") }
local spin = 0
local rate = 0

function render(dt)
    -- the drum's clutch: in while milling is switched on and the engine runs, wherever the drum stands; it spins up and coasts down
    local want = if machine.running() and machine.joint("mill_switch") > 5 then 600 else 0
    rate += math.clamp(want - rate, -200 * dt, 300 * dt)
    if rate > 0 then
        spin = (spin + dt * rate) % 360
        drum:turn(-spin)
    end

    -- the side plates ride the ground beside the cut: up by the drum's depth under the wheels
    local depth = math.max(0, -machine.joint("drum_lift"))
    for _, f in floats do f:slide(vector.create(0, depth, 0)) end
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
    return RENDER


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
    for s in sounds:
        shutil.copyfile(os.path.join(DOZER, s), os.path.join(OUT, s))

    r = subprocess.run([sys.executable, "-I", os.path.join(ZIP, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip())
    if r.returncode:
        sys.exit(1)
    os.remove(glb)
    r = subprocess.run(["uv", "run", os.path.join(ZIP, "tools", "mod_walk.py"), OUT, "--skip", "^(wheel_|truck_|leg_|detail_|conv_|drum|dash|lbelt_|load_|float_)"],
                       capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1500:])
    if r.returncode:
        sys.exit(1)
    r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), OUT], capture_output=True, text=True)
    print("dt_check:", (r.stdout + r.stderr).strip())


if __name__ == "__main__":
    main()
