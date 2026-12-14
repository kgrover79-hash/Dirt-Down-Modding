"""Build the Big Dig 988 format-2 package from the "CAT 988 V19" wheel loader (personal conversion,
model's origin unknown), with the Big Dig treatment:

  - pumpkin orange, "Powered by AI" badges on the hood sides and the rear grille plate (the model
    carries no CAT lettering, only blank plates) - tools/repaint.py, arm "988"
  - Cat 988K spec sheet (reference/cat988k_specs.txt, Std Lift, 35/65 R33 tyres):
      * operating weight and the unloaded front/rear axle split of the matching bucket: body masses
        scaled to the weight, then the rear frame's centre of mass moved so the axle split matches
      * breakout force of that bucket, applied at the bucket's tip radius (as Big Dig 395)
      * rated speed 1700 rpm (401 kW net was already right)
      * gears to the sheet's 6.5 / 11.6 / 20.4 / 34.7 km/h forward, 7.5 / 13.3 / 23.2 km/h reverse
      * steering at the sheet's 86 deg lock to lock in 3.4 s (high idle)
  - shop pictures for both items

Run:  python -I tools\\build_bigdig988.py
"""
import os
import re
import shutil
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)               # -I leaves the script's folder off the path
SRC = os.path.join(ROOT, "reference", "cat988_zip", "mods", "cat988_native", "official", "cat988_native")
OUT = os.path.join(ROOT, "mods", "bigdig988")
MOD_ID = "bigdig988"

#   (source item, its rig, our id, shop name, Cat bucket it matches: operating kg, front kg, rear kg,
#    breakout N, full dump angle at maximum lift deg)
#    The dump angle is 60 deg for both, past Cat's 50/51 and the game's own loader's 55: the user's
#    call after trying Cat's figure in game ("needs more dump angle").
VARIANTS = [
    # rock bucket (model's edge 3.18 m) -> Cat 6.9 m3 rock bucket: 50 530 kg, 27 979 / 22 551, 392 kN
    ("cat988", "cat988_v13_rig.toml", "bigdig988", "Big Dig 988 Rock", 50530, 27979, 22551, 392000, 60),
    # big bucket (model's edge 4.20 m) -> Cat 9.6 m3 general purpose: 53 379 kg, 27 257 / 26 123, 381 kN
    ("cat988_bigbucket", "cat988_bigbucket_v13_rig.toml", "bigdig988_big", "Big Dig 988 Big Bucket",
     53379, 27257, 26123, 381000, 60),
]
RATED_RPM = 1700
FORWARD_KMH = [6.5, 11.6, 20.4, 34.7]
REVERSE_KMH = [7.5, 13.3, 23.2]
STEER_DEG_S = 86 / 3.4
# hydraulic cycle (spec, at 1400-1860 rpm): raise 8.0 s (the source's boom rate already gives it),
# dump 2.2 s, rackback 4.5 s. A ram runs one rate both ways, so the curl ram is rated for the dump
# and the step script asks rackback at RACKBACK_SHARE of it.
DUMP_S, RACKBACK_S = 2.2, 4.5
RACKBACK_SHARE = DUMP_S / RACKBACK_S
# the boom's lift: Cat's two lift cylinders, 210 mm bore at the 32 800 kPa lift/tilt relief, at their
# moment arm about the boom pivot measured off the model's pins (tools/split_lift_cylinders.py)
LIFT_CYL_FORCE = 2 * 3.141592653589793 / 4 * 0.210 ** 2 * 32.8e6
# timing lines in the game log (`mod bigdig988: print: ...`) for every full raise and dump, to see
# what the machine really does in a player's game; set False for a release
TIMING_LOG = False          # the lift-sample prints were for tuning the Z-bar; off since 2026-12-14
# the cycle times are at working revs: a working ram lifts the engine off idle (wheel drives only).
# Game guide: rise = the share of idle-to-rated revs held at a full lever, plus strain more at relief
RAM_REVS = "{ rise = 0.9, strain = 0.1 }"
# gear ranges: the game's one `select` control is the Speed range, each position a share of
# top_speed, stepped with the game's Speed range keys (game guide: a select takes no label)
RANGE_CONTROL = '''
[[control]]
name = "range"
kind = "select"
positions = [%s]
start = 3
''' % ", ".join("%.3f" % (v / FORWARD_KMH[-1]) for v in FORWARD_KMH)


KEY_RAMP_LUAU = '''-- Big Dig 988: a held key reads a steady half lever on a mod machine; ramp it to a full lever over
-- KEY_RAMP_S as the game's own machines do with a held key. Anything else (a stick, a pad) passes.
local KEY_RAMP_S = 0.3
local liftKey, tiltKey = { t = 0 }, { t = 0 }
local function keyed(v: number, st, dt: number): number
    if math.abs(math.abs(v) - 0.5) < 0.002 then
        st.t = math.min(st.t + dt, KEY_RAMP_S)
        return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
    end
    st.t = 0
    return v
end
'''
TIMING_STATE = '''-- Big Dig 988 timing: a full raise and a full dump, held at a full lever, written to the game log
local raiseT, raiseFrom, raiseLoad = nil, 0, 0
local dumpT, dumpFrom, dumpLoad = nil, 0, 0
-- and twice a second while the lift lever is worked: what the lever reads and what the boom does
local sampleT, sampleBoom = 0, nil
local lastCurlAsk = 0
'''
TIMING_LUAU = '''    do
        local bnow = machine.joint("boom_joint")
        if math.abs(lift) > 0.05 then
            if sampleBoom == nil then sampleBoom, sampleT = bnow, 0 end
            sampleT += dt
            if sampleT >= 0.5 then
                print(string.format("lift lever %.2f, boom %.1f deg moving %.1f deg/s, lift ram %.0f%% of relief, curl asked %.2f, hold %s",
                    lift, bnow, (bnow - sampleBoom) / sampleT, machine.joint_load("boom_joint") * 100, lastCurlAsk,
                    tostring(hold:engaged())))
                sampleBoom, sampleT = bnow, 0
            end
        else
            sampleBoom = nil
        end
    end
    do
        local bj, cj = machine.joint("boom_joint"), machine.joint("curl_joint")
        local blo, bhi = machine.joint_range("boom_joint")
        local clo, chi = machine.joint_range("curl_joint")
        if lift > 0.9 then
            if raiseT == nil and bj < 1 then raiseT, raiseFrom, raiseLoad = 0, bj, 0 end
            if raiseT ~= nil then
                raiseT += dt
                raiseLoad = math.max(raiseLoad, machine.joint_load("boom_joint"))
                if bj >= bhi - 1 then
                    print(string.format("raise %.0f to %.0f deg in %.1f s, the lift ram at up to %.0f%% of its relief",
                        raiseFrom, bj, raiseT, raiseLoad * 100))
                    raiseT = nil
                end
            end
        else
            raiseT = nil
        end
        if tilt < -0.9 then
            if dumpT == nil and cj > chi - 3 then dumpT, dumpFrom, dumpLoad = 0, cj, 0 end
            if dumpT ~= nil then
                dumpT += dt
                dumpLoad = math.max(dumpLoad, machine.joint_load("curl_joint"))
                if cj <= clo + 1 then
                    print(string.format("dump %.0f to %.0f deg (bucket at %.0f deg at boom %.0f) in %.1f s, curl ram at up to %.0f%%",
                        dumpFrom, cj, -(bj + cj), bj, dumpT, dumpLoad * 100))
                    dumpT = nil
                end
            end
        else
            dumpT = nil
        end
    end
'''


STEP_TEMPLATE = r'''-- Big Dig 988 step script (written by tools/build_bigdig988.py; from the CAT 988 V19 bucket_level.luau,
-- whose grade hold and float it keeps). What it does each tick:
--   grade hold and float on the lift, as the source did;
--   the keys: a held key reads a steady half lever on a mod machine, so a steady +-0.5 is ramped to a
--   full lever over KEY_RAMP_S, as the game's own machines ramp a held key; a stick passes as it reads;
--   the bucket by hand: the tilt lever works the curl ram, rackback at RACKBACK_SHARE of the dump's
--   speed (Cat 988K: dump 2.2 s, rackback 4.5 s);
--   the Z bar: with the tilt lever at rest the tilt cylinder holds its length, as its oil does, and the
--   bucket goes where the linkage puts it: each tick the curl at which the cylinder is that long at the
--   boom's angle is solved and the curl ram driven there. Through a lift the linkage keeps the bucket
--   within about 8 degrees of level, and the drawn cylinder does not stretch.
local liftRam = machine.ram("boom_ram")
local hold = machine.grade("hold")
local curl = machine.ram("curl_ram")
local lo, hi = machine.joint_range("curl_joint")
local function clamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end

local RACKBACK_SHARE = @RACKBACK@
-- the boom comes down faster than it goes up, its own weight helping: Cat 988K raise 8.0 s, lower 3.5 s,
-- so a lowering lever asks the ram at 8.0 / 3.5 of its rate (the user, 2026-12-14: boom down was slow)
local LOWER_GAIN = 8.0 / 3.5
local KEY_RAMP_S = 0.3
local liftKey, tiltKey = { t = 0 }, { t = 0 }
local function keyed(v: number, st, dt: number): number
    if math.abs(math.abs(v) - 0.5) < 0.002 then
        st.t = math.min(st.t + dt, KEY_RAMP_S)
        return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
    end
    st.t = 0
    return v
end

-- The Z bar in the model's frame (z forward, y up), the boom down: the boom's pivot A, the tilt
-- cylinder's frame pin C, the rocker's pivot S on the boom, its cylinder pin E and its link pin J,
-- the bucket's pin B and the link's pin K on the bucket.
local AZ, AY = @A@
local CZ, CY = @C@
local SZ, SY = @S@
local EZ, EY = @E@
local JZ, JY = @J@
local BZ, BY = @B@
local KZ, KY = @K@
local LINK_S = math.sqrt((JZ - SZ) ^ 2 + (JY - SY) ^ 2)
local LINK_M = math.sqrt((KZ - JZ) ^ 2 + (KY - JY) ^ 2)
local REST = math.atan2(JY - SY, JZ - SZ)

local function turn(z: number, y: number, oz: number, oy: number, a: number): (number, number)
    local c, s = math.cos(a), math.sin(a)
    local dz, dy = z - oz, y - oy
    return oz + dz * c - dy * s, oy + dz * s + dy * c
end
-- the rocker's turn on the boom at a curl (the mod's render script's four-bar, the same branch)
local function rockerTurn(curlDeg: number): number
    local kz, ky = turn(KZ, KY, BZ, BY, math.rad(curlDeg))
    local z, y = kz - SZ, ky - SY
    local d = math.sqrt(z * z + y * y)
    if d < 1e-4 then return 0 end
    local m = (LINK_S * LINK_S - LINK_M * LINK_M + d * d) / (2 * d)
    local h = -math.sqrt(math.max(0, LINK_S * LINK_S - m * m))
    local jz, jy = (m * z - h * y) / d, (m * y + h * z) / d
    return math.atan2(jy, jz) - REST
end
local function cylLength(curlDeg: number, boomDeg: number): number
    local ez, ey = turn(EZ, EY, SZ, SY, rockerTurn(curlDeg))
    ez, ey = turn(ez, ey, AZ, AY, math.rad(boomDeg))
    return math.sqrt((ez - CZ) ^ 2 + (ey - CY) ^ 2)
end
-- the curl near `from` at which the cylinder is `len` long at this boom angle (Newton's steps)
local function curlFor(len: number, boomDeg: number, from: number): number
    local c = from
    for _ = 1, 6 do
        local f = cylLength(c, boomDeg) - len
        local d = (cylLength(c + 0.05, boomDeg) - cylLength(c - 0.05, boomDeg)) / 0.1
        if math.abs(d) < 1e-6 then break end
        c = clamp(c - f / d, lo, hi)
        if math.abs(f) < 1e-5 then break end
    end
    return c
end

local held: number? = nil      -- the tilt cylinder's length the Z bar holds
local lastErr = 0
local wasHolding = false
@TIMING_STATE@
function step(dt: number)
    local lift = keyed(machine.lever("lift"), liftKey, dt)
    local tilt = keyed(machine.lever("tilt"), tiltKey, dt)
    local floating = machine.lever("float") > 0
    if floating and lift > 0.08 then
        machine.release("float")
        floating = false
    end
    if math.abs(lift) > 0.08 or math.abs(tilt) > 0.08 or floating then
        hold:let_go()
    end
    local holding = hold:engaged()
    if floating then
        liftRam:float()
    elseif holding then
        local err = hold:error()
        local derivative = wasHolding and (err - lastErr) / math.max(dt, 0.001) or 0
        liftRam:ask(clamp(3.0 * (err + 0.08 * derivative), -1, 1), 1)
        lastErr = err
    else
        liftRam:ask(lift, if lift < 0 then LOWER_GAIN else 1)
    end
    wasHolding = holding
    local boom = machine.joint("boom_joint")
    local bucket = machine.joint("curl_joint")
@TIMING@
    if math.abs(tilt) > 0.08 then
        curl:ask(if tilt > 0 then tilt * RACKBACK_SHARE else tilt, 1)
        held = nil              -- the cylinder's new length is held once the lever is let go
        return
    end
    if held == nil then held = cylLength(bucket, boom) end
    local desired = curlFor(held :: number, boom, bucket)
    local err = desired - bucket
    local rate = math.max(curl:rate(), 0.01)
    curl:ask(if math.abs(err) > 0.12 then clamp(err / (rate * 0.12), -1, 1) else 0, 1)
end
'''

TIMING_STATE_Z = '''-- timing lines in the game log (`mod bigdig988: print: ...`): a full raise, a full dump, and twice a
-- second while lifting, the tilt cylinder's held and actual length
local raiseT, raiseFrom, raiseLoad = nil, 0, 0
local dumpT, dumpFrom = nil, 0
local sampleT = 0
'''
TIMING_Z = '''    do
        local blo, bhi = machine.joint_range("boom_joint")
        if lift > 0.9 then
            if raiseT == nil and boom < 1 then raiseT, raiseFrom, raiseLoad = 0, boom, 0 end
            if raiseT ~= nil then
                raiseT += dt
                raiseLoad = math.max(raiseLoad, machine.joint_load("boom_joint"))
                if boom >= bhi - 1 then
                    print(string.format("raise %.0f to %.0f deg in %.1f s, the lift ram at up to %.0f%% of its relief",
                        raiseFrom, boom, raiseT, raiseLoad * 100))
                    raiseT = nil
                end
            end
        else
            raiseT = nil
        end
        if tilt < -0.9 then
            if dumpT == nil and bucket > hi - 3 then dumpT, dumpFrom = 0, bucket end
            if dumpT ~= nil then
                dumpT += dt
                if bucket <= lo + 1 then
                    print(string.format("dump %.0f to %.0f deg (bucket %.0f deg down at boom %.0f) in %.1f s",
                        dumpFrom, bucket, -(boom + bucket), boom, dumpT))
                    dumpT = nil
                end
            end
        else
            dumpT = nil
        end
        if math.abs(lift) > 0.05 and math.abs(tilt) <= 0.08 then
            sampleT += dt
            if sampleT >= 0.5 then
                print(string.format("lift %.2f: boom %.1f deg, bucket attitude %.1f deg, tilt cylinder %.3f m held %s",
                    lift, boom, boom + bucket, cylLength(bucket, boom), if held then string.format("%.3f", held) else "-"))
                sampleT = 0
            end
        end
    end'''


def step_script(src, bucket):
    """the item's step script: the Z bar with its own pins (the source's render script's four-bar)"""
    import split_lift_cylinders as slc
    render = open(os.path.join(SRC, src + "_render.luau"), encoding="utf-8").read()
    def pair(name):
        m = re.search(r"local %sZ,%sY=([-\d.]+),([-\d.]+)" % (name, name), render)
        return float(m.group(1)), float(m.group(2))
    S, K, Bp = pair("S"), pair("K"), pair("B")
    # the rocker's pins from the model (tilt_cyl_end and tilt_link_cyl_base on tilt_rocker)
    E = (S[0] + 0.13, S[1] + 1.10)
    J = (S[0] - 0.27, S[1] - 1.09)
    c = slc.TILT_FRAME_PIN[bucket]
    fmt = lambda p: "%.4f, %.4f" % p
    s = STEP_TEMPLATE
    for k, v in (("@RACKBACK@", "%.3f" % RACKBACK_SHARE), ("@A@", fmt((0.86, 1.68))), ("@C@", fmt((c[2], c[1]))),
                 ("@S@", fmt(S)), ("@E@", fmt(E)), ("@J@", fmt(J)), ("@B@", fmt(Bp)), ("@K@", fmt(K)),
                 ("@TIMING_STATE@", TIMING_STATE_Z if TIMING_LOG else ""), ("@TIMING@", TIMING_Z if TIMING_LOG else "")):
        assert k in s
        s = s.replace(k, v)
    return s


def blocks(text):
    out, cur = [], [None, []]
    for line in text.splitlines():
        if re.match(r"^\[", line):
            out.append(cur)
            cur = [line.strip(), []]
        else:
            cur[1].append(line)
    out.append(cur)
    return out


def key(lines, k):
    for l in lines:
        m = re.match(r'^%s\s*=\s*"?([^"]*)"?\s*$' % re.escape(k), l)
        if m:
            return m.group(1)
    return None


def set_key(lines, k, v):
    hit = [False]

    def one(l):
        if re.match(r"^%s\s*=" % re.escape(k), l):
            hit[0] = True
            return "%s = %s" % (k, v)
        return l
    out = [one(l) for l in lines]
    assert hit[0], "no %s to set" % k
    return out


def com_z(body):
    """a body's centre of mass along z: stated, else the volume-weighted middle of its boxes"""
    if "center_of_mass" in body:
        return body["center_of_mass"][2]
    vol = lambda s: s["box"][0] * s["box"][1] * s["box"][2]
    shapes = body["shape"]
    return sum(s["at"][2] * vol(s) for s in shapes) / sum(vol(s) for s in shapes)


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def plan(d, op_kg, front_kg, rear_kg):
    """new body masses and the rear frame's centre-of-mass z for the spec's weight and axle split"""
    axles = {a["body"]: a for a in d["axle"]}
    zf, zr = axles["front"]["z"], axles["rear"]["z"]
    wheel_kg = d["wheels"]["mass"]
    wheels = 2 * len(d["axle"]) * wheel_kg
    bodies = {b["name"]: b for b in d["body"]}
    k = (op_kg - wheels) / sum(b["mass"] for b in bodies.values())
    mass = {n: b["mass"] * k for n, b in bodies.items()}
    on_front = lambda m, z: m * (z - zr) / (zf - zr)
    others = sum(on_front(mass[n], com_z(b)) for n, b in bodies.items() if n != "rear") + 2 * wheel_kg
    need = front_kg - others
    rear_z = zr + need * (zf - zr) / mass["rear"]
    check = others + on_front(mass["rear"], rear_z)
    return mass, rear_z, check, op_kg - check


def drop_key(lines, k):
    """take a key out of a block, so the game uses its default"""
    out = [l for l in lines if not re.match(r"^%s\s*=" % re.escape(k), l)]
    assert len(out) == len(lines) - 1, "no single %s to drop" % k
    return out


def add_key(lines, k, v):
    """a new key at the end of a block, before its trailing blank lines"""
    assert not any(re.match(r"^%s\s*=" % re.escape(k), l) for l in lines), "%s already set" % k
    n = len(lines)
    while n and not lines[n - 1].strip():
        n -= 1
    return lines[:n] + ["%s = %s" % (k, v)] + lines[n:]


def machine_toml(src, ID, rig, shop_name, op_kg, front_kg, rear_kg, breakout_n, dump_deg):
    text = open(os.path.join(SRC, src + ".toml"), encoding="utf-8").read()
    d = tomllib.loads(text)
    boom_max = next(j for j in d["joint"] if j["name"] == "boom_joint")["max_deg"]
    curl = next(j for j in d["joint"] if j["name"] == "curl_joint")
    # the bucket's floor is level at rest, and the boom carries it back as it rises, so the bucket
    # reaches the spec's dump angle at full lift at curl = -(boom_max + dump)
    curl_min = -(boom_max + dump_deg)
    curl_rate = (curl["max_deg"] - curl_min) / DUMP_S
    # the lift cylinders' moment arm about the boom pivot at rest (y-z plane)
    import split_lift_cylinders as slc
    piv = next(j for j in d["joint"] if j["name"] == "boom_joint")["at"]
    bp, ep = slc.BASE[1], slc.END[1]
    dy, dz = ep[1] - bp[1], ep[2] - bp[2]
    n = (dy * dy + dz * dz) ** 0.5
    ry, rz = ep[1] - piv[1], ep[2] - piv[2]
    lift_arm = abs(ry * dz / n - rz * dy / n)
    mass, rear_z, f_chk, r_chk = plan(d, op_kg, front_kg, rear_kg)
    joints = {j["name"]: j for j in d["joint"]}
    bucket = next(b for b in d["body"] if "cut" in b)
    tip = dist(joints["curl_joint"]["at"], bucket["cut"]["face"]["at"])
    top_ratio = next(w for w in d["wheel_drive"])["gear_ratios"][-1]
    fwd = [top_ratio * FORWARD_KMH[-1] / v for v in FORWARD_KMH]
    rev = [-top_ratio * FORWARD_KMH[-1] / v for v in REVERSE_KMH]

    kept = [[h, l] for h, l in blocks(text)]
    for b in kept:
        head, lines = b
        name = key(lines, "name")
        if head is None:
            b[1] = set_key(lines, "name", '"%s"' % shop_name)
        elif head == "[model]":
            lines = set_key(lines, "file", '"%s.mesh"' % ID)
            b[1] = set_key(lines, "rig", '"%s_rig.toml"' % ID)
        elif head == "[scripts]":
            # each item its own step script: its Z bar's figures are its own
            b[1] = set_key(lines, "step", '"%s_step.luau"' % ID)
        elif head == "[[body]]":
            lines = set_key(lines, "mass", "%.0f" % mass[name])
            if name == "rear":
                com = d["body"][0]["center_of_mass"]
                lines = set_key(lines, "center_of_mass", "[%.3f, %.3f, %.3f]" % (com[0], com[1], rear_z))
            b[1] = lines
        elif head == "[[ram]]" and name == "curl_ram":
            lines = set_key(lines, "force", "%d" % breakout_n)
            lines = set_key(lines, "lever", "%.4f" % tip)
            lines = set_key(lines, "rate_deg", "%.1f" % curl_rate)
            # the source's inertia (6000) is far under what the bucket and its load put on the pin;
            # left out, the game works it out from what the joint carries (game guide, [[ram]])
            lines = drop_key(lines, "inertia")
            b[1] = add_key(lines, "revs", RAM_REVS)
        elif head == "[[ram]]" and name == "boom_ram":
            # likewise 15000 against ~60000 kg m2 of arm and bucket, more loaded: the ram's drive,
            # damped on too little, fell behind its rate, so the lift ran slower than 8 s
            lines = drop_key(lines, "inertia")
            lines = set_key(lines, "force", "%d" % LIFT_CYL_FORCE)
            lines = set_key(lines, "lever", "%.4f" % lift_arm)
            b[1] = add_key(lines, "revs", RAM_REVS)
        elif head == "[[joint]]" and name == "curl_joint":
            b[1] = set_key(lines, "min_deg", "%d" % curl_min)
        elif head == "[[steer]]":
            b[1] = set_key(lines, "rate_deg", "%.2f" % STEER_DEG_S)
        elif head == "[[engine]]":
            b[1] = set_key(lines, "rated_rpm", "%d" % RATED_RPM)
        elif head == "[[wheel_drive]]":
            lines = set_key(lines, "gear_ratios", "[%s]" % ", ".join("%.3f" % r for r in fwd))
            b[1] = set_key(lines, "reverse_ratios", "[%s]" % ", ".join("%.3f" % r for r in rev))
    out = []
    for head, lines in kept:
        if head:
            out.append(head)
        out.extend(lines)
    assert not any(c.get("kind") == "select" for c in d["control"]), "the source has a select already"
    text = "\n".join(out).rstrip() + "\n" + RANGE_CONTROL
    tomllib.loads(text)                     # still valid TOML
    print("  %s: dump limit %d deg (%d at full lift), curl %.1f deg/s (dump %.1f s, rackback %.1f s), "
          "lift %d kN at %.3f m = %.2f MN m" % (ID, curl_min, dump_deg, curl_rate, DUMP_S, DUMP_S / RACKBACK_SHARE,
                                                 LIFT_CYL_FORCE / 1000, lift_arm, LIFT_CYL_FORCE * lift_arm / 1e6))
    print("  %s: %.0f kg, axles %.0f front / %.0f rear (spec %d / %d), rear frame CoM z %.2f, "
          "breakout %d kN at %.2f m" % (ID, sum(mass.values()) + 2 * len(d["axle"]) * d["wheels"]["mass"],
                                        f_chk, r_chk, front_kg, rear_kg, rear_z, breakout_n / 1000, tip))
    return text


def run(args, isolated=True):
    r = subprocess.run([sys.executable] + (["-I"] if isolated else []) + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit("failed: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return (r.stdout + r.stderr).strip()


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    manifest = ('format = 2\nid = "%s"\nname = "Big Dig 988"\n'
                'author = "CAT 988 V19 personal conversion (model); Big Dig 988 setup"\nversion = 10\n' % MOD_ID)
    files = set()
    for src, rig, ID, shop_name, op_kg, f_kg, r_kg, bo, dump in VARIANTS:
        text = machine_toml(src, ID, rig, shop_name, op_kg, f_kg, r_kg, bo, dump)
        open(os.path.join(OUT, ID + ".toml"), "w", encoding="utf-8", newline="\n").write(text)
        import split_lift_cylinders as slc
        rig_text = open(os.path.join(SRC, rig), encoding="utf-8").read().rstrip() + "\n" + slc.RIG_ROWS
        open(os.path.join(OUT, ID + "_rig.toml"), "w", encoding="utf-8", newline="\n").write(rig_text)
        files.update(f for f in re.findall(r'"([^"]+\.(?:wav|luau))"', text) if not f.endswith("_step.luau"))
        mesh = os.path.join(OUT, ID + ".mesh")
        print("  " + run([os.path.join(HERE, "repaint.py"), os.path.join(SRC, src + ".mesh"), mesh, "988"], isolated=False))
        bucket = "big" if ID.endswith("_big") else "rock"      # (every id starts "bigdig")
        print("  " + run([os.path.join(HERE, "split_lift_cylinders.py"), mesh, mesh, bucket], isolated=False))
        open(os.path.join(OUT, ID + "_step.luau"), "w", encoding="utf-8", newline="\n").write(
            step_script(src, bucket))
        print("  " + run([os.path.join(HERE, "render_shop.py"), mesh, os.path.join(OUT, ID + ".jpg"),
                          "--rig", os.path.join(OUT, ID + "_rig.toml"), "--machine", os.path.join(OUT, ID + ".toml"),
                          "--pose", "boom=-12"], isolated=False))
        manifest += '\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ID, ID)
    for f in sorted(files):
        shutil.copyfile(os.path.join(SRC, f), os.path.join(OUT, f))
    open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8", newline="\n").write(manifest)
    print("built %s: %d items, %d scripts and sounds" % (OUT, len(VARIANTS), len(files)))


if __name__ == "__main__":
    main()
