-- Big Dig 395 step script.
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
local ACCEL_DOWN = 2.5   -- most speed shed per s while slowing down (12-21: "needs to stop faster", was 1.0)
local JERK = 1.2         -- how fast the acceleration itself may change, per s
local JERK_DOWN = 6.0    -- the same while slowing: the swing brake bites in about 0.4 s (12-21)
local FOLLOW_DOWN = 6.0  -- and the last of the speed settles twice as fast (12-21)
-- An operator's feedback (2026-12-14): "a bit too fast and a bit twitchy". The top swing is 80 % of the
-- stock-matched rate, and the lever is read through a small dead band and a progressive curve, so small
-- stick movements give a fine, slow swing and only a full stick the top speed.
local SWING_MAX = 1.0   -- 12-21: a full stick gives the spec sheet's 6.26 rpm (rate_deg); the curve keeps small sticks fine
local SWING_DEADBAND = 0.04
local SWING_CURVE = 1.8
local FOLLOW = 3.0       -- how hard speed is pulled toward the lever
local LIMIT = 1e9        -- one hinge that turns for ever (2026-12-20 build): no stop
local SOFT = 12.0        -- slow down over the last 12 deg of a hinge
local LEVEL_GAIN = 0.08  -- ask per degree a ring is off the others' mean
local NAMES = { "slew" }   -- one swing ram; the game brakes and holds the house
local swing = 0.0       -- swing speed, -1..1
local slewAsk = 0.0     -- the swing ram's last ask, for the two pumps (arm_step)
local slewRam: any = nil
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
    local wanted_accel = math.clamp((want - swing) * (if slowing then FOLLOW_DOWN else FOLLOW), -amax, amax)
    -- 12-21: speeding up never carries the brake's push: an accel left from slowing (or pointing the wrong
    -- way) is dropped, and it is held to ACCEL_UP, so a reverse or a re-push eases in as from rest
    if not slowing and accel * (want - swing) < 0 then accel = 0 end
    local jerk = if slowing then JERK_DOWN else JERK
    accel += math.clamp(wanted_accel - accel, -jerk * dt, jerk * dt)
    if not slowing then accel = math.clamp(accel, -ACCEL_UP, ACCEL_UP) end
    local before = swing
    swing += accel * dt
    -- never shoot past the lever's speed (no overshoot, no rebound at the stop)
    if (before - want) * (swing - want) < 0 then swing = want accel = 0 end
    -- 12-21: a reverse flows through zero into the new way with the brake's push cut to ACCEL_UP (it kept
    -- the full brake push and snapped to full speed in v39; v40 stopped dead at zero, a pause)
    if before * swing < 0 then accel = math.clamp(accel, -ACCEL_UP, ACCEL_UP) end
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
        slewAsk = math.clamp(s + level, -1, 1)
        slewRam = c.ram
        c.ram:ask(slewAsk)
    end
end

-- CAT 395 four-bar linkage (on the 352: the 395's, carried to the 3.9 m stick), angles in stick-local Z/Y plane (this arm's pins).
local SZ,SY = 3.222325, 0.04744410514831543
local JZ,JY = 3.222325, 1.1412394046783447
local BZ,BY = 3.9, 0.0
local KZ,KY = 3.979748, 0.656000
local L = math.sqrt((JZ-SZ)^2+(JY-SY)^2)
local M = math.sqrt((KZ-JZ)^2+(KY-JY)^2)
local rest = math.atan2(JY-SY,JZ-SZ)
local ram = nil

-- Arm levers eased like the stock excavator's (its rise_s 0.15): each ram's ask follows its lever
-- with a 0.15 s lag, so a stick flick doesn't snap the arm.
local EASE_S = 0.25   -- 12-21: the game's excavator's new rise_s (was 0.15), heavier and less snappy
local arm: any = nil

-- Grade assist (the item's [[grade_hold]] "hold", the game's Hold grade): while the hold is on, the boom
-- keeps the bucket's teeth on the held surface plus its offset, the operator working the stick and the
-- bucket, as Cat's Grade Assist does. A boom lever past GRADE_RELEASE takes the boom back and lets go.
local GRADE_GAIN = 1.5      -- boom ask per metre the teeth stand off grade
local GRADE_D = 0.12        -- damping: seconds of the error's rate added to it
local GRADE_RELEASE = 0.15
local STICK_OUT = 40        -- deg: the stick's furthest out, its min_deg (the heel clears the boom from here); eases in over 6 deg
local hold: any = nil
local lastErr: number? = nil

-- The Cat 395's main pumps (12-21, from its hydraulic schematic, M0103227): two main pumps, Pump 1 and Pump 2, each
-- with a spool for the boom, the stick and the bucket (Boom1/2, Stick1/2, Bucket1/2), so each can take both pumps'
-- flow; the swing has its own closed-loop pump (Pump Gp - Piston Swing) and shares none of it. Pump 1 feeds the boom
-- and the bucket first, Pump 2 the stick; boom up takes Pump 2's spare first (boom priority), then the bucket; the
-- stick takes Pump 1's spare, but not while the boom rises (the schematic's Stick 2 cut solenoid). Flows are in one
-- pump's 532 L/min: boom up and the stick need both for their full speed, the bucket 1.5, boom down one (it comes
-- down on its weight). The shares ease in over PUMP_S, so a second function coming in slows the others smoothly. The
-- [[pump]] power (the engine's) still caps the whole, the swing included.
local PUMP_S = 0.2
local FLOW_BOOM_UP, FLOW_BOOM_DOWN, FLOW_BUCKET, FLOW_STICK = 2.0, 1.0, 1.5, 2.0
local pumpF = { boom = 1.0, bucket = 1.0, stick = 1.0, swing = 1.0 }

local function pumps(dt: number, boom: number, stick: number, bucket: number, swingAsk: number)
    local dB = math.abs(boom) * (if boom > 0 then FLOW_BOOM_UP else FLOW_BOOM_DOWN)
    local dK = math.abs(bucket) * FLOW_BUCKET
    local dS = math.abs(stick) * FLOW_STICK
    -- each pump's own functions first, shared evenly if it is asked for more than it gives
    local b1, k1 = math.min(dB, 1), math.min(dK, 1)
    local f1 = if b1 + k1 > 1 then 1 / (b1 + k1) else 1
    b1 *= f1
    k1 *= f1
    local s2 = math.min(dS, 1)
    local spare1, spare2 = 1 - b1 - k1, 1 - s2
    -- then the combining spools: the boom first from Pump 2, the bucket after it, the stick from Pump 1 unless the boom rises
    local bx = math.min(dB - b1, spare2)
    spare2 -= bx
    local kx = math.min(dK - k1, spare2)
    local sx = if boom > 0.05 then 0 else math.min(dS - s2, spare1)
    local fB = if dB > 0.0001 then (b1 + bx) / dB else 1
    local fK = if dK > 0.0001 then (k1 + kx) / dK else 1
    local fS = if dS > 0.0001 then (s2 + sx) / dS else 1
    local k = math.min(1, dt / PUMP_S)
    pumpF.boom += (fB - pumpF.boom) * k
    pumpF.bucket += (fK - pumpF.bucket) * k
    pumpF.stick += (fS - pumpF.stick) * k
    pumpF.swing = 1.0   -- its own pump
end

-- ======================================================================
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
        return (if boom > 0 then boom * keep else boom), stick * keep, bucket * keep
    end
end

-- ======================================================================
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
    local LB, LS = 6.9, 3.9     -- boom pin to stick pin, stick pin to bucket pin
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
    if gradeStep(dt) then
        antiLift(dt, 0, 0, 0, true)
        return
    end
    local grading = false
    if not grading then lastErr = nil end
    local k = math.min(1, dt / EASE_S)
    for i, c in arm do
        local want = math.clamp(machine.lever(c.lever), -1, 1)
        if i == 1 and grading then
            local err = hold:error()
            local rate = if lastErr then (err - lastErr) / math.max(dt, 0.001) else 0
            lastErr = err
            c.v = math.clamp(GRADE_GAIN * (err + GRADE_D * rate), -1, 1)
        else
            c.v += (want - c.v) * k
            if want == 0 and math.abs(c.v) < 0.01 then c.v = 0 end
            if i == 2 then
                -- the stick's out-stop: its heel runs through the boom's tip under ~20 deg, and the game
                -- (build of 2026-12-13) refuses a min_deg over 0, so the script stops it, easing in over 6 deg
                local room = (machine.joint("stick_joint") - STICK_OUT) / 6
                c.v = math.max(c.v, -math.clamp(room, 0, 1))
            end
        end
    end
    -- the two pumps share their flow out (above), then every ram is asked its share
    if curlMost < 120 then arm[3].v = math.min(arm[3].v, math.clamp((curlMost - machine.joint("bucket_joint")) / 6, 0, 1)) end
    local boom, stick, bucket = antiLift(dt, arm[1].v, arm[2].v, arm[3].v, grading)
    pumps(dt, boom, stick, bucket, slewAsk)
    if grading then arm[1].ram:ask(boom * pumpF.boom, 1) else arm[1].ram:ask(boom * pumpF.boom) end
    arm[2].ram:ask(stick * pumpF.stick)
    arm[3].ram:ask(bucket * pumpF.bucket)
    if slewRam then slewRam:ask(slewAsk * pumpF.swing) end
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

-- ======================================================================
-- Boom float and the travel parking brake (float_park.py, 2026-12-20 build), wrapped round the step above.
-- Float: the seat's Float toggle (N, pad B), latched until pressed again. While it is on, boom down lowers
-- the boom, stick and bucket on their own weight with no down pressure (the ram's float position), metered
-- to the lever's speed in the air; boom up and a released lever work as usual.
-- Parking brake: the travel brake comes on by itself once both travel levers have rested a moment, and
-- while the engine is off, as a real excavator's spring brake does with no drive pressure; it lets go the
-- tick a travel lever moves.
-- ======================================================================
local FP_BOOM = "boom_ram"
local FP_HOLD = "hold"
local FP_PARK_S = 0.3     -- s both travel levers rest before the brake comes on
local FP_DEAD = 0.04      -- travel lever share counted as rest
local fpBoom: any = nil
local fpHold: any = nil
local fpPark: any = nil
local fpRest = 0.0
local fpWas = false
local fpMeter = false
local FP_BOOM_JOINT = "boom_joint"
local FP_METER_OUT = 0.5  -- metering lets go once the boom lowers slower than this share of the lever's speed
local FP_GROUND = 0.4     -- touching, float once the cylinder holds under this share of its load in the air
local FP_PUSH = 1.6       -- or once it pushes over this share of it (the load reads either way)
local FP_SINK = 1.5       -- touching and floating, meter again only if it sinks this much faster than asked
local fpAir: number? = nil -- the cylinder's load while lowering in the air: the arm's own weight
local fpMeterT = 0.0
local fpOff, fpDown = 0.0, false   -- how long the load has been off its air load; the ground has the arm
local fpCHold, fpCT, fpCRef: number? = true, 0.0, nil   -- float, lever centred: held, its time, its load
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
            local off = fpAir ~= nil and fpAir > 0.001 and (load < FP_GROUND * fpAir or load > FP_PUSH * fpAir)
            if not touching and fpMeterT > 0.1 and not off then
                fpAir = if fpAir then fpAir + (load - fpAir) * math.min(1, dt * 5) else load
            end
            -- a tool with no cutting edge, the rock claw, never reads as touching: a load that stays off its air load tells it
            fpOff = if off and fpMeterT > 0.3 then fpOff + (if load > FP_PUSH * fpAir then 2 * dt else dt) else 0
            if off and touching or fpOff > 0.1 or speed > FP_METER_OUT * target then fpMeter, fpDown = false, true end   -- the ground has it: float
        elseif speed < (if touching or fpDown then FP_SINK else 1) * target then
            fpMeter, fpDown = true, false                     -- falling faster than asked: meter it
            fpMeterT, fpOff = 0, 0
        end
        if fpMeter then fpBoom:ask(lift, 1) else fpBoom:float() end
    elseif floating and fpBoom and math.abs(lift) <= FP_DEAD then
        -- v43 (user, 2026-12-21): with the lever centred the valve locked the boom, so curling the stick or bucket
        -- into the ground lifted the machine. Centred in float, the boom now gives upward; it holds again only
        -- if it starts falling on its own weight. The grade hold, when on, is left alone.
        fpMeter = false
        fpAir = nil
        if fpDown then fpCHold, fpDown = false, false end     -- let go of while the ground has the arm: it stays afloat
        if fpHold and fpHold:engaged() then
            -- the grade servo has the boom
            fpCHold, fpCT, fpCRef = true, 0, nil
        else
            local load = machine.joint_load(FP_BOOM_JOINT)
            if fpCHold then
                fpCT += dt
                if fpCRef == nil and fpCT > 0.25 then fpCRef = load end       -- what the arm hangs at, held
                if fpCRef ~= nil and (fpCRef < 0.03 or load < FP_GROUND * fpCRef) then
                    fpCHold = false                               -- the ground carries the arm: give
                end
            elseif machine.joint_speed(FP_BOOM_JOINT) < -0.5 then
                fpCHold, fpCT, fpCRef = true, 0, nil              -- falling: it hangs in the air, hold it
            end
            if fpCHold then fpBoom:ask(0, 1) else fpBoom:float() end
        end
    else
        fpMeter, fpDown = false, false
        fpAir = nil
        fpCHold, fpCT, fpCRef = true, 0, nil                      -- centred next, it starts held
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
        if not ok then print("352: no flip_ram: " .. tostring(r)) end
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
            print(string.format("352 flip to %.0f from %.1f, bucket %.1f", fGoal :: number, a, machine.joint("bucket_joint")))
        end
    end
    local e = (fGoal :: number) - a
    local busy = math.abs(e) > 1
    if fBusy and not busy then print(string.format("352 flip done at %.2f", a)) end
    fBusy = busy
    curlMost = if busy then FLIP_CURL else if fGoal == 0 then FACE_CURL else 180
    fRam:ask(math.clamp(e / 15, -1, 1), 1)
end

-- ======================================================================
-- The hydraulic breaker (tools/breaker.py): the breaker keeps its switch and passes it through the loader's store, since a pinned tool
-- cannot be found by its place in the loader's list of machines. While it is on: the sound's value, and the hidden jaw at the
-- chisel's point that splits boulders, with the belt it lays small ones on.
-- ======================================================================
do
    local bStep = step
    local bValue, bRot = machine.value("breaking"), machine.body("rotator")
    local bJaw, bBelt = machine.jaw("splitter"), machine.belt("rubble")
    local bOn, bAsk, bTail = false, 0, 0
    local bBeat, bStill = 0, 9
    local bSplit, bSmall, bSince = 0, 0, 0
    local REACH = 3.3       -- m from the pins to the chisel's point
    local RADIUS, DEEP = 0.6, 0.15
    local BITE_S, SETTLE_S = 2.5, 0.15      -- s of hammering on one spot before it breaks
    local STAY = 0.35       -- m the point may wander on it
    local DEEPEST, FACE = 1.2, 1.5      -- m: rubble left standing over a spot, and the most a bite takes off a face
    local HARD: { [string]: string } = { rock = "gravel", concrete = "gravel", asphalt = "gravel", quartz = "quartz_gravel", ice = "snow", walk = "gravel", space_rock = "quartz_gravel" }
    local able = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil and terrain.material ~= nil
    local time = 0
    local gap, on, bites = 99, "nothing", 0      -- for the log: the point over the ground, what lies there, and the bites taken
    local spots: { any } = {}           -- where hard ground lies under rubble of ours: { x, z, its height, its name }
    local open: any = nil               -- a patch dug off, to be filled in a moment
    local noted: { [string]: boolean } = {}

    local function say(text: string)
        if noted[text] then return end
        noted[text] = true
        print("breaker: " .. text)
    end
    local function top(x: number, z: number): (number?, string?)
        local h = terrain.height(x, z)
        if h == nil then say("no ground height here") return nil, nil end
        local ok, name = pcall(terrain.material, x, h - 0.03, z)
        if not ok or name == nil then say("the ground's material cannot be read: " .. tostring(name)) return h, nil end
        return h, tostring(name)
    end
    local function rubble(name: string): number?
        if crusher_rocks ~= nil and crusher_rocks.material ~= nil then
            local ok, id = pcall(crusher_rocks.material, HARD[name])
            if ok and type(id) == "number" and id >= 0 then return id end
        end
        return nil
    end
    local function under(x: number, z: number): any
        for i, s in spots do
            if (s[1] - x) ^ 2 + (s[2] - z) ^ 2 < (0.5 * RADIUS) ^ 2 then return i end
        end
        return nil
    end

    local function fill(o: any)
        local h, name = top(o.x, o.z)
        if h == nil then return end
        local i = under(o.x, o.z)
        if i ~= nil then table.remove(spots, i) end
        if name ~= nil and HARD[name] ~= nil then
            if #spots >= 40 then table.remove(spots, 1) end
            table.insert(spots, { o.x, o.z, h, name })
        end
        local id = rubble(o.name)
        if id == nil then say("no rubble without crusher_rocks: the broken ground is taken away") return end
        local v = terrain.fill(o.x, o.z, RADIUS, o.cut, id)
        say(string.format("broke %s %.2f m deep, %.2f m3 out, %.2f m3 of %s back, on %s", o.name, o.cut, o.v, v, HARD[o.name], tostring(name)))
    end

    -- the hard ground the point stands on or in: its place, how far a bite goes, and what it is
    local function hard(): any
        -- Body:position() is the machine's zero carried along with the body, not the body's own origin, which stands breaker_y and _z from it
        local up, fwd = bRot:up(), bRot:forward()
        local tip = bRot:position() + up * tune.breaker_y + fwd * tune.breaker_z + (fwd * 0.98482 - up * 0.1736) * REACH
        local h, name = top(tip.x, tip.z)
        if h ~= nil then gap, on = tip.y - h, tostring(name) end
        if h == nil or name == nil or tip.y > h + 0.25 then return nil end
        say("the point is in " .. name)
        if HARD[name] ~= nil then
            return { x = tip.x, z = tip.z, cut = math.clamp(h - tip.y + DEEP, DEEP, FACE), name = name }
        end
        local i = under(tip.x, tip.z)
        if i == nil then return nil end                     -- soft ground: the chisel cuts that itself
        local s = spots[i]
        local over = h - s[3]
        if tip.y > s[3] + 0.25 or over > DEEPEST then return nil end
        return { x = tip.x, z = tip.z, cut = math.max(over, 0) + DEEP, name = s[4] or "rock" }
    end
    local look, sx, sz = 0, 0, 0

    local function ground(dt: number, go: boolean)
        if not able then
            if go then say("no ground edits in this game") end
            return
        end
        if open ~= nil then
            open.at -= dt
            if open.at <= 0 then
                local o = open
                open = nil
                fill(o)
            end
            return
        end
        if not go then time, look = 0, 0 return end
        look += dt
        if look < 0.1 then return end
        local spent = look
        look = 0
        local o = hard()
        if o == nil then time = math.max(0, time - spent) return end
        if time <= 0 or (o.x - sx) ^ 2 + (o.z - sz) ^ 2 > STAY ^ 2 then time, sx, sz = 0, o.x, o.z end
        time += spent
        if time < BITE_S then return end
        time = 0
        o.v = terrain.dig(o.x, o.z, RADIUS, o.cut)
        if o.v > 0 then
            bites += 1
            o.at = SETTLE_S
            open = o
        else
            say("the ground would not be dug: " .. o.name)
        end
    end

    if store ~= nil and store.set ~= nil then pcall(store.set, "bigdig_breaker", "on", 0) end      -- one left on by an earlier game
    function step(dt)
        bStep(dt)
        bAsk -= dt
        if not machine.running() or not machine.occupied() then
            bOn = false
        elseif bAsk <= 0 then
            -- its count goes up while it is on; one that stands still was let go
            bAsk = 0.1
            local was, v = bOn, 0
            if store ~= nil and store.get ~= nil then
                local ok, x = pcall(store.get, "bigdig_breaker", "on")
                v = ok and tonumber(x) or 0
            end
            bStill = if v ~= bBeat then 0 else bStill + 0.1
            bBeat = v
            bOn = v > 0 and bStill < 0.55
            if bOn and not was then print("breaker: on, splitter running") end
        end
        local host = loader ~= nil and loader.is_host ~= nil and loader.is_host()
        bValue:set(if not bOn then 0 elseif host then 1 else 2)
        if host then ground(dt, bOn) end
        -- the belt runs on for a moment so what the jaw holds still falls out
        bTail = if bOn then 2 else math.max(0, bTail - dt)
        bJaw:run(if bOn or bTail > 0 and bJaw:chewing() then 1 else 0)
        bBelt:run(if bTail > 0 then 1 else 0)
        if bJaw:broke() then bSplit += 1 end
        if bJaw:took() then bSmall += 1 end
        bSince = if bTail > 0 then bSince + dt else 0
        if bSince > 5 then
            print(string.format("breaker: %d boulders split, %d small ones to gravel, %d bites of hard ground, point %.2f m over %s", bSplit, bSmall, bites, gap, on))
            bSince, bSplit, bSmall, bites = 0, 0, 0, 0
        end
    end
end

-- ======================================================================
-- The dig page's cut or fill (tools/dig_page.py): the hold can be asked only here, the cab reads it off the value.
-- ======================================================================
do
    local dStep = step
    local dHold = machine.grade("hold")
    local dErr = machine.value("dig_err")
    function step(dt)
        dStep(dt)
        dErr:set(if dHold:engaged() then math.clamp(dHold:error(), -99, 99) else 999)
    end
end

-- ======================================================================
-- RGC fuel system, for a machine that had none (rgc_tanks_patch v2). The level is the [[value]] fuel_l, in litres: saved, and
-- sent to every player. It burns by how hard the engine works. Refuel: stopped, holding the control, at RGC pumps or tanks, beside an RGC fuel truck,
-- or at a forward station while the site has no RGC pumps. Empty: the fuel_stall code mod stalls the engine and keeps it off
-- until there is fuel; and with or without it the [[value]] fuel_lock sets the brake and the hydraulics are locked.
-- ======================================================================
-- RGC-SHARED (29 Dec): Refuel from the seat with the engine off too, one press of Enter on foot at the RGC tank pump or an RGC
-- fuel truck's bed, and the readings for the F2 panel in every camera view. It runs on the driver's own game.
function rgc_shared()
    local wait, mine, ask, quiet, last, tell = 0, false, 0, 0, 0, 0
    local seen: any = {}
    local function try(f, ...): (any, any)
        local ok, a, b = pcall(f, ...)
        if ok then return a, b end
        return nil, nil
    end
    local function num(n: string): number
        return tonumber((try(function() return (machine :: any)[n]() end))) or 0
    end
    -- two answers: is fuel asked for (F5), is service asked for (F6)
    local asks = 0
    function rgc_held(dt, b, held, svc, fuel, read): (any, any)
        local w: any, r: any = world, rgc_diagnostics
        if loader == nil or w == nil or w.nearest == nil then return held, svc end
        local taken = machine.occupied()
        wait -= dt
        if wait <= 0 then
            wait = 0.25
            local c = try(loader.controlled)
            mine = false
            if taken and type(c) == "string" then
                local t, d = try(w.nearest, b:position(), c)
                mine = t ~= nil and d ~= nil and d <= 10 and t.name == c
            end
            for _, part in { "rgc_fuel_truck", "asp_rgc_fuel" } do
                local t, d = try(w.nearest, b:position(), part)
                local name = if t ~= nil and d ~= nil and d <= 18 then t.name else nil
                local said = if name ~= nil and store ~= nil then tostring((try(store.get, "rgc_fuel", "ask/" .. name))) else ""
                local was = seen[part]
                seen[part] = if name ~= nil then { name, said } else nil
                if name ~= nil and was ~= nil and was[1] == name and was[2] ~= said then
                    local kind, who = string.match(said, "|([fs])|(.+)$")
                    if who ~= nil then
                        local t2, d2 = try(w.nearest, b:position(), who)
                        if t2 ~= nil and t2.name == who and d2 <= 10 then
                            if kind == "f" then ask, quiet = 300, 0 else asks = (tune.service_s or 8) + 5 end
                        end
                    end
                end
            end
        end
        quiet = if fuel > last + 0.0001 then 0 else quiet + dt
        if ask > 0 then
            ask -= dt
            if quiet > 4 then ask = 0 end
        end
        if asks > 0 and quiet > 0.2 then asks -= dt end
        if math.abs(machine.speed()) > 0.5 then ask, asks = 0, 0 end
        last = fuel
        if mine then
            if not held and (try(loader.key_held, "rgc_diagnostics", "fuel key") == true or r ~= nil and r.held ~= nil and try(r.held) == true) then held = true end
            if not svc and (try(loader.key_held, "rgc_diagnostics", "service key") == true or r ~= nil and r.held_service ~= nil and try(r.held_service) == true) then svc = true end
            tell -= dt
            if tell <= 0 and read ~= nil and r ~= nil and r.machine ~= nil then
                tell = 0.1
                local f = read()
                pcall(r.machine, string.format("%s|%s|%d|%.1f|%.0f|%.2f|%.0f|%.1f|%d|%d|%.1f|%.1f|%.1f|%.0f|%.0f|%d|%.3f|%.0f|%.3f%s", f[1], f[2], f[3], fuel, tune.tank_l,
                    f[4], f[7], f[5], f[6] % 10, if f[6] >= 10 then 1 else 0, f[8], f[9], f[10], f[11], f[12], if machine.running() then 1 else 0, num("load"), num("rpm"), num("pump_load"), rgc_tail()))
            end
        end
        return held or ask > 0, svc or asks > 0
    end
    -- what it had is noted every two seconds, by its name; a respawn puts every value to nothing, and gets it back from there
    local kt, kn, kf, ku, ki, kx, kz = 0.4, nil, nil, nil, nil, 0, 0
function rgc_back(dt, b, f, u, down): (any, any)
kt -= dt
if kt > 0 or world == nil or store == nil or store.get == nil then return nil, nil end
kt = if f == nil or kn == nil then 0.2 else 2
local at = b:position()
if kn == nil then
local t, d = try((world :: any).nearest, at)
if t == nil or d == nil or d > 10 or string.find(t.name, "walker", 1, true) then return nil, nil end
kn = t.name
end
if f == nil then
local r = string.split(tostring((try(store.get, "rgc_fuel", "back/" .. kn))), " ")
local x, y = tonumber(r[1]), tonumber(r[2])
if x == nil or y == nil then return nil, nil end
if r[6] then rgc_mem(tonumber(r[3]) or -1, math.sqrt((at.x - (tonumber(r[4]) or at.x)) ^ 2 + (at.z - (tonumber(r[5]) or at.z)) ^ 2), r[6] == "1") end
return x, y
end
local i = rgc_mem()
if u ~= 0 and (kf == nil or math.abs(f - kf) >= 0.1 or u ~= ku or i ~= ki or math.abs(at.x - kx) + math.abs(at.z - kz) > 5) then
kf, ku, ki, kx, kz = f, u, i, at.x, at.z
pcall(store.set, "rgc_fuel", "back/" .. kn, string.format("%.1f %.3f %d %.0f %.0f %d", f, u, i, kx, kz, if down then 1 else 0))
end
return nil, nil
end
function rgc_read()
        local v = machine.value("upkeep"):get()
        local size = math.abs(v)
        local a = math.floor(size / 10 + 0.0005)
        local at, rest = if v < 0 then a + 100 else a, size - a * 10 - 0.25
        local h, w, k = (at % 50) / 49 * tune.service_h * 2, math.clamp(rest / 0.09, 0, 100), at // 50 + (if rest >= 9.1 then 10 else 0)
        return { "Big Dig 352", "Bucket teeth", if false then 1 else 0, h, w, k, tune.service_h, tune.idle_lph, tune.full_lph, tune.burn_x, tune.service_price, tune.parts_price }
    end
end
rgc_shared()
-- RGC field care (30 Dec): grease and air filter by hand for free, a patch for a breakdown, the tow fee and the smoke.
-- grease_h, air_h: engine hours of hard work till dry or clogged; care_s, patch_s: seconds; tow: $ when respawned over tow_m away
function rgc_care_new()
local K = { grease_h = 25, air_h = 35, care_s = 10, patch_s = 120, tow = 250, tow_m = 60 }
local v = machine.value("care")
local g, a, p, t, s, hold, left, top, got = 0, 0, 0, 0, 0, 0, nil, nil, false
rgcHeat, rgcMore, rgcWear, rgcDrag, rgcStop = 0, 0, 1, 0, false
local function put(): number
local i = s + 4 * (t + 3 * (p + 4 * (math.floor(g * 0.09 + 0.5) + 10 * math.floor(a * 0.09 + 0.5))))
v:set((i + 1) * 0.2)
return i
end
local function take(i: number)
got = true
if i < 0 then return end
t, p, g, a = i // 4 % 3, i // 12 % 4, i // 48 % 10 / 0.09, i // 480 / 0.09
end
function rgc_fee(): number return t * K.tow end
function rgc_cared(parts)
g, a = 0, 0
if parts then p, t = 0, 0 end
end
function rgc_mem(i, far, down)
if i == nil then return put() end
take(i)
if (down or p > 0) and far > K.tow_m then
t = math.min(2, t + 1)
machine.toast(string.format("Towed: $%d on top of its next repair", K.tow))
end
put()
end
function rgc_tail(): string return string.format("|%.0f|%.0f|%d|%d|%.0f", g, a, p, rgc_fee(), left or 0) end
function rgc_care(dt, engine, broken, w, old, hot, heat, held, near, say): boolean
if not got then take(math.floor(v:get() * 5 + 0.5) - 1) end
if engine then
local h = dt / tune.hour_s * (0.25 + 0.75 * math.clamp(machine.load(), 0, 1)) * 100
local g0, a0 = g, a
g, a = math.min(100, g + h / K.grease_h), math.min(100, a + h / K.air_h)
if g0 < 60 and g >= 60 then say("Joints are running dry: stop and hold F6 to grease them, free", 1)
elseif g0 < 100 and g >= 100 then say("Joints are DRY: parts wear 3x faster. Stop and hold F6, free", 2) end
if a0 < 60 and a >= 60 then say("Air filter is clogging: stop and hold F6 to blow it out, free", 1)
elseif a0 < 100 and a >= 100 then say("Air filter CLOGGED: hot and thirsty. Stop and hold F6, free", 2) end
end
local v0 = math.abs(machine.speed())
local still, fixed = v0 < 0.5, false
if broken then
hold = 0
if left then
local b = left
left -= dt
if near then left = nil
elseif not still then left = nil say("Patch stopped: the machine moved. Press F6 to start again", 1)
elseif left <= 0 then
left, p, fixed = nil, math.min(3, p + 1), true
say("Patched up. It only limps: get it to a fuel or service truck", 1)
elseif b // 30 ~= left // 30 then say(string.format("Patching: %d s to go", b // 30 * 30), 0) end
elseif held and still and not near then
left = K.patch_s * (1 + 0.5 * p)
say(string.format("Patching it up: %d s. Stay in, leave it standing", left), 0)
end
else
left = nil
if not (held and still) or near then hold = 0
elseif hold >= 0 then
if g < 20 and a < 20 then hold = -1 say("Joints and air filter are fine", 0)
else
if hold == 0 then say(string.format("Greasing, and blowing out the filter: hold F6 (%d s)", K.care_s), 0) end
hold += dt
if hold >= K.care_s then hold = -1 rgc_cared(false) say("Greased, and the air filter is clean. No charge", 0) end
end
end
end
broken = broken and not fixed
local lame = p > 0 and not broken
rgcHeat, rgcMore, rgcWear = math.max(0, a - 60) * 0.35, math.max(0, a - 50) * 0.012, 1 + math.max(0, g - 60) * 0.05
if top == nil then
local ok, x = pcall(machine.top_speed)
top = math.max(1.2, (if ok then tonumber(x) else nil) or 3) * 0.5
end
rgcDrag = if lame then math.clamp(v0 - top, 0, 0.5) else 0
s = if broken then 3 elseif hot or engine and heat >= 105 then 1 elseif not engine then 0
elseif lame or w >= 99.9 then 3 elseif w >= 90 or old >= 0.4 then 2 else 0
put()
return fixed
end
end
rgc_care_new()

function rgcFuelSystem()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = 1
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    function tankValue.set(_self: any, litres: number) tankRaw:set(litres / UNIT) end
    local function work(): number return machine.load() end
    local LABEL, TANK_CONTROL = "Big Dig 352", "refuel"
    local TRUCKS = true
    local body = machine.body("frame")
    local value, lock = tankValue, machine.value("fuel_lock")
    local rams = {}
    for _, n in { "slew_ram", "boom_ram", "stick_ram", "bucket_ram" } do table.insert(rams, machine.ram(n)) end
    local locked = false
    local l: number? = nil
    local wait, near, filling_was, held_was = 0, false, false, false
    local stalled, warned, can_s, can_done, log_wait = false, 100, 0, false, 0
    local native = loader ~= nil and loader.fuel_stall ~= nil

    local function log(text: string)
        if loader ~= nil and loader.log ~= nil then pcall(loader.log, "fuel " .. LABEL .. ": " .. text) end
    end

    local start_before = start
    function start(how)
        if start_before ~= nil then start_before(how) end
        if how ~= "load" and how ~= "taken" then
            -- a new machine comes full, a respawned one gets back what it had (rgc_back)
            l = tune.tank_l
            rgc_stood = if how == "stood" then 3 else nil
            value:set(l :: number)
        end
    end

    local function at_pumps(dt: number): boolean
        if world == nil or world.nearest == nil then return true end
        wait -= dt
        if wait > 0 then return near end
        wait = 0.5
        local pos = body:position()
        local function within(part: string, m: number): (boolean, boolean, string?)
            local ok, t, d = pcall(world.nearest, pos, part)
            if not ok or t == nil or type(d) ~= "number" then return false, false, nil end
            return true, d <= m, if type(t) == "table" then t.name else nil
        end
        near = false
        if TRUCKS then
            local _, beside, name = within("rgc_fuel_truck", 12)
            if beside then
                local ok, has = pcall(function() return store.get("rgc_fuel", "truck/" .. tostring(name) .. "/l") end)
                local has_l = if ok then tonumber(has) else nil
                near = has_l == nil or has_l > 5
            end
        end
        if not near then
            local any, beside = within("asp_rgc_fuel", 16)
            near = beside
        end
        return near
    end

    -- the control reads 0 with the engine off; then the fuel_stall mod's own refuel key, on the driver's game
    local function refuel_held(engine: boolean): boolean
        if not machine.occupied() then return false end
        if engine then return machine.lever(TANK_CONTROL) > 0.5 end
        if not native or loader.fuel_key == nil or loader.player_pos == nil then return false end
        local okp, me = pcall(loader.player_pos)
        local p = body:position()
        if not okp or me == nil or (me.x - p.x) ^ 2 + (me.y - p.y) ^ 2 + (me.z - p.z) ^ 2 > 144 then return false end
        local ok, down = pcall(loader.fuel_key)
        return ok and down == true
    end

    -- RGC service and wear (rgc_tanks_patch v3), as on the RGC machines: engine hours since the last service and wear on the
    -- wearing parts, together in one [[value]]: hours in ninety-ninths of twice service_h, times ten, and the wear below ten
    local PART = "Bucket teeth"
    local up = machine.value("upkeep")
    local hours: number? = nil
    local wear, extra, shold, swait, splace, hsaid, wsaid, sat, offered = 0, 0, 0, 0, "", 0, 0, false, ""
    local function note(text: string, grade: number)
        if not machine.occupied() then return end
        if loader ~= nil and loader.rgc_note ~= nil then pcall(loader.rgc_note, text, grade, 7, "RGC SERVICE") else machine.toast(string.sub(text, 1, 60)) end
    end
    local pm, heat, hot, speed_was = 0, 60, false, 0
    local POWER = false      -- a failed turbo drags the drive's brake; false: only hoses blow
    local broken, drag, roll = false, 0, 0
    -- which maintenance comes next, from how many were done: PM1, PM2, PM1, PM4, round and round
    local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
    local PM_X = { [0] = 1, 1.6, 1, 2.5 }
    -- the coolant: hot under load, and much hotter with old oil and clogged filters. At 112 C the engine protects itself
    local function health(dt: number, engine: boolean, h: number, w: number, due: number): number
        local old = math.clamp((h - due) / due, 0, 1)
        local want = if engine then 82 + rgcHeat + (14 + 24 * old) * work() else 20
        heat += (want - heat) * math.min(1, dt / (if engine then 60 else 100))
        if engine and not hot and heat >= 112 then
            hot = true
            note("COOLANT 112 C: engine protection. Service it, fluids are worn out", 2)
        end
        if hot then
            local can = loader ~= nil and loader.fuel_stall ~= nil and tune.heat_stop >= 0.5
            if can and heat >= 95 then pcall(loader.fuel_stall, true) end
            if heat < 95 then
                hot = false
                if can then pcall(loader.fuel_stall, false) end
                note("Engine cooled down. Start it and take it for service", 1)
            end
        end
        -- a crash knocks the machine about
        local v = math.abs(machine.speed())
        local lost = speed_was - v
        speed_was = if lost > 3 then v else math.max(v, speed_was - 15 * dt)
        if lost > 3 and lost < 40 then
            w = math.min(100, w + lost * tune.crash_wear)
            note(string.format("Hard hit: %.0f%% more wear", lost * tune.crash_wear), 1)
        end
        -- breakdowns: only a machine run past its service, or on worn out parts, and never by surprise in good order.
        -- A hose: the hydraulics are dead. The turbo: it only crawls. New parts from a truck put it right
        if broken then
            w = 100
        elseif engine and tune.breakdowns >= 0.5 then
            roll += dt / tune.hour_s
            if roll >= 0.25 then
                roll = 0
                local risk = tune.break_per_h * 0.25 * (old + math.clamp((w - 80) / 20, 0, 1))
                local s = math.sin(h * 12.9898 + heat * 78.233 + body:position().x * 3.7 + w * 0.731) * 43758.5453
                if s - math.floor(s) < risk then
                    broken, w = true, 100
                    note(if POWER and pm % 2 == 1 then "TURBO FAILED: it only crawls. Bring the service truck, or stop and F6 to patch it" else "HYDRAULIC HOSE BLOWN: bring the service truck, or stop and F6 to patch it", 2)
                end
            end
        end
        drag = math.max(rgcDrag, if broken and POWER and pm % 2 == 1 then math.clamp((v - 1.2) / 1.5, 0, 0.6) else 0)
        return w
    end
    local function service_place(): string
        if world == nil or world.nearest == nil then return "workshop" end
        local pos = body:position()
        local function by(part: string, m: number): (boolean, boolean)
            local ok, t, d = pcall(world.nearest, pos, part)
            local any = ok and t ~= nil and type(d) == "number"
            return any, any and d <= m
        end
        local shop, at_shop = by("asp_rgc_workshop", tune.workshop_m)
        if at_shop then return "workshop" end
        if not shop then
            local _, station = by("forward_station", 20)
            if station then return "workshop" end
        end
        for _, t in { "rgc_fuel_truck", "service_truck" } do
            local _, beside = by(t, 12)
            if beside then return "truck" end
        end
        return ""
    end
    local function upkeep(dt: number, engine: boolean, held: boolean, still: boolean, filling: boolean)
        local due = tune.service_h
        local fresh = hours == nil
        if fresh then
            local v = up:get()
            local size = math.abs(v)
            local a = math.floor(size / 10 + 0.0005)
            local index = if v < 0 then a + 100 else a
            pm = math.floor(index / 50)
            hours, wear = (index % 50) / 49 * due * 2, math.clamp((size - a * 10 - 0.25) / 0.09, 0, 100)
            broken = size - a * 10 > 9.4
        end
        local h, w = hours :: number, wear
        extra = tune.idle_lph * rgcMore
        if engine then
            local hrs = dt / tune.hour_s
            h = math.min(h + hrs, due * 2)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * math.clamp(work(), 0, 1)) / tune.wear_h * rgcWear, 100)
            if h > due then extra += tune.idle_lph * tune.overdue_x * math.min(1, (h - due) / (due * 0.5) + 0.5) end
            if w > 75 then extra += tune.idle_lph * tune.worn_x * (w - 75) / 25 end
        end
        w = health(dt, engine, h, w, due)
        local hs = if h >= due then 2 elseif h >= due * 0.9 then 1 else 0
        local ws = if w >= 99.9 then 2 elseif w >= 80 then 1 else 0
        if fresh then hsaid, wsaid = hs, ws end
        if hs > hsaid then
            note(if hs == 2 then "Service OVERDUE: burning extra fuel. Go to a fuel or service truck" else string.format("Service due in %.0f h", due - h), hs)
        end
        if ws > wsaid then
            note(if ws == 2 then PART .. " worn out: burning extra fuel. Go to a fuel or service truck" else string.format("%s %.0f%% worn", PART, w), ws)
        end
        hsaid, wsaid = hs, ws

        swait -= dt
        if swait <= 0 then
            swait = 0.5
            splace = service_place()
        end
        local want_h = splace ~= "" and h >= due * tune.service_min
        local want_w = splace ~= "" and w >= tune.parts_min
        local seated = machine.occupied()
        if seated and not sat then
            note(string.format("%s  |  %s %.0f%% worn", if h >= due then "Service OVERDUE" else string.format("Service in %.0f h", due - h), PART, w), math.max(hs, ws))
        end
        sat = seated
        local offer = if want_h and want_w then "both" elseif want_h then "service" elseif want_w then "parts" else ""
        if offer ~= offered and offer ~= "" and still and seated then
            local cost = (if want_w then rgc_fee() else 0) + (if want_h then math.floor(tune.service_price * PM_X[pm] + 0.5) else 0) + (if want_w then math.floor(tune.parts_price * w / 100 + 0.5) else 0)
            note(string.format("%shold F6: %s, $%d", "Stop and ", if broken then "repair it" elseif offer == "both" then PM[pm] .. " service and new " .. string.lower(PART) elseif offer == "parts" then "new " .. string.lower(PART) else PM[pm] .. " service", cost), 1)
            offered = offer
        elseif offer == "" then
            offered = ""
        end
        if rgc_care(dt, engine, broken, w, math.clamp((h - due) / due, 0, 1), hot, heat, held and not filling, offer ~= "", note) then broken, w, wsaid = false, 95, 1 end
        if offer ~= "" and still and held and not filling then
            if shold == 0 then note(string.format("Servicing... keep holding F6 (%.0f s)", tune.service_s), 0) end
            shold += dt
            if shold >= tune.service_s then
                shold = 0
                log(string.format("serviced at %.1f h, %s %.0f%% worn (%s)", h, PART, w, offer))
                if want_h then h, hsaid, pm = 0, 0, (pm + 1) % 4 end
                if want_w then w, wsaid, broken = 0, 0, false end
rgc_cared(want_w)
                note(if want_w then "Done: new " .. string.lower(PART) .. " fitted" else "Service done", 0)
            end
        else
            shold = 0
        end
        hours, wear = h, w
        local index = math.floor(h / (due * 2) * 49 + 0.5) + pm * 50
        local rest = if broken then 9.65 else 0.25 + w * 0.09
        up:set(if index < 100 then index * 10 + rest else -((index - 100) * 10 + rest))
    end
    local before = step
    function step(dt)
        before(dt)
        local back = rgc_stood ~= nil
        if back then
            rgc_stood -= dt
            local f, u = rgc_back(dt, body)
            if f ~= nil then
                l, hours, rgc_stood = math.clamp(f, tune.tank_l * 0.05, tune.tank_l), nil, nil       -- enough to reach the pumps
                up:set(u)
            elseif rgc_stood <= 0 then
                l, rgc_stood = tune.tank_l * 0.1, nil
            end
        elseif l ~= nil then
            rgc_back(dt, body, l, up:get(), broken)
        end
        if l == nil then
            -- 0 is a machine saved before it had fuel: it starts full. An empty tank is kept as half a litre
            local kept = value:get()
            l = if kept < 0.25 then tune.tank_l elseif kept <= 0.51 then 0 else kept
        end
        local fuel, tank = l :: number, tune.tank_l
        local engine = machine.running()
        if engine and fuel > 0 then
            fuel = math.max(0, fuel - (tune.idle_lph + (tune.full_lph - tune.idle_lph) * work() + extra) * tune.burn_x * dt / 3600)
        end

        local held, svc_held = rgc_held(dt, body, refuel_held(engine), machine.occupied() and machine.lever("rgc_service") > 0.5, fuel, rgc_read)
        local pumps = at_pumps(dt)
        local still = math.abs(machine.speed()) < 0.5
        if held and not held_was and machine.occupied() then
            if fuel >= tank - 1 then machine.toast("Tank full")
            elseif not still then machine.toast("Stop to refuel")
            elseif not pumps and not stalled then machine.toast("Drive to the RGC fuel tanks or pumps to refuel") end
        end
        held_was = held
        local filling = held and pumps and still and fuel < (if filling_was then tank else tank - 1)
        if filling then
            fuel = math.min(tank, fuel + tune.refuel_lps * dt)
            if fuel >= tank then machine.toast("Tank full") end
        end
        if filling_was and not filling or filling and fuel >= tank then log(string.format("refuelled to %.1f L", fuel)) end
        filling_was = filling and fuel < tank      -- full: said once, and no topping up of a burnt drop

        -- stalled away from the pumps: hold Refuel to pour a jerry can
        if stalled and held and not pumps and not can_done then
            can_s += dt
            if can_s >= 5 then
                fuel = math.min(tank, fuel + tune.can_l)
                can_done = true
                machine.toast(string.format("Jerry can: +%d L. Let go to start", tune.can_l))
            end
        elseif not held then
            can_s, can_done = 0, false
        end

        if fuel <= 0 then
            if native then
                local ok, done = pcall(loader.fuel_stall, true)
                if ok and done == true and not stalled then
                    stalled = true
                    log("empty: engine stalled")
                end
            end
            for _, r in rams do pcall(r.ask, r, 0, 1) end
            locked = true
        else
            if stalled then
                if engine then stalled = false elseif not held then pcall(loader.fuel_stall, false) end
            end
            -- without the stall it stays put until Refuel is let go
            if not held or engine and not filling then locked = false end
        end

        lock:set(if locked then 1 else drag)
        local p = 100 * fuel / tank
        if fuel <= 0 and warned > 0 then
            warned = 0
            machine.toast(if native then "Out of fuel: stalled. Hold F5 for the jerry can" else "Out of fuel: fill it at the RGC fuel tanks")
        elseif p > 0 and p <= 10 and warned > 10 then
            warned = 10
            machine.toast("Fuel 10%: refuel soon")
        elseif p > 10 and p <= 25 and warned > 25 then
            warned = 25
            machine.toast("Fuel 25%")
        elseif p > 25 then
            warned = 100
        end
        log_wait -= dt
        if log_wait <= 0 then
            log_wait = 30
            log(string.format("%.1f of %d L, engine %s", fuel, tank, if engine then "on" else "off"))
        end
        if not back then upkeep(dt, engine, svc_held, still, filling) end
        rgcStop = fuel <= 0 or broken and not (POWER and pm % 2 == 1)
        if broken and not (POWER and pm % 2 == 1) then for _, r in rams do pcall(r.ask, r, 0, 1) end end
        l = fuel
        value:set(math.max(fuel, 0.5))
    end
end
rgcFuelSystem()
