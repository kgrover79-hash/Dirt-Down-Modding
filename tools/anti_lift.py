"""Anti-lift for our excavators: python tools/anti_lift.py <mod folder> <machine.toml> <step.luau>
The game's own Anti-lift assist (its excavator only) has no rows for a mod, so this is ours, in the step script: while the
bucket is in the ground and the machine starts to tip, the arm eases off and the boom comes up. Edits the copy in place."""
import sys, os

STEP = '''-- ======================================================================
-- Anti-lift (tools/anti_lift.py). Digging, the bucket can push the machine up off its tracks. The tilt is read against how
-- the machine stood before the bucket went in, along the way the arm points, so a slope or the swing makes no odds. As the
-- arm side rises the stick and bucket ease off and the boom comes up a little; as it is pulled down (a bucket stuck in the
-- ground) everything eases off. Nothing changes while the machine sits flat, the bucket is clear, the machine travels, the
-- levers are at rest or the grade hold works the boom. Off: the Anti-lift key; the [[value]] lift_off keeps it (0 is on).
-- ======================================================================
local antiLift: any = nil
do
    local AL_RISE = 0.1       -- the boom's most, up, as a share of its speed; from halfway to lift_full on
    local AL_LEAD = 0.2       -- s the tilt is read ahead by how fast it grows
    local AL_REST = 0.7       -- s the standing tilt takes to follow, the bucket clear
    local AL_EASE = 0.35      -- s the arm takes to get its strength back once the machine sits flat
    local AL_BACK = 8.0       -- s the boom's speed down takes to come back after a tip, so it does not bounce
    local AL_KEEP = 0.3       -- s the bucket still counts as in the ground
    local frame, house = machine.body("frame"), machine.body("house")
    local off = machine.value("lift_off")
    local ref: any = nil
    local touch, last, rate, ease, down = 0.0, 0.0, 0.0, 0.0, 1.0   -- down: the most the boom is let down at
    local top, most, long = 0.0, 0.0, 0.0      -- for the log: one line a dig that tipped it

    local function say()
        if top > 0 and loader ~= nil and loader.log ~= nil then
            pcall(loader.log, string.format("anti-lift: %s, tipped %.1f deg at most, eased %d %%, %.1f s",
                if off:get() > 0.5 then "off" else "on", top, math.round(most * 100), long))
        end
        top, most, long = 0.0, 0.0, 0.0
    end

    antiLift = function(dt: number, boom: number, stick: number, bucket: number, busy: boolean): (number, number, number)
        if machine.pressed("anti_lift") then
            off:set(if off:get() > 0.5 then 0 else 1)
            machine.toast(if off:get() > 0.5 then "Anti-lift off" else "Anti-lift on")
        end
        -- the boom's speed down comes back slowly while the lever asks it, at once when it is let go
        down = math.min(1, down + dt / (if boom < 0 then AL_BACK else 0.5))
        local up = frame:up()
        if ref == nil then ref = up end
        local travel = math.abs(machine.lever("track_l")) > 0.04 or math.abs(machine.lever("track_r")) > 0.04
        touch = if machine.cut_force() > 0 then AL_KEEP else math.max(0, touch - dt)
        if travel or touch <= 0 then
            ref += (up - ref) * math.min(1, dt / (if travel then 0.2 else AL_REST))
            last, rate, ease = 0, 0, 0
            say()
            if off:get() > 0.5 or busy then return boom, stick, bucket end
            return math.max(boom, -down), stick, bucket
        end
        -- degrees the arm's side stands higher than it did
        local tip = -math.deg(vector.dot(up - ref, house:forward()))
        rate += ((tip - last) / math.max(dt, 0.001) - rate) * math.min(1, dt / 0.05)
        last = tip
        local from, full = tune.lift_from, math.max(tune.lift_full, tune.lift_from + 0.1)
        local rising = tip >= 0
        if not rising then from, full = from * 2.5, full * 2 end      -- pulled down it takes more: a full bucket leans it too
        local want = math.clamp((math.abs(tip) + math.max(0, if rising then rate else -rate) * AL_LEAD - from) / (full - from), 0, 1)
        if math.abs(tip) < from * 0.5 then want = 0 end               -- a rock from the boom's start or stop is no lift
        want *= tune.lift_strength
        ease += (want - ease) * math.min(1, dt / (if want > ease then 0.08 else AL_EASE))
        if rising then down = math.min(down, math.max(0.02, 1 - want)) end
        if math.abs(tip) > from then
            top, long = math.max(top, math.abs(tip)), long + dt
        end
        if off:get() > 0.5 or busy or (ease < 0.01 and down >= 1) then return boom, stick, bucket end
        if math.max(math.abs(boom), math.abs(stick), math.abs(bucket)) < 0.05 then return boom, stick, bucket end   -- levers at rest: it stays where it is
        most = math.max(most, ease)
        local keep = 1 - ease
        if rising then
            local lift = AL_RISE * math.max(0, 2 * ease - 1)
            return (if boom > 0 then math.max(boom, lift) else math.max(boom, -down) * keep + lift), stick * keep, bucket * keep
        end
        if boom > 0.05 then return boom, stick, bucket end            -- lifting out of the ground: full strength, or it stays stuck
        return boom, stick * keep, bucket * keep
    end
end

'''

ROWS = '''
# ---- Anti-lift (tools/anti_lift.py): the arm eases off when digging starts to tip the machine ----
[[control]]
name = "anti_lift"
label = "Anti-lift on / off"
kind = "press"
key = "Z"

# 1 while the driver has it off: saved, so it stays as it was left
[[value]]
name = "lift_off"

[tune]
lift_strength = { value = 1, min = 0, max = 1 }      # how much the arm eases off: 1 all the way, 0 never
lift_from = { value = 0.4, min = 0.1, max = 5 }      # degrees of tipping where it starts (0.7 deg lifts a track end 5 cm)
lift_full = { value = 1.4, min = 0.3, max = 10 }     # degrees where the stick and bucket have stopped
'''


def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a[:80])
    return t.replace(a, b)


def main(folder, toml, luau):
    p, q = os.path.join(folder, toml), os.path.join(folder, luau)
    rd = lambda f: open(f, encoding="utf-8", newline="").read().replace("\r\n", "\n")
    t, s = rd(p), rd(q)
    assert "anti_lift" not in t + s and "\n[tune]" not in t and 'key = "Z"' not in t
    t = t.rstrip("\n") + "\n" + ROWS
    s = once(s, "local function arm_step(dt: number)\n", STEP + "local function arm_step(dt: number)\n")
    s = once(s, "        lastErr = nil\n        for _, c in arm do c.v = 0 end\n",
             "        lastErr = nil\n        antiLift(dt, 0, 0, 0, true)\n        for _, c in arm do c.v = 0 end\n")
    a = s.index("    pumps(dt, arm[1].v, arm[2].v, arm[3].v, slewAsk)\n")
    z = s.index("    if slewRam then slewRam:ask(slewAsk * pumpF.swing) end\n", a)
    s = s[:a] + '''    local boom, stick, bucket = antiLift(dt, arm[1].v, arm[2].v, arm[3].v, grading)
    pumps(dt, boom, stick, bucket, slewAsk)
    if grading then arm[1].ram:ask(boom * pumpF.boom, 1) else arm[1].ram:ask(boom * pumpF.boom) end
    arm[2].ram:ask(stick * pumpF.stick)
    arm[3].ram:ask(bucket * pumpF.bucket)
''' + s[z:]
    for f, x in ((p, t), (q, s)):
        open(f, "w", encoding="utf-8", newline="\n").write(x)


main(*sys.argv[1:4])
