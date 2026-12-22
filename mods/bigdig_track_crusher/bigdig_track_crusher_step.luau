--!strict
-- Big Dig tracked crusher, step script.
--  * Modes, by the panel's Transport mode toggle, only while the engine runs. Transport: the wings and the flap fold
--    up, then the plant rises on its lift. Work: the plant sits down, then the wings and the flap fold down.
--  * The plant (both belts, both intakes, the jaw and the shaker) spins up over tune.spin_up while the engine runs,
--    the Crusher switch is on and the crusher stands set up to work, and down again otherwise. The shaft value
--    carries its share to the render script and every other player's game.
--  * The stacker's ram follows its lever while the engine runs.
--  * The travel brake (the drive's, by the park value) comes on once both travel levers have rested a moment, while
--    the engine is off and while Brake is held, as the excavators' spring brake does.
--  * Load-out (the blue button): the belts and intakes run only while a truck or another machine stands under the
--    stacker's head. The tracks body asks Body:bears of level slabs stacked under the head, a few each tick, from
--    just under it down to 1 m over the ground; the flow keeps on HOLD_S past the last hit so a truck can shuffle.
-- Every plant control is on the side panel: a seat's control reads 0 while nobody stands at the seat.
local main = machine.belt("main")
local stack = machine.belt("stack")
local feed = machine.intake("feed")
local transfer = machine.intake("transfer")
local rock = machine.jaw("rock")
local shake = machine.shaker("shake")
local shaft = machine.value("shaft")
local park = machine.value("park")
local stackerRam = machine.ram("stacker_ram")
local liftRam = machine.ram("lift_ram")
local tracks = machine.body("tracks")
local stackerBody = machine.body("stacker")
local HEAD = vector.create(0.000, 2.781, 8.560)   -- the head pulley from the stacker's origin, drawn pose
local AHEAD = 1.0          -- the probe's middle, this far past the head along the stacker's line on the level
local ACROSS, ALONG = 0.9, 1.2
local STEP_Y, TOP_Y, MIN_H = 0.15, 0.30, 1.0
local PER_TICK = 8
local HOLD_S = 1.5
local probeK = 0
local sinceHit = math.huge
local gate = 0
local waiting = false
local wingL = machine.ram("wing_l_ram")
local wingR = machine.ram("wing_r_ram")
local flap = machine.ram("flap_ram")
local _, LIFT_UP = machine.joint_range("lift")
local WING_UP = 80.000
local FLAP_UP = 90.000
local PARK_S = 0.3
local DEAD = 0.04
local spin = 0
local rest = 0
local wasReady = nil
local setUp = false      -- latched once the plant is down and the wings and flap are out, until Transport mode

-- Ask a ram toward a target, slowing over the last `slow` of the way; true once within a tenth of that.
local function toward(ram: any, joint: string, target: number, slow: number): boolean
	local e = target - machine.joint(joint)
	ram:ask(math.clamp(e / slow, -1, 1))
	return math.abs(e) < slow * 0.1
end

function start(how: string)
	spin = if how == "taken" then shaft:get() else 0
	shaft:set(spin)
	-- a new, respawned or placed one is built folded and raised: its switch says so
	if how == "new" or how == "stood" or how == "site" then
		machine.latch("transport")
	end
end

function step(dt: number)
	local running = machine.running()
	local transport = machine.lever("transport") > 0.5
	local ready = false
	if running then
		if transport then
			setUp = false
			local a = toward(wingL, "wing_l", WING_UP, 6)
			local b = toward(wingR, "wing_r", WING_UP, 6)
			local c = toward(flap, "flap", FLAP_UP, 6)
			if a and b and c then
				toward(liftRam, "lift", LIFT_UP, 0.05)
			else
				liftRam:ask(0)
			end
		else
			if toward(liftRam, "lift", 0, 0.05) then
				local a = toward(wingL, "wing_l", 0, 6)
				local b = toward(wingR, "wing_r", 0, 6)
				local c = toward(flap, "flap", 0, 6)
				-- once out, the plant stays set up while the loaded wings settle a little off their stops
				if a and b and c then setUp = true end
			else
				wingL:ask(0)
				wingR:ask(0)
				flap:ask(0)
			end
		end
		stackerRam:ask(machine.lever("stacker") * tune.stacker_rate)
	else
		liftRam:ask(0)
		wingL:ask(0)
		wingR:ask(0)
		flap:ask(0)
		stackerRam:ask(0)
	end
	ready = setUp and not transport
	if ready ~= wasReady and wasReady ~= nil and running then
		machine.toast(if ready then "Crusher set up to work" else "Crusher folding for travel")
	end
	wasReady = ready

	local on = ready and machine.lever("plant") > 0.5
	spin = math.clamp(spin + (if on then dt else -dt) / tune.spin_up, 0, 1)

	-- load-out: is anything but the ground under the stacker's head?
	local loadout = machine.lever("loadout") > 0.5
	sinceHit += dt
	if loadout and spin > 0 then
		local f = stackerBody:forward()
		local head = stackerBody:position() - stackerBody:right() * HEAD.x + stackerBody:up() * HEAD.y + f * HEAD.z
		local flat = vector.create(f.x, 0, f.z)
		if vector.magnitude(flat) > 0.01 then head += vector.normalize(flat) * AHEAD end
		local d = head - tracks:position()
		local at = vector.create(-vector.dot(d, tracks:right()), vector.dot(d, tracks:up()), vector.dot(d, tracks:forward()))
		for _ = 1, PER_TICK do
			local p = at - vector.create(0, TOP_Y + probeK * STEP_Y, 0)
			if probeK > 60 or tracks:height(p) < MIN_H then
				probeK = 0
			else
				probeK += 1
				if tracks:bears(p, ACROSS, ALONG) then sinceHit = 0 end
			end
		end
	end
	local target = not loadout or sinceHit < HOLD_S
	gate = math.clamp(gate + (if target then dt else -dt) / 0.5, 0, 1)
	local w = on and loadout and not target
	if w and not waiting then machine.toast("Stacker waiting for a truck under it") end
	waiting = w
	local flow = spin * gate
	stack:run(flow)
	main:run(flow)
	transfer:run(flow)
	feed:run(flow)
	rock:run(spin)
	shake:run(spin, 1)
	shaft:set(spin)

	local moving = math.abs(machine.lever("throttle")) > DEAD or math.abs(machine.lever("steer")) > DEAD
	if moving then rest = 0 else rest += dt end
	park:set(if rest >= PARK_S or not running or machine.lever("brake") > 0.5 then 1 else 0)
end
