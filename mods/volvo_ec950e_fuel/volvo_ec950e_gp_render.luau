-- Volvo EC950E render script, the item's [scripts] render: what is heard of it from anywhere. render(dt) runs each tick
-- on every game that has the machine, after the physics, and reads only what every game has, so every game hears the
-- same excavator.
--
--   * the bucket on the quick coupler clonks when the boom or the arm jerks (starts and stops, and hitting their ends)
--     and wiggles on the coupler when the bucket curl jerks: the pinned [[klonk]], heard only with something pinned;
--   * the machine coming down on its tracks while it stands clonks the bucket, the mixer's rattle following it;
--   * the engine labours with the hydraulics, the tracks and what the bucket cuts, over the machine's weight.
-- Every figure is read from [tune] each tick, so a change to the item file takes on RELOAD.

local engine = machine.voice("moteur")
-- v28: no [[klonk]] row (this game build rings a klonk only on a pinned bucket), so a silent stand-in
local okKlonk, foundKlonk = pcall(machine.voice, "klonk")
local klonk = if okKlonk and foundKlonk then foundKlonk else { hit = function() end, wiggle = function() end, land = function() end }

-- the boom and the arm clonk the bucket, the curl wiggles it
local RAMS = { machine.ram("boom_ram"), machine.ram("stick_ram"), machine.ram("bucket_ram") }
local JOINTS = { "boom_joint", "stick_joint", "bucket_joint" }
local WEIGHT = (machine.body("frame"):mass() + machine.body("house"):mass() + machine.body("boom"):mass()
	+ machine.body("stick"):mass()) * 9.81
local STANDING = 0.5 -- m/s: under way faster than this a landing is no klonk
local RATE_FLOOR = 2.8647889757 -- a full lever's rate under this (deg/s) is read as this

local seen = { false, false, false }
local was = { 0, 0, 0 }
local rates = { { 0, 0, 0, 0 }, { 0, 0, 0, 0 }, { 0, 0, 0, 0 } }

local function share(x, from, hard)
	return math.clamp((x - from) / math.max(0.01, hard - from), 0, 1)
end

function render(dt)
	local held = machine.stream_held()
	local copy = machine.is_copy()
	local jerks = { 0, 0, 0 }
	for i = 1, 3 do
		local r = rates[i]
		if held then
			r[1], r[2], r[3], r[4] = 0, 0, 0, 0
			seen[i] = false
			was[i] = 0
		else
			local at = if copy then RAMS[i]:stroke() else machine.joint(JOINTS[i])
			r[4], r[3], r[2] = r[3], r[2], r[1]
			r[1] = if seen[i] and dt > 0 then (at - was[i]) / dt else 0
			was[i], seen[i] = at, true
			jerks[i] = math.abs(r[1] - r[4]) / math.max(RATE_FLOOR, RAMS[i]:rate())
		end
	end
	local arm = math.max(jerks[1], jerks[2])
	if arm >= tune.klonk_from then
		pcall(klonk.hit, klonk, share(arm, tune.klonk_from, tune.klonk_hard))
	end
	if jerks[3] >= tune.klonk_from then
		pcall(klonk.wiggle, klonk, share(jerks[3], tune.klonk_from, tune.klonk_hard))   -- a pinned klonk's alone: the grapple machine has none
	end
	for _, e in machine.impacts() do
		if e.kind == "landing" and e.speed >= tune.land_from and math.abs(machine.forward_speed()) <= STANDING then
			pcall(klonk.land, klonk, share(e.speed, tune.land_from, tune.land_hard))
		elseif e.kind == "bang" and e.speed >= tune.land_from then
			pcall(klonk.hit, klonk, share(e.speed, tune.land_from, tune.land_hard))
		end
	end
	-- the engine works with the pump and the tracks, and harder with what the bucket cuts
	local cut = machine.cut_force() / math.max(1, WEIGHT * tune.cut_grip)
	engine:load(math.clamp(math.max(machine.pump_load(), machine.drive_load()) + cut, 0, 1))
end

-- ======================================================================
-- Fuel billing (multiplayer-safe), added after the machine's own render script above,
-- which is unchanged: the render it defines last is wrapped here. With the mod loader's
-- extended Luau on, the host's game watches the synced fuel hinge rise and takes the
-- price of what was added; every game logs what it saw bought when tune.fuel_log is on.
-- It also shows the level near the machine (below).
-- ======================================================================
local FUEL_RLABEL = "Volvo EC950E"
local FUEL_R_EMPTY_DEG, FUEL_R_FULL_DEG = -88, 88
local fuelLast: number? = nil -- litres at the last tick
local fuelLow = 0              -- lowest level since the last bill
local fuelQuiet = 0            -- seconds since the level last rose

local function fuelRLitres(): number
    local s = (machine.joint("fuel_level") - FUEL_R_EMPTY_DEG) / (FUEL_R_FULL_DEG - FUEL_R_EMPTY_DEG)
    return math.clamp(s, 0, 1) * tune.tank_l
end

local function fuelIsHost(): boolean
    return loader ~= nil and loader.is_host ~= nil and world ~= nil and world.add_money ~= nil
        and loader.is_host()
end

local function fuelRLog(text: string)
    if tune.fuel_log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "fuel " .. FUEL_RLABEL .. ": " .. text)
    end
end

local function fuelBill(dt: number)
    local now = fuelRLitres()
    if fuelLast == nil or machine.stream_held() then
        fuelLast, fuelLow, fuelQuiet = now, now, 0
        return
    end
    local rise = now - (fuelLast :: number)
    fuelLast = now
    -- A jump far faster than the pump fills is a reset (a new or respawned machine
    -- standing full, a reload), not fuel bought: start again from here.
    if rise > tune.refuel_lps * 0.5 + 5 then
        fuelLow, fuelQuiet = now, 0
        return
    end
    if rise > 0.01 then fuelQuiet = 0 else fuelQuiet += dt end
    if now < fuelLow then fuelLow = now end
    -- Bill the net rise once filling has paused for a second, ignoring wobble under 2 L.
    local bought = now - fuelLow
    if bought >= 2 and fuelQuiet >= 1 then
        if fuelIsHost() and tune.price_per_l > 0 then
            local cost = math.floor(bought * tune.price_per_l * 100 + 0.5) / 100
            local ok = pcall(world.add_money, -cost)
            fuelRLog(string.format("host billed $%.2f for %.1f L%s", cost, bought, if ok then "" else " (failed)"))
        else
            fuelRLog(string.format("saw %.1f L put in; not the host's game, no charge here", bought))
        end
        fuelLow = now
    end
end

-- The level on screen, first and third person alike, only to the player driving this
-- machine: on the Tracked Jaw HUD's FUEL panel when that is installed, else on the
-- loader's Fuel (L) bar. A render script cannot read the seat, so it asks the loader which
-- machine this player drives (loader.controlled) and which machine this is (the one
-- nearest its own body, looked up every 2 s).
local fuelGaugeBody = machine.body("frame")
local fuelMyName: string? = nil
local fuelNameWait = 0

local function fuelDrivingThis(dt: number): boolean
    if loader == nil or loader.controlled == nil or world == nil or world.nearest == nil then
        return false
    end
    local okc, driving = pcall(loader.controlled)
    if not okc or type(driving) ~= "string" then return false end
    if string.find(driving, "walker", 1, true) then return false end -- on foot
    fuelNameWait -= dt
    -- look again soon while the name does not match, so boarding shows it at once
    if fuelMyName == nil or fuelNameWait <= 0 then
        fuelNameWait = if driving == fuelMyName then 2 else 0.25
        -- world.nearest gives the machine as a table { name, position } and its distance
        local ok, near, dist = pcall(world.nearest, fuelGaugeBody:position())
        local name = if ok and type(near) == "table" then near.name else nil
        if type(name) == "string" and type(dist) == "number" and dist <= tune.fuel_gauge_m
            and not string.find(name, "walker", 1, true) then
            fuelMyName = name
        end
    end
    return driving == fuelMyName
end

local function fuelShowLevel(dt: number)
    if tune.fuel_gauge < 0.5 or not fuelDrivingThis(dt) then return end
    local l = fuelRLitres()
    if loader.tracked_jaw_fuel ~= nil then
        pcall(loader.tracked_jaw_fuel, l / tune.tank_l, l)
    elseif loader.gauge ~= nil then
        pcall(loader.gauge, "volvo_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
    end
end

local fuelOriginalRender = render
function render(dt)
    fuelOriginalRender(dt)
    fuelBill(dt)
    fuelShowLevel(dt)
end
