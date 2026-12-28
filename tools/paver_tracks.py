"""Four separate tracks for the concrete paver, in place of its one pair of long hidden belts.

  python tools/paver_tracks.py <source mod folder> <output folder>

Every corner gets a steering pivot, a pitch pin and a track of its own on three wheels; one motor drives all four through
three differentials, and the step script is the drive (as the cold planer's is). Pads go from 0.90 to 1.20 m wide, outward,
clear of the side forms. Works on the normal paver and on the one the fuel pack is built from."""
import os, re, shutil, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
from add_driver import box, SLOT_STEEL

X, Z, HUB, R = 4.30, 2.70, -1.20, 0.40            # the crawlers' pivots, their hubs' height and the belts' radius
GROW = 0.30                                       # m of pad added on the outer side
AXLES = (("a", 0.62), ("b", 0.0), ("c", -0.62))
FREQ, OUT = 2.5, 0.25
CORNERS = (("fl", 1, 1), ("fr", -1, 1), ("rl", 1, -1), ("rr", -1, -1))
LOCK = 60
PUSH, TOP = 480000.0, 10.0                        # N on the ground and the speed the motor's ratio gives at rated revs
RATIO = 2100 * 2 * 3.14159265 / 60 / (TOP / R)
TORQUE = PUSH * R / RATIO


def rd(d, f): return open(os.path.join(d, f), encoding="utf-8").read()
def wr(s, d, f): open(os.path.join(d, f), "w", encoding="utf-8", newline="\n").write(s)
def once(s, a, b):
    assert s.count(a) == 1, (s.count(a), a[:80])
    return s.replace(a, b)
def cut(s, a, b, new):
    """Replaces from a up to (not with) the first b after it."""
    assert s.count(a) == 1, (s.count(a), a[:80])
    i = s.index(a); j = s.index(b, i)
    return s[:i] + new + s[j:]


def gear():
    sag = 9.81 / (2 * 3.14159265 * FREQ) ** 2
    o = ["# v36: four crawlers, each on its own: a steering pivot, a pitch pin and a track on three wheels. What each pair makes of the",
         "# Steer control is the step script's, by the steering mode (all, front, rear, crab). Made by tools/paver_tracks.py.", ""]
    for t, sx, sz in CORNERS:
        o += ["[[frame]]", 'name = "steer_%s"' % t, 'parent = "hull"', "at = [%.3f, -0.900, %.3f]" % (sx * X, sz * Z),
              "turn = { axis = [0, 1, 0], min_deg = -%d, max_deg = %d }" % (LOCK, LOCK),
              'ask = "crawler_%s.value"' % t, "rate = 60", "",
              "[[frame]]", 'name = "pitch_%s"' % t, 'parent = "steer_%s"' % t, "at = [%.3f, %.3f, %.3f]" % (sx * X, HUB, sz * Z),
              "turn = { axis = [1, 0, 0], min_deg = -12, max_deg = 12 }", "free = { rate = 1.0, friction = 0.03 }", ""]
    first = None
    for t, sx, sz in CORNERS:
        for n, dz in AXLES:
            o += ["[[wheel]]", 'name = "%s_%s"' % (t, n)]
            if first: o += ['like = "%s"' % first]
            o += ['on = "pitch_%s"' % t, "at = [%.3f, %.4f, %.3f]" % (sx * (X + GROW / 2), HUB + OUT - sag, sz * Z + dz)]
            if not first:
                first = "%s_%s" % (t, n)
                o += ["strut = { travel = [0.05, %.2f], freq = %.1f, damping = 0.8 }" % (OUT, FREQ), "radius = %.2f" % R, "width = %.2f" % (0.90 + GROW),
                      "mass = 300", "friction = 3.0", "keyed = 1.0", "tyre_pressure = 900", "shear_gain = 0.5", "ride_damping = 0.8",
                      "rolling_resistance = 0.03", "compact_depth = 0.4", "wear = 2", "flat_length = 0.62"]
            o += [""]
    for i, (t, _, _) in enumerate(CORNERS):
        o += ["[[track]]", 'name = "track_%s"' % t] + (['like = "track_fl"'] if i else []) + ["path = [%s]" % ", ".join('"%s_%s"' % (t, n) for n, _ in AXLES)]
        if not i: o += ["inertia = 300", "damping = 0.5", "longitudinal_friction = 5.0", "lateral_friction = 1.3"]
        o += [""]
    return "\n".join(o) + "\n"


ALL = 'on = ["track_fl", "track_fr", "track_rl", "track_rr"]'
DRIVE = '''# v36: one motor for all four tracks. The pedal is the step script's (see kit.go): it holds the speed the range and the
# throttle ask for, within what 600 kW can push. %.0f kN at the ground, geared for %.0f m/s at rated revs.
[[motor]]
name = "hydrostat"
engine = "engine"
out = "main"
throttle = "pedal.value"
torque = %.0f
torque_curve = [1.0, 1.0, 1.0]
inertia = 0.1

[[diff]]
name = "front_rear"
in = "main"
out = ["front_line", "rear_line"]
ratio = %.3f
limited_slip = 2.0

[[diff]]
name = "front_tracks"
in = "front_line"
out = ["track_fl", "track_fr"]
limited_slip = 6.0

[[diff]]
name = "rear_tracks"
in = "rear_line"
out = ["track_rl", "track_rr"]
limited_slip = 6.0

[[brake]]
name = "service"
%s
torque = 40000
ask = "brake.value"

[[brake]]
name = "standing"
%s
torque = 40000
ask = "hold_brake.value"
unseated = 0

''' % (PUSH / 1000, TOP, TORQUE, RATIO, ALL, ALL)
VALUES = '''[[value]]
name = "pedal"         # v36: the drive's push, -1 to 1 (step script)

[[value]]
name = "hold_brake"    # how hard the brake holds the standing machine

[[value]]
name = "revs"          # the engine's revs, 0 idle to 1 rated

[[value]]
name = "crawler_fl"    # where each crawler is steered, a share of its 60 degrees, + to the left

[[value]]
name = "crawler_fr"

[[value]]
name = "crawler_rl"

[[value]]
name = "crawler_rr"

'''


def item(s):
    s = once(s, 'power = 220000\ngovernor = { range = "range.position", range_rpm = [1600, 1900, 2100, 2100], load_rpm = 300, demand = "drive.push", demand_free = 0.3, demand_full = 0.75 }\n',
             'revs = "revs.value"                  # v36: set by the step script (the 600 kW is its law too, see kit.go)\nrevs_s = 0.5\n')
    s = cut(s, "[[track_pair]]\n", "[[engine]]", gear())
    s = cut(s, "[[hydrostatic_drive]]\n", "[[seat]]", DRIVE)
    s = cut(s, '[[value]]\nname = "drive_ask"', "[[recovery]]", "")
    i = s.index("[[recovery]]"); s = s[:i] + VALUES + s[i:]
    s = once(s, "# 30 front, 60 rear). A tiny", "# 30 front, 60 rear, 90 crab). A tiny")
    s = once(s, 'min_deg = -5\nmax_deg = 65\n', 'min_deg = -5\nmax_deg = 95\n')
    s = once(s, 'label = "Steering mode (all / front / rear)"', 'label = "Steering mode (all / front / rear / crab)"')
    s = once(s, 'speeds = { left = "drive.left_speed", right = "drive.right_speed" }', 'speeds = { left = "track_fl.speed", right = "track_fr.speed" }')
    for sx in ("", "-"):                                                                  # the bodies' boxes grow with the pads
        for sz in ("", "-"):
            s = once(s, "{ box = [0.45, 0.20, 0.930], at = [%s4.300, -0.950, %s2.700] }" % (sx, sz),
                     "{ box = [0.60, 0.20, 0.930], at = [%s4.450, -0.950, %s2.700] }" % (sx, sz))
    assert "drive." not in re.sub(r"#.*", "", s).replace("drivers.", ""), "drive left"
    return s


GO = '''-- v36: the script is the whole drive, as the cold planer's: it leads the machine up to the speed asked and down again,
-- pushing or holding back as it must within what 600 kW can push at that speed, and stands on the brake once stopped.
kit.pedal, kit.parked, kit.revs = machine.value("pedal"), machine.value("hold_brake"), machine.value("revs")
kit.crawlers = { { 1, 2.7, machine.value("crawler_fl") }, { -1, 2.7, machine.value("crawler_fr") }, { 1, -2.7, machine.value("crawler_rl") }, { -1, -2.7, machine.value("crawler_rr") } }
kit.bend, kit.crab = 0, 0
kit.led, kit.push, kit.standing, kit.said = 0, 0, true, 0
local TOP_SPEED = 5.6                              -- m/s at a range share of 1: 20 km/h
local FULL_SPEED = 1.25                            -- m/s up to which the engine can give the whole 480 kN
local BACK_MOST = 0.35                             -- the share of the push it holds back with
function kit.go(want: number, range: number, busy: boolean, dt: number)
    local v = machine.forward_speed()
    local running = machine.running()
    kit.revs:set(if not running then 0 elseif busy or want ~= 0 or math.abs(v) > 0.1 then ({ 0.62, 0.85, 1, 1 })[range] else 0)
    if machine.lever("brake") > 0.05 or not running then
        -- the brake's own row does the braking; a dead engine holds the machine back
        kit.led, kit.push, kit.standing = v, 0, math.abs(v) < 0.15
        kit.pedal:set(0)
        kit.parked:set(if kit.standing then 1 elseif running then 0 else 0.5)
        return
    end
    local quick = if range == 4 then 1.5 else 0.8  -- m/s2, gently while the pan may be down
    if math.abs(want) < math.abs(kit.led) then quick = if range == 4 or math.abs(v) > 1.2 then 2.5 else 0.8 end
    kit.led += math.clamp(want - kit.led, -quick * dt, quick * dt)
    kit.led = math.clamp(kit.led, v - 1, v + 1)
    kit.standing = want == 0 and math.abs(kit.led) < 0.03 and (kit.standing or math.abs(v) < 0.08)
    if kit.standing then
        kit.push = 0
        kit.pedal:set(0)
        kit.parked:set(1)
        return
    end
    kit.parked:set(0)
    local able = math.min(1, FULL_SPEED / math.max(math.abs(v), 0.01))
    local fore = if v < -0.05 then BACK_MOST else able
    local back = if v > 0.05 then BACK_MOST else able
    local err = kit.led - v
    kit.push = math.clamp(kit.push + err * dt * 1.2, -back, fore)
    local pedal = math.clamp(err * 0.5 + kit.push, -back, fore)
    kit.pedal:set(pedal)
    kit.said -= dt
    if range == 4 and kit.said <= 0 then
        kit.said = 5
        log(string.format("travel: %.1f km/h of %.1f asked, push %.0f of %.0f kN, slope %.0f%%", v * 3.6, want * 3.6, pedal * 480, fore * 480, hull:forward().y * 100))
    end
end

-- The steering: every crawler points round one turning centre, so the inner ones turn much farther than the outer ones. The
-- innermost goes to 60 degrees with the mould up and to 35 with it down; at speed no more than 3.5 m/s2 across.
function kit.steer(lift: number, dt: number)
    local s = -machine.lever("steer")              -- the control's right end is its positive one
    local cap = if lift < 0.25 then 35 else 60
    local ahead = if steerMode == 1 then 2.7 elseif steerMode == 2 then -2.7 else 0      -- the pair that is not steered: the centre is beside it
    local most = 1 / (4.3 + (2.7 + math.abs(ahead)) / math.tan(math.rad(cap)))
    local v = machine.forward_speed()
    most = math.min(most, 3.5 / math.max(v * v, 0.01))
    kit.bend += math.clamp((if steerMode == 3 then 0 else s * most) - kit.bend, -0.1 * dt, 0.1 * dt)
    kit.crab += math.clamp((if steerMode == 3 then s * math.min(cap, 45) else 0) - kit.crab, -30 * dt, 30 * dt)
    for _, c in kit.crawlers do
        local deg = math.deg(math.atan((c[2] + ahead) * kit.bend / (1 - c[1] * 4.3 * kit.bend))) + kit.crab
        c[3]:set(math.clamp(deg / 60, -1, 1))
    end
end

'''


def step(s):
    s = once(s, "-- 0 all-steer, 1 front, 2 rear: kept on the hidden steer_mode dial (0 / 30 / 60 degrees)",
             "-- 0 all-steer, 1 front, 2 rear, 3 crab: kept on the hidden steer_mode dial (0 / 30 / 60 / 90 degrees)")
    s = once(s, '"Steering: rear pods" }', '"Steering: rear pods", "Steering: crab" }')
    s = once(s, 'drive = machine.value("drive_ask"), ', "")
    s = once(s, "-- Cruise: full ahead in the range picked (X)", GO + "-- Cruise: full ahead in the range picked (X)")
    s = once(s, "    kit.drive:set(if kit.cruise then 1 else math.clamp(throttle, -1, 1))\n",
             "    local ask = if kit.cruise then 1 elseif math.abs(throttle) < 0.03 then 0 else math.clamp(throttle, -1, 1)\n"
             "    kit.go(ask * share * TOP_SPEED, range, laying, dt)\n")
    s = cut(s, "local function engineLoad(): number\n", "\nfunction start()", '''local function engineLoad(): number
    return math.clamp(math.max(machine.pump_load(), math.abs(kit.pedal:get() * machine.forward_speed()) / FULL_SPEED), 0, 1)
end
''')
    s = once(s, 'machine.joint("steer_mode") + 15) / 30), 0, 2)', 'machine.joint("steer_mode") + 15) / 30), 0, 3)')
    s = once(s, "(steerMode + 1) % 3", "(steerMode + 1) % 4")
    s = once(s, "    kit.travel(dt, paveOn, laying, estop)\n", "    kit.travel(dt, paveOn, laying, estop)\n    kit.steer(lift, dt)\n")
    s = once(s, "lugFor > 4 ", "lugFor > 8 ")            # getting up to 20 km/h takes the full power for some 5 s
    assert "kit.drive" not in s
    return s


DRAW = '''    local mode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 3)
    -- v36: each crawler steers at its frame's rate, lies on the ground under its two ends (one is measured a frame) and
    -- runs its shoes at the pace it moves over the ground there
    local vel, spin = crawl.hull:velocity(), crawl.hull:spin()
    local ahead, across = crawl.hull:forward(), -crawl.hull:right()
    crawl.next = crawl.next % 4 + 1
    for i, pod in pods do
        cur[i] += math.clamp(60 * pod.steer:get() - cur[i], -60 * dt, 60 * dt)
        local sn, cs = math.sin(math.rad(cur[i])), math.cos(math.rad(cur[i]))
        if i == crawl.next then
            local a = crawl.hull:height(vector.create(pod.x + 0.62 * sn, 0, pod.z + 0.62 * cs))
            local b = crawl.hull:height(vector.create(pod.x - 0.62 * sn, 0, pod.z - 0.62 * cs))
            local lie = math.deg(math.atan((a - b) / 1.24))
            if lie == lie then pod.lie = math.clamp(lie, -12, 12) end
        end
        pod.pitch += (pod.lie - pod.pitch) * math.min(1, dt * 8)
        if math.abs(cur[i] - pod.at) + math.abs(pod.pitch - pod.was) > 0.03 then
            pod.at, pod.was = cur[i], pod.pitch
            pod.part:turn(cur[i], pod.pitch)
        end
        local pace = vector.dot(vel + vector.cross(spin, across * pod.x + ahead * pod.z), ahead * cs + across * sn)
        pod.pace = if pace == pace and math.abs(pace) < 50 then pace else 0
        travel[i] += pod.pace * dt
    end
    local l, r = (pods[1].pace + pods[3].pace) / 2, (pods[2].pace + pods[4].pace) / 2

'''


def render(s):
    if "--   * the four track pods swing about" in s: s = cut(s, "--   * the four track pods swing about", "local PITCH", "--   * v36: the four crawlers steer, lie on the ground and run their shoes each on its own;\n")
    for i, (t, _, _) in enumerate(CORNERS):
        s = re.sub(r'\{ "%s", [12], ' % t, '{ "%s", %d, ' % (t, i + 1), s, count=1)
        s = re.sub(r'(name = "pi_%s_\d", side = )[12]' % t, r"\g<1>%d" % (i + 1), s)
    s = cut(s, "local pods = {\n", "local angle = 0", "local pods = {\n" + "".join(
        '    { part = machine.part("pod_%s"), steer = machine.value("crawler_%s"), x = %.2f, z = %.2f, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },\n'
        % (t, t, sx * X, sz * Z) for t, sx, sz in CORNERS) + '}\nlocal crawl = { hull = machine.body("hull"), next = 0, pedal = machine.value("pedal") }\n')
    s = once(s, "local travel = { 0, 0 }", "local travel = { 0, 0, 0, 0 }")
    s = cut(s, "local function steerAngle(", "\n\n\n" if "\nend\n\n\n" in s else "\n\n", '''-- the engine's load, 0-1: the rams' draw, or the drive's push times the speed over what 600 kW gives
local function engineLoad(): number
    return math.clamp(math.max(machine.pump_load(), math.abs(crawl.pedal:get() * machine.forward_speed()) / 1.25), 0, 1)
end''')
    s = cut(s, '    local mode = math.clamp(math.floor((machine.joint("steer_mode")', "    small.n += 1\n", DRAW)
    s = once(s, "    local share = { (travel[1] % PITCH) / PITCH, (travel[2] % PITCH) / PITCH }\n",
             "    local share = {}\n    for i, d in travel do share[i] = (d % PITCH) / PITCH end\n")
    s = once(s, "math.deg((travel[1] + travel[2]) / 2 / 0.26)", "math.deg((travel[3] + travel[4]) / 2 / 0.26)")
    s = once(s, "local load = machine.load()", "local load = engineLoad()")
    s = once(s, "local work = machine.drive_load()", "local work = engineLoad()")
    s = once(s, "mode == 0, mode == 1, mode == 2", "mode == 0, mode == 1 or mode == 3, mode == 2 or mode == 3     -- crab lights both")
    s = re.sub(r"lugFor > 4\b", "lugFor > 8", s)
    for w in ("steerAngle", "track_speed", "GAUGE", "MAX_DEG", " ARM"):
        assert w not in s, w
    return s


def model(f):
    m = mesh_io.read_mesh(f)
    parts = m["parts"]; ix = {p[0]: i for i, p in enumerate(parts)}
    for k, (p, _, _) in enumerate(m["prims"]):
        n = parts[p][0]
        q = re.match(r"ps_(f|r)(l|r)_\d\d$", n)
        if not q: continue
        side = 1 if q[2] == "l" else -1
        v = bytearray(m["verts"][k])
        for o in range(0, len(v), 28):
            x = struct.unpack_from("<f", v, o)[0]
            if x * side > 0: struct.pack_into("<f", v, o, x + side * GROW)
        m["verts"][k] = bytes(v)
    def part(n, parent, at):
        assert n not in ix; ix[n] = len(parts); parts.append([n, ix[parent], list(at), [0.0, 0.0, 0.0, 1.0]])
    for t, _, _ in CORNERS: part("pod_%s_axis2" % t, "pod_" + t, (1.0, 0.0, 0.0))
    k = 0
    for t, sx, sz in CORNERS:
        for _, dz in AXLES:
            part("hubpin_%d" % k, "frame", (sx * (X + GROW / 2), HUB, sz * Z + dz))
            box(m, ix["hubpin_%d" % k], SLOT_STEEL, (40, 40, 42), (0, 0, 0), (0.003, 0.003, 0.003), ((1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)))
            k += 1
    mesh_io.write_mesh(f, m)


def main(src, out):
    assert not os.path.exists(out), out
    shutil.copytree(src, out)
    n = "concrete_paver"
    model(os.path.join(out, n + ".mesh"))
    for f, fn in ((n + ".toml", item), (n + "_step.luau", step), (n + "_render.luau", render)):
        wr(fn(rd(out, f)), out, f)
    wr("# v36: the road wheels are tiny pins at the crawlers' hubs, so the game draws no wheels or belts of its own: the crawlers\n"
       "# are drawn by the render script.\n" + "".join('\n[[road_wheel]]\npart = "hubpin_%d"\nwheel = %d\n' % (k, k) for k in range(12)), out, n + "_rig.toml")
    wr(re.sub(r"(?m)^version = (\d+)", lambda k: "version = %d" % (int(k[1]) + 2), rd(out, "mod.toml"), count=1), out, "mod.toml")


if __name__ == "__main__":
    main(*sys.argv[1:3])
