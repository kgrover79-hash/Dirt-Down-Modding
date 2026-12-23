-- Big Dig Cold Planer: drawn motion (render script, on every game that has the machine).
--   * the drum turns while the engine runs and milling is on;
--   * the side plates ride the ground beside the cut;
--   * v49: each crawler is held under its own leg and so pivots about it as its truck steers;
--   * v46: the crawlers' shoes run round their loops and their idler and sprocket turn, each at the pace its own
--     truck moves over the ground there (the wheels under them are hidden: the game drives on those);
--   * v46: the two cooling fans behind the rear grille turn while the engine runs;
--   * (the conveyors are run by the game).
local drum = machine.part("drum")
local floats = { machine.part("float_l"), machine.part("float_r") }
-- v46: the crawlers, written in by the build: each with its truck body, its side offset, its loop's centre and
-- its shoes' places round the loop as modelled
local A, RP, HUB, TOP = 0.8000, 0.3000, -0.9600, -0.6600
local LOOP = 4 * A + 2 * math.pi * RP
local CRAWLER_ROWS = {
    { tag = "fl", body = "front_truck", x = 1.8500, zc = 3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
    { tag = "fr", body = "front_truck", x = -1.8500, zc = 3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
    { tag = "rl", body = "rear_truck", x = 1.8500, zc = -3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
    { tag = "rr", body = "rear_truck", x = -1.8500, zc = -3.0500, s0 = { 0.00000, 0.18161, 0.36321, 0.54482, 0.72642, 0.90803, 1.08963, 1.27124, 1.45284, 1.63445, 1.81606, 1.99766, 2.17927, 2.36087, 2.54248, 2.72408, 2.90569, 3.08729, 3.26890, 3.45051, 3.63211, 3.81372, 3.99532, 4.17693, 4.35853, 4.54014, 4.72174, 4.90335 } },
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
    local c = { body = machine.body(r.body), x = r.x, zc = r.zc, s0 = r.s0, travel = 0, shoes = {}, wheels = {},
        pod = machine.part("pod_" .. r.tag) }
    for i = 1, #r.s0 do c.shoes[i] = machine.part(string.format("shoe_%s_%02d", r.tag, i - 1)) end
    for e = 0, 1 do c.wheels[e + 1] = machine.part(string.format("cwheel_%s_%d", r.tag, e)) end
    table.insert(crawlers, c)
end
local fans = { machine.part("fan_l"), machine.part("fan_r") }
local hullBody = machine.body("hull")
local fanAngle, fanRate = 0, 0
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

    -- v46: the fans, spun up while the engine runs and coasting down after
    local fanWant = if machine.running() then 900 + machine.rpm() * 0.5 else 0
    fanRate += math.clamp(fanWant - fanRate, -300 * dt, 600 * dt)
    if fanRate > 0 then
        fanAngle = (fanAngle + dt * fanRate) % 360
        for _, f in fans do f:turn(fanAngle) end
    end

    -- v46: the crawlers. Each one's pace is its truck's motion along its forward at the crawler's side (the truck's
    -- velocity plus its spin across the crawler's offset), so the outer crawlers run faster in a turn
    local hr = hullBody:right()
    for _, c in crawlers do
        local b = c.body
        local f, rt, v, w = b:forward(), b:right(), b:velocity(), b:spin()
        -- v49: the crawler stands under its leg on the hull, whatever its truck's steering: its place in the truck's
        -- frame is the hull's left (-right) seen from the truck, so it is slid there and keeps the truck's heading
        local lx = hr.x * rt.x + hr.y * rt.y + hr.z * rt.z              -- the hull's left along the truck's left
        local lz = -(hr.x * f.x + hr.y * f.y + hr.z * f.z)              -- and along the truck's forward
        c.pod:slide(vector.create(c.x * lx - c.x, 0, c.x * lz))
        local rx, ry, rz = -hr.x * c.x, -hr.y * c.x, -hr.z * c.x          -- the crawler's offset, out to the left for +x
        local px = v.x + (w.y * rz - w.z * ry)
        local py = v.y + (w.z * rx - w.x * rz)
        local pz = v.z + (w.x * ry - w.y * rx)
        local pace = px * f.x + py * f.y + pz * f.z
        if pace == pace and math.abs(pace) < 50 then                      -- not NaN, not a teleport
            c.travel = (c.travel + pace * dt) % LOOP
        end
        for i, sh in c.shoes do
            local s0 = c.s0[i]
            local y0, z0, dy0, dz0 = loopAt(c.zc, s0)
            local y, z, dy, dz = loopAt(c.zc, s0 - c.travel)
            sh:slide(vector.create(0, y - y0, z - z0))
            sh:turn(math.deg(math.atan2(dz, dy) - math.atan2(dz0, dy0)))
        end
        local wa = math.deg(c.travel / RP) % 360
        for _, wp in c.wheels do wp:turn(wa) end
    end
end
