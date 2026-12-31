--!strict
-- RGC (29 Dec): fuel, hours and wear come from values, once they have settled on this game; till then from the hinges
local rgcLevels: any = {}
local function rgcJr(n)
    local v, now, s = machine.value(n .. "_v"):get(), machine.time(), rgcLevels[n]
    if s == nil then s = { v = v, t = now } rgcLevels[n] = s end
    if s.ok and v <= 0.5 then
        if s.v > 0.5 then s.had, s.gone = s.v, now end
        s.v = v
        if now - s.gone < 3 then return s.had - 100 end
    end
    if math.abs(v - s.v) > 1.5 then s.t = now end
    s.v = v
    if v > 0.5 and (s.ok or now - s.t > 0.5) then
        if not s.ok then s.ok, s.new = true, true end
        return v - 100
    end
    return machine.joint(n)
end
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

-- The crawler dozer's render script, the item's [scripts] render: what is heard of it from anywhere. render(dt) runs once
-- a tick on every game that has the dozer, its driver's and every watching game's, after the physics, in a Luau state of
-- its own that reads none of the step script's variables. It reads only what every game has, so every game hears the
-- same dozer. The cab's levers, pedals and needle are not here: they are seen only from the cab, and the cab script
-- moves them on the one game whose eye is there.
--
-- The mixer plays the dozer's voices, its engine, pump, tracks, klonks and horn, from the item's voice rows. What is this
-- dozer's own is told it here: how hard the engine is heard to work, the drive's load and what the blade cuts; and when
-- the blade klonks on its pins, a ram stopping or turning back, or the chassis landing while it stands. Every figure is
-- read from [tune] each tick, so the tuning shelf's sliders take at once.

local engine = machine.voice("engine_voice")
local klonk = machine.voice("klonk")
local hull = machine.body("hull")

-- The rams the klonk listens to, lift, pitch, angle and tilt, as Dozer::postStep reads them.
local RAMS = {machine.ram("lift_ram"), machine.ram("pitch_ram"), machine.ram("tilt_ram")}
-- (RGC) The ripper too: its shank klonks on the pins when the ram stops it hard, in the ground or at a stop.
table.insert(RAMS, machine.ram("ripper_ram"))
-- The hull's weight, which the cut is heard against on the tracks' grip.
local WEIGHT = hull:mass() * 9.81
-- Under way faster than this, m/s, a landing is the tracks' and not a klonk (the mixer's 0.5).
local STANDING = 0.5
-- A full lever's rate under this, degrees a second, is read as this (0.05 rad/s).
local RATE_FLOOR = 2.8647889757

-- Each ram's stroke last tick and its last four rates, newest first: a stop is the rate lost over three ticks.
local seen = {false, false, false, false}
local was = {0, 0, 0, 0}
local rates = {{0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}}

local function share(x: number, from: number, hard: number): number
	return math.clamp((x - from) / math.max(0.01, hard - from), 0, 1)
end

local ufX, ufZ = -3.500000000, 1.580000000
local urX, urZ = -4.713569341, 2.370031299
local lfX, lfZ = -3.515000000, 0.840000000
local lrX, lrZ = -4.727639973, 1.550091047
local bX, bZ = -4.473655756, 2.022840471
local rX, rZ = -3.943430937, 1.278031885

local lower = machine.part("rip_llink")
local barrel = machine.part("rip_barrel")
local rod = machine.part("rip_rod")
local function rotate(x, z, angle)
    local sn, cs = math.sin(angle), math.cos(angle)
    return cs*x - sn*z, sn*x + cs*z
end
local function angleDelta(x, z, refX, refZ)
    return math.atan2(refX*z - refZ*x, refX*x + refZ*z)
end

function render(dt: number)
    local liftAngle = math.rad(machine.joint("rear_lift"))
    local carriage = liftAngle + math.rad(machine.joint("ripper_tilt"))
    local ux,uz = rotate(urX-ufX,urZ-ufZ,liftAngle)
    ux += ufX
    uz += ufZ
    local lx,lz = rotate(lrX-urX,lrZ-urZ,carriage)
    local lowerAngle = angleDelta(lx+ux-lfX,lz+uz-lfZ,lrX-lfX,lrZ-lfZ)
    local bx,bz = rotate(bX-urX,bZ-urZ,carriage)
    local rx,rz = rotate(rX-lfX,rZ-lfZ,lowerAngle)
    local barrelAngle = angleDelta(rx+lfX-bx-ux,rz+lfZ-bz-uz,rX-bX,rZ-bZ)
    lower:turn(math.deg(lowerAngle))
    barrel:turn(math.deg(barrelAngle-carriage))
    rod:turn(math.deg(barrelAngle-lowerAngle))

	-- Each ram's rate a tick off its stroke, and the hardest stop among them over its full lever's rate: a stop rings
	-- the blade on its pins, a start does not. A watching game whose stream held this tick starts the rates again, so
	-- the next sample's jump is not heard as a stop.
	local held = machine.stream_held()
	local stop = 0
	for i, ram in RAMS do
		local r = rates[i]
		if held then
			r[1], r[2], r[3], r[4] = 0, 0, 0, 0
			seen[i] = false
			was[i] = 0
		else
			local at = ram:stroke()
			r[4], r[3], r[2] = r[3], r[2], r[1]
			r[1] = if seen[i] then (at - was[i]) / dt else 0
			was[i], seen[i] = at, true
			local slowed = math.abs(r[1]) < math.abs(r[4]) or r[1] * r[4] < 0
			if slowed then
				stop = math.max(stop, math.abs(r[1] - r[4]) / math.max(RATE_FLOOR, ram:rate()))
			end
		end
	end
	if stop >= tune.klonk_from then
		klonk:hit(share(stop, tune.klonk_from, tune.klonk_hard))
	end
	-- The chassis coming down on its tracks while it stands: its own klonk, which the mixer follows with the blade's
	-- rattle on the bounce.
	for _, e in machine.impacts() do
		if e.kind == "landing" and e.speed >= tune.land_from and math.abs(machine.forward_speed()) <= STANDING then
			klonk:land(share(e.speed, tune.land_from, tune.land_hard))
		end
	end
	-- The engine labours with the drive and with what the blade cuts, over the hull's weight on the tracks' grip: a
	-- heavy cut is heard even standing.
	-- (RGC) and with the ripper: the shank down past the ground line and the machine moving is the engine pulling it
	-- through, heard as load on top of the blade's.
	local ripDepth = math.clamp((machine.joint("rear_lift") - tune.rip_from_deg) / math.max(1, tune.rip_full_deg - tune.rip_from_deg), 0, 1)
	local ripping = ripDepth * math.clamp(math.abs(machine.forward_speed()) / 0.8, 0, 1) * tune.rip_load
	engine:load(math.clamp(machine.drive_load() + machine.cut_force() / math.max(1, WEIGHT * tune.cut_grip) + ripping, 0, 1))
end

-- ======================================================================
-- Fuel billing (multiplayer-safe), added after the machine's own render script above,
-- which is unchanged: the render it defines last is wrapped here. With the mod loader's
-- extended Luau on, the host's game watches the synced fuel hinge rise and takes the
-- price of what was added; every game logs what it saw bought when tune.fuel_log is on.
-- It also shows the level near the machine (below).
-- ======================================================================
local FUEL_RLABEL = "D8 Root Rake"
local FUEL_R_EMPTY_DEG, FUEL_R_FULL_DEG = -88, 88
local fuelLast: number? = nil -- litres at the last tick
local fuelLow = 0              -- lowest level since the last bill
local fuelQuiet = 0            -- seconds since the level last rose

local function fuelRLitres(): number
    local s = (rgcJr("fuel_level") - FUEL_R_EMPTY_DEG) / (FUEL_R_FULL_DEG - FUEL_R_EMPTY_DEG)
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

local fuelBilledNow = false    -- a fill was just billed: record it, full too
local fuelKeptLast: number? = nil
local fuelKeepWait = 0

-- The RGC fuel log (RGC site set, asphalt_site_pack 1.6): every fill this game sees, added up for this machine and for
-- the site in the loader's store under "rgc_fuel" (shared by every fuel-system machine on this game), a line in
-- modloader.log ("RGC FUEL LOG"), and a note on the RGC tablet with tune.fuel_log on. A fill beside an RGC fuel truck is
-- the truck's diesel, already paid for at the pumps: it is not billed again, and the truck is told what it gave.
local fuelTruckBody = machine.body("hull")
local function fuelTruckBeside(): string?
    if world == nil or world.nearest == nil then return (rgcTrucks(fuelTruckBody:position())) end
    local ok, t, td = pcall(world.nearest, fuelTruckBody:position(), "rgc_fuel_truck")
    if not ok or t == nil or type(td) ~= "number" or td > (tune.truck_m or 12) then return nil end
    local name = if type(t) == "table" then t.name else t
    if type(name) ~= "string" then return "fuel truck" end
    if store ~= nil and store.get ~= nil then
        local ok, has = pcall(store.get, "rgc_fuel", "truck/" .. name .. "/l")
        if ok and (tonumber(has) or 99) <= 5 then return nil end          -- an empty truck: it came from the tanks
    end
    return name
end
local function fuelBook(litres: number, truck: string?)
    local cost = if truck ~= nil then 0 else litres * tune.price_per_l
    local mine, mineC, site, siteC, fills = litres, cost, litres, cost, 1
    local okS, st = pcall(function() return store end)
    if okS and st ~= nil and st.get ~= nil and st.set ~= nil then
        local function num(k: string): number
            local ok, v = pcall(st.get, "rgc_fuel", k)
            return (if ok then tonumber(v) else nil) or 0
        end
        if truck ~= nil then pcall(st.set, "rgc_fuel", "truck/" .. truck .. "/given", num("truck/" .. truck .. "/given") + litres) end
        mine = num(FUEL_RLABEL .. "/l") + litres; mineC = num(FUEL_RLABEL .. "/$") + cost
        if truck == nil then
            site = num("site/l") + litres; siteC = num("site/$") + cost; fills = num("site/fills") + 1
            pcall(st.set, "rgc_fuel", "site/l", site); pcall(st.set, "rgc_fuel", "site/$", siteC); pcall(st.set, "rgc_fuel", "site/fills", fills)
        else
            site = num("site/l"); siteC = num("site/$"); fills = num("site/fills")
        end
        pcall(st.set, "rgc_fuel", FUEL_RLABEL .. "/l", mine); pcall(st.set, "rgc_fuel", FUEL_RLABEL .. "/$", mineC)
        pcall(st.set, "rgc_fuel", "last", string.format("%s +%.0f L $%.2f%s", FUEL_RLABEL, litres, cost, if truck ~= nil then " (fuel truck)" else ""))
    end
    local from = if truck ~= nil then " from the fuel truck" else ""
    if loader ~= nil and loader.log ~= nil then
        pcall(loader.log, string.format("RGC FUEL LOG | %s | +%.1f L%s | $%.2f | %s so far %.0f L $%.2f | site %.0f L $%.2f in %d fills",
            FUEL_RLABEL, litres, from, cost, FUEL_RLABEL, mine, mineC, site, siteC, fills))
    end
    if tune.fuel_log >= 0.5 and loader ~= nil and loader.rgc_note ~= nil then
        pcall(loader.rgc_note, string.format("%s +%.0f L%s  |  site %.0f L, $%.2f (%d fills)", FUEL_RLABEL, litres, from, site, siteC, fills), 0, 7, "RGC FUEL LOG")
    end
end

local fuelSrc: any = nil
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
    -- where it is from is looked at when it starts going in; from a truck it is booked as it goes, so a truck cannot give more than it has
    if rise > 0.01 then
        if fuelSrc == nil then fuelSrc = fuelTruckBeside() or false end
        fuelQuiet = 0
    else
        fuelQuiet += dt
    end
    if now < fuelLow then fuelLow = now end
    -- Bill the net rise once filling has paused for a second, ignoring wobble under 2 L.
    local bought = now - fuelLow
    if bought >= 2 and (fuelQuiet >= 1 or fuelSrc and bought >= 25) then
        local fuelTruck: string? = if fuelSrc then fuelSrc else nil
        fuelSrc = nil
        if fuelTruck ~= nil then
            fuelRLog(string.format("took %.1f L from the fuel truck %s (paid for at the pumps)", bought, fuelTruck))
        elseif fuelIsHost() and tune.price_per_l > 0 then
            local cost = math.floor(bought * tune.price_per_l * 100 + 0.5) / 100
            local ok = pcall(world.add_money, -cost)
            fuelRLog(string.format("host billed $%.2f for %.1f L%s", cost, bought, if ok then "" else " (failed)"))
        else
            fuelRLog(string.format("saw %.1f L put in; not the host's game, no charge here", bought))
        end
        fuelBook(bought, fuelTruck)
        fuelLow = now
        fuelBilledNow = true
    end
end

-- Record the synced level every 2 s when it moved: below full, or just filled.
local function fuelRecord(dt: number)
    fuelKeepWait -= dt
    if fuelKeepWait > 0 and not fuelBilledNow then return end
    fuelKeepWait = 2
    local h = fuelRLitres()
    if fuelBilledNow or h < tune.tank_l - 0.5 then
        if fuelKeptLast == nil or math.abs(h - (fuelKeptLast :: number)) >= 0.5 or fuelBilledNow then
            fuelKeep(dt, h)
            fuelKeptLast = h
        end
    end
    fuelBilledNow = false
end

-- The level on screen, first and third person alike, only to the player driving this
-- machine: on the Tracked Jaw HUD's FUEL panel when that is installed, else on the
-- loader's Fuel (L) bar. A render script cannot read the seat, so it asks the loader which
-- machine this player drives (loader.controlled) and which machine this is (the one
-- nearest its own body, looked up every 2 s).
local fuelGaugeBody = machine.body("hull")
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
    -- a respawned machine stands full until its engine runs: show what it really holds
    if l >= tune.tank_l - 0.5 then
        local kept = fuelKept(dt)
        if kept ~= nil and kept < l - 0.5 then l = kept end
    end
    if loader.tracked_jaw_fuel ~= nil then
        pcall(rgc_diagnostics and rgc_diagnostics.fuel or loader.tracked_jaw_fuel, l / tune.tank_l, l)
    elseif loader.gauge ~= nil then
        pcall(loader.gauge, "d8_dozer_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
    end
end

local fuelOriginalRender = render
function render(dt)
    fuelOriginalRender(dt)
    fuelBill(dt)
    fuelRecord(dt)
    fuelShowLevel(dt)
end

-- ======================================================================
-- RGC service log (rgc_service_patch v3). On every game: when the service_level hinge drops back the machine was
-- serviced, and when wear_level drops its edge and ripper tip were replaced. The host's game charges tune.service_price for
-- a service and tune.parts_price for a full set of parts (less for part-worn ones). Every game keeps totals in the
-- store "rgc_service": <label>/services, <label>/$, site/services, site/$.
-- ======================================================================
local svcR: any = {
    LABEL = "D8 Root Rake", PART = "Rake teeth and ripper tip", STORE = "rgc_service",
    MIN = -88, MAX = 88,
    joints = { "service_level", "wear_level" },
    last = {} :: { [string]: number }, hi = {} :: { [string]: number }, quiet = {} :: { [string]: number },
}

function svcR.deg(j: string): number?
    local ok, d = pcall(rgcJr, j)
    return if ok and type(d) == "number" then d else nil
end

function svcR.isHost(): boolean
    return loader ~= nil and loader.is_host ~= nil and world ~= nil and world.add_money ~= nil and loader.is_host()
end

function svcR.add(key: string, v: number): number
    if store == nil or store.get == nil or store.set == nil then return v end
    local ok, old = pcall(store.get, svcR.STORE, key)
    local n = (if ok then tonumber(old) else nil) or 0
    n += v
    pcall(store.set, svcR.STORE, key, n)
    return n
end

function svcR.book(j: string, dropDeg: number)
    local share = dropDeg / (svcR.MAX - svcR.MIN)
    local cost, what
    if j == "service_level" then
        -- the maintenance just done: PM2 and PM4 are bigger jobs
        local k = (math.floor(machine.value("pm"):get() + 0.5) % 10 + 3) % 4
        cost = math.floor(tune.service_price * (if k == 1 then 1.6 elseif k == 3 then 2.5 else 1) + 0.5)
        what = string.format("service (oil and filters, %.0f h)", share * 2 * (tune.service_h or 50))
    else
        cost = math.floor((tune.parts_price or 0) * math.clamp(share, 0, 1) + 0.5) + rgc_towed()
        what = string.format("%s (%.0f%% worn)", string.lower(svcR.PART), share * 100)
    end
    if svcR.washed() and cost > 0 then cost = math.floor(cost * 0.75 + 0.5); what ..= ", washed first: 25% off" end
    local billed = ""
    if svcR.isHost() and cost > 0 then
        local ok = pcall(world.add_money, -cost)
        billed = if ok then " billed" else " (billing failed)"
    end
    local n = svcR.add(svcR.LABEL .. "/" .. (if j == "service_level" then "services" else "parts"), 1)
    local mine = svcR.add(svcR.LABEL .. "/$", cost)
    local site = svcR.add("site/$", cost)
    local fills = svcR.add("site/services", 1)
    local line = string.format("%s | %s | $%d%s | %s total $%.0f (%d) | site $%.0f (%d jobs)",
        svcR.LABEL, what, cost, billed, svcR.LABEL, mine, n, site, fills)
    if (tune.service_log or 1) >= 0.5 and loader ~= nil then
        if loader.log ~= nil then pcall(loader.log, "RGC SERVICE LOG | " .. line) end
    end
end

-- ======================================================================
-- RGC workshop link (rgc_workshop_patch v1). On every game: stopped on the RGC wash bay for 4 s, the machine is washed,
-- and a service or new parts within 10 minutes after cost 25% less; and every 2 s what it is due goes to the store
-- "rgc_board" on this game, for the RGC workshop's service board.
-- ======================================================================
svcR.t, svcR.washHold, svcR.washWait, svcR.boardWait, svcR.seq = 0, 0, 0, 0, 0
function svcR.pos()
    if svcR.b == nil then
        svcR.b = false
        for _, n in { "tractor", "chassis", "frame", "hull", "base", "rear", "body", "house", "front", "main" } do
            local ok, b = pcall(machine.body, n)
            if ok and b ~= nil then svcR.b = b; break end
        end
    end
    if not svcR.b then return nil end
    local ok, p = pcall(function() return svcR.b:position() end)
    return if ok then p else nil
end
function svcR.washed(): boolean return svcR.washAt ~= nil and svcR.t - svcR.washAt <= 600 end
function svcR.extra(dt: number)
    svcR.t += dt
    local p = svcR.pos()
    if p == nil or world == nil or world.nearest == nil then return end
    -- the wash bay
    local moved = 0
    if svcR.lastP ~= nil and dt > 0 then moved = math.sqrt((p.x - svcR.lastP.x) ^ 2 + (p.z - svcR.lastP.z) ^ 2) / dt end
    svcR.lastP = p
    svcR.washWait -= dt
    if svcR.washWait <= 0 then
        svcR.washWait = 0.5
        local ok, w, d = pcall(world.nearest, p, "asp_rgc_wash")
        svcR.atWash = ok and w ~= nil and type(d) == "number" and d <= 7
    end
    if svcR.atWash and moved < 0.3 then
        svcR.washHold += dt
        if svcR.washHold >= 4 and (svcR.washAt == nil or svcR.t - svcR.washAt > 60) then
            svcR.washAt = svcR.t
            local mine = false
            if loader ~= nil and loader.controlled ~= nil and svcR.key ~= nil then
                local okc, c = pcall(loader.controlled); mine = okc and c == svcR.key
            end
            if mine and loader.rgc_note ~= nil then
                pcall(loader.rgc_note, svcR.LABEL .. " washed. Service it at the RGC workshop within 10 minutes: 25% off.", 0, 20, "RGC WASH BAY")
            end
            if (tune.service_log or 1) >= 0.5 and loader ~= nil and loader.log ~= nil then
                pcall(loader.log, "RGC SERVICE LOG | " .. svcR.LABEL .. " | washed at the wash bay")
            end
        end
    else
        svcR.washHold = 0
    end
    -- the service board
    svcR.boardWait -= dt
    if svcR.boardWait > 0 or store == nil or store.get == nil or store.set == nil then return end
    svcR.boardWait = 2
    if svcR.key == nil then
        local ok, m, d = pcall(world.nearest, p, "")
        svcR.key = if ok and type(m) == "table" and type(m.name) == "string" and type(d) == "number" and d < 4 then m.name else svcR.LABEL
    end
    local dh, dw = svcR.deg("service_level"), svcR.deg("wear_level")
    if dh == nil then return end
    local span = svcR.MAX - svcR.MIN
    local h = math.clamp((dh - svcR.MIN) / span, 0, 1) * 2 * (tune.service_h or 50)
    local w = if dw ~= nil and svcR.PART ~= "" then string.format("%.0f", math.clamp((dw - svcR.MIN) / span, 0, 1) * 100) else "-"
    svcR.seq = (svcR.seq + 1) % 1000
    pcall(store.set, "rgc_board", svcR.key, string.format("%s;%.1f;%d;%s;%s;%.1f;%.1f;%d;%d", svcR.LABEL, h,
        math.floor((tune.service_h or 50) + 0.5), w, svcR.PART, p.x, p.z, if svcR.washed() then 1 else 0, svcR.seq))
    local okl, list = pcall(store.get, "rgc_board", "list")
    list = if okl and type(list) == "string" then list else ""
    if not string.find("," .. list .. ",", "," .. svcR.key .. ",", 1, true) then
        pcall(store.set, "rgc_board", "list", if list == "" then svcR.key else list .. "," .. svcR.key)
    end
end

function svcR.watch(dt: number)
    svcR.extra(dt)
    for _, j in svcR.joints do
        local d = svcR.deg(j)
        if d ~= nil then
            if svcR.last[j] == nil or machine.stream_held() or rgcLevels[j] ~= nil and rgcLevels[j].new then
                if rgcLevels[j] ~= nil then rgcLevels[j].new = false end
                svcR.last[j], svcR.hi[j], svcR.quiet[j] = d, d, 0
            else
                if d < svcR.last[j] - 0.05 then svcR.quiet[j] = 0 else svcR.quiet[j] += dt end
                svcR.last[j] = d
                if d > svcR.hi[j] then svcR.hi[j] = d end
                -- once it has stopped falling for a second, a drop of 8 deg or more was a service
                if svcR.quiet[j] >= 1 then
                    if svcR.hi[j] - d >= 8 then svcR.book(j, svcR.hi[j] - d) end
                    svcR.hi[j] = d
                end
            end
        end
    end
end

local svcOriginalRender = render
function render(dt)
    svcOriginalRender(dt)
    svcR.watch(dt)
end

-- RGC ModLoader (rgc_ml_patch v1): the clock rgcTrucks judges a truck's updates by
local rgcOriginalRender = render
function render(dt)
    rgcClock += dt
    rgcOriginalRender(dt)
end

-- ======================================================================
-- Low fuel sounds (rgc_tanks_patch v3)
-- ======================================================================
do
    -- running low: a cab beep for the driver under a tenth of a tank, faster under a twentieth; and for everyone near, the
    -- engine coughing through its last half minute of fuel
    local beep, cough = machine.voice("fuel_beep"), machine.voice("fuel_cough")
    local beep_t = 0
    local function low_sounds(dt: number, litres: number, mine: boolean)
        local on = machine.running() and litres > 0
        local share = litres / tune.tank_l
        local beeping = false
        if on and mine and share <= 0.1 then
            beep_t += dt
            beeping = beep_t % (if share <= 0.05 then 6 else 20) < 0.5
        else
            beep_t = 0
        end
        beep:play(if beeping then 1 else 0)
        cough:play(if on and litres < tune.full_lph * tune.burn_x / 3600 * 25 then 1 else 0)
    end

    local before = render
    function render(dt)
        before(dt)
        low_sounds(dt, fuelRLitres(), fuelDrivingThis(0))
    end
end
-- RGC field care (30 Dec): the smoke of a machine that needs care, on every player's game, and the tow fee for the host's bill
function rgc_smoke_new()
local b, v = machine.body("hull"), machine.value("care")
local before = render
local was, clear, last, calm = 0, 0, -9, 0
function rgc_towed(): number
local n = was
was = 0
return n * 250
end
function render(dt)
before(dt)
local x = v:get()
calm = if math.abs(x - last) < 0.05 then calm + dt else 0
last = x
local i = math.floor(x * 5 + 0.5) - 1
if calm < 0.3 or i < 0 then return end
if i // 4 % 3 > 0 then was, clear = i // 4 % 3, 4 elseif was > 0 then
clear -= dt
if clear <= 0 then was = 0 end
end
local r = rgc_diagnostics
if i % 4 > 0 and r ~= nil and r.smoke ~= nil then
local q = b:position() - b:right() * (-0.5) + b:up() * 2.4 + b:forward() * 0.9
pcall(r.smoke, q.x, q.y, q.z, i % 4)
end
end
end
rgc_smoke_new()
