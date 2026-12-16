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
-- The ground's answer a step late: the game's dozer reads it in its postStep, before the World books the tick's, so on
-- this tick's reading the blade would stop lowering a tick before the dozer's (2026-12-09).
local cutBefore = 0

-- Big Dig: a held key reads a steady half lever on a mod machine; ramp it to a full lever over 0.3 s as
-- the game's own machines do with a held key. A stick or a pad, which reads anything else, passes.
local KEY_RAMP_S = 0.3
local keyState = {}
local function keyed(name: string, dt: number): number
	local v = machine.lever(name)
	local st = keyState[name]
	if st == nil then st = { t = 0 }; keyState[name] = st end
	if math.abs(math.abs(v) - 0.5) < 0.002 then
		st.t = math.min(st.t + dt, KEY_RAMP_S)
		return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
	end
	st.t = 0
	return v
end
local pitch = machine.ram("pitch_ram")

function step(dt: number)
	local cut = cutBefore
	cutBefore = machine.cut_force()
	local handLift = keyed("blade_lift", dt)
	local handTilt = keyed("blade_tilt", dt)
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
		-- A real float valve lets the blade down on its own weight. One switched to float in the air is driven down
		-- at the lever's rate first, so it reaches the ground rather than dropping onto it.
		if cut <= 0 and machine.joint("lift") > LIFT_MIN + tune.float_at_stop_deg then
			lift:ask(-1)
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
	if not floating and not hold:engaged() then
		lift:ask(handLift)
	end
	if not (hold:engaged() and hold:locked()) then
		tilt:ask(handTilt)
	end
	pitch:ask(keyed("blade_pitch", dt))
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
local FUEL_LABEL = "Big Dig D11"
local FUEL_EMPTY_DEG, FUEL_FULL_DEG = -88, 88
local fuelRam = machine.ram("fuel_ram")
local fuelBody = machine.body("hull")
local fuelLock = {}
for _, n in { "lift_ram", "tilt_ram", "pitch_ram" } do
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
