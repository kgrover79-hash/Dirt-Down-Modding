"""Build the Mobile Sell Point: a 5 x 5 m low deck on tracks that sells whatever is dumped onto it.

  - the deck: 5 x 5 m, its top 0.70 m over the ground, a low curb round it to keep a heap on; two crawler tracks
    under it, a small operator's stand behind it and a sign post on the back left corner.
  - selling: the step script takes the loose material (grains) that lands on the deck or falls into the space over
    it through the crusher_rocks code mod's grains call (as the tracked jaw's hopper and the cold planer take loose
    soil), and pays it out with world.add_money at the game's own material prices (materials.toml `price`), times
    tune.pay. One sale (a toast) once a dump stops coming in.
  - drives like a small dozer: W/S, A/D, the game's own dozer sounds.

Run:  python tools\\build_sell_point.py
Writes mods/mobile_sell_point and installs it.
"""
import math
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mesh_io
from build_988_planer import Prims, box, cyl, cyl_x, obox

SOUNDS = os.path.join(ROOT, "reference", "dirt_town_mods_zip_new", "examples", "crawler_dozer")
OUT = os.path.join(ROOT, "mods", "mobile_sell_point")
INSTALL = os.path.join(os.environ["APPDATA"], "Dirt Town", "34204154", "mods", "mobile_sell_point")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")
MOD_ID = "mobile_sell_point"
ITEM_ID = "mobile_sell_point"
VERSION = 2

# The item frame: +x left, +y up, +z forward, the origin the deck's middle 0.60 m over the ground at rest.
GROUND = -0.60
HALF = 2.50                        # the deck, 5 x 5 m
DECK_TOP = 0.10
CURB_H = 0.30                      # the curb over the deck
CURB_T = 0.08
TRACK_X = 1.90
TRACK_W = 0.60
TRACK_R = 0.28
AXLE_Y = GROUND + TRACK_R
STATIONS, SPACING = 7, 0.70
STAND_Z = -HALF - 0.55             # the operator's stand behind the deck
EYE = (0.0, DECK_TOP + 1.70, STAND_Z)
MASS = 9000

GREEN = (1, 1, 1)                  # paint: tinted by [model] color
DARK = (0.16, 0.17, 0.18)
STEEL = (0.62, 0.63, 0.65)
BLACK = (0.08, 0.08, 0.09)
RUBBER = (0.10, 0.10, 0.10)
YELLOW = (0.95, 0.75, 0.10)
WHITE = (0.92, 0.92, 0.90)
PAINT_COLOR = (0.12, 0.50, 0.24)

SOUND_FILES = ["engine_dozer_1.wav", "engine_dozer_2.wav", "engine_dozer_3.wav", "engine_dozer_4.wav",
               "dozer_start.wav", "horn_2.wav"] + ["track_hit_%d.wav" % i for i in range(1, 25)] + \
              ["track_bed_%d.wav" % i for i in range(1, 5)]


# ------------------------------------------------------------------------------------------------------------ model
def build_mesh(path):
    pr = Prims()
    P = "sell_hull"

    def B(lo, hi, slot, col):
        pr.add(P, slot, box(lo, hi), col)

    # the deck plate and its edge beam
    B((-HALF, DECK_TOP - 0.15, -HALF), (HALF, DECK_TOP, HALF), "paint", GREEN)
    B((-HALF + 0.05, DECK_TOP + 0.001, -HALF + 0.05), (HALF - 0.05, DECK_TOP + 0.004, HALF - 0.05), "steel", STEEL)
    # chequer plate ribs, so it reads as a steel deck
    n = 12
    for i in range(n):
        x = -HALF + 0.25 + (2 * HALF - 0.5) * i / (n - 1)
        B((x - 0.02, DECK_TOP + 0.004, -HALF + 0.15), (x + 0.02, DECK_TOP + 0.014, HALF - 0.15), "steel", STEEL)
    # the curb, black and yellow in stripes
    def curb(lo, hi, along):
        a0, a1 = lo[along], hi[along]
        k = max(1, int(round((a1 - a0) / 0.5)))
        for i in range(k):
            l, h = list(lo), list(hi)
            l[along] = a0 + (a1 - a0) * i / k
            h[along] = a0 + (a1 - a0) * (i + 1) / k
            B(tuple(l), tuple(h), "trim", YELLOW if i % 2 == 0 else BLACK)
    y0, y1 = DECK_TOP, DECK_TOP + CURB_H
    curb((-HALF, y0, HALF - CURB_T), (HALF, y1, HALF), 0)
    curb((-HALF, y0, -HALF), (HALF, y1, -HALF + CURB_T), 0)
    curb((HALF - CURB_T, y0, -HALF + CURB_T), (HALF, y1, HALF - CURB_T), 2)
    curb((-HALF, y0, -HALF + CURB_T), (-HALF + CURB_T, y1, HALF - CURB_T), 2)
    # the frame under the deck: two long beams over the tracks, cross members
    for sx in (-1, 1):
        B((sx * TRACK_X - 0.22, AXLE_Y + TRACK_R + 0.02, -HALF + 0.1), (sx * TRACK_X + 0.22, DECK_TOP - 0.15, HALF - 0.1),
          "dark", DARK)
    for z in (-1.8, -0.6, 0.6, 1.8):
        B((-TRACK_X, DECK_TOP - 0.40, z - 0.10), (TRACK_X, DECK_TOP - 0.15, z + 0.10), "dark", DARK)
    # the tracks: a frame, sprocket and idler, and the belt round them
    half_len = SPACING * (STATIONS - 1) / 2
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (TRACK_X - TRACK_W / 2), sx * (TRACK_X + TRACK_W / 2)))
        B((x0 + 0.08, AXLE_Y - 0.10, -half_len), (x1 - 0.08, AXLE_Y + 0.12, half_len), "paint", GREEN)
        for z in (-half_len - 0.05, half_len + 0.05):
            pr.add(P, "dark", cyl_x((0, AXLE_Y, z), TRACK_R - 0.02, x0 + 0.04, x1 - 0.04, 20), DARK)
        # the belt: flat runs top and bottom and a half round of shoes at each end
        th = 0.06
        B((x0, GROUND, -half_len - 0.05), (x1, GROUND + th, half_len + 0.05), "rubber", RUBBER)
        B((x0, AXLE_Y + TRACK_R - th, -half_len - 0.05), (x1, AXLE_Y + TRACK_R, half_len + 0.05), "rubber", RUBBER)
        for end in (-1, 1):
            cz = end * (half_len + 0.05)
            k = 8
            for i in range(k):
                a = math.pi * (i + 0.5) / k
                c = (sx * TRACK_X, AXLE_Y - math.cos(a) * (TRACK_R - th / 2), cz + end * math.sin(a) * (TRACK_R - th / 2))
                rad = (0, -math.cos(a), end * math.sin(a))
                tan = (0, end * math.sin(a), math.cos(a))
                pr.add(P, "rubber", obox(c, (1, 0, 0), rad, tan, TRACK_W / 2, th / 2, 0.06), RUBBER)
        # grousers on the bottom run
        m = 18
        for i in range(m):
            z = -half_len + (2 * half_len) * (i + 0.5) / m
            B((x0, GROUND - 0.0, z - 0.03), (x1, GROUND + th + 0.02, z + 0.03), "rubber", RUBBER)
    # the operator's stand: a step plate, a guard rail and a control console
    sz = STAND_Z
    B((-1.0, DECK_TOP - 0.10, sz - 0.45), (1.0, DECK_TOP - 0.02, -HALF), "steel", STEEL)
    B((-1.0, DECK_TOP - 0.30, -HALF - 0.05), (1.0, DECK_TOP - 0.10, -HALF), "dark", DARK)
    for sx in (-1, 1):
        pr.add(P, "paint", cyl((sx * 0.95, DECK_TOP, sz - 0.42), (sx * 0.95, DECK_TOP + 1.05, sz - 0.42), 0.03), GREEN)
        pr.add(P, "paint", cyl((sx * 0.95, DECK_TOP + 1.05, sz - 0.42), (sx * 0.95, DECK_TOP + 1.05, -HALF), 0.03), GREEN)
    pr.add(P, "paint", cyl((-0.95, DECK_TOP + 1.05, sz - 0.42), (0.95, DECK_TOP + 1.05, sz - 0.42), 0.03), GREEN)
    pr.add(P, "paint", cyl((-0.95, DECK_TOP + 0.55, sz - 0.42), (0.95, DECK_TOP + 0.55, sz - 0.42), 0.025), GREEN)
    # the console on the left of the stand: a pedestal, a sloped panel, two levers
    cx = 0.65
    B((cx - 0.15, DECK_TOP - 0.02, sz - 0.15), (cx + 0.15, DECK_TOP + 0.95, sz + 0.12), "dark", DARK)
    pr.add(P, "dark", obox((cx, DECK_TOP + 1.0, sz + 0.02), (1, 0, 0), (0, math.cos(0.5), -math.sin(0.5)),
                           (0, math.sin(0.5), math.cos(0.5)), 0.20, 0.03, 0.17), BLACK)
    for dx in (-0.06, 0.06):
        pr.add(P, "steel", cyl((cx + dx, DECK_TOP + 1.02, sz + 0.02), (cx + dx, DECK_TOP + 1.22, sz + 0.05), 0.012), STEEL)
        pr.add(P, "trim", cyl((cx + dx, DECK_TOP + 1.22, sz + 0.05), (cx + dx, DECK_TOP + 1.27, sz + 0.06), 0.025), BLACK)
    # the engine box on the right of the stand
    B((-1.0, DECK_TOP - 0.02, sz - 0.40), (-0.45, DECK_TOP + 0.75, sz + 0.15), "paint", GREEN)
    for i in range(5):
        y = DECK_TOP + 0.15 + 0.11 * i
        B((-1.005, y, sz - 0.30), (-0.99, y + 0.05, sz + 0.05), "dark", BLACK)
    pr.add(P, "dark", cyl((-0.85, DECK_TOP + 0.75, sz - 0.25), (-0.85, DECK_TOP + 1.45, sz - 0.25), 0.05), BLACK)
    # the sign post on the back left corner: a white board with a green band, a yellow beacon on top
    px, pz = HALF - 0.12, -HALF + 0.12
    pr.add(P, "steel", cyl((px, DECK_TOP, pz), (px, DECK_TOP + 3.0, pz), 0.05), STEEL)
    B((px - 0.04, DECK_TOP + 2.0, pz - 0.6), (px + 0.04, DECK_TOP + 2.8, pz + 0.6), "trim", WHITE)
    B((px - 0.05, DECK_TOP + 2.25, pz - 0.55), (px + 0.05, DECK_TOP + 2.55, pz + 0.55), "paint", GREEN)
    pr.add(P, "trim", cyl((px, DECK_TOP + 3.0, pz), (px, DECK_TOP + 3.18, pz), 0.09), YELLOW)

    m = dict(parts=[[P, -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]], prims=[], verts=[], idx=[])
    tris = 0
    for (part, slot), (verts, idx) in pr.groups.items():
        m["prims"].append([0, slot, None])
        m["verts"].append(b"".join(verts))
        m["idx"].append(idx)
        tris += len(idx) // 3
    size = mesh_io.write_mesh(path, m)
    print("mesh: %d triangles, %s bytes" % (tris, size))


# ------------------------------------------------------------------------------------------------------------- item
def item_toml():
    half_len = SPACING * (STATIONS - 1) / 2
    y0, y1 = DECK_TOP, DECK_TOP + CURB_H

    def shape(lo, hi, grains=True, ground=True):
        c = [(a + b) / 2 for a, b in zip(lo, hi)]
        h = [(b - a) / 2 for a, b in zip(lo, hi)]
        extra = (", grains = true" if grains else "") + ("" if ground else ", ground = false")
        return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f]%s }" % (*h, *c, extra)

    shapes = [
        shape((-HALF, DECK_TOP - 0.15, -HALF), (HALF, DECK_TOP, HALF)),                       # the deck
        shape((-HALF, y0, HALF - CURB_T), (HALF, y1, HALF)),                                  # the curb
        shape((-HALF, y0, -HALF), (HALF, y1, -HALF + CURB_T)),
        shape((HALF - CURB_T, y0, -HALF + CURB_T), (HALF, y1, HALF - CURB_T)),
        shape((-HALF, y0, -HALF + CURB_T), (-HALF + CURB_T, y1, HALF - CURB_T)),
        shape((TRACK_X - 0.22, AXLE_Y - 0.10, -half_len), (TRACK_X + 0.22, DECK_TOP - 0.15, half_len), False),   # track frames
        shape((-TRACK_X - 0.22, AXLE_Y - 0.10, -half_len), (-TRACK_X + 0.22, DECK_TOP - 0.15, half_len), False),
        shape((-1.0, DECK_TOP - 0.10, STAND_Z - 0.45), (1.0, DECK_TOP - 0.02, -HALF)),         # the stand
        shape((0.50, DECK_TOP - 0.02, STAND_Z - 0.15), (0.80, DECK_TOP + 0.95, STAND_Z + 0.12)),   # console
        shape((-1.0, DECK_TOP - 0.02, STAND_Z - 0.40), (-0.45, DECK_TOP + 0.75, STAND_Z + 0.15)),  # engine box
    ]
    hits = ", ".join('"track_hit_%d.wav"' % i for i in range(1, 25))
    return f'''# Mobile Sell Point: a 5 x 5 m low deck on crawler tracks. Whatever loose material is dumped onto it is sold, at the
# game's own material prices (materials.toml), times tune.pay: its step script takes the grains through the
# crusher_rocks code mod and pays with world.add_money. Built by tools/build_sell_point.py.
#
# The item frame: +x left, +y up, +z forward, the origin the deck's middle {-GROUND:.2f} m over the ground.

name = "Mobile Sell Point"

[scripts]
step = "mobile_sell_point_step.luau"

[tune]
pay = {{ value = 1.0, min = 0.0, max = 20.0 }}             # times the game's price a cubic metre
quiet_s = {{ value = 1.0, min = 0.2, max = 10.0 }}         # a dump is sold once nothing more has come in for this long
calls = {{ value = 16.0, min = 1.0, max = 64.0 }}          # grains calls a tick (8 grains each)
log = {{ value = 1.0, min = 0.0, max = 1.0 }}

[model]
file = "mobile_sell_point.mesh"
color = [{PAINT_COLOR[0]}, {PAINT_COLOR[1]}, {PAINT_COLOR[2]}]
trim = [0.33, 0.34, 0.37]
station_color = [0.16, 0.16, 0.17]

[[body]]
name = "hull"
part = "sell_hull"
mass = {MASS}
center_of_mass = [0.0, -0.25, -0.20]
inertia_box = [{HALF:.2f}, 0.35, 2.90]
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
hull = true
sleeps = false
shape = [
{",\n".join(shapes)}
]

[[track_pair]]
name = "tracks"
x = {TRACK_X}
axle_y = {AXLE_Y:.3f}
stations = {STATIONS}
spacing = {SPACING}
radius = {TRACK_R}
width = {TRACK_W}
seat = 0.002
friction = 1.0
keyed = 1.0
shear_gain = 1
wear = 2
flat_length = {SPACING}
longitudinal_friction = 2.0
lateral_friction = 1.0
rolling_resistance = 0.05
compact_depth = 0.4

[[engine]]
name = "engine"
seat = "stand"
start_s = 0.83
idle_rpm = 800
rated_rpm = 2200
power = 110000
governor = {{ range = "range.position", range_rpm = [1300, 1800, 1800], load_rpm = 500, demand = "drive.push", demand_free = 0.3, demand_full = 0.75 }}

[[hydrostatic_drive]]
name = "drive"
engine = "engine"
tracks = "tracks"
left = "travel.left"
right = "travel.right"
brake = "brake.value"
range = {{ share = "range.value" }}
rimpull = 200000
top_speed = 2.5
stroke_s = 0.52
brake_rise_s = 0.1
pivot_speed = 0.5
turn_speed = 0.3
load_sense = 1.0

[[seat]]
name = "stand"
body = "hull"
eye = [{EYE[0]}, {EYE[1]:.2f}, {EYE[2]:.2f}]
fov_deg = 80
chase_focus = {{ body = "hull", at = [0.0, 0.0, 0.0], up = 1.5 }}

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
positions = [0.4, 0.7, 1.0]
start = 2

[[control]]
name = "horn"
label = "Horn"
kind = "hold"
key = "M"

[[filter]]
name = "travel"
throttle = "throttle.value"
steer = "steer.value"

[[recovery]]
body = "hull"
side = "front"
at = [0.0, {DECK_TOP - 0.25:.2f}, {HALF + 0.05:.2f}]
through = [1.0, 0.0, 0.0]
drawn = false

[[recovery]]
body = "hull"
side = "rear"
at = [0.0, {DECK_TOP - 0.25:.2f}, {STAND_Z - 0.50:.2f}]
through = [1.0, 0.0, 0.0]
drawn = false

[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.22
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

[[track_voice]]
speeds = {{ left = "drive.left_speed", right = "drive.right_speed" }}
hits = [{hits}]
beds = [{{ file = "track_bed_1.wav", speed = 0.5 }}, {{ file = "track_bed_2.wav", speed = 1.0 }}, {{ file = "track_bed_3.wav", speed = 1.6 }}, {{ file = "track_bed_4.wav", speed = 2.4 }}]
hit_gain = 0.8
bed_gain = 1.6
bed_stretch = 1.25
full_speed = 1.5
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


# ------------------------------------------------------------------------------------------------------------ script
STEP = r'''-- Mobile Sell Point: sells the loose material dumped onto its deck.
-- The grains (loose dirt, gravel, sand...) that land on the deck or fall into the space over it are taken through the
-- crusher_rocks code mod's grains call, as the tracked jaw's hopper takes loose soil, and paid out with world.add_money
-- at the game's own price for each material (materials.toml `price`), times tune.pay. A dump is sold, with one note
-- on screen, once nothing more has come in for tune.quiet_s.

-- materials.toml's prices; the site's other names for the same ground (space_gravel, blue_ore, blue_ore_3) too
local PRICE = {
    sand = 30, gravel = 40, clay = 10, asphalt = 10, rock = 50, roadmix = 40, concrete = 10, duff = 10,
    topsoil = 10, moraine = 10, dirt = 10, quartz = 550, quartz_gravel = 550, rusty_ore = 200, blue_ore_2 = 600,
    rusty_ore_2 = 200, space_gravel = 550, blue_ore = 200, blue_ore_3 = 200, ice = 0, snow = 0,
}
local UNKNOWN_PRICE = 10

-- the space over the deck, in the hull's frame (+x left, +y up, +z forward): inside the curb, from the deck's top
-- to 4 m over it
local X0, Y0, Z0, X1, Y1, Z1 = -%(inner).3f, %(deck).3f, -%(inner).3f, %(inner).3f, %(top).3f, %(inner).3f
local GRAINS_A_CALL = 8

local hull = machine.body("hull")
local slot: number? = nil
local slotWait = 0
local pending: { [string]: number } = {}
local pendingM3 = 0
local quiet = 0
local soldM3, soldCash = 0, 0
local lastSale = ""
local warned: { [string]: boolean } = {}

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "mobile_sell_point:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if warned[key] then return end
    warned[key] = true
    log(text)
    if loader ~= nil and loader.toast ~= nil then pcall(loader.toast, text) end
end

local function priceOf(name: string): number
    local p = PRICE[name]
    if p == nil then
        warnOnce("price:" .. name, "Sell point: no price known for " .. name .. ", paying " .. UNKNOWN_PRICE)
        return UNKNOWN_PRICE
    end
    return p
end

local function openSlot(dt: number)
    if slot ~= nil then return end
    slotWait -= dt
    if slotWait > 0 then return end
    slotWait = 1
    local p = hull:position()
    local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
    local ok, s = pcall(crusher_rocks.open, "sellpoint_" .. tostring(if okn and n then n else 0))
    if ok and s then
        slot = s
        log("crusher_rocks slot", s)
    end
end

-- what has fallen onto the deck since the last tick
local function take(): number
    local p, u, f = hull:position(), hull:up(), hull:forward()
    local got = 0
    for _ = 1, math.floor(tune.calls) do
        local ok, name, _, m3 = pcall(crusher_rocks.grains, slot, p.x, p.y, p.z, u.x, u.y, u.z, f.x, f.y, f.z,
            X0, Y0, Z0, X1, Y1, Z1, Y1, X0, Z0, X1, Z1, Y1, GRAINS_A_CALL)
        if not ok then
            warnOnce("grains", "Sell point: the crusher_rocks grains call refused: " .. tostring(name))
            return got
        end
        if not name or (m3 or 0) <= 0 then return got end
        pending[name] = (pending[name] or 0) + m3
        pendingM3 += m3
        got += m3
    end
    return got
end

local function money(n: number): string
    local s = tostring(math.floor(n + 0.5))
    local out = s:reverse():gsub("(%%d%%d%%d)", "%%1,"):reverse()
    if out:sub(1, 1) == "," then out = out:sub(2) end
    return "$" .. out
end

local function sell()
    local total, parts = 0, {}
    for name, m3 in pending do
        local cash = m3 * priceOf(name) * tune.pay
        total += cash
        if m3 >= 0.05 then table.insert(parts, string.format("%%.1f m3 %%s", m3, name)) end
    end
    local m3all = pendingM3
    pending, pendingM3 = {}, 0
    if m3all <= 0 then return end
    local bal = nil
    if world ~= nil and world.add_money ~= nil then
        local ok, b = pcall(world.add_money, total)
        if ok then bal = b else warnOnce("money", "Sell point: world.add_money refused: " .. tostring(b)) end
    else
        warnOnce("money", "Sell point: this loader has no world.add_money")
    end
    soldM3 += m3all
    soldCash += total
    lastSale = string.format("Sold %%s for %%s", table.concat(parts, ", "), money(total))
    if loader ~= nil and loader.toast ~= nil then pcall(loader.toast, lastSale) end
    log(lastSale, "balance", tostring(bal))
end

function step(dt)
    if crusher_rocks == nil or crusher_rocks.grains == nil or crusher_rocks.open == nil then
        warnOnce("mod", "Sell point: needs the tracked crusher's code mod (crusher_rocks) to take what is dumped")
        return
    end
    openSlot(dt)
    if slot == nil then return end
    if take() > 0 then quiet = 0 else quiet += dt end
    -- a trickle (the last grains settling off a dump) waits for the next dump rather than a sale of its own
    if pendingM3 >= 0.1 and (quiet >= tune.quiet_s or pendingM3 > 200) then sell() end
    if machine.occupied() and loader ~= nil and loader.show ~= nil then
        local now = if pendingM3 > 0 then string.format(", taking %%.1f m3", pendingM3) else ""
        pcall(loader.show, "sellpoint", string.format("Sell point: sold %%.1f m3 for %%s this session%%s",
            soldM3, money(soldCash), now))
    end
end
'''


def main():
    if os.path.isdir(OUT):
        for f in os.listdir(OUT):
            os.remove(os.path.join(OUT, f))
    else:
        os.makedirs(OUT)
    build_mesh(os.path.join(OUT, "mobile_sell_point.mesh"))
    open(os.path.join(OUT, "mobile_sell_point.toml"), "w", encoding="utf-8").write(item_toml())
    inner = HALF - CURB_T - 0.02
    step = STEP % dict(inner=inner, deck=DECK_TOP - 0.05, top=DECK_TOP + 4.0)
    open(os.path.join(OUT, "mobile_sell_point_step.luau"), "w", encoding="utf-8").write(step)
    for f in SOUND_FILES:
        shutil.copy2(os.path.join(SOUNDS, f), os.path.join(OUT, f))
    open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8").write(
        'format = 2\nid = "%s"\nname = "Mobile Sell Point"\nauthor = "Big Dig"\nversion = %d\n\n'
        '[[item]]\nid = "%s"\nfile = "mobile_sell_point.toml"\n' % (MOD_ID, VERSION, ITEM_ID))
    check = os.path.join(LOADER_TOOLS, "dt_check.py")
    if os.path.exists(check):
        r = subprocess.run([sys.executable, check, OUT], capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()[-600:])
    if os.path.isdir(os.path.dirname(INSTALL)):
        os.makedirs(INSTALL, exist_ok=True)
        for f in os.listdir(OUT):
            shutil.copy2(os.path.join(OUT, f), os.path.join(INSTALL, f))
        print("installed:", INSTALL)


if __name__ == "__main__":
    main()
