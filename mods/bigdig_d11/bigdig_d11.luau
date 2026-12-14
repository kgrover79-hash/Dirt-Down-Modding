-- The crawler dozer's simulation script, the item's [scripts] step: what this dozer does with its blade that is its own and no
-- system of the game's. step(dt) runs once a tick on the game that simulates the dozer, before its rams step and before
-- the physics, and never on a watching game. Everything the game does for every machine stays the game's: the rams'
-- hydraulics, the engine, the tracks in the soil, the grade sticks and the player's controls.
--
-- What it does, each tick:
--   the grade hold's servo: with the hold engaged, the lift (and, locked, the tilt) asked on the edge's error in place
--   of the hand, at the rams' rated rate; the hand or float lets the hold go;
--   float: the lift ram's valve put in its float position, the ground carrying the blade, after lowering a blade floated
--   in the air to its stop until the plate meets the ground; a raise of the blade by hand lets the float switch go;
--   the Z bar: the blade's `level` turn set to what the lift ram is commanded to this tick, so the plate holds its
--   attitude in the hull's frame however the arms lift.
-- A ram this script does not ask in a step takes its row's ask, the hand's, so the dozer drives and digs by hand with
-- this script stopped; only the hold, float and the levelling go with it. Its figures, the hold's gain and release and
-- the float's band at the stop, are the item's [tune] entries, read each step so the tuning shelf's sliders take at once.

local lift = machine.ram("lift_ram")
local tilt = machine.ram("tilt_ram")
local level = machine.axis("blade_mount.level")
local hold = machine.grade("hold")

local LIFT_MIN = lift:range()
-- The ground's answer a step late: the game's dozer reads it in its postStep, before the World books the tick's, so on
-- this tick's reading the blade would stop lowering a tick before the dozer's (2026-12-09).
local cutBefore = 0

-- Big Dig: a held key reads a steady half lever on a mod machine; ramp it to a full lever over 0.3 s as
-- the game's own machines do with a held key. A stick or a pad, which reads anything else, passes.
local KEY_RAMP_S = 0.3
local keyState = {}
local function keyed(name: string, dt: number): number
	local v = machine.lever(name)
	local st = keyState[name]
	if st == nil then st = { t = 0 }; keyState[name] = st end
	if math.abs(math.abs(v) - 0.5) < 0.002 then
		st.t = math.min(st.t + dt, KEY_RAMP_S)
		return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
	end
	st.t = 0
	return v
end
local pitch = machine.ram("pitch_ram")

function step(dt: number)
	local cut = cutBefore
	cutBefore = machine.cut_force()
	local handLift = keyed("blade_lift", dt)
	local handTilt = keyed("blade_tilt", dt)
	-- Any raise of the blade by hand switches float off, as the game's seat drops its Float on a raise of the Lift lever:
	-- the switch's latch is let go for the ticks after, and this tick reads float off already.
	local latched = machine.lever("float") > 0
	if latched and handLift > 0 then
		machine.release("float")
	end
	local floating = latched and handLift <= 0
	-- The hold lets go when the hand takes the lift, or the tilt it has locked, past a tenth of a lever, or float goes on:
	-- under that the servo overrides the hand, so a brushed joystick does not drop it.
	if math.abs(handLift) > tune.hold_release or (hold:locked() and math.abs(handTilt) > tune.hold_release) or floating then
		hold:let_go()
	end
	if floating then
		-- A real float valve lets the blade down on its own weight. One switched to float in the air is driven down
		-- at the lever's rate first, so it reaches the ground rather than dropping onto it.
		if cut <= 0 and machine.joint("lift") > LIFT_MIN + tune.float_at_stop_deg then
			lift:ask(-1)
		else
			lift:float()
		end
	elseif hold:engaged() then
		-- Grade control drives the valves itself, at their full rated rate whatever the seat's Hydraulic speed.
		lift:ask(math.clamp(tune.hold_gain * hold:error(), -1, 1), 1)
		if hold:locked() then
			tilt:ask(math.clamp(tune.hold_gain * hold:cross_error(), -1, 1), 1)
		end
	end
	-- The Z bar: the pitch linkage turns the plate back by what the arms turn, so the cut angle stays put through a lift.
	-- After the asks above, so it is this tick's stroke and flow the lift ram will be driven to.
	if not floating and not hold:engaged() then
		lift:ask(handLift)
	end
	if not (hold:engaged() and hold:locked()) then
		tilt:ask(handTilt)
	end
	pitch:ask(keyed("blade_pitch", dt))
	level:set(lift:command())
end
