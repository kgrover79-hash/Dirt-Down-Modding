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
-- Experimental visual Z-bar linkage. No physics bodies or joint limits changed.
local SZ,SY=3.47000000,0.76000000
local KZ,KY=4.45000000,-0.17000000
local BZ,BY=4.57000000,-0.56000000
local L,M=1.12294256,1.26019840
local REST=-1.81361517
local BRANCH=-1
local rocker=nil
function render(dt)
 if rocker==nil then rocker=machine.part("tilt_rocker") end
 if rocker==nil then return end
 local a=math.rad(machine.joint("curl_joint"))
 local c,s=math.cos(a),math.sin(a)
 local dz,dy=KZ-BZ,KY-BY
 local z,y=BZ+dz*c-dy*s-SZ,BY+dz*s+dy*c-SY
 local d=math.sqrt(z*z+y*y)
 if d<0.0001 then return end
 local m=(L*L-M*M+d*d)/(2*d)
 local h=BRANCH*math.sqrt(math.max(0,L*L-m*m))
 local jz,jy=(m*z-h*y)/d,(m*y+h*z)/d
 local delta=(math.deg(math.atan2(jy,jz)-REST)+180)%360-180
 rocker:turn(-delta)
end


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: rotating beacons. The reflector strips inside each amber beacon spin while the engine runs
-- (always, if this game does not report revs to the render script).
local bd_beacons = {}
for i = 1, 4 do local ok, p = pcall(machine.part, "beacon_rot_" .. i) if ok and p then table.insert(bd_beacons, p) end end
local bd_angle = 0
local function bd_spin(dt)
	local ok, rpm = pcall(machine.rpm)
	local on = (not ok) or type(rpm) ~= "number" or rpm > 100
	if on then bd_angle = (bd_angle + dt * 540) % 360 end
	for _, p in bd_beacons do pcall(function() p:turn(bd_angle) end) end
end


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: brake / reverse / indicator lamps, exhaust rain-cap, radiator fan and powered ladder.
-- Render scripts see only what every game has, so the lamps follow the machine's own motion: brake lamps when it
-- slows hard, reverse lamps when it backs up, indicators from the articulation (988) or as amber warning flashers.
local function bdp(n) local ok, p = pcall(machine.part, n) if ok then return p end return nil end
local function bdn(f, ...) local ok, v = pcall(f, ...) if ok and type(v) == "number" then return v end return 0 end
local function bdturn(p, a) if p then pcall(function() p:turn(a) end) end end
local BD = { kind = "988", t = 0, v = 0, hold = 0, flap = 0, fan = 0, lad = 0, ladhold = 0, slew = nil }
local L = { brake = { bdp("lamp_brake_l"), bdp("lamp_brake_r") }, rev = { bdp("lamp_rev_l"), bdp("lamp_rev_r") },
            ind_l = { bdp("lamp_ind_l"), bdp("lamp_ind_fl") }, ind_r = { bdp("lamp_ind_r"), bdp("lamp_ind_fr") } }
local flaps = { bdp("bd_flap_1"), bdp("bd_flap_2") }
local fanp, ladp = bdp("bd_fan"), bdp("bd_ladder")
local function setl(list, on) for _, p in list do bdturn(p, if on then 180 else 0) end end
local function bd_extra(dt)
	if dt <= 0 then return end
	BD.t += dt
	local v = bdn(machine.forward_speed)
	local a = (v - BD.v) / dt
	BD.v = v
	if math.abs(v) > 0.2 and v * a < -0.6 then BD.hold = 0.7 end
	BD.hold = math.max(0, BD.hold - dt)
	local blink = (BD.t * 1.4) % 1 < 0.5
	local left, right = false, false
	if BD.kind == "988" then
		local art = bdn(machine.joint, "articulate")
		left, right = art > 6, art < -6
	elseif BD.kind == "d11" then
		left = v < -0.1
		right = left
	else
		left = math.abs(v) > 0.1
		right = left
	end
	setl(L.brake, BD.hold > 0)
	setl(L.rev, v < -0.1)
	setl(L.ind_l, left and blink)
	setl(L.ind_r, right and blink)
	local effort = math.clamp(bdn(machine.drive_load) + 0.5 * math.clamp(math.abs(bdn(machine.cut_force)) / 200000, 0, 1), 0, 1)
	local ok_run, run_now = pcall(machine.running)
	local want = if ok_run and run_now then 10 + 45 * effort + 6 * math.sin(BD.t * (17 + 20 * effort)) else 0
	BD.flap += (want - BD.flap) * (1 - math.exp(-dt / 0.06))
	for _, f in flaps do bdturn(f, BD.flap) end
	BD.fan = (BD.fan + dt * (900 + 1300 * effort)) % 360
	bdturn(fanp, BD.fan)
	if ladp then
		local s = bdn(machine.joint, "slew_joint")
		local slewing = BD.slew ~= nil and math.abs(s - BD.slew) > 0.02
		BD.slew = s
		if math.abs(v) > 0.05 or slewing then BD.ladhold = 3 end
		BD.ladhold = math.max(0, BD.ladhold - dt)
		BD.lad += ((if BD.ladhold > 0 then 55 else 0) - BD.lad) * (1 - math.exp(-dt / 0.5))
		bdturn(ladp, BD.lad)
	end
end

local bd_render_orig = render
function render(dt)
	bd_render_orig(dt)
	bd_spin(dt)
	bd_extra(dt)
end

-- ======================================================================
-- Fuel billing (multiplayer-safe), added after the machine's own render script above,
-- which is unchanged: the render it defines last is wrapped here. With the mod loader's
-- extended Luau on, the host's game watches the synced fuel hinge rise and takes the
-- price of what was added; every game logs what it saw bought when tune.fuel_log is on.
-- It also shows the level near the machine (below).
-- ======================================================================
local FUEL_RLABEL = "Big Dig 988 Planer"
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
local fuelPBody = machine.body("rear")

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
local fuelTruckBody = machine.body("rear")
local function fuelTruckBeside(): string?
    if world == nil or world.nearest == nil then return (rgcTrucks(fuelTruckBody:position())) end
    local ok, t, td = pcall(world.nearest, fuelTruckBody:position(), "rgc_fuel_truck")
    if not ok or t == nil or type(td) ~= "number" or td > (tune.truck_m or 10) + 2 then return nil end
    local name = if type(t) == "table" then t.name else t
    return if type(name) == "string" then name else "fuel truck"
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
        local fuelTruck = fuelTruckBeside()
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
local fuelGaugeBody = machine.body("rear")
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
        pcall(loader.gauge, "bigdig988_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
    end
end

local fuelOriginalRender = render
function render(dt)
    rgcClock += dt
    fuelOriginalRender(dt)
    fuelBill(dt)
    fuelRecord(dt)
    fuelShowLevel(dt)
end

-- ======================================================================
-- Big Dig 988 Planer: the drum turns while milling is on (the hidden dial the step script turns), wrapped round the
-- 988's render above.
-- ======================================================================
local plDrum = nil
do
    local ok, p = pcall(machine.part, "planer_drum")
    if ok then plDrum = p end
end
local plSpin, plAngle = 0, 0
local plOriginalRender = render
function render(dt)
    plOriginalRender(dt)
    if plDrum == nil then return end
    local want = if machine.running() and machine.joint("mill_switch") > 5 then 540 else 0
    if plSpin < want then plSpin = math.min(want, plSpin + 300 * dt) else plSpin = math.max(want, plSpin - 200 * dt) end
    plAngle = (plAngle + plSpin * dt) % 360
    pcall(function() plDrum:turn(-plAngle) end)
end

-- ======================================================================
-- RGC service bill and low fuel sounds
-- ======================================================================
do
    local up = machine.value("upkeep")
    local up_last, up_s, up_a, up_w, up_k = -1, 0, -1, 0, 0
    local function service_bill(dt: number)
        local v = up:get()
        if math.abs(v - up_last) > 0.3 or machine.stream_held() then up_s = 0 else up_s += dt end
        up_last = v
        if up_s < 0.5 then return end
        if v == 0 then up_a = -1 return end
        local size = math.abs(v)
        local a = math.floor(size / 10 + 0.0005)
        local w = (size - a * 10 - 0.25) / 0.09
        if v < 0 then a += 100 end
        local k = a // 50
        if up_a >= 0 then
            local cost, jobs = 0, 0
            if k == (up_k + 1) % 4 then cost, jobs = math.floor(tune.service_price * (if up_k == 1 then 1.6 elseif up_k == 3 then 2.5 else 1) + 0.5), 1 end
            if w < up_w - 8 then cost, jobs = cost + math.floor(tune.parts_price * (math.min(100, up_w) - w) / 100 + 0.5), jobs + 1 end
            if jobs > 0 then
                if loader ~= nil and loader.is_host ~= nil and loader.is_host() and world ~= nil and world.add_money ~= nil then pcall(world.add_money, -cost) end
                if store ~= nil and store.get ~= nil and store.set ~= nil then
                    for k, n in { [FUEL_RLABEL .. "/$"] = cost, ["site/$"] = cost, ["site/services"] = jobs, [FUEL_RLABEL .. "/services"] = jobs } do
                        local ok, x = pcall(store.get, "rgc_service", k)
                        pcall(store.set, "rgc_service", k, ((if ok then tonumber(x) else nil) or 0) + n)
                    end
                end
                if loader ~= nil and loader.log ~= nil then pcall(loader.log, string.format("RGC SERVICE LOG | %s | %d jobs | $%d", FUEL_RLABEL, jobs, cost)) end
            end
        end
        up_a, up_w, up_k = a, w, k
    end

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
        service_bill(dt)
        low_sounds(dt, fuelRLitres(), fuelDrivingThis(0))
    end
end
