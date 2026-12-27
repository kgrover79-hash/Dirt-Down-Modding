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
    -- v42: the grade hold is the game's excavator servo now ([[grade_hold]] servo, keeps): while it holds, the
    -- script asks none of the boom, stick and bucket rams (an ask of one takes the servo's place), and the servo
    -- itself lets go when the Boom lever passes its release
    if hold and hold:engaged() then
        lastErr = nil
        antiLift(dt, 0, 0, 0, true)
        for _, c in arm do c.v = 0 end
        if slewRam then slewRam:ask(slewAsk) end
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
    elseif floating and fpBoom and math.abs(lift) <= FP_DEAD then
        -- v43 (user, 2026-12-21): with the lever centred the valve locked the boom, so curling the stick or bucket
        -- into the ground lifted the machine. Centred in float, the boom now gives upward; it holds again only
        -- if it starts falling on its own weight. The grade hold, when on, is left alone.
        fpMeter = false
        fpAir = nil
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
        fpMeter = false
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
-- RGC fuel system, for a machine that had none (rgc_tanks_patch v2). The level is the [[value]] fuel_l, in litres: saved, and
-- sent to every player. It burns by how hard the engine works. Refuel: stopped, holding the control, at RGC pumps or tanks, beside an RGC fuel truck,
-- or at a forward station while the site has no RGC pumps. Empty: the fuel_stall code mod stalls the engine and keeps it off
-- until there is fuel; and with or without it the [[value]] fuel_lock sets the brake and the hydraulics are locked.
-- ======================================================================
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
        -- a new machine comes full, a respawned one with just enough to reach the pumps
        if how ~= "load" and how ~= "taken" then
            l = if how == "stood" then tune.tank_l * 0.1 else tune.tank_l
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
            local _, beside, name = within("rgc_fuel_truck", 10)
            if beside then
                local ok, has = pcall(function() return store.get("rgc_fuel", "truck/" .. tostring(name) .. "/l") end)
                local has_l = if ok then tonumber(has) else nil
                near = has_l == nil or has_l > 5
            end
        end
        if not near then
            local any, beside = within("asp_rgc_fuel", 12)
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
        local want = if engine then 82 + (14 + 24 * old) * work() else 20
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
                    note(if POWER and pm % 2 == 1 then "TURBO FAILED: it can only crawl. Bring a fuel or service truck" else "HYDRAULIC HOSE BLOWN: bring a fuel or service truck beside it", 2)
                end
            end
        end
        drag = if broken and POWER and pm % 2 == 1 then math.clamp((v - 1.2) / 1.5, 0, 0.6) else 0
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
            local _, beside = by(t, 10)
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
        extra = 0
        if engine then
            local hrs = dt / tune.hour_s
            h = math.min(h + hrs, due * 2)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * math.clamp(work(), 0, 1)) / tune.wear_h, 100)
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
            local cost = (if want_h then math.floor(tune.service_price * PM_X[pm] + 0.5) else 0) + (if want_w then math.floor(tune.parts_price * w / 100 + 0.5) else 0)
            note(string.format("%shold Refuel: %s, $%d", if native then "Engine off, " else "Stop and ", if broken then "repair it" elseif offer == "both" then PM[pm] .. " service and new " .. string.lower(PART) elseif offer == "parts" then "new " .. string.lower(PART) else PM[pm] .. " service", cost), 1)
            offered = offer
        elseif offer == "" then
            offered = ""
        end
        if offer ~= "" and still and held and not filling and (not engine or not native) then
            if shold == 0 then note(string.format("Servicing... keep holding Refuel (%.0f s)", tune.service_s), 0) end
            shold += dt
            if shold >= tune.service_s then
                shold = 0
                log(string.format("serviced at %.1f h, %s %.0f%% worn (%s)", h, PART, w, offer))
                if want_h then h, hsaid, pm = 0, 0, (pm + 1) % 4 end
                if want_w then w, wsaid, broken = 0, 0, false end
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

        local held = refuel_held(engine)
        local pumps = at_pumps(dt)
        local still = math.abs(machine.speed()) < 0.5
        if held and not held_was then
            if fuel >= tank then machine.toast("Tank full")
            elseif not still then machine.toast("Stop to refuel")
            elseif not pumps and not stalled then machine.toast("Drive to the RGC fuel tanks or pumps to refuel") end
        end
        held_was = held
        local filling = held and pumps and still and fuel < tank
        if filling then
            fuel = math.min(tank, fuel + tune.refuel_lps * dt)
            if fuel >= tank then machine.toast("Tank full") end
        end
        if filling_was and not filling then log(string.format("refuelled to %.1f L", fuel)) end
        filling_was = filling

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
            for _, r in rams do r:ask(0, 1) end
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
            machine.toast(if native then "Out of fuel: stalled. Hold Refuel for the jerry can" else "Out of fuel: fill it at the RGC fuel tanks")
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
        upkeep(dt, engine, held, still, filling)
        if broken and not (POWER and pm % 2 == 1) then for _, r in rams do r:ask(0, 1) end end
        l = fuel
        value:set(math.max(fuel, 0.5))
    end
end
rgcFuelSystem()
