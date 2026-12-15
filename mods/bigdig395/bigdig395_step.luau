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
local SZ,SY = 3.1369152069091797, 0.04744410514831543
local JZ,JY = 3.1369152069091797, 1.1412394046783447
local BZ,BY = 3.8145904541015625, 0.0
local KZ,KY = 4.054590454101563, 0.56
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
