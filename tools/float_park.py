"""Boom float and a travel parking brake for an excavator mod (2026-12-20 build).

Float, as the game's own Float (the crawler_dozer example's): a `float` toggle (N, pad B) that is the
seat's Float, so the seat card's FLOAT line shows it. While it is on, the step script puts the boom ram's
valve in its float position every tick (`Ram:float`): with a tiny `float_relief` the cylinders hold no
pressure either way, so the boom, stick and bucket rest on their own weight and the ground lifts them
freely. A raise of the boom lever switches it off, as the game's seat does; it also lets a grade hold go.

Parking brake: a real excavator's travel motors have a spring-applied brake that comes on whenever there
is no drive pressure. A `[[value]] park` feeds the hydrostatic drive's `brake`; the step script sets it to
1 once both travel levers have rested a moment (and while the engine is off), and to 0 the tick either
moves, so the tracks no longer roll while digging.

Rewrites a finished mod folder in place. Usage:
  python tools/float_park.py <mod folder> <boom ram> <grade hold name or -> <new version>
"""
import re
import sys
from pathlib import Path

FLOAT_RELIEF = 20000   # N m: a few percent of the arm's weight moment, so it just settles rather than drops

CONTROL = """
# ---- Boom float and the travel parking brake (float_park.py) ----
[[control]]
name = "float"
label = "Boom float"
kind = "toggle"
key = "N"
pad = "LS click"
stick = "right button 4"

# 1 while the travel brake is on: set by the step script, read by the drive's brake
[[value]]
name = "park"
"""

LUAU = """
-- ======================================================================
-- Boom float and the travel parking brake (float_park.py, 2026-12-20 build), wrapped round the step above.
-- Float: the seat's Float toggle (N, pad B), latched until pressed again. While it is on, boom down lowers
-- the boom, stick and bucket on their own weight with no down pressure (the ram's float position), metered
-- to the lever's speed in the air; boom up and a released lever work as usual.
-- Parking brake: the travel brake comes on by itself once both travel levers have rested a moment, and
-- while the engine is off, as a real excavator's spring brake does with no drive pressure; it lets go the
-- tick a travel lever moves.
-- ======================================================================
local FP_BOOM = "%(boom)s"
local FP_HOLD = "%(hold)s"
local FP_PARK_S = 0.3     -- s both travel levers rest before the brake comes on
local FP_DEAD = 0.04      -- travel lever share counted as rest
local fpBoom: any = nil
local fpHold: any = nil
local fpPark: any = nil
local fpRest = 0.0
local fpWas = false
local fpMeter = false
local FP_BOOM_JOINT = "%(joint)s"
local FP_METER_OUT = 0.5  -- metering lets go once the boom lowers slower than this share of the lever's speed
local FP_GROUND = 0.4     -- touching, float once the cylinder holds under this share of its load in the air
local FP_PUSH = 1.6       -- or once it pushes over this share of it (the load reads either way)
local FP_SINK = 1.5       -- touching and floating, meter again only if it sinks this much faster than asked
local fpAir: number? = nil -- the cylinder's load while lowering in the air: the arm's own weight
local fpMeterT = 0.0      -- s metering so far
local fpStep = step
function step(dt)
    fpStep(dt)
    if fpBoom == nil then
        local ok, r = pcall(machine.ram, FP_BOOM)
        fpBoom = if ok then r else false
        local okh, h = pcall(machine.grade, FP_HOLD)
        fpHold = if okh then h else false
        local okp, p = pcall(machine.value, "park")
        fpPark = if okp then p else false
    end

    -- v2 (user, 2026-12-20): float stays on until toggled off. In float, boom up raises as usual and no boom
    -- lever holds (both left to the script above); boom down lowers on the arm's own weight alone, never
    -- pushing down: the valve floats, and only while the boom would fall faster than the lever asks does
    -- the ram meter it to that speed, so it comes down smoothly and stops pushing the tick it meets
    -- the ground or slows.
    local floating = machine.lever("float") > 0
    local lift = machine.lever("lift")
    if floating and fpBoom and lift < -FP_DEAD then
        if fpHold then fpHold:let_go() end
        local speed = machine.joint_speed(FP_BOOM_JOINT)    -- deg/s, negative lowering
        local target = lift * fpBoom:rate()                   -- the lowering speed the lever asks
        -- v3: the bucket touching the dirt no longer floats it at once (it dropped the last bit): metering goes
        -- on until the ground carries most of the arm, read off the cylinder's load against what it held in
        -- the air, or the cylinder starts to push, or the ground slows the boom.
        local load = machine.joint_load(FP_BOOM_JOINT)       -- 0..1 of the relief, either way
        local touching = machine.cut_force() > 0
        if fpMeter then
            fpMeterT += dt
            -- the load reads the last tick's, so skip the metering's first moments, which still read the float
            if not touching and fpMeterT > 0.1 then
                fpAir = if fpAir then fpAir + (load - fpAir) * math.min(1, dt * 5) else load
            end
            local carried = touching and fpAir ~= nil and fpAir > 0.001
                and (load < FP_GROUND * fpAir or load > FP_PUSH * fpAir)
            if carried or speed > FP_METER_OUT * target then fpMeter = false end   -- the ground has it: float
        elseif speed < (if touching then FP_SINK else 1) * target then
            fpMeter = true                                    -- falling faster than asked: meter it
            fpMeterT = 0
        end
        if fpMeter then fpBoom:ask(lift, 1) else fpBoom:float() end
    else
        fpMeter = false
        fpAir = nil
    end
    if floating ~= fpWas then
        fpWas = floating
        machine.toast(if floating then "Boom float on" else "Boom float off")
    end

    if fpPark then
        local moving = math.abs(machine.lever("track_l")) > FP_DEAD or math.abs(machine.lever("track_r")) > FP_DEAD
        if moving then fpRest = 0 else fpRest += dt end
        fpPark:set(if (fpRest >= FP_PARK_S or not machine.running()) then 1 else 0)
    end
end
"""


def edit_block(lines, header, name, fn):
    """Apply fn to the block lines of the [[header]] whose name is `name` (or the first if name is None)."""
    out, i, done = [], 0, False
    while i < len(lines):
        if lines[i].strip() == header and not done:
            j = i + 1
            while j < len(lines) and not lines[j].startswith("["):
                j += 1
            blk = lines[i:j]
            if name is None or any(re.match(r'^name\s*=\s*"%s"' % re.escape(name), l) for l in blk):
                blk = fn(blk)
                done = True
            out += blk
            i = j
        else:
            out.append(lines[i])
            i += 1
    if not done:
        raise SystemExit(f"no {header} {name or ''}")
    return out


def after_name(key_line):
    def fn(blk):
        if any(l.split("=")[0].strip() == key_line.split("=")[0].strip() for l in blk if "=" in l):
            raise SystemExit(f"already has {key_line.split('=')[0].strip()}")
        k = next(i for i, l in enumerate(blk) if l.startswith("name"))
        return blk[:k + 1] + [key_line + "\n"] + blk[k + 1:]
    return fn


def main():
    d, boom, hold, version = Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4])
    steps = set()
    joint = None
    for t in sorted(d.glob("*.toml")):
        if t.name == "mod.toml" or t.name.endswith((".walk.toml", "_rig.toml")):
            continue
        raw = t.read_text(encoding="utf-8")
        if "[[hydrostatic_drive]]" not in raw:
            continue
        m = re.search(r'\[\[ram\]\]\r?\nname = "%s"\r?\n(?:[^\[][^\n]*\n)*?joint = "([^"]+)"' % re.escape(boom), raw)
        joint = m.group(1)
        if "float_park.py" in raw:          # rows already there: only the script is renewed
            steps.add(re.search(r'(?m)^step\s*=\s*"([^"]+)"', raw).group(1))
            continue
        nl = "\r\n" if "\r\n" in raw else "\n"
        lines = raw.replace("\r\n", "\n").splitlines(keepends=True)
        lines = edit_block(lines, "[[seat]]", None, after_name('float = "float"                  # the seat\'s Float: boom float (float_park.py)'))
        lines = edit_block(lines, "[[ram]]", boom, after_name(f"float_relief = {FLOAT_RELIEF}           # boom float: no pressure either way, the arm rests on its weight"))
        lines = edit_block(lines, "[[hydrostatic_drive]]", None, after_name('brake = "park.value"           # the travel motors\' spring brake, on with the levers at rest'))
        text = "".join(lines)
        if not text.endswith("\n"):
            text += "\n"
        text += CONTROL
        t.write_text(text.replace("\n", nl), encoding="utf-8", newline="")
        m = re.search(r'(?m)^step\s*=\s*"([^"]+)"', text)
        steps.add(m.group(1))
    for s in sorted(steps):
        p = d / s
        src = p.read_text(encoding="utf-8")
        mark = "\n-- ======================================================================\n-- Boom float and the travel parking brake (float_park.py"
        if mark in src:                     # renew: cut the earlier version off
            src = src[:src.index(mark)]
        p.write_text(src.rstrip("\n") + "\n" + LUAU % {"boom": boom, "hold": hold, "joint": joint},
                     encoding="utf-8", newline="")
    mod = d / "mod.toml"
    mt = mod.read_text(encoding="utf-8")
    mod.write_text(re.sub(r"(?m)^version\s*=\s*\d+", f"version = {version}", mt, count=1), encoding="utf-8", newline="")
    print(f"{d.name}: v{version}, step scripts {sorted(steps)}")


if __name__ == "__main__":
    main()
