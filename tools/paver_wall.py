"""The wall paver, made from the 2.7 m paver: python tools/paver_wall.py <narrow paver's folder> <output folder>

One tall mould on a cross beam behind the tracks, out to the left or the right of the machine: a wall 0.25 to 1.0 m wide, in the
ground's own 0.25 m squares, and 0 to 3 m high. The mould is drawn by the render script from the step script's values; the host's
game pours the wall, whoever drives."""
import os, re, shutil, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
import prune_paint
from add_driver import box
from paver_narrow import rd, wr, once, cut, AX, DARK, STEEL, V
import numpy as np

SRC, ITEM = "concrete_paver_narrow", "concrete_wall_paver"
ZF, ZB = -3.45, -5.45                    # the mould's front and back ends
ZL = -3.80                               # the line the wall is poured at, just inside the mould
X0 = 1.70                                # the wall's near face from the machine's middle
G = -1.60                                # the ground the tracks stand on


def model(src, out):
    m = mesh_io.read_mesh(src); P = m["parts"]; name = [p[0] for p in P]
    def under(i, tops):
        while i >= 0:
            if re.match(tops, name[i]): return True
            i = P[i][1]
        return False
    gone = {i for i in range(len(P)) if under(i, r"(mould|guide_arm_[lr])$")}
    keep = [i for i in range(len(P)) if i not in gone]; at = {i: k for k, i in enumerate(keep)}
    o = dict(parts=[[name[i], at[P[i][1]] if P[i][1] >= 0 else -1, P[i][2], P[i][3]] for i in keep], prims=[], verts=[], idx=[])
    for (p, s, a), v, idx in zip(m["prims"], m["verts"], m["idx"]):
        if p in at: o["prims"].append([at[p], s, a]); o["verts"].append(v); o["idx"].append(idx)
    f = next(i for i, p in enumerate(o["parts"]) if p[0] == "frame")
    Y = next(tuple(np.frombuffer(v, V)["c"][0][:3].tolist()) for (p, s, a), v in zip(o["prims"], o["verts"]) if p == f and s == 0 and a is None and v)
    def part(n, parent):
        o["parts"].append([n, parent, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]); return len(o["parts"]) - 1
    def b(p, c, h, col=Y, slot=0): box(o, p, 1 if col is DARK else slot, (255, 255, 255) if col is DARK else col, c, h, AX)   # slot 1: the trim
    # on the frame: the cross beam's sleeve and its hangers
    for sx in (1, -1): b(f, (sx * 1.10, 0.20, -3.13), (0.09, 0.40, 0.09))
    b(f, (0, -0.16, -3.13), (1.25, 0.16, 0.13))
    beam = part("wall_beam", f); b(beam, (0, -0.16, -3.13), (1.24, 0.11, 0.08), STEEL, 3)
    car = part("wall_car", f)                                    # everything that goes across with the mould; x 0 is the wall's middle
    b(car, (0, -0.16, -3.13), (0.20, 0.21, 0.17))
    car = part("wall_hang", car)                                 # the mould under its block: paver_legs.py stands it upright
    b(car, (0, -0.44, -3.33), (0.20, 0.68, 0.09)); b(car, (0, -0.90, -3.33), (0.60, 0.07, 0.06), DARK); b(car, (0, -0.35, -3.33), (0.60, 0.07, 0.06), DARK)
    LEN, MID = (ZF - ZB) / 2, (ZF + ZB) / 2
    for side, sx in (("a", 1), ("b", -1)):                       # the two faces; each slides half the wall's width out
        face = part("wall_" + side, car)
        for k, n in enumerate(("1", "2", "3")):                  # three panels, one behind the other, that run up past each other
            q = part("wall_%s%s" % (side, n), face); x = sx * (0.03 + 0.045 * (2 - k))
            b(q, (x, G + 0.03 + 0.525, MID), (0.018, 0.525, LEN), Y if k != 1 else (225, 225, 225))
            for z in (ZF - 0.12, MID, ZB + 0.12): b(q, (x + sx * 0.02, G + 0.56, z), (0.022, 0.52, 0.035), DARK)
            for y in (0.07, 1.03): b(q, (x + sx * 0.02, G + y, MID), (0.022, 0.035, LEN), DARK)
            b(q, (sx * (0.10 + 0.05 * (2 - k)), G + 0.58, ZF + 0.06), (0.04, 0.53, 0.05), STEEL, 3)
        b(face, (sx * 0.12, G + 0.72, ZF + 0.14), (0.05, 0.25, 0.04), DARK)
    top = part("wall_top", car)                                  # the finishing pan, drawn at the wall's top: y 0 is the ground
    for k in range(4):
        q = part("wall_pan%d" % (k + 1), top); b(q, (0, G + 0.03, MID), (0.125, 0.03, LEN - 0.02), STEEL, 3)
    hop = part("wall_hop", car)                                  # the hopper over the panels
    for sx in (1, -1): b(hop, (sx * 0.52, G + 1.42, -3.95), (0.025, 0.26, 0.45))
    for z in (-3.52, -4.38): b(hop, (0, G + 1.42, z), (0.52, 0.26, 0.025))
    b(hop, (0, G + 1.20, -3.95), (0.52, 0.04, 0.45), DARK)
    b(hop, (0, G + 1.14, -3.60), (0.62, 0.04, 0.05), DARK); b(hop, (0, G + 1.14, -4.70), (0.62, 0.04, 0.05), DARK); b(hop, (0, G + 1.14, -4.30), (0.05, 0.03, 0.42), DARK)
    for x in (-0.07, 0.07):                                      # the vibrators, shaken by the render script
        q = part("wall_vib_%s" % ("l" if x > 0 else "r"), hop); b(q, (x, G + 1.55, -3.70), (0.03, 0.22, 0.03), DARK)
    mesh_io.write_mesh(out, o)


def row(t, kind, name):
    """The item file without the [[kind]] row of that name."""
    k = [(x.start(), x.end()) for x in re.finditer(r"(?ms)^\[\[%s\]\]\n.*?(?=^\[|\Z)" % kind, t)]
    hit = [(a, b) for a, b in k if re.search(r'(?m)^(name|part|joint) *= *"%s"' % name, t[a:b])]
    assert len(hit) == 1, (kind, name, len(hit))
    return t[:hit[0][0]] + t[hit[0][1]:]


TUNE = '''# This machine's own settings
start_height = { value = 1.0, min = 0.1, max = 3.0 }       # m, the wall's height on a new machine
start_width = { value = 0.5, min = 0.25, max = 1.0 }       # m, its width on a new machine
height_rate = { value = 0.35, min = 0.05, max = 1.0 }      # m/s the height changes while Up or Down is held
log = { value = 1, min = 0, max = 1 }                      # 1: lines in mods\\modloader.log every few seconds (diagnostics)
max_pave_speed = { value = 1.2, min = 0.1, max = 3.0 }     # m/s before the driver is told to slow down
string_tol = { value = 0.04, min = 0.01, max = 0.20 }      # m off the stringline before the console's arrows say which way to steer
load_m3 = { value = 8, min = 4, max = 12 }                 # m3 in a ready-mix truckload, for the job readout

'''
VALUES = "".join('[[value]]\nname = "%s"%s# %s\n\n' % (n, " " * (14 - len(n)), c) for n, c in (
    ("kit_work", "2 while the wall is poured, 0 not"),
    ("wall_x", "m from the machine's middle to the wall's middle, + left: where the mould is now"), ("wall_up", "m the mould is lifted off the ground"),
    ("wall_h", "m, the height the mould's panels stand at"), ("wall_w", "m, the wall's width, in quarters"),
    ("wall_top", "m, the level of the wall's top on the site"), ("wall_set", "m, the height set; under 0 for a wall on the right")))


def item(t):
    t = re.sub(r"(?ms)\A.*?^name = ", '''# Concrete Wall Paver: a slipform machine for a wall beside it, left or right, by the Realistic Gaming Crew.
# Made by tools/paver_wall.py from the 2.7 m paver: see that file.
#
# The wall is poured through the mod loader's extended Luau, on the host's game, up to 1 m at a time in each 0.25 m square of the
# ground, until it has its height. Its width goes in those squares. Concrete is free.

name = ''', t, count=1)
    t = once(t, 'name = "Concrete Paver 2.7 m"', 'name = "Concrete Wall Paver"').replace('"' + SRC, '"' + ITEM)
    t = cut(t, "slab_thickness = {", "[model]", TUNE)
    for k, n in (("body", "mould"), ("joint", "mould_lift"), ("ram", "mould_ram"), ("body", "guide_arm_l"), ("joint", "guide_l"), ("ram", "guide_ram_l"),
                 ("body", "guide_arm_r"), ("joint", "guide_r"), ("ram", "guide_ram_r"), ("key_fob", "guide_chain_l"), ("key_fob", "guide_chain_r"),
                 ("grade_hold", "hold"), ("control", "mist"), ("control", "grooves"), ("value", "kit_mode"), ("value", "kit_slope"), ("value", "kit_work")): t = row(t, k, n)
    i = t.index('[[value]]\nname = "cruise_on"'); t = t[:i] + VALUES + t[i:]
    t = once(t, 'name = "kit_lift"\nlabel = "Mould lower / raise"', 'name = "height"\nlabel = "Wall lower / higher"')
    t = once(t, 'name = "grade_lock"\nlabel = "Grade lock"\nshows = "grade_lock.value"', 'name = "grade_lock"\nlabel = "Hold the top level"\nshows = "grade_lock.value"')
    t = once(t, 'name = "widen"\nlabel = "Match old slab"\nshows = "widen.value"\nkind = "toggle"', 'name = "side"\nlabel = "Wall on the left / right"\nkind = "press"')
    t = once(t, 'label = "Transport mode (mould up, no paving)"', 'label = "Transport mode (mould in behind, no pouring)"')
    i = t.index('[[control]]\nname = "pave"')
    t = t[:i] + '[[control]]\nname = "width"\nlabel = "Wall narrower / wider"\nkind = "axis"\nends = ["narrower", "wider"]\nkey = "End / Home"\n\n' + t[i:]
    t = re.sub(r'chase_focus = \{ body = "mould", at = \[[^\]]*\], up = 1.5 \}', 'chase_focus = { body = "hull", at = [0.0, -0.900, -2.00], up = 1.5 }', t)
    t = once(t, "mass = 14000\ncenter_of_mass = [0.0, -0.30, 0.35]", "mass = 17000\ncenter_of_mass = [0.0, -0.40, 0.10]")
    for w in ("mould_", "guide_", "slab_", "grade_hold"): assert w not in re.sub(r"#[^\n]*", "", t).replace("gauge_tab_mould", ""), w
    return t


STEP_1 = '''-- Concrete Wall Paver: the seat's side (step script, on the game of whoever drives). Made by tools/paver_wall.py.
-- It moves the mould (which side, how wide, how high), drives the machine and says when to pour; the host's game pours, in the
-- render script, from the values set here.
local X0, LAY_Z, GROUND = %.2f, %.2f, %.2f        -- the wall's near face, the line it is poured at, the tracks' ground
local PARK_UP = 0.35
local hull = machine.body("hull")
local steerRam, statusRam = machine.ram("steer_mode_ram"), machine.ram("status_ram")
local switchARam, switchBRam, stringRam = machine.ram("switch_a_ram"), machine.ram("switch_b_ram"), machine.ram("string_ram")
local steerMode = 0
local MODE_NAMES = { "Steering: all pods", "Steering: front pods", "Steering: rear pods", "Steering: crab" }
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil
local now, lastToast, lastWarnAt, logWait = 0, {}, -100, 0
local stringOn, strX, strZ, strRX, strRZ, strOff = false, 0, 0, 1, 0, 0
local was = {}
local coolant, hydOil, lugFor = 0.08, 0.06, 0
local pour = { dist = 0, m3 = 0, time = 0, on = false }
local wall = { x = machine.value("wall_x"), up = machine.value("wall_up"), h = machine.value("wall_h"), w = machine.value("wall_w"), top = machine.value("wall_top"),
    work = machine.value("kit_work"),
    ground = nil :: number?, base = 0, hold = nil :: number?, said = 0, held = false, ready = false, spot = nil :: any, side = nil :: any, set = nil :: any, bare = 0, none = false }
-- the height set and the side share one saved value: its sign is the side (the game allows a machine 32 of them)
local setV = machine.value("wall_set")
local function sideNow(): number return if setV:get() < 0 then -1 else 1 end
wall.side = { get = function(_: any): number return sideNow() end, set = function(_: any, v: number) setV:set(v * math.max(0.01, math.abs(setV:get()))) end }
wall.set = { get = function(_: any): number return math.abs(setV:get()) end, set = function(_: any, v: number) setV:set(sideNow() * math.max(0.01, v)) end }
local kit = { cruiseOn = machine.value("cruise_on"), cruise = false }

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then pcall(loader.log, "%s:", ...) end
end
local function warnEvery(key: string, every: number, text: string)
    local t = lastToast[key]
    if t == nil or now - t >= every then
        lastToast[key], lastWarnAt = now, now
        machine.toast(text)
        log(text)
    end
end
local function toWorld(lx: number, ly: number, lz: number)
    local p, u, f, r = hull:position(), hull:up(), hull:forward(), hull:right()
    return p.x - r.x * lx + u.x * ly + f.x * lz, p.y - r.y * lx + u.y * ly + f.y * lz, p.z - r.z * lx + u.z * ly + f.z * lz
end
local function materialAt(x: number, y: number, z: number)
    if terrain.material == nil then return nil end
    local ok, name = pcall(terrain.material, x, y, z)
    return if ok then name else nil
end

''' % (X0, ZL, G, ITEM)
STEP_2 = '''
local TOGGLES = { "lights", "beacon", "work_lights", "vibrators", "estop", "stringline" }
local function lever(name: string): boolean
    local ok, v = pcall(machine.lever, name)
    return ok and type(v) == "number" and v >= 0.5
end
local function engineLoad(): number
    return math.clamp(math.max(machine.pump_load(), math.abs(kit.pedal:get() * machine.forward_speed()) / FULL_SPEED), 0, 1)
end
local function dial(ram, joint: string, target: number)
    local d = target - machine.joint(joint)
    if math.abs(d) > 0.5 then ram:ask(math.clamp(d / 10, -1, 1), 1) end
end

function start()
    steerMode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 3)
    for _, n in TOGGLES do was[n] = lever(n) end
    if wall.w:get() < 0.2 then          -- a new machine
        wall.w:set(math.round(tune.start_width * 4) / 4)
        wall.set:set(tune.start_height)
        wall.up:set(PARK_UP)
    end
    wall.hold = if lever("grade_lock") and wall.top:get() ~= 0 then wall.top:get() else nil
end

function wall.say()
    machine.toast(string.format("Wall %.2f m high, %.2f m wide, on the %s", wall.set:get(), wall.w:get(), if wall.side:get() > 0 then "left" else "right"))
end

-- The ground the machine runs on, between its tracks beside the mould, followed over half a metre: the wall's height is from there
function wall.follow(dt: number)
    local sum, n = 0, 0
    for k = -1, 1 do
        local x, _, z = toWorld(k * 0.4, GROUND, LAY_Z + 1)
        local h = if hasTerrain then terrain.height(x, z) else nil
        if h ~= nil then sum += h n += 1 end
    end
    if n == 0 then return end
    local h = sum / n
    local g = wall.ground or h
    wall.ground = if math.abs(h - g) > 1 then h else g + (h - g) * math.min(1, math.abs(machine.speed()) * dt / 0.5 + 0.01)
end

-- The mould: the height and the width by hand, the side, and its way out, across and in. It goes across behind the machine with its
-- panels down, never through the frame.
function wall.move(dt: number, seated: boolean, transport: boolean)
    local side, set, w = wall.side:get(), wall.set:get(), wall.w:get()
    local pouring = wall.work:get() > 0.5
    if seated then
        local hand = machine.lever("height")
        if math.abs(hand) > 0.1 then
            local new = math.clamp(set + hand * tune.height_rate * dt, 0, 3)
            if wall.hold ~= nil then wall.hold += new - set end
            set = new
            wall.said = 0.4
        end
        local wide = machine.lever("width")
        if math.abs(wide) > 0.5 and not wall.held then
            w = math.clamp(w + (if wide > 0 then 0.25 else -0.25), 0.25, 1)
            wall.w:set(w)
            wall.said = 0.05
        end
        wall.held = math.abs(wide) > 0.5
        if machine.pressed("side") then
            if pouring then machine.toast("Stop the pour (N) before changing sides")
            else
                side = -side
                wall.side:set(side)
                wall.said = 0.05
            end
        end
        if wall.said > 0 then
            wall.said -= dt
            if wall.said <= 0 then wall.set:set(math.round(set * 100) / 100) wall.say() else wall.set:set(set) end
        end
    end
    local x, up, h = wall.x:get(), wall.up:get(), wall.h:get()
    local goal = if transport then 0 else side * (X0 + w / 2)
    local across = math.abs(goal - x) > 0.3 or transport
    local ground = wall.ground or 0
    local tall = if across then 0 elseif wall.hold ~= nil then math.clamp(wall.hold - ground, 0, 3) else set
    h += math.clamp(tall - h, -1.2 * dt, 1.2 * dt)
    local lift = if across then PARK_UP else 0          -- a change of width only slides the faces
    if not across or h <= 1 then
        up += math.clamp(lift - up, -0.4 * dt, 0.4 * dt)
        if up >= PARK_UP - 0.01 or not across then x += math.clamp(goal - x, -0.8 * dt, 0.8 * dt) end
    end
    wall.x:set(x) wall.up:set(up) wall.h:set(h)
    wall.ready = not transport and math.abs(goal - x) < 0.15 and up < 0.02
    wall.top:set(wall.hold or ground + set)
end

-- Is the wall coming up? A spot on its line is kept and looked at once it is 3 m behind, where the host's game has had its time.
function wall.check()
    local spot = wall.spot
    if spot == nil then
        local x, _, z = toWorld(wall.x:get(), GROUND, LAY_Z)
        wall.spot = { x = x, z = z, top = wall.top:get(), at = pour.dist }
        return
    end
    if pour.dist - spot.at < 3 or spot.at < 1 then
        if spot.at < 1 then wall.spot = nil end
        return
    end
    wall.spot = nil
    local h = terrain.height(spot.x, spot.z)
    if h == nil then return end
    if spot.top - h > 0.3 or materialAt(spot.x, h - 0.05, spot.z) ~= "concrete" then wall.bare += 1 else wall.bare, wall.none = 0, false end
    if wall.bare >= 2 then
        local guest = loader ~= nil and loader.is_host ~= nil and not loader.is_host()
        if not wall.none then log(string.format("the wall is not coming up: top %.2f, ground %.2f there", spot.top, h)) end
        wall.none = true
        warnEvery("bare", 10, if guest then "Host's game stopped pouring: stop and order a new paver" else "The wall isn't coming up: stop and drive that part again")
    end
end

-- Cruise: full ahead in the range picked (X), let go by the brake, reverse or whatever stops the pour
function kit.travel(dt: number, laying: boolean, estop: boolean)
    local throttle, share = machine.lever("throttle"), machine.lever("range")
    local range = if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4
    local stop: string? = nil
    if estop then stop = "emergency stop"
    elseif not machine.running() then stop = "engine stopped"
    elseif not machine.occupied() then stop = "seat empty"
    elseif machine.lever("brake") > 0.1 then stop = "brake"
    elseif throttle < -0.1 then stop = "reverse"
    elseif laying and range == 4 then stop = "range 4 is too fast to pour"
    elseif laying and wall.none then stop = "the wall isn't coming up" end
    local pressed = machine.occupied() and machine.pressed("cruise")
    if kit.cruise and (pressed or stop ~= nil) then
        kit.cruise = false
        if machine.occupied() then machine.toast(if stop ~= nil then "Cruise off: " .. stop else "Cruise off") end
    elseif pressed then
        if stop ~= nil then machine.toast("No cruise: " .. stop) else
            kit.cruise = true
            machine.toast(string.format("Cruise on, range %d (X, brake or reverse to stop)", range))
        end
    end
    local ask = if kit.cruise then 1 elseif math.abs(throttle) < 0.03 then 0 else math.clamp(throttle, -1, 1)
    kit.go(ask * share * TOP_SPEED, range, laying, dt)
    kit.cruiseOn:set(if kit.cruise then 1 else 0)
end

function step(dt)
    now += dt
    local seated, running = machine.occupied(), machine.running()
    local transport = machine.lever("transport_mode") >= 0.5
    local sw = {}
    for _, n in TOGGLES do sw[n] = lever(n) end
    local vibrOn, estop = not sw.vibrators, sw.estop
    if sw.vibrators ~= was.vibrators then machine.toast(vibrOn and "Vibrators on" or "Vibrators off (J)") end
    if sw.estop ~= was.estop then machine.toast(estop and "EMERGENCY STOP: pouring off (P to release)" or "Emergency stop released") end
    if seated and machine.pressed("steer_mode_next") then
        steerMode = (steerMode + 1) % 4
        machine.toast(MODE_NAMES[steerMode + 1])
    end
    if seated then dial(steerRam, "steer_mode", steerMode * 30) end

    wall.follow(dt)
    local want = machine.lever("grade_lock") >= 0.5
    if want ~= (wall.hold ~= nil) and seated and wall.ground ~= nil then
        wall.hold = if want then wall.ground + wall.set:get() else nil
        machine.toast(if want then "Top held level here (G to follow the ground)" else "Top follows the ground again")
    end
    wall.move(dt, seated and running and not estop, transport)
    local paveOn = machine.lever("pave") >= 0.5 and not estop and not transport
    if paveOn and wall.hold ~= nil and wall.ground ~= nil and (wall.hold - wall.ground > 3.02 or wall.hold - wall.ground < 0.05) then
        warnEvery("reach", 8, if wall.hold > wall.ground + 1 then "Level top is over 3 m up here: G to let it follow" else "Ground is up at the level top here")
    end
    kit.travel(dt, paveOn, estop)
    kit.steer(if paveOn then 0 else 1, dt)

    if sw.stringline ~= was.stringline then
        stringOn = sw.stringline
        if stringOn then
            local x, _, z = toWorld(wall.x:get(), GROUND, LAY_Z)
            local r = hull:right()
            local rl = math.max(1e-6, math.sqrt(r.x * r.x + r.z * r.z))
            strX, strZ, strRX, strRZ = x, z, r.x / rl, r.z / rl
        end
        machine.toast(if stringOn then "Stringline set: the wall's line is held (T)" else "Stringline cleared")
    end
    strOff = 0
    if stringOn then
        local x, _, z = toWorld(wall.x:get(), GROUND, LAY_Z)
        strOff = (x - strX) * strRX + (z - strZ) * strRZ
        if math.abs(strOff) > tune.string_tol * 2.5 then
            warnEvery("string", 6, string.format("Stringline: steer %s, %.2f m off", strOff > 0 and "left" or "right", math.abs(strOff)))
        end
    end

    local speed = machine.forward_speed()
    local laying = paveOn and running and wall.ready
    local pouring = laying and speed > 0.01
    wall.work:set(if laying then 2 else 0)
    if paveOn ~= pour.on then
        pour.on = paveOn
        if paveOn then
            pour.dist, pour.m3, pour.time, wall.bare, wall.none, wall.spot = 0, 0, 0, 0, false, nil
            machine.toast(if hasTerrain then string.format("Pouring: %.2f m high, %.2f m wide, %s side", wall.set:get(), wall.w:get(), if wall.side:get() > 0 then "left" else "right")
                else "No pouring: Extended Luau is off")
        elseif pour.dist >= 1 then
            machine.toast(string.format("Wall done: %.1f m, %.1f m3 (%.1f loads), %d:%02d", pour.dist, pour.m3, pour.m3 / tune.load_m3, pour.time // 60, pour.time // 1 % 60))
        end
    end
    if pouring then
        pour.dist += speed * dt
        pour.time += dt
        pour.m3 += speed * dt * wall.w:get() * (if wall.hold ~= nil and wall.ground ~= nil then math.clamp(wall.hold - wall.ground, 0, 3) else wall.set:get())
        if hasTerrain then wall.check() end
        if speed > tune.max_pave_speed then warnEvery("fast", 8, "Slow down: the wall can't keep up") end
        if not vibrOn then warnEvery("vibr", 20, "Vibrators off: the wall won't consolidate (J)") end
    end

    -- the gauges' heat, the switches and the lamps, for the render script's dials
    local load = if running then engineLoad() else 0
    local hot = if running then 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 else 0.06
    coolant += (hot - coolant) * math.min(1, dt / (if running then 30 else 240))
    hydOil += (hot - 0.04 - hydOil) * math.min(1, dt / (if running then 70 else 360))
    lugFor = if running and load > 0.95 then lugFor + dt else 0
    if running and coolant > 0.92 then warnEvery("overheat", 10, "Engine overheating: ease off and let it idle") end
    if lugFor > 8 then warnEvery("lug", 15, "Engine lugging: drop a range or slow down") end
    dial(switchARam, "switch_a", 4 * ((sw.lights and 1 or 0) + (sw.beacon and 2 or 0) + (sw.work_lights and 4 or 0) + (vibrOn and 8 or 0)))
    dial(switchBRam, "switch_b", 4 * ((estop and 2 or 0) + (stringOn and 4 or 0)))
    dial(stringRam, "string_off", 30 + math.clamp(strOff * 100, -30, 30))
    dial(statusRam, "status", 4 * ((paveOn and 1 or 0) + (wall.hold ~= nil and 2 or 0) + (transport and 4 or 0) + ((now - lastWarnAt < 3 or estop) and 8 or 0)))
    for _, n in TOGGLES do was[n] = sw[n] end
    logWait -= dt
    if logWait <= 0 then
        logWait = 5
        if pouring then log(string.format("pouring: speed %.2f m/s, %.1f m, %.1f m3, %.2f high, %.2f wide, side %d, top %.2f, ground %.2f",
            speed, pour.dist, pour.m3, wall.set:get(), wall.w:get(), wall.side:get(), wall.top:get(), wall.ground or 0)) end
    end
end
'''


def bare(s):
    """The script without its comments (none of these lines has -- in a text)."""
    s = re.sub(r"(?m)^[ \t]*--(?!!)[^\n]*\n", "", s)
    return re.sub(r"(?m)[ \t]+-- [^\n\"]*$", "", s)


def step(s):
    s = bare(s)
    drive = s[s.index("kit.pedal, kit.parked, kit.revs ="):s.index("function kit.travel(")]
    drive = once(drive, "elseif down then -LAY_Z else 0", "elseif down then -LAY_Z else 0")
    return STEP_1 + "-- the drive and the steering are the slab pavers' own\n" + drive + STEP_2


GROUNDWORK = '''-- ---- the wall, poured on the host's game ------------------------------------------------------------------------------------
-- Every 5 cm the ground's squares whose middles lie in the wall, on the line LAY_Z, are taken down with the level their top is to have.
-- A square must read concrete before it is raised. The game's ground has 4 layers a square at most, and anything poured on a square
-- that is full only thickens what lies on top: loose ground there is swapped for concrete first, taken out and filled in one go, so the
-- height never changes and nothing slides in; deeper each time it still reads loose. Then it is raised, 1 m at most at a time.
local groundWork
do
    local LAY_Z, GROUND = %.2f, %.2f
    local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }
    local C = 0.25
    local RING = 256
    local SWAP = { 0.3, 0.7, 1.5, 3, 5 }           -- m of ground swapped for concrete: the first try, the second...
    local LAG = 20                                 -- ticks until the ground can be read after a change
    local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil
    local hull = machine.body("hull")
    local workV, topV, xV, wV = machine.value("kit_work"), machine.value("wall_top"), machine.value("wall_x"), machine.value("wall_w")
    local concreteId: number? = nil
    local dabs, dabNext, dabbed, dabDeep = {}, 1, 0, 0
    local ring = table.create(RING, false)
    local head, tail = 1, 0                        -- the squares being filled
    local seen, seenOld, seenN = {}, {}, 0         -- squares taken down lately
    local clock, lastX, lastZ, lastTop, wasOn = 0, 0, 0, 0, false
    local laid, edits, done, lost, swapped, logWait = 0, 0, 0, 0, 0, 0

    local function log(...)
        if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then pcall(loader.log, "%s (host):", ...) end
    end
    local function materialAt(x: number, y: number, z: number)
        local ok, name, id = pcall(terrain.material, x, y, z)
        if ok then return name, id end
        return nil, nil
    end

    -- takes `cut` m off the square and puts `put` m of material `id` on, all before the game moves the ground
    local function swap(x: number, z: number, cut: number, put: number, id: number)
        terrain.dig(x, z, 0.12, cut)
        edits += 1
        while put > 0.001 do
            local m = math.min(1, put)
            terrain.fill(x, z, 0.12, m, id)
            edits += 1
            put -= m
        end
    end

    -- concrete has no fixed number: read off the ground if there is any about, else small dabs of each number behind the tracks
    -- until one reads concrete; the dabs are taken up again
    local function findConcrete(p, f, r)
        for _, d in dabs do
            if d.at > 0 and clock - d.at >= 20 then
                d.at = -1
                local h = terrain.height(d.x, d.z) or d.h
                local name = materialAt(d.x, h - 0.02, d.z)
                if d.deep > 0 then
                    if d.was ~= nil then swap(d.x, d.z, d.deep, d.deep, d.was) end
                elseif h > d.h + 0.005 then terrain.dig(d.x, d.z, 0.12, h - d.h) edits += 1 end
                if name == "concrete" and concreteId == nil then
                    concreteId = d.id
                    log("concrete is material", d.id, "on this site (test dab)")
                end
            end
        end
        if concreteId ~= nil or clock < dabbed then return end
        dabbed = clock + 3
        if dabNext > 16 then
            dabNext, dabbed = 1, clock + 60
            dabDeep = if dabDeep == 0 then 0.7 elseif dabDeep < 1 then 3 else 0
            table.clear(dabs)
            return
        end
        local k = dabNext - 1
        local lx, lz = (k %% 4 - 1.5) * 0.5, LAY_Z - 0.5 * (k // 4)
        local x, z = p.x - r.x * lx + f.x * lz, p.z - r.z * lx + f.z * lz
        x, z = (x // C + 0.5) * C, (z // C + 0.5) * C
        local h = terrain.height(x, z)
        if h ~= nil then
            local name, id = materialAt(x, h - 0.05, z)
            if name == "concrete" and id ~= nil then
                concreteId = id
                log("concrete is material", id, "on this site (read off the ground)")
                return
            end
            if dabDeep > 0 then swap(x, z, dabDeep, dabDeep, CANDIDATES[dabNext]) else
                terrain.fill(x, z, 0.12, 0.05, CANDIDATES[dabNext])
                edits += 1
            end
            dabs[dabNext] = { id = CANDIDATES[dabNext], x = x, z = z, h = h, at = clock, deep = dabDeep, was = id }
        end
        dabNext += 1
    end

    -- the squares on the line at this spot; the middle of the wall is at (x, z), (ax, az) points across it
    local function take(x: number, z: number, ax: number, az: number, top: number)
        local long = math.abs(ax) + math.abs(az)
        local half = math.max(wV:get(), C * long) / 2        -- a slanting wall is never thinner than a square is across its corners
        local reach = half + 0.1
        local x0, x1 = (x - math.abs(ax) * reach - 0.1) // C, (x + math.abs(ax) * reach + 0.1) // C
        local z0, z1 = (z - math.abs(az) * reach - 0.1) // C, (z + math.abs(az) * reach + 0.1) // C
        for ix = x0, x1 do
            local dx = (ix + 0.5) * C - x
            for iz = z0, z1 do
                local dz = (iz + 0.5) * C - z
                local across, along = dx * ax + dz * az, dz * ax - dx * az
                if across >= -half and across < half and along < 0.13 and along > -0.13 then
                    local key = ix * 1000003 + iz
                    if seen[key] == nil and seenOld[key] == nil and tail - head < RING - 2 then
                        if seenN >= 200 then
                            seen, seenOld, seenN = seenOld, seen, 0
                            table.clear(seen)
                        end
                        seen[key] = true
                        seenN += 1
                        tail += 1
                        ring[tail %% RING + 1] = { (ix + 0.5) * C, (iz + 0.5) * C, top, clock, 0, 0 }      -- ..., next look, swaps, fills
                    end
                end
            end
        end
    end

    local function fill()
        local before = edits
        for _ = 1, math.min(8, tail - head + 1) do
            if edits - before >= 20 then return end      -- the rest next frame
            local q = ring[head %% RING + 1]
            ring[head %% RING + 1] = false
            head += 1
            local more = true
            if clock >= q[4] then
                local x, z = q[1], q[2]
                local h = terrain.height(x, z)
                local need = if h ~= nil then q[3] - h else 0
                q[4] = clock + LAG
                if h == nil or need > 4 or q[6] >= 6 then
                    more = false
                    lost += 1
                    if lost %% 20 == 1 then log(string.format("left out at (%%.2f, %%.2f): top %%.2f, ground %%.2f, %%d swaps", x, z, q[3], h or -1, q[5])) end
                elseif need < -0.5 then                           -- a bank higher than the wall: left alone
                    more = false
                    done += 1
                elseif materialAt(x, h - 0.02, z) ~= "concrete" then
                    if q[5] >= #SWAP then q[6] = 99 q[4] = clock else
                        q[5] += 1
                        local over = math.max(0, -need)
                        swap(x, z, over + SWAP[q[5]], SWAP[q[5]], concreteId)
                        swapped += 1
                    end
                elseif need > 0.02 then
                    q[6] += 1
                    laid += math.max(0, terrain.fill(x, z, 0.12, math.min(1, need), concreteId) or 0)
                    edits += 1
                else
                    more = false
                    done += 1
                end
            end
            if more then
                tail += 1
                ring[tail %% RING + 1] = q
            end
        end
    end

    groundWork = function(dt: number)
        if not hasTerrain or loader == nil or loader.is_host == nil or not loader.is_host() then return end
        clock += dt * 60
        local on = workV:get() > 1.5 and machine.running()
        if on or #dabs > 0 then
            local p, f, r = hull:position(), hull:forward(), hull:right()
            if concreteId == nil or (#dabs > 0 and dabs[#dabs].at > 0) then findConcrete(p, f, r) end
            if on then
                local fl = math.max(0.01, math.sqrt(f.x * f.x + f.z * f.z))
                local lx = xV:get()
                local x, z = p.x - r.x * lx + f.x * LAY_Z, p.z - r.z * lx + f.z * LAY_Z
                local top = topV:get()
                if not wasOn then
                    table.clear(seen) table.clear(seenOld)
                    seenN, lastX, lastZ, lastTop = 0, x, z, top
                    log(string.format("pouring: %%.2f wide, top %%.2f, %%s side", wV:get(), top, if lx > 0 then "left" else "right"))
                end
                local gone = math.sqrt((x - lastX) ^ 2 + (z - lastZ) ^ 2)
                if gone > 3 then lastX, lastZ, lastTop, gone = x, z, top, 0 end
                if gone >= 0.05 and machine.forward_speed() > 0 then
                    -- a slow frame may have gone farther than a square: in between, then, too
                    for k = 1, math.min(8, math.ceil(gone / 0.12)) do
                        local s = k / math.min(8, math.ceil(gone / 0.12))
                        take(lastX + (x - lastX) * s, lastZ + (z - lastZ) * s, -f.z / fl, f.x / fl, lastTop + (top - lastTop) * s)
                    end
                    lastX, lastZ, lastTop = x, z, top
                end
            end
        end
        if wasOn and not on then log(string.format("pour off: %%d squares done, %%d left out, %%.1f m3, %%d edits, %%d swaps of loose ground", done, lost, laid, edits, swapped)) end
        wasOn = on
        if concreteId ~= nil and tail >= head then fill() end
        logWait -= dt
        if logWait <= 0 then
            logWait = 5
            if on then log(string.format("%%d squares done, %%d being filled, %%d left out, %%d swaps of loose ground, %%.1f m3, concrete %%s", done, tail - head + 1, lost, swapped, laid, tostring(concreteId))) end
        end
    end
end
''' % (ZL, G, ITEM)
MOULD = '''    -- the mould: its beam and carriage, the two faces half the width out, the panels up past each other, the pan at the wall's top
    do
        local x, up, h, w = wallV.x:get(), wallV.up:get(), wallV.h:get(), wallV.w:get()
        local key = x * 8 + up * 97 + h * 1009 + w * 12007
        if math.abs(key - wallV.key) > 0.005 then
            wallV.key = key
            wallParts.beam:slide(vector.create(math.sign(x) * math.max(0, math.abs(x) - 1.15), 0, 0))
            wallParts.car:slide(vector.create(x, up, 0))
            wallParts.a:slide(vector.create(w / 2, 0, 0))
            wallParts.b:slide(vector.create(-w / 2, 0, 0))
            local top = math.max(0, h - 1)
            for k = 1, 3 do
                local by = vector.create(0, top * (k - 1) / 2, 0)
                wallParts.sa[k]:slide(by)
                wallParts.sb[k]:slide(by)
            end
            wallParts.top:slide(vector.create(0, h, 0))
            wallParts.hop:slide(vector.create(0, top, 0))
            local n = math.round(w * 4)
            for k = 1, 4 do
                wallParts.pan[k]:show(k <= n)
                wallParts.pan[k]:slide(vector.create((k - 0.5) * 0.25 - w / 2, 0, 0))
            end
        end
    end
'''
PARTS = '''local wallV = { x = machine.value("wall_x"), up = machine.value("wall_up"), h = machine.value("wall_h"), w = machine.value("wall_w"), key = 1e9 }
local wallParts = { beam = machine.part("wall_beam"), car = machine.part("wall_car"), a = machine.part("wall_a"), b = machine.part("wall_b"),
    top = machine.part("wall_top"), hop = machine.part("wall_hop"), sa = parts("wall_a", { "1", "2", "3" }), sb = parts("wall_b", { "1", "2", "3" }),
    pan = parts("wall_pan", { "1", "2", "3", "4" }) }
'''


def render(s):
    s = bare(s).replace(SRC, ITEM)
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    s = cut(s, "local groundWork: (number) -> () =", 'local roleSaid = ""', GROUNDWORK + "\\n".replace("\\n", "\n"))
    r('local left = machine.part("auger_l")\nlocal right = machine.part("auger_r")\n', ""); r("local angle = 0\n", ""); r("local augerSpeed = 0\n", "")
    r('local vibs = numbered("vib_", 5, "%02d")\nlocal tamper = machine.part("tamper")\nlocal mistFans = numbered("spray_m_", 6, "%02d")\n', PARTS + 'local vibs = parts("wall_vib_", { "l", "r" })\n')
    r("local fansOn = { mist = false }\n", "")
    r(', "plow_l", "plow_r" }', " }")
    s = cut(s, "    local target = 0\n", "    local mode = math.clamp", MOULD)
    r('local mouldDown = machine.joint("mould_lift") < 0.25', "local mouldDown = wallV.up:get() < 0.1")
    r("    put(tamper, if paving then 0.55 * math.sin(t * 2 * math.pi * 2.2) else 0)\n", "")
    s = cut(s, "    local mistOn = swMist and running\n", "    local capWant = 0", "")
    r("for i, p in vibs do\n        put(p, if vibrating then 0.9 * math.sin(t * 157 + i * 1.7) else 0)", "for i, p in vibs do\n        put(p, if vibrating then 3 * math.sin(t * 157 + i * 1.7) else 0)")
    r('(machine.joint("mould_lift") + 0.60) / 1.15', "wallV.h:get() / 3")
    s = "-- Concrete Wall Paver: drawn motion, and the wall itself on the host's game (render script, on every game that has the machine).\n-- Made by tools/paver_wall.py.\n" + s
    for w in ("mould_lift", "auger", "tamper", "mist ", "fansOn", "slab_"): assert w not in re.sub(r"--[^\n]*", "", s), w
    return s


def main(src, out):
    assert not os.path.exists(out), out
    os.makedirs(out)
    for f in os.listdir(src):
        if f.endswith(".wav"): shutil.copy2(os.path.join(src, f), out)
    model(os.path.join(src, SRC + ".mesh"), os.path.join(out, ITEM + ".mesh"))
    wr(item(rd(src, SRC + ".toml")), out, ITEM + ".toml"); wr(step(rd(src, SRC + "_step.luau")), out, ITEM + "_step.luau")
    wr(render(rd(src, SRC + "_render.luau")), out, ITEM + "_render.luau"); wr(rd(src, SRC + "_rig.toml"), out, ITEM + "_rig.toml")
    prune_paint.prune(os.path.join(out, ITEM + ".toml"))
    wr('format = 2\nid = "%s"\nname = "Concrete Wall Paver"\nauthor = "Realistic Gaming Crew"\nversion = 1\n\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ITEM, ITEM, ITEM), out, "mod.toml")


if __name__ == "__main__":
    main(*sys.argv[1:3])
