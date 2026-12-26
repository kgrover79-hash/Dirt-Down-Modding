-- ======================================================================
-- RGC ModLoader (rgc_ml_patch v1). RGC ModLoader gives machine scripts loader.get / loader.set, values shared by
-- every script on this game, in place of the Dirt Town Mod Loader's store and world: the local `store` below stands in
-- for the store, and rgcTrucks finds the RGC fuel trucks by what each truck's render script writes there ("rgc_fuel"
-- "trucks", and "trk/<id>": its position, its diesel and a count it moves on every half second), so only a truck
-- that is running on this game is found.
-- ======================================================================
local store = store
if store == nil and loader ~= nil and loader.get ~= nil and loader.set ~= nil then
    local function rgcKey(m: string, k: string): string
        local s = m .. "/" .. k
        if #s <= 63 then return s end
        local h = 5381
        for i = 1, #s do h = (h * 33 + string.byte(s, i)) % 4294967296 end
        return string.sub(s, 1, 50) .. "#" .. string.format("%08x", h)
    end
    store = {
        get = function(m: string, k: string): any return loader.get(rgcKey(m, k)) end,
        set = function(m: string, k: string, v: any) loader.set(rgcKey(m, k), v) end,
    }
end
local rgcClock = 0
local rgcScan = -1
local rgcSeen: { [string]: { seq: string, at: number } } = {}
local rgcTruckId: string? = nil
local rgcTruckAny = false
local function rgcTrucks(pos): (string?, boolean)
    if store == nil or store.get == nil then return nil, false end
    if rgcClock - rgcScan < 0.5 and rgcScan >= 0 then return rgcTruckId, rgcTruckAny end
    rgcScan = rgcClock
    rgcTruckId, rgcTruckAny = nil, false
    local okL, list = pcall(store.get, "rgc_fuel", "trucks")
    if not okL or type(list) ~= "string" then return nil, false end
    local best = (tune.truck_m or 10) + 0.001
    for id in string.gmatch(list, "%d+") do
        local okE, e = pcall(store.get, "rgc_fuel", "trk/" .. id)
        if okE and type(e) == "string" then
            local x, y, z, l, seq = string.match(e, "^([%-%d%.]+),([%-%d%.]+),([%-%d%.]+),([%-%d%.]+),(%d+)$")
            if x ~= nil then
                local s = rgcSeen[id]
                if s == nil or s.seq ~= seq then rgcSeen[id] = { seq = seq :: string, at = rgcClock } end
                if rgcClock - rgcSeen[id].at < 3 then
                    rgcTruckAny = true
                    local d = math.sqrt((tonumber(x) - pos.x) ^ 2 + (tonumber(y) - pos.y) ^ 2 + (tonumber(z) - pos.z) ^ 2)
                    if (tonumber(l) or 0) > 5 and d < best then best, rgcTruckId = d, "rgc" .. id end
                end
            end
        end
    end
    return rgcTruckId, rgcTruckAny
end
-- ======================================================================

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
    pumps(dt, arm[1].v, arm[2].v, arm[3].v, slewAsk)
    if grading then arm[1].ram:ask(arm[1].v * pumpF.boom, 1) else arm[1].ram:ask(arm[1].v * pumpF.boom) end
    arm[2].ram:ask(arm[2].v * pumpF.stick)
    arm[3].ram:ask(arm[3].v * pumpF.bucket)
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
local svcExtra = 0 -- extra L/h from an overdue service or worn parts (rgc_service_patch)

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

-- Where to refuel (RGC site set, asphalt_site_pack 1.6): beside an RGC fuel truck that has diesel in its tank (within
-- tune.truck_m), or at the pumps of an RGC fuel station placed with CZ Site Build (within tune.pump_m of its middle).
-- While a fuel station stands on the site and tune.pumps_only is 1, not at a forward station; with none placed, at a
-- forward station as before.
local FUEL_PUMPS, FUEL_TRUCK = "asp_rgc_fuel", "rgc_fuel_truck"
local fuelHasPumps = false
local fuelFromTruck = false
local fuelPumpsSaid: boolean? = nil
local function fuelTruckNear(pos): boolean
    local ok, t, td = pcall(world.nearest, pos, FUEL_TRUCK)
    if not ok or t == nil or type(td) ~= "number" or td > (tune.truck_m or 10) then return false end
    local name = if type(t) == "table" then t.name else t
    if type(name) ~= "string" then return true end
    local okL, l = pcall(function() return store.get("rgc_fuel", "truck/" .. name .. "/l") end)
    local litres = if okL then tonumber(l) else nil
    return litres == nil or litres > 5
end
local function fuelNearPumps(pos): boolean
    fuelFromTruck = fuelTruckNear(pos)
    if fuelFromTruck then return true end
    local okp, p, pd = pcall(world.nearest, pos, FUEL_PUMPS)
    local has = okp and p ~= nil and type(pd) == "number"
    if has ~= fuelPumpsSaid and loader ~= nil and loader.log ~= nil and (tune.fuel_log or 1) >= 0.5 then
        fuelPumpsSaid = has
        pcall(loader.log, if has then string.format("fuel: RGC fuel pumps on the site, %.0f m away", pd) else "fuel: no RGC fuel pumps on the site")
    end
    fuelHasPumps = has
    local atPumps = has and pd <= (tune.pump_m or 12)
    if atPumps or (has and (tune.pumps_only or 1) >= 0.5) then return atPumps end
    return false      -- never at the shop trailer
end

local function fuelAtStation(dt: number): boolean
    if world == nil or world.nearest == nil then
        -- RGC ModLoader: beside a running RGC fuel truck while one is on the site (tune pumps_only), else anywhere
        local t, any = rgcTrucks(fuelBody:position())
        fuelFromTruck = t ~= nil
        if t ~= nil then return true end
        if any and (tune.pumps_only or 1) >= 0.5 then return false end
        return tune.refuel_anywhere_without_loader >= 0.5
    end
    fuelStationCheck -= dt
    if fuelStationCheck <= 0 then
        fuelStationCheck = 0.5
        fuelNearStation = fuelNearPumps(fuelBody:position())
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
    if litres <= 0 and (true) then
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


-- Fuel kept across a respawn. A machine ordered again at the station (or sent back and
-- brought again) comes with a full tank; its level is kept instead, per site and per
-- machine name ("delivered_<item>", "delivered_<item>_2"), in the loader's store, which
-- each player's game keeps (mods\.data\fuel_system.txt). Every game records the synced
-- tank level, but never a fresh full tank; a fill at the station is recorded, full too.
-- Without the loader's extended Luau nothing is kept.
local FUEL_STORE = "fuel_system"
local fuelSiteKey: string? = nil
local fuelOwnName: string? = nil
local fuelOwnWait = 0
local fuelPBody = machine.body("frame")

-- The site, told apart by where its fixed forward stations stand (the loader gives scripts
-- no site name; a station truck drives about, so it is left out).
local function fuelSite(): string?
    if fuelSiteKey ~= nil then return fuelSiteKey end
    if world == nil or world.machines == nil then return nil end
    local ok, list = pcall(world.machines)
    if not ok or type(list) ~= "table" or #list == 0 then return nil end
    local parts = {}
    for _, mm in list do
        local n = if type(mm) == "table" then mm.name else nil
        local p = if type(mm) == "table" then mm.position else nil
        if type(n) == "string" and p ~= nil and string.find(n, "forward_station", 1, true)
            and not string.find(n, "truck", 1, true) then
            table.insert(parts, string.format("%d,%d", math.floor(p.x + 0.5), math.floor(p.z + 0.5)))
        end
    end
    table.sort(parts)
    fuelSiteKey = if #parts > 0 then table.concat(parts, ";", 1, math.min(#parts, 3)) else "site"
    return fuelSiteKey
end

-- This machine's name on the site: the machine nearest its own body.
local function fuelOwn(dt: number): string?
    if fuelOwnName ~= nil then return fuelOwnName end
    fuelOwnWait -= dt
    if fuelOwnWait > 0 or world == nil or world.nearest == nil then return nil end
    fuelOwnWait = 0.5
    local ok, near, dist = pcall(world.nearest, fuelPBody:position())
    local n = if ok and type(near) == "table" then near.name else nil
    if type(n) == "string" and type(dist) == "number" and dist <= 6
        and not string.find(n, "walker", 1, true) then
        fuelOwnName = n
    end
    return fuelOwnName
end

local function fuelKey(dt: number): string?
    if store == nil or store.get == nil then return nil end
    local name = fuelOwn(dt)
    local site = fuelSite()
    if name == nil or site == nil then return nil end
    return string.sub("lvl|" .. site .. "|" .. name, 1, 128)
end

local function fuelKept(dt: number): number?
    local k = fuelKey(dt)
    if k == nil then return nil end
    local ok, v = pcall(store.get, FUEL_STORE, k)
    return if ok and type(v) == "number" then math.clamp(v, 0, tune.tank_l) else nil
end

local function fuelKeep(dt: number, litres: number)
    local k = fuelKey(dt)
    if k == nil or store.set == nil then return end
    pcall(store.set, FUEL_STORE, k, math.floor(litres * 10 + 0.5) / 10)
end

local fuelRestoreWait = 0  -- seconds left to look for a kept level after reading a full tank

local function fuelStep(dt: number)
    if fuelL == nil then
        local l = fuelLitresAt(machine.joint("fuel_level") or FUEL_FULL_DEG)
        fuelL = l
        local p = fuelPct(l)
        fuelWarn = if l <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
        fuelLog(string.format("read %.1f of %d L (%d%%) from the tank hinge", l, tune.tank_l, p))
        if l >= tune.tank_l - 0.5 then fuelRestoreWait = 5 end
    end
    local litres = fuelL :: number
    -- A full tank just read may be a respawn: take the level this machine had, if kept.
    if fuelRestoreWait > 0 then
        fuelRestoreWait -= dt
        local kept = fuelKept(dt)
        if kept ~= nil then
            fuelRestoreWait = 0
            if kept < litres - 0.5 then
                litres = kept
                local p = fuelPct(litres)
                fuelWarn = if litres <= 0 then 0 elseif p <= 10 then 10 elseif p <= 25 then 25 else 100
                fuelLog(string.format("respawned: kept level %.1f L (%d%%) restored", litres, p))
            end
        end
    end
    local engine = machine.running()
    local seated = machine.occupied()

    -- Burn: idle to full by how hard the engine works.
    fuelLph = 0
    local fuelExtra: number = svcExtra
    if (engine or fuelExtra > 0) and litres > 0 then
        local eng = if engine then tune.idle_lph + (tune.full_lph - tune.idle_lph) * machine.load() else 0
        fuelLph = (eng + fuelExtra) * tune.burn_x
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
            machine.toast((if (world == nil or world.nearest == nil) and rgcTruckAny then "Park beside the RGC fuel truck to refuel" elseif fuelHasPumps then "Drive to the RGC fuel pumps or a fuel truck to refuel" else "Buy an RGC fuel tank at the shop to refuel"))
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
-- RGC service intervals and wear parts (rgc_service_patch v3). Two more hidden hinges are kept, synced and saved
-- the way fuel_level is:
--   service_level  engine hours since the last service: -88 deg none, +88 deg twice tune.service_h
--   wear_level     wear on the bucket teeth: -88 deg new, +88 deg worn out (100 %)
-- An engine hour passes every tune.hour_s seconds of running. Wear grows with every engine hour, faster under load:
-- tune.wear_h hours of hard work wear the part out. Past the service interval, or with the part over 75 % worn,
-- the engine burns more fuel. To service: stop, engine OFF, hold Refuel for tune.service_s seconds
--   beside an RGC fuel truck or a service truck  the same work as the workshop
--   at the RGC workshop (asphalt_site_pack)       oil and filters, and a new bucket teeth
--   (with no RGC workshop on the site, the forward station does the workshop's work)
-- The hinges catch up once the engine runs again (rams only move then); the host's render script bills it then.
-- ======================================================================
local svc: any = {
    LABEL = "Big Dig 395", PART = "Bucket teeth",
    MIN = -88, MAX = 88,
    SHOP = "asp_rgc_workshop", TRUCKS = { "rgc_fuel_truck", "service_truck" },
    body = machine.body("frame"),
    h = nil :: number?, w = nil :: number?,
    hold = 0, check = 0, where = "", said = 0, wsaid = 0, pending = false, toldHold = false, toldOff = false,
}
do
    local ok, r = pcall(machine.ram, "service_ram"); svc.ramH = if ok then r else nil
    local ok2, r2 = pcall(machine.ram, "wear_ram"); svc.ramW = if ok2 and svc.PART ~= "" then r2 else nil
end

function svc.log(text: string)
    if (tune.service_log or 1) >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "service " .. svc.LABEL .. ": " .. text)
    end
end

-- to the driver only: the step script runs on the host's game when nobody is in the seat
function svc.note(text: string, level: number)
    if not machine.occupied() then return end
    if loader ~= nil and loader.rgc_note ~= nil then
        pcall(loader.rgc_note, text, level, 7, "RGC SERVICE")
    else
        pcall(machine.toast, text)
    end
end

function svc.span(): number return math.max(1, (tune.service_h or 50) * 2) end
function svc.read(joint: string, full: number): number?
    local ok, d = pcall(machine.joint, joint)
    if not ok or type(d) ~= "number" then return nil end
    return math.clamp((d - svc.MIN) / (svc.MAX - svc.MIN), 0, 1) * full
end
function svc.deg(v: number, full: number): number
    return svc.MIN + (svc.MAX - svc.MIN) * math.clamp(v / full, 0, 1)
end
function svc.drive(ram, joint: string, target: number)
    if ram == nil then return end
    local ok, d = pcall(machine.joint, joint)
    if not ok or type(d) ~= "number" then return end
    local err = target - d
    if math.abs(err) > 0.3 then
        ram:ask(math.clamp(err * 8 / ram:rate(), -1, 1), 1)
    else
        ram:ask(0, 1)
    end
end

svc.pmv, svc.pm, svc.heat, svc.hot, svc.was = machine.value("pm"), nil, 60, false, 0
svc.broken, svc.roll = false, 0
svc.PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
-- the coolant: hot under load, and much hotter with old oil and clogged filters. At 112 C the engine protects itself.
-- And a crash wears the machine
function svc.health(dt: number, engine: boolean, h: number, w: number, due: number): number
    local old = math.clamp((h - due) / due, 0, 1)
    local want = if engine then 82 + (14 + 24 * old) * machine.load() else 20
    svc.heat += (want - svc.heat) * math.min(1, dt / (if engine then 60 else 100))
    if engine and not svc.hot and svc.heat >= 112 then
        svc.hot = true
        svc.note("COOLANT 112 C: engine protection. Service it, fluids are worn out", 2)
    end
    if svc.hot then
        local can = loader ~= nil and loader.fuel_stall ~= nil and tune.heat_stop >= 0.5
        if can and svc.heat >= 95 then pcall(loader.fuel_stall, true) end
        if svc.heat < 95 then
            svc.hot = false
            if can then pcall(loader.fuel_stall, false) end
            svc.note("Engine cooled down. Start it and take it for service", 1)
        end
    end
    local v = math.abs(machine.speed())
    local lost = svc.was - v
    svc.was = if lost > 3 then v else math.max(v, svc.was - 15 * dt)
    if lost > 3 and lost < 40 and svc.ramW ~= nil then
        w = math.min(100, w + lost * tune.crash_wear)
        svc.note(string.format("Hard hit: %.0f%% more wear", lost * tune.crash_wear), 1)
    end
    -- breakdowns: only a machine run past its service, or on worn out parts. A hose goes and the hydraulics are dead until a
    -- truck brings new parts
    if svc.broken then
        w = 100
        for _, r in fuelLock do r:ask(0, 1) end
    elseif engine and tune.breakdowns >= 0.5 and svc.ramW ~= nil then
        svc.roll += dt / tune.hour_s
        if svc.roll >= 0.25 then
            svc.roll = 0
            local risk = tune.break_per_h * 0.25 * (old + math.clamp((w - 80) / 20, 0, 1))
            local s = math.sin(h * 12.9898 + svc.heat * 78.233 + svc.body:position().x * 3.7 + w * 0.731) * 43758.5453
            if s - math.floor(s) < risk then
                svc.broken, w = true, 100
                svc.note("HYDRAULIC HOSE BLOWN: bring a fuel or service truck beside it", 2)
            end
        end
    end
    return w
end

function svc.place(pos): string
    -- without the loader's extended Luau (or on a game build it doesn't support yet) nothing can be found: service
    -- anywhere while stopped, as the fuel does (tune refuel_anywhere_without_loader)
    if world == nil or world.nearest == nil then
        return if (tune.refuel_anywhere_without_loader or 1) >= 0.5 then "workshop" else ""
    end
    local ok, s, sd = pcall(world.nearest, pos, svc.SHOP)
    local hasShop = ok and s ~= nil and type(sd) == "number"
    if hasShop and sd <= (tune.workshop_m or 18) then return "workshop" end
    -- no RGC workshop on the site (or CZ Site Build can't place one): the forward station does its work
    if not hasShop then
        local okf, f, fd = pcall(world.nearest, pos, "forward_station")
        if okf and f ~= nil and type(fd) == "number" and fd <= (tune.station_m or 20) then return "workshop" end
    end
    for _, kind in svc.TRUCKS do
        local ok2, t, td = pcall(world.nearest, pos, kind)
        if ok2 and t ~= nil and type(td) == "number" and td <= (tune.truck_m or 10) then return "truck" end
    end
    return ""
end

function svc.step(dt: number)
    if svc.ramH == nil then return end
    local engine = machine.running()
    if svc.h == nil then
        svc.h = svc.read("service_level", svc.span()) or 0
        svc.w = if svc.ramW ~= nil then (svc.read("wear_level", 100) or 0) else 0
        local due = tune.service_h or 50
        svc.said = if (svc.h :: number) >= due then 2 elseif (svc.h :: number) >= due * 0.9 then 1 else 0
        svc.wsaid = if (svc.w :: number) >= 100 then 2 elseif (svc.w :: number) >= 80 then 1 else 0
    end
    local h, w = svc.h :: number, svc.w :: number
    local due = tune.service_h or 50

    -- engine hours and wear
    if engine then
        local hrs = dt / math.max(1, tune.hour_s or 120)
        h = math.min(h + hrs, svc.span())
        if svc.ramW ~= nil and (tune.wear_h or 0) > 0 then
            local work = math.clamp(machine.load(), 0, 1)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * work) / tune.wear_h, 100)
        end
    end

    -- overdue or worn: more fuel (fed to the fuel script's burn)
    local extra = 0
    if engine then
        local idle = tune.idle_lph or 5
        if h > due then extra += idle * (tune.overdue_x or 0.5) * math.min(1, (h - due) / (due * 0.5) + 0.5) end
        if w > 75 then extra += idle * (tune.worn_x or 0.5) * (w - 75) / 25 end
    end
    svcExtra = extra

    -- warnings
    if h >= due and svc.said < 2 then
        svc.said = 2
        svc.note(string.format("%s service OVERDUE (%.0f h). Burning extra fuel. Stop beside a fuel or service truck and hold Refuel.", svc.LABEL, h), 2)
        svc.log(string.format("overdue at %.1f h", h))
    elseif h >= due * 0.9 and svc.said < 1 then
        svc.said = 1
        svc.note(string.format("%s service due in %.0f h", svc.LABEL, math.max(0, due - h)), 1)
    end
    if svc.ramW ~= nil then
        if w >= 100 and svc.wsaid < 2 then
            svc.wsaid = 2
            svc.note(string.format("%s: %s worn out. Burning extra fuel. Replace them beside a fuel or service truck.", svc.LABEL, svc.PART), 2)
            svc.log(svc.PART .. " worn out")
        elseif w >= 80 and svc.wsaid < 1 then
            svc.wsaid = 1
            svc.note(string.format("%s: %s %.0f%% worn", svc.LABEL, svc.PART, w), 1)
        end
    end

    if svc.pm == nil then
        svc.pm = math.clamp(math.floor(svc.pmv:get() + 0.5) % 10, 0, 3)
        svc.broken = svc.pmv:get() > 6
    end
    w = svc.health(dt, engine, h, w, due)

    -- servicing: stopped, engine off, holding Refuel at a service place
    svc.check -= dt
    if svc.check <= 0 then
        svc.check = 0.5
        svc.where = svc.place(svc.body:position())
    end
    local seated = machine.occupied()
    local still = math.abs(machine.speed()) < 0.3
    local wantW = svc.where ~= "" and svc.ramW ~= nil and w >= (tune.parts_min or 25)
    local wantH = svc.where ~= "" and h >= due * (tune.service_min or 0.5)
    local native = loader ~= nil and loader.fuel_key ~= nil
    local held
    if not engine then
        held = fuelRefuelHeld(false, seated, svc.body:position())
    else
        -- without the loader's engine-off Refuel key, allow it with the engine running instead
        held = not native and seated and machine.lever("refuel") > 0.5
        if native and (wantW or wantH) and still and seated and machine.lever("refuel") > 0.5 and not svc.toldOff then
            svc.toldOff = true
            svc.note("Switch the engine off, then hold Refuel to service " .. svc.LABEL, 1)
        end
    end
    if not (wantW or wantH) then svc.toldOff = false end
    if (wantW or wantH) and still and held then
        if not svc.toldHold then
            svc.toldHold = true
            svc.note(string.format((if wantH then svc.PM[svc.pm] .. " service: " else "") .. "Servicing %s%s... keep holding Refuel (%.0f s)", svc.LABEL,
                if wantW then " and fitting new " .. string.lower(svc.PART) else "", tune.service_s or 8), 0)
        end
        svc.hold += dt
        if svc.hold >= (tune.service_s or 8) then
            svc.hold, svc.toldHold = 0, false
            local doneW = wantW
            svc.log(string.format("serviced at %.1f h%s (%s)", h, if doneW then string.format(", %s replaced at %.0f%%", svc.PART, w) else "", svc.where))
            if wantH then h, svc.pm = 0, (svc.pm + 1) % 4 end
            if doneW then w, svc.broken = 0, false end
            svc.said, svc.wsaid = 0, 0
            svc.pending = true
            svc.note(string.format("%s serviced%s. Start the engine to sign it off.", svc.LABEL,
                if doneW then ", new " .. string.lower(svc.PART) .. " fitted" else ""), 0)
        end
    else
        svc.hold, svc.toldHold = 0, false
    end
    svc.h, svc.w = h, w
    svc.pmv:set(svc.pm + (if svc.broken then 10 else 0))

    -- keep the hinges on the values (the rams only move while the engine runs)
    if engine then
        svc.drive(svc.ramH, "service_level", svc.deg(h, svc.span()))
        svc.drive(svc.ramW, "wear_level", svc.deg(w, 100))
        svc.pending = false
    end
end

local svcOriginalStep = step
function step(dt)
    svcOriginalStep(dt)
    svc.step(dt)
end

-- RGC ModLoader (rgc_ml_patch v1): the clock rgcTrucks judges a truck's updates by
local rgcOriginalStep = step
function step(dt)
    rgcClock += dt
    rgcOriginalStep(dt)
end
