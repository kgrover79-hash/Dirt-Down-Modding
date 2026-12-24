r"""Build the Big Dig twin-engine scraper (mods\bigdig_scraper) from scratch: no outside model.

An old-style twin-engine wheel tractor-scraper (Terex green, black trim), a 24-yard class machine worked from memory.
STAGE 1: a drivable machine with a blocky first-pass model. Load, apron and ejector come in later stages.

Bodies:  tractor (front axle, front engine, cab)  <- articulation "hitch" (roll + steer)  <- gooseneck (neck, yoke,
         draft arms)  <- hinge "lift" at the draft-arm trunnions  <- bowl (bowl, cutting edge, rear axle, rear engine).
The articulation keeps the gooseneck's pitch locked to the tractor's, as a scraper's kingpin hitch does, so the lift
rams' swing of the bowl about the trunnions raises and lowers the cutting edge (the tractor rides its axle, the bowl
its own).

One [[engine]] and one [[wheel_drive]] a machine: the two engines are one engine of their summed power driving both
axles; the rear engine is drawn on the bowl.

Frames: the item's own, +x left, +y up, +z forward, the origin on the ground under the hitch. Every figure is at the
file's pose (every joint at 0); the lift's start_deg stands the bowl raised.

Run:  python tools\build_scraper.py
"""
import math, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from build_paver import Part, write_glb, add, sub, mul, norm, cross   # the paver's GLB writer

KIT = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261220")
HAULER = os.path.join(KIT, "examples", "articulated_hauler")
OUT = os.path.join(ROOT, "mods", "bigdig_scraper")

MOD_ID = ITEM = MESH = "bigdig_scraper"
VERSION = 3

# ---------------------------------------------------------------------------------------------------------------
# Colours: "paint" is tinted by [model] color (white here), "trim" by [model] trim.
GREEN = [0.20, 0.42, 0.17]             # old Terex-style green
BLACK = [0.07, 0.07, 0.07]
W = (1.0, 1.0, 1.0)
DARK = (0.10, 0.10, 0.11)
STEEL = (0.62, 0.63, 0.65)
GLASS = (0.30, 0.38, 0.42)
LAMP = (1.0, 0.95, 0.80)

# Dimensions (metres)
R_WHEEL, W_WHEEL, TRACK = 0.95, 0.75, 2.45
FRONT_Z, REAR_Z = 1.90, -8.30          # the axles
HUB_Y = R_WHEEL + 0.12                 # the axle row's y: the hub at full droop is this, sagging ~0.1 under load
HITCH = (0.0, 1.30, 0.0)               # the kingpin, the articulation
TRUN = (0.0, 1.00, -3.60)              # the draft arms' trunnions, the lift hinge
BOWL_X = 1.58                          # the bowl's outer half width (3.16 m)
EDGE_Z = -2.95                         # the cutting edge's front
BOWL_BACK = -7.20
SIDE_TOP = 2.50
LIFT_MIN, LIFT_MAX, LIFT_START = -6.0, 14.0, 8.0


def beam(part, mat, col, p0, p1, w, h):
    """A box from p0 to p1, w wide (across, level) and h deep."""
    d = sub(p1, p0)
    L = math.sqrt(sum(c * c for c in d))
    uz = mul(d, 1.0 / L)
    ux = norm(cross((0.0, 1.0, 0.0), uz))
    uy = cross(uz, ux)
    part.box(mat, col, mul(add(p0, p1), 0.5), (w / 2, h / 2, L / 2), (ux, uy, uz))


def tilt_axes(deg):
    """Axes turned deg about +x: +z tips up for positive deg."""
    a = math.radians(deg)
    return ((1, 0, 0), (0, math.cos(a), math.sin(a)), (0, -math.sin(a), math.cos(a)))


def build_model():
    P, T, S, D, GL, L = "paint", "trim", "steel", "dark", "glass", "lamp"

    # -- the tractor ------------------------------------------------------------------------------------------
    tr = Part("tractor")
    tr.span(T, W, (-0.55, 0.75, -0.40), (0.55, 1.35, 3.95))            # main frame
    tr.span(T, W, (-0.50, 0.65, -0.55), (0.50, 1.95, 0.35))            # the hitch housing (horse collar)
    tr.span(P, W, (-0.78, 1.35, 1.55), (0.78, 2.35, 3.90))             # engine hood
    tr.span(P, W, (-0.70, 2.35, 2.00), (0.70, 2.42, 3.80))             # hood top
    tr.span(D, DARK, (-0.70, 1.05, 3.90), (0.70, 2.30, 4.02))          # radiator grille
    for y in (1.25, 1.50, 1.75, 2.00):
        tr.span(T, W, (-0.70, y, 4.02), (0.70, y + 0.05, 4.05))        # grille bars
    tr.span(T, W, (-1.05, 0.70, 4.02), (1.05, 1.05, 4.18))             # front bumper
    tr.span(T, W, (-0.90, 0.95, 1.10), (0.90, 1.25, 2.70))             # front axle housing
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.84, sx * 1.62))
        tr.span(P, W, (x0, 2.00, 0.85), (x1, 2.08, 3.05))              # fender deck over the tyre
        tr.span(P, W, (x0, 1.55, 3.00), (x1, 2.08, 3.08))              # fender front lip
        p0, p1 = sorted((sx * 0.70, sx * 0.84))
        tr.span(T, W, (p0, 1.20, 1.10), (p1, 2.00, 1.30))              # fender post
        tr.span(L, LAMP, (sx * 0.60 - 0.10, 2.10, 4.02), (sx * 0.60 + 0.10, 2.25, 4.06))   # headlamps
    # the cab, on the left behind the engine
    tr.span(P, W, (0.15, 1.35, 0.05), (1.40, 1.75, 1.55))              # cab base
    tr.span(GL, GLASS, (0.20, 1.75, 0.10), (1.35, 3.40, 1.50))         # glass
    for x in (0.18, 1.37):
        for z in (0.08, 1.52):
            tr.span(T, W, (x - 0.04, 1.75, z - 0.04), (x + 0.04, 3.40, z + 0.04))   # cab posts
    tr.span(P, W, (0.10, 3.40, 0.00), (1.45, 3.56, 1.60))              # cab roof
    tr.span(T, W, (0.40, 1.10, 0.20), (0.48, 1.75, 0.30))              # step ladder rails
    # the right-hand tank and the air cleaner, the stack
    tr.span(P, W, (-1.25, 1.35, 0.15), (-0.15, 2.20, 1.45))
    tr.cyl(P, W, (-0.40, 2.35, 3.20), (-0.40, 2.75, 3.20), 0.17, seg=14)
    tr.cyl(D, DARK, (0.45, 2.35, 2.40), (0.45, 3.25, 2.40), 0.07, seg=12)

    # -- the gooseneck (hangs off the kingpin) ----------------------------------------------------------------
    gn = Part("gooseneck", HITCH)
    gn.span(T, W, (-0.42, 0.90, -0.75), (0.42, 1.90, -0.15))           # kingpin yoke
    beam(gn, P, W, (0.0, 1.60, -0.45), (0.0, 3.05, -1.35), 0.95, 0.70)  # the neck, rising
    beam(gn, P, W, (0.0, 3.05, -1.25), (0.0, 3.10, -2.50), 0.95, 0.60)  # the neck's top, back to the yoke
    gn.span(P, W, (-1.78, 2.85, -2.75), (1.78, 3.30, -2.30))           # the yoke cross beam
    for sx in (1, -1):
        beam(gn, P, W, (sx * 1.70, 3.00, -2.55), (sx * 1.70, TRUN[1], TRUN[2]), 0.18, 0.40)   # draft arm
        gn.cyl(S, STEEL, (sx * 1.60, TRUN[1], TRUN[2]), (sx * 1.82, TRUN[1], TRUN[2]), 0.16, seg=14)  # trunnion
        # the lift ram's barrel, hanging from the yoke; its rod rides on the bowl
        gn.cyl(T, W, (sx * 1.35, 2.90, -2.60), (sx * 1.35, 2.10, -2.95), 0.12, seg=14)

    # -- the bowl (hangs off the trunnions) -------------------------------------------------------------------
    bw = Part("bowl", TRUN)
    for sx in (1, -1):
        x0, x1 = sorted((sx * (BOWL_X - 0.10), sx * BOWL_X))
        bw.span(P, W, (x0, 0.35, BOWL_BACK), (x1, SIDE_TOP, EDGE_Z - 0.10))            # side plate
        bw.span(T, W, (x0 - 0.02, SIDE_TOP - 0.12, BOWL_BACK), (x1 + 0.02, SIDE_TOP + 0.04, EDGE_Z - 0.10))  # top rail
        bw.span(T, W, (x0 - 0.02, 0.30, BOWL_BACK), (x1 + 0.02, 0.45, EDGE_Z - 0.10))  # bottom rail
        bw.cyl(S, STEEL, (sx * 1.35, 1.55, -3.05), (sx * 1.35, 2.35, -2.75), 0.07, seg=12)  # lift ram rod
        bw.span(T, W, (sx * 1.35 - 0.10, 1.40, -3.20), (sx * 1.35 + 0.10, 1.60, -2.95))   # rod bracket
        bw.cyl(S, STEEL, (sx * 1.35, 1.50, -3.07), (sx * BOWL_X, 1.50, -3.07), 0.09, seg=12)
    bw.span(P, W, (-BOWL_X + 0.10, 0.30, BOWL_BACK), (BOWL_X - 0.10, 0.42, EDGE_Z - 0.35))   # floor
    bw.box(S, STEEL, (0.0, 0.17, EDGE_Z - 0.18), (BOWL_X - 0.08, 0.04, 0.22), tilt_axes(-25))  # cutting edge
    bw.box(P, W, (0.0, 1.55, EDGE_Z - 0.18), (BOWL_X - 0.12, 0.85, 0.06), tilt_axes(12))       # the apron
    bw.span(T, W, (-BOWL_X + 0.12, 2.30, EDGE_Z - 0.40), (BOWL_X - 0.12, 2.45, EDGE_Z - 0.05))  # apron top beam
    bw.span(P, W, (-BOWL_X + 0.10, 0.42, BOWL_BACK), (BOWL_X - 0.10, SIDE_TOP, BOWL_BACK + 0.18))   # ejector
    # the rear frame, the axle and the rear engine
    bw.span(T, W, (-0.95, 0.80, REAR_Z - 0.35), (0.95, 1.25, BOWL_BACK))
    bw.span(T, W, (-0.90, 0.90, REAR_Z - 0.40), (0.90, 1.25, REAR_Z + 0.40))     # rear axle housing
    bw.span(P, W, (-0.82, 1.25, -9.55), (0.82, 2.60, -7.25))                       # rear engine hood
    bw.span(D, DARK, (-0.70, 1.35, -9.68), (0.70, 2.50, -9.55))                    # rear radiator
    bw.span(T, W, (-0.85, 0.85, -10.10), (0.85, 1.55, -9.70))                      # push block
    bw.cyl(D, DARK, (-0.45, 2.60, -8.00), (-0.45, 3.30, -8.00), 0.07, seg=12)      # rear stack
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.84, sx * 1.62))
        bw.span(P, W, (x0, 2.05, REAR_Z - 1.05), (x1, 2.12, REAR_Z + 0.95))       # rear fenders
        bw.span(L, (1.0, 0.1, 0.05), (sx * 0.55 - 0.08, 2.20, -9.58), (sx * 0.55 + 0.08, 2.32, -9.54))   # tail lamps
    return [tr, gn, bw]               # three roots, each drawn by its body


def v3(p):
    return "[%.3f, %.3f, %.3f]" % tuple(p)


def bx(lo, hi, extra=""):
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    h = [(b - a) / 2 for a, b in zip(lo, hi)]
    return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f]%s }," % (*h, *c, extra)


def item_toml():
    t = []
    a = t.append
    a(f"""# Big Dig twin-engine scraper, STAGE 1: drives, steers and lifts its bowl. Built by tools/build_scraper.py.
# The item frame: +x left, +y up, +z forward, the origin on the ground under the hitch.
name = "Big Dig twin scraper"

[model]
file = "{MESH}.mesh"
walk = "{MESH}.walk.toml"
axes = ["left", "up", "forward"]
color = {GREEN}
trim = {BLACK}

# The tractor: front axle, front engine and the cab.
[[body]]
name = "tractor"
part = "tractor"
mass = 15000
center_of_mass = [0.0, 1.30, 1.60]
damping = {{ linear = 0.0, angular = 0.2 }}
hull = true
nose = {{ run = 0.6, rise = 0.35 }}
grains = true
shape = [
{bx((-0.55, 0.75, -0.40), (0.55, 1.35, 4.18))}
{bx((-0.78, 1.35, 1.55), (0.78, 2.35, 3.90))}
{bx((0.15, 1.35, 0.05), (1.40, 3.56, 1.55))}
{bx((-1.25, 1.35, 0.15), (-0.15, 2.20, 1.45))}
]

# The gooseneck and its yoke and draft arms, on the kingpin.
[[body]]
name = "gooseneck"
part = "gooseneck"
origin = {v3(HITCH)}
mass = 4000
center_of_mass = [0.0, 2.60, -1.80]
damping = {{ linear = 0.0, angular = 0.2 }}
shape = [
{bx((-0.42, 0.90, -0.75), (0.42, 1.90, -0.15))}
{bx((-0.47, 2.00, -1.40), (0.47, 3.35, -0.60))}
{bx((-1.78, 2.85, -2.75), (1.78, 3.30, -2.30))}
{bx((1.61, 1.00, -3.60), (1.79, 3.00, -2.55))}
{bx((-1.79, 1.00, -3.60), (-1.61, 3.00, -2.55))}
]

# The bowl, with the rear axle and the rear engine, on the trunnions.
[[body]]
name = "bowl"
part = "bowl"
origin = {v3(TRUN)}
mass = 22000
center_of_mass = [0.0, 1.30, -6.60]
damping = {{ linear = 0.0, angular = 0.2 }}
grains = true
shape = [
{bx((-BOWL_X + 0.10, 0.30, BOWL_BACK), (BOWL_X - 0.10, 0.42, EDGE_Z - 0.35))}
{bx((BOWL_X - 0.10, 0.35, BOWL_BACK), (BOWL_X, SIDE_TOP, EDGE_Z - 0.10))}
{bx((-BOWL_X, 0.35, BOWL_BACK), (-BOWL_X + 0.10, SIDE_TOP, EDGE_Z - 0.10))}
{bx((-BOWL_X + 0.08, 0.05, EDGE_Z - 0.40), (BOWL_X - 0.08, 0.30, EDGE_Z))}
{bx((-BOWL_X + 0.12, 0.70, EDGE_Z - 0.30), (BOWL_X - 0.12, 2.45, EDGE_Z - 0.05))}
{bx((-BOWL_X + 0.10, 0.42, BOWL_BACK), (BOWL_X - 0.10, SIDE_TOP, BOWL_BACK + 0.18))}
{bx((-0.95, 0.80, REAR_Z - 0.40), (0.95, 2.60, BOWL_BACK))}
{bx((-0.82, 1.25, -9.68), (0.82, 2.60, REAR_Z - 0.40))}
{bx((-0.85, 0.85, -10.10), (0.85, 1.55, -9.68))}
]

[[joint]]
name = "hitch"
kind = "articulation"
parent = "tractor"
child = "gooseneck"
at = {v3(HITCH)}
axes = [
  {{ name = "roll", axis = [0.0, 0.0, 1.0], min_deg = -15, max_deg = 15 }},
  {{ name = "steer", axis = [0.0, 1.0, 0.0], min_deg = -55, max_deg = 55, hz = 4.0, damping = 1.0 }},
]

[[steer]]
name = "steering"
joint = "hitch.steer"
engine = "engine"
ask = "steer.value"
held = true
torque = 700000
rate_deg = 30

[[roll_spring]]
name = "roll_spring"
joint = "hitch.roll"
body = "tractor"
axle = "front_axle"
k = 10.0
from_deg = 0.5
to_deg = 3
max = 0.3

# The bowl's lift: positive raises the cutting edge (the bowl turns tail-down about the trunnions).
[[joint]]
name = "lift"
kind = "hinge"
parent = "gooseneck"
child = "bowl"
at = {v3(TRUN)}
axis = [-1.0, 0.0, 0.0]
min_deg = {LIFT_MIN}
max_deg = {LIFT_MAX}
start_deg = {LIFT_START}

[[ram]]
name = "lift_ram"
joint = "lift"
pump = "pump"
ask = "bowl.value"
rate_deg = 6
force = 900000
lever = 1.5
revs = {{ rise = 0.35, strain = 0.45 }}

[wheels]
radius = {R_WHEEL}
width = {W_WHEEL}
mass = 700
suspension_min = 0.0
suspension_max = 0.15
suspension_freq = 2.0
suspension_damping = 0.6
tyre_freq = 2.0
tyre_damping = 0.6
ride_damping = 0.3
rim_radius = 0.37
friction = 1.0
wear = 4
tyre_pressure = 300
shear_gain = 1
color = [0.10, 0.10, 0.10]
rolling_resistance = 0.03
compact_depth = 0.6

[[axle]]
name = "front_axle"
body = "tractor"
z = {FRONT_Z}
y = {HUB_Y:.3f}
track = {TRACK}
mount = "strut"

[[axle]]
name = "rear_axle"
body = "bowl"
z = {REAR_Z}
y = {HUB_Y:.3f}
track = {TRACK}
mount = "tyre"

[[seat]]
name = "cab"
body = "tractor"
eye = [0.78, 2.85, 0.80]
spring = {{ hz = 1.6, damping = 0.35, travel = 0.03 }}
fov_deg = 80
chase_focus = {{ body = "bowl", at = [0.0, 1.5, -4.5] }}
chase_set = "drive"
chase_speed_full = 12
chase_distance_scale = 1.5

[[control]]
name = "throttle"
label = "Drive"
kind = "axis"
ends = ["reverse", "forward"]
key = "W / S"
pad = "RT / LT"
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
label = "Brake / handbrake"
kind = "hold"
key = "Space"
pad = "d-pad left"
stick = "left button 2"

[[control]]
name = "park"
label = "Parking brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.15, 0.3, 0.55, 1.0]
start = 3

[[control]]
name = "bowl"
label = "Bowl"
kind = "axis"
ends = ["lower", "raise"]
key = "Down / Up"
pad = "LB + RS y"
stick = "right y"

# Two engines of ~210 kW each, as one.
[[engine]]
name = "engine"
seat = "cab"
start_s = 0.6
idle_rpm = 650
rated_rpm = 2100
power = 420000

[[pump]]
name = "pump"
engine = "engine"

[[wheel_drive]]
name = "drive"
engine = "engine"
axles = ["front_axle", "rear_axle"]
throttle = "throttle.value"
brake = "brake.value"
park = "park.value"
rimpull = 260000
rise_s = 0.5
brake_rise_s = 0.1
climb_boost = 6.0
top_speed = 13.5
engine_brake = 0
engine_drag = 45000
engine_drag_speed = 2.0
engine_drag_downshift = 0.45
shuttle_brake = 0.70
stall_rpm = 1500
gear_ratios = [6.0, 3.4, 2.0, 1.1]
reverse_ratios = [-1.1]
differential_ratio = 25

[[lamp]]
part = "tractor"
at = [0.60, 2.17, 4.06]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "tractor"
at = [-0.60, 2.17, 4.06]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "bowl"
kind = "tail"
at = [0.55, 2.26, -9.58]
aim = [0.0, -0.15, -1.0]

[[lamp]]
part = "bowl"
kind = "tail"
at = [-0.55, 2.26, -9.58]
aim = [0.0, -0.15, -1.0]

[exhaust]
part = "tractor"
at = [0.45, 3.25, 2.40]
aim = [0.0, 1.0, 0.0]

# Placeholder voice: the game's hauler recordings, until the owner's own engine is recorded.
[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.2
load_lift = 0.0
cylinders = 8
strokes = 2
ignition = "compression"
pipe_m = 1.9
muffler_m = 0.9
muffler_area = 7.0
stack_m = 1.6
packing_hz = 1000
outlet_hz = 1000
knock = 0.9
block_modes_hz = [440, 780, 1260, 1950, 2950]
valves = 1.0
turbo = 1.0
spool_s = 1.3
fan = 1.0
wander = 0.010
samples = [{{ file = "engine_hauler_1.wav", rpm = 644 }}, {{ file = "engine_hauler_2.wav", rpm = 1512, at_rpm = 1150 }}, {{ file = "engine_hauler_3.wav", rpm = 1604, at_rpm = 1400 }}, {{ file = "engine_hauler_4.wav", rpm = 1909 }}]
sample_gain = 1.11
sample_load_db = 3.0
sample_stretch = 1.3
start = {{ file = "hauler_start.wav", gain = 1.28 }}

[[pump_voice]]
pump = "pump"
whine = false
relief = {{ file = "relief_valve_hiss.wav" }}

[[drive_voice]]
driveline_whine = 0.006
driveline_hiss = 0.1
driveline_hz = 1050
driveline_speed = 8.0
driveline_hiss_hz = 410
driveline_coast = 1.0
brake_hiss = "dump_truck_hiss.wav"
brake_hiss_gain = 0.3
brake_hiss_from = 2.0
brake_hiss_pitch = 0.2
park_brake = "dump_truck_hiss.wav"
park_brake_gain = 0.3
ground_gravel = "tyres_gravel.wav"
ground_gravel_gain = 0.6
ground_speed = 3.0

[[horn]]
file = "horn_1.wav"
release_s = 5.23
pitch = 0.9
""")
    return "".join(t)


MOD_TOML = f"""# Big Dig twin-engine scraper, built by tools/build_scraper.py.
format = 2
id = "{MOD_ID}"
name = "Big Dig twin scraper"
author = "Big Dig"
version = {VERSION}

[[item]]
id = "{ITEM}"
file = "{ITEM}.toml"
"""

SOUNDS = ["engine_hauler_1.wav", "engine_hauler_2.wav", "engine_hauler_3.wav", "engine_hauler_4.wav",
          "hauler_start.wav", "relief_valve_hiss.wav", "dump_truck_hiss.wav", "tyres_gravel.wav", "horn_1.wav"]


def main():
    if os.path.isdir(OUT):
        for f in os.listdir(OUT):
            os.remove(os.path.join(OUT, f))
    else:
        os.makedirs(OUT)
    parts = build_model()
    glb = os.path.join(OUT, MESH + ".glb")
    tris, nparts = write_glb(glb, parts)
    print("model: %d triangles, %d parts" % (tris, nparts))
    files = {ITEM + ".toml": item_toml(), "mod.toml": MOD_TOML}
    for nm, text in files.items():
        with open(os.path.join(OUT, nm), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    for s in SOUNDS:
        shutil.copyfile(os.path.join(HAULER, s), os.path.join(OUT, s))
    r = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip()[-800:])
    if r.returncode:
        sys.exit(1)
    os.remove(glb)
    r = subprocess.run(["uv", "run", os.path.join(KIT, "tools", "mod_walk.py"), OUT], capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1200:])
    if r.returncode:
        sys.exit(1)


if __name__ == "__main__":
    main()
