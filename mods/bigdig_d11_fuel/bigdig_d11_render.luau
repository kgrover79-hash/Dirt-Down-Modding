--!nonstrict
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

function render(dt: number)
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
	engine:load(math.clamp(machine.drive_load() + machine.cut_force() / math.max(1, WEIGHT * tune.cut_grip), 0, 1))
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
local BD = { kind = "d11", t = 0, v = 0, hold = 0, flap = 0, fan = 0, lad = 0, ladhold = 0, slew = nil }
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


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: the push arms pinned to the blade. Each arm turns on its rear trunnion to keep its front ball on the
-- blade's as the blade tilts and pitches, and the cross bar on its hull clevis to keep its end on the right arm.
local bd_pf, bd_bl = machine.body("push_frame"), machine.body("blade")
local BL_O = vector.create(-0.0412, -0.3252, 3.7565)
local ARMS = {
	{ part = bdp("bd_arm_l"), pivot = vector.create(2.10, -0.189, -1.048), ball = vector.create(2.48, -0.33, 3.83) },
	{ part = bdp("bd_arm_r"), pivot = vector.create(-2.14, -0.189, -1.048), ball = vector.create(-2.56, -0.33, 3.83) },
}
local BAR = { part = bdp("bd_brace"), pin = vector.create(0.84, 0.425, 3.075), ball = vector.create(-1.93, -0.015, 3.52) }
-- Body:position() is not the file's origin (the v19/v20 log: the blade stood 2.3 m off), so only the bodies'
-- axes are read: the blade turns about its mount, a fixed point of the push frame, so a point of the blade stands
-- in the push frame at the mount plus the blade's turn relative to the frame applied to it.
local function bd_rel(q)
	local d = -bd_bl:right() * q.x + bd_bl:up() * q.y + bd_bl:forward() * q.z
	return vector.create(-vector.dot(d, bd_pf:right()), vector.dot(d, bd_pf:up()), vector.dot(d, bd_pf:forward()))
end
local function bd_on_blade(p)
	return BL_O + bd_rel(p - BL_O)
end
local function bd_arms()
	local pitch_r = 0
	for i, a in ARMS do
		local v0 = a.ball - a.pivot
		local v = bd_on_blade(a.ball) - a.pivot
		local pitch = math.deg(math.atan2(v.y, v.z) - math.atan2(v0.y, v0.z))
		local toe = math.deg(math.atan2(v.x, v.z) - math.atan2(v0.x, v0.z))
		if pitch ~= pitch or math.abs(pitch) > 30 then pitch, toe = 0, 0 end
		if a.part then pcall(function() a.part:turn(pitch, toe) end) end
		if i == 2 then pitch_r = pitch end
	end
	if BAR.part then
		local p = math.rad(pitch_r)
		local r = BAR.ball - ARMS[2].pivot
		local b = ARMS[2].pivot + vector.create(r.x, r.y * math.cos(p) + r.z * math.sin(p), r.z * math.cos(p) - r.y * math.sin(p))
		local d0, d = BAR.ball - BAR.pin, b - BAR.pin
		local lift = math.deg(math.atan2(d.y, -d.x) - math.atan2(d0.y, -d0.x))
		pcall(function() BAR.part:turn(lift) end)
	end
end

local bd_render_arms = render
function render(dt)
	bd_render_arms(dt)
	bd_arms()
end

-- ======================================================================
-- Fuel billing (multiplayer-safe), added after the machine's own render script above,
-- which is unchanged: the render it defines last is wrapped here. With the mod loader's
-- extended Luau on, the host's game watches the synced fuel hinge rise and takes the
-- price of what was added; every game logs what it saw bought when tune.fuel_log is on.
-- ======================================================================
local FUEL_RLABEL = "Big Dig D11"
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

local fuelOriginalRender = render
function render(dt)
    fuelOriginalRender(dt)
    fuelBill(dt)
end
