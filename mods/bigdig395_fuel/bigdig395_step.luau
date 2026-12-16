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
local KZ,KY = 3.894338, 0.656000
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

-- ======================================================================
-- Fuel (multiplayer-safe), added after the machine's own step script above, which is
-- unchanged: the step it defines last is wrapped here.
--
-- The level lives in the hidden hinge "fuel_level" (-88 deg empty, +88 full): the game
-- saves every hinge and sends it to every player, so the level survives saves, joins
-- and a change of driver. This script keeps a litre count, starts it from the hinge and
-- moves the hinge to match (the pump moves it only while the engine runs, which is the
-- only time the level changes). Empty: the engine stalls (with the fuel_stall code mod,
-- below), and the work hydraulics lock either way.
-- With tune.fuel_log on, a line goes to modloader.log every 10 s while the level
-- changes, and on every refuel, empty tank and first reading.
-- ======================================================================
local FUEL_LABEL = "Big Dig 395"
local FUEL_EMPTY_DEG, FUEL_FULL_DEG = -88, 88
local fuelRam = machine.ram("fuel_ram")
local fuelBody = machine.body("frame")
local fuelLock = {}
for _, n in { "slew_ram", "slew2_ram", "slew3_ram", "slew4_ram", "slew5_ram", "boom_ram", "stick_ram", "bucket_ram" } do
    local ok, r = pcall(machine.ram, n)
    if ok then table.insert(fuelLock, r) end
end
local fuelL: number? = nil
local fuelWarn = 100
local fuelWasSeated = false
local fuelRefuelling = false
local fuelWasHolding = false
local fuelStationCheck = 0
local fuelNearStation = false
local fuelLogWait = 0
local fuelLogged = -1
local fuelLph = 0

local function fuelLog(text: string)
    if tune.fuel_log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "fuel " .. FUEL_LABEL .. ": " .. text)
    end
end

local function fuelLitresAt(deg: number): number
    local share = (deg - FUEL_EMPTY_DEG) / (FUEL_FULL_DEG - FUEL_EMPTY_DEG)
    return math.clamp(share, 0, 1) * tune.tank_l
end

local function fuelDegFor(l: number): number
    return FUEL_EMPTY_DEG + (FUEL_FULL_DEG - FUEL_EMPTY_DEG) * math.clamp(l / tune.tank_l, 0, 1)
end

local function fuelPct(l: number): number
    return math.floor(100 * l / tune.tank_l + 0.5)
end

local function fuelAtStation(dt: number): boolean
    if world == nil or world.nearest == nil then
        return tune.refuel_anywhere_without_loader >= 0.5
    end
    fuelStationCheck -= dt
    if fuelStationCheck <= 0 then
        fuelStationCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelBody:position(), "forward_station")
        fuelNearStation = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
    end
    return fuelNearStation
end


-- Engine stall, with the fuel_stall code mod (mods\fuel_stall next to dirttown.exe, and
-- extended luau = true): empty, the engine stalls the way the game stalls a flooded one,
-- on every player's game, and stays off till there is fuel. Refuel works with it off:
-- hold Refuel at the station, or anywhere for tune.can_s seconds to pour a jerry can of
-- tune.can_l litres. Let go and the engine cranks again. Without that mod the work
-- hydraulics lock instead, as before.
local fuelNative = loader ~= nil and loader.fuel_stall ~= nil
local fuelStalled = false
local fuelCanHeld = 0
local fuelCanDone = false

-- Refuel held by the driver: the Refuel control while the engine runs; with it off that
-- control reads 0, so the fuel_stall mod's refuel key, on the driver's own game only.
local function fuelRefuelHeld(engine: boolean, seated: boolean, pos): boolean
    if not seated then return false end
    if engine then return machine.lever("refuel") > 0.5 end
    if not fuelNative or loader.fuel_key == nil or loader.controlled == nil or loader.player_pos == nil then
        return false
    end
    local okc, driving = pcall(loader.controlled)
    if not okc or driving == nil then return false end
    local okp, me = pcall(loader.player_pos)
    if not okp or me == nil or (me.x - pos.x) ^ 2 + (me.y - pos.y) ^ 2 + (me.z - pos.z) ^ 2 > 144 then
        return false
    end
    local ok, down = pcall(loader.fuel_key)
    return ok and down == true
end

-- Hold the engine off while the tank is empty; crank it once there is fuel and Refuel is
-- let go. Returns the litres after any jerry can.
local function fuelStallStep(litres: number, engine: boolean, holding: boolean, atStation: boolean,
                             dt: number, say: (string) -> ()): number
    if not fuelNative then return litres end
    -- the jerry can: engine stalled, away from the station
    if fuelStalled and not engine and holding and not atStation and litres < tune.tank_l then
        if not fuelCanDone then
            if fuelCanHeld == 0 then say("Pouring the jerry can...") end
            fuelCanHeld += dt
            if fuelCanHeld >= tune.can_s then
                local add = math.min(tune.can_l, tune.tank_l - litres)
                litres += add
                fuelCanDone = true
                say(string.format("Jerry can: +%d L. Let go to start", math.floor(add + 0.5)))
                fuelLog(string.format("jerry can: +%.1f L, now %.1f L", add, litres))
            end
        end
    else
        if fuelCanHeld > 0 and not fuelCanDone and holding == false and fuelStalled then
            say("Hold Refuel longer to pour the can")
        end
        fuelCanHeld = 0
        if not holding then fuelCanDone = false end
    end
    if litres <= 0 then
        local ok, done = pcall(loader.fuel_stall, true)
        if ok and done == true and not fuelStalled then
            fuelStalled = true
            fuelLog("empty: engine stalled")
        end
    elseif fuelStalled then
        if engine then
            fuelStalled = false
            fuelLog(string.format("engine running again on %.1f L", litres))
        elseif not holding then
            pcall(loader.fuel_stall, false)
        end
    end
    return litres
end

local function fuelStep(dt: number)
    if fuelL == nil then
        local l = fuelLitresAt(machine.joint("fuel_level") or FUEL_FULL_DEG)
        fuelL = l
        local p = fuelPct(l)
        fuelWarn = if l <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
        fuelLog(string.format("read %.1f of %d L (%d%%) from the tank hinge", l, tune.tank_l, p))
    end
    local litres = fuelL :: number
    local engine = machine.running()
    local seated = machine.occupied()

    -- Burn: idle to full by how hard the engine works.
    fuelLph = 0
    if engine and litres > 0 then
        fuelLph = (tune.idle_lph + (tune.full_lph - tune.idle_lph) * machine.load()) * tune.burn_x
        litres = math.max(0, litres - fuelLph * dt / 3600)
        if litres <= 0 then fuelLog("empty: work hydraulics locked") end
    end

    -- Refuel: standing still, at a forward station, holding Refuel (engine running, or
    -- stalled with the fuel_stall mod).
    local holding = fuelRefuelHeld(engine, seated, fuelBody:position())
    if holding and not fuelWasHolding then
        if litres >= tune.tank_l then
            machine.toast("Tank full")
        elseif math.abs(machine.speed()) >= 0.5 then
            machine.toast("Stop the machine to refuel")
        elseif not fuelAtStation(dt) and not fuelStalled then
            machine.toast("Drive to the forward station to refuel")
            fuelLog("refuel asked away from a forward station")
        end
    end
    fuelWasHolding = holding
    local filling = holding and litres < tune.tank_l
        and math.abs(machine.speed()) < 0.5 and fuelAtStation(dt)
    if filling then
        if not fuelRefuelling then
            machine.toast("Refuelling...")
            fuelLog(string.format("refuelling from %.1f L", litres))
        end
        litres = math.min(tune.tank_l, litres + tune.refuel_lps * dt)
        if litres >= tune.tank_l then machine.toast("Tank full") end
    elseif fuelRefuelling then
        machine.toast(string.format("Fuel %d%%", fuelPct(litres)))
        fuelLog(string.format("refuelled to %.1f L", litres))
    end
    fuelRefuelling = filling
    litres = fuelStallStep(litres, engine, holding, fuelAtStation(dt), dt, machine.toast)
    fuelL = litres

    -- Move the hinge to the level.
    local err = fuelDegFor(litres) - (machine.joint("fuel_level") or FUEL_FULL_DEG)
    if engine and math.abs(err) > 0.02 then
        fuelRam:ask(math.clamp(err * 8 / fuelRam:rate(), -1, 1), 1)
    else
        fuelRam:ask(0, 1)
    end

    -- Tell the driver.
    local p = fuelPct(litres)
    if seated and not fuelWasSeated then
        machine.toast(string.format("Fuel %d%%", p))
    end
    fuelWasSeated = seated
    if p > 25 then fuelWarn = 100 end
    if seated then
        if litres <= 0 and fuelWarn > 0 then
            machine.toast(if fuelNative then "Out of fuel: stalled. Hold Refuel for the jerry can"
                else "Out of fuel: hydraulics locked. Refuel at the station")
            fuelWarn = 0
        elseif litres > 0 and p <= 10 and fuelWarn > 10 then
            machine.toast("Fuel 10%: refuel soon")
            fuelWarn = 10
        elseif p <= 25 and p > 10 and fuelWarn > 25 then
            machine.toast("Fuel 25%")
            fuelWarn = 25
        end
    end

    -- The log line.
    fuelLogWait -= dt
    if fuelLogWait <= 0 then
        fuelLogWait = 10
        local key = math.floor(litres * 10 + 0.5)
        if key ~= fuelLogged then
            fuelLogged = key
            fuelLog(string.format("%.1f of %d L (%d%%), burning %.0f L/h, engine %s, seat %s%s",
                litres, tune.tank_l, p, fuelLph, if engine then "on" else "off",
                if seated then "taken" else "empty", if filling then ", refuelling" else ""))
        end
    end
end

local fuelOriginalStep = step
function step(dt)
    fuelOriginalStep(dt)
    fuelStep(dt)
    -- Empty: these asks come after the machine's own, so they stand.
    if fuelL ~= nil and (fuelL :: number) <= 0 then
        for _, r in fuelLock do r:ask(0, 1) end
    end
end
