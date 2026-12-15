"""Build the Big Dig 395 format-2 package from the CAT 395 conversion: one shop item per
boom/stick pairing (GP and Mass, see VARIANTS), each with its bucket fixed on.

Changes from the source machine:
  - the five chained slew hinges (the game caps a hinge at +-175 deg) now turn together, each at a
    fifth of the speed, instead of handing over one by one: no jolt at a hand-over
  - slew speed like the stock excavator (slew_rate 0.67625 rad/s = 38.75 deg/s at the house)
  - new step script: S-curve swing (gentle start, ~1.8 s to 90 % speed, ~2.1 s soft stop),
    rings kept level, soft stop at +-875 deg,
    plus the original bucket four-bar linkage

Run:  python -I tools\\build_bigdig395.py
"""
import math
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(os.environ["APPDATA"], "Dirt Town", "34204154", "publish", "mod-cat395")
GAME = r"C:\Program Files (x86)\Steam\steamapps\common\Dirt Town"
OUT = os.path.join(ROOT, "mods", "bigdig395")
MOD_ID = "bigdig395"

# One shop item per boom/stick pairing from the Cat 395 spec sheet, each with its bucket fixed on.
#   (source CAT 395 item, our item id, shop name, arm for repaint.py, bucket kg,
#    ISO bucket digging force N, ISO stick digging force N), all from the Cat 395 spec sheet
VARIANTS = [
    # GP 8.4 m boom + GP3.7 stick (HB2 linkage), 1.6 m GP bucket (SD HB2 1750, 4130 kg)
    ("cat395_gp_gfive", "bigdig395", "Big Dig 395 GP", "gp", 4130, 383000, 342000),   # keeps the first id
    # Mass 7.25 m boom + M2.92 stick (the model's stick is 2.89 m, JC linkage), 2.36 m bucket (SD JC 2300, 6734 kg)
    ("cat395_mass_mfour", "bigdig395_mass", "Big Dig 395 Mass", "mass", 6734, 497000, 394000),
]
# The bucket's lifting hook, a [[recovery]] point a tow chain hooks on (game guide, "Recovery points";
# `name = "hook"` as the game's own buckets, `drawn = false` since the model draws the lug). Measured
# off each model at rest:
#   GP: the lug plate on top of the bucket's back, its eye centred at (0, 4.00, 13.52), the hook
#       passing through it across the machine
#   Mass: the slot plate between the coupler ears on the back, centred at (0, 3.508, 11.541), facing
#       up and back (0, 0.699, -0.715)
RECOVERY = {
    "bigdig395": '''
[[recovery]]
body = "bucket"
side = "rear"
at = [0.0, 4.00, 13.52]
through = [1.0, 0.0, 0.0]
face = [0.0, 1.0, 0.0]
drawn = false
name = "hook"
''',
    "bigdig395_mass": '''
[[recovery]]
body = "bucket"
side = "rear"
at = [0.0, 3.508, 11.541]
face = [0.0, 0.699, -0.715]
drawn = false
name = "hook"
''',
}
# Ram force in this format is a force at `lever` metres from the joint (the source rates the boom at
# its full reach to the bucket tip), so the ISO digging forces go on at the tip radius measured on
# the model: bucket = bucket pin to the cutting edge, stick = stick pin to the cutting edge.

# The house (upper structure) touches the ground: the game takes ground contact per body, so every
# house box gets ground = true. The source's counterweight box stopped 0.33 m short of the model's
# tail and 6 cm above its underside; this one is fitted to the house mesh (x +-1.76, y 1.64..3.80,
# z -4.75..-3.58).
OLD_COUNTERWEIGHT = "{ box = [1.74, 1.05, 0.42], at = [0.0, 2.754, -4.0], ground = false }"
NEW_COUNTERWEIGHT = "{ box = [1.76, 1.08, 0.585], at = [0.0, 2.72, -4.165], ground = false }"

SLEW_DEG_S = 0.67625 * 180 / 3.141592653589793   # the stock excavator's slew_rate
# v8 (the user: "the swing seems fast"): the swing is scaled like the arm, so the bucket tip moves
# at the stock excavator's speed. The house turns at the stock rate times the stock boom + stick
# (5.9985 + 2.976 m) over this arm's boom + stick (pin to pin, from the machine file): GP about
# 28.5 deg/s, Mass about 33.6. SWING_SPEED scales it.
SWING_SPEED = 1.0
STOCK_ARM_M = 5.9985 + 2.976


def swing_deg_s(text):
    import tomllib
    J = {j["name"]: j["at"] for j in tomllib.loads(text)["joint"]}
    arm = math.dist(J["boom_joint"], J["stick_joint"]) + math.dist(J["stick_joint"], J["bucket_joint"])
    return SWING_SPEED * SLEW_DEG_S * STOCK_ARM_M / arm

# Arm speeds (v7, the user: "the controls seem too fast", on a gamepad). The source used about the
# stock excavator's joint rates, but the 395's arm is far longer, so its bucket tip moved 1.5-1.7x
# faster than stock. Each joint's rate is now set so the tip moves at the stock excavator's tip
# speed (stock rate x stock radius: boom 0.269 rad/s at ~9.5 m, stick 0.448 at ~4.2 m, bucket
# 1.005 at ~1.4 m), divided by this machine's pin-to-cutting-edge radius. ARM_SPEED scales all three.
ARM_SPEED = 1.0
STOCK_TIP_M_S = {"boom_ram": 0.269 * 9.5, "stick_ram": 0.448 * 4.2, "bucket_ram": 1.005 * 1.4}
ARM_JOINT = {"boom_ram": "boom_joint", "stick_ram": "stick_joint", "bucket_ram": "bucket_joint"}
# Tracks (v7, the user: "track speed seems too slow"): the stock excavator's top speed, so with its
# ranges (0.5, 0.75) a full lever runs 6.6 / 9.9 km/h, as stock. The source had 2.4 m/s.
TOP_SPEED = 3.675
# The game caps every hinge at -175..175 deg, so the swing stays five chained hinges
# (frame -> slew_ring -> ... -> house), +-875 deg in all. They are driven together.
SLEW_NAMES = ["slew", "slew3", "slew4", "slew5", "slew2"]
SLEW_JOINTS = {n + "_joint" for n in SLEW_NAMES}
SLEW_RAMS = {n + "_ram" for n in SLEW_NAMES}


def blocks(text):
    """split a TOML file into (header, lines) blocks; the first block has header None"""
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
    return [("%s = %s" % (k, v)) if re.match(r"^%s\s*=" % re.escape(k), l) else l for l in lines]


def tip_radii(text):
    """(bucket pin -> cutting edge, stick pin -> cutting edge) in metres, from the machine file"""
    import tomllib
    d = tomllib.loads(text)
    J = {j["name"]: j["at"] for j in d["joint"]}
    edge = next(b for b in d["body"] if b["name"] == "bucket")["cut"]["face"]["at"]
    dist = lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
    return dist(J["bucket_joint"], edge), dist(J["stick_joint"], edge)


def arm_radii(text):
    """each arm ram's joint pin -> the bucket's cutting edge, in metres, from the machine file"""
    import tomllib
    d = tomllib.loads(text)
    J = {j["name"]: j["at"] for j in d["joint"]}
    edge = next(b for b in d["body"] if b["name"] == "bucket")["cut"]["face"]["at"]
    return {ram: math.dist(J[j], edge) for ram, j in ARM_JOINT.items()}


def machine_toml(src_id, ID, shop_name, bucket_kg, bucket_n, stick_n):
    text = open(os.path.join(SRC, src_id + ".toml"), encoding="utf-8").read()
    r_bucket, r_stick = tip_radii(text)
    radius = arm_radii(text)
    slew = swing_deg_s(text)
    arm_rate = lambda ram: math.degrees(ARM_SPEED * STOCK_TIP_M_S[ram] / radius[ram])
    kept = [[h, l] for h, l in blocks(text)]

    for b in kept:
        head, lines = b
        name = key(lines, "name")
        if head is None:
            b[1] = set_key(lines, "name", '"%s"' % shop_name)
        elif head == "[scripts]":
            b[1] = set_key(lines, "step", '"%s_step.luau"' % ID)
        elif head == "[model]":
            lines = set_key(lines, "file", '"%s.mesh"' % ID)
            lines = set_key(lines, "rig", '"%s_rig.toml"' % ID)
            b[1] = set_key(lines, "walk", '"%s.walk.toml"' % ID)
        elif head == "[[body]]" and name == "bucket":
            b[1] = set_key(lines, "mass", "%.1f" % bucket_kg)
        elif head == "[[body]]" and name == "house":
            out = []
            for l in lines:
                if l.startswith("shape = "):
                    assert OLD_COUNTERWEIGHT in l, "%s: counterweight box not found" % src_id
                    l = l.replace(OLD_COUNTERWEIGHT, NEW_COUNTERWEIGHT).replace("ground = false", "ground = true")
                    assert "ground = false" not in l
                out.append(l)
            b[1] = out
        elif head == "[[ram]]" and name == "bucket_ram":
            lines = set_key(lines, "force", "%d" % bucket_n)
            lines = set_key(lines, "rate_deg", "%.3f" % arm_rate("bucket_ram"))
            b[1] = set_key(lines, "lever", "%.4f" % r_bucket)
        elif head == "[[ram]]" and name == "stick_ram":
            lines = set_key(lines, "force", "%d" % stick_n)
            lines = set_key(lines, "rate_deg", "%.3f" % arm_rate("stick_ram"))
            b[1] = set_key(lines, "lever", "%.4f" % r_stick)
        elif head == "[[ram]]" and name == "boom_ram":
            b[1] = set_key(lines, "rate_deg", "%.3f" % arm_rate("boom_ram"))
        elif head == "[[hydrostatic_drive]]":
            assert key(lines, "top_speed") is not None
            b[1] = set_key(lines, "top_speed", "%.3f" % TOP_SPEED)
        elif head == "[[joint]]" and name in SLEW_JOINTS:
            assert key(lines, "min_deg") == "-175" and key(lines, "max_deg") == "175", name
        elif head == "[[ram]]" and name in SLEW_RAMS:
            # every ring turns together, so each one does a fifth of the house's speed
            b[1] = set_key(lines, "rate_deg", "%.3f" % (slew / len(SLEW_RAMS)))

    out = []
    for head, lines in kept:
        if head:
            out.append(head)
        out.extend(lines)
    text = "\n".join(out).rstrip() + "\n"
    return text


STEP = r'''-- Big Dig 395 step script.
-- Swing: the game caps a hinge at +-175 deg, so the house turns on five chained hinges.
-- All five turn together (each at a fifth of the speed), kept level, so the house swings
-- smoothly at the stock excavator's speed, eased in and out, with a soft stop at +-875 deg.
-- Bucket: the CAT 395 four-bar linkage (rocker follows the bucket).

-- S-curve swing: speed follows the lever through a limited acceleration, and the acceleration
-- itself builds and fades gradually (limited jerk), so the start and the stop are both soft.
-- Speeds are fractions of full swing speed (set per arm in the build, about 28-34 deg/s at the house).
-- Simulated at 60 Hz: 90 % of full speed after about 1.8 s, full speed to a standstill in
-- about 2.1 s (most of it a gentle creep), the last step into the hold under 0.01 of full accel.
local ACCEL_UP = 0.45    -- most speed gained per s while speeding up
local ACCEL_DOWN = 1.0   -- most speed shed per s while slowing down
local JERK = 1.2         -- how fast the acceleration itself may change, per s
-- An operator's feedback (2026-12-14): "a bit too fast and a bit twitchy". The top swing is 80 % of the
-- stock-matched rate, and the lever is read through a small dead band and a progressive curve, so small
-- stick movements give a fine, slow swing and only a full stick the top speed.
local SWING_MAX = 0.8
local SWING_DEADBAND = 0.04
local SWING_CURVE = 1.8
local FOLLOW = 3.0       -- how hard speed is pulled toward the lever
local LIMIT = 175.0      -- each hinge's stop
local SOFT = 12.0        -- slow down over the last 12 deg of a hinge
local LEVEL_GAIN = 0.08  -- ask per degree a ring is off the others' mean
local NAMES = { "slew", "slew3", "slew4", "slew5", "slew2" }
local swing = 0.0       -- swing speed, -1..1
local accel = 0.0       -- its rate of change, per s
local rings: any = nil

local function tourelle(dt: number)
    if rings == nil then
        rings = {}
        for _, n in NAMES do
            local ok, r = pcall(machine.ram, n .. "_ram")
            if not ok then print("Big Dig 395: no " .. n .. "_ram: " .. tostring(r)) rings = false return end
            table.insert(rings, { ram = r, joint = n .. "_joint" })
        end
    end
    if not rings then return end

    local raw = math.clamp(machine.lever("slew"), -1, 1)
    local mag = math.max(0, (math.abs(raw) - SWING_DEADBAND) / (1 - SWING_DEADBAND))
    local want = math.sign(raw) * mag ^ SWING_CURVE * SWING_MAX
    local slowing = math.abs(want) < math.abs(swing) or want * swing < 0
    local amax = if slowing then ACCEL_DOWN else ACCEL_UP
    local wanted_accel = math.clamp((want - swing) * FOLLOW, -amax, amax)
    accel += math.clamp(wanted_accel - accel, -JERK * dt, JERK * dt)
    local before = swing
    swing += accel * dt
    -- never shoot past the lever's speed (no overshoot, no rebound at the stop)
    if (before - want) * (swing - want) < 0 then swing = want accel = 0 end
    if want == 0 and math.abs(swing) < 0.003 and math.abs(accel) < 0.05 then swing = 0 accel = 0 end

    local angles, sum, hi, lo = {}, 0.0, -1e9, 1e9
    for i, c in rings do
        local a = machine.joint(c.joint)
        angles[i] = a
        sum += a
        hi = math.max(hi, a)
        lo = math.min(lo, a)
    end
    local mean = sum / #rings

    -- soft stop: ease off as the furthest hinge nears its stop in the way we turn
    local room = if swing > 0 then LIMIT - hi else LIMIT + lo
    local s = swing * math.clamp((room - 1) / SOFT, 0, 1)

    for i, c in rings do
        -- levelling fades out with speed, so at rest every ring holds where it is with no twitch
        local level = math.clamp((mean - angles[i]) * LEVEL_GAIN, -0.25, 0.25)
        level *= math.min(1, math.abs(s) * 10)
        c.ram:ask(math.clamp(s + level, -1, 1))
    end
end

-- CAT 395 four-bar linkage, angles in stick-local Z/Y plane (this arm's pins).
@LINKAGE@
local L = math.sqrt((JZ-SZ)^2+(JY-SY)^2)
local M = math.sqrt((KZ-JZ)^2+(KY-JY)^2)
local rest = math.atan2(JY-SY,JZ-SZ)
local ram = nil

-- Arm levers eased like the stock excavator's (its rise_s 0.15): each ram's ask follows its lever
-- with a 0.15 s lag, so a stick flick doesn't snap the arm.
local EASE_S = 0.15
local arm: any = nil

-- Grade assist (the item's [[grade_hold]] "hold", the game's Hold grade): while the hold is on, the boom
-- keeps the bucket's teeth on the held surface plus its offset, the operator working the stick and the
-- bucket, as Cat's Grade Assist does. A boom lever past GRADE_RELEASE takes the boom back and lets go.
local GRADE_GAIN = 1.5      -- boom ask per metre the teeth stand off grade
local GRADE_D = 0.12        -- damping: seconds of the error's rate added to it
local GRADE_RELEASE = 0.15
local STICK_OUT = 25        -- deg: the stick's furthest out (the joint's 0 is straight on along the boom)
local hold: any = nil
local lastErr: number? = nil

local function arm_step(dt: number)
    if arm == nil then
        arm = {}
        for _, p in { { "boom_ram", "lift" }, { "stick_ram", "reach" }, { "bucket_ram", "tilt" } } do
            local ok, r = pcall(machine.ram, p[1])
            if not ok then print("Big Dig 395: no " .. p[1] .. ": " .. tostring(r)) arm = false return end
            table.insert(arm, { ram = r, lever = p[2], v = 0.0 })
        end
        local ok, h = pcall(machine.grade, "hold")
        hold = if ok then h else false
    end
    if not arm then return end
    if hold and math.abs(machine.lever("lift")) > GRADE_RELEASE then hold:let_go() end
    local grading = hold and hold:engaged()
    if not grading then lastErr = nil end
    local k = math.min(1, dt / EASE_S)
    for i, c in arm do
        local want = math.clamp(machine.lever(c.lever), -1, 1)
        if i == 1 and grading then
            local err = hold:error()
            local rate = if lastErr then (err - lastErr) / math.max(dt, 0.001) else 0
            lastErr = err
            c.v = math.clamp(GRADE_GAIN * (err + GRADE_D * rate), -1, 1)
            c.ram:ask(c.v, 1)
        else
            c.v += (want - c.v) * k
            if want == 0 and math.abs(c.v) < 0.01 then c.v = 0 end
            if i == 2 then
                -- the stick's out-stop: its heel runs through the boom's tip under ~20 deg, and the game
                -- (build of 2026-12-13) refuses a min_deg over 0, so the script stops it, easing in over 6 deg
                local room = (machine.joint("stick_joint") - STICK_OUT) / 6
                c.v = math.max(c.v, -math.clamp(room, 0, 1))
            end
            c.ram:ask(c.v)
        end
    end
end

function step(dt)
    tourelle(dt)
    arm_step(dt)
    if ram == nil then ram = machine.ram("rocker_ram") end
    local a = -math.rad(machine.joint("bucket_joint"))
    local c,s = math.cos(a),math.sin(a)
    local dz,dy = KZ-BZ,KY-BY
    local z,y = BZ+dz*c-dy*s-SZ,BY+dz*s+dy*c-SY
    local d = math.sqrt(z*z+y*y)
    if d < 0.0001 then ram:ask(0) return end
    local m = (L*L-M*M+d*d)/(2*d)
    local h = math.sqrt(math.max(0,L*L-m*m))
    local jz,jy = (m*z-h*y)/d,(m*y+h*z)/d
    local target = -math.deg(math.atan2(jy,jz)-rest)
    target = (target+180)%360-180
    local e = target-machine.joint("rocker_joint")
    ram:ask(math.clamp(e/8,-1,1))
end
'''

MOD_TOML = '''format = 2
id = "%s"
name = "Big Dig 395"
author = "Model by Roughneck Modding Crew, with permission; Big Dig rig"
version = 8
''' % MOD_ID


def linkage_of(src_id):
    """the four-bar pin constants from the source machine's own step script (they differ per arm)"""
    step = open(os.path.join(SRC, src_id + "_step.luau"), encoding="utf-8").read()
    lines = re.findall(r"^local (?:SZ|JZ|BZ|KZ),.*$", step, re.M)
    assert len(lines) == 4, "%s: linkage constants not found" % src_id
    return "\n".join(lines)


def run(args, isolated=True):
    r = subprocess.run([sys.executable] + (["-I"] if isolated else []) + args, capture_output=True, text=True)
    if r.returncode:
        sys.exit("failed: %s\n%s%s" % (" ".join(args), r.stdout, r.stderr))
    return (r.stdout + r.stderr).strip()


def build_item(src_id, ID, shop_name, arm, bucket_kg, bucket_n, stick_n, wavs):
    text = machine_toml(src_id, ID, shop_name, bucket_kg, bucket_n, stick_n)
    assert "[[recovery]]" not in text, "the source has recovery points already"
    text = text.rstrip() + "\n" + RECOVERY[ID]
    open(os.path.join(OUT, ID + ".toml"), "w", encoding="utf-8", newline="\n").write(text)
    open(os.path.join(OUT, ID + "_step.luau"), "w", encoding="utf-8", newline="\n").write(
        STEP.replace("@LINKAGE@", linkage_of(src_id)))
    shutil.copyfile(os.path.join(SRC, src_id + ".walk.toml"), os.path.join(OUT, ID + ".walk.toml"))
    shutil.copyfile(os.path.join(SRC, src_id + "_rig.toml"), os.path.join(OUT, ID + "_rig.toml"))
    wavs.update(re.findall(r'"([^"]+\.wav)"', text))

    # pumpkin orange, CAT badges out, Claude emblems in; then the walk file must match the new mesh
    mesh = os.path.join(OUT, ID + ".mesh")
    print("  " + run([os.path.join(HERE, "repaint.py"), os.path.join(SRC, src_id + ".mesh"), mesh, arm], isolated=False))
    print("  " + run([os.path.join(ROOT, "reference", "DirtTownModLoader", "tools", "dt_walk.py"),
                      "rehash", mesh, os.path.join(OUT, ID + ".walk.toml")]))
    r_bucket, r_stick = tip_radii(text)
    print("  digging: bucket %.0f kN at %.2f m, stick %.0f kN at %.2f m" % (bucket_n / 1000, r_bucket, stick_n / 1000, r_stick))

    # shop picture (needs numpy + Pillow, so not run isolated)
    r = subprocess.run([sys.executable, os.path.join(HERE, "render_shop.py"),
                        os.path.join(OUT, ID + ".mesh"), os.path.join(OUT, ID + ".jpg"),
                        "--rig", os.path.join(OUT, ID + "_rig.toml"), "--pose", "boom=-25,stick=80"],
                       capture_output=True, text=True)
    print("  " + (r.stdout.strip() or r.stderr.strip()))
    print("  %s: %s, from %s" % (ID, shop_name, src_id))


def steps_only(from_dir):
    """Write only the items' step scripts into OUT, from STEP with the linkage constants of the step
    scripts in `from_dir` (an installed or built package). For when the source (publish\\mod-cat395,
    gone since 2026-12-14) is missing: the item files in OUT are then kept as they are."""
    for src_id, ID, *_ in VARIANTS:
        step = open(os.path.join(from_dir, ID + "_step.luau"), encoding="utf-8").read()
        lines = re.findall(r"^local (?:SZ|JZ|BZ|KZ),.*$", step, re.M)
        assert len(lines) == 4, "%s: linkage constants not found" % ID
        open(os.path.join(OUT, ID + "_step.luau"), "w", encoding="utf-8", newline="\n").write(
            STEP.replace("@LINKAGE@", "\n".join(lines)))
        print("wrote %s_step.luau (linkage from %s)" % (ID, from_dir))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--steps-only":
        steps_only(sys.argv[2])
        return
    # check the source before OUT is cleared (2026-12-14: it had gone, and a run emptied OUT)
    for src_id, *_ in VARIANTS:
        if not os.path.isfile(os.path.join(SRC, src_id + ".toml")):
            sys.exit("the source %s is missing (%s): nothing changed; to update only the step scripts:\n"
                     "  python tools\\build_bigdig395.py --steps-only <a bigdig395 package folder>"
                     % (src_id, SRC))
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)

    manifest = MOD_TOML
    wavs = set()
    for src_id, ID, shop_name, arm, bucket_kg, bucket_n, stick_n in VARIANTS:
        build_item(src_id, ID, shop_name, arm, bucket_kg, bucket_n, stick_n, wavs)
        manifest += '\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ID, ID)
    open(os.path.join(OUT, "mod.toml"), "w", encoding="utf-8", newline="\n").write(manifest)

    # sounds: every .wav the machine files name; from the game's data when it has it, else from the source mod
    tmp = os.path.join(ROOT, "game_files")
    dtf = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools", "dt_files.py")
    for w in sorted(wavs):
        src = os.path.join(tmp, "sounds", w)
        if not os.path.isfile(src):
            subprocess.run([sys.executable, "-I", dtf, "get", "sounds/" + w, "--game", GAME, "--out", tmp],
                           capture_output=True)
        if not os.path.isfile(src):
            src = os.path.join(SRC, w)
        shutil.copyfile(src, os.path.join(OUT, w))

    print("built %s: %d items, %d sounds" % (OUT, len(VARIANTS), len(wavs)))


if __name__ == "__main__":
    main()
