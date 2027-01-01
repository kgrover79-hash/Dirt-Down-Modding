"""Lifting legs, auto level, the driver's readout (and the wall paver's plumb mould) for the three concrete pavers:
    python tools/paver_legs.py <paver's mod folder>          changed in place, run once, after paver_narrow.py / paver_wall.py

The game keeps 32 numbers a machine. The five hidden dials and a few values of the older versions go into packed ones:
  sw        an eighth a step: steering mode 0-3, stringline 4 * (0 off, 1 on it, 2 right of it, 3 left), lights 16, beacons 32, work lights 64,
            vibrators 128, emergency stop 256, grade lock 512, a warning 1024, guide arms 2048 * (0 in, 1 both out, 2 left, 3 right)
            (the wall paver: transport 2048); from 4096 on it is 8192 less, so 0 is all off
  kit_work  over 0 while it pours (Oreo's fuel code reads that). Slab: 1 + c, else -c, c = mode + 3 grooves + 6 mist + 12 cutting.
            Wall: the sign * (1 + 10 c + 3 height set), c = width in quarters - 1 + 4 on the right + 8 not plumb"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
from add_driver import box
from paver_narrow import rd, wr, once, cut, AX, STEEL
from paver_wall import row

KIND = {"concrete_paver": dict(x=4.3, z=2.7, up=0.20, down=0.65, lay=-0.25, width=7.3, lap=("3.4", "3.6", "0.4", "1.8", "2.40")),
        "concrete_paver_narrow": dict(x=1.0, z=1.7, up=0.15, down=0.45, lay=-5.35, width=2.7, lap=("1.15", "1.3", "0.25", "1.15", "-2.70")),
        "concrete_wall_paver": dict(x=1.0, z=1.7, up=0.15, down=0.45, lay=-3.80, width=0, lap=None)}
CORNERS = (("fl", 1, 1), ("fr", -1, 1), ("rl", 1, -1), ("rr", -1, -1))


def model(path, k):
    m = mesh_io.read_mesh(path); P = m["parts"]; ix = {p[0]: i for i, p in enumerate(P)}
    for n, _, _ in CORNERS:                                     # the inner tube, seen as the leg goes down
        top = k["down"] + 0.30
        box(m, ix["pod_" + n], 3, STEEL, (0, 0.35 + top / 2, 0), (0.13, top / 2, 0.13), AX)
    for n in ("guide_arm_l", "guide_arm_r"):
        if n in ix:
            assert P[ix[n]][1] == -1, n
            P[ix[n]][1] = ix["frame"]
    mesh_io.write_mesh(path, m)


def item(t, k, wall):
    for n, d in (("steer_mode", "steer_dial"), ("status", "status_dial"), ("switch_a", "switch_a_dial"), ("switch_b", "switch_b_dial"), ("string_off", "string_dial")):
        t = row(row(row(t, "body", d), "joint", n), "ram", "string_ram" if n == "string_off" else n + "_ram")
    if not wall:
        for s in "lr": t = row(row(row(t, "body", "guide_arm_" + s), "joint", "guide_" + s), "ram", "guide_ram_" + s)
        t = row(t, "value", "kit_mode")
    else:
        for n in ("wall_up", "wall_w", "wall_set"): t = row(t, "value", n)
        t = re.sub(r'(name = "wall_h") *#[^\n]*', r"\1        # m, the height the mould's panels stand at; under 0 it is lifted that far off the ground", t)
    t = row(t, "value", "cruise_on")
    t = once(t, 'shows = "cruise_on.value"\n', "")
    t = re.sub(r'(name = "kit_work") *#[^\n]*', r"\1      # over 0 while it pours; the rest packed in it: tools/paver_legs.py", t)
    for n, sx, sz in CORNERS:
        at = "[%.3f, -0.900, %.3f]" % (sx * k["x"], sz * k["z"])
        t = once(t, '[[frame]]\nname = "steer_%s"\nparent = "hull"\n' % n,
                 '[[value]]\nname = "leg_%s"        # where the leg is, 1 up, -1 down\n\n[[frame]]\nname = "lift_%s"\nparent = "hull"\nat = %s\n'
                 'slide = { axis = [0, 1, 0], min = -%.2f, max = %.2f }\nask = "leg_%s.value"\nrate = 0.5\n\n[[frame]]\nname = "steer_%s"\nparent = "lift_%s"\n'
                 % (n, n, at, k["down"], k["up"], n, n, n))
    i = t.index('[[value]]\nname = "kit_work"')
    t = t[:i] + '[[value]]\nname = "sw"            # the switches and lamps, packed: tools/paver_legs.py\n\n' + t[i:]
    c = '[[control]]\nname = "auto_level"\nlabel = "Auto level off / on (on to start)"\nkind = "toggle"\nkey = "I"\n\n'
    if wall: c += '[[control]]\nname = "plumb"\nlabel = "Plumb wall off / on (on to start)"\nkind = "toggle"\nkey = "Y"\n\n'
    i = t.index('[[control]]\nname = "cruise"'); t = t[:i] + c + t[i:]
    for w in ("steer_mode\"", "status", "switch_a", "string_off", "guide_ram", "cruise_on"): assert w not in re.sub(r"#[^\n]*", "", t), w
    return t


LEVEL = '''-- The four legs. Auto level holds the machine level across (or at the held grade's slope) and smooths the ground out along it; off,
-- in transport or over 2 m/s they go home. %s
kit.legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
kit.lev = { front = 0, rear = 0, nose = 0, mean = 0, state = "legs home", roll = nil :: number?, pitch = nil :: number?, slope = nil :: number?, known = false, full = false }
function kit.level(dt: number, on: boolean, lean: number, world: boolean)
    local L, UP, DOWN, ZC = kit.lev, %.2f, %.2f, %.1f
    if not L.known then                       -- loaded or taken over: as the legs stand
        L.known = true
        local at = {}
        for i, v in kit.legs do
            local x = v:get()
            at[i] = if x > 0 then x * UP else x * DOWN
        end
        L.front, L.rear, L.nose = (at[1] - at[2]) / 2, (at[3] - at[4]) / 2, (at[3] + at[4] - at[1] - at[2]) / 2
        L.mean = (at[1] + at[2] + at[3] + at[4]) / 4
    end
    local roll, pitch = -math.deg(math.asin(math.clamp(hull:right().y, -1, 1))), math.deg(math.asin(math.clamp(hull:forward().y, -1, 1)))
    L.roll = if L.roll == nil then roll else L.roll + (roll - L.roll) * math.min(1, dt / 0.1)
    L.pitch = if L.pitch == nil then pitch else L.pitch + (pitch - L.pitch) * math.min(1, dt / 0.2)
    local v = machine.forward_speed()
    local ground = L.pitch - math.deg(math.atan(L.nose / (2 * ZC)))
    L.slope = if L.slope == nil then ground else L.slope + (ground - L.slope) * math.min(1, math.abs(v) * dt / %.1f)
    L.full = false
    if not machine.running() then
        L.state = "legs as they stand"
        return
    end
    local span = (UP + DOWN) / 2 - 0.005
    if on and math.abs(v) < 2 then
        local err, nose = L.roll - lean, L.pitch - (if world then 0 else L.slope)
        if math.abs(nose) > 0.05 then L.nose -= math.clamp(nose * %.3f, -0.2, 0.2) * dt end
        if math.abs(err) > 0.05 then
            local by = math.clamp(err * %.3f, -%.2f, %.2f) * dt
            L.full = math.abs(L.rear + by) > span
            L.front += by
            L.rear += by
        end
        local l, r = machine.signal("track_fl.load"), machine.signal("track_fr.load")      -- the front pair shares its load
        local off = if l + r > 20000 then (l - r) / (l + r) else 0
        if math.abs(off) > 0.04 then L.front += off * %.2f * dt end
        if world and math.abs(nose) > 0.5 and L.stuck then L.full = true end
        L.state = if L.full then "LEGS AT THEIR END" elseif math.abs(err) > 0.3 then "levelling" else "level"
    else
        for _, n in { "front", "rear", "nose" } do L[n] -= math.clamp(L[n], -0.05 * dt, 0.05 * dt) end
        L.state = if L.front == 0 and L.rear == 0 and L.nose == 0 then "legs home" else "legs going home"
    end
    L.front, L.rear = math.clamp(L.front, -span, span), math.clamp(L.rear, -span, span)
    local most = 2 * (span - math.max(math.abs(L.front), math.abs(L.rear)))
    L.stuck = math.abs(L.nose) >= most
    L.nose = math.clamp(L.nose, -most, most)
    L.mean = math.min(0, UP - math.max(math.abs(L.front) - L.nose / 2, math.abs(L.rear) + L.nose / 2))
    local a, b = L.mean - L.nose / 2, L.mean + L.nose / 2
    for i, x in { a + L.front, a - L.front, b + L.rear, b - L.rear } do kit.legs[i]:set(math.clamp(x / (if x > 0 then UP else DOWN), -1, 1)) end
end

-- A line in the driver's window, four times a second
kit.showWait = 0
function kit.tell(id: string, text: string)
    if loader ~= nil then pcall(rgc_diagnostics and rgc_diagnostics.note or loader.show, id, text, 0.5) end
end
function kit.levelText(on: boolean): string
    local L = kit.lev
    return string.format("%%s, side %%+.1f%%%%, climb %%+.1f%%%%", if on then L.state else "auto level OFF (I)", 100 * math.tan(math.rad(L.roll or 0)), 100 * math.tan(math.rad(L.pitch or 0)))
end
function kit.driveText(): string
    local share = machine.lever("range")
    return string.format("range %%d%%s, %%.1f m/min, %%s", if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4,
        if kit.cruise then ", CRUISE" else "", machine.forward_speed() * 60, ({ "all steer", "front steer", "rear steer", "CRAB" })[steerMode + 1])
end
-- The switches and lamps for every game's drawing, one number
function kit.pack(code: number)
    kit.sw:set((if code >= 4096 then code - 8192 else code) / 8)
end

'''


def level(k, why):
    return LEVEL % (why, k["up"], k["down"], k["z"], 2 * k["z"], 0.01745 * 1.13 * 2 * k["z"], 0.01745 * 2.4 * k["x"], 0.15 if k["x"] < 2 else 0.30, 0.15 if k["x"] < 2 else 0.30, 0.09 if k["x"] < 2 else 0.14)


SHOW = '''    kit.showWait -= dt
    if kit.showWait <= 0 and machine.occupied() then
        kit.showWait = 0.25
        local _, y, _ = toWorld(0, panY(), LAY_Z)
        local lift = machine.joint("mould_lift")
        local state = if estop then "EMERGENCY STOP (P)" elseif transport then "TRANSPORT (V)" elseif not hasTerrain then "No paving: Extended Luau is off"
            elseif kit.none and laying then "NO CONCRETE GOING DOWN" elseif kit.fin ~= nil then string.format("FINISHING: %.1f m to go", math.max(0, FINISH_M - kit.fin))
            elseif laying and lift >= 0.25 then "Lower the pan to pave" elseif paving then "PAVING" elseif laying then "Paving on: drive forward" else "Paving off (N)"
        if kit.widen then state ..= if kit.side ~= 0 then string.format(", widening, old slab %s, %.1f m new", kit.side > 0 and "left" or "right", kit.new) else ", widen: no old slab" end
        local set = if kit.widen and kit.side ~= 0 then y + kit.err elseif kit.engaged then y + kit.hold:error() elseif lockOn then lockY else nil
        local off = if set ~= nil then set - y else 0
        kit.tell("concrete_paver", string.format("%s | %s | slab %.2f m wide, %.2f m thick%s | %.1f m, %.1f m3", state,
            if set ~= nil then string.format("grade set %.2f m%s, pan %s", set, if stringOn then " (stringline)" else "", if math.abs(off) < 0.005 then "on it" else string.format("%.1f cm %s", math.abs(off) * 100, off > 0 and "low" or "high"))
                else string.format("no grade set (G), pan at %.2f m", y),
            tune.slab_width, tune.slab_thickness, if math.abs(tuneOr("crown", 0)) > 0.01 then string.format(", crown %.1f%%", tuneOr("crown", 0)) else "", pour.dist, pour.m3))
        kit.tell("concrete_paver_2", string.format("%s | pan %.2f m over the tracks | %s | vibrators %s, mist %s, grooves %s", kit.levelText(not sw.auto_level),
            PAN_Y + lift + 1.60 - kit.lev.mean, kit.driveText(), vibrOn and "on" or "OFF", sw.mist and "on" or "off", sw.grooves and "on" or "off"))
    end
'''


def slab_step(s, k):
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    for l in ('local steerRam = machine.ram("steer_mode_ram")\n', 'local statusRam = machine.ram("status_ram")\n', 'local switchARam = machine.ram("switch_a_ram")\n',
              'local switchBRam = machine.ram("switch_b_ram")\n', 'local stringRam = machine.ram("string_ram")\n', "    kit.cruiseOn:set(if kit.cruise then 1 else 0)\n",
              '        dial(steerRam, "steer_mode", steerMode * 30)\n'): r(l, "")
    s = re.sub(r"(local steerMode = 0) *--[^\n]*", r"\1", s, count=1)
    r('mode = machine.value("kit_mode"), slope = machine.value("kit_slope"),', 'sw = machine.value("sw"), slope = machine.value("kit_slope"),')
    r('cruiseOn = machine.value("cruise_on"), cruise = false,', "mode = 0, lean = 0, working = 0, guide = 0, owed = 0, lastMean = 0, lastLift = 0, cruise = false,")
    r("    kit.mode:set(mode)\n", "    kit.mode, kit.lean = mode, slope\n")
    r("    kit.work:set(if paveOn and not transport then 2 elseif kit.fin ~= nil then 1 else 0)", "    kit.working = if paveOn and not transport then 2 elseif kit.fin ~= nil then 1 else 0")
    r('    steerMode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 3)', '    steerMode = math.round(kit.sw:get() * 8) % 4')
    s = cut(s, "-- Drives a hidden dial's ram toward its angle.", "-- The guide arms:", "")
    s = cut(s, "kit.arms = {", "function kit.guides", "")
    r("    for _, a in kit.arms do\n        dial(a.ram, a.joint, if out and kit.armSide ~= -a.s then 90 else 0)\n    end", "    kit.guide = if not out then 0 elseif kit.armSide == 0 then 1 elseif kit.armSide > 0 then 2 else 3")
    r(", arms = {}, armSide", ", armSide")
    # the old slab's own slope across, where enough of it is under the pan to read it
    mid, reach, by, need, z = k["lap"]
    i = s.index("    kit.new = math.max(0, ")
    s = s[:i] + '''    if old >= %s then
        -- between the middles of the two squares of ground it reads
        local function spot(at: number): (number?, number)
            local x, _, z = toWorld(side * at, panY(), %s)
            x, z = (x // tune.cell + 0.5) * tune.cell, (z // tune.cell + 0.5) * tune.cell
            local top, p, r = terrain.height(x, z), hull:position(), hull:right()
            if top == nil or materialAt(x, top - 0.05, z) ~= "concrete" then return nil, 0 end
            return top, -((x - p.x) * r.x + (z - p.z) * r.z)
        end
        local h1, l1 = spot(%s)
        local h2, l2 = spot(%s - old + %s)
        if h1 ~= nil and h2 ~= nil and math.abs(l1 - l2) > 0.3 then
            local now_ = math.clamp(100 * (h1 - h2) / (l1 - l2), -8, 8)
            kit.lapLean = if kit.lapLean == nil then now_ else kit.lapLean + (now_ - kit.lapLean) * 0.1
        end
    end
''' % (need, z, mid, reach, "0.6" if by == "0.4" else "0.35") + s[i:]
    r('local TOGGLES = { "lights",', level(k, "On a slab being widened it lies as the old one does.") + 'local TOGGLES = { "auto_level", "lights",')
    r("    local paveOn = machine.lever(\"pave\") >= 0.5 and not estop\n", '''    local paveOn = machine.lever("pave") >= 0.5 and not estop
    if sw.auto_level ~= was.auto_level then machine.toast(sw.auto_level and "Auto level off: legs going home" or "Auto level on") end
    if not sw.widen or kit.side == 0 then kit.lapLean = nil end
    kit.level(dt, not sw.auto_level and not transport, math.deg(math.atan((if kit.widen then kit.lapLean or 0 elseif kit.engaged then kit.lean else 0) / 100)), false)
''')
    r("    local speed = machine.forward_speed()\n    local paving =", '''    -- all four legs going down together lift the pan: it is brought back by as much
    local hand = math.abs(machine.lever("kit_lift")) > 0.1
    if laying and lift < 0.25 and rise == nil and not lockOn and not hand and not estop then
        kit.owed = math.clamp(kit.owed + kit.lev.mean - kit.lastMean - (lift - kit.lastLift), -0.5, 0.5)
        if math.abs(kit.owed) > 0.005 then mouldRam:ask(math.clamp(kit.owed / 0.06, -1, 1), 1) end
    else
        kit.owed = 0
    end
    kit.lastMean, kit.lastLift = kit.lev.mean, lift

    local speed = machine.forward_speed()
    local paving =''')
    i = s.index("    -- the switches and the stringline's offset, on their hidden dials"); j = s.index("    for _, n in TOGGLES do was[n] = sw[n] end", i)
    s = s[:i] + SHOW + s[j:]
    i = s.index("    -- the cab tablet's lamps (render script): paving on"); j = s.index("    logWait -= dt\n", i)
    s = s[:i] + '''    -- for every game's drawing, and the host's paving: see tools/paver_legs.py
    local tol = tuneOr("string_tol", 0.04)
    kit.pack(steerMode + 4 * (if not stringOn then 0 elseif strOff > tol then 2 elseif strOff < -tol then 3 else 1) + (sw.lights and 16 or 0) + (sw.beacon and 32 or 0)
        + (sw.work_lights and 64 or 0) + (vibrOn and 128 or 0) + (estop and 256 or 0) + (lockOn and 512 or 0) + ((now - lastWarnAt < 3 or behind) and 1024 or 0) + 2048 * kit.guide)
    local code = kit.mode + (sw.grooves and 3 or 0) + (sw.mist and 6 or 0)
    kit.work:set(if kit.working > 0 then 1 + code + (if kit.working == 2 then 12 else 0) else -code)

''' + s[j:]
    for w in ("dial(", "cruiseOn", "switchARam", "kit.arms"): assert w not in re.sub(r"--[^\n]*", "", s), w
    return s


READ = '''-- Several switches in one number. On other players' games it passes through the numbers between, so a new one counts once it has
-- stood still for three frames
local function settled(read: () -> number): () -> number
    local new, n, code = 0, 0, 0
    return function(): number
        local c = read()
        if c ~= new then new, n = c, 0 elseif c ~= code then
            n += 1
            if n >= 2 then code = c end
        end
        return code
    end
end
local sw = { code = 0, kit = 0, v = machine.value("sw"), work = machine.value("kit_work") }
sw.read = settled(function(): number return math.round(sw.v:get() * 8) % 8192 end)
local function bit(k: number): boolean return math.floor(sw.code / k) % 2 == 1 end
'''
LEGS_DRAWN = '''        local up = pod.leg:get()
        up *= if up > 0 then %.2f else %.2f
        if math.abs(up - pod.up) > 0.002 then
            pod.up = up
            pod.part:slide(vector.create(0, up, 0))
        end
'''


def common_render(s, k, read):
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    s = cut(s, "local function bits(joint: string): number", "local function bar(", READ + read)
    for n, _, _ in CORNERS: r('steer = machine.value("crawler_%s"),' % n, 'steer = machine.value("crawler_%s"), leg = machine.value("leg_%s"), up = 0,' % (n, n))
    r("        local pace = vector.dot(", LEGS_DRAWN % (k["up"], k["down"]) + "        local pace = vector.dot(")
    r('    local mode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 3)\n', "    local mode = sw.code % 4\n")
    r('    local sa, sb = bits("switch_a"), bits("switch_b")\n', "")
    s = re.sub(r"    local swLights, swBeacon, swWork, vibrOn = [^\n]*", "    local swLights, swBeacon, swWork, vibrOn = bit(16), bit(32), bit(64), bit(128)", s, count=1)
    s = re.sub(r"    local swMist, estop, stringOn = [^\n]*", "    local swMist, estop, stringOn = sw.mist == true, bit(256), math.floor(sw.code / 4) % 4 > 0", s, count=1)
    s = re.sub(r"    local st0 = [^\n]*\n", "", s, count=1)
    r("st0 % 2 == 1", "sw.kit > 0", 2)
    r('    if stringOn then off = (machine.joint("string_off") - 30) / 100 end\n    local tol = tune.string_tol or 0.04\n', '    local tol = tune.string_tol or 0.04\n    if stringOn then off = ({ 0, 2 * tol, -2 * tol })[math.floor(sw.code / 4) % 4] end\n')
    s = re.sub(r"    local st = math\.clamp\([^\n]*\n", "", s, count=1)
    r("lampOn.pave = st % 2 == 1", "lampOn.pave = sw.kit > 0"); r("lampOn.lock = math.floor(st / 2) % 2 == 1", "lampOn.lock = bit(512)")
    r("lampOn.warn = math.floor(st / 8) % 2 == 1 and blink", "lampOn.warn = bit(1024) and blink")
    return s


def slab_render(s, k):
    s = common_render(s, k, '''sw.readKit = settled(function(): number return math.round(sw.work:get()) end)
sw.guides = { { part = machine.part("guide_arm_l"), s = 1, at = 0 }, { part = machine.part("guide_arm_r"), s = -1, at = 0 } }
''')
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    r("lampOn.travel = math.floor(st / 4) % 2 == 1", 'lampOn.travel = machine.joint("mould_lift") > 0.5')
    r(', work = machine.value("kit_work"), cutTo', ", cutTo")
    r('    local modeValue, slopeValue = machine.value("kit_mode"), machine.value("kit_slope")', '    local slopeValue = machine.value("kit_slope")')
    s = cut(s, "    local function dialBits(joint: string): number", "    -- Whether any of five points under the pan", "") if "    -- Whether any of five points under the pan" in s else cut(s, "    local function dialBits(joint: string): number", "    local function onConcrete", "")
    r('        local sb = dialBits("switch_b")\n', "")
    s = re.sub(r"        local work_ = kit\.work:get\(\)[^\n]*", "        local code = if sw.kit > 0 then sw.kit - 1 else -sw.kit       -- the driver's: tools/paver_legs.py\n        local work_ = if sw.kit <= 0 then 0 elseif code >= 12 then 2 else 1", s, count=1)
    r("        local grooves = math.floor(sb / 8) % 2 == 1", "        local grooves = math.floor(code / 3) % 2 == 1")
    s, n = re.subn(r"        local mode = math\.clamp\(math\.floor\(modeValue:get\(\) \+ 0\.5\), 0, 2\)", "        local mode = code % 3", s); assert n == 1
    r("    small.busy = false\n    local okGround", '''    small.busy = false
    sw.code, sw.kit = sw.read(), sw.readKit()
    sw.mist = math.floor((if sw.kit > 0 then sw.kit - 1 else -sw.kit) / 6) % 2 == 1
    for i, g in sw.guides do
        local out = math.floor(sw.code / 2048)
        local want = if out == 1 or out == i + 1 then 90 else 0
        if g.at ~= want then
            g.at += math.clamp(want - g.at, -45 * dt, 45 * dt)
            g.part:turn(g.at * g.s)
        end
    end
    local okGround''')
    assert "machine.joint(" not in s.replace('machine.joint("mould_lift")', ""), re.findall(r'machine\.joint\("(?!mould)[^\n]*', s)
    # each test dab in the middle of a square of the ground: on a seam it may raise none
    s, n = re.subn(r"(            local x, _, z = toWorld\(lx, panY\(\), LAY_Z \+ 0\.4[^\n]*\n)", r"\1            x, z = (x // tune.cell + 0.5) * tune.cell, (z // tune.cell + 0.5) * tune.cell\n", s); assert n == 1
    for w in ("modeValue", "dialBits", "bits(", "kit.work"): assert w not in re.sub(r"--[^\n]*", "", s), w
    return s


WALL_BOX = '''    work = machine.value("kit_work"), lift = machine.value("wall_h"), on = false, plumb = true,
    ground ='''


def wall_step(s, k):
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    s = re.sub(r"local (steerRam|switchARam), [^\n]*\n", "", s)
    r('wall = { x = machine.value("wall_x"), up = machine.value("wall_up"), h = machine.value("wall_h"), w = machine.value("wall_w"), top =', 'wall = { x = machine.value("wall_x"), top =')
    r('    work = machine.value("kit_work"),\n    ground =', WALL_BOX)
    s = cut(s, "-- the height set and the side share one saved value", "local kit = {", '''-- these live here while somebody drives, and go out packed at the end of every step (wall.store)
for _, n in { "up", "h", "w", "side", "set" } do
    wall[n] = { v = 0, get = function(b: any): number return b.v end, set = function(b: any, v: number) b.v = v end }
end
''')
    r('local kit = { cruiseOn = machine.value("cruise_on"), cruise = false }', 'local kit = { sw = machine.value("sw"), cruise = false }')
    r("    kit.cruiseOn:set(if kit.cruise then 1 else 0)\n", "")
    s = cut(s, "local function dial(ram, joint", "function start()", "")
    r('local TOGGLES = { "lights",', level(k, "(This one stands level along too, as far as the legs reach.)") + 'local TOGGLES = { "auto_level", "plumb", "lights",')
    r('    steerMode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 3)', "    steerMode = math.round(kit.sw:get() * 8) % 4")
    s = cut(s, "    if wall.w:get() < 0.2 then", "    wall.hold = if lever", '''    local packed = math.abs(wall.work:get())
    if packed < 0.5 then                -- a new machine
        wall.w:set(math.round(tune.start_width * 4) / 4)
        wall.set:set(tune.start_height)
        wall.side:set(1)
        wall.up:set(PARK_UP)
    else
        local code = math.floor((packed - 1) / 10 + 1e-4)
        wall.w:set((code % 4 + 1) / 4)
        wall.side:set(if math.floor(code / 4) % 2 == 1 then -1 else 1)
        wall.set:set(math.clamp(math.round((packed - 1 - 10 * code) / 3 * 100) / 100, 0, 3))
        wall.h:set(math.max(0, wall.lift:get()))
        wall.up:set(math.max(0, -wall.lift:get()))
    end
''')
    r("-- The ground the machine runs on, between its tracks", '''function wall.store(pouring: boolean)
    local code = math.round(wall.w:get() * 4) - 1 + (if wall.side:get() < 0 then 4 else 0) + (if wall.plumb then 0 else 8)
    wall.work:set((1 + 10 * code + 3 * wall.set:get()) * (if pouring then 1 else -1))
    wall.lift:set(if wall.up:get() > 0 then -wall.up:get() else wall.h:get())
end

-- Where the wall goes now: from the ground between the tracks out to its side. Plumb, straight out and back level, so the machine's
-- lean does not swing the line; else square to the machine.
function wall.line(): (number, number)
    local y, x = GROUND + kit.lev.mean, wall.x:get()
    if not wall.plumb then
        local wx, _, wz = toWorld(x, y, LAY_Z)
        return wx, wz
    end
    local p, u, f, r = hull:position(), hull:up(), hull:forward(), hull:right()
    local fl, rl = math.max(0.01, math.sqrt(f.x * f.x + f.z * f.z)), math.max(0.01, math.sqrt(r.x * r.x + r.z * r.z))
    return p.x + u.x * y - r.x / rl * x + f.x / fl * LAY_Z, p.z + u.z * y - r.z / rl * x + f.z / fl * LAY_Z
end

-- The ground the machine runs on, between its tracks''')
    r("    local pouring = wall.work:get() > 0.5\n", "    local pouring = wall.on\n")
    r("    local tall = if across then 0 elseif", "    local tall = if across or up > 0 then 0 elseif")
    r("    if not across or h <= 1 then", "    if not across or h <= 0 then")
    n = s.count("local x, _, z = toWorld(wall.x:get(), GROUND, LAY_Z)"); assert n == 3, n
    s = s.replace("local x, _, z = toWorld(wall.x:get(), GROUND, LAY_Z)", "local x, z = wall.line()")
    r('    if seated then dial(steerRam, "steer_mode", steerMode * 30) end\n', '''    if sw.auto_level ~= was.auto_level then machine.toast(sw.auto_level and "Auto level off: legs going home" or "Auto level on") end
    if sw.plumb ~= was.plumb then machine.toast(sw.plumb and "Plumb off: the wall's mould leans with the machine" or "Plumb on: the wall's mould stays upright") end
    wall.plumb = not sw.plumb
    kit.level(dt, not sw.auto_level and not transport, 0, true)
''')
    r("    wall.work:set(if laying then 2 else 0)\n", "    wall.on = laying\n")
    i = s.index('    dial(switchARam, "switch_a"'); j = s.index("    for _, n in TOGGLES do was[n] = sw[n] end", i)
    s = s[:i] + '''    local tol = tune.string_tol
    kit.pack(steerMode + 4 * (if not stringOn then 0 elseif strOff > tol then 2 elseif strOff < -tol then 3 else 1) + (sw.lights and 16 or 0) + (sw.beacon and 32 or 0)
        + (sw.work_lights and 64 or 0) + (vibrOn and 128 or 0) + (estop and 256 or 0) + (wall.hold ~= nil and 512 or 0) + ((now - lastWarnAt < 3 or estop) and 1024 or 0) + (transport and 2048 or 0))
    wall.store(laying)
    kit.showWait -= dt
    if kit.showWait <= 0 and seated then
        kit.showWait = 0.25
        local g = wall.ground or 0
        local tall = if wall.hold ~= nil then math.clamp(wall.hold - g, 0, 3) else wall.set:get()
        kit.tell("concrete_paver", string.format("%s | %s | wall %.2f m high, %.2f m wide, on the %s | %.1f m, %.1f m3",
            if estop then "EMERGENCY STOP (P)" elseif transport then "TRANSPORT (V)" elseif not hasTerrain then "No pouring: Extended Luau is off" elseif wall.none and laying then "THE WALL ISN'T COMING UP"
                elseif pouring then "POURING" elseif paveOn and not wall.ready then "Mould moving into place" elseif paveOn then "Pouring on: drive forward" else "Pouring off (N)",
            if wall.hold ~= nil then string.format("top set at %.2f m, %.2f m over the ground here", wall.hold, wall.hold - g) else string.format("top follows the ground (G holds it level), now %.2f m", g + tall),
            tall, wall.w:get(), if wall.side:get() > 0 then "left" else "right", pour.dist, pour.m3))
        kit.tell("concrete_paver_2", string.format("%s | plumb wall %s | %s | vibrators %s%s", kit.levelText(not sw.auto_level), wall.plumb and "on" or "OFF (Y)", kit.driveText(), vibrOn and "on" or "OFF",
            if stringOn then string.format(" | stringline %.0f cm %s", math.abs(strOff) * 100, strOff > 0 and "right" or "left") else ""))
    end
''' + s[j:]
    for w in ("dial(", "cruiseOn", "switchARam", "setV", "machine.joint"): assert w not in re.sub(r"--[^\n]*", "", s), w
    return s


HANG = '''        local raise = wallV.lift:get()
        local x, up, h, w = wallV.x:get(), math.max(0, -raise), math.max(0, raise), sw.w
        wallV.place(x, up)
        local key = h * 1009 + w * 12007
        if math.abs(key - wallV.key) > 0.005 then
            wallV.key = key
'''
PLACE = '''wallV.hang = machine.part("wall_hang")
-- The ground's plane under the crawlers in the machine's own axes, from where the legs stand: its height at the middle, its slopes
function wallV.plane(): (number, number, number)
    local a, b, c, d = pods[1].up, pods[2].up, pods[3].up, pods[4].up
    return -1.60 + (a + b + c + d) / 4, (a + c - b - d) / %.1f, (a + b - c - d) / %.1f
end
-- The mould on its beam. Plumb, it hangs upright on the ground beside the machine whatever the machine's lean: the block goes along the
-- beam to where it hangs, the mould turns under it
function wallV.place(x: number, up: number)
    local g, a, b = wallV.plane()
    local car, sx, sy, sz, turn, ax, az = x, 0, g + 1.60 + a * x + b * -3.80 + up, 0, 0, 1, 0
    local full = if sw.plumb then math.clamp((math.abs(x) - 1.2) / 0.5, 0, 1) else 0
    if full > 0 then
        local u, f, r = crawl.hull:up(), crawl.hull:forward(), crawl.hull:right()
        local fl, rl = math.max(0.01, math.sqrt(f.x * f.x + f.z * f.z)), math.max(0.01, math.sqrt(r.x * r.x + r.z * r.z))
        -- the world's up, and the level ways ahead and to the left, in the machine's axes (left, up, ahead)
        local U = vector.normalize(vector.create(-r.y * full, 1 + (u.y - 1) * full, f.y * full))
        local F = vector.create(-(r.x * f.x + r.z * f.z) / fl, (u.x * f.x + u.z * f.z) / fl, fl)
        local A = vector.create(rl, -(u.x * r.x + u.z * r.z) / rl, -(f.x * r.x + f.z * r.z) / rl)
        F += (vector.create(0, 0, 1) - F) * (1 - full)
        A += (vector.create(1, 0, 0) - A) * (1 - full)
        local at = vector.create(0, g, 0) + A * x + F * -3.80
        at += U * ((g + a * at.x + b * at.z - at.y) / U.y + up)
        local s = at + U * 1.60 + F * 3.80                       -- where the mould's own origin goes
        car = (s - U * 0.16 - F * 3.13).x
        sx, sy, sz = s.x - car, s.y, s.z
        turn = math.deg(math.acos(math.clamp(U.y, -1, 1)))
        ax, az = U.z, -U.x
    end
    local key = car * 7 + sx * 31 + sy * 101 + sz * 331 + turn * ax * 17 + turn * az * 53
    if math.abs(key - (wallV.at or 1e9)) < 0.01 then return end
    wallV.at = key
    wallParts.beam:slide(vector.create(math.sign(car) * math.max(0, math.abs(car) - 1.15), 0, 0))
    wallParts.car:slide(vector.create(car, 0, 0))
    wallV.hang:slide(vector.create(sx, sy, sz))
    local long = math.sqrt(ax * ax + az * az)
    if turn < 0.03 or long < 1e-4 then wallV.hang:spin(0, vector.create(1, 0, 0)) else wallV.hang:spin(turn, vector.create(ax / long, 0, az / long)) end
end

'''


def wall_render(s, k):
    s = common_render(s, k, '''sw.w, sw.plumb = 0.5, true
sw.readKit = settled(function(): number
    local v = sw.work:get()
    return (1 + math.floor((math.abs(v) - 1) / 10 + 1e-4)) * (if v > 0 then 1 else -1)
end)
''')
    def r(a, b, n=1):
        nonlocal s; s = once(s, a, b, n)
    r("lampOn.travel = math.floor(st / 4) % 2 == 1", "lampOn.travel = bit(2048)")
    r('up = machine.value("wall_up"), h = machine.value("wall_h"), w = machine.value("wall_w"), key = 1e9', 'lift = machine.value("wall_h"), key = 1e9')
    r('    local workV, topV, xV, wV = machine.value("kit_work"), machine.value("wall_top"), machine.value("wall_x"), machine.value("wall_w")\n', '    local topV, xV = machine.value("wall_top"), machine.value("wall_x")\n')
    r("wV:get()", "sw.w", 2); r("workV:get() > 1.5", "sw.kit > 0")
    r("                local x, z = p.x - r.x * lx + f.x * LAY_Z, p.z - r.z * lx + f.z * LAY_Z\n", '''                -- the step script's wall.line
                local u, y = hull:up(), (wallV.plane())
                local fk, rk = 1, 1
                if sw.plumb then fk, rk = 1 / fl, 1 / math.max(0.01, math.sqrt(r.x * r.x + r.z * r.z)) end
                local x, z = p.x + u.x * y - r.x * rk * lx + f.x * fk * LAY_Z, p.z + u.z * y - r.z * rk * lx + f.z * fk * LAY_Z
''')
    i = s.index("local groundWork\n"); i = s.rindex("\n\n", 0, i) + 2
    s = s[:i] + PLACE % (4 * k["x"], 4 * k["z"]) + s[i:]
    r("    small.busy = false\n    local okGround", '''    small.busy = false
    sw.code, sw.kit = sw.read(), sw.readKit()
    if sw.kit ~= 0 then
        local code = math.abs(sw.kit) - 1
        sw.w, sw.plumb = (code % 4 + 1) / 4, math.floor(code / 8) % 2 == 0
    end
    local okGround''')
    r("    local mouldDown = wallV.up:get() < 0.1", "    local mouldDown = wallV.lift:get() > -0.1")
    s = cut(s, "        local x, up, h, w = wallV.x:get()", "            wallParts.a:slide(", HANG)
    r("needle(\"tab_mould\", wallV.h:get() / 3", "needle(\"tab_mould\", math.max(0, wallV.lift:get()) / 3")
    assert "machine.joint(" not in s.replace('machine.joint("mould_lift")', ""), re.findall(r'machine\.joint\("(?!mould)[^\n]*', s)
    for w in ("workV", "wV:", "bits(", "wallV.h:", "wallV.up"): assert w not in re.sub(r"--[^\n]*", "", s), w
    return s


def main(d):
    n = next(f[:-10] for f in os.listdir(d) if f.endswith("_step.luau")); k = KIND[n]; wall = n == "concrete_wall_paver"
    assert 'name = "leg_fl"' not in rd(d, n + ".toml"), "has its legs already"
    model(os.path.join(d, n + ".mesh"), k)
    wr(item(rd(d, n + ".toml"), k, wall), d, n + ".toml")
    for s, f in (("_step", wall_step if wall else slab_step), ("_render", wall_render if wall else slab_render)):
        t = f(rd(d, n + s + ".luau"), k)
        if len(t.encode()) > 63000: t = "\n".join(l for l in t.split("\n") if not l.lstrip().startswith("--") or l.startswith("--!"))
        wr(t, d, n + s + ".luau")
    if os.path.exists(os.path.join(d, "mod.toml")): wr(re.sub(r"(?m)^version = (\d+)", lambda m: "version = %d" % (int(m[1]) + 1), rd(d, "mod.toml"), count=1), d, "mod.toml")


if __name__ == "__main__":
    for d in sys.argv[1:]: main(d); print(d, "done")
