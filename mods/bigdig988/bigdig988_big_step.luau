-- Big Dig 988 step script (written by tools/build_bigdig988.py; from the CAT 988 V19 bucket_level.luau,
-- whose grade hold and float it keeps). What it does each tick:
--   grade hold and float on the lift, as the source did;
--   the keys: a held key reads a steady half lever on a mod machine, so a steady +-0.5 is ramped to a
--   full lever over KEY_RAMP_S, as the game's own machines ramp a held key; a stick passes as it reads;
--   the bucket by hand: the tilt lever works the curl ram, rackback at RACKBACK_SHARE of the dump's
--   speed (Cat 988K: dump 2.2 s, rackback 4.5 s);
--   the Z bar: with the tilt lever at rest the tilt cylinder holds its length, as its oil does, and the
--   bucket goes where the linkage puts it: each tick the curl at which the cylinder is that long at the
--   boom's angle is solved and the curl ram driven there. Through a lift the linkage keeps the bucket
--   within about 8 degrees of level, and the drawn cylinder does not stretch.
local liftRam = machine.ram("boom_ram")
local hold = machine.grade("hold")
local curl = machine.ram("curl_ram")
local lo, hi = machine.joint_range("curl_joint")
local function clamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end

local RACKBACK_SHARE = 0.489
local KEY_RAMP_S = 0.3
local liftKey, tiltKey = { t = 0 }, { t = 0 }
local function keyed(v: number, st, dt: number): number
    if math.abs(math.abs(v) - 0.5) < 0.002 then
        st.t = math.min(st.t + dt, KEY_RAMP_S)
        return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
    end
    st.t = 0
    return v
end

-- The Z bar in the model's frame (z forward, y up), the boom down: the boom's pivot A, the tilt
-- cylinder's frame pin C, the rocker's pivot S on the boom, its cylinder pin E and its link pin J,
-- the bucket's pin B and the link's pin K on the bucket.
local AZ, AY = 0.8600, 1.6800
local CZ, CY = 1.2500, 1.4000
local SZ, SY = 3.4700, 0.7600
local EZ, EY = 3.6000, 1.8600
local JZ, JY = 3.2000, -0.3300
local BZ, BY = 4.5700, -0.5600
local KZ, KY = 4.4200, -0.0600
local LINK_S = math.sqrt((JZ - SZ) ^ 2 + (JY - SY) ^ 2)
local LINK_M = math.sqrt((KZ - JZ) ^ 2 + (KY - JY) ^ 2)
local REST = math.atan2(JY - SY, JZ - SZ)

local function turn(z: number, y: number, oz: number, oy: number, a: number): (number, number)
    local c, s = math.cos(a), math.sin(a)
    local dz, dy = z - oz, y - oy
    return oz + dz * c - dy * s, oy + dz * s + dy * c
end
-- the rocker's turn on the boom at a curl (the mod's render script's four-bar, the same branch)
local function rockerTurn(curlDeg: number): number
    local kz, ky = turn(KZ, KY, BZ, BY, math.rad(curlDeg))
    local z, y = kz - SZ, ky - SY
    local d = math.sqrt(z * z + y * y)
    if d < 1e-4 then return 0 end
    local m = (LINK_S * LINK_S - LINK_M * LINK_M + d * d) / (2 * d)
    local h = -math.sqrt(math.max(0, LINK_S * LINK_S - m * m))
    local jz, jy = (m * z - h * y) / d, (m * y + h * z) / d
    return math.atan2(jy, jz) - REST
end
local function cylLength(curlDeg: number, boomDeg: number): number
    local ez, ey = turn(EZ, EY, SZ, SY, rockerTurn(curlDeg))
    ez, ey = turn(ez, ey, AZ, AY, math.rad(boomDeg))
    return math.sqrt((ez - CZ) ^ 2 + (ey - CY) ^ 2)
end
-- the curl near `from` at which the cylinder is `len` long at this boom angle (Newton's steps)
local function curlFor(len: number, boomDeg: number, from: number): number
    local c = from
    for _ = 1, 6 do
        local f = cylLength(c, boomDeg) - len
        local d = (cylLength(c + 0.05, boomDeg) - cylLength(c - 0.05, boomDeg)) / 0.1
        if math.abs(d) < 1e-6 then break end
        c = clamp(c - f / d, lo, hi)
        if math.abs(f) < 1e-5 then break end
    end
    return c
end

local held: number? = nil      -- the tilt cylinder's length the Z bar holds
local lastErr = 0
local wasHolding = false

-- Bucket weigher (tools/weigher.py): the boom ram's push less the empty arm's need at this pose, over
-- the bucket's reach, as a loader's payload scale weighs. Shown as a toast once it settles.
local WEIGH_JOINT, WEIGH_RELIEF = "boom_joint", 2071269.1
local WEIGH_PIN, WEIGH_ARM, WEIGH_BUCKET = "boom", { "boom", "rock_bucket" }, "rock_bucket"
local WEIGH_G = 9.81
local w_pin: any, w_arm: any, w_bk: any = nil, nil, nil
local w_kg, w_still, w_shown, w_since = 0.0, 0.0, -1000.0, 10.0
local function weigh(dt: number)
    if w_pin == nil then
        local ok = pcall(function()
            w_pin = machine.body(WEIGH_PIN)
            w_bk = machine.body(WEIGH_BUCKET)
            w_arm = {}
            for _, n in WEIGH_ARM do table.insert(w_arm, machine.body(n)) end
        end)
        if not ok then print("Big Dig weigher: a body is missing") w_pin = false end
    end
    if not w_pin then return end
    w_since += dt
    local pin = w_pin:position()
    local axis = w_pin:right()
    local down = vector.create(0, -1, 0)
    local function moment(p: vector): number return vector.dot(axis, vector.cross(p - pin, down)) end
    local reach = moment(w_bk:com())
    local side = if reach < 0 then -1 else 1
    reach *= side
    local empty = 0
    for _, b in w_arm do empty += b:mass() * WEIGH_G * moment(b:com()) * side end
    local share = machine.joint_load(WEIGH_JOINT)
    local still = math.abs(machine.joint_speed(WEIGH_JOINT)) < 12
    local clear = machine.cut_force() < 3000
    if not (machine.running() and still and clear and share > 0.005 and share < 0.97 and reach > 0.5) then
        w_still = 0
        return
    end
    local kg = (share * WEIGH_RELIEF - empty) / (WEIGH_G * reach)
    w_kg += (kg - w_kg) * (1 - math.exp(-dt / 0.4))
    w_still += dt
    if w_still > 0.8 and w_since > 1.5 and math.abs(w_kg - w_shown) >= 250 then
        local t = math.max(0, w_kg / 1000)
        machine.toast(if t < 0.3 then "Bucket empty" else string.format("Bucket load %.1f t", t))
        w_shown = if t < 0.3 then 0 else w_kg
        w_since = 0
    end
end

function step(dt: number)
    weigh(dt)
    local lift = keyed(machine.lever("lift"), liftKey, dt)
    local tilt = keyed(machine.lever("tilt"), tiltKey, dt)
    local floating = machine.lever("float") > 0
    if floating and lift > 0.08 then
        machine.release("float")
        floating = false
    end
    if math.abs(lift) > 0.08 or math.abs(tilt) > 0.08 or floating then
        hold:let_go()
    end
    local holding = hold:engaged()
    if floating then
        liftRam:float()
    elseif holding then
        local err = hold:error()
        local derivative = wasHolding and (err - lastErr) / math.max(dt, 0.001) or 0
        liftRam:ask(clamp(3.0 * (err + 0.08 * derivative), -1, 1), 1)
        lastErr = err
    else
        liftRam:ask(lift, 1)
    end
    wasHolding = holding
    local boom = machine.joint("boom_joint")
    local bucket = machine.joint("curl_joint")

    if math.abs(tilt) > 0.08 then
        curl:ask(if tilt > 0 then tilt * RACKBACK_SHARE else tilt, 1)
        held = nil              -- the cylinder's new length is held once the lever is let go
        return
    end
    if held == nil then held = cylLength(bucket, boom) end
    local desired = curlFor(held :: number, boom, bucket)
    local err = desired - bucket
    local rate = math.max(curl:rate(), 0.01)
    curl:ask(if math.abs(err) > 0.12 then clamp(err / (rate * 0.12), -1, 1) else 0, 1)
end
