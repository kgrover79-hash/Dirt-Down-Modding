local PITCH = 0.189678
local IDLER_R = 0.3600
local SHOES = {}
for _, pod in {
{ "fl", 1, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
{ "fr", 2, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
{ "rl", 3, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
{ "rr", 4, { 30.1882, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 13.9651, 30.1882, 30.1882, 30.1882, 30.1882, 30.1882, 15.0941, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 0.7245, 29.0591, 30.1882, 30.1882, 30.1882, 30.1882 } },
} do
for i, turn in pod[3] do
table.insert(SHOES, { name = string.format("ps_%s_%02d", pod[1], i - 1), side = pod[2], turn = turn })
end
end
local IDLERS = {
{ name = "pi_fl_0", side = 1 },
{ name = "pi_fl_1", side = 1 },
{ name = "pi_fr_0", side = 2 },
{ name = "pi_fr_1", side = 2 },
{ name = "pi_rl_0", side = 3 },
{ name = "pi_rl_1", side = 3 },
{ name = "pi_rr_0", side = 4 },
{ name = "pi_rr_1", side = 4 },
}

local pods = {
{ part = machine.part("pod_fl"), steer = machine.value("crawler_fl"), leg = machine.value("leg_fl"), up = 0, x = 1.00, z = 1.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
{ part = machine.part("pod_fr"), steer = machine.value("crawler_fr"), leg = machine.value("leg_fr"), up = 0, x = -1.00, z = 1.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
{ part = machine.part("pod_rl"), steer = machine.value("crawler_rl"), leg = machine.value("leg_rl"), up = 0, x = 1.00, z = -1.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
{ part = machine.part("pod_rr"), steer = machine.value("crawler_rr"), leg = machine.value("leg_rr"), up = 0, x = -1.00, z = -1.70, lie = 0, pitch = 0, at = 0, was = 0, pace = 0 },
}
local crawl = { hull = machine.body("hull"), next = 0, pedal = machine.value("pedal") }
local cur = { 0, 0, 0, 0 }

for _, s in SHOES do s.part = machine.part(s.name) end
for _, s in IDLERS do s.part = machine.part(s.name) end
local travel = { 0, 0, 0, 0 }
local small = { n = 0, dt = 0, held = 0, wait = 0, busy = false, on = 0 }

local dials = { rpm = machine.part("gauge_rpm"), load = machine.part("gauge_load") }
local shown = { rpm = 0, load = 0, tab_speed = 0, tab_mould = 0, trk_l = 0, trk_r = 0 }

dials.trk_l = machine.part("gauge_trk_l")
dials.trk_r = machine.part("gauge_trk_r")
local BAR_N = 10
local bars = { coolant = {}, hydoil = {} }
for k = 1, BAR_N do
bars.coolant[k] = machine.part("gauge_bar_coolant_" .. k)
bars.hydoil[k] = machine.part("gauge_bar_hydoil_" .. k)
end
local temp = { coolant = 0.08, hydoil = 0.06 }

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
local lightsLamps = parts("gauge_lt_", { "head_16", "head_38", "bar", "front_l", "front_r", "tail_l", "tail_r" })
local workLamps = parts("gauge_lt_", { "work_22", "work_32" })
local backupLamps = parts("gauge_lt_", { "back_16", "back_38" })
local beacons = { numbered("gauge_bcn_cab_", 8, "%d"), numbered("gauge_bcn_tank_", 8, "%d") }
local rockers = parts("sw_", { "lights", "beacon", "work", "vibr", "mist" })
local rockerLeds = parts("gauge_led_", { "lights", "beacon", "work", "vibr", "mist" })
local keyTurn = machine.part("key_turn")
local estopLed = machine.part("gauge_led_estop")
local warnLeds = parts("gauge_warn_", { "cool", "hyd", "lug", "vibr", "stop" })
local lineLeds = parts("gauge_line_", { "l", "c", "r" })
local wallV = { x = machine.value("wall_x"), lift = machine.value("wall_h"), key = 1e9 }
local wallParts = { beam = machine.part("wall_beam"), car = machine.part("wall_car"), a = machine.part("wall_a"), b = machine.part("wall_b"),
top = machine.part("wall_top"), hop = machine.part("wall_hop"), sa = parts("wall_a", { "1", "2", "3" }), sb = parts("wall_b", { "1", "2", "3" }),
pan = parts("wall_pan", { "1", "2", "3", "4" }) }
local vibs = parts("wall_vib_", { "l", "r" })
local rainCap = machine.part("rain_cap")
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
local capOpen = 0
local put, show
do
local at = {}
put = function(p, a: number)
a = math.round(a * 10) / 10
if at[p] ~= a then
at[p] = a
p:turn(a)
end
end
show = function(list, on: boolean)
if at[list] == on then return end
at[list] = on
for _, p in list do put(p, if on then 0 else 180) end
end
end
local function settled(read: () -> number): () -> number
local new, n, code = 0, 0, 0
return function(): number
local c = read()
if c ~= new then new, n = c, 0 elseif c ~= code then
n += 1
if n >= 2 then code = c end
end
return code
end
end
local sw = { code = 0, kit = 0, v = machine.value("sw"), work = machine.value("kit_work") }
sw.read = settled(function(): number return math.round(sw.v:get() * 8) % 8192 end)
local function bit(k: number): boolean return math.floor(sw.code / k) % 2 == 1 end
sw.w, sw.plumb = 0.5, true
sw.readKit = settled(function(): number
local v = sw.work:get()
return (1 + math.floor((math.abs(v) - 1) / 10 + 1e-4)) * (if v > 0 then 1 else -1)
end)
local function bar(list, share: number)
local lit = math.floor(share * BAR_N + 0.5)
if list.lit == lit then return end
list.lit = lit
for k = 1, BAR_N do put(list[k], if k <= lit then 0 else 180) end
end

dials.tab_speed = machine.part("gauge_tab_speed")
dials.tab_mould = machine.part("gauge_tab_mould")
local LAMPS = { "pave", "lock", "travel", "warn", "engine", "all", "front", "rear" }
local lamps = {}
for _, n in LAMPS do lamps[n] = machine.part("gauge_tab_l_" .. n) end
local lampOn = {}

local t = 0
local wasRunning = false
local sweep = -1
local SWEEP_S = 1.4

local function needle(name: string, share: number, dt: number, shake: number)
share = math.clamp(share, 0, 1)
shown[name] += (share - shown[name]) * math.min(1, dt * 6)
local s = shown[name]
if sweep >= 0 then
s = math.max(s, math.sin(math.clamp(sweep / SWEEP_S, 0, 1) * math.pi))
end
if shake > 0 then
s += shake * (0.6 * math.sin(t * 47.0) + 0.4 * math.sin(t * 71.3 + 1.7))
end
put(dials[name], -270 * math.clamp(s, 0, 1.02))
end

local function engineLoad(): number
return math.clamp(math.max(machine.pump_load(), math.abs(crawl.pedal:get() * machine.forward_speed()) / 1.25), 0, 1)
end


wallV.hang = machine.part("wall_hang")
function wallV.plane(): (number, number, number)
local a, b, c, d = pods[1].up, pods[2].up, pods[3].up, pods[4].up
return -1.60 + (a + b + c + d) / 4, (a + c - b - d) / 4.0, (a + b - c - d) / 6.8
end
function wallV.place(x: number, up: number)
local g, a, b = wallV.plane()
local car, sx, sy, sz, turn, ax, az = x, 0, g + 1.60 + a * x + b * -3.80 + up, 0, 0, 1, 0
local full = if sw.plumb then math.clamp((math.abs(x) - 1.2) / 0.5, 0, 1) else 0
if full > 0 then
local u, f, r = crawl.hull:up(), crawl.hull:forward(), crawl.hull:right()
local fl, rl = math.max(0.01, math.sqrt(f.x * f.x + f.z * f.z)), math.max(0.01, math.sqrt(r.x * r.x + r.z * r.z))
local U = vector.normalize(vector.create(-r.y * full, 1 + (u.y - 1) * full, f.y * full))
local F = vector.create(-(r.x * f.x + r.z * f.z) / fl, (u.x * f.x + u.z * f.z) / fl, fl)
local A = vector.create(rl, -(u.x * r.x + u.z * r.z) / rl, -(f.x * r.x + f.z * r.z) / rl)
F += (vector.create(0, 0, 1) - F) * (1 - full)
A += (vector.create(1, 0, 0) - A) * (1 - full)
local at = vector.create(0, g, 0) + A * x + F * -3.80
at += U * ((g + a * at.x + b * at.z - at.y) / U.y + up)
local s = at + U * 1.60 + F * 3.80                       -- where the mould's own origin goes
car = (s - U * 0.16 - F * 3.13).x
sx, sy, sz = s.x - car, s.y, s.z
turn = math.deg(math.acos(math.clamp(U.y, -1, 1)))
ax, az = U.z, -U.x
end
local key = car * 7 + sx * 31 + sy * 101 + sz * 331 + turn * ax * 17 + turn * az * 53
if math.abs(key - (wallV.at or 1e9)) < 0.01 then return end
wallV.at = key
wallParts.beam:slide(vector.create(math.sign(car) * math.max(0, math.abs(car) - 1.15), 0, 0))
wallParts.car:slide(vector.create(car, 0, 0))
wallV.hang:slide(vector.create(sx, sy, sz))
local long = math.sqrt(ax * ax + az * az)
if turn < 0.03 or long < 1e-4 then wallV.hang:spin(0, vector.create(1, 0, 0)) else wallV.hang:spin(turn, vector.create(ax / long, 0, az / long)) end
end

local groundWork
do
local LAY_Z, GROUND = -3.80, -1.60
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }
local C = 0.25
local RING = 256
local SWAP = { 0.3, 0.7, 1.5, 3, 5 }           -- m of ground swapped for concrete: the first try, the second...
local LAG = 20                                 -- ticks until the ground can be read after a change
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil
local hull = machine.body("hull")
local topV, xV = machine.value("wall_top"), machine.value("wall_x")
local concreteId: number? = nil
local dabs, dabNext, dabbed, dabDeep = {}, 1, 0, 0
local ring = table.create(RING, false)
local head, tail = 1, 0                        -- the squares being filled
local seen, seenOld, seenN = {}, {}, 0         -- squares taken down lately
local clock, lastX, lastZ, lastTop, wasOn = 0, 0, 0, 0, false
local laid, edits, done, lost, swapped, logWait = 0, 0, 0, 0, 0, 0

local function log(...)
if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then pcall(loader.log, "concrete_wall_paver (host):", ...) end
end
local function materialAt(x: number, y: number, z: number)
local ok, name, id = pcall(terrain.material, x, y, z)
if ok then return name, id end
return nil, nil
end

local function swap(x: number, z: number, cut: number, put: number, id: number)
terrain.dig(x, z, 0.12, cut)
edits += 1
while put > 0.001 do
local m = math.min(1, put)
terrain.fill(x, z, 0.12, m, id)
edits += 1
put -= m
end
end

local function findConcrete(p, f, r)
for _, d in dabs do
if d.at > 0 and clock - d.at >= 20 then
d.at = -1
local h = terrain.height(d.x, d.z) or d.h
local name = materialAt(d.x, h - 0.02, d.z)
if d.deep > 0 then
if d.was ~= nil then swap(d.x, d.z, d.deep, d.deep, d.was) end
elseif h > d.h + 0.005 then terrain.dig(d.x, d.z, 0.12, h - d.h) edits += 1 end
if name == "concrete" and concreteId == nil then
concreteId = d.id
log("concrete is material", d.id, "on this site (test dab)")
end
end
end
if concreteId ~= nil or clock < dabbed then return end
dabbed = clock + 3
if dabNext > 16 then
dabNext, dabbed = 1, clock + 60
dabDeep = if dabDeep == 0 then 0.7 elseif dabDeep < 1 then 3 else 0
table.clear(dabs)
return
end
local k = dabNext - 1
local lx, lz = (k % 4 - 1.5) * 0.5, LAY_Z - 0.5 * (k // 4)
local x, z = p.x - r.x * lx + f.x * lz, p.z - r.z * lx + f.z * lz
x, z = (x // C + 0.5) * C, (z // C + 0.5) * C
local h = terrain.height(x, z)
if h ~= nil then
local name, id = materialAt(x, h - 0.05, z)
if name == "concrete" and id ~= nil then
concreteId = id
log("concrete is material", id, "on this site (read off the ground)")
return
end
if dabDeep > 0 then swap(x, z, dabDeep, dabDeep, CANDIDATES[dabNext]) else
terrain.fill(x, z, 0.12, 0.05, CANDIDATES[dabNext])
edits += 1
end
dabs[dabNext] = { id = CANDIDATES[dabNext], x = x, z = z, h = h, at = clock, deep = dabDeep, was = id }
end
dabNext += 1
end

local function take(x: number, z: number, ax: number, az: number, top: number)
local long = math.abs(ax) + math.abs(az)
local half = math.max(sw.w, C * long) / 2        -- a slanting wall is never thinner than a square is across its corners
local reach = half + 0.1
local x0, x1 = (x - math.abs(ax) * reach - 0.1) // C, (x + math.abs(ax) * reach + 0.1) // C
local z0, z1 = (z - math.abs(az) * reach - 0.1) // C, (z + math.abs(az) * reach + 0.1) // C
for ix = x0, x1 do
local dx = (ix + 0.5) * C - x
for iz = z0, z1 do
local dz = (iz + 0.5) * C - z
local across, along = dx * ax + dz * az, dz * ax - dx * az
if across >= -half and across < half and along < 0.13 and along > -0.13 then
local key = ix * 1000003 + iz
if seen[key] == nil and seenOld[key] == nil and tail - head < RING - 2 then
if seenN >= 200 then
seen, seenOld, seenN = seenOld, seen, 0
table.clear(seen)
end
seen[key] = true
seenN += 1
tail += 1
ring[tail % RING + 1] = { (ix + 0.5) * C, (iz + 0.5) * C, top, clock, 0, 0 }      -- ..., next look, swaps, fills
end
end
end
end
end

local function fill()
local before = edits
for _ = 1, math.min(8, tail - head + 1) do
if edits - before >= 20 then return end      -- the rest next frame
local q = ring[head % RING + 1]
ring[head % RING + 1] = false
head += 1
local more = true
if clock >= q[4] then
local x, z = q[1], q[2]
local h = terrain.height(x, z)
local need = if h ~= nil then q[3] - h else 0
q[4] = clock + LAG
if h == nil or need > 4 or q[6] >= 6 then
more = false
lost += 1
if lost % 20 == 1 then log(string.format("left out at (%.2f, %.2f): top %.2f, ground %.2f, %d swaps", x, z, q[3], h or -1, q[5])) end
elseif need < -0.5 then                           -- a bank higher than the wall: left alone
more = false
done += 1
elseif materialAt(x, h - 0.02, z) ~= "concrete" then
if q[5] >= #SWAP then q[6] = 99 q[4] = clock else
q[5] += 1
local over = math.max(0, -need)
swap(x, z, over + SWAP[q[5]], SWAP[q[5]], concreteId)
swapped += 1
end
elseif need > 0.02 then
q[6] += 1
laid += math.max(0, terrain.fill(x, z, 0.12, math.min(1, need), concreteId) or 0)
edits += 1
else
more = false
done += 1
end
end
if more then
tail += 1
ring[tail % RING + 1] = q
end
end
end

groundWork = function(dt: number)
if not hasTerrain or loader == nil or loader.is_host == nil or not loader.is_host() then return end
clock += dt * 60
local on = sw.kit > 0 and machine.running()
if on or #dabs > 0 then
local p, f, r = hull:position(), hull:forward(), hull:right()
if concreteId == nil or (#dabs > 0 and dabs[#dabs].at > 0) then findConcrete(p, f, r) end
if on then
local fl = math.max(0.01, math.sqrt(f.x * f.x + f.z * f.z))
local lx = xV:get()
local u, y = hull:up(), (wallV.plane())
local fk, rk = 1, 1
if sw.plumb then fk, rk = 1 / fl, 1 / math.max(0.01, math.sqrt(r.x * r.x + r.z * r.z)) end
local x, z = p.x + u.x * y - r.x * rk * lx + f.x * fk * LAY_Z, p.z + u.z * y - r.z * rk * lx + f.z * fk * LAY_Z
local top = topV:get()
if not wasOn then
table.clear(seen) table.clear(seenOld)
seenN, lastX, lastZ, lastTop = 0, x, z, top
log(string.format("pouring: %.2f wide, top %.2f, %s side", sw.w, top, if lx > 0 then "left" else "right"))
end
local gone = math.sqrt((x - lastX) ^ 2 + (z - lastZ) ^ 2)
if gone > 3 then lastX, lastZ, lastTop, gone = x, z, top, 0 end
if gone >= 0.05 and machine.forward_speed() > 0 then
for k = 1, math.min(8, math.ceil(gone / 0.12)) do
local s = k / math.min(8, math.ceil(gone / 0.12))
take(lastX + (x - lastX) * s, lastZ + (z - lastZ) * s, -f.z / fl, f.x / fl, lastTop + (top - lastTop) * s)
end
lastX, lastZ, lastTop = x, z, top
end
end
end
if wasOn and not on then log(string.format("pour off: %d squares done, %d left out, %.1f m3, %d edits, %d swaps of loose ground", done, lost, laid, edits, swapped)) end
wasOn = on
if concreteId ~= nil and tail >= head then fill() end
logWait -= dt
if logWait <= 0 then
logWait = 5
if on then log(string.format("%d squares done, %d being filled, %d left out, %d swaps of loose ground, %.1f m3, concrete %s", done, tail - head + 1, lost, swapped, laid, tostring(concreteId))) end
end
end
end

local roleSaid = ""
local roleWait = 0
local groundFailed = false
local function sayRole()
if loader == nil or loader.log == nil then return end
local s = nil
if loader.session ~= nil then
local ok, v = pcall(loader.session)
if ok then s = v end
end
local online = s ~= nil and s.online == true
local host = loader.is_host ~= nil and loader.is_host()
local copy = machine.is_copy()
local edits = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil
local text = string.format("concrete_wall_paver: this game: %s, player %s, %s, ground edits %s: %s",
if online then "in a session" else "single player", tostring(s and s.player), if host then "host" else "guest",
if edits then "on" else "OFF (extended Luau off?)",
if host and edits then "this game lays the slab" else "the host's game lays the slab")
text ..= if copy then ", someone else drives" else ", driven here"
if text ~= roleSaid then
roleSaid = text
pcall(loader.log, text)
end
end

local ease = { usual = 1 / 60, rest = 0, work = 1, n = 0, said = 0 }
function ease.resting(dt: number): boolean
local slow = dt > 0.026 and dt > ease.usual * 1.6
ease.usual += (math.min(dt, 0.1) - ease.usual) * 0.02
ease.said += dt
if ease.rest > 0 then
ease.rest -= math.max(dt, dt * math.abs(machine.speed()) * 2.5)
if ease.rest > 0 then return true end
ease.work = 0
return false
end
ease.work += dt
if not slow or ease.work < 0.5 then return false end
ease.rest = 0.25
ease.n += 1
if ease.said > 30 and tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
ease.said = 0
pcall(loader.log, string.format("concrete_wall_paver: slow frame (%.0f ms), resting; %d so far", dt * 1000, ease.n))
end
return true
end

function render(dt)
if ease.resting(dt) then
t += dt
return
end
roleWait -= dt
if roleWait <= 0 then roleWait = 1 sayRole() end
small.busy = false
sw.code, sw.kit = sw.read(), sw.readKit()
if sw.kit ~= 0 then
local code = math.abs(sw.kit) - 1
sw.w, sw.plumb = (code % 4 + 1) / 4, math.floor(code / 8) % 2 == 0
end
local okGround, why = pcall(groundWork, dt)
if not okGround and not groundFailed then
groundFailed = true
if loader ~= nil and loader.log ~= nil then pcall(loader.log, "concrete_wall_paver: paving stopped by an error: " .. tostring(why)) end
end
t += dt
local running = machine.running()
local mouldDown = wallV.lift:get() > -0.1
if running and not wasRunning then sweep = 0 end
wasRunning = running
if sweep >= 0 then
sweep += dt
if sweep > SWEEP_S then sweep = -1 end
end

do
local raise = wallV.lift:get()
local x, up, h, w = wallV.x:get(), math.max(0, -raise), math.max(0, raise), sw.w
wallV.place(x, up)
local key = h * 1009 + w * 12007
if math.abs(key - wallV.key) > 0.005 then
wallV.key = key
wallParts.a:slide(vector.create(w / 2, 0, 0))
wallParts.b:slide(vector.create(-w / 2, 0, 0))
local top = math.max(0, h - 1)
for k = 1, 3 do
local by = vector.create(0, top * (k - 1) / 2, 0)
wallParts.sa[k]:slide(by)
wallParts.sb[k]:slide(by)
end
wallParts.top:slide(vector.create(0, h, 0))
wallParts.hop:slide(vector.create(0, top, 0))
local n = math.round(w * 4)
for k = 1, 4 do
wallParts.pan[k]:show(k <= n)
wallParts.pan[k]:slide(vector.create((k - 0.5) * 0.25 - w / 2, 0, 0))
end
end
end
local mode = sw.code % 4
local vel, spin = crawl.hull:velocity(), crawl.hull:spin()
local ahead, across = crawl.hull:forward(), -crawl.hull:right()
crawl.next = crawl.next % 4 + 1
for i, pod in pods do
cur[i] += math.clamp(60 * pod.steer:get() - cur[i], -60 * dt, 60 * dt)
local sn, cs = math.sin(math.rad(cur[i])), math.cos(math.rad(cur[i]))
if i == crawl.next then
local a = crawl.hull:height(vector.create(pod.x + 0.62 * sn, 0, pod.z + 0.62 * cs))
local b = crawl.hull:height(vector.create(pod.x - 0.62 * sn, 0, pod.z - 0.62 * cs))
local lie = math.deg(math.atan((a - b) / 1.24))
if lie == lie then pod.lie = math.clamp(lie, -12, 12) end
end
pod.pitch += (pod.lie - pod.pitch) * math.min(1, dt * 8)
if math.abs(cur[i] - pod.at) + math.abs(pod.pitch - pod.was) > 0.03 then
pod.at, pod.was = cur[i], pod.pitch
pod.part:turn(cur[i], pod.pitch)
end
local up = pod.leg:get()
up *= if up > 0 then 0.15 else 0.45
if math.abs(up - pod.up) > 0.002 then
pod.up = up
pod.part:slide(vector.create(0, up, 0))
end
local pace = vector.dot(vel + vector.cross(spin, across * pod.x + ahead * pod.z), ahead * cs + across * sn)
pod.pace = if pace == pace and math.abs(pace) < 50 then pace else 0
travel[i] += pod.pace * dt
end
local l, r = (pods[1].pace + pods[3].pace) / 2, (pods[2].pace + pods[4].pace) / 2

small.n += 1
small.dt += dt
local pace = math.max(math.abs(l), math.abs(r))
local turned = pace > 0.001 and (pace > 1 or small.n % 2 == 0 or small.held > 0)
if turned and small.busy and small.held < 2 then
turned = false
small.held += 1
end
if turned then
small.held = 0
local share = {}
for i, d in travel do share[i] = (d % PITCH) / PITCH end
for _, s in SHOES do
s.part:turn(share[s.side] * s.turn)
end
for _, s in IDLERS do
s.part:turn(math.deg(travel[s.side] / IDLER_R) % 360)
end
end

small.wait += 1
if small.wait < 3 or ((turned or small.busy) and small.wait < 6) then return end
small.wait = 0
dt, small.dt = small.dt, 0

local vib = (running and mouldDown) and 1 or 0
local load = engineLoad()
needle("rpm", machine.rpm() / 2500, dt, vib * (0.006 + 0.010 * load))
needle("load", load, dt, vib * (0.010 + 0.020 * load))

needle("trk_l", math.abs(l) / 1.5, dt, vib * 0.004)
needle("trk_r", math.abs(r) / 1.5, dt, vib * 0.004)
local swLights, swBeacon, swWork, vibrOn = bit(16), bit(32), bit(64), bit(128)
local swMist, estop, stringOn = sw.mist == true, bit(256), math.floor(sw.code / 4) % 4 > 0
local fwd = machine.forward_speed()
local paving = sw.kit > 0 and running and mouldDown and fwd > 0.01 and not estop
local vibrating = paving and vibrOn

local hot = 0.06
if running then
hot = 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 + (vibrating and 0.03 or 0)
end
local tauC, tauH = 240, 360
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

show(lightsLamps, swLights)
show(workLamps, swWork)
local reversing = running and fwd < -0.05
show(backupLamps, reversing)
local lead = math.floor(t * 16) % 8
for _, ring in beacons do
for k, p in ring do
local d = (k - 1 - lead) % 8
put(p, if swBeacon and d < 3 then 0 else 180)
end
end
local states = { swLights, swBeacon, swWork, vibrOn, swMist }
for i, p in rockers do
put(p, if states[i] then 14 else -14)
put(rockerLeds[i], if states[i] then 0 else 180)
end
put(keyTurn, if running then -45 else 0)
local blinkFast = (t % 0.5) < 0.28
put(estopLed, if estop and blinkFast then 0 else 180)
local warnOn = { temp.coolant > 0.80 and (temp.coolant <= 0.92 or blinkFast), temp.hydoil > 0.85, lugFor > 8,
sw.kit > 0 and running and not vibrOn, estop and blinkFast }
for i, p in warnLeds do put(p, if warnOn[i] then 0 else 180) end
local off = 0
local tol = tune.string_tol or 0.04
if stringOn then off = ({ 0, 2 * tol, -2 * tol })[math.floor(sw.code / 4) % 4] end
put(lineLeds[1], if stringOn and off > tol then 0 else 180)
put(lineLeds[2], if stringOn and math.abs(off) <= tol then 0 else 180)
put(lineLeds[3], if stringOn and off < -tol then 0 else 180)

for i, p in vibs do
put(p, if vibrating then 3 * math.sin(t * 157 + i * 1.7) else 0)
end
local capWant = 0
if running then capWant = 8 + 30 * math.clamp(machine.rpm() / 2100, 0, 1) + 25 * load end
if sweep >= 0 then capWant = 70 end
capOpen += (capWant - capOpen) * math.min(1, dt * 5)
put(rainCap, capOpen + (running and 2.5 * math.sin(t * 31) * (0.4 + load) or 0))

if engineVoice ~= nil then
local work = engineLoad() + (paving and 0.15 or 0) + (vibrating and 0.10 or 0)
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

needle("tab_speed", math.abs(machine.speed()), dt, 0)
needle("tab_mould", math.max(0, wallV.lift:get()) / 3, dt, 0)
local blink = (t % 0.8) < 0.45
lampOn.pave = sw.kit > 0
lampOn.lock = bit(512)
lampOn.travel = bit(2048)
lampOn.warn = bit(1024) and blink
lampOn.engine = running
lampOn.all, lampOn.front, lampOn.rear = mode == 0, mode == 1 or mode == 3, mode == 2 or mode == 3
for _, n in LAMPS do
put(lamps[n], lampOn[n] and 0 or 180)
end
end

local tabFuel = machine.part("gauge_tab_fuel")
local tabFuelL = machine.value("fuel_l")
local tabFuelLamp = machine.part("gauge_tab_l_fuel")
local tabFuelShown: number? = nil
local tabFuelT = 0

local tabFuelRender = render
function render(dt)
tabFuelRender(dt)
tabFuelT += dt
local share = math.clamp(tabFuelL:get() / tune.tank_l, 0, 1)
local shown = tabFuelShown or share
shown += (share - shown) * math.min(1, dt * 3)
tabFuelShown = shown
put(tabFuel, -270 * shown)
put(tabFuelLamp, if share < 0.15 and (tabFuelT % 1.0) < 0.55 then 0 else 180)
end

function rgcFuelScreen()   -- its own function: Luau allows 200 locals in one
local UNIT = 1
local tankRaw = machine.value("fuel_l")
local tankValue = {}
function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
local LABEL = "Concrete Wall Paver"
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
if loader == nil or loader.controlled == nil or loader.gauge == nil or world == nil or world.nearest == nil then return end
name_wait -= dt
if name_wait <= 0 then
name_wait = 0.25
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
local q = b:position() - b:right() * 0.6 + b:up() * 2.8 + b:forward() * (-0.7)
pcall(r.smoke, q.x, q.y, q.z, i % 4)
end
end
end
rgc_smoke_new()
