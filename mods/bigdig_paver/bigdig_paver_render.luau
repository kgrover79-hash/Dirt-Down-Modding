-- Big Dig Slipform Paver: the spreader augers turn while the engine runs and the mould is down (render script, on
-- every game that has the machine).
local left = machine.part("auger_l")
local right = machine.part("auger_r")
local angle = 0

function render(dt)
    if machine.running() and machine.joint("mould_lift") < 0.25 then
        angle = (angle + dt * 200) % 360
        left:turn(angle)
        right:turn(-angle)
    end
end
