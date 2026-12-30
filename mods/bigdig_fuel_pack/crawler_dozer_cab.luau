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
-- The crawler dozer's cab script, the item's [scripts] cab: what is seen from the driver's seat and nowhere else.
-- cab(dt, fresh) runs once a tick, after render(dt), only on a game whose eye is in this dozer's cab: its driver's in
-- the cab view, a take played back from a cab key. Nowhere else is the inside drawn, so nothing else moves it. It runs in
-- a Luau state of its own that reads none of the step script's or the render script's variables; `fresh` is true on its first
-- tick after the eye was elsewhere, when what it tracked from tick to tick is stale.
--
-- The tiller shows the travel levers, the blade stick the lift and the tilt, the pedals the decelerator and the brake,
-- the needle the revs. Where this game drives the dozer, machine.hands() gives the hands. Where it does not (a take
-- played back, a seat whose ownership the host has not granted yet), there are no hands, and the levers are read off
-- the dozer's own motion: the tiller off the belts' speeds, the blade stick off the lift's and the tilt's rates, with
-- the decelerator up and the brake where this game's hands last left it. Either way each lever lies on the stick this
-- player's own bindings put its control on, and every lever eases to where it is asked. Every figure of the dozer's is
-- read from [tune] each tick, so the tuning shelf's sliders take at once.

local tiller = machine.part("cab_tiller")
local stick = machine.part("cab_blade_stick")
local decel = machine.part("cab_pedal_decel")
local brake = machine.part("cab_pedal_brake")
local needle = machine.part("cab_needle_rev")

-- The rams the blade stick follows where there are no hands: lift ahead and back, tilt aside.
local RAMS = {machine.ram("lift_ram"), machine.ram("tilt_ram")}
-- The four levers in the order the sticks take them: the tiller's travel and steer, the blade stick's lift and tilt.
local CONTROLS = {"throttle", "steer", "blade_lift", "blade_tilt"}
local TOP = math.max(0.1, machine.top_speed())
-- A ram's full rate under this, degrees a second, is read as this (0.05 rad/s), as the game's copy divides.
local RATE_FLOOR = 2.8648
-- How far the decelerator goes down for the belts outrunning the levers, a share of the top speed (Dozer::stepCab's 3).
local DECEL_GAIN = 3

-- Kept between ticks, made once here so cab allocates nothing a tick.
local seen = {false, false}
local was = {0, 0}
local rate = {0, 0}
local levers = {0, 0, 0, 0}
local tips = {0, 0, 0, 0}
local shown = {0, 0, 0, 0} -- the sticks' four tips as drawn
local pedals = {0, 0}
local gauge = 0
-- The brake's share as this game's hands last held it, where a copy's pedal stands as the game's dozer's does: its
-- brake state is the owner's alone and stays where this game last stepped it.
local braked = 0

local function ease(from: number, to: number, k: number): number
	return from + (to - from) * k
end

function cab(dt: number, fresh: boolean)
	-- Back in the cab, everything is shown where it stands at once rather than eased from where the eye left it.
	local k = if fresh then 1 else 1 - math.exp(-dt / tune.lever_s)
	local kGauge = if fresh then 1 else 1 - math.exp(-dt / tune.gauge_s)
	-- The lift's and the tilt's rates a tick off their strokes. A stream that held its last sample this tick starts
	-- them again, so the next sample's jump does not flick the stick.
	local held = machine.stream_held()
	for i, ram in RAMS do
		if held then
			rate[i], seen[i] = 0, false
		else
			local at = ram:stroke()
			rate[i] = if seen[i] and not fresh then (at - was[i]) / dt else 0
			was[i], seen[i] = at, true
		end
	end
	local ls, rs = machine.track_speed()
	local decelWant = 0
	local hands = machine.hands()
	if hands then
		local left, right = hands:travel()
		levers[1] = 0.5 * (left + right)
		levers[2] = 0.5 * (left - right)
		levers[3] = hands:lever("blade_lift")
		levers[4] = hands:lever("blade_tilt")
		-- The decelerator goes down while the belts run on faster than the levers ask: a stop or a slow-down.
		local ask = math.max(math.abs(left), math.abs(right)) * hands:lever("range")
		decelWant = math.clamp(DECEL_GAIN * (math.max(math.abs(ls), math.abs(rs)) / TOP - ask), 0, 1)
		braked = hands:brake()
	else
		levers[1] = 0.5 * (ls + rs) / TOP
		levers[2] = 0.5 * (ls - rs) / TOP
		levers[3] = rate[1] / math.max(RATE_FLOOR, RAMS[1]:rate())
		levers[4] = rate[2] / math.max(RATE_FLOOR, RAMS[2]:rate())
	end
	-- Each lever on the stick axis this player's bindings put its control on, the levers on one axis summed.
	for j = 1, 4 do
		tips[j] = 0
	end
	for j, id in CONTROLS do
		local axis, sign = machine.stick(id)
		if axis then
			tips[axis] += sign * levers[j]
		end
	end
	for j = 1, 4 do
		shown[j] = ease(shown[j], math.clamp(tips[j], -1, 1), k)
	end
	pedals[1] = ease(pedals[1], decelWant, k)
	pedals[2] = ease(pedals[2], math.clamp(braked, 0, 1), k)
	gauge = ease(gauge, math.clamp(machine.rpm() / tune.rev_full, 0, 1), kGauge)
	tiller:turn(shown[1] * tune.lever_deg, shown[2] * tune.lever_deg)
	stick:turn(shown[3] * tune.lever_deg, shown[4] * tune.lever_deg)
	decel:turn(pedals[1] * tune.pedal_deg)
	brake:turn(pedals[2] * tune.pedal_deg)
	needle:turn(gauge * tune.gauge_sweep_deg)
end

-- ======================================================================
-- Fuel gauge, added after the machine's own cab script above, which is unchanged: the
-- cab it defines last is wrapped here. With the mod loader's extended Luau on it shows,
-- at a forward station, the price to fill.
-- ======================================================================
local fuelCabBody = machine.body("hull")
local FUEL_C_EMPTY_DEG, FUEL_C_FULL_DEG = -88, 88
local fuelCheck = 0
local fuelNear = false

local function fuelCLitres(): number
    local s = (rgcJr("fuel_level") - FUEL_C_EMPTY_DEG) / (FUEL_C_FULL_DEG - FUEL_C_EMPTY_DEG)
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
    return false      -- never at the shop trailer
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
        pcall(rgc_diagnostics and rgc_diagnostics.hint or loader.show, "d8_dozer_fuel", string.format("Hold F5: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end

-- ======================================================================
-- RGC dash gauges and ripper lever, added after the cab script above, which is unchanged: the cab it defines last is
-- wrapped here. Five needles, each turned clockwise from its dial's left end (the way the rev needle turns) by a share
-- of a 180-degree sweep:
--   FUEL   the level in the hidden fuel_level hinge (-88 deg empty, +88 full), as the fuel script keeps it
--   TEMP   coolant, a model: cold with the engine off, warming to the middle of the green over rgc_warm_s running,
--          a little higher the harder it revs
--   BLADE  the lift hinge from its lower stop (-16 deg) to its upper stop (25 deg)
--   KM/H   ground speed, reverse to the left of the top and forward to the right, full scale at rgc_kmh_full
--   RANGE  the speed range selected, 1 to 3
-- The ripper lever tips forward to lower and back to raise: the driver's hand on the Rear ripper control, or where
-- there are no hands (a copy, a take played back) the ripper ram's own motion.
-- A part the model lacks is skipped, so an older model still loads.
-- ======================================================================
local RGC_NAMES = { "cab_detail_screen_n_fuel", "cab_detail_screen_n_speed", "cab_detail_screen_n_blade",
    "cab_detail_screen_n_temp", "cab_detail_screen_n_gear" }
local rgcNeedles = {}
for i, name in RGC_NAMES do
    local ok, p = pcall(machine.part, name)
    rgcNeedles[i] = if ok then p else nil
end
local rgcShown = { 0, 0.5, 0, 0, 0 }
local rgcWant = { 0, 0.5, 0, 0, 0 }   -- made once here, so the display allocates nothing a tick
local RGC_LIFT_MIN, RGC_LIFT_MAX = -16, 25
local RGC_RANGES = { 0.35, 0.65, 1.0 }   -- the range control's positions
local rgcGear = 2
local rgcTemp = 0.05

local okRL, rgcRipLever = pcall(machine.part, "cab_detail_ripper_lever")
if not okRL then rgcRipLever = nil end
local okRR, rgcRipRam = pcall(machine.ram, "ripper_ram")
if not okRR then rgcRipRam = nil end
local rgcRipWas, rgcRipSeen, rgcRipShown = 0, false, 0

local function rgcLever(hands, name: string): number?
    if hands then
        local ok, v = pcall(function() return hands:lever(name) end)
        if ok and type(v) == "number" then return v end
    end
    local ok, v = pcall(machine.lever, name)
    if ok and type(v) == "number" then return v end
    return nil
end

local function rgcDisplay(dt: number, fresh: boolean)
    local k = if fresh then 1 else 1 - math.exp(-dt / tune.gauge_s)
    local okH, hands = pcall(machine.hands)
    if not okH then hands = nil end

    local okF, fuelDeg = pcall(machine.joint, "fuel_level")
    local fuel = math.clamp(((if okF and fuelDeg then fuelDeg else 88) + 88) / 176, 0, 1)

    -- forward_speed where this script's state has it, else the belts' mean speed (the cab script's own reading)
    local okV, v = pcall(machine.forward_speed)
    if not okV or type(v) ~= "number" then
        local ls, rs = machine.track_speed()
        v = 0.5 * (ls + rs)
    end
    local speed = math.clamp(0.5 + 0.5 * (v * 3.6) / math.max(1, tune.rgc_kmh_full), 0, 1)

    local okL, liftDeg = pcall(machine.joint, "lift")
    local blade = math.clamp(((if okL and liftDeg then liftDeg else 0) - RGC_LIFT_MIN) / (RGC_LIFT_MAX - RGC_LIFT_MIN), 0, 1)

    -- coolant: toward 0.5-0.62 running (more with revs), toward cold off; slow either way
    local rpm = machine.rpm()
    local running = rpm > 300
    local hot = if running then 0.50 + 0.12 * math.clamp((rpm - 800) / 1400, 0, 1) else 0.05
    if fresh and running and rgcTemp < 0.3 then
        rgcTemp = 0.3   -- back in the cab of one that has been running: it has warmed meanwhile
    end
    local warm = if running then math.max(5, tune.rgc_warm_s) else math.max(5, tune.rgc_warm_s) * 4
    rgcTemp += (hot - rgcTemp) * math.min(1, dt / warm)

    -- speed range: the control's position, the nearest of the four
    local pos = rgcLever(hands, "range")
    if pos then
        local best, bestD = rgcGear, 9
        for i, r in RGC_RANGES do
            local d = math.abs(r - pos)
            if d < bestD then best, bestD = i, d end
        end
        rgcGear = best
    end

    rgcWant[1], rgcWant[2], rgcWant[3], rgcWant[4], rgcWant[5] = fuel, speed, blade, rgcTemp, (rgcGear - 1) / 2
    for i = 1, 5 do
        local want = rgcWant[i]
        rgcShown[i] = if fresh then want else rgcShown[i] + (want - rgcShown[i]) * k
        local p = rgcNeedles[i]
        if p then
            p:turn(rgcShown[i] * 180)
        end
    end

    -- the ripper lever
    if rgcRipLever then
        local ask = rgcLever(hands, "ripper")
        if ask == nil and rgcRipRam then
            local at = rgcRipRam:stroke()
            local r = if rgcRipSeen and not fresh and not machine.stream_held() then (at - rgcRipWas) / dt else 0
            rgcRipWas, rgcRipSeen = at, true
            ask = r / math.max(2.8648, rgcRipRam:rate())
        end
        local kl = if fresh then 1 else 1 - math.exp(-dt / tune.lever_s)
        rgcRipShown += (math.clamp(ask or 0, -1, 1) - rgcRipShown) * kl
        rgcRipLever:turn(rgcRipShown * tune.rgc_rip_lever_deg)
    end
end

-- Warning lamps under the grade screen. BRAKE and BEACON are the game's own tell-tales (the item file's
-- [[tell_tale]] rows). FUEL, TEMP and FLOAT are these: a self-lit bulb on an arm behind the dash face, turned down
-- out of sight (-70 deg) when off and onto its lens (0) when on.
local RGC_WARN = { "fuel", "temp", "float" }
local rgcWarnParts = {}
for i, n in RGC_WARN do
    local ok, p = pcall(machine.part, "cab_detail_screen_wl_" .. n)
    rgcWarnParts[i] = if ok then p else nil
end
local rgcWarnWas = { -1, -1, -1 }

local function rgcWarn(fresh: boolean)
    local okH, hands = pcall(machine.hands)
    local floatOn = false
    if okH and hands then
        local ok, v = pcall(function() return hands:lever("float") end)
        floatOn = ok and type(v) == "number" and v > 0.5
    end
    local on = { rgcShown[1] < tune.rgc_fuel_warn, rgcTemp > 0.80, floatOn }
    for i = 1, 3 do
        local p = rgcWarnParts[i]
        local s = if on[i] then 1 else 0
        if p and (fresh or s ~= rgcWarnWas[i]) then
            p:turn(if on[i] then 0 else -70)
            rgcWarnWas[i] = s
        end
    end
end

local rgcOriginalCab = cab
function cab(dt, fresh)
    rgcOriginalCab(dt, fresh)
    rgcDisplay(dt, fresh)
    rgcWarn(fresh)
end

-- ======================================================================
-- RGC service line (rgc_service_patch v3, rgc_workshop_patch v1): hours to the next service and wear on the edge and ripper tip, read from the
-- hidden hinges. Shown for a few seconds on getting in, then while the service is close or overdue, the part is
-- over 75 % worn, or the machine stands at the RGC workshop or beside a fuel or service truck.
-- ======================================================================
local svcC: any = {
    PART = "Edge and ripper tip", MIN = -88, MAX = 88, body = machine.body("hull"),
    wait = 0, intro = 0, near = "", check = 0, noted = "",
}

function svcC.read(j: string, full: number): number?
    local ok, d = pcall(rgcJr, j)
    if not ok or type(d) ~= "number" then return nil end
    return math.clamp((d - svcC.MIN) / (svcC.MAX - svcC.MIN), 0, 1) * full
end

function svcC.show(dt: number, fresh: boolean)
    -- the cab line through the loader's show (Dirt Town Mod Loader), or a note on the RGC tablet (RGC ModLoader with
    -- Tracked Jaw HUD), once each time what it says changes
    if loader == nil or (loader.show == nil and loader.rgc_note == nil) then return end
    if loader.show ~= nil then return end      -- RGC DIAGNOSTICS shows it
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
        if hasShop and sd <= (tune.workshop_m or 10) then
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
    local canW = svcC.near ~= "" and w ~= nil and w >= (tune.parts_min or 25)
    if canH or canW then
        local cost = (if canH then (tune.service_price or 0) else 0)
            + (if canW then math.floor((tune.parts_price or 0) * (w :: number) / 100 + 0.5) else 0)
        text ..= string.format("  |  Hold F6: %s $%d",
            if canH and canW then "service + parts" elseif canW then "new parts" else "service", cost)
    end
    local want = svcC.intro > 0 or h >= due * 0.9 or (w ~= nil and w >= 75) or canH or canW
    if loader.show ~= nil then
        if want then pcall(loader.show, "rgc_service", text, 0.6) end
    else
        local key = (if canH or canW then "s" else "") .. (if h >= due then "o" elseif h >= due * 0.9 then "d" else "")
            .. (if w ~= nil and w >= 75 then "w" else "")
        if want and (fresh or key ~= svcC.noted) then pcall(loader.rgc_note, text, 0, 20, "RGC SERVICE") end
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
            pcall(rgc_diagnostics and rgc_diagnostics.fuel or loader.tracked_jaw_fuel, l / tune.tank_l, l)
        end
    end
end

-- ======================================================================
-- RGC DIAGNOSTICS: the readout on screen while you look out of this cab. The key is set in mod_configs\rgc_diagnostics.ini
-- (the rgc_diagnostics mod): full page, one line, off. Without that mod: the full page on getting in, then one line.
-- ======================================================================
do
    local POWER = false
    local LABEL, PART = "D8 Dozer", "Edge and ripper tip"
    -- litres in the tank, hours since the service, percent of wear, and maintenances done (0 to 3)
    local done = machine.value("pm")
    local function share(joint: string): number return math.clamp((rgcJr(joint) + 88) / 176, 0, 1) end
    local function readings(): (number, number, number, number, number)
        return share("fuel_level") * tune.tank_l, share("service_level") * tune.service_h * 2, share("wear_level") * 100, math.clamp(math.floor(done:get() + 0.5) % 10, 0, 3), if done:get() > 6 then 1 else 0
    end
    local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
    local PM_X = { [0] = 1, 1.6, 1, 2.5 }
    local IDS = {}
    for i = 1, 14 do IDS[i] = string.format("rgc_diag_%02d", i) end
    local mode, full_s, wait, last, load, shown = 1, 15, 0, 0, 0, 0
    local heat, oil_heat = 60, 40
    local lines: { string } = {}
    local keyed = false

    local function bar(p: number): string
        local n = math.clamp(math.floor(p / 10 + 0.5), 0, 10)
        return "[" .. string.rep("|", n) .. string.rep(".", 10 - n) .. string.format("] %.0f%%", math.max(0, p))
    end

    local function page()
        local litres, h, w, k, down = readings()
        local due, on, rpm = tune.service_h, machine.running(), machine.rpm()
        local old = math.clamp((h - due) / due, 0, 1)
        local oil = 100 * (1 - h / due)
        local filters = 100 * (1 - (k % 2 * due + h) / (2 * due))
        local fluids = 100 * (1 - (k * due + h) / (4 * due))
        local bars = if on then math.clamp(1.4 + rpm / 700, 1.4, 4.6) * (1 - 0.45 * old) else 0
        local volts = if on then 27.8 else 24.6
        local lph = (tune.idle_lph + (tune.full_lph - tune.idle_lph) * load) * tune.burn_x
        local share = litres / tune.tank_l

        local faults = {}
        local function fault(code: string, text: string) table.insert(faults, code .. "  " .. text) end
        if down == 1 then fault("E330-1", "HYDRAULIC HOSE BLOWN") elseif down == 2 then fault("E340-1", "TURBO FAILED: crawl only") end
        if heat >= 112 then fault("E361-1", "ENGINE OVERHEATED") elseif heat >= 104 then fault("E361-2", "Coolant hot") end
        if on and bars < 1.6 then fault("E360-1", "Low oil pressure") end
        if h >= due then fault("E100-1", string.format("Service overdue %.0f h", h - due)) elseif h >= due * 0.9 then fault("E100-3", "Service due soon") end
        if down > 0 then w = 100 elseif w >= 99.9 then fault("E210-1", PART .. " worn out") elseif w >= 80 then fault("E210-2", PART .. " nearly worn out") end
        if oil_heat >= 95 then fault("E120-2", "Hydraulic oil hot") end
        if share <= 0.05 then fault("E096-1", "Fuel nearly empty") elseif share <= 0.1 then fault("E096-3", "Fuel low") end

        lines = {}
        -- the RGC panel, when the rgc_diagnostics add-on is in; plain lines when it is not
        if rgc_diagnostics ~= nil and rgc_diagnostics.panel ~= nil then
            local t = {
                string.format("mode=%d\non=%d\nname=%s\npart=%s", mode, if on then 1 else 0, LABEL, PART),
                string.format("rpm=%.0f\nload=%.2f\nvolt=%.1f\nheat=%.0f\nbar=%.1f\nhyd=%.0f", rpm, load, volts, heat, bars, oil_heat),
                string.format("fl=%.0f\nfp=%.3f\nmin=%.0f", litres, share, if on and lph > 0 then litres / lph * 60 else 0),
                string.format("oil=%.0f\nfilt=%.0f\nfluid=%.0f\nwear=%.0f", oil, filters, fluids, 100 - w),
                if down > 0 then string.format("state=2\nnext=BROKEN DOWN: call a service truck, $%.0f", tune.parts_price) else string.format("state=%d\nnext=%s, $%.0f", if h >= due then 2 elseif h >= due * 0.9 then 1 else 0,
                    if h >= due then PM[k] .. " service OVERDUE" else string.format("Next: %s service in %.0f h", PM[k], due - h), tune.service_price * PM_X[k]),
            }
            for i = 1, math.min(3, #faults) do
                local code, text = string.sub(faults[i], 1, 6), string.sub(faults[i], 9)
                table.insert(t, string.format("fault=%s|%d|%s", code, if string.sub(code, 6) == "1" then 2 else 1, text))
            end
            local ok, drawn = pcall(rgc_diagnostics.panel, table.concat(t, "\n"))
            if ok and drawn == true then return end
        end
        local function add(text: string) table.insert(lines, text) end
        if mode == 2 then
            add(string.format("RGC DIAG  %.0f C  |  oil %.1f bar  |  fuel %.0f%%  |  %s  |  %s", heat, bars, share * 100,
                if down > 0 then "BROKEN DOWN" elseif h >= due then "SERVICE OVERDUE" else string.format("%s in %.0f h", PM[k], due - h), if #faults == 0 then "OK" else string.format("%d fault%s", #faults, if #faults == 1 then "" else "s")))
            if #faults > 0 then add("! " .. faults[1]) end
            return
        end
        add("RGC DIAGNOSTICS  |  " .. LABEL)
        add(string.format("Engine  %.0f rpm  |  load %.0f%%  |  %.1f V", rpm, load * 100, volts))
        add(string.format("Coolant  %.0f C  |  oil pressure %.1f bar", heat, bars))
        add(string.format("Hydraulic oil  %.0f C", oil_heat))
        add(string.format("Fuel  %.0f L (%.0f%%)%s", litres, share * 100, if on and lph > 0 then string.format("  |  %.0f min left", litres / lph * 60) else ""))
        add("Engine oil  " .. bar(oil))
        add("Filters  " .. bar(filters))
        add("Coolant and hydraulic oil  " .. bar(fluids))
        add(PART .. "  " .. bar(100 - w))
        if down > 0 then add(string.format("BROKEN DOWN: bring a fuel or service truck, $%.0f", tune.parts_price)) end
        add(string.format("%s, $%.0f", if h >= due then PM[k] .. " service OVERDUE" else string.format("Next: %s service in %.0f h", PM[k], due - h), tune.service_price * PM_X[k]))
        if #faults == 0 then add("No faults") else
            for i = 1, math.min(3, #faults) do add("! " .. faults[i]) end
        end
    end

    local before = cab
    function cab(dt, fresh)
        before(dt, fresh)
        if loader == nil or loader.show == nil then return end
        if rgc_diagnostics ~= nil and rgc_diagnostics.busy ~= nil and rgc_diagnostics.busy() then return end
        local now = machine.time()
        local on, pull = machine.running(), machine.load()
        local gone = if fresh then math.clamp(now - last, 0, 600) else dt
        last = now
        load += (pull - load) * math.min(1, dt / 0.5)
        if fresh then load = pull end
        local _, h = readings()
        local old = math.clamp((h - tune.service_h) / tune.service_h, 0, 1)
        heat += ((if on then 82 + (14 + 24 * old) * pull else 20) - heat) * math.min(1, gone / (if on then 60 else 100))
        oil_heat += ((if on then 48 + (30 + 22 * old) * machine.pump_load() else 20) - oil_heat) * math.min(1, gone / 80)
        if loader.key_pressed ~= nil then
            local ok, down = pcall(loader.key_pressed, "rgc_diagnostics", "diagnostics key")
            if ok and down then
                keyed = true
                mode = (mode + 1) % 3
                wait = 0
            end
        end
        if fresh then
            wait = 0
            if not keyed then mode, full_s = 1, 15 end
        end
        if not keyed and mode == 1 then
            full_s -= dt
            if full_s <= 0 then mode, wait = 2, 0 end
        end
        wait -= dt
        if wait > 0 then return end
        wait = 0.25
        if mode == 0 then
            lines = {}
            if rgc_diagnostics ~= nil and rgc_diagnostics.panel ~= nil then pcall(rgc_diagnostics.panel, "mode=0") end      -- the key is this cab's
        else
            page()
        end
        for i, text in lines do pcall(loader.show, IDS[i], text, 0.7) end
        for i = #lines + 1, shown do pcall(loader.show, IDS[i], nil) end
        shown = #lines
    end
end
