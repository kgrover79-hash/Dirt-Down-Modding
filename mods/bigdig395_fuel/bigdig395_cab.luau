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
local SLEW = { "slew_joint", "slew2_joint", "slew3_joint", "slew4_joint", "slew5_joint" }
local RANGE = { 0.5, 0.75 }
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
-- at a forward station, the price to fill, and the level too if tune.fuel_gauge is 1 (off by
-- default: the fuel HUD shows it). It also sets the dash's own fuel needle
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

local function fuelGauge(dt: number, fresh: boolean)
    if loader == nil or loader.gauge == nil then return end
    local l = fuelCLitres()
    if tune.fuel_gauge >= 0.5 then
        pcall(loader.gauge, "bigdig395_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
    end

    if world == nil or world.nearest == nil or loader.show == nil then return end
    fuelCheck -= dt
    if fresh or fuelCheck <= 0 then
        fuelCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelCabBody:position(), "forward_station")
        fuelNear = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
    end
    if fuelNear and l < tune.tank_l - 0.5 then
        local cost = (tune.tank_l - l) * tune.price_per_l
        pcall(loader.show, "bigdig395_fuel", string.format("Hold Refuel: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuel = math.clamp(fuelCLitres() / tune.tank_l, 0.08, 1) -- the dash's own fuel needle reads it
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end
