--!nonstrict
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


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig additions: the side screen (needles, F/N/R + range, tiles, blade icon, fuel/temp/hyd) and the wipers.
local cab_dozer = cab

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
local SWEEP = { 55, 150 }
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

local TOP2 = math.max(0.5, num(machine.top_speed))
local RANGE = { 0.328, 0.426, 0.574, 0.738, 1.000 }
function cab(dt: number, fresh: boolean)
	cab_dozer(dt, fresh)
	local ok, l, r = pcall(machine.track_speed)
	if not ok or type(l) ~= "number" then l, r = 0, 0 end
	local brakeOn = false
	local h = hands()
	if h then local okb, bv = pcall(function() return h:brake() end) brakeOn = okb and type(bv) == "number" and bv > 0.5 end
	display(dt, fresh, {
		rpm = num(machine.rpm) / math.max(1000, tune.rev_full),
		spd = math.max(math.abs(l), math.abs(r)) / TOP2,
		dir = direction(hand("throttle"), 0.5 * (l + r)), gear = gearIndex(RANGE, hand("range")),
		t1 = brakeOn, t2 = hand("float") > 0.5, att = -num(machine.joint, "lift"),
		work = math.max(math.abs(hand("blade_lift")), math.abs(hand("blade_tilt")), math.abs(hand("blade_pitch"))),
		load = math.clamp(math.abs(num(machine.drive_load)), 0, 1),
	})
	wipe(dt)
end

-- ======================================================================
-- Fuel gauge, added after the machine's own cab script above, which is unchanged: the
-- cab it defines last is wrapped here. With the mod loader's extended Luau on it shows,
-- at a forward station, the price to fill, and the level too if tune.fuel_gauge is 1 (off by
-- default: the fuel HUD shows it). It also sets the dash's own fuel needle
-- (the variable `fuel` above) to the real level.
-- ======================================================================
local fuelCabBody = machine.body("hull")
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
        pcall(loader.gauge, "bigdig_d11_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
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
        pcall(loader.show, "bigdig_d11_fuel", string.format("Hold Refuel: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuel = math.clamp(fuelCLitres() / tune.tank_l, 0.08, 1) -- the dash's own fuel needle reads it
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end
