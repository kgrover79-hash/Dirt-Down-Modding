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
local SWEEP = { 85.3, 160 }
local phase, running_w = 0, false
local hornb = part("cab_horn_btn")
local wblade = part("bd_wiper_fb")
local function wipe(dt)
	turn(hornb, if hand("horn") > 0.5 then -14 else 0)
	local on = hand("wipers") > 0.5
	if on or phase > 0 then
		phase += dt * (2 * math.pi / 1.5)
		if phase >= 2 * math.pi then phase = if on then phase - 2 * math.pi else 0 end
	end
	local s = (1 - math.cos(phase)) / 2
	for i, w in wipers do turn(w, s * SWEEP[i]) end
	turn(wblade, -s * SWEEP[1])          -- the blade stays upright, a pantograph
end

local levers = {}
local function lever(name, value, deg, k) levers[name] = ease(levers[name] or 0, value, k) return levers[name] * deg end

local stic = part("cab_stic")
local L1, L2, L3 = part("cab_lever_lift"), part("cab_lever_tilt"), part("cab_lever_aux")
local PD = { part("cab_pedal_throttle"), part("cab_pedal_brake_r"), part("cab_pedal_brake_l") }
local TOP = math.max(1, num(machine.top_speed))
local RANGE = { 0.187, 0.334, 0.588, 1.000 }
function cab(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local fs = num(machine.forward_speed)
	local thr, steer, lift, tilt, brake = hand("throttle"), hand("turn"), hand("lift"), hand("tilt"), hand("brake")
	display(dt, fresh, {
		rpm = num(machine.rpm) / 2200, spd = math.abs(fs) / TOP, dir = direction(thr, fs),
		gear = gearIndex(RANGE, hand("range")),
		t1 = hand("park") > 0.5, t2 = hand("float") > 0.5,
		att = num(machine.joint, "boom_joint") + num(machine.joint, "curl_joint"),
		work = math.max(math.abs(lift), math.abs(tilt), math.abs(steer) * 0.6), load = math.abs(thr),
	})
	turn(stic, lever("stic_fa", thr, 12, k), lever("stic_lr", steer, 16, k))
	turn(L1, lever("lift", -lift, 20, k))
	turn(L2, lever("tilt", -tilt, 20, k))
	turn(L3, lever("aux", (if hand("float") > 0.5 then -1 else 0), 20, k))
	turn(PD[1], lever("p1", math.abs(thr), 14, k))
	turn(PD[2], lever("p2", math.clamp(brake, 0, 1), 14, k))
	turn(PD[3], lever("p3", math.clamp(brake, 0, 1), 14, k))
	wipe(dt)
end

-- second screen: loader side view (arm + bucket follow the real joints) and a LEVEL tile
local S2 = { boom = part("cab_scr2_boom"), bkt = part("cab_scr2_bkt"), lvl = part("cab_scr2_lvl") }
local s2 = { boom = 0, bkt = 0, lvl = 0 }
local _cab_page1 = cab
function cab(dt, fresh)
	_cab_page1(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.1)
	local bj, cj = num(machine.joint, "boom_joint"), num(machine.joint, "curl_joint")
	s2.boom = ease(s2.boom, bj, k)
	s2.bkt = ease(s2.bkt, cj, k)
	s2.lvl = ease(s2.lvl, if math.abs(bj + cj) < 4 then 180 else 0, k)
	turn(S2.boom, s2.boom)
	turn(S2.bkt, s2.bkt)
	turn(S2.lvl, s2.lvl)
end

-- dash gauges: centre RPM x100 (0-25, needle at 2200 rpm = 22) and KM/H (0-40); pods COOLANT, TRANS, HYD, FUEL
local G = { tach = part("cab_scr_g_tach"), spd = part("cab_scr_g_spd"), cool = part("cab_scr_g_cool"),
            trans = part("cab_scr_g_trans"), hyd = part("cab_scr_g_hyd"), fuel = part("cab_scr_g_fuel") }
local oil = { trans = 0.15, hyd = 0.15 }
local _cab_page2 = cab
function cab(dt, fresh)
	_cab_page2(dt, fresh)
	local kt = if fresh then 1 else 1 - math.exp(-dt / 120)
	oil.trans = ease(oil.trans, shown.temp * 0.92, kt)
	oil.hyd = ease(oil.hyd, math.clamp(shown.temp * 0.85 + 0.12 * shown.hyd, 0, 1), kt)
	turn(G.tach, math.clamp(shown.rpm * 22 / 25, 0, 1) * 160)
	turn(G.spd, math.clamp(shown.spd * TOP * 3.6 / 40, 0, 1) * 160)
	turn(G.cool, shown.temp * 100)
	turn(G.trans, oil.trans * 100)
	turn(G.hyd, oil.hyd * 100)
	turn(G.fuel, shown.fuel * 100)
end

-- ======================================================================
-- Fuel gauge, added after the machine's own cab script above, which is unchanged: the
-- cab it defines last is wrapped here. With the mod loader's extended Luau on it shows,
-- at a forward station, the price to fill. It also sets the dash's own fuel needle
-- (the variable `fuel` above) to the real level.
-- ======================================================================
local fuelCabBody = machine.body("rear")
local FUEL_C_EMPTY_DEG, FUEL_C_FULL_DEG = -88, 88
local fuelCheck = 0
local fuelNear = false

local function fuelCLitres(): number
    local s = (machine.joint("fuel_level") - FUEL_C_EMPTY_DEG) / (FUEL_C_FULL_DEG - FUEL_C_EMPTY_DEG)
    return math.clamp(s, 0, 1) * tune.tank_l
end

local function fuelGauge(dt: number, fresh: boolean)
    if loader == nil or loader.gauge == nil then return end
    local l = fuelCLitres()
    -- (the level itself is shown by the render script, in first and third person)
    if world == nil or world.nearest == nil or loader.show == nil then return end
    fuelCheck -= dt
    if fresh or fuelCheck <= 0 then
        fuelCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelCabBody:position(), "forward_station")
        fuelNear = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
        -- RGC pumps and tanks: where the site has them they are the place to fill
        local okp, p, pd = pcall(world.nearest, fuelCabBody:position(), "asp_rgc_fuel")
        if okp and p ~= nil and type(pd) == "number" then
            fuelNear = pd <= tune.pump_m or (fuelNear and tune.pumps_only < 0.5)
        end
    end
    if fuelNear and l < tune.tank_l - 0.5 then
        local cost = (tune.tank_l - l) * tune.price_per_l
        pcall(loader.show, "bigdig988_fuel", string.format("Hold Refuel: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuel = math.clamp(fuelCLitres() / tune.tank_l, 0.08, 1) -- the dash's own fuel needle reads it
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end
