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
import re
import math, os, shutil, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_paver import Part, write_glb, add, sub, mul, dot, cross, norm, arc   # noqa: E402
from build_track_crusher import belt_loop, loop_length, loop_at                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "mods", "bigdig_planer")
ZIP = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261228")
DOZER = os.path.join(ZIP, "examples", "crawler_dozer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "modloader_sdk_417", "tools")

MOD_ID = "bigdig_planer"
ITEM = "bigdig_cold_planer"
VERSION = 67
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
TW = 0.37                  # half the track width (v65: 0.74 m pads, twice the W 250's, for the soft ground: half the pressure)
PITCH = 0.18               # shoe pitch
IW = 0.28                  # half the track frame's width inside the loop
FRAME_B, FRAME_T = -0.05, 0.45   # the main frame's bottom and top (1.25 and 1.75 m up)
BODY_X = 1.42              # half the body's width (2.84 m)
BODY_ZR, BODY_ZF = -4.17, 4.05   # the body's rear and front
HALF_CUT = 1.90            # half the drum's cutting width (3.8 m)
DRUM_R = 0.57              # the drum's radius to its tooth tips (1.14 m cutting diameter)
DRUM_O = (0.0, G + DRUM_R, -0.15)  # the drum's axle at drum_lift 0, the drum unit's origin and the slider's anchor
HOUSE_X = HALF_CUT + 0.10  # the drum housing's side plates
PIVOT = (0.0, -0.10, 4.35) # the discharge conveyor's slew and raise pivot
CONV_L = 8.60              # the discharge conveyor's length, pivot to the head pulley
CONV_P0 = 30.0             # the conveyor's raise as modelled, degrees over level (the dial reads the change from it)
                           # v47: its foot's, the steep run off the machine; the outer run bends over from it
CONV_BEND_S = 3.85         # v47: the curve, as the RM250's: straight from the pivot this far along the line,
CONV_BEND_R = 4.00         #   then bent down over this radius
CONV_BEND_DEG = 16.0       #   by this many degrees (30 to 14 over level), straight again to the head
SWING = 65                 # the conveyor's swing either way, degrees
BELT_HALF = 0.55           # half the belt's width (1.1 m)
R_BELT = 0.16              # v14: the kit belt's pulleys, centre to the belt's mid-line
DEFLECT_FRONT, DEFLECT_FOOT = 0.45, -0.60   # v16: the head's deflector plate along the belt, and its foot under the head (v43: back after v40-42)
BELT_UP = 0.12             # the pulleys' centres over the conveyor's line
TAIL_S = 0.45              # the tail pulley along the conveyor from the pivot
# v46: the primary conveyor, as the W 250's (and the RM250's): the drum lays the cut on it, it climbs through a
# channel down the middle of the hull and over the nose, and the transfer intake at its head hands the load to the
# discharge conveyor, its foot under the head. Points (z, y) of its pulleys' centres; the hull's boxes leave the
# channel clear (|x| < PRIM_CHANNEL) from PRIM_CLEAR_Z forward, so the load it carries touches nothing.
PRIM_TAIL = (0.85, 0.00)
PRIM_HEAD = (4.25, 0.95)
PRIM_HALF = 0.50           # half the primary belt's width (1.0 m)
PRIM_CHANNEL = 0.62
PRIM_CLEAR_Z = 0.55
PRIM_HOOD_FRONT, PRIM_HOOD_FOOT = 0.25, -0.40
# v47: the transfer hopper under the primary's head, on the conveyor mount's top: its half width, its back and front
# (the front under the head's hood plate) and its walls' top
# v51: wider, longer and deeper (v47-50's, 1.16 x 0.67 m with a 4 cm floor 10 cm under the pour, let the load
# through and past it into a pile under the nose): 1.5 x 1.15 m, reaching 0.35 m past the hood's front, its walls
# over the pour's start, a 12 cm floor and 8 cm walls
TRANSFER_X = 0.75
TRANSFER_Z = (3.70, PRIM_HEAD[0] + PRIM_HOOD_FRONT * 0.963 + 0.36)
TRANSFER_TOP = FRAME_T + 0.65
TRANSFER_FLOOR, TRANSFER_WALL = 0.12, 0.08
# v46: the crawler units the machine is drawn on, over its hidden wheels (still the physics): four units, each
# two end wheels and a loop of shoes the render script runs round at the ground's speed, on the steered trucks
SHOES = 28                 # shoes round each crawler's 5.1 m loop (0.18 m pitch), on the hidden wheels' line XW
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
# v49: the crawlers' legs: each sleeve's foot and top on the body, and the chrome leg up out of the crawler's ring
# (long enough to stay in its sleeve with the rear leg let down its 0.40 m)
LEG_SLEEVE_B, LEG_SLEEVE_T = PIV_Y + 0.32, FRAME_T + 0.40
LEG_TUBE = 1.05
STEER_F, STEER_R = 35, 30  # v55: was 25, 15
# v63: four crawlers for real, on the game's own running gear: at each corner a height leg, a steering pivot under it, a
# pitch pin at the hubs and a track of three grounded stations and two raised end ones. No hidden wheels, no axles.
XR = 1.50                  # the rear crawlers' centre line: whole inside the 3.8 m cut (v65: 1.70 with the narrow tracks) (the front ones stay at XW)
STATION_R = 0.34           # a grounded station: the drawn wheel and its shoe
STATION_Z = 0.533          # between two of them, each on a shoe that long
STRUT = (0.05, 0.25)       # a station's travel under its strut's top, short to long
LEG_UP, LEG_DOWN = 0.25, 0.60   # a leg's reach from its home, crawler up and crawler down
CORNERS = [("fl", XW, ZF), ("fr", -XW, ZF), ("rl", XR, ZR), ("rr", -XR, ZR)]
TRACK_TOP = 10.9           # m/s at the engine's rated revs
TRACK_PUSH = 1000000       # N, all four tracks together
STATIONS = [("nose", A, RP, None), ("a", STATION_Z, STATION_R, STATION_Z), ("b", 0.0, STATION_R, STATION_Z),
            ("c", -STATION_Z, STATION_R, STATION_Z), ("tail", -A, RP, None)]   # name, place along, radius, shoe

# v55: a strip font for the dashboard's labels: each glyph's strokes, polylines on a 2 wide by 4 tall grid
_S = [[(2, 4), (0, 4), (0, 2), (2, 2), (2, 0), (0, 0)]]
GLYPHS = {
    "A": [[(0, 0), (0, 3), (1, 4), (2, 3), (2, 0)], [(0, 2), (2, 2)]],
    "B": [[(0, 0), (0, 4), (1.5, 4), (2, 3.5), (2, 2.5), (1.5, 2), (0, 2)], [(1.5, 2), (2, 1.5), (2, 0.5), (1.5, 0), (0, 0)]],
    "C": [[(2, 4), (0, 4), (0, 0), (2, 0)]],
    "D": [[(0, 0), (0, 4), (1.2, 4), (2, 3), (2, 1), (1.2, 0), (0, 0)]],
    "E": [[(2, 4), (0, 4), (0, 0), (2, 0)], [(0, 2), (1.5, 2)]],
    "F": [[(2, 4), (0, 4), (0, 0)], [(0, 2), (1.5, 2)]],
    "G": [[(2, 4), (0, 4), (0, 0), (2, 0), (2, 2), (1, 2)]],
    "H": [[(0, 0), (0, 4)], [(2, 0), (2, 4)], [(0, 2), (2, 2)]],
    "I": [[(1, 0), (1, 4)], [(0.3, 4), (1.7, 4)], [(0.3, 0), (1.7, 0)]],
    "L": [[(0, 4), (0, 0), (2, 0)]],
    "M": [[(0, 0), (0, 4), (1, 2), (2, 4), (2, 0)]],
    "N": [[(0, 0), (0, 4), (2, 0), (2, 4)]],
    "P": [[(0, 0), (0, 4), (2, 4), (2, 2), (0, 2)]],
    "R": [[(0, 0), (0, 4), (2, 4), (2, 2), (0, 2), (2, 0)]],
    "S": _S,
    "T": [[(0, 4), (2, 4)], [(1, 4), (1, 0)]],
    "U": [[(0, 4), (0, 0), (2, 0), (2, 4)]],
    "X": [[(0, 0), (2, 4)], [(0, 4), (2, 0)]],
    "/": [[(0, 0), (2, 4)]],
    "0": [[(0, 0), (0, 4), (2, 4), (2, 0), (0, 0)]],
    "1": [[(1, 0), (1, 4), (0.4, 3.4)]],
    "2": [[(0, 4), (2, 4), (2, 2), (0, 2), (0, 0), (2, 0)]],
    "3": [[(0, 4), (2, 4), (2, 0), (0, 0)], [(0.5, 2), (2, 2)]],
    "5": _S,
    "9": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 2), (2, 2)]],
}  # the front and rear axles' lock, degrees (the rear counter-steers)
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


def conv_ab(s, up=0.0):
    """v47: a point s metres along the discharge conveyor's curved line and up off it, as (a, b) along the foot's
    direction and its up, and the line's bend there in radians."""
    arc_l = CONV_BEND_R * math.radians(CONV_BEND_DEG)
    if s <= CONV_BEND_S:
        th, a, b = 0.0, s, 0.0
    else:
        t = min(s - CONV_BEND_S, arc_l)
        th = t / CONV_BEND_R
        a, b = CONV_BEND_S + CONV_BEND_R * math.sin(th), -CONV_BEND_R * (1 - math.cos(th))
        rest = s - CONV_BEND_S - t
        a, b = a + rest * math.cos(th), b - rest * math.sin(th)
    return a + up * math.sin(th), b + up * math.cos(th), th


def conv_frame():
    p0 = math.radians(CONV_P0)
    return (0.0, math.sin(p0), math.cos(p0)), (0.0, math.cos(p0), -math.sin(p0))


def conv_at(s, up=0.0, x=0.0):
    """v47: the model point s along the conveyor's curved line, up off it and x across, as modelled."""
    d0, u0 = conv_frame()
    a, b, _ = conv_ab(s, up)
    return add(add(add(PIVOT, mul(d0, a)), mul(u0, b)), (x, 0.0, 0.0))


def conv_axes(s):
    """v47: a box's axes at s along the conveyor: across, up off the line, along it."""
    d0, u0 = conv_frame()
    _, _, th = conv_ab(s)
    t = add(mul(d0, math.cos(th)), mul(u0, -math.sin(th)))
    n = add(mul(u0, math.cos(th)), mul(d0, math.sin(th)))
    return ((1, 0, 0), n, t)


def conv_loop():
    """v47: the discharge belt's loop (z, y), the way it runs: along the top over the curve, round the head, back
    under and round the tail, its mid-line R_BELT off the pulleys' line."""
    pts = []
    n_run = int(math.ceil((CONV_L - TAIL_S) / 0.20))
    for i in range(n_run + 1):
        q = conv_at(TAIL_S + (CONV_L - TAIL_S) * i / n_run, BELT_UP + R_BELT)
        pts.append((q[2], q[1]))
    hc = conv_at(CONV_L, BELT_UP)
    _, _, th = conv_ab(CONV_L)
    ah = CONV_P0 - math.degrees(th)
    for i in range(1, 14):
        a = math.radians(90 + ah - 180 * i / 14)
        pts.append((hc[2] + R_BELT * math.cos(a), hc[1] + R_BELT * math.sin(a)))
    for i in range(n_run + 1):
        q = conv_at(CONV_L - (CONV_L - TAIL_S) * i / n_run, BELT_UP - R_BELT)
        pts.append((q[2], q[1]))
    tc = conv_at(TAIL_S, BELT_UP)
    for i in range(1, 12):
        a = math.radians(-90 + CONV_P0 - 180 * i / 12)
        pts.append((tc[2] + R_BELT * math.cos(a), tc[1] + R_BELT * math.sin(a)))
    return pts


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


def driver_place(frame, eye):
    """v67: the seat, joysticks and foot pads the drawn driver ([[driver]]) sits at and holds. The game's sitting figure hangs
    from the eye, so every hold stands where the kit's excavator, whose sitting pose is used, has it from its driver's eye."""
    T, S, D, R = "trim", "steel", "dark", "rubber"
    ex, ey, ez = eye
    def e(x, y, z):
        return (ex + x, ey + y, ez + z)
    # the fixed base, foot plate and armrests
    frame.span(D, DARK, (ex - 0.20, DECK, ez - 0.10), (ex + 0.20, ey - 0.95, ez + 0.26))
    frame.span(D, DARK, (ex - 0.25, DECK, ez + 0.52), (ex + 0.25, ey - 1.125, ez + 0.83))
    frame.span(S, STEEL, (ex - 0.26, ey - 1.125, ez + 0.50), (ex + 0.26, ey - 1.11, ez + 0.84))
    for sd in (1, -1):
        ax_ = sd * 0.36
        frame.span(D, DARK, e(ax_ - 0.055, -0.66, -0.12), e(ax_ + 0.055, -0.58, 0.38))
        frame.span(R, RUBBER, e(ax_ - 0.05, -0.58, -0.10), e(ax_ + 0.05, -0.555, 0.20))
        frame.span(D, DARK, e(ax_ - 0.04, -1.65, 0.02), e(ax_ + 0.04, -0.66, 0.12))
        for b in range(2):
            c = e(ax_ - 0.02 + b * 0.04, -0.58, 0.24)
            frame.cyl("paint:switch_red" if sd == 1 and b == 0 else "paint:switch", WHITE, c, add(c, (0, 0.014, 0)), 0.011, 8)
        frame.cyl(R, RUBBER, e(ax_, -0.58, 0.31), e(ax_, -0.555, 0.31), 0.045, 14)
    # the sprung seat: cushion top 0.783 under the eye, the back leaning from 0.13 to 0.27 behind it
    seat = Part("cab_seat_sprung", e(0.0, -0.94, 0.08), frame)
    seat.span(D, DARK, e(-0.23, -0.93, -0.16), e(0.23, -0.86, 0.29))
    rblock(seat, R, RUBBER, e(-0.24, -0.87, -0.14), e(0.24, -0.783, 0.31), 0.035)
    up = norm((0.0, 0.70, -0.134))
    nb = (0.0, -up[2], up[1])                           # out of the back rest, toward the driver
    lx = (1.0, 0.0, 0.0)
    def back(h, d):
        return add(add(e(0.0, -0.75, -0.132), mul(up, h)), mul(nb, d))
    seat.box(R, RUBBER, back(0.28, -0.045), (0.22, 0.31, 0.045), (lx, up, nb))
    seat.box(D, DARK, back(0.28, -0.105), (0.23, 0.33, 0.018), (lx, up, nb))
    for sd in (1, -1):
        seat.box(R, RUBBER, add(back(0.26, -0.03), (sd * 0.215, 0, 0)), (0.025, 0.25, 0.055), (lx, up, nb))
        seat.cyl(S, STEEL, add(back(0.58, -0.07), (sd * 0.05, 0, 0)), add(back(0.68, -0.07), (sd * 0.05, 0, 0)), 0.008, 6)
    seat.box(R, RUBBER, back(0.73, -0.07), (0.13, 0.075, 0.035), (lx, up, nb))
    # the joysticks and their marks: where the hand closes, which way is up it and where its back lies
    for tag, sd in (("l", 1), ("r", -1)):
        o = e(sd * 0.3595, -0.570, 0.3096)
        st = Part("cab_stick_" + tag, o, frame)
        for name, d in (("axis", (0.1, 0, 0)), ("axis2", (0, 0, -0.1)), ("grip", (0, 0.114, 0.007)),
                        ("grip_back", (sd * 0.091, 0.120, -0.035)), ("grip_thumb", (0, 0.180, 0.010)), ("grip_up", (0, 0.213, 0.021))):
            Part("cab_stick_%s_%s" % (tag, name), add(o, d), st)
        st.cyl(R, RUBBER, o, add(o, (0, 0.045, 0.002)), 0.030, 12)
        st.cyl(D, DARK, add(o, (0, 0.045, 0.002)), add(o, (0, 0.145, 0.010)), 0.019, 12)
        st.cyl(D, DARK, add(o, (0, 0.145, 0.010)), add(o, (0, 0.176, 0.014)), 0.026, 12)
        st.cyl("paint:switch_red", WHITE, add(o, (0, 0.176, 0.014)), add(o, (0, 0.181, 0.0145)), 0.010, 8)
    # the two foot pads, sloping up away from the seat
    sn = norm((0.0, 0.72, -0.69))
    for tag, sd in (("l", 1), ("r", -1)):
        o = e(sd * 0.0685, -1.103, 0.655)
        ft = Part("cab_foot_" + tag, o, frame)
        m = add(o, (0.0, 0.064, 0.060))
        Part("cab_foot_%s_pad" % tag, m, ft)
        ft.box(S, STEEL, add(m, mul(sn, -0.012)), (0.052, 0.010, 0.115), (lx, sn, norm(cross(lx, sn))))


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
        frame.span(S, STEEL, (-1.08, y, BODY_ZR - 0.14), (1.08, y + 0.03, BODY_ZR - 0.11))   # v46: out, the fans behind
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
        if sx == 1:
            continue                                   # v67: the driver's own place, below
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
    for px in (0.95 - 0.29, 0.95 + 0.29):              # v67: its two posts, the knees between them
        frame.span(T, WHITE, (px - 0.025, DECK, 1.56), (px + 0.025, DECK + 1.30, 1.61))
    driver_place(frame, eye)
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
    # v55: the labels, letters of painted strips (the game draws no text): each dial's name under it, its units and
    #     its scale's ends on its face, each indicator's name under it
    def label(text, cx, cy, h, out):
        """text centred at (cx, cy) on the panel, h tall, read left to right by the operator (toward -x)."""
        sc = h / 4.0
        width = (3 * len(text) - 1) * sc
        x0 = cx + width / 2                                   # the operator's left end
        for k, ch in enumerate(text):
            for line in GLYPHS[ch]:
                for (ax, ay), (bx, by) in zip(line, line[1:]):
                    pa = on_panel(x0 - (3 * k + ax) * sc, cy - h / 2 + ay * sc, out)
                    pb = on_panel(x0 - (3 * k + bx) * sc, cy - h / 2 + by * sc, out)
                    d = sub(pb, pa)
                    ln = math.sqrt(dot(d, d))
                    d = mul(d, 1.0 / ln)
                    hw = sc * 0.22
                    dash.box("paint:tick", WHITE, mul(add(pa, pb), 0.5), (hw, 0.0008, ln / 2 + hw), (cross(n, d), n, d))
    for i, (name, units, lo, hi) in enumerate((("SPEED", "M/MIN", "0", "90"), ("DEPTH", "CM", "0", "35"),
                                               ("BELT", "M/S", "0", "10"), ("RPM", "X100", "0", "22"))):
        cx = 0.21 - 0.14 * i
        label(name, cx, 0.05 - 0.062 - 0.017, 0.016, 0.001)
        label(units, cx, 0.05 - 0.030, 0.008, 0.0095)
        for a, txt in ((112, lo), (-112, hi)):
            r = math.radians(a)
            label(txt, cx + 0.023 * math.sin(r), 0.05 + 0.023 * math.cos(r), 0.008, 0.0095)
    for i, name in enumerate(("MILL", "GRADE", "TRANS", "FULL")):
        label(name, 0.21 - 0.14 * i, -0.09 - 0.026 - 0.016, 0.012, 0.001)   # clear of the console's lip in front of the panel's foot
    for i, ind in enumerate(("ind_mill", "ind_grade", "ind_transport", "ind_full")):
        c = on_panel(0.21 - 0.14 * i, -0.09, 0.016)                                         # v55: up 2 cm for the labels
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
    # v46: two cooling fans behind the rear grille, as the RM250's, turned by the render script while the engine runs,
    #     each in a chrome guard ring with a hub
    yc = (FRAME_T + 0.45 + G + 2.95) / 2
    for fx, nm in ((0.55, "fan_l"), (-0.55, "fan_r")):
        fc = (fx, yc, BODY_ZR - 0.07)
        fan = Part(nm, fc, frame)
        Part(nm + "_axis", add(fc, (0.0, 0.0, -1.0)), fan)
        fan.cyl(D, DARK, add(fc, (0, 0, 0.02)), add(fc, (0, 0, -0.03)), 0.08, 14)
        for k in range(7):
            a = 2 * math.pi * k / 7
            rdir = (math.cos(a), math.sin(a), 0.0)
            tw = norm(add((0.0, 0.0, 1.0), mul((-math.sin(a), math.cos(a), 0.0), 0.8)))   # each blade pitched
            fan.box(D, DARK, add(fc, mul(rdir, 0.20)), (0.12, 0.006, 0.05), (rdir, norm(cross(tw, rdir)), tw))
        nfan = 20
        for k in range(nfan):
            a0, a1 = 2 * math.pi * k / nfan, 2 * math.pi * (k + 1) / nfan
            frame.cyl(S, CHROME, (fx + 0.34 * math.cos(a0), yc + 0.34 * math.sin(a0), BODY_ZR - 0.10),
                      (fx + 0.34 * math.cos(a1), yc + 0.34 * math.sin(a1), BODY_ZR - 0.10), 0.016, 6)
    frame.cyl(D, DARK, (0.80, G + 2.55, 3.60), (0.80, G + 2.62, 3.60), 0.10, 12)          # the fuel filler

    # --- v46: the primary conveyor, a kit belt on the hull: from over the drum's front up the channel down the hull's
    #     middle and out over the nose, its head over the discharge conveyor's foot. Its loop, pulleys and segments,
    #     skirts over the belt's edges, a pan under the return run, and the head's hood that lets the load go at its foot.
    ppts, _, _ = belt_loop(PRIM_TAIL, PRIM_HEAD, R_BELT)
    prim_len = loop_length(ppts)
    prim_n = int(round(prim_len / 0.10))
    for i in range(prim_n):
        z, y = loop_at(ppts, prim_len * i / prim_n)
        Part("pbelt_%03d" % i, (0.0, y, z), frame).span(R, RUBBER, (-PRIM_HALF, y - 0.01, z - 0.048), (PRIM_HALF, y + 0.01, z + 0.048))
    for nm, (cz, cy) in (("prim_tail", PRIM_TAIL), ("prim_head", PRIM_HEAD)):
        Part(nm, (0.0, cy, cz), frame).cyl(S, STEEL, (PRIM_HALF + 0.04, cy, cz), (-PRIM_HALF - 0.04, cy, cz), R_BELT - 0.012, 16)
    run = norm((0.0, PRIM_HEAD[1] - PRIM_TAIL[1], PRIM_HEAD[0] - PRIM_TAIL[0]))
    pup = (0.0, run[2], -run[1])
    pax = ((1, 0, 0), pup, run)
    pl = math.dist(PRIM_TAIL, PRIM_HEAD)
    pmid = (0.0, (PRIM_TAIL[1] + PRIM_HEAD[1]) / 2, (PRIM_TAIL[0] + PRIM_HEAD[0]) / 2)
    for sx in (1, -1):
        frame.box(P, WHITE, add(add(pmid, mul(pup, R_BELT + 0.16)), (sx * (PRIM_HALF + 0.05), 0, 0)), (0.025, 0.18, pl / 2), pax)   # skirts
        frame.box(STRIPE, WHITE, add(add(pmid, mul(pup, R_BELT + 0.26)), (sx * (PRIM_HALF + 0.077), 0, 0)), (0.003, 0.025, pl / 2 - 0.30), pax)
    frame.box(T, WHITE, add(pmid, mul(pup, -R_BELT - 0.06)), (PRIM_HALF + 0.07, 0.02, pl / 2), pax)                                   # pan
    # v57: the cover over it, on the skirts' tops, with stiffening ribs across
    ctop = R_BELT + 0.34 + 0.0125
    frame.box(P, WHITE, add(pmid, mul(pup, ctop)), (PRIM_HALF + 0.085, 0.0125, pl / 2), pax)
    for k in range(int(pl / 0.7)):
        c = add(add(pmid, mul(run, -pl / 2 + 0.35 + k * 0.7)), mul(pup, ctop + 0.03))
        frame.box(T, WHITE, c, (PRIM_HALF + 0.085, 0.018, 0.03), pax)
    for k in range(int(pl / 0.6)):                                                                    # idler ends
        c = add(add(pmid, mul(run, -pl / 2 + 0.4 + k * 0.6)), mul(pup, R_BELT - 0.04))
        for sx in (1, -1):
            frame.cyl(S, STEEL, add(c, (sx * (PRIM_HALF + 0.075), 0, 0)), add(c, (sx * (PRIM_HALF + 0.11), 0, 0)), 0.035, 10)
    hz, hy = PRIM_HEAD
    frame.box(T, WHITE, add((0.0, hy, hz), add(mul(pup, 0.42), mul(run, 0.05))), (PRIM_HALF + 0.09, 0.025, 0.40), pax)                 # the hood's roof
    fz = hz + PRIM_HOOD_FRONT * run[2]
    frame.span(T, WHITE, (-(PRIM_HALF + 0.09), hy + PRIM_HOOD_FOOT, fz), (PRIM_HALF + 0.09, hy + 0.44, fz + 0.04))                    # its front plate
    for sx in (1, -1):
        frame.span(T, WHITE, (sx * (PRIM_HALF + 0.07) - 0.02, hy + PRIM_HOOD_FOOT + 0.10, hz - 0.35), (sx * (PRIM_HALF + 0.07) + 0.02, hy + 0.44, fz))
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
    wheels, wheel_parts, crawlers = [], [], []
    XL = XW - WW - 0.10                       # the legs' inner face
    # v49: no axles to be seen: each crawler stands on a leg of its own, a tall sleeve on a bracket off the body's
    #     side with a chrome leg out of its foot down to the crawler's slewing ring, and pivots about that leg to
    #     steer (the render script holds each crawler under its leg and turns it with its truck's steering). The
    #     trucks, the rear leg and the wheels are still the physics (hidden): the game drives and steers on two axle
    #     lines, so they stay; their parts draw only specks.
    for zc, fr in ((ZF, "f"), (ZR, "r")):
        XC = LEG_X = XW if fr == "f" else XR      # v63
        for sx in (1, -1):
            lx = sx * LEG_X
            # on the body: the bracket out from its side, the sleeve standing on it, a collar at its foot, a cap,
            # two hoses down the back of the sleeve and a red band
            frame.span(T, WHITE, (sx * (BODY_X - 0.06), FRAME_B + 0.02, zc - 0.30), (lx - sx * 0.16, FRAME_T - 0.02, zc + 0.30))
            frame.span(REDP, WHITE, (sx * (BODY_X - 0.02), FRAME_B + 0.10, zc + 0.301), (lx - sx * 0.20, FRAME_T - 0.10, zc + 0.306))
            frame.span(REDP, WHITE, (sx * (BODY_X - 0.02), FRAME_B + 0.10, zc - 0.306), (lx - sx * 0.20, FRAME_T - 0.10, zc - 0.301))
            frame.cyl(T, WHITE, (lx, LEG_SLEEVE_B, zc), (lx, LEG_SLEEVE_T, zc), 0.24, 24)
            frame.cyl(D, DARK, (lx, LEG_SLEEVE_B - 0.03, zc), (lx, LEG_SLEEVE_B + 0.06, zc), 0.27, 24)
            frame.cyl(T, WHITE, (lx, LEG_SLEEVE_T, zc), (lx, LEG_SLEEVE_T + 0.05, zc), 0.27, 24)
            frame.cyl(REDP, WHITE, (lx, LEG_SLEEVE_T - 0.25, zc), (lx, LEG_SLEEVE_T - 0.17, zc), 0.245, 24)
            for hz in (-0.12, 0.12):
                frame.cyl(D, DARK, (lx - sx * 0.20, LEG_SLEEVE_T - 0.05, zc + hz), (lx - sx * 0.20, LEG_SLEEVE_B + 0.10, zc + hz), 0.022, 8)
            x = sx * XC
            tag = fr + ("l" if sx > 0 else "r")
            # the crawler unit, a part of its own on the truck: it pivots about its leg (render script)
            # v63: the leg and its housing go up and down and turn; the crawl part under them pitches about the hubs' line
            pod = Part("pod_" + tag, (x, PIV_Y, zc), frame)
            leg = pod
            pod.cyl(S, CHROME, (x, PIV_Y + 0.06, zc), (x, PIV_Y + LEG_TUBE, zc), 0.17, 20)               # the leg
            pod.cyl(D, DARK, (x, PIV_Y + 0.08, zc), (x, PIV_Y, zc), 0.34, 24)                              # slewing ring
            pod.cyl(S, STEEL, (x, PIV_Y + 0.015, zc), (x, PIV_Y - 0.015, zc), 0.37, 24)
            pod.span(T, WHITE, (x - 0.05, PIV_Y + 0.02, zc + 0.30), (x + 0.05, PIV_Y + 0.10, zc + 0.55))   # steering lever
            pod.span(T, WHITE, (x - 0.24, TOP + 0.03, zc - 0.32), (x + 0.24, PIV_Y, zc + 0.32))          # the housing
            for ex in (1, -1):
                pod.span(REDP, WHITE, (x + ex * 0.24 - 0.004, TOP + 0.10, zc - 0.24), (x + ex * 0.24 + 0.004, PIV_Y - 0.05, zc + 0.24))
                pod.cyl(S, STEEL, (x + ex * 0.245, PIV_Y - 0.12, zc), (x + ex * 0.26, PIV_Y - 0.12, zc), 0.07, 14)   # the pivot boss
            pod = Part("crawl_" + tag, (x, HUB, zc), leg)
            Part(pod.name + "_axis", (x + 1.0, HUB, zc), pod)
            pod.span(T, WHITE, (x - IW, HUB - 0.16, zc - A), (x + IW, HUB + 0.18, zc + A))          # the track frame
            for ex in (1, -1):
                for k in range(5):
                    zb = zc - A + 0.25 + k * (2 * A - 0.50) / 4
                    pod.cyl(S, STEEL, (x + ex * IW, HUB + 0.09, zb), (x + ex * (IW + 0.015), HUB + 0.09, zb), 0.024, 8)
            for k in range(4):                                                                          # bottom rollers
                zb = zc - A + 0.35 + k * (2 * A - 0.70) / 3
                pod.cyl(D, DARK, (x - IW + 0.01, HUB - RP + 0.11, zb), (x + IW - 0.01, HUB - RP + 0.11, zb), 0.075, 12)
            pod.cyl(D, DARK, (x - IW + 0.03, TOP - 0.10, zc), (x + IW - 0.03, TOP - 0.10, zc), 0.065, 12)         # a top roller
            for ez in (1, -1):                                                                          # the fenders
                rf, n_arc = RP + 0.15, 8
                for j in range(n_arc):
                    a0 = math.radians(12 + 88 * j / n_arc)
                    a1 = math.radians(12 + 88 * (j + 1) / n_arc)
                    am = (a0 + a1) / 2
                    rdir = (0.0, math.sin(am), ez * math.cos(am))
                    tdir = (0.0, -rdir[2], rdir[1])
                    c = (x, HUB + rf * math.sin(am), zc + ez * A + ez * rf * math.cos(am))
                    pod.box(REDP, WHITE, c, (TW + 0.06, 0.012, rf * math.sin((a1 - a0) / 2) + 0.004), ((1, 0, 0), rdir, tdir))
                    for ex in (1, -1):                                                                  # its rolled edges
                        pod.box(D, DARK, add(c, (ex * (TW + 0.06), 0.0, 0.0)), (0.008, 0.03, rf * math.sin((a1 - a0) / 2) + 0.004),
                               ((1, 0, 0), rdir, tdir))
                pod.span(REDP, WHITE, (x - TW - 0.06, HUB + rf * 0.98, zc + ez * A - 0.02 * ez - 0.10),
                        (x + TW + 0.06, HUB + rf * 0.98 + 0.02, zc + ez * A + 0.10))                    # its top, meeting the housing
            for e, ez in ((0, 1), (1, -1)):                                                             # the end wheels
                wc = (x, HUB, zc + ez * A)
                cw = Part("cwheel_%s_%d" % (tag, e), wc, pod)
                Part(cw.name + "_axis", add(wc, (1.0, 0.0, 0.0)), cw)
                cw.cyl(D, DARK, (x - IW + 0.01, HUB, wc[2]), (x + IW - 0.01, HUB, wc[2]), RP - 0.06, 22)
                cw.cyl(S, STEEL, (x - IW - 0.005, HUB, wc[2]), (x + IW + 0.005, HUB, wc[2]), 0.09, 14)
                for k in range(8):                                                                      # its spokes' holes
                    a = 2 * math.pi * k / 8
                    for ex in (1, -1):
                        q = (x + ex * (IW - 0.009), HUB + 0.16 * math.sin(a), wc[2] + 0.16 * math.cos(a))
                        cw.cyl(S, STEEL, q, add(q, (ex * 0.004, 0.0, 0.0)), 0.035, 8)
                if ez < 0:                                                                              # the sprocket's teeth
                    for k in range(11):
                        a = 2 * math.pi * k / 11
                        rdir = (0.0, math.sin(a), math.cos(a))
                        cw.box(D, DARK, add(wc, mul(rdir, RP - 0.04)), (0.05, 0.035, 0.03), ((1, 0, 0), rdir, (0.0, -rdir[2], rdir[1])))
            shoes = []
            for i in range(SHOES):                                                                     # the shoes
                s0 = POD_LOOP * i / SHOES
                (py, pz), (dy, dz) = pod_loop_at(zc, s0)
                p = (x, py, pz)
                o = (0.0, -dz, dy)                     # out of the loop
                sh = Part("shoe_%s_%02d" % (tag, i), p, pod)
                Part(sh.name + "_axis", add(p, (1.0, 0.0, 0.0)), sh)
                zax = (0.0, -o[2], o[1])
                sh.box(PAD, WHITE, add(p, mul(o, 0.015)), (TW, 0.015, PITCH * 0.46), ((1, 0, 0), o, zax))
                sh.box(D, DARK, add(p, mul(o, 0.045)), (TW - 0.01, 0.015, 0.018), ((1, 0, 0), o, zax))  # the grouser
                sh.box(S, STEEL, add(p, mul(o, -0.02)), (0.06, 0.02, PITCH * 0.30), ((1, 0, 0), o, zax))  # its guide lug
                shoes.append(s0)
            crawlers.append((tag, x, zc, shoes))
    # v47: the road wheels the rig draws, a tiny pin at each station's hub, so the game draws no wheels of its own (as
    # the RM250's axle pins); v63: in the order of the item's [[wheel]] rows
    for tag, x, zc in CORNERS:
        for _, dz, _, _ in STATIONS:
            hp = (x, HUB, zc + dz)
            w = Part("hubpin_%d" % len(wheels), hp)
            w.cyl(D, DARK, add(hp, (-0.003, 0, 0)), add(hp, (0.003, 0, 0)), 0.003, 6)
            wheels.append(w.name)
            wheel_parts.append(w)
    # --- the discharge conveyor, drawn only (no body: it would ride up on a truck's bed): a slew part about the
    #     pivot's upright, and the conveyor under it about the pivot's cross axis, as modelled CONV_P0 over level
    # v14: the conveyor is two real bodies (slew, boom) on two hinges, so the kit belt on the boom pours where it points
    slew = Part("conv_slew", PIVOT)
    slew.cyl(T, WHITE, add(PIVOT, (0, 0.05, 0)), add(PIVOT, (0, 0.20, 0)), 0.36, 18)
    for sx in (1, -1):
        slew.span(T, WHITE, (sx * 0.70 - 0.05, PIVOT[1] + 0.05, PIVOT[2] - 0.25), (sx * 0.70 + 0.05, PIVOT[1] + 0.45, PIVOT[2] + 0.25))
    boom = Part("conv_boom", PIVOT)
    p0 = math.radians(CONV_P0)
    # v47: the conveyor's line is curved (conv_at): a long member is laid in short pieces along it
    at = conv_at
    ph = p0 - math.radians(CONV_BEND_DEG)            # the head's run over level

    def run_box(mat, col, s0, s1, up, x, hx, hu, step=0.45):
        n = max(1, int(math.ceil((s1 - s0) / step)))
        for i in range(n):
            a, b = s0 + (s1 - s0) * i / n, s0 + (s1 - s0) * (i + 1) / n
            boom.box(mat, col, at((a + b) / 2, up, x), (hx, hu, (b - a) / 2 + 0.012), conv_axes((a + b) / 2))

    def run_cyl(mat, col, s0, s1, up, x, r, sides, step=0.45):
        n = max(1, int(math.ceil((s1 - s0) / step)))
        for i in range(n):
            boom.cyl(mat, col, at(s0 + (s1 - s0) * i / n, up, x), at(s0 + (s1 - s0) * (i + 1) / n, up, x), r, sides)
    mid = CONV_L / 2 + 0.10
    CH = BELT_HALF + 0.08
    # v16: an open trough, so the load shows on the belt: a skirt each side over the belt's edges, a pan under the
    # return run, and the side posts
    for sx in (1, -1):
        run_box(P, WHITE, 0.0, CONV_L + 0.10, 0.31, sx * (BELT_HALF + 0.05), 0.025, 0.21)                   # skirt
        run_box(STRIPE, WHITE, 0.40, CONV_L - 0.20, 0.40, sx * (BELT_HALF + 0.077), 0.003, 0.03)
    run_box(T, WHITE, 0.0, CONV_L + 0.10, -0.08, 0.0, CH + 0.02, 0.025)                                        # pan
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
                        boom.box(D, DARK, at((s0 + s1) / 2, up, xo), (0.005, px / 2, (s1 - s0) / 2), conv_axes((s0 + s1) / 2))
                        c0 = None
    for k in range(int(CONV_L / 1.2)):                                                          # the side posts
        s = 0.7 + k * 1.2
        for sx in (1, -1):
            boom.box(T, WHITE, at(s, 0.21, sx * (BELT_HALF + 0.09)), (0.03, 0.31, 0.03), conv_axes(s))
    # v14: the kit belt's loop, pulleys and segments (inside the cover; the head pulley shows in the open head)
    tail_c, head_c = at(TAIL_S, BELT_UP), at(CONV_L, BELT_UP)
    lpts = conv_loop()                                                                          # v47: over the curve
    for nm, c in (("load_tail", tail_c), ("load_head", head_c)):
        Part(nm, c, boom).cyl(S, STEEL, (BELT_HALF + 0.04, c[1], c[2]), (-BELT_HALF - 0.04, c[1], c[2]), R_BELT - 0.012, 16)
    load_len = loop_length(lpts)
    load_n = int(round(load_len / 0.10))
    for i in range(load_n):
        z, y = loop_at(lpts, load_len * i / load_n)
        Part("lbelt_%03d" % i, (0.0, y, z), boom).span(R, RUBBER, (-BELT_HALF, y - 0.01, z - 0.048), (BELT_HALF, y + 0.01, z + 0.048))
    boom.box(T, WHITE, at(0.60, 0.55, 0.0), (CH + 0.05, 0.22, 0.50), conv_axes(0.60))           # the foot's hopper
    run_box(T, WHITE, 0.70, CONV_L - 0.50, -0.30, 0.0, 0.06, 0.06)                              # the truss's lower chord
    for k in range(7):                                                                          # and its struts up to the frame
        s = 1.0 + k * (CONV_L - 2.0) / 6
        _, un, dn = conv_axes(s)
        lean = norm(add(un, mul(dn, 0.5 if k % 2 else -0.5)))
        boom.box(T, WHITE, at(s, -0.13, 0.0), (0.035, 0.19, 0.035), ((1, 0, 0), lean, norm(cross((1, 0, 0), lean))))
    # v16: the deflector hood over the head: a roof along the belt and a front plate hanging straight down ahead of
    # the head pulley, with cheeks either side, so the load drops off the head instead of being thrown (v43: back)
    hc = at(CONV_L, BELT_UP)
    boom.box(T, WHITE, at(CONV_L + 0.05, 0.64, 0.0), (CH + 0.04, 0.025, 0.50), conv_axes(CONV_L))   # roof
    fz = hc[2] + DEFLECT_FRONT * math.cos(ph)
    boom.span(T, WHITE, (-(CH + 0.04), hc[1] + DEFLECT_FOOT, fz), (CH + 0.04, hc[1] + 0.62 + DEFLECT_FRONT * math.sin(ph), fz + 0.05))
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
    for sx in (-1,):                                   # v67: the right seat; the driver's is driver_place's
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
        run_cyl(D, DARK, 0.8, CONV_L - 0.30, -0.38, xo, 0.02, 8)
    for k in range(8):
        s = 1.0 + k * (CONV_L - 1.6) / 7
        boom.box(S, STEEL, at(s, -0.38, 0.0), (0.13, 0.035, 0.02), conv_axes(s))
    boom.box(D, DARK, at(CONV_L - 0.05, -0.12, 0.0), (BELT_HALF, 0.02, 0.06), conv_axes(CONV_L))
    boom.span("lamp", LAMP, sub(at(CONV_L - 1.5, 0.45, CH + 0.05), (0.02, 0.05, 0.10)), add(at(CONV_L - 1.5, 0.45, CH + 0.05), (0.02, 0.05, 0.10)))
    for sx in (1, -1):
        boom.cyl(S, CHROME, at(0.10, BELT_UP, sx * (BELT_HALF + 0.10)), at(0.90, BELT_UP, sx * (BELT_HALF + 0.10)), 0.018, 8)
        boom.box(S, STEEL, at(0.90, BELT_UP, sx * (BELT_HALF + 0.10)), (0.04, 0.05, 0.03), conv_axes(0.90))
    roots += [slew, boom] + wheel_parts
    return roots, dict(load=(lpts, load_len, load_n), prim=(ppts, prim_len, prim_n), tow=tow, wheels=wheels, crawlers=crawlers)


# ---------------------------------------------------------------------------------------------------------------
# The item file
def gear_toml():
    """v63: the four corners: a leg (a slide the step script asks), a steering pivot on it, a pitch pin that turns free as
    the ground asks, and the track's stations."""
    sag = 9.81 / (2 * math.pi * TYRE_FREQ) ** 2
    out = ["# v63: the crawlers, each on its own: a height leg, a steering pivot, a pitch pin and a track (see the step script's",
           "# level for the legs). What each pair makes of the Steer control is the step script's, by the steering mode."]
    first = None
    for tag, x, zc in CORNERS:
        front = tag[0] == "f"
        out += ["", "[[value]]", 'name = "leg_%s"' % tag,
                "", "[[frame]]", 'name = "lift_%s"' % tag, 'parent = "hull"', "at = [%.3f, %.3f, %.3f]" % (x, PIV_Y, zc),
                "slide = { axis = [0, 1, 0], min = -%.2f, max = %.2f }" % (LEG_DOWN, LEG_UP), 'ask = "leg_%s.value"' % tag, "rate = 0.5",
                "", "[[frame]]", 'name = "steer_%s"' % tag, 'parent = "lift_%s"' % tag, "at = [%.3f, %.3f, %.3f]" % (x, PIV_Y, zc),
                "turn = { axis = [0, %d, 0], min_deg = -%d, max_deg = %d }" % ((1, STEER_F, STEER_F) if front else (1, STEER_R, STEER_R)),
                'ask = "%s.value"' % ("steer_front" if front else "steer_rear"), "rate = 20",
                "", "[[frame]]", 'name = "pitch_%s"' % tag, 'parent = "steer_%s"' % tag, "at = [%.3f, %.3f, %.3f]" % (x, HUB, zc),
                "turn = { axis = [1, 0, 0], min_deg = -15, max_deg = 15 }", "free = { rate = 1.0, friction = 0.03 }"]
        for name, dz, r, shoe in STATIONS:
            w = "%s_%s" % (tag, name)
            raised = shoe is None
            out += ["", "[[wheel]]", 'name = "%s"' % w]
            like = None if first is None else "%s_%s" % (CORNERS[0][0], name)
            if like:
                out += ['like = "%s"' % like]
            out += ['on = "pitch_%s"' % tag, "at = [%.3f, %.4f, %.3f]" % (x, HUB + STRUT[1] - (0 if raised else sag), zc + dz)]
            if like is None:
                out += ["strut = { travel = [%.2f, %.2f], freq = %.1f, damping = 0.8 }" % (STRUT + (TYRE_FREQ,)), "radius = %.2f" % r,
                        "width = %.2f" % (2 * TW), "mass = 400", "friction = 3.0", "keyed = 1.0", "tyre_pressure = 900", "shear_gain = 1.0",
                        "ride_damping = 0.8", "rolling_resistance = 0.03", "compact_depth = 0.3", "wear = 2"]
                if shoe:
                    out += ["flat_length = %.3f" % shoe]
        out += ["", "[[track]]", 'name = "track_%s"' % tag]
        if first:
            out += ['like = "track_fl"']
        out += ["path = [%s]" % ", ".join('"%s_%s"' % (tag, s[0]) for s in STATIONS)]
        if not first:
            out += ["inertia = 300", "damping = 0.5", "longitudinal_friction = 5.0", "lateral_friction = 1.3"]
        first = tag
    return "\n".join(out) + "\n"


def drive_toml():
    ratio = 1900 * 2 * math.pi / 60 * STATION_R / TRACK_TOP
    tracks = ", ".join('"track_%s"' % c[0] for c in CORNERS)
    return f'''# v63: how hard the brake holds the standing machine (step script), the engine's revs, and where each pair of
# crawlers is steered (v65: by the steering mode: all, front, rear or crab)
[[value]]
name = "hold_brake"

[[value]]
name = "revs"

[[value]]
name = "steer_front"

[[value]]
name = "steer_rear"

[[motor]]
name = "hydrostat"
engine = "engine"
out = "main"
throttle = "pedal.value"
torque = {TRACK_PUSH * STATION_R / ratio:.0f}
torque_curve = [1.0, 1.0, 1.0]
inertia = 0.1

[[diff]]
name = "front_rear"
in = "main"
out = ["front_line", "rear_line"]
ratio = {ratio:.3f}
limited_slip = 1.3

[[diff]]
name = "front_tracks"
in = "front_line"
out = ["track_fl", "track_fr"]
limited_slip = 3.0

[[diff]]
name = "rear_tracks"
in = "rear_line"
out = ["track_rl", "track_rr"]
limited_slip = 3.0

[[brake]]
name = "service"
on = [{tracks}]
torque = 45000
ask = "brake.value"

[[brake]]
name = "standing"
on = [{tracks}]
torque = 45000
ask = "hold_brake.value"
unseated = 0
'''


def item_toml(info):
    DO = DRUM_O
    tows = "\n".join(
        '[[recovery]]\nbody = "hull"\nside = "%s"\nat = [%.3f, %.3f, %.3f]\nthrough = [1.0, 0.0, 0.0]\nface = [0.0, 0.0, %.1f]\ndrawn = false\nname = "clevis"\n'
        % ("front" if z > 0 else "rear", x, y, z, 1.0 if z > 0 else -1.0) for (x, y, z) in info["tow"])
    def span_shape(lo, hi):
        return "{ box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f] }" % tuple(
            [abs(b - a) / 2 for a, b in zip(lo, hi)] + [(a + b) / 2 for a, b in zip(lo, hi)])
    hull_shapes = [
        span_shape((-BODY_X + 0.10, FRAME_B, BODY_ZR), (BODY_X - 0.10, FRAME_T, PRIM_CLEAR_Z)),    # the chassis (v46: to the channel)
        span_shape((-BODY_X, FRAME_T, BODY_ZR), (BODY_X, G + 3.20, -1.40)),                      # the engine house
    ]
    # v46: forward of PRIM_CLEAR_Z the chassis and the front body are a box each side of the primary conveyor's channel
    for sx in (1, -1):
        hull_shapes += [
            span_shape((sx * PRIM_CHANNEL, FRAME_B, PRIM_CLEAR_Z), (sx * (BODY_X - 0.10), FRAME_T, BODY_ZF)),
            span_shape((sx * PRIM_CHANNEL, FRAME_T, 1.75), (sx * BODY_X, G + 2.55, BODY_ZF)),
        ]
    hull_shapes += [
        span_shape((-1.50, ROOF - 0.14, -1.55), (1.50, ROOF, 1.85)),                             # the canopy
        span_shape((-0.55, PIVOT[1] - 0.25, BODY_ZF - 0.10), (0.55, FRAME_T, PIVOT[2] + 0.15)),  # the conveyor's mount
    ]
    # v47: the transfer hopper under the primary's head: a floor on the mount's top, cheeks, a back and a front under
    # the head's hood plate, meeting only loose material, so what the primary lets go of lands and rests in the
    # transfer intake's box and is taken (v46's fell through the mount to the ground beside it)
    def grain_shape(lo, hi):
        # v48: grains only by their height (the game refused v47: a body's boxes all meet the ground or none do)
        return span_shape(lo, hi)[:-2] + ", grains = true }"
    hz0, hz1 = TRANSFER_Z
    fb, w = FRAME_T - TRANSFER_FLOOR, TRANSFER_WALL
    hull_shapes += [
        grain_shape((-TRANSFER_X - w, fb, hz0 - w), (TRANSFER_X + w, FRAME_T, hz1 + w)),                   # floor
        grain_shape((TRANSFER_X, fb, hz0 - w), (TRANSFER_X + w, TRANSFER_TOP, hz1 + w)),                   # cheeks
        grain_shape((-TRANSFER_X - w, fb, hz0 - w), (-TRANSFER_X, TRANSFER_TOP, hz1 + w)),
        grain_shape((-TRANSFER_X, fb, hz0 - w), (TRANSFER_X, FRAME_T + 0.45, hz0)),                       # back
        grain_shape((-TRANSFER_X, fb, hz1), (TRANSFER_X, TRANSFER_TOP, hz1 + w)),                         # front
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
    boom_com = conv_at(CONV_L / 2)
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
# bottom (v61: which follows the game's grade hold, or the level the grade lock took, when either is on). What it takes goes up the front discharge conveyor:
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
belt_fill = {{ value = 0.35, min = 0.05, max = 1.0 }}         # v54: the share of the belts' rated load the cut speed is held to (they carry less than rated)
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
color = [0.93, 0.62, 0.10]           # v48: the Big Dig orange (as Oreo's tracked trommel), was light grey-white
trim = [0.20, 0.21, 0.23]            # v48: its dark grey trim, the chassis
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
stripe = [0.20, 0.21, 0.23]          # v48: the pinstripes in the trim's grey (orange on the orange body would not show)
red = [0.80, 0.12, 0.08]             # crawler plates and chevron boards
pick = [0.95, 0.45, 0.10]            # the picks' carbide tips
pad = [0.17, 0.17, 0.18]             # v46: the crawlers' steel shoes

[[body]]
name = "hull"
part = "frame"
mass = 52000                         # v63: the axles' and the rear leg's 22 t too, the crawlers being frames, which weigh nothing (66 t in all)
center_of_mass = [0.0, 0.05, -0.15]  # v21: over the drum, so its push up lifts the machine level rather than pitching the nose up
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
  {{ box = [0.050, 0.020, 0.050], at = [0.0, {G + 0.020:.3f}, {DO[2]:.3f}], ground = false }},   # v61: the grade hold's edge, at the teeth's tips (meets no ground, cuts nothing)
]

# v14: the milled ground lying loose in front of the teeth, taken up onto the loading conveyor (hard ground as its fines).
[[intake]]
name = "drum"
body = "drum_unit"
at = [0.0, {G + 0.40:.3f}, {DO[2] + 0.60:.3f}]
half = [{HALF_CUT + 0.05:.2f}, 0.800, 0.900]   # v26: up 1.2 m and 1.5 m ahead of the drum, the whole pile the teeth push up
rate = 5000                          # v26: the kit's most (800 choked at a full-depth cut)
onto = "load"                        # v57: straight onto the discharge conveyor (the hopper at the nose choked); the primary runs empty under its cover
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
area = 0.60                          # v55: twice the primary's, so the transfer at the nose never backs up
rider_lift = 0.05
hood = {{ front = {DEFLECT_FRONT:.2f}, foot = {DEFLECT_FOOT:.2f} }}     # the deflector: the load is let go at its foot
drop = 0.3

# v46: the primary conveyor (the kit's belt, on the hull): the drum intake lays the cut on it, it climbs the channel
# down the hull's middle and over the nose, and lets the load go at its hood's foot, over the discharge conveyor's
# foot. As fast and as deep as the discharge belt, and run with it, so it never brings more than that can take.
[[belt]]
name = "primary"
body = "hull"
loop = "primary"
speed = 10.0
area = 0.30
rider_lift = 0.05
hood = {{ front = {PRIM_HOOD_FRONT:.2f}, foot = {PRIM_HOOD_FOOT:.2f} }}
drop = 0.2

# v47: the intake on the hull, over the transfer hopper's floor, so what lands there rests in it and is taken
# v46: the transfer: the discharge conveyor's foot takes whatever the primary lets go of round its head and lays it
# on the discharge belt. On the boom, so it swings with it; about the slewing pivot, so it is under the head at any
# swing; over the discharge belt's own tail, so it never takes back what that belt already carries.
[[intake]]
name = "transfer"
body = "hull"
at = [0.0, {(FRAME_T - 0.02 + TRANSFER_TOP) / 2:.3f}, {(TRANSFER_Z[0] + TRANSFER_Z[1]) / 2:.3f}]
half = [{TRANSFER_X:.3f}, {(TRANSFER_TOP - FRAME_T + 0.02) / 2:.3f}, {(TRANSFER_Z[1] - TRANSFER_Z[0]) / 2:.3f}]
rate = 5000
onto = "load"

# v63: for the dashboard, set by the step script: the conveyor's belt speed, m/s, 20 more while the conveyor is full or
# the machine runs ahead of it, and 40 more while milling is switched on (v65: a hidden dial's before).
[[value]]
name = "dash_belt"

{gear_toml()}
# v61: the game's grade hold on the drum's teeth: its grade keys, seat rows (hold, lock, offset, area) and AUTO line. The
# step script moves the drum to the held surface, and leans the machine to its side slope with the rear axle.
[[grade_hold]]
name = "hold"
body = "hull"
edge = {{ body = "drum_unit", across = [1.0, 0.0, 0.0], width = 3.8 }}
engine = "engine"
step = 0.02
offset_max = 1.0

# v61: 1 while the drum follows a held grade or level, for the dashboard's blue lamp
[[value]]
name = "grade_on"

[[engine]]
name = "engine"
seat = "cab"
start_s = 1.0
idle_rpm = 800
rated_rpm = 1900
revs = "revs.value"                  # v63: set by the step script (the 900 kW is its law too, see drive)
revs_s = 0.5

[[pump]]
name = "pump"
engine = "engine"

# v63: the drive's law is the step script's: a speed hold that pushes the tracks up to the range's speed and holds them
# back again, with the engine's 900 kW shared out over the speed, and a brake that keeps the machine standing.
# v62: 1 while cruise drives, for its line on the seat card
[[value]]
name = "cruise_on"

[[value]]
name = "pedal"

{drive_toml()}
[[seat]]
name = "cab"
body = "hull"
eye = [0.95, {DECK + 1.65:.2f}, 0.80]
spring = {{ hz = 1.6, damping = 0.35, travel = 0.02 }}
part = "cab_seat_sprung"
fov_deg = 80
chase_focus = {{ body = "hull", at = [0.0, 0.0, 1.5], up = 2.0 }}

# v67: the player's own character in the seat, drawn on every player's game: hands on the joysticks, feet on the pads
[[driver]]
seat = "cab"
clip = "Drive_Excavator"
on = "cab_seat_sprung"
hands = [{{ part = "cab_stick_l", mark = "grip" }}, {{ part = "cab_stick_r", mark = "grip" }}]
feet = [{{ part = "cab_foot_l", mark = "pad" }}, {{ part = "cab_foot_r", mark = "pad" }}]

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
name = "steer_mode"
label = "Steering: all, front, rear, crab"
kind = "press"
key = "K"

[[control]]
name = "brake"
label = "Brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.97, 0.98, 0.99, 1.0]  # v28: the step script's ranges 1 to 4 (the drive itself runs at its full range in each)
start = 3                            # v55: a new planer starts in Range 4, transport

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
label = "Grade lock"
shows = "grade_lock.value"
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
label = "Cruise"
shows = "cruise_on.value"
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
    out = ["# v47: the road wheels are tiny pins at the stations' hubs (so the game draws no wheels of its own); the machine is",
           "# drawn on crawler units, run by the render script.", ""]
    for i, name in enumerate(info["wheels"]):
        out += ["[[road_wheel]]", 'part = "%s"' % name, "wheel = %d" % i, ""]
    # v14: the loading conveyor's kit belt, its points [z, y, 0] in the model's frame at the drawn pose
    lpts, llen, ln = info["load"]
    at = conv_at                                    # v47: along the curved line, its idlers square to it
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
    # v46: the primary conveyor's kit belt, on the hull, its points [z, y, 0] in the model's frame
    ppts, plen, pn = info["prim"]
    out += ["[loop.primary]", 'parts = ["frame"]', "points = [" + ", ".join("[%.5f, %.5f, 0]" % q for q in ppts) + "]",
            "length = %.6f" % plen, "segments = %d" % pn, "thickness = 0.0200", "width = %.4f" % (2 * PRIM_HALF), ""]
    for i in range(pn):
        out += ["[[primary_segment]]", 'node = "pbelt_%03d"' % i, "index = %d" % i, ""]
    run = norm((0.0, PRIM_HEAD[1] - PRIM_TAIL[1], PRIM_HEAD[0] - PRIM_TAIL[0]))
    pup = (0.0, run[2], -run[1])
    pl = math.dist(PRIM_TAIL, PRIM_HEAD)
    tail3 = (0.0, PRIM_TAIL[1], PRIM_TAIL[0])
    sup = [(tail3, R_BELT, "plain")]
    s_ = 0.8
    while s_ < pl - 0.5:
        sup.append((add(add(tail3, mul(run, s_)), mul(pup, R_BELT - 0.07)), 0.07, "idler"))
        s_ += 1.0
    sup.append(((0.0, PRIM_HEAD[1], PRIM_HEAD[0]), R_BELT, "drive"))
    for c, r, kind in sup:
        out += ["[[primary_support]]", "z = %.5f" % c[2], "y = %.5f" % c[1], "r = %.5f" % r, 'kind = "%s"' % kind, ""]
    for node in ("prim_tail", "prim_head"):
        out += ["[[primary_pulley]]", 'node = "%s"' % node, "radius_m = %.4f" % R_BELT, ""]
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
-- road mix, dirt). v61: on a held grade (the game's grade hold, or the level G took) the drum itself stands at it
-- and the machine leans to its side slope. Each cell is cut once as the drum passes (terrain.height lags its edits by some ticks).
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
local BEND_S, BEND_R, BEND_DEG = {CONV_BEND_S:.3f}, {CONV_BEND_R:.3f}, {CONV_BEND_DEG:.2f}   -- v47: the conveyor's curve
local CHUTE_FROM = {{ {G + 0.75:.3f}, {DRUM_O[2] + 1.55:.3f} }}   -- v50: the hidden chutes, y and z (see belt)
local CHUTE_TO = {{ {G + 0.55:.3f}, {DRUM_O[2] + 0.85:.3f} }}
local BELT_AREA = 0.30                 -- v26: the belt's load cross-section, m2
local FRONT_X, REAR_X = {XW:.3f}, {XR:.3f}      -- v63: the crawlers' lines
local LEG_UP, LEG_DOWN = {LEG_UP:.2f}, {LEG_DOWN:.2f}
local FRONT_LOCK, REAR_LOCK = {STEER_F}, {STEER_R}
local steerMode = 1                    -- v65: 1 all four, 2 front, 3 rear, 4 crab
'''

STEP = r'''local CELL = 0.25                      -- the game's ground grid
local ONE_CELL = 0.13                  -- a dig radius that reaches one cell alone: the exact amount, no soft edge
local DONE_CAP = 3000
local QUEUE_CAP = 160                  -- cells waiting to be cut at most (about nine drum widths): past it the drum
                                       -- takes no more till the conveyor catches up, and the driver is told to slow down
local tooFast = 0                      -- seconds left of the SLOW DOWN warning

local hull = machine.body("hull")
local drumRam = machine.ram("drum_ram")
local dashBelt = machine.value("dash_belt")
local hasTerrain = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil
-- v52: the crusher_rocks code mod is not used, even where loaded: its slots kept pouring with everything stopped.
local hasBelt = false
-- v14: the kit's own conveyor and cutting drum. The teeth cut soft ground loose and the drum intake lays it on the kit
-- belt. Hard ground (below) the script cuts ahead of and under the drum, all but the last LEAVE of it ahead, which the
-- chisels are left to try; once they are seen to cut a hard material it is left to them as well.
local loadBelt = machine.belt("load")
local primaryBelt = machine.belt("primary")       -- v46: the primary conveyor, from the drum to the discharge belt
local wasBeltStopped = false
local movingWait = 0
local intakePaused = false
local beltStopped = false
local wasOnBelt = false
local clearWait = 0          -- v53: seconds the belts still run after B, to empty into the truck
local CLEAR_S = 8.0
local wasTransport = false
local drumIntake = machine.intake("drum")
local transferIntake = machine.intake("transfer")  -- v46: the primary's head onto the discharge belt
local drumBody = machine.body("drum_unit")
-- v22: the hammering tooth bars and their rams, and the bodies whose teeth meet the ground
local banks = { machine.body("bank_a"), machine.body("bank_b") }
local strikers = { machine.ram("striker_a"), machine.ram("striker_b") }
local toothBodies = { drumBody, banks[1], banks[2] }
local spanA, spanB = { 1, -1 }, { 1, -1 }      -- each bar's travel since the last log line, for the log
local HARD = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }
local LEAVE = 0.03
local BANDS = {
    { dz = 0.55, leave = LEAVE, hardOnly = true },    -- ahead of the teeth: hard ground cut to LEAVE over the drum
    { dz = 0.25, leave = 0, hardOnly = true },        -- under the drum's front and bottom: hard ground cut right down
    { dz = 0.0, leave = 0, hardOnly = true },
    { dz = -0.45, leave = 0, hardOnly = true },       -- behind it (v55: left to the teeth too, nothing heaped)
}
local TRUST_YIELDS = 20     -- yields on a hard material before the script leaves it to the chisels
local teethSeen = {}
local teethCut = { asphalt = true, concrete = true, rock = true, quartz = true, ice = true }  -- v53: the chisels cut it all, so it all goes up the belts
local teethYields = {}       -- yields seen on each hard material
local contactWait = 0
local diagLeft = 6          -- v15: the first cells' ground calls, logged
local datumLogged = false

local done, old, doneCount = {}, {}, 0
local queue, qHead, qTail = {}, 1, 0
local held = 0              -- m3 of loose millings waiting for the belt (or the pile)
local lastMilledId: number? = nil
local gravelId: number? = nil
local milledM3, pouredM3 = 0, 0
local cells, concreteCells = 0, 0
local slot: number? = nil
local slotWait = 0
local dropWait = 0
local wasMilling, wasOn = false, false
local lockOn, lockY = false, 0
-- v61: what the drum follows in place of its depth under the wheels: the game's grade hold, or the level G took. err is
-- how far the drum must rise to stand on it, lean how far its left side stands too high (degrees); nil: neither is on.
local grade = { hold = machine.grade("hold"), lamp = machine.value("grade_on"), engaged = false, wait = false, err = nil :: number?,
    lean = nil :: number?, smooth = 0, deep = 0, short = 0, steep = 0, now = 0, said = {} }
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

-- v47: a point along the conveyor's curved line and up off it, as (a, b) along the foot's line and its up
local function conveyorLocal(along: number, up: number): (number, number)
    local th, a, b = 0, along, 0
    if along > BEND_S then
        local t = math.min(along - BEND_S, BEND_R * math.rad(BEND_DEG))
        th = t / BEND_R
        a, b = BEND_S + BEND_R * math.sin(th), -BEND_R * (1 - math.cos(th))
        local rest = along - BEND_S - t
        a += rest * math.cos(th)
        b -= rest * math.sin(th)
    end
    return a + up * math.sin(th), b + up * math.cos(th)
end

local function conveyorPoint(along: number, up: number)
    local dx, dy, dz, ux, uy, uz = conveyorAxes()
    local a, b = conveyorLocal(along, up)
    return toWorld(PIVOT[1] + dx * a + ux * b, PIVOT[2] + dy * a + uy * b, PIVOT[3] + dz * a + uz * b)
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
            local y = midY + band.leave            -- v61: the drum itself stands at the held grade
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

-- v50: with the kit's belts the code mod's lanes are three short hidden chutes ahead of the drum, laying what the script
-- milled in the drum intake's box, so everything rides the kit belts. Points in the hull's frame, +z forward.
-- v60: sections stand in do blocks, their functions named ahead: Luau allows a script 200 locals at a time.
local belt
do
local LANE_HALF = 0.14
local CHUTE_X = { -1.20, 0.0, 1.20 }
local CHUTE_SPEED = 2.0
local CHUTE_LAND_S0, CHUTE_LAND_S1 = 0.05, 0.35
function belt(dt: number, run: boolean)
    local speed = if machine.running() and run then CHUTE_SPEED else 0
    local waitingAll = 0
    for k, across in CHUTE_X do
        local fx, fy, fz = toWorld(across, CHUTE_FROM[1], CHUTE_FROM[2])
        local tx, ty, tz = toWorld(across, CHUTE_TO[1], CHUTE_TO[2])
        local ux, uy, uz = toWorld(across, CHUTE_FROM[1] + 1.0, CHUTE_FROM[2])
        ux, uy, uz = ux - fx, uy - fy, uz - fz
        -- each lane takes from the largest lot waiting, as itself (or as gravel where the belt has no such material)
        local lot, id, most = biggestLot()
        local give = if id ~= nil and speed > 0 then math.min(most / (#CHUTE_X - k + 1), 0.5) else 0
        local ok, taken, _, waiting, poured = pcall(crusher_rocks.belt, slot, k - 1, fx, fy, fz, tx, ty, tz, ux, uy, uz, LANE_HALF, speed, dt, 1,
            if give > 0 then id else -1, give, CHUTE_LAND_S0, CHUTE_LAND_S1, (fx + tx) / 2, (fy + ty) / 2, (fz + tz) / 2)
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
local pulse
do
local PULSE_HZ, PULSE_AMP, PULSE_RATE = 8, 0.020, 1.9
local phase, pulseGain = 0, 0
function pulse(dt: number, active: boolean)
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
end

-- v22: the drum's down-feed. While milling, the driver's lower is slowed as the drum ram's load climbs and stopped
-- where it nears the relief or the machine's nose starts to lift; a lift past LIFT_RAISE raises the drum a touch.
-- The nose is the hull's pitch over a baseline that follows the ground's slope over several seconds.
local pitchF: number? = nil       -- v23: the pitch averaged over about half a second, so a bounce is not a lift
local feedState = "driver"
local feedPeakLoad, feedPeakNose = 0, 0
local bounceMax = 0             -- v24: the hull's fastest up or down speed since the last log line
local cutDepth: number? = nil
local feedDrum
local rollF: number? = nil        -- the hull's lean, smoothed, above zero: the left side is high
-- v63: the crawlers' legs. rear: how high the rear pair stands (m, under 0 let down), tilt and front: half the difference
-- of the rear and of the front pair, above zero the left crawler up, which lets the machine's left side down
-- v65: ahead: how far the front pair as a whole has moved, once the rear one is at its end; nose: rear less ahead, what
-- the machine's pitch takes; slope: the held grade's own along the travel, degrees
local level = { raise = 0, height = nil :: number?, rear = 0, tilt = 0, front = 0, ahead = 0, nose = 0, slope = nil :: number?, run = 0, lastY = nil :: number?, full = false, pitch = nil :: number?, lean = nil :: number?, state = "home" }
do
local LIFT_SLOW, LIFT_STOP, LIFT_RAISE = 0.3, 0.6, 1.2       -- degrees of nose-up over the baseline
local pitchBase: number? = nil
local depthShowWait = 0
local DEPTH_MAX, DEPTH_RATE = 0.35, 0.05     -- m, m/s while Up / Down is held
local function hullPitch(): number
    local f = hull:forward()
    return math.deg(math.asin(math.clamp(f.y, -1, 1)))
end
function grade.warn(key: string, text: string)
    if not machine.occupied() or grade.now - (grade.said[key] or -100) < 10 then return end
    grade.said[key] = grade.now
    machine.toast(text)
    log(text)
end

-- v61: reads the grade hold and G once a tick. The later of the two picked is the one followed; a hand on Up / Down lets
-- either go and the drum keeps the depth it stands at.
function grade.follow(dt: number, cutMode: boolean)
    grade.now += dt
    local lift = machine.joint("drum_lift")
    local lever = machine.lever("grade_lock") >= 0.5
    local engaged = grade.hold:engaged()
    local byHand = math.abs(machine.lever("drum_height")) > 0.05
    if engaged and not grade.engaged then
        if lever then machine.release("grade_lock"); lever = false end
        lockOn = false
        machine.toast(if cutMode then "Grade hold on: the drum follows it" else "Held with the drum up: cut to depth (N) first, then hold")
        log(string.format("grade hold on: drum %.3f, %s", lift, if cutMode then "cutting" else "up"))
    end
    if byHand and (engaged or lockOn) then
        if engaged then grade.hold:let_go(); engaged = false end
        if lever then machine.release("grade_lock"); lever = false end
        lockOn = false
        machine.toast("Grade off: Up / Down sets the cut depth")
        log("grade let go by hand")
    end
    -- the level is kept without the ground datum, which is measured now and then
    local _, y, _ = toWorld(0, drumY(), DRUM_Z)
    y -= datum
    if lever and not lockOn then
        -- once the drum stands where it was asked: at its depth, or on the hold it follows
        if cutMode and math.abs(if engaged then grade.smooth else (cutDepth or tune.cut_depth) + lift) < 0.015 then
            if engaged then grade.hold:let_go(); engaged = false end
            lockOn, lockY, grade.wait = true, y, false
            machine.toast("Grade lock on: the drum holds this level")
            log(string.format("grade lock at %.3f", lockY + datum))
        elseif not grade.wait then
            grade.wait = true
            machine.toast("Grade lock waits for the drum to reach its depth (N)")
        end
    elseif not lever then
        if lockOn then machine.toast("Grade lock off: the drum keeps this depth") end
        lockOn, grade.wait = false, false
    end
    grade.engaged = engaged
    if engaged then
        grade.err = grade.hold:error()
        grade.lean = math.deg(math.atan(grade.hold:cross_error() / (2 * HALF_CUT)))
        grade.y = y + datum + (grade.err :: number)
    elseif lockOn then
        grade.err = lockY - y
        grade.lean = rollF or 0
        grade.y = lockY + datum
    else
        if grade.err ~= nil and cutMode then cutDepth = math.clamp(-lift, 0, DEPTH_MAX) end     -- the drum stays where it stands
        grade.err, grade.lean = nil, nil
        grade.smooth, grade.deep, grade.steep = 0, 0, 0
    end
    grade.lamp:set(if grade.err ~= nil then 1 else 0)
    if grade.err == nil then return end
    grade.smooth += ((grade.err :: number) - grade.smooth) * math.min(1, dt / 0.05)
    grade.short = -DEPTH_MAX - (lift + grade.smooth)          -- above zero: the grade lies this much under the drum's reach
    grade.deep = if cutMode and grade.short > 0.01 then grade.deep + dt else 0
    if grade.deep > 1 then
        grade.warn("deep", string.format("Grade is %.2f m under the drum's reach: take another pass", grade.short))
    end
    grade.steep = if cutMode and level.full and math.abs(grade.lean :: number) > 0.5 then grade.steep + dt else 0
    if grade.steep > 2 then
        grade.warn("steep", string.format("Can't lean to the side slope: %.1f degrees off", math.abs(grade.lean :: number)))
    end
end
-- v30: the drum servo. Up / Down set the cut depth (0 to 0.35 m below the wheels); N on drives the drum to it and holds
-- it there, pressing back down whenever the ground pushes it up; N off (or transport) takes the drum right up. Into
-- the ground the feed is slowed to a share of the ram's rate, and slowed or held while the machine's nose lifts.
local DRUM_RATE = 0.20                          -- m/s, the drum ram's
local GROUND_LIFT = 0.02                      -- the drum's joint below this is in the ground: feed slowly
local FEED_SHARE, FEED_SHARE_DEEP = 0.25, 0.15
-- v61: the pitch the ground under the wheels gives the hull (the legs' stand counted in), so that on a held grade a
-- rise in the ground is not taken for the drum lifting the nose. nil without the loader.
local function groundPitch(): number?
    if not hasTerrain then return nil end
    local function under(lx: number, lz: number): number?
        local ax, _, az = toWorld(lx, 0, lz)
        local bx, _, bz = toWorld(-lx, 0, lz)
        local a, b = terrain.height(ax, az), terrain.height(bx, bz)
        return if a ~= nil and b ~= nil then (a + b) / 2 else nil
    end
    local f, r = under(FRONT_X, 3.05), under(REAR_X, -3.05)
    if f == nil or r == nil then return nil end
    return math.deg(math.atan((f - r + level.rear - level.ahead) / 6.1))
end
local liftF, liftBase = nil :: number?, 0
function feedDrum(dt: number, cutMode: boolean)
    local raw = hullPitch()
    if pitchF == nil then pitchF = raw end
    pitchF = (pitchF :: number) + (raw - (pitchF :: number)) * math.min(1, dt / 0.5)
    local pitch = pitchF :: number
    if pitchBase == nil then pitchBase = pitch end
    local nose = pitch - (pitchBase :: number)
    pitchBase = (pitchBase :: number) + (pitch - (pitchBase :: number)) * math.min(1, dt / (if nose > LIFT_SLOW then 8 else 3))

    local under = if grade.err ~= nil and cutMode then groundPitch() else nil
    if under ~= nil then
        local off = raw - (under :: number)
        if liftF == nil then liftF, liftBase = off, off end
        liftF = (liftF :: number) + (off - (liftF :: number)) * math.min(1, dt / 0.5)
        nose = (liftF :: number) - liftBase
        liftBase += nose * math.min(1, dt / (if nose > LIFT_SLOW then 8 else 3))
    else
        liftF = nil
    end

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
    local band = 0.02
    if grade.err ~= nil then
        err = math.clamp(lift + grade.smooth, -DEPTH_MAX, 0.30) - lift
        band = 0.03                                 -- softer: the held grade moves with the machine's bounce
    end
    -- v66: on a held grade the drum goes down as the legs lift the machine and up as they lower it, so that it stays put
    local along = if grade.err ~= nil then level.raise / DRUM_RATE else 0
    if err / band - along >= 0 then
        drumRam:ask(math.clamp(err / band - along, 0, 1))
        feedState = if err > 0.01 then "up to depth" else "at depth"
        return
    end
    if nose > LIFT_RAISE then
        drumRam:ask(0.25)
        feedState = "raising (nose up)"
        return
    end
    local share = math.clamp(along - err / band, 0, 1)
    local cap = 1
    if lift < GROUND_LIFT then
        cap = if -lift > 0.20 then FEED_SHARE_DEEP else FEED_SHARE
        if nose > LIFT_SLOW then cap = math.min(cap, 0.1) end
        cap = math.min(1, cap + math.max(0, along))
        if nose > LIFT_STOP then cap = 0 end
    end
    share = math.min(share, cap)
    feedState = if err > -0.01 then "at depth" elseif cap == 0 then "held (nose up)" elseif lift < GROUND_LIFT then "feeding down" else "lowering"
    drumRam:ask(-share)
end
end

-- v35: what the drum may take, m3/s: the belt's pour or the tune's cap, the lesser
local function takeRate(): number
    return math.min(beltSpeed() * BELT_AREA, tune.intake_max)
end

-- v63: the four legs level the machine. With N on, its pitch and lean are kept as they stood when the cut began (on a held
-- grade the lean is the grade's side slope): the rear legs let the rear crawlers down into the cut and up out of it, and
-- lean the machine with the front ones moving along. The front pair shares its load left and right all the time, as a
-- planer's coupled front legs do, so the machine stands on three points and never rocks on two corners. N off: home.
local levelLegs
do
local legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
local PITCH_GAIN, PITCH_BAND, PITCH_MOST = 0.12, 0.05, 0.20       -- m/s a degree, degrees left alone, m/s (v66: twice v63's)
local noseF: number? = nil       -- v66: the pitch smoothed over 0.2 s, for the legs alone (pitchF takes 0.5)
local LEAN_GAIN, LEAN_BAND, LEAN_MOST = 0.078, 0.05, 0.15         -- (2.5 a second: 0.031 m of half difference a degree)
local SHARE_GAIN, SHARE_BAND = 0.16, 0.04          -- v65: 0.08 fell behind on the user's ground
local HOME = 0.05
local leanF = 0
local known = false
local function home(x: number, by: number): number
    return if math.abs(x) <= by then 0 else x - math.sign(x) * by
end
local function followSlope(dt: number)
    if grade.err == nil then level.slope, level.lastY, level.run = nil, nil, 0; return end
    if level.lastY == nil then level.lastY, level.run = grade.y, 0 end
    level.run += machine.forward_speed() * dt
    if math.abs(level.run) >= 0.5 then
        local now = math.clamp(math.deg(math.atan((grade.y - (level.lastY :: number)) / level.run)), -15, 15)
        level.slope = if level.slope == nil then now else (level.slope :: number) + (now - (level.slope :: number)) * 0.3
        level.lastY, level.run = grade.y, 0
    end
    if level.slope ~= nil then
        level.pitch = (level.pitch :: number) + math.clamp((level.slope :: number) - (level.pitch :: number), -dt, dt)
    end
end
function levelLegs(dt: number, cutMode: boolean)
    if not known then       -- a loaded machine's legs stand where they stood
        known = true
        local at = {}
        for i, v in legs do
            local x = v:get()
            at[i] = if x > 0 then x * LEG_UP else x * LEG_DOWN
        end
        level.front, level.tilt = (at[1] - at[2]) / 2, (at[3] - at[4]) / 2
        level.nose = (at[3] + at[4] - at[1] - at[2]) / 2
    end
    local raw = -math.deg(math.asin(math.clamp(hull:right().y, -1, 1)))
    if rollF == nil then rollF = raw end
    rollF = (rollF :: number) + (raw - (rollF :: number)) * math.min(1, dt / 0.1)
    local nowPitch = math.deg(math.asin(math.clamp(hull:forward().y, -1, 1)))
    noseF = if noseF == nil then nowPitch else (noseF :: number) + (nowPitch - (noseF :: number)) * math.min(1, dt / 0.2)
    level.full = false
    if not machine.running() then
        level.state = "engine off"
    elseif not cutMode then
        level.pitch, level.lean = nil, nil
        level.nose, level.tilt = home(level.nose, HOME * dt), home(level.tilt, HOME * dt)
        level.state = if level.nose == 0 and level.tilt == 0 then "home" else "going home"
    else
        local pitch = noseF :: number
        if level.pitch == nil then level.pitch = pitch end
        -- v65: on a held grade the machine lies along the grade, not at the pitch it had when the cut began
        followSlope(dt)
        local nose = pitch - (level.pitch :: number)            -- above zero: the nose is up, the rear is low
        if math.abs(nose) > PITCH_BAND then
            level.nose -= math.clamp(nose * PITCH_GAIN, -PITCH_MOST, PITCH_MOST) * dt
        end
        if level.lean == nil then level.lean = rollF end
        local err = (rollF :: number) - (level.lean :: number)       -- above zero: the left side has come up
        if grade.lean ~= nil then
            leanF += ((grade.lean :: number) - leanF) * (if grade.engaged then math.min(1, dt / 0.1) else 1)
            err, level.lean = leanF, nil
        else
            leanF = 0
        end
        local most = (LEG_UP + LEG_DOWN) / 2 - 0.005        -- v65: a pair makes room by going down or up as a whole
        if math.abs(err) > LEAN_BAND then
            local by = math.clamp(err * LEAN_GAIN, -LEAN_MOST, LEAN_MOST) * dt
            level.full = math.abs(level.tilt + by) > most
            if not level.full then level.front += by end
            level.tilt += by
        end
        level.tilt = math.clamp(level.tilt, -most, most)
        level.state = if level.full then "legs at their end" elseif math.abs(err) > LEAN_BAND then "leaning" else "level"
    end
    if machine.running() then
        local l, r = machine.signal("track_fl.load"), machine.signal("track_fr.load")
        local off = if l + r > 20000 then (l - r) / (l + r) else 0
        if math.abs(off) > SHARE_BAND then level.front += off * SHARE_GAIN * dt end
        level.front = math.clamp(level.front, -(LEG_UP + LEG_DOWN) / 2, (LEG_UP + LEG_DOWN) / 2)
    end
    -- v65: the lean comes first: each pair stands where both its legs reach. The nose is the rear pair's work, and what
    -- that has no room for the front pair's.
    local rearTop, rearLow = LEG_UP - math.abs(level.tilt), math.abs(level.tilt) - LEG_DOWN
    local frontTop, frontLow = LEG_UP - math.abs(level.front), math.abs(level.front) - LEG_DOWN
    level.ahead = math.min(0, frontTop)
    level.rear = math.clamp(level.ahead + level.nose, rearLow, rearTop)
    level.ahead = math.clamp(level.rear - level.nose, frontLow, frontTop)
    level.nose = level.rear - level.ahead
    -- v66: how fast the legs lift the machine at the drum's line, m/s, for the drum to go the other way
    local height = -(0.525 * level.rear + 0.475 * level.ahead)
    level.raise = if level.height == nil then 0 else (height - (level.height :: number)) / math.max(dt, 0.001)
    level.height = height
    local at = { level.ahead + level.front, level.ahead - level.front, level.rear + level.tilt, level.rear - level.tilt }
    for i, v in legs do v:set(at[i] / (if at[i] > 0 then LEG_UP else LEG_DOWN)) end
end
end

-- v28: the travel speed hold. The select picks one of four speeds, the throttle a share of it. v63: the script is the whole
-- drive: it leads the machine up to that speed and down again, pushing or holding back as it must within what 900 kW can
-- push at that speed, and stands on the brake once stopped.
local speedCap: number? = nil         -- v36: the travel speed the cut is held to so the drum takes no more than intake_max
local drive
do
local pedal = machine.value("pedal")
local RANGE_SPEEDS = { 0.22, 0.66, 2.2, 10.0 }
local RANGE_NAMES = { "1: 13 m/min, milling", "2: 40 m/min", "3: 8 km/h", "4: 36 km/h, transport" }
local hold, revs = machine.value("hold_brake"), machine.value("revs")
local FULL_SPEED = 0.9                             -- m/s up to which the engine can give the whole push
local SPEED_UP, SLOW_DOWN = 1.5, 2.5               -- m/s2
local BACK_MOST = 0.35                             -- the share of the push it holds back with
local led = 0                                      -- the speed asked of the machine this moment
local standing = true
local driveI = 0
local lastRange = 0
local function rangeIndex(): number
    local share = machine.lever("range")
    return math.clamp(math.floor((share - 0.97) / 0.01 + 0.5) + 1, 1, 4)
end
local cruiseOn = false
local cruiseLamp = machine.value("cruise_on")
local capLogged, capWait = -1, 0
-- v65: K steps through the steering modes. Front and rear each as a share of their own lock, above zero to the left.
local STEER_NAMES = { "all four tracks", "front tracks", "rear tracks", "crab" }
local steerFront, steerRear = machine.value("steer_front"), machine.value("steer_rear")
local function steering()
    if machine.pressed("steer_mode") then
        steerMode = steerMode % 4 + 1
        if machine.occupied() then machine.toast("Steering: " .. STEER_NAMES[steerMode]) end
        log("steering: " .. STEER_NAMES[steerMode])
    end
    local s = machine.lever("steer")
    steerFront:set(if steerMode == 3 then 0 elseif steerMode == 4 then s * REAR_LOCK / FRONT_LOCK else s)
    steerRear:set(if steerMode == 2 then 0 elseif steerMode == 4 then s else -s)
end
local function push(want: number, v: number, dt: number)
    if machine.lever("brake") > 0.05 or not machine.running() then
        -- the brake's own row does the braking; a dead engine holds the machine back
        led, driveI, standing = v, 0, math.abs(v) < 0.15
        pedal:set(0)
        hold:set(if standing then 1 elseif machine.running() then 0 else 0.5)
        return
    end
    led += math.clamp(want - led, -(if math.abs(want) < math.abs(led) then SLOW_DOWN else SPEED_UP) * dt, (if math.abs(want) < math.abs(led) then SLOW_DOWN else SPEED_UP) * dt)
    led = math.clamp(led, v - 1, v + 1)
    standing = want == 0 and math.abs(led) < 0.05 and (standing or math.abs(v) < 0.12)
    if standing then
        driveI = 0
        pedal:set(0)
        hold:set(1)
        return
    end
    hold:set(0)
    local able = math.min(1, FULL_SPEED / math.max(math.abs(v), 0.01))
    local fore = if v < -0.05 then BACK_MOST else able
    local back = if v > 0.05 then BACK_MOST else able
    local err = led - v
    driveI = math.clamp(driveI + err * dt * 1.2, -back, fore)
    pedal:set(math.clamp(err * 0.5 + driveI, -back, fore))
end
function drive(dt: number)
    steering()
    local v = machine.forward_speed()
    local milling = machine.lever("mill") >= 0.5 and machine.lever("transport_mode") < 0.5
    revs:set(if not machine.running() then 0 elseif milling then 1
        elseif math.abs(v) > 0.1 or math.abs(pedal:get()) > 0.02 then 0.45 + 0.055 * math.min(10, math.abs(v)) else 0)
    local r = rangeIndex()
    if machine.pressed("cruise") then
        cruiseOn = not cruiseOn and machine.running()
        if machine.occupied() then machine.toast(if cruiseOn then "Cruise on (J or brake or reverse to stop)" else "Cruise off") end
    end
    if cruiseOn and (not machine.running() or machine.lever("brake") > 0.1 or machine.lever("throttle") < -0.1) then
        cruiseOn = false
        if machine.occupied() then machine.toast("Cruise off") end
    end
    cruiseLamp:set(if cruiseOn then 1 else 0)
    if r ~= lastRange then
        if lastRange ~= 0 and machine.occupied() then machine.toast("Range " .. RANGE_NAMES[r]) end
        lastRange = r
    end
    local lever = machine.lever("throttle")
    if cruiseOn then lever = 1 end
    if math.abs(lever) < 0.03 or not machine.running() then
        speedCap = nil
        push(0, v, dt)
        return
    end
    local want = lever * RANGE_SPEEDS[r]
    -- v36: while cutting, no faster than the drum may take what it cuts (1.3 times the solid, loose)
    speedCap = nil
    local depth = -machine.joint("drum_lift")
    if machine.lever("mill") >= 0.5 and machine.lever("transport_mode") < 0.5 and depth > 0.03 then
        local cap = math.max(0.03, takeRate() * tune.belt_fill / (1.3 * 2 * HALF_CUT * depth))
        if want > cap then
            want = cap
            speedCap = cap
        end
        -- v54: log the held speed when it moves, to tune belt_fill by
        capWait -= dt
        if math.abs(cap - capLogged) > 0.05 and capWait <= 0 then      -- v63: every 20 s at most
            capLogged, capWait = cap, 20
            log(string.format("cut speed held to %.0f m/min: %.2f m deep, belt %.1f m/s, belt_fill %.2f", cap * 60, depth, beltSpeed(), tune.belt_fill))
        end
    end
    push(want, v, dt)
end
end

function step(dt)
    drive(dt)
    local transport = machine.lever("transport_mode") >= 0.5
    adjustBelt(dt)
    -- for the dashboard: the belt's speed (0 while the engine is off) and the warning
    local beltShown = if machine.running() and not beltStopped and machine.lever("transport_mode") < 0.5 then beltSpeed() else 0
    local warnOn = tooFast > 0 or (held >= tune.buffer and machine.lever("mill") >= 0.5)
    dashBelt:set(beltShown + (if warnOn then 20 else 0) + (if machine.running() and machine.lever("mill") >= 0.5 then 40 else 0))
    local on = machine.lever("mill") >= 0.5
    local lift = machine.joint("drum_lift")
    local host = loader == nil or loader.is_host == nil or loader.is_host()
    if hasTerrain then calibrate() end
    grade.follow(dt, on and not transport)
    local cutTop = if grade.err ~= nil then 0.20 else 0.05      -- v61: on a held grade the drum also shaves humps over the wheels' ground

    if on and not wasOn then
        if not hasTerrain then
            warnOnce("noloader", "No mod loader: the drum mills soft ground only")
        elseif not host then
            warnOnce("guest", "Milling works only on the host's game")
        else
            machine.toast(if grade.err ~= nil then "Cutting to the held grade"
                else string.format("Cutting to %.2f m (Up / Down sets the depth)", cutDepth or tune.cut_depth))
            if not hasBelt then warnOnce("nobelt", "The chisels cut all the ground: it all goes up the belts") end
        end
    end
    if not on and wasOn and machine.occupied() then machine.toast("Cut off: drum up") end
    wasOn = on

    local milling = on and not transport and machine.running() and machine.forward_speed() > 0.01 and lift < cutTop
    wasMilling = milling

    -- v14: the kit belt runs with the engine (out of transport) at the dashboard's speed; the intake takes while cutting
    local cutting = on and not transport and machine.running() and lift < cutTop
    -- v26: cutting more than the belt carries (a loose cut, 1.3 times the solid) says SLOW DOWN
    if cutting and -lift > 0.03 then
        local cutRate = 1.3 * 2 * HALF_CUT * (-lift) * math.max(0, machine.forward_speed())
        if cutRate > takeRate() * tune.belt_fill then tooFast = 1.0 end
    end
    pulse(dt, cutting and machine.lever("hammer_off") < 0.5)
    local vy = hull:velocity().y
    bounceMax = math.max(bounceMax, math.abs(vy))
    feedDrum(dt, on and not transport)
    levelLegs(dt, on and not transport)
    -- v33: B stops the conveyor (its own toggle; N is the drum): what rides it waits there until B runs it again
    -- v53: B stops the drum's take at once but runs the belts CLEAR_S more seconds to empty them into the truck (a
    -- stopped, raised conveyor's load slid back off its foot at the nose); B again while clearing stops them now
    local wasClearing = clearWait > 0
    if machine.pressed("conveyor_stop") then
        if clearWait > 0 then clearWait = 0
        elseif beltStopped then beltStopped = false
        else beltStopped = true; clearWait = CLEAR_S end
    end
    if on and not wasOnBelt then beltStopped = false; clearWait = 0 end      -- the drum going down starts the conveyor
    wasOnBelt = on
    if transport and not wasTransport then clearWait = CLEAR_S end          -- into transport: empty the belts first
    wasTransport = transport
    clearWait = math.max(0, clearWait - dt)
    local clearing = clearWait > 0
    if machine.occupied() then
        if beltStopped ~= wasBeltStopped then
            machine.toast(if beltStopped then "Conveyor clearing into the truck (B stops it now)" else "Conveyor running")
        elseif wasClearing and not clearing then
            machine.toast(if beltStopped then "Conveyor stopped (B runs it)" else "Conveyor stopped")
        end
    end
    wasBeltStopped = beltStopped
    local beltRuns = machine.running() and ((not transport and not beltStopped) or clearing)
    local beltShare = if beltRuns then math.clamp(beltSpeed() / 10, 0, 1) else 0
    loadBelt:run(beltShare)
    primaryBelt:run(beltShare)          -- v46: both belts together, the transfer taking all it can while they run
    transferIntake:run(if beltShare > 0 then 1 else 0)
    -- v31: the intake takes no faster than the belt pours (speed x area over its 5000 l/s), or a backlog pours on after
    -- v39: and only while the machine moves forward (and a second after), not the loose pile round a standing drum
    if machine.forward_speed() > 0.03 then movingWait = 1.0 else movingWait = math.max(0, movingWait - dt) end
    intakePaused = cutting and movingWait <= 0
    drumIntake:run(if cutting and not intakePaused and not beltStopped then math.clamp(takeRate() / 5.0, 0, 1) else 0)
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
            -- v50: no loose pickup by the code mod: the kit's drum intake takes the loose material
            if slot ~= nil then belt(dt, not transport and not beltStopped) end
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
        elseif lift >= cutTop then
            state = if grade.err ~= nil then "Ground here is under the held grade" else "Drum going down to the cut depth"
        elseif intakePaused then
            state = "Stopped: drum intake paused till you drive on"
        elseif milling then
            state = if speedCap then string.format("MILLING, speed held to %.0f m/min (belt_fill)", (speedCap :: number) * 60) else "MILLING"
        else
            state = "Milling on: drive forward"
        end
        if steerMode > 1 then state ..= if steerMode == 2 then " | front steer" elseif steerMode == 3 then " | rear steer" else " | CRAB steer" end
        local depth = if grade.err ~= nil then string.format("%s %.2f m, drum %s", if lockOn then "level locked at" else "grade held at", grade.y,
                if math.abs(grade.smooth) < 0.005 then "on it" else string.format("%.0f cm %s", 100 * math.abs(grade.smooth), if grade.smooth < 0 then "high" else "low"))
            else string.format("cut %.2f m (Up/Down), drum %.2f m %s the wheels", cutDepth or 0, math.abs(lift), if lift <= 0 then "below" else "above")
        local out = if beltStopped then "conveyor STOPPED (B)" elseif hasBelt then (if slot ~= nil then string.format("belt %.1f m/s, Home/End", beltSpeed()) else "belt starting") else "heap"
        pcall(loader.show, "bigdig_planer", string.format("%s | %s | conveyor %+.0f deg, %.0f deg up (%s) | %.1f m3 milled, %.1f m3 out",
            state, depth, machine.joint("conv_swing"), CONV_P0 + machine.joint("conv_raise"), out, milledM3, pouredM3), 0.5)
    end

    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if milling or held > 0.05 or on then
            log(string.format("milling: drum %.2f m down, speed %.2f m/s, %d cells (%d concrete), %.2f m3 milled, held %.2f, out %.2f, queue %d, belt %s at %.1f m/s, took %.2f m3/s, waiting %d, lots %s",
                -machine.joint("drum_lift"), machine.forward_speed(), cells, concreteCells, milledM3, held, pouredM3, qTail - qHead + 1, tostring(slot), beltSpeed(), takenM3 / 5, lastWaiting, lotsText()))
        end
        if grade.err ~= nil then
            log(string.format("grade: %s %.3f, drum to rise %.3f m, lean %.2f deg off, drum at %.3f, %s", if lockOn then "level" else "hold", grade.y,
                grade.err :: number, grade.lean :: number, lift, if on then "cutting" else "drum up"))
        end
        if on then
            log(string.format("level: %s, rear legs %.3f m, tilt %.3f, front legs %.3f m, tilt %.3f | pitch %.2f held to %.2f, lean %.2f deg%s", level.state,
                level.rear, level.tilt, level.ahead, level.front, pitchF or 0, level.pitch or 0, rollF or 0, if grade.lean then string.format(", %.2f off", grade.lean :: number) else ""))
            log(string.format("hammer: bars travel A %.0f mm, B %.0f mm | feed %s, target %.2f m, peak ram load %.0f%%, peak nose %.2f deg",
                1000 * math.max(0, spanA[2] - spanA[1]), 1000 * math.max(0, spanB[2] - spanB[1]), feedState, cutDepth or 0,
                100 * feedPeakLoad, feedPeakNose))
        end
        if math.abs(machine.forward_speed()) > 0.05 or milling then
            local w, z = {}, {}
            for i, n in { "fl", "fr", "rl", "rr" } do
                w[i] = string.format("%.0f", machine.signal("track_" .. n .. ".load") / 9810)
                z[i] = string.format("%.2f", machine.signal("lift_" .. n .. ".travel"))
            end
            log(string.format("tracks: load t %s, legs %s, belt %.2f and ground %.2f m/s, pedal %.2f, steer mode %d", table.concat(w, " "), table.concat(z, " "),
                machine.signal("track_rl.speed"), machine.forward_speed(), machine.value("pedal"):get(), steerMode))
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
--   * v63: each crawler goes up and down on its own leg, steers under it and pitches to the ground, and its shoes run
--     round at the pace it moves over the ground there;
--   * v46: the two cooling fans behind the rear grille turn while the engine runs;
--   * (the conveyors are run by the game).
local drum = machine.part("drum")
local floats = { machine.part("float_l"), machine.part("float_r") }
local spin = 0
local rate = 0
-- v67: the driver's joysticks, the left leaning with the travel and the right with the steering; the hands follow them
local stickL, stickR = machine.part("cab_stick_l"), machine.part("cab_stick_r")
local leanL, leanR = 0, 0

function render(dt)
    -- the drum's clutch: in while milling is switched on and the engine runs, wherever the drum stands; it spins up and coasts down
    local want = if machine.running() and dashBelt:get() > 35 then 600 else 0
    rate += math.clamp(want - rate, -200 * dt, 300 * dt)
    if rate > 0 then
        spin = (spin + dt * rate) % 360
        drum:turn(-spin)
    end

    -- the side plates ride the ground beside the cut: up by the drum's depth under the wheels
    local depth = math.max(0, -machine.joint("drum_lift"))
    for _, f in floats do f:slide(vector.create(0, depth, 0)) end

    -- v46: the fans, spun up while the engine runs and coasting down after
    local fanWant = if machine.running() then 900 + machine.rpm() * 0.5 else 0
    fanRate += math.clamp(fanWant - fanRate, -300 * dt, 600 * dt)
    if fanRate > 0 then
        fanAngle = (fanAngle + dt * fanRate) % 360
        for _, f in fans do f:turn(fanAngle) end
    end

    -- v63: the crawlers. A leg's height and the steering are the step script's, followed at the frames' own rates; the
    -- crawler then stands on the ground under its two ends, within what its springs give, and pitches as they lie
    local v, w = hullBody:velocity(), hullBody:spin()
    local f, l = hullBody:forward(), -hullBody:right()
    local go = vector.dot(v, f)
    if go == go then
        local k = math.min(1, dt * 6)
        leanL += (math.clamp(go * 6, -14, 14) - leanL) * k
        leanR += (math.clamp(crawlers[1].steer:get(), -1, 1) * 14 - leanR) * k
        stickL:turn(leanL, 0)
        stickR:turn(0, leanR)
    end
    for _, c in crawlers do
        local want = c.lock * c.steer:get()
        local st = if c.st == nil then want else c.st + math.clamp(want - c.st, -20 * dt, 20 * dt)
        c.st = st
        local sn, cs = math.sin(math.rad(st)), math.cos(math.rad(st))
        local a = hullBody:height(vector.create(c.x + 0.6 * sn, 0, c.zc + 0.6 * cs))
        local b = hullBody:height(vector.create(c.x - 0.6 * sn, 0, c.zc - 0.6 * cs))
        local x = c.leg:get()
        local at = if x > 0 then x * LEG_UP else x * LEG_DOWN
        local up = math.clamp(-GROUND - (a + b) / 2, at - 0.04, at + 0.16)
        local pitch = math.clamp(math.deg(math.atan((a - b) / 1.2)), -15, 15)
        if up == up and pitch == pitch then
            local k = if c.up == nil then 1 else math.min(1, dt / 0.08)
            c.up = (c.up or 0) + (up - (c.up or 0)) * k
            c.pitch += (pitch - c.pitch) * k
        end
        c.pod:slide(vector.create(0, c.up or 0, 0))
        c.pod:turn(st)
        c.crawl:turn(c.pitch)
        local r = l * c.x + f * c.zc                        -- from the hull's middle to the crawler
        local pace = vector.dot(v + vector.cross(w, r), f * cs + l * sn)
        if pace == pace and math.abs(pace) < 50 then        -- not NaN, not a teleport
            c.travel = (c.travel + pace * dt) % LOOP
        end
        for i, sh in c.shoes do
            local o = c.home[i]
            local y, z, dy, dz = loopAt(c.zc, c.s0[i] - c.travel)
            sh:slide(vector.create(0, y - o[1], z - o[2]))
            sh:turn(math.deg(math.atan2(dz, dy)) - o[3])
        end
        local wa = math.deg(c.travel / RP) % 360
        for _, wp in c.wheels do wp:turn(wa) end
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

local gradeOn, dashBelt = machine.value("grade_on"), machine.value("dash_belt")
function cab(dt, fresh)
    local values = {
        frac(math.abs(machine.forward_speed()) * 60, 90),
        frac(-machine.joint("drum_lift"), 0.35),
        frac(dashBelt:get() % 20, 10),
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
        machine.running() and dashBelt:get() > 35,
        gradeOn:get() > 0.5,                -- v61: the grade hold's, or G's
        lever("transport_mode"),
        dashBelt:get() % 40 > 15,
    }
    for i, p in LIGHTS do
        p:turn(if lit[i] then 180 else 0)
    end
end
'''


def render_luau(info):
    """v46: the render script with the crawlers' table and their shoe loop's shape written in from the model."""
    rows = []
    for tag, x, zc, shoes in info["crawlers"]:
        rows.append('    { tag = "%s", lock = %d, x = %.4f, zc = %.4f, s0 = { %s } },'
                    % (tag, STEER_F if tag[0] == "f" else STEER_R, x, zc, ", ".join("%.5f" % v for v in shoes)))
    head = """
-- v46: the crawlers, written in by the build: each with its steering lock, its side offset, its loop's centre and
-- its shoes' places round the loop as modelled
local A, RP, HUB, TOP = %.4f, %.4f, %.4f, %.4f
local LOOP = 4 * A + 2 * math.pi * RP
local GROUND, LEG_UP, LEG_DOWN = %.3f, %.2f, %.2f
local CRAWLER_ROWS = {
%s
}

-- a point s metres round a crawler's shoe loop (forward along the bottom) and the loop's direction there, as y, z
local function loopAt(zc: number, s: number): (number, number, number, number)
    s = s %% LOOP
    local half = math.pi * RP
    if s <= 2 * A then return HUB - RP, zc - A + s, 0, 1 end
    s -= 2 * A
    if s <= half then
        local th = s / RP - math.pi / 2
        return HUB + RP * math.sin(th), zc + A + RP * math.cos(th), math.cos(th), -math.sin(th)
    end
    s -= half
    if s <= 2 * A then return TOP, zc + A - s, 0, -1 end
    s -= 2 * A
    local th = s / RP + math.pi / 2
    return HUB + RP * math.sin(th), zc - A + RP * math.cos(th), math.cos(th), -math.sin(th)
end

local crawlers = {}
for _, r in CRAWLER_ROWS do
    local c = { lock = r.lock, steer = machine.value(if r.zc > 0 then "steer_front" else "steer_rear"), st = nil :: number?, leg = machine.value("leg_" .. r.tag), up = nil :: number?, pitch = 0, home = {}, x = r.x, zc = r.zc, s0 = r.s0, travel = 0, shoes = {}, wheels = {},
        pod = machine.part("pod_" .. r.tag), crawl = machine.part("crawl_" .. r.tag) }
    for i, s0 in r.s0 do
        c.shoes[i] = machine.part(string.format("shoe_%%s_%%02d", r.tag, i - 1))
        local y, z, dy, dz = loopAt(r.zc, s0)
        c.home[i] = { y, z, math.deg(math.atan2(dz, dy)) }
    end
    for e = 0, 1 do c.wheels[e + 1] = machine.part(string.format("cwheel_%%s_%%d", r.tag, e)) end
    table.insert(crawlers, c)
end
local fans = { machine.part("fan_l"), machine.part("fan_r") }
local hullBody = machine.body("hull")
local dashBelt = machine.value("dash_belt")
local fanAngle, fanRate = 0, 0
""" % (A, RP, HUB, TOP, G, LEG_UP, LEG_DOWN, "\n".join(rows))
    marker = "local spin = 0\n"
    assert RENDER.count(marker) == 1
    return RENDER.replace(marker, head.lstrip("\n") + marker)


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
    # v63: the kit's walk tool does not know [[wheel]] rows' hubs: it runs without the hub pins, which it leaves out anyway
    rig = os.path.join(OUT, MESH + "_rig.toml")
    with open(rig, "w", encoding="utf-8", newline="\n") as f:
        f.write(re.sub(r"\[\[road_wheel\]\]\npart = .*\nwheel = \d+\n\n", "", files[MESH + "_rig.toml"]))
    r = subprocess.run(["uv", "run", os.path.join(ZIP, "tools", "mod_walk.py"), OUT, "--skip", "^(wheel_|truck_|leg_|detail_|conv_|drum|dash|lbelt_|load_|float_|shoe_|cwheel_|pbelt_|prim_|fan_|hubpin_|pod_|crawl_|cab_)"],
                       capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1500:])
    with open(rig, "w", encoding="utf-8", newline="\n") as f:
        f.write(files[MESH + "_rig.toml"])
    if r.returncode:
        sys.exit(1)
    r = subprocess.run([sys.executable, "-I", os.path.join(LOADER_TOOLS, "dt_check.py"), OUT], capture_output=True, text=True)
    # the 4.1.7 checker is behind the game here: the game's own text allows an engine on a motor a revs signal (as the
    # kit's drum roller has)
    left = [x for x in (r.stdout + r.stderr).splitlines() if "an engine on a [[motor]] has no revs" not in x and not x.endswith(": REFUSED")]
    print("dt_check:", "\n".join(left).strip())
    if any("error" in x for x in left):
        sys.exit(1)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "game_limits.py"), OUT], capture_output=True, text=True)
    print((r.stdout + r.stderr).strip())
    if r.returncode:
        sys.exit(1)


if __name__ == "__main__":
    main()
