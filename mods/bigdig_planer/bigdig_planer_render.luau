-- Big Dig Cold Planer: drawn motion (render script, on every game that has the machine).
--   * the drum turns while the engine runs and milling is on;
--   * the side plates ride the ground beside the cut;
--   * (the loading conveyor is drawn by its own bodies, the wheels by the game).
local drum = machine.part("drum")
local floats = { machine.part("float_l"), machine.part("float_r") }
local spin = 0
local rate = 0

function render(dt)
    -- the drum's clutch: in while milling is switched on and the engine runs, wherever the drum stands; it spins up and coasts down
    local want = if machine.running() and machine.joint("mill_switch") > 5 then 600 else 0
    rate += math.clamp(want - rate, -200 * dt, 300 * dt)
    if rate > 0 then
        spin = (spin + dt * rate) % 360
        drum:turn(-spin)
    end

    -- the side plates ride the ground beside the cut: up by the drum's depth under the wheels
    local depth = math.max(0, -machine.joint("drum_lift"))
    for _, f in floats do f:slide(vector.create(0, depth, 0)) end
end
