-- Big Dig cab script: live screen (needles, F/N/R + gear number, warning tiles, attitude icon, fuel/temp/hyd),
-- the operator's levers and pedals, the horn button and the wipers. Runs only while the eye is in this machine's cab.
-- Every lookup is guarded, so a value the game does not give just rests its gauge or lever.
local function part(n) local ok, p = pcall(machine.part, n) if ok then return p end return nil end
local function num(f, ...) local ok, v = pcall(f, ...) if ok and type(v) == "number" then return v end return 0 end
local function turn(p, a, b) if p then if b then pcall(function() p:turn(a, b) end) else pcall(function() p:turn(a) end) end end end
local function ease(a, b, k) return a + (b - a) * k end
local scr = {}
for _, n in { "rpm", "spd", "fuel", "temp", "hyd", "gear", "gnum", "t1", "t2", "att" } do scr[n] = part("cab_scr_" .. n) end
local shown = { rpm = 0, spd = 0, fuel = 0, temp = 0, hyd = 0, gear = 0, gnum = 0, t1 = 0, t2 = 0, att = 0 }
local fuel, temp, hydv = 0.86, 0.25, 0.0

local function hands() local ok, h = pcall(machine.hands) if ok then return h end return nil end
local function hand(name)
	local h = hands()
	if h then local ok, v = pcall(function() return h:lever(name) end) if ok and type(v) == "number" then return v end end
	return num(machine.lever, name)
end
local function direction(throttle, speed)
	if throttle > 0.05 then return 1 elseif throttle < -0.05 then return -1 end
	if speed > 0.2 then return 1 elseif speed < -0.2 then return -1 end
	return 0
end
local function gearIndex(positions, value)
	local best, bi = 1e9, 1
	for i, p in positions do local d = math.abs(p - value) if d < best then best, bi = d, i end end
	return bi
end

-- v: rpm, spd (0..1), dir (-1/0/1), gear (1..), t1, t2 (bool), att (deg), work (0..1 hydraulic demand), load (0..1)
local function display(dt, fresh, v)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.15)
	local kd = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local running = v.rpm > 0.15
	-- simulated fuel burn, coolant warm-up and hydraulic pressure (the game has no such values)
	if running then fuel = math.max(0.08, fuel - dt * (0.00004 + 0.00012 * v.rpm)) end
	local hot = if running then 0.48 + 0.2 * v.load + 0.08 * v.rpm else 0.1
	temp += (hot - temp) * (1 - math.exp(-dt / 90))
	local want = if running then 0.18 + 0.75 * v.work else 0
	hydv += (want - hydv) * (1 - math.exp(-dt / 0.25))
	shown.rpm = ease(shown.rpm, math.clamp(v.rpm, 0, 1), k)
	shown.spd = ease(shown.spd, math.clamp(v.spd, 0, 1), k)
	shown.fuel = ease(shown.fuel, fuel, k)
	shown.temp = ease(shown.temp, math.clamp(temp, 0, 1), k)
	shown.hyd = ease(shown.hyd, math.clamp(hydv, 0, 1), k)
	shown.gear = ease(shown.gear, v.dir * 120, kd)
	shown.gnum = ease(shown.gnum, (v.gear - 1) * 60, kd)
	shown.t1 = ease(shown.t1, if v.t1 then 180 else 0, kd)
	shown.t2 = ease(shown.t2, if v.t2 then 180 else 0, kd)
	shown.att = ease(shown.att, v.att, k)
	turn(scr.rpm, shown.rpm * 270)
	turn(scr.spd, shown.spd * 270)
	turn(scr.fuel, shown.fuel * 180)
	turn(scr.temp, shown.temp * 180)
	turn(scr.hyd, shown.hyd * 180)
	turn(scr.gear, shown.gear)
	turn(scr.gnum, shown.gnum)
	turn(scr.t1, shown.t1)
	turn(scr.t2, shown.t2)
	turn(scr.att, shown.att)
end

-- wipers: a toggle named "wipers"; a stroke always finishes and parks
local wipers = { part("bd_wiper_f"), part("bd_wiper_r") }
local SWEEP = { 100, 0 }
local phase, running_w = 0, false
local hornb = part("cab_horn_btn")
local function wipe(dt)
	turn(hornb, if hand("horn") > 0.5 then -14 else 0)
	local on = hand("wipers") > 0.5
	if on or phase > 0 then
		phase += dt * (2 * math.pi / 1.5)
		if phase >= 2 * math.pi then phase = if on then phase - 2 * math.pi else 0 end
	end
	local s = (1 - math.cos(phase)) / 2
	for i, w in wipers do turn(w, s * SWEEP[i]) end
end

local levers = {}
local function lever(name, value, deg, k) levers[name] = ease(levers[name] or 0, value, k) return levers[name] * deg end

local SL, SR = part("cab_stick_l"), part("cab_stick_r")
local TL, TR = part("cab_travel_l"), part("cab_travel_r")
local TOP = math.max(0.5, num(machine.top_speed))
local SLEW = { "slew_joint" }
local RANGE = { 0.179755, 0.269633, 1 }   -- travel_range.py: three ranges
local function tracks()
	local ok, l, r = pcall(machine.track_speed)
	if ok and type(l) == "number" then return l, r end
	local s = num(machine.forward_speed) return s, s
end
function cab(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local l, r = tracks()
	local swing = 0
	for _, j in SLEW do swing += num(machine.joint, j) end
	local tl, tr, slew, lift, reach, tilt = hand("track_l"), hand("track_r"), hand("slew"), hand("lift"), hand("reach"), hand("tilt")
	display(dt, fresh, {
		rpm = num(machine.rpm) / 2300, spd = math.max(math.abs(l), math.abs(r)) / TOP,
		dir = direction(0.5 * (tl + tr), 0.5 * (l + r)), gear = gearIndex(RANGE, hand("range")),
		t1 = math.abs(l) + math.abs(r) > 0.1, t2 = math.abs(slew) > 0.05, att = swing,
		work = math.max(math.abs(slew), math.abs(lift), math.abs(reach), math.abs(tilt)), load = math.max(math.abs(tl), math.abs(tr)),
	})
	-- ISO pattern: left stick = stick in/out (fore-aft) and swing (sideways); right stick = boom and bucket
	turn(SL, lever("l_fa", -reach, 18, k), lever("l_lr", -slew, 18, k))
	turn(SR, lever("r_fa", -lift, 18, k), lever("r_lr", tilt, 18, k))
	turn(TL, lever("tl", tl, 16, k))
	turn(TR, lever("tr", tr, 16, k))
	wipe(dt)
end

-- console screens: front attachment side view (boom / stick / bucket follow the real joints) and a top-view swing page
local S2 = { boom = part("cab_scr2_boom"), stick = part("cab_scr2_stick"), bkt = part("cab_scr2_bkt"),
	house = part("cab_scr3_house"), tl = part("cab_scr3_tl"), tr = part("cab_scr3_tr") }
local s2 = { boom = 0, stick = 0, bkt = 0, house = 0, tl = 0, tr = 0 }
local function dirOf(v) if v > 0.05 then return 1 elseif v < -0.05 then return -1 end return 0 end
local _cab_page1 = cab
function cab(dt, fresh)
	_cab_page1(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.1)
	local kd = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local sw = 0
	for _, j in SLEW do sw += num(machine.joint, j) end
	local l, r = tracks()
	s2.boom = ease(s2.boom, num(machine.joint, "boom_joint"), k)
	s2.stick = ease(s2.stick, num(machine.joint, "stick_joint"), k)
	s2.bkt = ease(s2.bkt, num(machine.joint, "bucket_joint"), k)
	s2.house = ease(s2.house, sw, k)
	s2.tl = ease(s2.tl, dirOf(l) * 120, kd)
	s2.tr = ease(s2.tr, dirOf(r) * 120, kd)
	turn(S2.boom, s2.boom)
	turn(S2.stick, s2.stick)
	turn(S2.bkt, s2.bkt)
	turn(S2.house, s2.house)
	turn(S2.tl, s2.tl)
	turn(S2.tr, s2.tr)
end

-- ======================================================================
-- Fuel gauge, added after the machine's own cab script above, which is unchanged: the
-- cab it defines last is wrapped here. With the mod loader's extended Luau on it shows,
-- at a forward station, the price to fill. It also sets the dash's own fuel needle
-- (the variable `fuel` above) to the real level.
-- ======================================================================
local fuelCabBody = machine.body("frame")
local FUEL_C_EMPTY_DEG, FUEL_C_FULL_DEG = -88, 88
local fuelCheck = 0
local fuelNear = false

local function fuelCLitres(): number
    local s = (machine.joint("fuel_level") - FUEL_C_EMPTY_DEG) / (FUEL_C_FULL_DEG - FUEL_C_EMPTY_DEG)
    return math.clamp(s, 0, 1) * tune.tank_l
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
    local ok, name, dist = pcall(world.nearest, pos, "forward_station")
    return ok and name ~= nil and dist ~= nil and dist <= tune.station_m
end
-- The site's fuel so far, from the RGC fuel log (kept by every fuel-system machine's render script on this game)
local function fuelSiteLine(): string
    local ok, l = pcall(function() return store.get("rgc_fuel", "site/l") end)
    local ok2, c = pcall(function() return store.get("rgc_fuel", "site/$") end)
    local litres = if ok then tonumber(l) else nil
    local dollars = if ok2 then tonumber(c) else nil
    if litres == nil or litres <= 0 then return "" end
    return string.format("  |  site fuel %.0f L, $%.0f", litres, dollars or 0)
end

local function fuelGauge(dt: number, fresh: boolean)
    if loader == nil or loader.gauge == nil then return end
    local l = fuelCLitres()
    -- (the level itself is shown by the render script, in first and third person)
    if world == nil or world.nearest == nil or loader.show == nil then return end
    fuelCheck -= dt
    if fresh or fuelCheck <= 0 then
        fuelCheck = 0.5
        fuelNear = fuelNearPumps(fuelCabBody:position())
    end
    if fuelNear and l < tune.tank_l - 0.5 then
        local cost = if fuelFromTruck then 0 else (tune.tank_l - l) * tune.price_per_l
        pcall(loader.show, "bigdig395_fuel", string.format("Hold Refuel: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuel = math.clamp(fuelCLitres() / tune.tank_l, 0.08, 1) -- the dash's own fuel needle reads it
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end

-- ======================================================================
-- RGC service line (rgc_service_patch v3): hours to the next service and wear on the bucket teeth, read from the
-- hidden hinges. Shown for a few seconds on getting in, then while the service is close or overdue, the part is
-- over 75 % worn, or the machine stands at the RGC workshop or beside a fuel or service truck.
-- ======================================================================
local svcC: any = {
    PART = "Bucket teeth", MIN = -88, MAX = 88, body = machine.body("frame"),
    wait = 0, intro = 0, near = "", check = 0, noted = "",
}

function svcC.read(j: string, full: number): number?
    local ok, d = pcall(machine.joint, j)
    if not ok or type(d) ~= "number" then return nil end
    return math.clamp((d - svcC.MIN) / (svcC.MAX - svcC.MIN), 0, 1) * full
end

function svcC.show(dt: number, fresh: boolean)
    -- the cab line through the loader's show (Dirt Town Mod Loader), or a note on the RGC tablet (RGC ModLoader with
    -- Tracked Jaw HUD), once each time what it says changes
    if loader == nil or (loader.show == nil and loader.rgc_note == nil) then return end
    if fresh then svcC.intro = 6 end
    svcC.intro -= dt
    svcC.wait -= dt
    if not fresh and svcC.wait > 0 then return end
    svcC.wait = 0.5
    local due = tune.service_h or 50
    local h = svcC.read("service_level", math.max(1, due * 2))
    if h == nil then return end
    local w = if svcC.PART ~= "" then svcC.read("wear_level", 100) else nil
    svcC.check -= 0.5
    if world == nil or world.nearest == nil then
        svcC.near = if (tune.refuel_anywhere_without_loader or 1) >= 0.5 then "workshop" else ""
    elseif fresh or svcC.check <= 0 then
        svcC.check = 1
        local pos = svcC.body:position()
        svcC.near = ""
        local ok, s, sd = pcall(world.nearest, pos, "asp_rgc_workshop")
        local hasShop = ok and s ~= nil and type(sd) == "number"
        local okf, f, fd = pcall(world.nearest, pos, "forward_station")
        if hasShop and sd <= (tune.workshop_m or 18) then
            svcC.near = "workshop"
        elseif not hasShop and okf and f ~= nil and type(fd) == "number" and fd <= (tune.station_m or 20) then
            svcC.near = "workshop"
        else
            for _, k in { "rgc_fuel_truck", "service_truck" } do
                local ok2, t, td = pcall(world.nearest, pos, k)
                if ok2 and t ~= nil and type(td) == "number" and td <= (tune.truck_m or 10) then svcC.near = "truck" end
            end
        end
    end
    local text = if h >= due then string.format("SERVICE OVERDUE %.0f h", h - due)
        else string.format("Service in %.0f h", due - h)
    if w ~= nil then text ..= string.format("  |  %s %.0f%%", svcC.PART, w) end
    local canH = svcC.near ~= "" and h >= due * (tune.service_min or 0.5)
    local canW = svcC.near == "workshop" and w ~= nil and w >= (tune.parts_min or 25)
    if canH or canW then
        local cost = (if canH then (tune.service_price or 0) else 0)
            + (if canW then math.floor((tune.parts_price or 0) * (w :: number) / 100 + 0.5) else 0)
        text ..= string.format("  |  Engine off, hold Refuel: %s $%d",
            if canH and canW then "service + parts" elseif canW then "new parts" else "service", cost)
    end
    local want = svcC.intro > 0 or h >= due * 0.9 or (w ~= nil and w >= 75) or canH or canW
    if loader.show ~= nil then
        if want then pcall(loader.show, "rgc_service", text, 0.6) end
    else
        local key = (if canH or canW then "s" else "") .. (if h >= due then "o" elseif h >= due * 0.9 then "d" else "")
            .. (if w ~= nil and w >= 75 then "w" else "")
        if want and (fresh or key ~= svcC.noted) then pcall(loader.rgc_note, text, 0, 6, "RGC SERVICE") end
        svcC.noted = key
    end
end

local svcOriginalCab = cab
function cab(dt, fresh)
    svcOriginalCab(dt, fresh)
    svcC.show(dt, fresh)
end

-- RGC ModLoader (rgc_ml_patch v1): with no loader.controlled the render script cannot tell who drives, so the cab
-- (which runs only for the player in the seat) puts the level on Tracked Jaw HUD's fuel strip itself.
local rgcCabWait = 0
local rgcOriginalCab = cab
function cab(dt, fresh)
    rgcOriginalCab(dt, fresh)
    if loader ~= nil and loader.controlled == nil and loader.tracked_jaw_fuel ~= nil and (tune.fuel_gauge or 1) >= 0.5 then
        rgcCabWait -= dt
        if fresh or rgcCabWait <= 0 then
            rgcCabWait = 0.5
            local l = fuelCLitres()
            pcall(loader.tracked_jaw_fuel, l / tune.tank_l, l)
        end
    end
end
