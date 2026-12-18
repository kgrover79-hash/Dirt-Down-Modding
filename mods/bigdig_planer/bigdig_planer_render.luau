-- Big Dig Cold Planer: drawn motion (render script, on every game that has the machine).
--   * the drum turns while the engine runs and the drum is down;
--   * the loading conveyor swings and raises as its two hidden dials say;
--   * each pod's shoes creep round with its side's belt, and the idlers turn.
local PITCH = 0.181606
local IDLER_R = 0.3000
local SHOES = {
    { name = "ps_fl_00", side = 1, turn = 34.6841 },
    { name = "ps_fl_01", side = 1, turn = 0.6937 },
    { name = "ps_fl_02", side = 1, turn = 0.6937 },
    { name = "ps_fl_03", side = 1, turn = 0.6937 },
    { name = "ps_fl_04", side = 1, turn = 0.6937 },
    { name = "ps_fl_05", side = 1, turn = 0.6937 },
    { name = "ps_fl_06", side = 1, turn = 0.6937 },
    { name = "ps_fl_07", side = 1, turn = 0.6937 },
    { name = "ps_fl_08", side = 1, turn = 0.6937 },
    { name = "ps_fl_09", side = 1, turn = 6.5795 },
    { name = "ps_fl_10", side = 1, turn = 34.6841 },
    { name = "ps_fl_11", side = 1, turn = 34.6841 },
    { name = "ps_fl_12", side = 1, turn = 34.6841 },
    { name = "ps_fl_13", side = 1, turn = 34.6841 },
    { name = "ps_fl_14", side = 1, turn = 34.6841 },
    { name = "ps_fl_15", side = 1, turn = 0.6937 },
    { name = "ps_fl_16", side = 1, turn = 0.6937 },
    { name = "ps_fl_17", side = 1, turn = 0.6937 },
    { name = "ps_fl_18", side = 1, turn = 0.6937 },
    { name = "ps_fl_19", side = 1, turn = 0.6937 },
    { name = "ps_fl_20", side = 1, turn = 0.6937 },
    { name = "ps_fl_21", side = 1, turn = 0.6937 },
    { name = "ps_fl_22", side = 1, turn = 0.6937 },
    { name = "ps_fl_23", side = 1, turn = 6.5795 },
    { name = "ps_fl_24", side = 1, turn = 34.6841 },
    { name = "ps_fl_25", side = 1, turn = 34.6841 },
    { name = "ps_fl_26", side = 1, turn = 34.6841 },
    { name = "ps_fl_27", side = 1, turn = 34.6841 },
    { name = "ps_fr_00", side = 2, turn = 34.6841 },
    { name = "ps_fr_01", side = 2, turn = 0.6937 },
    { name = "ps_fr_02", side = 2, turn = 0.6937 },
    { name = "ps_fr_03", side = 2, turn = 0.6937 },
    { name = "ps_fr_04", side = 2, turn = 0.6937 },
    { name = "ps_fr_05", side = 2, turn = 0.6937 },
    { name = "ps_fr_06", side = 2, turn = 0.6937 },
    { name = "ps_fr_07", side = 2, turn = 0.6937 },
    { name = "ps_fr_08", side = 2, turn = 0.6937 },
    { name = "ps_fr_09", side = 2, turn = 6.5795 },
    { name = "ps_fr_10", side = 2, turn = 34.6841 },
    { name = "ps_fr_11", side = 2, turn = 34.6841 },
    { name = "ps_fr_12", side = 2, turn = 34.6841 },
    { name = "ps_fr_13", side = 2, turn = 34.6841 },
    { name = "ps_fr_14", side = 2, turn = 34.6841 },
    { name = "ps_fr_15", side = 2, turn = 0.6937 },
    { name = "ps_fr_16", side = 2, turn = 0.6937 },
    { name = "ps_fr_17", side = 2, turn = 0.6937 },
    { name = "ps_fr_18", side = 2, turn = 0.6937 },
    { name = "ps_fr_19", side = 2, turn = 0.6937 },
    { name = "ps_fr_20", side = 2, turn = 0.6937 },
    { name = "ps_fr_21", side = 2, turn = 0.6937 },
    { name = "ps_fr_22", side = 2, turn = 0.6937 },
    { name = "ps_fr_23", side = 2, turn = 6.5795 },
    { name = "ps_fr_24", side = 2, turn = 34.6841 },
    { name = "ps_fr_25", side = 2, turn = 34.6841 },
    { name = "ps_fr_26", side = 2, turn = 34.6841 },
    { name = "ps_fr_27", side = 2, turn = 34.6841 },
    { name = "ps_rl_00", side = 1, turn = 34.6841 },
    { name = "ps_rl_01", side = 1, turn = 0.6937 },
    { name = "ps_rl_02", side = 1, turn = 0.6937 },
    { name = "ps_rl_03", side = 1, turn = 0.6937 },
    { name = "ps_rl_04", side = 1, turn = 0.6937 },
    { name = "ps_rl_05", side = 1, turn = 0.6937 },
    { name = "ps_rl_06", side = 1, turn = 0.6937 },
    { name = "ps_rl_07", side = 1, turn = 0.6937 },
    { name = "ps_rl_08", side = 1, turn = 0.6937 },
    { name = "ps_rl_09", side = 1, turn = 6.5795 },
    { name = "ps_rl_10", side = 1, turn = 34.6841 },
    { name = "ps_rl_11", side = 1, turn = 34.6841 },
    { name = "ps_rl_12", side = 1, turn = 34.6841 },
    { name = "ps_rl_13", side = 1, turn = 34.6841 },
    { name = "ps_rl_14", side = 1, turn = 34.6841 },
    { name = "ps_rl_15", side = 1, turn = 0.6937 },
    { name = "ps_rl_16", side = 1, turn = 0.6937 },
    { name = "ps_rl_17", side = 1, turn = 0.6937 },
    { name = "ps_rl_18", side = 1, turn = 0.6937 },
    { name = "ps_rl_19", side = 1, turn = 0.6937 },
    { name = "ps_rl_20", side = 1, turn = 0.6937 },
    { name = "ps_rl_21", side = 1, turn = 0.6937 },
    { name = "ps_rl_22", side = 1, turn = 0.6937 },
    { name = "ps_rl_23", side = 1, turn = 6.5795 },
    { name = "ps_rl_24", side = 1, turn = 34.6841 },
    { name = "ps_rl_25", side = 1, turn = 34.6841 },
    { name = "ps_rl_26", side = 1, turn = 34.6841 },
    { name = "ps_rl_27", side = 1, turn = 34.6841 },
    { name = "ps_rr_00", side = 2, turn = 34.6841 },
    { name = "ps_rr_01", side = 2, turn = 0.6937 },
    { name = "ps_rr_02", side = 2, turn = 0.6937 },
    { name = "ps_rr_03", side = 2, turn = 0.6937 },
    { name = "ps_rr_04", side = 2, turn = 0.6937 },
    { name = "ps_rr_05", side = 2, turn = 0.6937 },
    { name = "ps_rr_06", side = 2, turn = 0.6937 },
    { name = "ps_rr_07", side = 2, turn = 0.6937 },
    { name = "ps_rr_08", side = 2, turn = 0.6937 },
    { name = "ps_rr_09", side = 2, turn = 6.5795 },
    { name = "ps_rr_10", side = 2, turn = 34.6841 },
    { name = "ps_rr_11", side = 2, turn = 34.6841 },
    { name = "ps_rr_12", side = 2, turn = 34.6841 },
    { name = "ps_rr_13", side = 2, turn = 34.6841 },
    { name = "ps_rr_14", side = 2, turn = 34.6841 },
    { name = "ps_rr_15", side = 2, turn = 0.6937 },
    { name = "ps_rr_16", side = 2, turn = 0.6937 },
    { name = "ps_rr_17", side = 2, turn = 0.6937 },
    { name = "ps_rr_18", side = 2, turn = 0.6937 },
    { name = "ps_rr_19", side = 2, turn = 0.6937 },
    { name = "ps_rr_20", side = 2, turn = 0.6937 },
    { name = "ps_rr_21", side = 2, turn = 0.6937 },
    { name = "ps_rr_22", side = 2, turn = 0.6937 },
    { name = "ps_rr_23", side = 2, turn = 6.5795 },
    { name = "ps_rr_24", side = 2, turn = 34.6841 },
    { name = "ps_rr_25", side = 2, turn = 34.6841 },
    { name = "ps_rr_26", side = 2, turn = 34.6841 },
    { name = "ps_rr_27", side = 2, turn = 34.6841 },
}
local IDLERS = {
    { name = "pi_fl_0", side = 1 },
    { name = "pi_fl_1", side = 1 },
    { name = "pi_fr_0", side = 2 },
    { name = "pi_fr_1", side = 2 },
    { name = "pi_rl_0", side = 1 },
    { name = "pi_rl_1", side = 1 },
    { name = "pi_rr_0", side = 2 },
    { name = "pi_rr_1", side = 2 },
}

local drum = machine.part("drum")
local slew = machine.part("conv_slew")
local boom = machine.part("conv_boom")
local spin = 0
local rate = 0
for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0 }

function render(dt)
    -- the drum's clutch: in while milling is switched on and the engine runs, wherever the drum stands; it spins up and coasts down
    local want = if machine.running() and machine.joint("mill_switch") > 5 then 600 else 0
    rate += math.clamp(want - rate, -200 * dt, 300 * dt)
    if rate > 0 then
        spin = (spin + dt * rate) % 360
        drum:turn(-spin)
    end
    slew:turn(machine.joint("conv_swing"))
    boom:turn(-machine.joint("conv_raise"))

    local l, r = machine.track_speed()
    travel[1] += l * dt
    travel[2] += r * dt
    local share = { (travel[1] % PITCH) / PITCH, (travel[2] % PITCH) / PITCH }
    for _, s in SHOES do
        s.part:turn(share[s.side] * s.turn)
    end
    for _, s in IDLERS do
        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end
end
