--!strict
-- Big Dig tracked crusher, render script: the flywheels turning at tune.jaw_rpm by the plant's share, the crushing
-- loop by that share and the rock-in-the-jaw loop while the jaw chews.
local shaft = machine.value("shaft")
local flywheels = { machine.part("flywheel_l"), machine.part("flywheel_r") }
local crushing = machine.voice("crushing")
local crushingRock = machine.voice("crushing_rock")
local rock = machine.jaw("rock")
local X = vector.create(1, 0, 0)
local turn = 0

function render(dt: number)
	local share = shaft:get()
	crushing:play(share)
	crushingRock:play(if rock:chewing() then share else 0)
	turn = (turn + 2 * math.pi * tune.jaw_rpm / 60 * share * dt) % (2 * math.pi)
	for _, f in flywheels do
		f:spin(math.deg(turn), X)
	end
end
