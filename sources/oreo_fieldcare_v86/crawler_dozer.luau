--!strict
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

-- The crawler dozer's simulation script, the item's [scripts] step: what this dozer does with its blade that is its own and no
-- system of the game's. step(dt) runs once a tick on the game that simulates the dozer, before its rams step and before
-- the physics, and never on a watching game. Everything the game does for every machine stays the game's: the rams'
-- hydraulics, the engine, the tracks in the soil, the grade sticks and the player's controls.
--
-- What it does, each tick:
--   the grade hold's servo: with the hold engaged, the lift (and, locked, the tilt) asked on the edge's error in place
--   of the hand, at the rams' rated rate; the hand or float lets the hold go;
--   float: the lift ram's valve put in its float position, the ground carrying the blade, after lowering a blade floated
--   in the air to its stop until the plate meets the ground; a raise of the blade by hand lets the float switch go;
--   the Z bar: the blade's `level` turn set to what the lift ram is commanded to this tick, so the plate holds its
--   attitude in the hull's frame however the arms lift.
-- A ram this script does not ask in a step takes its row's ask, the hand's, so the dozer drives and digs by hand with
-- this script stopped; only the hold, float and the levelling go with it. Its figures, the hold's gain and release and
-- the float's band at the stop, are the item's [tune] entries, read each step so the tuning shelf's sliders take at once.

local lift = machine.ram("lift_ram")
local tilt = machine.ram("tilt_ram")
local level = machine.axis("blade_mount.level")
local hold = machine.grade("hold")

local LIFT_MIN = lift:range()
-- Lift hinge angle (deg) where the blade edge sits about level with the bottom of the tracks (from the t32224 dump:
-- 0.42 m deep near the -16 stop). Float never lets the blade sink below this. Raise toward 0 if it still digs.
local FLOAT_FLOOR_DEG = -10.5
-- The ground's answer a step late: the game's dozer reads it in its postStep, before the World books the tick's, so on
-- this tick's reading the blade would stop lowering a tick before the dozer's (2026-12-09).
local cutBefore = 0

local follow = machine.ram("ripper_follow")
local carriageAngle = {0.0, -0.6570664, -1.3145212, -1.9723381, -2.6304915, -3.2889567, -3.9477094, -4.6067261, -5.2659835, -5.9254593, -6.5851313, -7.2449779, -7.9049779, -8.5651106, -9.2253554, -9.8856922, -10.5461012, -11.2065629, -11.8670579, -12.5275673, -13.188072, -13.8485535, -14.5089932, -15.1693726, -15.8296736, -16.4898779, -17.1499673, -17.8099238, -18.4697293, -19.1293659, -19.7888154, -20.4480597, -21.1070807, -21.7658603, -22.4243801, -23.0826217, -23.7405667, -24.3981963, -25.0554916, -25.7124338, -26.3690035, -27.0251813, -27.6809475, -28.336282, -28.9911648, -29.6455751, -30.2994921, -30.9528945, -31.6057607, -32.2580687, -32.9097958, -33.5609193, -34.2114157, -34.8612611, -35.510431, -36.1589004, -36.8066437, -37.4536347, -38.0998464, -38.7452513, -39.389821, -40.0335265, -40.6763378, -41.3182242, -41.9591541}
local liftSpacing = 0.7265127577343962

function step(dt: number)
    local stroke = math.clamp(machine.joint("rear_lift") / liftSpacing, 0, #carriageAngle - 1)
    local i = math.min(math.floor(stroke) + 1, #carriageAngle - 1)
    local delta = carriageAngle[i + 1] - carriageAngle[i]
    local target = carriageAngle[i] + delta * (stroke - i + 1)
    local targetRate = machine.joint_speed("rear_lift") * delta / liftSpacing
    local correction = (target - machine.joint("ripper_tilt")) * 12
    follow:ask(math.clamp((targetRate + correction) / 80, -1, 1), 1)

	local cut = cutBefore
	cutBefore = machine.cut_force()
	local handLift = machine.lever("blade_lift")
	local handTilt = machine.lever("blade_tilt")
	-- Any raise of the blade by hand switches float off, as the game's seat drops its Float on a raise of the Lift lever:
	-- the switch's latch is let go for the ticks after, and this tick reads float off already.
	local latched = machine.lever("float") > 0
	if latched and handLift > 0 then
		machine.release("float")
	end
	local floating = latched and handLift <= 0
	-- The hold lets go when the hand takes the lift, or the tilt it has locked, past a tenth of a lever, or float goes on:
	-- under that the servo overrides the hand, so a brushed joystick does not drop it.
	if math.abs(handLift) > tune.hold_release or (hold:locked() and math.abs(handTilt) > tune.hold_release) or floating then
		hold:let_go()
	end
	if floating then
		-- Float only: the blade rides on its own weight. (Before v2 it was driven down to the lift stop while
		-- cut_force read 0, which it does when standing still, so the blade dug 0.4 m in.)
		-- v8: float with a floor. Driving forward, the blade's weight pulled it into the cut deeper each pass, so
		-- below the track plane (FLOAT_FLOOR_DEG on the lift hinge) the ram lifts it back instead of floating.
		-- Above the floor the blade still rides freely over bumps on its own weight.
		local liftDeg = machine.joint("lift")
		if liftDeg < FLOAT_FLOOR_DEG then
			lift:ask(math.clamp((FLOAT_FLOOR_DEG - liftDeg) * 0.5, 0, 1))
		else
			lift:float()
		end
	elseif hold:engaged() then
		-- Grade control drives the valves itself, at their full rated rate whatever the seat's Hydraulic speed.
		lift:ask(math.clamp(tune.hold_gain * hold:error(), -1, 1), 1)
		if hold:locked() then
			tilt:ask(math.clamp(tune.hold_gain * hold:cross_error(), -1, 1), 1)
		end
	end
	-- The Z bar: the pitch linkage turns the plate back by what the arms turn, so the cut angle stays put through a lift.
	-- After the asks above, so it is this tick's stroke and flow the lift ram will be driven to.
	if rgcStop then lift:ask(0, 1) end
	level:set(lift:command())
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
local FUEL_LABEL = "D8 Root Rake"
local FUEL_EMPTY_DEG, FUEL_FULL_DEG = -88, 88
local fuelRam = machine.ram("fuel_ram")
local fuelBody = machine.body("hull")
local fuelLock = {}
for _, n in { "lift_ram", "tilt_ram", "pitch_ram", "ripper_ram" } do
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
    if not fuelNative then return rgcHeldNow == true end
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
            say("Hold F5 longer to pour the can")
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
local fuelPBody = machine.body("hull")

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
        local l = fuelLitresAt(rgcJ("fuel_level") or FUEL_FULL_DEG)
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
    if holding and not fuelWasHolding and seated then
        if litres >= tune.tank_l - 1 then
            machine.toast("Tank full")
        elseif math.abs(machine.speed()) >= 0.5 then
            machine.toast("Stop the machine to refuel")
        elseif not fuelAtStation(dt) and not fuelStalled then
            machine.toast((if (world == nil or world.nearest == nil) and rgcTruckAny then "Park beside the RGC fuel truck to refuel" elseif fuelHasPumps then "Drive to the RGC fuel pumps or a fuel truck to refuel" else "Buy an RGC fuel tank at the shop to refuel"))
            fuelLog("refuel asked away from a forward station")
        end
    end
    fuelWasHolding = holding
    local filling = holding and litres < (if fuelRefuelling then tune.tank_l else tune.tank_l - 1)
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
    fuelRefuelling = filling and litres < tune.tank_l
    litres = fuelStallStep(litres, engine, holding, fuelAtStation(dt), dt, machine.toast)
    fuelL = litres

    -- Move the hinge to the level.
    machine.value("fuel_level_v"):set(fuelDegFor(litres) + 100)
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
            machine.toast(if fuelNative then "Out of fuel: stalled. Hold F5 for the jerry can"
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
        for _, r in fuelLock do pcall(r.ask, r, 0, 1) end
    end
end

-- ======================================================================
-- RGC service intervals and wear parts (rgc_service_patch v3, rgc_workshop_patch v1). Two more hidden hinges are kept, synced and saved
-- the way fuel_level is:
--   service_level  engine hours since the last service: -88 deg none, +88 deg twice tune.service_h
--   wear_level     wear on the edge and ripper tip: -88 deg new, +88 deg worn out (100 %)
-- An engine hour passes every tune.hour_s seconds of running. Wear grows with every engine hour, faster under load:
-- tune.wear_h hours of hard work wear the part out. Past the service interval, or with the part over 75 % worn,
-- the engine burns more fuel. To service: stop, engine OFF, hold Refuel for tune.service_s seconds
--   beside an RGC fuel truck or a service truck  the same work as the workshop
--   at the RGC workshop (asphalt_site_pack)       oil and filters, and a new edge and ripper tip
--   (with no RGC workshop on the site, the forward station does the workshop's work)
-- The hinges catch up once the engine runs again (rams only move then); the host's render script bills it then.
-- ======================================================================
local svc: any = {
    LABEL = "D8 Root Rake", PART = "Rake teeth and ripper tip",
    MIN = -88, MAX = 88,
    SHOP = "asp_rgc_workshop", TRUCKS = { "rgc_fuel_truck", "service_truck" },
    body = machine.body("hull"),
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
        pcall(loader.rgc_note, text, level, 20, "RGC SERVICE")
    else
        pcall(machine.toast, text)
    end
end

function svc.span(): number return math.max(1, (tune.service_h or 50) * 2) end
function svc.read(joint: string, full: number): number?
    local ok, d = pcall(rgcJ, joint)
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
    local want = if engine then 82 + rgcHeat + (14 + 24 * old) * machine.load() else 20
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
        for _, r in fuelLock do pcall(r.ask, r, 0, 1) end
    elseif engine and tune.breakdowns >= 0.5 and svc.ramW ~= nil then
        svc.roll += dt / tune.hour_s
        if svc.roll >= 0.25 then
            svc.roll = 0
            local risk = tune.break_per_h * 0.25 * (old + math.clamp((w - 80) / 20, 0, 1))
            local s = math.sin(h * 12.9898 + svc.heat * 78.233 + svc.body:position().x * 3.7 + w * 0.731) * 43758.5453
            if s - math.floor(s) < risk then
                svc.broken, w = true, 100
                svc.note("HYDRAULIC HOSE BLOWN: bring the service truck, or stop and F6 to patch it", 2)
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
    if hasShop and sd <= (tune.workshop_m or 10) then return "workshop" end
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
    -- respawned: its hours, wear and next service come back in the first half second
    if rgc_stood ~= nil then
        rgc_stood -= dt
        local a, b = rgc_back(dt, svc.body)
        if a == nil and rgc_stood > 0 then return end
        rgc_stood, svc.got = nil, if a ~= nil then { a, b } else nil
    end
    local engine = machine.running()
    if svc.h == nil then
        svc.h = svc.read("service_level", svc.span()) or 0
        svc.w = if svc.ramW ~= nil then (svc.read("wear_level", 100) or 0) else 0
        local due = tune.service_h or 50
        svc.said = if (svc.h :: number) >= due then 2 elseif (svc.h :: number) >= due * 0.9 then 1 else 0
        svc.wsaid = if (svc.w :: number) >= 100 then 2 elseif (svc.w :: number) >= 80 then 1 else 0
    end
    if svc.got ~= nil then
        local more = math.floor(svc.got[2] / 1000)
        svc.h, svc.w, svc.pm, svc.broken = svc.got[1], svc.got[2] % 1000, more % 10, more >= 10
        svc.got = nil
    end
    local h, w = svc.h :: number, svc.w :: number
    local due = tune.service_h or 50

    -- engine hours and wear
    if engine then
        local hrs = dt / math.max(1, tune.hour_s or 120)
        h = math.min(h + hrs, svc.span())
        if svc.ramW ~= nil and (tune.wear_h or 0) > 0 then
            local work = math.clamp(machine.load(), 0, 1)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * work) / tune.wear_h * rgcWear, 100)
            -- tyres and track pads wear with the distance driven as well (rgc_workshop_patch v1): 300 km a set of
            -- tyres, 200 km a set of pads, on top of the engine hours
            if svc.PART == "Tyres" or svc.PART == "Track pads" then
                local okv, v = pcall(machine.speed)
                if okv and type(v) == "number" then
                    w = math.min(w + 100 * math.abs(v) * dt / 1000 / (if svc.PART == "Tyres" then 300 else 200), 100)
                end
            end
        end
    end

    -- overdue or worn: more fuel (fed to the fuel script's burn)
    local extra = tune.idle_lph * rgcMore
    if engine then
        local idle = tune.idle_lph or 5
        if h > due then extra += idle * (tune.overdue_x or 0.5) * math.min(1, (h - due) / (due * 0.5) + 0.5) end
        if w > 75 then extra += idle * (tune.worn_x or 0.5) * (w - 75) / 25 end
    end
    svcExtra = extra

    -- warnings
    if h >= due and svc.said < 2 then
        svc.said = 2
        svc.note(string.format("%s service OVERDUE (%.0f h). Burning extra fuel. Stop beside a fuel or service truck and hold F6.", svc.LABEL, h), 2)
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
    held = rgcSvcNow == true
    if not (wantW or wantH) then svc.toldOff = false end
    if rgc_care(dt, engine, svc.broken, w, math.clamp((h - due) / due, 0, 1), svc.hot, svc.heat, held, wantW or wantH, svc.note) then svc.broken, w, svc.wsaid = false, 97, 1 end
    if (wantW or wantH) and still and held then
        if not svc.toldHold then
            svc.toldHold = true
            svc.note(string.format((if wantH then svc.PM[svc.pm] .. " service: " else "") .. "Servicing %s%s... keep holding F6 (%.0f s)", svc.LABEL,
                if wantW then " and fitting new " .. string.lower(svc.PART) else "", (tune.service_s or 8) * (if svc.where == "workshop" then 0.5 else 1)), 0)
        end
        svc.hold += dt
        if svc.hold >= (tune.service_s or 8) * (if svc.where == "workshop" then 0.5 else 1) then
            svc.hold, svc.toldHold = 0, false
            local doneW = wantW
            svc.log(string.format("serviced at %.1f h%s (%s)", h, if doneW then string.format(", %s replaced at %.0f%%", svc.PART, w) else "", svc.where))
            if wantH then h, svc.pm = 0, (svc.pm + 1) % 4 end
            if doneW then w, svc.broken = 0, false end
rgc_cared(doneW)
            svc.said, svc.wsaid = 0, 0
            svc.pending = true
            svc.note(string.format("%s serviced%s.", svc.LABEL,
                if doneW then ", new " .. string.lower(svc.PART) .. " fitted" else ""), 0)
        end
    else
        svc.hold, svc.toldHold = 0, false
    end
    svc.h, svc.w = h, w
    svc.pmv:set(svc.pm + (if svc.broken then 10 else 0))
    rgc_back(dt, svc.body, h, w + 1000 * svc.pm + (if svc.broken then 10000 else 0) + 0.001, svc.broken)
    machine.value("service_level_v"):set(svc.deg(h, svc.span()) + 100)
    if svc.ramW ~= nil then machine.value("wear_level_v"):set(svc.deg(w, 100) + 100) end

    -- keep the hinges on the values (the rams only move while the engine runs)
    if engine then
        svc.drive(svc.ramH, "service_level", svc.deg(h, svc.span()))
        svc.drive(svc.ramW, "wear_level", svc.deg(w, 100))
        svc.pending = false
    end
end

-- RGC (29 Dec): fuel, hours and wear are kept in values too, so they hold with the engine off. 0: not set yet, the hinge has it
function rgcJ(n)
    local v = machine.value(n .. "_v"):get()
    if v > 0.5 then return v - 100 end
    return machine.joint(n)
end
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
        local h, w = (rgcJ("service_level") + 88) / 176 * tune.service_h * 2, math.clamp((rgcJ("wear_level") + 88) / 1.76, 0, 100)
        local d = machine.value("pm"):get()
        local k = math.floor(d + 0.5) % 10 + (if d > 6 then 10 else 0)
        return { "D8 root rake", "Rake and ripper tip", 0, h, w, k, tune.service_h, tune.idle_lph, tune.full_lph, tune.burn_x, tune.service_price, tune.parts_price }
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

local svcOriginalStep = step
function step(dt)
    rgcHeldNow, rgcSvcNow = rgc_held(dt, fuelBody, machine.occupied() and machine.lever("refuel") > 0.5, machine.occupied() and machine.lever("rgc_service") > 0.5, fuelL or 0, rgc_read)
    svcOriginalStep(dt)
    svc.step(dt)
rgcStop = svc.broken or (fuelL or 1) <= 0
machine.value("fuel_lock"):set(math.max(if (fuelL or 1) <= 0 then 1 else rgcDrag, machine.lever("brake")))
end

-- RGC ModLoader (rgc_ml_patch v1): the clock rgcTrucks judges a truck's updates by
local rgcOriginalStep = step
function step(dt)
    rgcClock += dt
    rgcOriginalStep(dt)
end

function start(how)
    rgc_stood = if how == "stood" then 3 else nil
end
