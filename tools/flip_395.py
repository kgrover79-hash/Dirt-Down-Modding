"""A separate Big Dig 395 with the wheel loaders' [bracket] in place of the S70 [coupler], so the game's own Switch
attachment menu lists our buckets from the seat, and our 395 buckets and 90t tools as hook-on ([hooks]) items.

    python tools/flip_395.py <bigdig395 folder> <bigdig_90t_tools folder> <out folder> <version>
    python tools/flip_395.py <bigdig352 folder> - <out folder> <version>      the 352 itself, its own ids and four buckets
    python tools/flip_395.py <bigdig395 folder> <bigdig_90t_tools folder> <.../bigdig395> <version>
        the 395 itself (the out folder's name says so): it and the Mass, their own ids and buckets, and the 90t tools

As tools/bracket_395.py (v1 to v3), with the half turn moved under the coupler and made to turn: stick -> `coupler` (drawn,
curled by the bucket ram, as the normal 395) -> `rotator` (the bracket, on `flip_joint`). The kit's rules: a hooked tool
hangs in the bracket body's own frame and a [bucket] faces its lip along +z, away from the machine; an excavator's bucket
hangs turned round from that. So flip_joint at 180 is the usual way, at 0 the bucket faces forward. Its axis stands square to
the line through the coupler's two seats, through their middle, so a half turn swaps the two pins between the seats.
"""
import math, os, re, shutil, struct, subprocess, sys, tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
from bucket_frame import bucket_table

src, t90, out, version = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
if os.path.exists(out):
    sys.exit("out folder exists: " + out)

S1, S2 = (-0.0711, 0.4007), (0.5966, 0.5184)            # the drawn coupler's two pins, (y, z) from the bucket pin
SEAT = math.degrees(math.atan2(S2[1] - S1[1], S2[0] - S1[0]))
IS352 = os.path.basename(os.path.normpath(src)) == "bigdig352"
OWN = IS352 or os.path.basename(os.path.normpath(out)) == "bigdig395"       # the machine itself, not the separate test mod
CARRIER, STEM = ("bigdig352", "bigdig352") if IS352 else ("bigdig395_hookon", "bigdig395")
# each arm's boom pin to stick pin and stick pin to bucket pin, and the rocker's angle its four-bar gives at the bucket's 100 deg
ARMS = {"bigdig352": ("6.9, 3.9", "58.25"), "bigdig395": ("8.384285, 3.81459", "58.25"), "bigdig395_mass": ("7.452383, 2.89402", "66.71")}


def f(v):
    s = ("%.6f" % (round(v, 6) + 0.0)).rstrip("0")
    s = s + "0" if s.endswith(".") else s
    return "0.0" if s in ("-0.0", "0.0") else s


def v3(p):
    return "[%s, %s, %s]" % tuple(f(c) for c in p)


def rd(p):
    return open(p, encoding="utf-8", newline="").read().replace("\r\n", "\n")


def wr(name, text):
    open(os.path.join(out, name), "w", encoding="utf-8", newline="\n").write(text)


def nums(t):
    return [float(x) for x in t.split(",")]


def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a[:90])
    return t.replace(a, b)


def sub1(pat, rep, t, flags=re.M):
    t, n = re.subn(pat, rep, t, flags=flags)
    assert n == 1, (n, pat)
    return t


def line_deg(pins):
    return math.degrees(math.atan2(pins[1][2] - pins[0][2], pins[1][1] - pins[0][1]))   # from +y toward +z


LINE = SEAT + 180                                        # the pins' line in every tool's frame: seat end up, wedge end down
A = math.radians(SEAT + 90)
U = (0.0, math.cos(A), math.sin(A))                      # the flip's axis, square to the seats' line
MID = (0.0, (S1[0] + S2[0]) / 2, (S1[1] + S2[1]) / 2)    # the seats' middle, from the bucket pin: the bracket's origin
BAR = (0.0, S2[0] - MID[1], S2[1] - MID[2])              # the hook shaft from it, drawn at 0: a half turn stands it on S1


# ---------------------------------------------------------------- the tools
# 90t tools v14 states the rock bucket's pins about 0.2 m off the ones its model shows, so there it hangs beside the hooks;
# these are the drawn ones, fitted to the mesh (0.677 m apart, the coupler's seats 0.678)
PINS = {"t90_rock_bucket": [[0.0, -0.2968, -0.4632], [0.0, -0.9734, -0.4613]]}


def tool(folder, name, iid, title):
    text = rd(os.path.join(folder, name + ".toml"))
    d = tomllib.loads(text)
    pins = PINS.get(name, d["s_pins"]["pins"])
    turn = (LINE - line_deg(pins) + 540) % 360 - 180
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    R = lambda p: (p[0], p[1] * c - p[2] * s, p[1] * s + p[2] * c)
    # the lowest corner of every body's boxes, turned
    low = 9e9
    for b in d["body"]:
        for sh in b["shape"]:
            assert all(abs(q) < 1e-9 for q in sh.get("rot_deg", [0, 0, 0])[1:]), sh
            a = math.radians(sh.get("rot_deg", [0])[0] + turn)
            low = min(low, R(sh["at"])[1] - abs(sh["box"][1] * math.cos(a)) - abs(sh["box"][2] * math.sin(a)))
    P = lambda p: (lambda q: (q[0], q[1] - low, q[2]))(R(p))
    tr = lambda m, fn: m.group(1) + v3(fn(nums(m.group(2))))
    res, table = [], None
    for ln in text.split("\n"):
        code = ln.split("#")[0]
        if "box = [" in code:
            m = re.search(r"rot_deg = \[([^,\]]+),", ln)
            r = ((float(m.group(1)) if m else 0.0) + turn + 540) % 360 - 180
            if m:
                ln = ln[:m.start()] + "rot_deg = [%s," % f(r) + ln[m.end():]
            else:
                ln = re.sub(r"(\bat = \[[^\]]+\])", lambda q: q.group(1) + ", rot_deg = [%s, 0.0, 0.0]" % f(r), ln, count=1)
            ln = re.sub(r"(\bat = )\[([^\]]+)\]", lambda q: tr(q, P), ln, count=1)
        elif re.match(r"cut = .*\bat = ", code):
            ln = re.sub(r"(\bat = )\[([^\]]+)\]", lambda q: tr(q, P), ln, count=1)
        elif re.match(r"(at|origin|center_of_mass) = \[", code):
            ln = re.sub(r"^(\w+ = )\[([^\]]+)\]", lambda q: tr(q, P), ln, count=1)
        elif re.match(r"(axis|face|through) = \[", code):
            ln = re.sub(r"^(\w+ = )\[([^\]]+)\]", lambda q: tr(q, R), ln, count=1)
        res.append(ln)
    text = "\n".join(res)
    if "bucket" in d:
        table = bucket_table(tomllib.loads(text)["body"][0]["shape"], d["bucket"]["heap"])[0].strip("\n")
        table = re.sub(r"(?m)^half_width = .*$", "half_width = " + f(d["bucket"]["half_width"]), table)
        text = sub1(r"^\[bucket\][^\n]*\n(?:[a-z_]+ = [^\n]*\n)+", lambda m: table + "\n", text)
    p1 = P(pins[0])
    text = sub1(r"^\[s_pins\]\n(?:[a-z_]+ = [^\n]*\n)+", lambda m: '''# Hooks for a loader's bracket (tools/flip_395.py): the seat hook on the coupler's first pin.
[hooks]
offset = %s
bar = %s
ear_x = 0.25
seat_radius = 0.08
''' % (v3(tuple(b - q for b, q in zip(BAR, p1))), v3(BAR)), text)
    # the drawn model follows its body: Rz.Ry.Rx in the file, so a half turn about z changes the x turn's way round
    rx, ry, rz = d["model"].get("rot_deg", [0.0, 0.0, 0.0])
    assert ry == 0 and rz in (0, 180), (name, rz)
    rot = [((rx + (turn if rz == 0 else -turn)) + 540) % 360 - 180, 0.0, rz]
    off = P(d["model"].get("offset", [0.0, 0.0, 0.0]))
    text = text[:text.index("\n[model]")] + re.sub(r"(?m)^(rot_deg|offset) = \[[^\n]*\n?", "", text[text.index("\n[model]"):]).rstrip("\n") + \
        "\nrot_deg = %s\noffset = %s\n" % (v3(rot), v3(off))
    text = sub1(r'\Aname = "[^"]*"', 'name = "%s"' % title, text)
    text = text.replace("# An S70 tool: its frame is the coupler's (origin on the bucket pin, the carrier's axes with the bucket hinge at 0),\n"
                        "# every box the carrier's old one moved by the pin and turned about the S pins' line. Made by tools/coupler_395.py.\n", "")
    text = text.replace("# An S70 tool in the coupler's frame (tools/coupler_volvo.py): it hangs on every S70 coupler as the Volvo's own bucket.\n", "")
    wr(name + ".toml", text)
    for x in (d["model"]["file"], d["model"]["coarse"], d["model"].get("rig")):
        if x:
            shutil.copy2(os.path.join(folder, x), os.path.join(out, x))
    print("%-20s turned %6.2f deg, origin %.3f m lower" % (name, turn, -low))
    return iid, name + ".toml"


# ---------------------------------------------------------------- the grade hold: ours, the game's excavator law needs a [coupler]
GRADE = '''-- ======================================================================
-- Grade hold on hook-on tools (tools/flip_395.py). The game's excavator servo works only on an S70 coupler, so this is
-- ours: while Hold grade is on, the boom keeps the tool's lip on the held surface and the bucket ram keeps the tool's
-- angle, the operator working the stick and the swing. The boom cancels what the stick really does, not what its lever
-- asks, and the stick is slowed to what the boom can follow. The bucket lever trims the angle, the boom lever lets go.
-- ======================================================================
local curlMost = 180.0     -- deg the bucket may curl in to: less while the flip turns or faces a tool forward, so it clears the stick
local gradeStep: any = nil
do
    local GAIN = 4.0          -- m/s the lip is brought back at for each metre off the surface
    local MOST = 0.6          -- m/s, the most of it
    local RELEASE = 0.2       -- boom lever past this lets the hold go; the bucket lever past it trims
    local KEEP = 4.0          -- deg/s for each degree the tool's angle is off
    local SOFT = 0.6          -- s the stick eases in over: slower than without the hold, so the boom keeps up with it
    local ROOM = 0.7          -- the share of the boom's speed the stick may use up
    local LB, LS = @ARM@     -- boom pin to stick pin, stick pin to bucket pin
    local house = machine.body("house")
    local on, armed, angle, press, stuck = false, false, 0.0, 1.0, 0.0

    gradeStep = function(dt: number): boolean
        if not hold or not hold:engaged() then on = false return false end
        local boom, stick, bucket = arm[1].ram, arm[2].ram, arm[3].ram
        local b, s, k = machine.joint("boom_joint"), machine.joint("stick_joint"), machine.joint("bucket_joint")
        if not on then on, armed, angle, press, stuck = true, false, b - s - k, 1.0, 0.0 end
        local lift, tilt = machine.lever("lift"), machine.lever("tilt")
        if math.abs(lift) <= RELEASE then armed = true
        elseif armed then hold:let_go() on = false return false end

        -- how far ahead of the boom's and the stick's pins the bucket pin stands, level whatever the machine leans
        local lean = math.atan2(house:forward().y, house:up().y)
        local zs = LS * math.cos(math.rad(b - s) + lean)
        local zb = math.max(2.0, LB * math.cos(math.rad(b) + lean) + zs)

        -- the stick: the lever's, slowed to what the boom can cancel, and stopped at its out-stop as without the hold
        local want = math.clamp(machine.lever("reach"), -1, 1)
        arm[2].v += (want - arm[2].v) * math.min(1, dt / SOFT)
        if want == 0 and math.abs(arm[2].v) < 0.01 then arm[2].v = 0 end
        arm[2].v = math.max(arm[2].v, -math.clamp((s - STICK_OUT) / 6, 0, 1))
        local most = ROOM * boom:rate() * zb / math.max(0.5, math.abs(zs)) / stick:rate()
        local sAsk = math.clamp(arm[2].v * pumpF.stick, -most, most)

        -- the boom: back to the surface, plus what cancels the stick's own rise or fall
        local err = hold:error()
        local up = math.clamp(GAIN * err, -MOST, MOST) + math.rad(machine.joint_speed("stick_joint")) * zs
        local bAsk = math.clamp(math.deg(up / zb) / boom:rate(), -1, 1)
        -- pressing on ground it cannot cut: ease off rather than lift the machine
        if err < -0.01 and bAsk < -0.02 and machine.cut_force() > 0
            and machine.joint_speed("boom_joint") > 0.25 * bAsk * boom:rate() then
            stuck += dt
            if stuck > 0.15 then press = math.max(0, press - 4 * dt) end
        else
            stuck = 0
            press = math.min(1, press + 1.5 * dt)
        end
        if bAsk < 0 then bAsk *= press end

        -- the bucket: the tool's angle kept, or trimmed by its lever
        local kAsk
        if math.abs(tilt) > RELEASE then
            kAsk = tilt
            angle = b - s - k
        else
            local turn = machine.joint_speed("boom_joint") - machine.joint_speed("stick_joint")
            kAsk = math.clamp((turn + KEEP * (b - s - k - angle)) / bucket:rate(), -1, 1)
        end
        if curlMost < 120 then kAsk = math.min(kAsk, math.clamp((curlMost - k) / 6, 0, 1)) end
        arm[1].v, arm[3].v = 0, 0
        pumps(dt, bAsk, sAsk, kAsk, slewAsk)
        boom:ask(bAsk, 1)
        stick:ask(sAsk)
        bucket:ask(kAsk, 1)
        if slewRam then slewRam:ask(slewAsk) end
        return true
    end
end

'''


FLIP = '''
-- ======================================================================
-- Bucket flip (tools/flip_395.py): a press of Flip bucket turns what hangs on the coupler half round, to face forward or back.
-- It starts only with the arm's and the tracks' levers let go and grade hold off; it holds either way as a shut column of oil.
-- ======================================================================
local fStep = step
local fRam: any = nil
local fGoal: number? = nil      -- 180 the usual way, 0 facing forward
local fBusy = false
local FLIP_CURL, FACE_CURL = 60, 85     -- deg: every tool clears the stick through the turn, and facing forward (check_flip_395.py)
local FLIP_REST = { "lift", "reach", "tilt", "slew", "track_l", "track_r" }
function step(dt)
    fStep(dt)
    if fRam == nil then
        local ok, r = pcall(machine.ram, "flip_ram")
        fRam = if ok then r else false
        if not ok then print("395 hook-on: no flip_ram: " .. tostring(r)) end
    end
    if not fRam then return end
    local a = machine.joint("flip_joint")
    -- new, loaded, respawned: the way it stands is the way it is wanted
    if fGoal == nil or (not fBusy and math.abs(a - fGoal) > 90) then fGoal = if a > 90 then 180 else 0 end
    if machine.pressed("flip") then
        local moving = hold and hold:engaged()
        for _, n in FLIP_REST do if math.abs(machine.lever(n)) > 0.05 then moving = true end end
        if machine.joint("bucket_joint") > FLIP_CURL then
            machine.toast("Flip: dump the bucket out further first")
        elseif moving then
            machine.toast("Flip: let go of the levers, grade hold off")
        else
            fGoal = 180 - (fGoal :: number)
            machine.toast(if fGoal == 0 then "Bucket turning to face forward" else "Bucket turning back to normal")
            print(string.format("395 hook-on flip to %.0f from %.1f, bucket %.1f", fGoal :: number, a, machine.joint("bucket_joint")))
        end
    end
    local e = (fGoal :: number) - a
    local busy = math.abs(e) > 1
    if fBusy and not busy then print(string.format("395 hook-on flip done at %.2f", a)) end
    fBusy = busy
    curlMost = if busy then FLIP_CURL else if fGoal == 0 then FACE_CURL else 180
    fRam:ask(math.clamp(e / 15, -1, 1), 1)
end
'''


WATCH = '''
-- Test readout (tools/flip_395.py): each second the arm shakes with its levers let go, how far each hinge swung, to the log.
local wStep, wT, wLeft, wOld = step, 0.0, 40, 0.0
local wN = { "boom_joint", "stick_joint", "flip_joint", "bucket_joint", "rocker_joint" }
local wLo: { number }, wHi: { number } = {}, {}
function step(dt)
    wStep(dt)
    if wLeft <= 0 then return end
    wOld += dt
    if math.abs(machine.lever("lift")) + math.abs(machine.lever("reach")) + math.abs(machine.lever("tilt")) + math.abs(machine.lever("slew")) > 0.02 then
        wT = -1.0
        return
    end
    if fBusy then wT = -1.0 return end
    wT += dt
    if wT < 0 then return end
    for i, n in wN do
        local a = machine.joint(n)
        if wT <= dt * 1.5 or wLo[i] == nil then wLo[i], wHi[i] = a, a end
        wLo[i], wHi[i] = math.min(wLo[i], a), math.max(wHi[i], a)
    end
    if wT < 1.0 then return end
    wT = 0.0
    if wHi[4] - wLo[4] > 0.05 or wHi[1] - wLo[1] > 0.03 or wLeft > 37 then
        wLeft -= 1
        local s = ""
        for i, n in wN do s ..= string.format(" %s %.2f~%.3f", string.gsub(n, "_joint", ""), wLo[i], wHi[i] - wLo[i]) end
        print(string.format("395 hook-on t=%.0f run=%s load b=%.2f k=%.2f:%s", wOld, tostring(machine.running()),
            machine.joint_load("boom_joint"), machine.joint_load("bucket_joint"), s))
    end
end
'''


def carrier(STEM=STEM):
    arm, rocker = ARMS[STEM]
    t = rd(os.path.join(src, STEM + ".toml"))
    d = tomllib.loads(t)
    pin = [j for j in d["joint"] if j["name"] == "bucket_joint"][0]["at"]
    if not OWN:
        t = sub1(r'\Aname = "[^"]*"', 'name = "Big Dig 395 CAT - Quick Switch (test)"', t)
    mid = tuple(a + b for a, b in zip(pin, MID))
    m = re.search(r'(?ms)^\[\[body\]\]\nname = "coupler"\n.*?(?=^\[\[)', t)
    t = t[:m.start()] + '''[[body]]
name = "coupler"
part = "coupler"          # the drawn quick coupler
tool_coat = true
origin = %s
mass = 700
inertia = [1500, 1500, 1500]   # a light body in the chain to a loaded bucket shakes (v2, 2026-12-29)
friction = 0.2
sleeps = false
solver = { velocity_steps = 80, position_steps = 16 }
shape = [{ box = [0.05, 0.05, 0.05], at = %s, ground = false }]

# What the tools hang on (tools/flip_395.py): it turns half round under the coupler, about the middle of its two seats.
# Drawn at 0 it faces a tool forward, as a loader's bracket does; at 180 the usual way for an excavator.
[[body]]
name = "rotator"
origin = %s
mass = 400
inertia = [1500, 1500, 1500]
friction = 0.2
sleeps = false
solver = { velocity_steps = 80, position_steps = 16 }
shape = [{ box = [0.05, 0.05, 0.05], at = %s, ground = false }]

''' % (v3(pin), v3(pin), v3(mid), v3(mid)) + t[m.end():]
    # 10 deg further open than the normal 395's -40, so a bucket facing forward tilts back further; the link jams at about -55
    t = sub1(r'(name = "bucket_joint"\n(?:[a-z_]+ = [^\n]*\n)*?)min_deg = -40\b', r'\1min_deg = -50', t)
    m = re.search(r'(?ms)^\[\[joint\]\]\nname = "bucket_joint"\n.*?(?=^\[\[)', t)
    t = t[:m.end()] + '''[[joint]]
name = "flip_joint"
kind = "hinge"
parent = "coupler"
child = "rotator"
at = %s
axis = %s
min_deg = 0
max_deg = 180
start_deg = 180   # the usual way round

''' % (v3(mid), v3(U)) + t[m.end():]
    m = re.search(r'(?ms)^\[\[ram\]\]\nname = "bucket_ram"\n.*?(?=^\[\[)', t)
    t = t[:m.end()] + '''# The flip (tools/flip_395.py), worked by the step script on the Flip bucket control
[[ram]]
name = "flip_ram"
hung_reach = 0.9
joint = "flip_joint"
pump = "pump"
rate_deg = 50.0
rise_s = 0.3
inertia = 1500.0
relief = 900000

''' + t[m.end():]
    t = sub1(r'(\[\[ram\]\]\nname = "bucket_ram"\n)', r'\1hung_reach = 1.3   # the pinned tool and its load carried here\n', t)
    t = sub1(r'(?m)^inertia = 182\.0[^\n]*', 'inertia = 3500.0   # the coupler and the rotator about its pin', t)
    # the rocker delivered where the step script's four-bar puts it at the bucket's start (100 deg), not at its drawn rest
    t = sub1(r'(\[\[joint\]\]\nname = "rocker_joint"\n(?:[a-z_]+ = [^\n]*\n)+)', r'\g<1>start_deg = %s\n' % rocker, t)
    # the servo is the S70 coupler's own: the step script holds grade here
    t = sub1(r'^edge = "pinned"[^\n]*', 'edge = "pinned"   # the lip of the tool the bracket pins; the step script works the rams', t)
    t = sub1(r'^servo = [^\n]*\n', '', t)
    m = re.search(r'(?ms)^\[coupler\]\n(?:[a-z_]+ = [^\n]*\n?)+', t)
    t = t[:m.start()] + '''[[control]]
name = "flip"
label = "Flip bucket"
kind = "press"
key = "X"

# The loaders' bracket: the game's Switch attachment lists every hook-on tool from the seat.
[bracket]
body = "rotator"
bar = %s
curl = "flip_ram"
release = { joint = "boom_joint", min_deg = -47 }
lock = "lock.value"
lock_reach = 0.4
''' % v3(tuple(a + b for a, b in zip(mid, BAR))) + t[m.end():]
    t = t.replace("# ---- The S70 quick coupler (v41, tools/coupler_395.py) ----", "# ---- The quick coupler (tools/flip_395.py) ----")
    # The seat's Float is the pinned attachment's on an item with a [bracket] (the README's `float`): with a bucket on, the
    # step script reads the toggle 0 and the card has no line. So boom float is a control of its own, with its own line.
    t = sub1(r'^float = "float"[^\n]*\n', '', t)
    t = sub1(r'(\[\[control\]\]\nname = "float"\nlabel = "Boom float"\nkind = "toggle"\n)', r'\1shows = "float.value"   # its line on the seat card\n', t)
    wr(STEM + ".toml", t)

    s = rd(os.path.join(src, STEM + "_step.luau"))
    s = once(s, "local function arm_step(dt: number)\n", GRADE.replace("@ARM@", arm) + "local function arm_step(dt: number)\n")
    a = s.index("    -- v42: the grade hold is the game's excavator servo now")
    z = s.index("    local grading = false\n", a)
    s = s[:a] + "    if gradeStep(dt) then return end\n" + s[z:]
    if IS352:      # the anti-lift is told while the hold has the arm, as before, and is asked after the curl's stop
        s = once(s, "    if gradeStep(dt) then return end\n", "    if gradeStep(dt) then\n        antiLift(dt, 0, 0, 0, true)\n        return\n    end\n")
    after = "    local boom, stick, bucket = antiLift(" if IS352 else "    pumps(dt, arm[1].v, arm[2].v, arm[3].v, slewAsk)\n"
    s = once(s, after, "    if curlMost < 120 then arm[3].v = math.min(arm[3].v, math.clamp((curlMost - machine.joint(\"bucket_joint\")) / 6, 0, 1)) end\n"
             + after)
    wr(STEM + "_step.luau", s.rstrip("\n") + "\n" + (FLIP.replace("395 hook-on", STEM[6:]) if OWN else FLIP + WATCH))



if IS352:
    shutil.copytree(src, out, ignore=lambda d, n: [x for x in n if x == "workshop.toml"])
    carrier()
    for n in ("hd", "sd", "gd1750", "gd2050"):
        n = "bd352_%s_bucket" % n
        tool(src, n, None, tomllib.loads(rd(os.path.join(src, n + ".toml")))["name"])
    wr("mod.toml", sub1(r"^version = \d+", "version = %d" % version, rd(os.path.join(src, "mod.toml"))))
    print("ok", out)
    sys.exit()

if OWN:        # the 395 and the Mass; the 90t mod's own tools fit only the S70 coupler, so hook-on copies come along
    shutil.copytree(src, out, ignore=lambda d, n: [x for x in n if x == "workshop.toml"])
    carrier()
    carrier("bigdig395_mass")
    items = []
    for folder, n, iid in ((src, "bd395_gp_bucket", None), (src, "bd395_mass_bucket", None), (t90, "t90_rock_bucket", "bigdig395_90t_rock"),
                           (t90, "t90_sorting_bucket", "bigdig395_90t_sorting"), (t90, "t90_rock_claw", "bigdig395_90t_claw")):
        it = tool(folder, n, iid, tomllib.loads(rd(os.path.join(folder, n + ".toml")))["name"])
        items += [it] if iid else []
    wr("mod.toml", sub1(r"^version = \d+", "version = %d" % version, rd(os.path.join(src, "mod.toml"))).rstrip("\n") + "\n"
       + "".join('\n[[item]]\nid = "%s"\nfile = "%s"\n' % it for it in items))
    print("ok", out)
    sys.exit()

skip = ("_mass", "bd395_", "workshop.toml", "mod.toml")
shutil.copytree(src, out, ignore=lambda d, n: [x for x in n if any(k in x for k in skip)])
carrier()
items = [tool(src, "bd395_gp_bucket", "bd395_hook_gp", "395 GP bucket, hook-on 5.1 m3 / 6.6 yd3"),
         tool(src, "bd395_mass_bucket", "bd395_hook_mass", "395 Mass bucket, hook-on 7.8 m3 / 10.2 yd3"),
         tool(t90, "t90_rock_bucket", "t90_hook_rock", "90t rock bucket, hook-on 4.5 m3 / 5.9 yd3"),
         tool(t90, "t90_sorting_bucket", "t90_hook_sorting", "90t sorting bucket, hook-on 5.5 m3 / 7.1 yd3"),
         tool(t90, "t90_rock_claw", "t90_hook_claw", "90t rock claw, hook-on")]
wr("mod.toml", '''format = 2
id = "%s"
name = "Big Dig 395 Quick Switch (test)"
author = "Model by Roughneck Modding Crew, with permission; Big Dig rig"
version = %d
''' % (CARRIER, version) + "".join('\n[[item]]\nid = "%s"\nfile = "%s"\n' % it for it in [(CARRIER, STEM + ".toml")] + items))
print("ok", out)
