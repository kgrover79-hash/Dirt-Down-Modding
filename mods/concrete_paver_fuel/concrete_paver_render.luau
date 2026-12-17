-- Concrete Paver: drawn motion (render script, on every game that has the machine).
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

-- each reading has one place in the cab. The console: tach 0-2500 rpm, engine load 0-100 %, the tracks' speeds, and
-- the screen's coolant and hydraulic oil temperatures. The tablet: paving speed, the mould's height (and fuel).
local dials = { rpm = machine.part("gauge_rpm"), load = machine.part("gauge_load") }
local shown = { rpm = 0, load = 0, tab_speed = 0, tab_mould = 0, trk_l = 0, trk_r = 0 }

-- the two tracks' speeds (0-1.5 m/s), and the screen's bar graphs, ten lit segments each, a segment face-out (lit)
-- once the reading passes its middle. The temperatures are the engine's and the hydraulics' warm-up: cold at the
-- start, they climb while the engine runs (the coolant in about a minute and a half, the oil slower), sit mid-scale
-- and creep up under load, and fall back once it's off.
dials.trk_l = machine.part("gauge_trk_l")
dials.trk_r = machine.part("gauge_trk_r")
local BAR_N = 10
local bars = { coolant = {}, hydoil = {} }
for k = 1, BAR_N do
    bars.coolant[k] = machine.part("gauge_bar_coolant_" .. k)
    bars.hydoil[k] = machine.part("gauge_bar_hydoil_" .. k)
end
local temp = { coolant = 0.08, hydoil = 0.06 }

-- v19: what the console's switches and the step script's dials drive. Lamps and LEDs are tiles lit on their face,
-- turned face-out (0) or back-out (180); the beacons' eight lens tiles chase round; the rest turn about their axes.
local function parts(prefix: string, names)
    local out = {}
    for _, n in names do table.insert(out, machine.part(prefix .. n)) end
    return out
end
local function numbered(prefix: string, n: number, fmt: string)
    local out = {}
    for i = 0, n - 1 do table.insert(out, machine.part(prefix .. string.format(fmt, i))) end
    return out
end
local lightsLamps = parts("gauge_lt_", { "head_16", "head_38", "bar", "front_l", "front_r", "tail_l", "tail_r", "plow_l", "plow_r" })
local workLamps = parts("gauge_lt_", { "work_22", "work_32" })
local backupLamps = parts("gauge_lt_", { "back_16", "back_38" })
local beacons = { numbered("gauge_bcn_cab_", 8, "%d"), numbered("gauge_bcn_tank_", 8, "%d") }
local rockers = parts("sw_", { "lights", "beacon", "work", "vibr", "mist" })
local rockerLeds = parts("gauge_led_", { "lights", "beacon", "work", "vibr", "mist" })
local keyTurn = machine.part("key_turn")
local estopLed = machine.part("gauge_led_estop")
local warnLeds = parts("gauge_warn_", { "cool", "hyd", "lug", "vibr", "stop" })
local lineLeds = parts("gauge_line_", { "l", "c", "r" })
local vibs = numbered("vib_", 15, "%02d")
local tamper = machine.part("tamper")
local mistFans = numbered("spray_m_", 14, "%02d")
local cureFans = numbered("spray_c_", 15, "%02d")
local wands = parts("wand_", { "lf", "lr", "rf", "rr" })
local WAND_SIDE = { 1, 1, -1, -1 }
local rainCap = machine.part("rain_cap")
local cartWheels = { machine.part("cart_wheel_l"), machine.part("cart_wheel_r") }
local tines = machine.part("cart_tines")
local engineVoice = nil
local beeper = nil
do
    local ok, v = pcall(machine.voice, "engine_voice")
    if ok then engineVoice = v end
    ok, v = pcall(machine.voice, "beeper")
    if ok then beeper = v end
end
local beepT = 0
local lugFor = 0
local capOpen = 0            -- the rain cap's opening, degrees, smoothed
local tineDown = 0           -- 0 raised, 1 on the slab
local fansOn = { mist = false, cure = false }
local function show(list, on: boolean)
    for _, p in list do p:turn(if on then 0 else 180) end
end
local function bits(joint: string): number
    return math.clamp(math.floor((machine.joint(joint) + 2) / 4), 0, 15)
end
local function bar(list, share: number)
    for k = 1, BAR_N do
        list[k]:turn(if share >= (k - 0.5) / BAR_N then 0 else 180)
    end
end

-- the cab tablet, right of the seat: two needles (travel speed 0-60 m/min, the mould's height) and lamps. Each lamp
-- is a thin tile lit on its face and dark on its back, turned face-out (on) or back-out (off) about its own axis.
dials.tab_speed = machine.part("gauge_tab_speed")
dials.tab_mould = machine.part("gauge_tab_mould")
local LAMPS = { "pave", "lock", "travel", "warn", "engine", "all", "front", "rear" }
local lamps = {}
for _, n in LAMPS do lamps[n] = machine.part("gauge_tab_l_" .. n) end
local lampOn = {}

-- v15: the feel. The augers spin up and down with weight instead of snapping on, faster with the revs and the
-- creep; the dash shakes while the vibrators run (engine on, mould down); and at engine start the needles sweep
-- full scale and back, a gauge self-test.
local augerSpeed = 0         -- degrees a second, smoothed
local t = 0
local wasRunning = false
local sweep = -1             -- seconds into the start-up sweep, -1 none
local SWEEP_S = 1.4

local function needle(name: string, share: number, dt: number, shake: number)
    share = math.clamp(share, 0, 1)
    shown[name] += (share - shown[name]) * math.min(1, dt * 6)
    local s = shown[name]
    if sweep >= 0 then
        -- up to full scale over the first half, back down over the second
        s = math.max(s, math.sin(math.clamp(sweep / SWEEP_S, 0, 1) * math.pi))
    end
    if shake > 0 then
        s += shake * (0.6 * math.sin(t * 47.0) + 0.4 * math.sin(t * 71.3 + 1.7))
    end
    dials[name]:turn(-270 * math.clamp(s, 0, 1.02))
end

local function steerAngle(w: number, v: number, arm: number): number
    if math.abs(w) < 0.004 or arm == 0 then return 0 end
    local a = math.deg(math.atan2(w * arm, math.abs(v)))
    if v < -0.02 then a = -a end
    return math.clamp(a, -MAX_DEG, MAX_DEG)
end

function render(dt)
    t += dt
    local running = machine.running()
    local mouldDown = machine.joint("mould_lift") < 0.25
    if running and not wasRunning then sweep = 0 end
    wasRunning = running
    if sweep >= 0 then
        sweep += dt
        if sweep > SWEEP_S then sweep = -1 end
    end

    -- augers: idle turn with the revs, more with the creep; spin up in about 1.5 s, run down in about 3 s
    local target = 0
    if running and mouldDown then
        target = 120 + 140 * math.clamp(machine.rpm() / 2100, 0, 1) + 90 * math.clamp(math.abs(machine.speed()) / 0.5, 0, 1)
    end
    local k = target > augerSpeed and 1.5 or 0.7
    augerSpeed += (target - augerSpeed) * math.min(1, dt * k)
    if augerSpeed > 0.5 then
        angle = (angle + dt * augerSpeed) % 360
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

    -- the vibrators shake the dash while the mould is down; the load needle shakes most, harder under load
    local vib = (running and mouldDown) and 1 or 0
    local load = machine.load()
    needle("rpm", machine.rpm() / 2500, dt, vib * (0.006 + 0.010 * load))
    needle("load", load, dt, vib * (0.010 + 0.020 * load))

    -- the console's track gauges and temperature bars
    needle("trk_l", math.abs(l) / 1.5, dt, vib * 0.004)
    needle("trk_r", math.abs(r) / 1.5, dt, vib * 0.004)
    -- the switches (step script's dials): lights 1, beacon 2, work 4, vibrators 8; mist 1, e-stop 2, stringline 4
    local sa, sb = bits("switch_a"), bits("switch_b")
    local swLights, swBeacon, swWork, vibrOn = sa % 2 == 1, math.floor(sa / 2) % 2 == 1, math.floor(sa / 4) % 2 == 1, math.floor(sa / 8) % 2 == 1
    local swMist, estop, stringOn = sb % 2 == 1, math.floor(sb / 2) % 2 == 1, math.floor(sb / 4) % 2 == 1
    local st0 = math.clamp(math.floor((machine.joint("status") + 2) / 4), 0, 15)
    local fwd = machine.forward_speed()
    local paving = st0 % 2 == 1 and running and mouldDown and fwd > 0.01 and not estop
    local vibrating = paving and vibrOn

    -- the coolant and the oil: the step script's sums, so the bars and its warnings agree
    local hot = 0.06
    if running then
        hot = 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 + (vibrating and 0.03 or 0)
    end
    local tauC, tauH = 240, 360                          -- seconds: warming fast, cooling slow
    if running then tauC, tauH = 30, 70 end
    temp.coolant += (hot - temp.coolant) * math.min(1, dt / tauC)
    temp.hydoil += (hot - 0.04 - temp.hydoil) * math.min(1, dt / tauH)
    bar(bars.coolant, temp.coolant)
    bar(bars.hydoil, temp.hydoil)
    if running and load > 0.95 then
        lugFor += dt
    else
        lugFor = 0
    end

    -- lamps: the LIGHTS switch's, WORK's, and the reversing lamps whenever it backs up
    show(lightsLamps, swLights)
    show(workLamps, swWork)
    local reversing = running and fwd < -0.05
    show(backupLamps, reversing)
    -- beacons: three lenses of eight lit, round about twice a second
    local lead = math.floor(t * 16) % 8
    for _, ring in beacons do
        for k, p in ring do
            local d = (k - 1 - lead) % 8
            p:turn(if swBeacon and d < 3 then 0 else 180)
        end
    end
    -- the console: rockers up or down, their LEDs, the key turned while the engine runs, the e-stop's lamp
    local states = { swLights, swBeacon, swWork, vibrOn, swMist }
    for i, p in rockers do
        p:turn(if states[i] then 14 else -14)
        rockerLeds[i]:turn(if states[i] then 0 else 180)
    end
    keyTurn:turn(if running then -45 else 0)
    local blinkFast = (t % 0.5) < 0.28
    estopLed:turn(if estop and blinkFast then 0 else 180)
    -- the warnings' row, the step script's limits
    local warnOn = { temp.coolant > 0.80 and (temp.coolant <= 0.92 or blinkFast), temp.hydoil > 0.85, lugFor > 4,
        st0 % 2 == 1 and running and not vibrOn, estop and blinkFast }
    for i, p in warnLeds do p:turn(if warnOn[i] then 0 else 180) end
    -- the stringline: its offset (+ right of the line) on its dial, a degree a centimetre about 30
    local off = 0
    if stringOn then off = (machine.joint("string_off") - 30) / 100 end
    local tol = tune.string_tol or 0.04
    lineLeds[1]:turn(if stringOn and off > tol then 0 else 180)
    lineLeds[2]:turn(if stringOn and math.abs(off) <= tol then 0 else 180)
    lineLeds[3]:turn(if stringOn and off < -tol then 0 else 180)
    for i, w in wands do
        local a = 0
        if stringOn then a = math.clamp(off / 0.20, -1, 1) * 25 * WAND_SIDE[i] end
        w:turn(a)
    end

    -- the paving kit's motion: the vibrators buzz and the tamper strokes while paving with the vibrators on
    for i, p in vibs do
        p:turn(if vibrating then 0.9 * math.sin(t * 157 + i * 1.7) else 0)
    end
    tamper:turn(if paving then 0.55 * math.sin(t * 2 * math.pi * 2.2) else 0)
    -- the spray fans: the mist bar with MIST and the engine running, the cure cart's while paving
    local mistOn, cureOn = swMist and running, paving
    if mistOn ~= fansOn.mist then
        fansOn.mist = mistOn
        for _, p in mistFans do p:turn(if mistOn then 0 else 180) end
    end
    if cureOn ~= fansOn.cure then
        fansOn.cure = cureOn
        for _, p in cureFans do p:turn(if cureOn then 0 else 180) end
    end
    -- the cure cart: its wheels roll with the machine, the tine rake comes down onto the slab while paving
    local roll = math.deg((travel[1] + travel[2]) / 2 / 0.26) % 360
    cartWheels[1]:turn(roll)
    cartWheels[2]:turn(roll)
    local want = if paving then 1 else 0
    tineDown += math.clamp(want - tineDown, -dt * 0.6, dt * 0.6)
    tines:turn((1 - tineDown) * 50 + (paving and 0.6 * math.sin(t * 9.0) or 0))
    -- the rain cap: blown open by the exhaust with the revs and the load, fluttering; shut with the engine off
    local capWant = 0
    if running then capWant = 8 + 30 * math.clamp(machine.rpm() / 2100, 0, 1) + 25 * load end
    if sweep >= 0 then capWant = 70 end                  -- the start's puff
    capOpen += (capWant - capOpen) * math.min(1, dt * 5)
    rainCap:turn(capOpen + (running and 2.5 * math.sin(t * 31) * (0.4 + load) or 0))

    -- sounds: the engine labours with the drive, the paving kit and the vibrators; the backup alarm once a second
    if engineVoice ~= nil then
        local work = machine.drive_load() + (paving and 0.15 or 0) + (vibrating and 0.10 or 0)
        pcall(function() engineVoice:load(math.clamp(work, 0, 1)) end)
    end
    if reversing then
        beepT -= dt
        if beepT <= 0 then
            beepT = 1.0
            if beeper ~= nil then pcall(function() beeper:hit(1) end) end
        end
    else
        beepT = 0
    end

    -- the tablet: its needles, and its lamps from the step script's status dial (4 degrees a step) and the steering
    needle("tab_speed", math.abs(machine.speed()), dt, 0)          -- full scale 1 m/s, i.e. 60 m/min
    needle("tab_mould", (machine.joint("mould_lift") + 0.35) / 0.90, dt, 0)
    local st = math.clamp(math.floor((machine.joint("status") + 2) / 4), 0, 15)
    local blink = (t % 0.8) < 0.45
    lampOn.pave = st % 2 == 1
    lampOn.lock = math.floor(st / 2) % 2 == 1
    lampOn.travel = math.floor(st / 4) % 2 == 1
    lampOn.warn = math.floor(st / 8) % 2 == 1 and blink
    lampOn.engine = running
    lampOn.all, lampOn.front, lampOn.rear = mode == 0, mode == 1, mode == 2
    for _, n in LAMPS do
        lamps[n]:turn(lampOn[n] and 0 or 180)
    end
end

-- ======================================================================
-- Fuel billing (multiplayer-safe), added after the machine's own render script above,
-- which is unchanged: the render it defines last is wrapped here. With the mod loader's
-- extended Luau on, the host's game watches the synced fuel hinge rise and takes the
-- price of what was added; every game logs what it saw bought when tune.fuel_log is on.
-- It also shows the level near the machine (below).
-- ======================================================================
local FUEL_RLABEL = "Concrete Paver"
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

-- The level on screen, first and third person alike, only to the player driving this
-- machine: on the Tracked Jaw HUD's FUEL panel when that is installed, else on the
-- loader's Fuel (L) bar. A render script cannot read the seat, so it asks the loader which
-- machine this player drives (loader.controlled) and which machine this is (the one
-- nearest its own body, looked up every 2 s).
local fuelGaugeBody = machine.body("hull")
local fuelMyName: string? = nil
local fuelNameWait = 0

local function fuelDrivingThis(dt: number): boolean
    if loader == nil or loader.controlled == nil or world == nil or world.nearest == nil then
        return false
    end
    local okc, driving = pcall(loader.controlled)
    if not okc or type(driving) ~= "string" then return false end
    if string.find(driving, "walker", 1, true) then return false end -- on foot
    fuelNameWait -= dt
    -- look again soon while the name does not match, so boarding shows it at once
    if fuelMyName == nil or fuelNameWait <= 0 then
        fuelNameWait = if driving == fuelMyName then 2 else 0.25
        -- world.nearest gives the machine as a table { name, position } and its distance
        local ok, near, dist = pcall(world.nearest, fuelGaugeBody:position())
        local name = if ok and type(near) == "table" then near.name else nil
        if type(name) == "string" and type(dist) == "number" and dist <= tune.fuel_gauge_m
            and not string.find(name, "walker", 1, true) then
            fuelMyName = name
        end
    end
    return driving == fuelMyName
end

local function fuelShowLevel(dt: number)
    if tune.fuel_gauge < 0.5 or not fuelDrivingThis(dt) then return end
    local l = fuelRLitres()
    if loader.tracked_jaw_fuel ~= nil then
        pcall(loader.tracked_jaw_fuel, l / tune.tank_l, l)
    elseif loader.gauge ~= nil then
        pcall(loader.gauge, "concrete_paver_fuel", "Fuel (L)", math.floor(l + 0.5), 0, tune.tank_l, 0.5)
    end
end

local fuelOriginalRender = render
function render(dt)
    fuelOriginalRender(dt)
    fuelBill(dt)
    fuelShowLevel(dt)
end

-- ======================================================================
-- The cab tablet's fuel dial and LOW FUEL lamp (the fuel variant's model has them), wrapped round the render
-- above in the same way: the needle follows the synced fuel hinge, the lamp blinks under 15 %.
-- ======================================================================
local tabFuel = machine.part("gauge_tab_fuel")
local tabFuelLamp = machine.part("gauge_tab_l_fuel")
local tabFuelShown: number? = nil
local tabFuelT = 0

local tabFuelRender = render
function render(dt)
    tabFuelRender(dt)
    tabFuelT += dt
    local share = math.clamp((machine.joint("fuel_level") + 88) / 176, 0, 1)
    local shown = tabFuelShown or share
    shown += (share - shown) * math.min(1, dt * 3)
    tabFuelShown = shown
    tabFuel:turn(-270 * shown)
    tabFuelLamp:turn(if share < 0.15 and (tabFuelT % 1.0) < 0.55 then 0 else 180)
end
