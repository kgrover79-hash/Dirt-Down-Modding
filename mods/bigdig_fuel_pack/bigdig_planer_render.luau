-- Big Dig Cold Planer: drawn motion (render script, on every game that has the machine).
--   * the drum turns while the engine runs and milling is on;
--   * the side plates ride the ground beside the cut;
--   * v63: each crawler goes up and down on its own leg, steers under it and pitches to the ground, and its shoes run
--     round at the pace it moves over the ground there;
--   * v46: the two cooling fans behind the rear grille turn while the engine runs;
--   * (the conveyors are run by the game).
local drum = machine.part("drum")
local floats = { machine.part("float_l"), machine.part("float_r") }
-- v46: the crawlers, written in by the build: each with its steering lock, its side offset, its loop's centre and
-- its shoes' places round the loop as modelled
local A, RP, HUB, TOP = 0.8000, 0.3000, -0.9600, -0.6600
local LOOP = 4 * A + 2 * math.pi * RP
local GROUND, LEG_UP, LEG_DOWN = -1.300, 0.25, 0.60
local CRAWLER_ROWS = {
    { tag = "fl", lock = 35, x = 1.8500, zc = 3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
    { tag = "fr", lock = 35, x = -1.8500, zc = 3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
    { tag = "rl", lock = 30, x = 1.5000, zc = -3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
    { tag = "rr", lock = 30, x = -1.5000, zc = -3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
}

-- a point s metres round a crawler's shoe loop (forward along the bottom) and the loop's direction there, as y, z
local function loopAt(zc: number, s: number): (number, number, number, number)
    s = s % LOOP
    local half = math.pi * RP
    if s <= 2 * A then return HUB - RP, zc - A + s, 0, 1 end
    s -= 2 * A
    if s <= half then
        local th = s / RP - math.pi / 2
        return HUB + RP * math.sin(th), zc + A + RP * math.cos(th), math.cos(th), -math.sin(th)
    end
    s -= half
    if s <= 2 * A then return TOP, zc + A - s, 0, -1 end
    s -= 2 * A
    local th = s / RP + math.pi / 2
    return HUB + RP * math.sin(th), zc - A + RP * math.cos(th), math.cos(th), -math.sin(th)
end

local crawlers = {}
for _, r in CRAWLER_ROWS do
    local c = { lock = r.lock, steer = machine.value(if r.zc > 0 then "steer_front" else "steer_rear"), st = nil :: number?, leg = machine.value("leg_" .. r.tag), up = nil :: number?, pitch = 0, home = {}, x = r.x, zc = r.zc, s0 = r.s0, travel = 0, shoes = {}, wheels = {},
        pod = machine.part("pod_" .. r.tag), crawl = machine.part("crawl_" .. r.tag) }
    for i, s0 in r.s0 do
        c.shoes[i] = machine.part(string.format("shoe_%s_%02d", r.tag, i - 1))
        local y, z, dy, dz = loopAt(r.zc, s0)
        c.home[i] = { y, z, math.deg(math.atan2(dz, dy)) }
    end
    for e = 0, 1 do c.wheels[e + 1] = machine.part(string.format("cwheel_%s_%d", r.tag, e)) end
    table.insert(crawlers, c)
end
local fans = { machine.part("fan_l"), machine.part("fan_r") }
local hullBody = machine.body("hull")
local dashBelt = machine.value("dash_belt")
local fanAngle, fanRate = 0, 0
local spin = 0
local rate = 0
-- v67: the driver's joysticks, the left leaning with the travel and the right with the steering; the hands follow them
local stickL, stickR = machine.part("cab_stick_l"), machine.part("cab_stick_r")
local leanL, leanR = 0, 0

function render(dt)
    -- the drum's clutch: in while milling is switched on and the engine runs, wherever the drum stands; it spins up and coasts down
    local want = if machine.running() and dashBelt:get() > 35 then 600 else 0
    rate += math.clamp(want - rate, -200 * dt, 300 * dt)
    if rate > 0 then
        spin = (spin + dt * rate) % 360
        drum:turn(-spin)
    end

    -- the side plates ride the ground beside the cut: up by the drum's depth under the wheels
    local depth = math.max(0, -machine.joint("drum_lift"))
    for _, f in floats do f:slide(vector.create(0, depth, 0)) end

    -- v46: the fans, spun up while the engine runs and coasting down after
    local fanWant = if machine.running() then 900 + machine.rpm() * 0.5 else 0
    fanRate += math.clamp(fanWant - fanRate, -300 * dt, 600 * dt)
    if fanRate > 0 then
        fanAngle = (fanAngle + dt * fanRate) % 360
        for _, f in fans do f:turn(fanAngle) end
    end

    -- v63: the crawlers. A leg's height and the steering are the step script's, followed at the frames' own rates; the
    -- crawler then stands on the ground under its two ends, within what its springs give, and pitches as they lie
    local v, w = hullBody:velocity(), hullBody:spin()
    local f, l = hullBody:forward(), -hullBody:right()
    local go = vector.dot(v, f)
    if go == go then
        local k = math.min(1, dt * 6)
        leanL += (math.clamp(go * 6, -14, 14) - leanL) * k
        leanR += (math.clamp(crawlers[1].steer:get(), -1, 1) * 14 - leanR) * k
        stickL:turn(leanL, 0)
        stickR:turn(0, leanR)
    end
    for _, c in crawlers do
        local want = c.lock * c.steer:get()
        local st = if c.st == nil then want else c.st + math.clamp(want - c.st, -20 * dt, 20 * dt)
        c.st = st
        local sn, cs = math.sin(math.rad(st)), math.cos(math.rad(st))
        local a = hullBody:height(vector.create(c.x + 0.6 * sn, 0, c.zc + 0.6 * cs))
        local b = hullBody:height(vector.create(c.x - 0.6 * sn, 0, c.zc - 0.6 * cs))
        local x = c.leg:get()
        local at = if x > 0 then x * LEG_UP else x * LEG_DOWN
        local up = math.clamp(-GROUND - (a + b) / 2, at - 0.04, at + 0.16)
        local pitch = math.clamp(math.deg(math.atan((a - b) / 1.2)), -15, 15)
        if up == up and pitch == pitch then
            local k = if c.up == nil then 1 else math.min(1, dt / 0.08)
            c.up = (c.up or 0) + (up - (c.up or 0)) * k
            c.pitch += (pitch - c.pitch) * k
        end
        c.pod:slide(vector.create(0, c.up or 0, 0))
        c.pod:turn(st)
        c.crawl:turn(c.pitch)
        local r = l * c.x + f * c.zc                        -- from the hull's middle to the crawler
        local pace = vector.dot(v + vector.cross(w, r), f * cs + l * sn)
        if pace == pace and math.abs(pace) < 50 then        -- not NaN, not a teleport
            c.travel = (c.travel + pace * dt) % LOOP
        end
        for i, sh in c.shoes do
            local o = c.home[i]
            local y, z, dy, dz = loopAt(c.zc, c.s0[i] - c.travel)
            sh:slide(vector.create(0, y - o[1], z - o[2]))
            sh:turn(math.deg(math.atan2(dz, dy)) - o[3])
        end
        local wa = math.deg(c.travel / RP) % 360
        for _, wp in c.wheels do wp:turn(wa) end
    end
end

-- ======================================================================
-- RGC fuel system (rgc_tanks_patch v2): the host's bill for fuel bought, the RGC fuel log, and the driver's gauge.
-- ======================================================================
function rgcFuelScreen()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = 1
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    local LABEL = "Big Dig Cold Planer"
    local TRUCKS = true
    local body, value = machine.body("hull"), tankValue
    local last: number? = nil
    local low, quiet, name_wait = 0, 0, 0
    local me: string? = nil

    local function truck_here(): string?
        local truck: string? = nil
        if TRUCKS and world ~= nil and world.nearest ~= nil then
            local ok, t, d = pcall(world.nearest, body:position(), "rgc_fuel_truck")
            if ok and type(t) == "table" and type(d) == "number" and d <= 12 then truck = t.name end
        end
        if truck == nil or store == nil or store.get == nil then return truck end
        local ok, has = pcall(store.get, "rgc_fuel", "truck/" .. truck .. "/l")
        if ok and (tonumber(has) or 99) <= 5 then return nil end          -- an empty truck: it came from the tanks
        return truck
    end
    local src: any, src_t, given = nil, 0, 0        -- the truck this fill comes from, false: the tanks; and what of it is off the truck already
    local function give(truck: string, n: number)
        if n <= 0 or store == nil or store.get == nil or store.set == nil then return end
        local ok, v = pcall(store.get, "rgc_fuel", "truck/" .. truck .. "/given")
        pcall(store.set, "rgc_fuel", "truck/" .. truck .. "/given", ((if ok then tonumber(v) else nil) or 0) + n)
    end
    local function book(litres: number)
        local truck: string? = if src then src else nil
        local cost = if truck ~= nil then 0 else math.floor(litres * tune.fuel_price * 100 + 0.5) / 100
        if cost > 0 and loader ~= nil and loader.is_host ~= nil and loader.is_host() and world ~= nil and world.add_money ~= nil then
            pcall(world.add_money, -cost)
        end
        if store ~= nil and store.get ~= nil and store.set ~= nil then
            local function add(k: string, n: number)
                local ok, v = pcall(store.get, "rgc_fuel", k)
                pcall(store.set, "rgc_fuel", k, ((if ok then tonumber(v) else nil) or 0) + n)
            end
            add(LABEL .. "/l", litres)
            add(LABEL .. "/$", cost)
            if truck ~= nil then
                give(truck, litres - given)
            else
                add("site/l", litres)
                add("site/$", cost)
                add("site/fills", 1)
            end
        end
        if loader ~= nil and loader.log ~= nil then
            pcall(loader.log, string.format("RGC FUEL LOG | %s | +%.1f L | $%.2f", LABEL, litres, cost))
        end
    end

    local up = machine.value("upkeep")
    local up_last, up_s, up_a, up_w, up_k = -1, 0, -1, 0, 0
    local function service_bill(dt: number)
        local v = up:get()
        if math.abs(v - up_last) > 0.3 or machine.stream_held() then up_s = 0 else up_s += dt end
        up_last = v
        if up_s < 0.5 then return end
        if v == 0 then up_a = -1 return end
        local size = math.abs(v)
        local a = math.floor(size / 10 + 0.0005)
        local w = (size - a * 10 - 0.25) / 0.09
        if v < 0 then a += 100 end
        local k = a // 50
        if up_a >= 0 then
            local cost, jobs = 0, 0
            if k == (up_k + 1) % 4 then cost, jobs = math.floor(tune.service_price * (if up_k == 1 then 1.6 elseif up_k == 3 then 2.5 else 1) + 0.5), 1 end
            if w < up_w - 8 then cost, jobs = cost + math.floor(tune.parts_price * (math.min(100, up_w) - w) / 100 + 0.5) + rgc_towed(), jobs + 1 end
            if jobs > 0 then
                if loader ~= nil and loader.is_host ~= nil and loader.is_host() and world ~= nil and world.add_money ~= nil then pcall(world.add_money, -cost) end
                if store ~= nil and store.get ~= nil and store.set ~= nil then
                    for k, n in { [LABEL .. "/$"] = cost, ["site/$"] = cost, ["site/services"] = jobs, [LABEL .. "/services"] = jobs } do
                        local ok, x = pcall(store.get, "rgc_service", k)
                        pcall(store.set, "rgc_service", k, ((if ok then tonumber(x) else nil) or 0) + n)
                    end
                end
                if loader ~= nil and loader.log ~= nil then pcall(loader.log, string.format("RGC SERVICE LOG | %s | %d jobs | $%d", LABEL, jobs, cost)) end
            end
        end
        up_a, up_w, up_k = a, w, k
    end

    -- running low: a cab beep for the driver under a tenth of a tank, faster under a twentieth; and for everyone near, the
    -- engine coughing through its last half minute of fuel
    local beep, cough = machine.voice("fuel_beep"), machine.voice("fuel_cough")
    local beep_t = 0
    local function low_sounds(dt: number, litres: number, mine: boolean)
        local on = machine.running() and litres > 0
        local share = litres / tune.tank_l
        local beeping = false
        if on and mine and share <= 0.1 then
            beep_t += dt
            beeping = beep_t % (if share <= 0.05 then 6 else 20) < 0.5
        else
            beep_t = 0
        end
        beep:play(if beeping then 1 else 0)
        cough:play(if on and litres < tune.full_lph * tune.burn_x / 3600 * 25 then 1 else 0)
    end
    local before = render
    function render(dt)
        before(dt)
        local now = value:get()
        if now <= 0.51 then now = 0 end
        low_sounds(dt, now, me ~= nil and loader ~= nil and loader.controlled ~= nil and loader.controlled() == me)
        service_bill(dt)
        if last == nil or machine.stream_held() then
            last, low, quiet = now, now, 0
            return
        end
        local rise = now - (last :: number)
        last = now
        if rise > tune.refuel_lps * 0.5 + 5 then
            low, quiet, src, given = now, 0, nil, 0          -- a new or respawned machine, or the jerry can: not bought at a pump
        else
            if rise > 0.001 then
                quiet = 0
                src_t -= dt
                if src == nil or src_t <= 0 then
                    src_t = 0.5
                    local s: any = truck_here() or false
                    if src ~= nil and s ~= src then
                        local part = now - rise - low
                        if part >= 0.5 then book(part) end
                        low, given = now - rise, 0
                    end
                    src = s
                end
                -- off the truck as it goes in, so a truck cannot give more than it has
                if src and now - low - given >= 5 then give(src, now - low - given) given = now - low end
            else
                quiet += dt
            end
            low = math.min(low, now)
            if now - low >= 2 and quiet >= 1 then
                book(now - low)
                low, src, given = now, nil, 0
            elseif quiet >= 3 then
                src, given = nil, 0
            end
        end
        -- on screen, only for its own driver
        if loader == nil or loader.controlled == nil or loader.gauge == nil or world == nil or world.nearest == nil then return end
        name_wait -= dt
        if name_wait <= 0 then
            name_wait = 0.25
            -- is the machine this player drives the one standing where this one stands?
            me = nil
            local okc, driving = pcall(loader.controlled)
            if okc and type(driving) == "string" and not string.find(driving, "walker", 1, true) then
                local ok, t, d = pcall(world.nearest, body:position(), driving)
                if ok and type(t) == "table" and t.name == driving and type(d) == "number" and d <= 10 then me = driving end
            end
        end
        if me ~= nil and loader.controlled() == me then
            if loader.tracked_jaw_fuel ~= nil then        -- the RGC FUEL panel
                pcall(rgc_diagnostics and rgc_diagnostics.fuel or loader.tracked_jaw_fuel, now / tune.tank_l, now)
            else
                pcall(loader.gauge, "rgc_own_fuel", "Fuel (L)", math.floor(now + 0.5), 0, tune.tank_l, 0.5)
            end
        end
    end
end
rgcFuelScreen()
-- RGC field care (30 Dec): the smoke of a machine that needs care, on every player's game, and the tow fee for the host's bill
function rgc_smoke_new()
local b, v = machine.body("hull"), machine.value("care")
local before = render
local was, clear, last, calm = 0, 0, -9, 0
function rgc_towed(): number
local n = was
was = 0
return n * 250
end
function render(dt)
before(dt)
local x = v:get()
calm = if math.abs(x - last) < 0.05 then calm + dt else 0
last = x
local i = math.floor(x * 5 + 0.5) - 1
if calm < 0.3 or i < 0 then return end
if i // 4 % 3 > 0 then was, clear = i // 4 % 3, 4 elseif was > 0 then
clear -= dt
if clear <= 0 then was = 0 end
end
local r = rgc_diagnostics
if i % 4 > 0 and r ~= nil and r.smoke ~= nil then
local q = b:position() - b:right() * 0.8 + b:up() * 2.7 + b:forward() * (-3.9)
pcall(r.smoke, q.x, q.y, q.z, i % 4)
end
end
end
rgc_smoke_new()
