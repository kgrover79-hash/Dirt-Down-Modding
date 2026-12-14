"""Build Big Dig D11: the "D11" conversion (original model PeteyJ / Roughneck Modding Crew, made for a
private loader on Dirt Town 0.1.0, in the game's old dozer format) written in the game's mod format 2,
row by row as the game's own examples/crawler_dozer writes its dozer from data/machines/dozer.toml,
with the Big Dig treatment and Cat's D11 spec sheet (reference/d11_specs.txt, base D11, not the XE).

Three shop items:
    bigdig_d11      Big Dig D11 U    11U ABR universal blade, standard pitch
    bigdig_d11_u915 Big Dig D11 U 915 mm Tracks   the U on 915 mm shoes
    bigdig_d11_cd   Big Dig D11 CD   11CD carrydozer blade

From the sheet: each blade's width, height, moldboard and blade-with-arms weights, the machine's
operating weight with it, its tilt and its pitch range (carry and spread about nominal); 634 kW net
at 1800 rpm; the five speed ranges 4.0 / 5.2 / 7.0 / 9.0 / 12.2 km/h; the blade lift cylinders (2 x
170 mm at 31 000 kPa) and tilt cylinders (254 mm, the CD's 279.6 mm, at 26 700 kPa); shoes 710 mm
(915 mm on the CD). Kept from the conversion where the sheet says nothing: the lift's travel and
rates, rimpull, the hull's boxes, the seat, the hitch.

The model's blade is reshaped to each blade (tools/reshape_blade.py), painted pumpkin orange with
"Powered by AI" badges where its CAT badges were and its CAT badges and "D11" plates painted out
(tools/repaint.py, arm "d11"). Keys ramp to a full lever as the game's own machines do.

Run:  python -I tools\\build_bigdig_d11.py
"""
import math
import os
import re
import shutil
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "reference", "d11_src", "machines")
EX = os.path.join(ROOT, "reference", "dirt_town_mods_zip", "examples", "crawler_dozer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")
OUT = os.path.join(ROOT, "mods", "bigdig_d11")
MOD_ID = "bigdig_d11"

MODEL_BLADE_WIDTH = 6.77       # the conversion's [blade] width and height
MODEL_BLADE_HEIGHT = 3.45
BLADE_BELOW_PIN = 0.773        # its profile's edge under the blade pin, of that height

VARIANTS = [
    dict(id="bigdig_d11", name="Big Dig D11 U", blade="11U ABR", width=6.340, height=2.875,
         op_kg=106614, blade_kg=19875, moldboard_kg=12960, tilt_deg=18.3,
         carry_deg=46.6, nominal_deg=50.2, spread_deg=58.9, shoe=0.710, tilt_bore=0.254),
    # the U on Cat's optional 915 mm ES shoes (the user, v7). The sheet gives no weight for the wider
    # shoes; 82 shoes about 49 kg each heavier is an estimate of +4 000 kg, on the hull.
    dict(id="bigdig_d11_u915", name="Big Dig D11 U 915 mm Tracks", blade="11U ABR", width=6.340, height=2.875,
         op_kg=106614 + 4000, blade_kg=19875, moldboard_kg=12960, tilt_deg=18.3,
         carry_deg=46.6, nominal_deg=50.2, spread_deg=58.9, shoe=0.915, tilt_bore=0.254),
    dict(id="bigdig_d11_cd", name="Big Dig D11 CD", blade="11CD", width=6.704, height=3.236,
         op_kg=115307, blade_kg=23645, moldboard_kg=15622, tilt_deg=10.0,
         carry_deg=35.5, nominal_deg=55.5, spread_deg=84.0, shoe=0.915, tilt_bore=0.2796),
]
NET_POWER = 634000
RATED_RPM = 1800
RANGES_KMH = [4.0, 5.2, 7.0, 9.0, 12.2]
RANGE_RPM = [1500, 1600, 1700, 1750, 1800]
LIFT_FORCE = 2 * math.pi / 4 * 0.170 ** 2 * 31.0e6
TILT_RELIEF = 26.7e6
PUMPKIN = (0.886, 0.412, 0.082)        # repaint.py's body orange


def f3(v):
    return "[%s]" % ", ".join("%.4f" % x for x in v)


def add(a, b):
    return [x + y for x, y in zip(a, b)]


# The rear tow eye: on the hull's rear face at the middle, asset (-2.43, 0, 1.55), drawn by the game
# (the model has no eye of its own there).
REAR_EYE = (0.0, 0.40, -2.48)


def blade_eyes(mesh):
    """The model's lifting lugs on the back of the blade's top corners (a plate ~0.05 m thick across,
    its hole's pin running across the machine), in the item frame, read off the (reshaped) model as
    the cluster of small triangles there. Left, then right."""
    sys.path.insert(0, HERE)
    import numpy as np
    import repaint as rp
    parts, ranges, verts, idx = rp.load(mesh)
    R, O = rp.placements(parts)
    g = [i for i, p in enumerate(parts) if p["name"] == "d5_blade_geo"][0]
    tris = [idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0 for (pi, mat, i0, ic, v0) in ranges if pi == g]
    P = verts["p"][np.concatenate(tris)].astype(float) @ R[g].T + O[g]
    C = P.mean(1)
    area2 = np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
    out = []
    for sgn in (1, -1):
        sel = (area2 < 0.002) & (C[:, 0] > 3.85) & (C[:, 0] < 4.3) & (C[:, 1] * sgn > 2.4) & (C[:, 2] > 2.2)
        assert 40 <= sel.sum() <= 120, "blade lug not found (%d triangles)" % sel.sum()
        Q = P[sel].reshape(-1, 3)
        lo, hi = Q.min(0), Q.max(0)
        ax, ay, az = 0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]), Q[:, 2].mean()
        out.append((float(ay), float(az - 1.15), float(ax)))      # asset (fwd, left, up) -> item (x, y, z)
    return out


MODEL_SHOE = 0.710      # the model's drawn shoes (0.755 m over the part, the 710 mm shoe and its link)


def widen_shoes(mesh, shoe):
    """Draw the track shoes `shoe` m wide: each track_left_NN / track_right_NN part's own triangles
    are scaled across (the part's local y, the machine's left-right) about the part's centre."""
    sys.path.insert(0, HERE)
    import numpy as np
    import repaint as rp
    share = shoe / MODEL_SHOE
    if abs(share - 1) < 1e-6:
        return 0
    parts, ranges, verts, idx = rp.load(mesh)
    rig = tomllib.load(open(os.path.join(SRC, "dozer_rmc_d11_rig.toml"), "rb"))
    nodes = {t["node"] for t in rig["track"]}                     # the rig's drawn shoes
    shoes = {i for i, p in enumerate(parts) if p["name"] in nodes}
    assert len(shoes) == len(nodes) == 72, "expected 72 shoe parts, found %d" % len(shoes)
    done = set()
    for (pi, mat, i0, ic, v0) in ranges:
        if pi not in shoes:
            continue
        vi = np.setdiff1d(np.unique(idx[i0:i0 + ic].astype(np.int64) + v0), list(done))
        p = verts["p"][vi].astype(float)
        p[:, 1] *= share
        verts["p"][vi] = p
        n = verts["n"][vi].astype(float)
        n[:, 1] /= share
        verts["n"][vi] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        done.update(vi.tolist())
    rp.save(mesh, parts, ranges, verts, idx)
    return len(done)


def item_toml(v, d, eyes):
    body, arm, blade, wheels, tracks, drive = d["body"], d["arm"], d["blade"], d["wheels"], d["tracks"], d["drive"]
    pivot, L = arm["pivot"], arm["length"]
    frame_origin = add(pivot, [0, 0, L / 2])
    blade_origin = add(add(pivot, [0, 0, L]), arm["end_offset"])
    hull_kg = v["op_kg"] - v["blade_kg"]
    frame_kg = v["blade_kg"] - v["moldboard_kg"]
    blade_kg = v["moldboard_kg"]
    x = tracks["x"]
    ixx = frame_kg * (0.4 ** 2 + L ** 2) / 12
    inertia = [ixx, ixx + frame_kg * x * x, frame_kg * 0.32 / 12 + frame_kg * x * x]
    top_share = (v["height"] - BLADE_BELOW_PIN) / (MODEL_BLADE_HEIGHT - BLADE_BELOW_PIN)
    width_share = v["width"] / MODEL_BLADE_WIDTH
    profile = [[h * top_share if h > 0 else h, fwd] for h, fwd in blade["profile"]]
    tilt_lever = blade["tilt_lever"] * width_share
    pitch_up = v["nominal_deg"] - v["carry_deg"]       # racked back: + on the pitch axis ("pitch back")
    pitch_down = v["spread_deg"] - v["nominal_deg"]    # pitched forward
    tilt_force = math.pi / 4 * v["tilt_bore"] ** 2 * TILT_RELIEF
    top_speed = RANGES_KMH[-1] / 3.6
    lift_inertia = frame_kg * L * L / 3 + blade_kg * L * L

    hull_shapes = ",\n".join("  { box = %s, at = %s, grains = true }" % (f3(b["half"]), f3(b["center"]))
                             for b in body["hull_boxes"])
    frame_shapes = ",\n".join("  { box = %s, at = %s, ground = false, grains = true }" % (
        f3(b["half"]), f3(add(pivot, b["center"]))) for b in arm["frame_boxes"])
    lamps = "\n".join('''[[lamp]]
part = "%s"
at = %s
aim = %s
''' % (l["part"], f3(l["at"]), f3(l["aim"])) for l in d.get("lamp", []))

    return f'''# {v["name"]}: Cat D11 (base, not the XE) with the {v["blade"]} blade, in the game's mod format 2.
# Written by tools/build_bigdig_d11.py from the D11 conversion's old dozer file, row by row as the game's
# examples/crawler_dozer writes its dozer, figures from Cat's D11 spec sheet where it gives them.
# Frame: +x left, +y up, +z forward, the origin at the hull's centre, 1.15 m over the ground on its tracks.

name = "{v["name"]}"

[scripts]
step = "bigdig_d11.luau"
cab = "bigdig_d11_cab.luau"
render = "bigdig_d11_render.luau"

[tune]
hold_gain = {{ value = 10.0, min = 0.0, max = 50.0 }}
hold_release = {{ value = 0.1, min = 0.0, max = 0.5 }}
float_at_stop_deg = {{ value = 1.0, min = 0.0, max = 5.0 }}
lever_deg = {{ value = 18.0, min = 0.0, max = 45.0 }}
pedal_deg = {{ value = 14.0, min = 0.0, max = 40.0 }}
lever_s = {{ value = 0.08, min = 0.01, max = 0.5 }}
gauge_s = {{ value = 0.15, min = 0.01, max = 1.0 }}
rev_full = {{ value = 2500.0, min = 1000.0, max = 4000.0 }}
gauge_sweep_deg = {{ value = 270.0, min = 90.0, max = 330.0 }}
klonk_from = {{ value = 0.5, min = 0.0, max = 2.0 }}
klonk_hard = {{ value = 1.2, min = 0.1, max = 3.0 }}
land_from = {{ value = 0.4, min = 0.0, max = 3.0 }}
land_hard = {{ value = 1.5, min = 0.1, max = 5.0 }}
cut_grip = {{ value = 1.0, min = 0.1, max = 3.0 }}

[model]
file = "{v["id"]}.mesh"
walk = "{v["id"]}.walk.toml"
rig = "{v["id"]}_rig.toml"
axes = ["forward", "left", "up"]
offset = [0.0, -1.15, 0.0]
inside = ["cab_"]
lit = ["cab_needle_rev"]
# the hose template the conversion's private loader needed, a 2 m by 1 m cylinder at the origin: the
# rig draws hoses with it only off [[hose]] rows, which this rig has none of, so never draw it
leave_out = ["hose_segment"]
color = {f3(PUMPKIN)}
trim = [0.19, 0.19, 0.19]
station_color = [0.16, 0.16, 0.17]

[[body]]
name = "hull"
part = "d5_body"
mass = {hull_kg}
center_of_mass = [0.0, {body["com_y"]:.3f}, 0.0]
inertia_box = {f3(body["base_half"])}
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
hull = true
shape = [
{hull_shapes},
]

[[body]]
name = "push_frame"
origin = {f3(frame_origin)}
part = "d5_frame"
mass = {frame_kg}
center_of_mass = {f3(frame_origin)}
inertia = {f3(inertia)}
friction = 0.6
sleeps = false
solver = {{ velocity_steps = 40, position_steps = 8 }}
shape = [
{frame_shapes},
]

[[body]]
name = "blade"
origin = {f3(blade_origin)}
part = "d5_blade"
mass = {blade_kg}
inertia = "shapes"
cut = {{ sharpness = {blade["sharpness"]}, face = {{ width = {v["width"]:.3f}, height = {v["height"]:.3f}, thickness = {blade["thickness"]}, at = {f3(blade_origin)} }} }}
shape = [
  {{ profile = {[[round(a, 4), round(b, 4)] for a, b in profile]}, width = {v["width"]:.3f}, thickness = {blade["thickness"]}, at = {f3(blade_origin)}, grains = true }},
]

[[joint]]
name = "lift"
kind = "hinge"
parent = "hull"
child = "push_frame"
at = {f3(pivot)}
axis = [-1.0, 0.0, 0.0]
min_deg = {arm["lift_min_deg"]}
max_deg = {arm["lift_max_deg"]}

[[joint]]
name = "blade_mount"
kind = "gimbal"
parent = "push_frame"
child = "blade"
at = {f3(blade_origin)}
axes = [
  {{ name = "level", axis = [1.0, 0.0, 0.0], set = true, reads = "lift" }},
  {{ name = "tilt", axis = [0.0, 0.0, -1.0], min_deg = -{v["tilt_deg"]}, max_deg = {v["tilt_deg"]} }},
  {{ name = "pitch", axis = [-1.0, 0.0, 0.0], min_deg = -{pitch_down:.1f}, max_deg = {pitch_up:.1f} }},
]

[[ram]]
name = "lift_ram"
joint = "lift"
pump = "pump"
ask = "blade_lift.value"
rate_deg = {math.degrees(arm["lift_rate"]):.4f}
force = {LIFT_FORCE:.0f}
lever = {L:.4f}
inertia = {lift_inertia:.1f}
float_relief = {arm["float_force"]:.0f}

[[ram]]
name = "tilt_ram"
joint = "blade_mount.tilt"
pump = "pump"
ask = "blade_tilt.value"
rate_deg = {math.degrees(blade["tilt_rate"]):.4f}
force = {tilt_force:.0f}
lever = {tilt_lever:.4f}
inertia = {blade_kg * tilt_lever ** 2:.1f}

[[ram]]
name = "pitch_ram"
joint = "blade_mount.pitch"
pump = "pump"
ask = "blade_pitch.value"
rate_deg = {math.degrees(blade["pitch_rate"]):.4f}
force = {blade["pitch_force"]:.0f}
lever = {blade["pitch_lever"]}
inertia = {blade_kg * blade["pitch_lever"] ** 2:.1f}

[[track_pair]]
name = "tracks"
x = {x}
axle_y = {wheels["axle_y"]}
stations = {tracks["road_wheels"]}
spacing = {tracks["wheel_spacing"]}
radius = {wheels["radius"]}
width = {v["shoe"]}
seat = {wheels["seat"]}
friction = {wheels["friction"]}
keyed = {wheels["keyed"]}
shear_gain = {wheels["shear_gain"]}
wear = {wheels["wear"]}
flat_length = {wheels["flat_length"]}
longitudinal_friction = {tracks["longitudinal_friction"]}
lateral_friction = {tracks["lateral_friction"]}
rolling_resistance = {d["soil"]["rolling_resistance"]}
compact_depth = {d["soil"]["compact_depth"]}

[[engine]]
name = "engine"
seat = "cab"
start_s = {drive["start_s"]}
idle_rpm = {drive["engine_min_rpm"]}
rated_rpm = {RATED_RPM}
power = {NET_POWER}
governor = {{ range = "range.position", range_rpm = {RANGE_RPM}, load_rpm = {drive["load_rpm"]}, demand = "drive.push", demand_free = {drive["push_free"]}, demand_full = {drive["load_push"]} }}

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
rimpull = {drive["rimpull"]}
top_speed = {top_speed:.4f}
stroke_s = {drive["stroke_s"]}
brake_rise_s = {drive["brake_rise_s"]}
pivot_speed = {drive["pivot_speed"]}
turn_speed = {drive["turn_speed"]}
load_sense = {drive["load_sense"]}

[[seat]]
name = "cab"
body = "hull"
eye = {f3(body["cab_seat"])}
spring = {{ hz = 1.6, damping = 0.35, travel = 0.03 }}
part = "cab_seat_sprung"
fov_deg = 80
chase_focus = {{ body = "blade", at = {f3(blade_origin)}, up = 1.0 }}
float = "float"

# The controls as the game's own dozer is bound (data/bindings.toml's dozer and machines rows), with this
# player's changes to it (player/bindings.toml: throttle on the triggers, lift and tilt on RS click + RS).
[[control]]
name = "throttle"
label = "Throttle"
kind = "axis"
ends = ["reverse", "forward"]
key = "W / S"
pad = "RT / LT"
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
key = "Space"
pad = "d-pad left"
stick = "left button 2"

[[control]]
name = "range"
kind = "select"
positions = [{", ".join("%.3f" % (k / RANGES_KMH[-1]) for k in RANGES_KMH)}]
start = 2

[[control]]
name = "blade_lift"
label = "Blade lift"
kind = "axis"
ends = ["lower", "raise"]
key = "Down / Up"
pad = "RS click + RS y"
stick = "right y"

[[control]]
name = "blade_tilt"
label = "Blade tilt"
kind = "axis"
ends = ["tilt right", "tilt left"]
key = ["Left / Right", "LMB / RMB"]
pad = "RS click + -RS x"
stick = "-right x"

[[control]]
name = "blade_pitch"
label = "Blade pitch"
kind = "axis"
ends = ["pitch forward", "pitch back"]
key = "Z / X"
pad = "d-pad down / d-pad up"
stick = "right hat up / right hat down"

[[control]]
name = "horn"
label = "Horn"
kind = "hold"
key = "M"

[[control]]
name = "attach"
label = "Attachment"
kind = "press"
key = "T"

[[filter]]
name = "travel"
throttle = "throttle.value"
steer = "steer.value"

[[control]]
name = "float"
label = "Float"
kind = "toggle"
key = "N"
pad = "B"
stick = "right button 4"

[[grade_hold]]
name = "hold"
body = "hull"
edge = {{ body = "blade", across = [1.0, 0.0, 0.0], width = {v["width"]:.3f} }}
engine = "engine"
tilt_lock = true
releases = "float"
step = {arm["hold_step"]}
offset_max = {arm["hold_offset_max"]}

[[hitch]]
name = "hitch"
body = "hull"
at = {f3(d["tow"]["hitch"])}
ask_reach = {d["tow"]["ask_reach"]}
keep_reach = {d["tow"]["keep_reach"]}
couple = "attach.value"
brake = "drive.brake"

[[recovery]]
body = "hull"
side = "rear"
at = {f3(REAR_EYE)}

[[recovery]]
body = "blade"
side = "left"
at = {f3(eyes[0])}
through = [1.0, 0.0, 0.0]
drawn = false

[[recovery]]
body = "blade"
side = "right"
at = {f3(eyes[1])}
through = [1.0, 0.0, 0.0]
drawn = false

{lamps}
[[key_fob]]
part = "cab_key_fob"
length = 0.045
damping = 0.08
max_deg = 100

[[driver]]
seat = "cab"
clip = "Drive_Dozer"
on = "cab_seat_sprung"
hands = [{{ part = "cab_tiller", mark = "grip" }}, {{ part = "cab_blade_stick", mark = "grip" }}]
feet = [{{ part = "cab_pedal_decel", mark = "pad" }}, {{ part = "cab_pedal_brake", mark = "pad" }}]

[[screen]]
name = "grade_screen"
anchor = "cab_fittings"                # the D11 model's cab_dash draws nothing; its dash is in cab_fittings
needle = "cab_needle_rev"
from_needle = [-0.105, 0.072, 0.0035]
half = [0.146, 0.096]
hold = "hold"
rev = "engine.rpm"
rev_full = 2500
gauge_s = 0.15

[[light_bar]]
screen = "grade_screen"
hold = "hold"
end = "left"
at = [-0.40, 0.33, -0.10]
turn_deg = 20
height = 0.28
width = 0.05
step = 0.05

[[light_bar]]
screen = "grade_screen"
hold = "hold"
end = "right"
at = [0.40, 0.33, -0.10]
turn_deg = -20
height = 0.28
width = 0.05
step = 0.05
''', width_share, top_share


def voices_from_example():
    """the example's voice rows, as they are: everything from its [[engine_voice]] on"""
    ex = open(os.path.join(EX, "crawler_dozer.toml"), encoding="utf-8").read()
    i = ex.index("[[engine_voice]]")
    return ex[i:]


KEY_RAMP = '''
-- Big Dig: a held key reads a steady half lever on a mod machine; ramp it to a full lever over 0.3 s as
-- the game's own machines do with a held key. A stick or a pad, which reads anything else, passes.
local KEY_RAMP_S = 0.3
local keyState = {}
local function keyed(name: string, dt: number): number
	local v = machine.lever(name)
	local st = keyState[name]
	if st == nil then st = { t = 0 }; keyState[name] = st end
	if math.abs(math.abs(v) - 0.5) < 0.002 then
		st.t = math.min(st.t + dt, KEY_RAMP_S)
		return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
	end
	st.t = 0
	return v
end
local pitch = machine.ram("pitch_ram")
'''


def step_script():
    s = open(os.path.join(EX, "crawler_dozer.luau"), encoding="utf-8").read()
    s = s.replace("--!strict\n", "", 1)
    for old, new in (
        ('local cutBefore = 0\n', 'local cutBefore = 0\n' + KEY_RAMP),
        ('\tlocal handLift = machine.lever("blade_lift")\n', '\tlocal handLift = keyed("blade_lift", dt)\n'),
        ('\tlocal handTilt = machine.lever("blade_tilt")\n', '\tlocal handTilt = keyed("blade_tilt", dt)\n'),
        # the hand's asks through the ramp, where nothing else drives the ram this tick
        ('\tlevel:set(lift:command())\n',
         '\tif not floating and not hold:engaged() then\n'
         '\t\tlift:ask(handLift)\n'
         '\tend\n'
         '\tif not (hold:engaged() and hold:locked()) then\n'
         '\t\ttilt:ask(handTilt)\n'
         '\tend\n'
         '\tpitch:ask(keyed("blade_pitch", dt))\n'
         '\tlevel:set(lift:command())\n'),
    ):
        assert s.count(old) == 1, "crawler_dozer.luau: %r not found once" % old
        s = s.replace(old, new)
    return s


def render_script():
    s = open(os.path.join(EX, "crawler_dozer_render.luau"), encoding="utf-8").read()
    old = ', machine.ram("angle_ram")'
    assert s.count(old) == 1, "crawler_dozer_render.luau: the angle ram was not found once"
    return s.replace(old, "")          # the D11's blade does not angle


def run(args, isolated=True):
    r = subprocess.run([sys.executable] + (["-I"] if isolated else []) + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit("failed: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return (r.stdout + r.stderr).strip()


def main():
    d = tomllib.load(open(os.path.join(SRC, "dozer_rmc_d11.toml"), "rb"))
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    voices = voices_from_example()
    manifest = ('format = 2\nid = "%s"\nname = "Big Dig D11"\n'
                'author = "Model by PeteyJ / Roughneck Modding Crew, with permission"\nversion = 7\n' % MOD_ID)
    for v in VARIANTS:
        ID = v["id"]
        _, ws, ts = item_toml(v, d, [(0, 0, 0)] * 2)                  # the blade's shares, for the reshape
        shutil.copyfile(os.path.join(SRC, "dozer_rmc_d11_rig.toml"), os.path.join(OUT, ID + "_rig.toml"))
        mesh = os.path.join(OUT, ID + ".mesh")
        print("  " + run([os.path.join(HERE, "repaint.py"), os.path.join(SRC, "dozer_rmc_d11.mesh"), mesh, "d11"], isolated=False))
        print("  " + run([os.path.join(HERE, "reshape_blade.py"), mesh, mesh, "%.5f" % ws, "%.5f" % ts], isolated=False))
        widened = widen_shoes(mesh, v["shoe"])
        if widened:
            print("  track shoes drawn %.0f mm wide (%d vertices)" % (v["shoe"] * 1000, widened))
        eyes = blade_eyes(mesh)
        print("  blade eyes at %s and %s, rear eye at %s" % (f3(eyes[0]), f3(eyes[1]), f3(REAR_EYE)))
        text, _, _ = item_toml(v, d, eyes)
        text = text + "\n" + voices
        tomllib.loads(text)
        open(os.path.join(OUT, ID + ".toml"), "w", encoding="utf-8", newline="\n").write(text)
        walk = open(os.path.join(SRC, "dozer_rmc_d11.walk.toml"), encoding="utf-8").read()
        walk = walk.replace('"d#_body_geo"', '"d5_body_geo"')          # the conversion's placeholder part name
        walk_path = os.path.join(OUT, ID + ".walk.toml")
        open(walk_path, "w", encoding="utf-8", newline="\n").write(walk)
        print("  " + run([os.path.join(LOADER_TOOLS, "dt_walk.py"), "rehash", mesh, walk_path]))
        print("  " + run([os.path.join(HERE, "render_shop.py"), mesh, os.path.join(OUT, ID + ".jpg"), "--flu",
                          "--rig", os.path.join(OUT, ID + "_rig.toml"), "--yaw", "35", "--pitch", "24",
                          "--leave", "hose_segment"], isolated=False))
        print("  %s: %s, %d kg, blade %.2f x %.2f m (model x%.3f across, x%.3f above the pin)" % (
            ID, v["name"], v["op_kg"], v["width"], v["height"], ws, ts))
        manifest += '\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ID, ID)
    open(os.path.join(OUT, "bigdig_d11.luau"), "w", encoding="utf-8", newline="\n").write(step_script())
    shutil.copyfile(os.path.join(EX, "crawler_dozer_cab.luau"), os.path.join(OUT, "bigdig_d11_cab.luau"))
    open(os.path.join(OUT, "bigdig_d11_render.luau"), "w", encoding="utf-8", newline="\n").write(render_script())
    for w in sorted(set(re.findall(r'"([^"]+\.wav)"', voices))):
        shutil.copyfile(os.path.join(EX, w), os.path.join(OUT, w))
    open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8", newline="\n").write(manifest)
    print("built %s" % OUT)


if __name__ == "__main__":
    main()
