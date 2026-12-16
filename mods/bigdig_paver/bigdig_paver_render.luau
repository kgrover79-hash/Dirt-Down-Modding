-- Big Dig Slipform Paver: drawn motion (render script, on every game that has the machine).
--   * the spreader augers turn while the engine runs and the mould is down;
--   * the four track pods swing about their legs with the turn the belts make (the machine steers by its belts,
--     the game's only tracked steering): all-steer swings front and rear pods opposite ways, front-steer the front
--     pair only, rear-steer the rear pair only, as the hidden steer_mode dial says.
local PITCH = 0.189678
local IDLER_R = 0.3600
local SHOES = {
    { name = "ps_fl_00", side = 1, turn = 30.1882 },
    { name = "ps_fl_01", side = 1, turn = 0.7245 },
    { name = "ps_fl_02", side = 1, turn = 0.7245 },
    { name = "ps_fl_03", side = 1, turn = 0.7245 },
    { name = "ps_fl_04", side = 1, turn = 0.7245 },
    { name = "ps_fl_05", side = 1, turn = 0.7245 },
    { name = "ps_fl_06", side = 1, turn = 0.7245 },
    { name = "ps_fl_07", side = 1, turn = 13.9651 },
    { name = "ps_fl_08", side = 1, turn = 30.1882 },
    { name = "ps_fl_09", side = 1, turn = 30.1882 },
    { name = "ps_fl_10", side = 1, turn = 30.1882 },
    { name = "ps_fl_11", side = 1, turn = 30.1882 },
    { name = "ps_fl_12", side = 1, turn = 30.1882 },
    { name = "ps_fl_13", side = 1, turn = 15.0941 },
    { name = "ps_fl_14", side = 1, turn = 0.7245 },
    { name = "ps_fl_15", side = 1, turn = 0.7245 },
    { name = "ps_fl_16", side = 1, turn = 0.7245 },
    { name = "ps_fl_17", side = 1, turn = 0.7245 },
    { name = "ps_fl_18", side = 1, turn = 0.7245 },
    { name = "ps_fl_19", side = 1, turn = 0.7245 },
    { name = "ps_fl_20", side = 1, turn = 29.0591 },
    { name = "ps_fl_21", side = 1, turn = 30.1882 },
    { name = "ps_fl_22", side = 1, turn = 30.1882 },
    { name = "ps_fl_23", side = 1, turn = 30.1882 },
    { name = "ps_fl_24", side = 1, turn = 30.1882 },
    { name = "ps_fr_00", side = 2, turn = 30.1882 },
    { name = "ps_fr_01", side = 2, turn = 0.7245 },
    { name = "ps_fr_02", side = 2, turn = 0.7245 },
    { name = "ps_fr_03", side = 2, turn = 0.7245 },
    { name = "ps_fr_04", side = 2, turn = 0.7245 },
    { name = "ps_fr_05", side = 2, turn = 0.7245 },
    { name = "ps_fr_06", side = 2, turn = 0.7245 },
    { name = "ps_fr_07", side = 2, turn = 13.9651 },
    { name = "ps_fr_08", side = 2, turn = 30.1882 },
    { name = "ps_fr_09", side = 2, turn = 30.1882 },
    { name = "ps_fr_10", side = 2, turn = 30.1882 },
    { name = "ps_fr_11", side = 2, turn = 30.1882 },
    { name = "ps_fr_12", side = 2, turn = 30.1882 },
    { name = "ps_fr_13", side = 2, turn = 15.0941 },
    { name = "ps_fr_14", side = 2, turn = 0.7245 },
    { name = "ps_fr_15", side = 2, turn = 0.7245 },
    { name = "ps_fr_16", side = 2, turn = 0.7245 },
    { name = "ps_fr_17", side = 2, turn = 0.7245 },
    { name = "ps_fr_18", side = 2, turn = 0.7245 },
    { name = "ps_fr_19", side = 2, turn = 0.7245 },
    { name = "ps_fr_20", side = 2, turn = 29.0591 },
    { name = "ps_fr_21", side = 2, turn = 30.1882 },
    { name = "ps_fr_22", side = 2, turn = 30.1882 },
    { name = "ps_fr_23", side = 2, turn = 30.1882 },
    { name = "ps_fr_24", side = 2, turn = 30.1882 },
    { name = "ps_rl_00", side = 1, turn = 30.1882 },
    { name = "ps_rl_01", side = 1, turn = 0.7245 },
    { name = "ps_rl_02", side = 1, turn = 0.7245 },
    { name = "ps_rl_03", side = 1, turn = 0.7245 },
    { name = "ps_rl_04", side = 1, turn = 0.7245 },
    { name = "ps_rl_05", side = 1, turn = 0.7245 },
    { name = "ps_rl_06", side = 1, turn = 0.7245 },
    { name = "ps_rl_07", side = 1, turn = 13.9651 },
    { name = "ps_rl_08", side = 1, turn = 30.1882 },
    { name = "ps_rl_09", side = 1, turn = 30.1882 },
    { name = "ps_rl_10", side = 1, turn = 30.1882 },
    { name = "ps_rl_11", side = 1, turn = 30.1882 },
    { name = "ps_rl_12", side = 1, turn = 30.1882 },
    { name = "ps_rl_13", side = 1, turn = 15.0941 },
    { name = "ps_rl_14", side = 1, turn = 0.7245 },
    { name = "ps_rl_15", side = 1, turn = 0.7245 },
    { name = "ps_rl_16", side = 1, turn = 0.7245 },
    { name = "ps_rl_17", side = 1, turn = 0.7245 },
    { name = "ps_rl_18", side = 1, turn = 0.7245 },
    { name = "ps_rl_19", side = 1, turn = 0.7245 },
    { name = "ps_rl_20", side = 1, turn = 29.0591 },
    { name = "ps_rl_21", side = 1, turn = 30.1882 },
    { name = "ps_rl_22", side = 1, turn = 30.1882 },
    { name = "ps_rl_23", side = 1, turn = 30.1882 },
    { name = "ps_rl_24", side = 1, turn = 30.1882 },
    { name = "ps_rr_00", side = 2, turn = 30.1882 },
    { name = "ps_rr_01", side = 2, turn = 0.7245 },
    { name = "ps_rr_02", side = 2, turn = 0.7245 },
    { name = "ps_rr_03", side = 2, turn = 0.7245 },
    { name = "ps_rr_04", side = 2, turn = 0.7245 },
    { name = "ps_rr_05", side = 2, turn = 0.7245 },
    { name = "ps_rr_06", side = 2, turn = 0.7245 },
    { name = "ps_rr_07", side = 2, turn = 13.9651 },
    { name = "ps_rr_08", side = 2, turn = 30.1882 },
    { name = "ps_rr_09", side = 2, turn = 30.1882 },
    { name = "ps_rr_10", side = 2, turn = 30.1882 },
    { name = "ps_rr_11", side = 2, turn = 30.1882 },
    { name = "ps_rr_12", side = 2, turn = 30.1882 },
    { name = "ps_rr_13", side = 2, turn = 15.0941 },
    { name = "ps_rr_14", side = 2, turn = 0.7245 },
    { name = "ps_rr_15", side = 2, turn = 0.7245 },
    { name = "ps_rr_16", side = 2, turn = 0.7245 },
    { name = "ps_rr_17", side = 2, turn = 0.7245 },
    { name = "ps_rr_18", side = 2, turn = 0.7245 },
    { name = "ps_rr_19", side = 2, turn = 0.7245 },
    { name = "ps_rr_20", side = 2, turn = 29.0591 },
    { name = "ps_rr_21", side = 2, turn = 30.1882 },
    { name = "ps_rr_22", side = 2, turn = 30.1882 },
    { name = "ps_rr_23", side = 2, turn = 30.1882 },
    { name = "ps_rr_24", side = 2, turn = 30.1882 },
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

local left = machine.part("auger_l")
local right = machine.part("auger_r")
local pods = {
    { part = machine.part("pod_fl"), front = true },
    { part = machine.part("pod_fr"), front = true },
    { part = machine.part("pod_rl"), front = false },
    { part = machine.part("pod_rr"), front = false },
}
local GAUGE = 8.6            -- metres between the belts
local ARM = 2.7              -- each pod's distance from the machine's middle, along it
local MAX_DEG = 40
local angle = 0
local cur = { 0, 0, 0, 0 }

-- the belts: each shoe turns from its place toward the next one's as its side's belt runs a pitch, then starts
-- again (SHOES and IDLERS are made by the build: name, side 1 left 2 right, and the shoe's turn over a pitch)
for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0 }

-- the dials: tach 0-2500 rpm, speed 0-12 km/h, engine load 0-100 %, mould height bottom to top
local dials = {
    rpm = machine.part("gauge_rpm"), speed = machine.part("gauge_speed"),
    load = machine.part("gauge_load"), mould = machine.part("gauge_mould"),
}
local shown = { rpm = 0, speed = 0, load = 0, mould = 0 }

local function needle(name: string, share: number, dt: number)
    share = math.clamp(share, 0, 1)
    shown[name] += (share - shown[name]) * math.min(1, dt * 6)
    dials[name]:turn(-270 * shown[name])
end

local function steerAngle(w: number, v: number, arm: number): number
    if math.abs(w) < 0.004 or arm == 0 then return 0 end
    local a = math.deg(math.atan2(w * arm, math.abs(v)))
    if v < -0.02 then a = -a end
    return math.clamp(a, -MAX_DEG, MAX_DEG)
end

function render(dt)
    if machine.running() and machine.joint("mould_lift") < 0.25 then
        angle = (angle + dt * 200) % 360
        left:turn(angle)
        right:turn(-angle)
    end

    local mode = math.clamp(math.floor((machine.joint("steer_mode") + 15) / 30), 0, 2)
    local l, r = machine.track_speed()
    local v = (l + r) / 2
    local w = (r - l) / GAUGE          -- positive turning left
    local frontArm, rearArm = ARM, -ARM
    if mode == 1 then frontArm, rearArm = 2 * ARM, 0
    elseif mode == 2 then frontArm, rearArm = 0, -2 * ARM end
    local fa = steerAngle(w, v, frontArm)
    local ra = steerAngle(w, v, rearArm)
    for i, pod in pods do
        local target = pod.front and fa or ra
        local step = 70 * dt
        cur[i] += math.clamp(target - cur[i], -step, step)
        pod.part:turn(cur[i])
    end

    travel[1] += l * dt
    travel[2] += r * dt
    local share = { (travel[1] % PITCH) / PITCH, (travel[2] % PITCH) / PITCH }
    for _, s in SHOES do
        s.part:turn(share[s.side] * s.turn)
    end
    for _, s in IDLERS do
        s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
    end

    needle("rpm", machine.rpm() / 2500, dt)
    needle("speed", math.abs(machine.speed()) * 3.6 / 12, dt)
    needle("load", machine.load(), dt)
    needle("mould", (machine.joint("mould_lift") + 0.35) / 0.90, dt)
end
