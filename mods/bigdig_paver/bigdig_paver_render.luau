-- Big Dig Slipform Paver: drawn motion (render script, on every game that has the machine).
--   * the spreader augers turn while the engine runs and the mould is down;
--   * the four track pods swing about their legs with the turn the belts make (the machine steers by its belts,
--     the game's only tracked steering): all-steer swings front and rear pods opposite ways, front-steer the front
--     pair only, rear-steer the rear pair only, as the hidden steer_mode dial says; transport (its dial 0 to 90)
--     swings all four round 90 degrees.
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
    local travel = math.clamp(machine.joint("transport") / 90, 0, 1)
    local l, r = machine.track_speed()
    local v = (l + r) / 2
    local w = (r - l) / GAUGE          -- positive turning left
    local frontArm, rearArm = ARM, -ARM
    if mode == 1 then frontArm, rearArm = 2 * ARM, 0
    elseif mode == 2 then frontArm, rearArm = 0, -2 * ARM end
    local fa = steerAngle(w, v, frontArm)
    local ra = steerAngle(w, v, rearArm)
    for i, pod in pods do
        local target = (pod.front and fa or ra) * (1 - travel) + 90 * travel
        local step = 70 * dt
        cur[i] += math.clamp(target - cur[i], -step, step)
        pod.part:turn(cur[i])
    end
end
