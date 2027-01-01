
local PAN_Y = -1.30
local LAY_Z = -5.35
local CUT_Z = -3.05
local LIFT_MIN = -0.60
local PAVE_LIFT = 0.24
local MILESTONE_M = 25
local JOINT_DELAY = 180
local CANDIDATES = { 7, 8, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15, 0 }

local hull = machine.body("hull")
local mouldRam = machine.ram("mould_ram")
local steerMode = 0
local MODE_NAMES = { "Steering: all pods", "Steering: front pods", "Steering: rear pods", "Steering: crab" }
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil

local concreteId: number? = nil
local probing = false
local probeNext = 1
local probeRound = 0
local probes = {}
local frontDone, rearDone = {}, {}
local doneCount = 0
local frontQ, rearQ, jointQ = {}, {}, {}
local frontHead, rearHead, jointHead = 1, 1, 1
local laidM3, dugM3 = 0, 0
local cellsLaid, cellsDug = 0, 0
local skipped = 0
local wasPaving = false
local lockOn, lockPending = false, false
local lockY = 0
local warned = {}
local lastToast = {}
local logWait = 0
local lastWarnAt = -100
local samples = {}
local gain = 0.80
local clock = 0
local now = 0
local datum = 0
local datumLogged = false

local paveDist = 0
local nextJointAt = 0
local nextMilestone = MILESTONE_M
local jointLines = {}
local jointsCut = 0
local rate = 0
local pour = { dist = 0, m3 = 0, time = 0, joints = 0, on = false }
local autoHeld = false
local handRest: number? = nil
local wasSkipped = 0

local was = {}
local coolant, hydOil = 0.08, 0.06
local lugFor = 0
local stringOn = false
local strX, strZ, strY = 0, 0, 0
local strRX, strRZ = 1, 0
local strOff = 0

local kit = { hold = machine.grade("hold"), sw = machine.value("sw"), slope = machine.value("kit_slope"),
engaged = false, widen = false, side = 0, new = 0, err = 0, look = 0, logged = 0,
mode = 0, lean = 0, working = 0, guide = 0, owed = 0, lastMean = 0, lastLift = 0, cruise = false, lost = 0, lapLook = 0, lapRow = 0, laps = {}, lapLogged = 0,
work = machine.value("kit_work"), fin = nil :: number?, ended = false, wasOn = false, bare = 0, none = false,
why = "no concrete going down", armSide = 0, armLost = 0 }

local function log(...)
if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
pcall(loader.log, "concrete_paver_narrow:", ...)
end
end

local function note(...)
if loader ~= nil and loader.log ~= nil then
pcall(loader.log, "concrete_paver_narrow:", ...)
end
end

local function warnOnce(key: string, text: string)
if not warned[key] then
warned[key] = true
machine.toast(text)
log(text)
end
end

local function warnEvery(key: string, every: number, text: string)
local t = lastToast[key]
if t == nil or now - t >= every then
lastToast[key] = now
lastWarnAt = now
machine.toast(text)
log(text)
end
end

local function tuneOr(name: string, default: number): number
local ok, v = pcall(function() return tune[name] end)
if ok and type(v) == "number" then return v end
return default
end

local function clockText(s: number): string
s = math.floor(s)
return string.format("%d:%02d", math.floor(s / 60), s % 60)
end

local function toWorld(lx: number, ly: number, lz: number)
local p = hull:position()
local u = hull:up()
local f = hull:forward()
local r = hull:right()
return p.x - r.x * lx + u.x * ly + f.x * lz,
p.y - r.y * lx + u.y * ly + f.y * lz + datum,
p.z - r.z * lx + u.z * ly + f.z * lz
end

local function slopes(): (number, number)
local f = hull:forward()
local r = hull:right()
local function pct(s: number): number
local c = math.sqrt(math.max(1e-6, 1 - s * s))
return 100 * s / c
end
return pct(f.y), pct(-r.y)
end

local function calibrate()
local p = hull:position()
local th = terrain.height(p.x, p.z)
local over = hull:height()
if th ~= nil and over ~= nil then
datum = th - (p.y - over)
if not datumLogged then
datumLogged = true
log(string.format("datum: frame at y %.3f, %.3f over the ground, terrain there %.3f: offset %.3f", p.y, over, th, datum))
end
end
end

local function cellOf(x: number, z: number)
local c = tune.cell
local ix, iz = math.floor(x / c), math.floor(z / c)
return ix * 1000003 + iz, (ix + 0.5) * c, (iz + 0.5) * c
end

local function materialAt(x: number, y: number, z: number)
if terrain.material == nil then return nil, nil end
local ok, name, id = pcall(terrain.material, x, y, z)
if ok then return name, id end
return nil, nil
end

local function panY(): number
return PAN_Y + machine.joint("mould_lift")
end

local function shapeTop(lx: number, top: number, withLip: boolean): number
local y = top - math.abs(lx) * tuneOr("crown", 0) / 100
local lip = tuneOr("edge_lip", 0)
if withLip and lip > 0.001 and tune.slab_width / 2 - math.abs(lx) <= tuneOr("lip_width", 0.30) then
y += lip
end
return y
end

function kit.slabAt(lx: number, lz: number): (boolean, number)
local x, _, z = toWorld(lx, panY(), lz)
local h = terrain.height(x, z)
if h == nil then return false, 0 end
return materialAt(x, h - 0.05, z) == "concrete", h
end

function kit.findSlab(dt: number)
kit.look -= dt
if kit.look > 0 then return end
kit.look = 0.2
local function edge(side: number): (boolean, number)
local a, ha = kit.slabAt(side * 1.15, -4.1)
if not a then return false, 0 end
local b, hb = kit.slabAt(side * 0.85, -4.1)
return b, (ha + hb) / 2
end
local side = if kit.side ~= 0 then kit.side else 1
local found, h = edge(side)
if not found then
side = -side
found, h = edge(side)
end
local all = found
if all then
for k = -3, 3 do
if not kit.slabAt(k * 0.38, -4.1) then all = false break end
end
end
kit.fullFor = if all then (kit.fullFor or 0) + 0.2 else 0
if all and (kit.full or kit.fullFor > (if kit.side ~= 0 and kit.wasOn then 4 else 0.5)) then
kit.side = 0
kit.fullTurn = if kit.fullTurn == 1 then -1 else 1
local ends = kit.fullEnds or {}
kit.fullEnds = ends
local s, off = kit.fullTurn, false
for k = 0, 20 do
if not kit.slabAt(s * (1.6 + k * 0.5), -4.1) then
ends[s], off = k * 0.5 + 2.3, true
break
end
end
if not off then ends[s] = 99 end
local l, r = ends[1] or 99, ends[-1] or 99
kit.full = if ends[1] == nil or ends[-1] == nil then "Pan all on old slab"
elseif math.min(l, r) > 90 then "Pan all on old slab: drive to its edge to widen"
else string.format("Pan all on old slab: steer %s %.1f m to widen", if l <= r then "left" else "right", math.min(l, r))
if machine.occupied() and ends[1] ~= nil and ends[-1] ~= nil then warnEvery("full", 12, kit.full) end
return
end
if not all then kit.full, kit.fullEnds = nil, nil end
if not found then
kit.side = 0
return
end
local _, y, _ = toWorld(side * 1.0, panY(), -4.1)
kit.err = h - y
local old = 0.5
while old < 2.5 do
if not kit.slabAt(side * (1.3 - old), -4.1) then break end
old += 0.25
end
if old >= 1.15 then
local function spot(at: number): (number?, number)
local x, _, z = toWorld(side * at, panY(), -2.70)
x, z = (x // tune.cell + 0.5) * tune.cell, (z // tune.cell + 0.5) * tune.cell
local top, p, r = terrain.height(x, z), hull:position(), hull:right()
if top == nil or materialAt(x, top - 0.05, z) ~= "concrete" then return nil, 0 end
return top, -((x - p.x) * r.x + (z - p.z) * r.z)
end
local h1, l1 = spot(1.15)
local h2, l2 = spot(1.3 - old + 0.35)
if h1 ~= nil and h2 ~= nil and math.abs(l1 - l2) > 0.3 then
local now_ = math.clamp(100 * (h1 - h2) / (l1 - l2), -8, 8)
kit.lapLean = if kit.lapLean == nil then now_ else kit.lapLean + (now_ - kit.lapLean) * 0.1
end
end
kit.new = math.max(0, 2.7 - old)
if side ~= kit.side and not all then
kit.side = side
machine.toast(string.format("Widening: old slab on the %s, about %.1f m new", side > 0 and "left" or "right", kit.new))
log(string.format("widening: old slab %s, height %.3f, about %.2f m new", side > 0 and "left" or "right", h, kit.new))
end
end

function kit.follow(dt: number, transport: boolean): number?
local ok, hand = pcall(machine.lever, "kit_lift")
local byHand = ok and type(hand) == "number" and math.abs(hand) > 0.1
kit.engaged = kit.hold:engaged()
if kit.engaged and (byHand or transport) then
kit.hold:let_go()
kit.engaged = false
end
if kit.widen and hasTerrain then kit.findSlab(dt) else kit.side, kit.full, kit.fullEnds, kit.fullFor = 0, nil, nil, 0 end
local mode, slope = 0, 0
if kit.widen then
mode = 2
elseif kit.engaged then
mode = 1
local _, cross = slopes()
slope = math.clamp(cross - 100 * kit.hold:cross_error() / 2.7, -12, 12)
kit.logged -= dt
if kit.logged <= 0 then
kit.logged = 5
log(string.format("grade hold: pan to rise %.3f m, machine's cross slope %.2f%%, cross error %.3f m, slab's %.2f%%",
kit.hold:error(), cross, kit.hold:cross_error(), slope))
end
end
kit.mode, kit.lean = mode, slope
kit.slope:set(slope)
if byHand or transport then return nil end
if mode == 2 then return if kit.side ~= 0 then kit.err else nil end
if mode == 1 then return kit.hold:error() end
return nil
end

local FINISH_M = 2.7
function kit.finish(dt: number, paveOn: boolean, transport: boolean, estop: boolean, lift: number): boolean
kit.ended = false
if paveOn or estop then
kit.fin = nil
elseif kit.wasOn and pour.on and pour.dist > 0.05 and not kit.none and not transport and lift < 0.25 then
kit.fin = 0
machine.toast(if kit.cruise then "Finishing: filling the hole, then cruise stops"
else string.format("Finishing: drive on %.1f m to fill the hole", FINISH_M))
log("finishing: no more cutting")
end
kit.wasOn = paveOn
if kit.fin ~= nil then
kit.fin += machine.forward_speed() * dt
if transport or lift >= 0.25 then
machine.toast("Mould up: the end of the cut is left open")
log(string.format("finishing broken off, %.2f m of %.1f done", kit.fin, FINISH_M))
kit.fin = nil
elseif kit.fin >= FINISH_M then
kit.fin = nil
kit.ended = true
log("finished: the hole is filled")
end
end
kit.working = if paveOn and not transport then 2 elseif kit.fin ~= nil then 1 else 0
return paveOn or kit.fin ~= nil
end

function kit.noPour(): string
local guest = loader ~= nil and loader.is_host ~= nil and not loader.is_host()
return if guest then "Host's game stopped pouring: stop and order a new paver" else "No concrete going down: stop and order a new paver"
end
kit.watch = { rows = table.create(32, false), head = 1, tail = 0, due = 1, dusty = 0, turn = 0, gone = 0, miss = table.create(7, 0), alive = 0, idle = 0, last = "", seen = 0, bad = 0 }
local WATCH_Z, WATCH_BACK, WATCH_EVERY = -1.7, LAY_Z - 3.0, 0.5
function kit.pourWatch(laying: boolean, paving: boolean, metres: number)
local w = kit.watch
if not laying then
if w.tail >= w.head or w.seen > 0 then
if w.seen > 0 then log(string.format("pour watch: %d spots looked at, %d missed, %d dusty edges", w.seen, w.bad, w.dusty)) end
for i = 1, 32 do w.rows[i] = false end
for i = 1, 7 do w.miss[i] = 0 end
w.alive = 0
w.head, w.tail, w.due, w.dusty, w.gone, w.idle, w.seen, w.bad, w.last = 1, 0, 1, 0, 0, 0, 0, 0, ""
end
return
end
if not paving then return end
w.gone += math.max(0, metres)
if w.gone >= WATCH_EVERY and not kit.past and w.tail - w.head + 1 < 32 then
w.gone = 0
local row = table.create(35, 0)
for i = 1, 7 do
local x, _, z = toWorld((i - 4) * 0.38, 0, WATCH_Z)
local h = terrain.height(x, z)
row[i * 3 - 2], row[i * 3 - 1] = x, z
row[i * 3] = if h == nil then 1e6 elseif materialAt(x, h - 0.05, z) == "concrete" then h - 1e4 else h
end
w.tail += 1
w.rows[(w.tail - 1) % 32 + 1] = row
return
end
if w.head > w.tail then return end
local p, fw, r = hull:position(), hull:forward(), hull:right()
if w.due <= w.tail then
local d = w.rows[(w.due - 1) % 32 + 1]
if (d[10] - p.x) * fw.x + (d[11] - p.z) * fw.z <= LAY_Z then
for i = 1, 7 do d[21 + i] = -((d[i * 3 - 2] - p.x) * r.x + (d[i * 3 - 1] - p.z) * r.z) end
w.due += 1
end
end
if w.due > w.head then
w.turn = if w.turn + 1 < w.due and w.turn >= w.head then w.turn + 1 else w.head
local d = w.rows[(w.turn - 1) % 32 + 1]
for i = 1, 7 do
if d[28 + i] == 0 then
local h = terrain.height(d[i * 3 - 2], d[i * 3 - 1])
if h ~= nil and materialAt(d[i * 3 - 2], h - 0.05, d[i * 3 - 1]) == "concrete" then d[28 + i] = 1 end
end
end
end
if w.due <= w.head then return end
local row = w.rows[(w.head - 1) % 32 + 1]
local dx, dz = row[10] - p.x, row[11] - p.z
local flat = math.max(0.01, fw.x * fw.x + fw.z * fw.z)
if (dx * fw.x + dz * fw.z) / flat > WATCH_BACK then return end
w.rows[(w.head - 1) % 32 + 1] = false
w.head += 1
local alive, missed, low = 0, 0, 0
for i = 1, 7 do
local x, z, was = row[i * 3 - 2], row[i * 3 - 1], row[i * 3]
local lx, lz = -((x - p.x) * r.x + (z - p.z) * r.z), (x - p.x) * fw.x + (z - p.z) * fw.z
local h = terrain.height(x, z)
local miss = false
if h ~= nil and was < 1e5 and math.abs(row[21 + i]) < 1.2 then
local old = was < -5e3
local h0 = if old then was + 1e4 else was
local concrete = materialAt(x, h - 0.05, z) == "concrete"
local _, y, _ = toWorld(lx, panY(), lz)
w.seen += 1
if not concrete and row[28 + i] == 1 then
concrete = true
w.dusty += 1
end
if math.abs(h - h0) > 0.01 and math.abs(y - h) < 0.15 or concrete and not old then alive += 1 end
if not concrete or old and not kit.widen and math.abs(h - h0) <= 0.01 and y - h > 0.10 then
miss = true
if y - h > 0.95 then low += 1 end
end
end
if miss then
missed += 1
w.bad += 1
w.miss[i] += WATCH_EVERY
else
w.miss[i] = 0
end
end
w.alive = alive
w.idle = if alive > 0 or missed == low then 0 else w.idle + WATCH_EVERY
if w.idle >= 1.5 then
kit.none, kit.why = true, "no concrete going down"
warnEvery("bare", 10, kit.noPour())
return
end
local left, middle, right, n = false, false, false, 0
for i = 1, 7 do
if w.miss[i] >= 1.5 then
n += 1
if i <= 2 then right = true elseif i >= 6 then left = true else middle = true end
end
end
local where = if n == 0 then ""
elseif n >= 6 then "across the pan"
elseif left and right then "on both sides"
elseif left then (if middle then "on the left half" else "on the left")
elseif right then (if middle then "on the right half" else "on the right")
else "in the middle"
if n > 0 and not (n >= 6 and alive > 0) then
warnEvery("part", 10, if low > 0 and low == missed then string.format("Ground too low %s: no concrete there", where)
else string.format("Concrete missing %s: %d of 7 spots bare", where, n))
end
if where ~= w.last then
w.last = where
log(if n > 0 then string.format("pour watch: concrete missing %s (%d of 7 spots)", where, n) else "pour watch: the whole width is poured again")
end
end

function kit.pastEnd(laying: boolean, paveOn: boolean): boolean
if not laying or not kit.widen or (paveOn and kit.side ~= 0) then
kit.past = false
elseif paveOn and not kit.past then
kit.past = true
local w = kit.watch
local p, fw = hull:position(), hull:forward()
while w.tail >= w.head and w.tail >= w.due do
local d = w.rows[(w.tail - 1) % 32 + 1]
if (d[10] - p.x) * fw.x + (d[11] - p.z) * fw.z <= -4.1 then break end
w.rows[(w.tail - 1) % 32 + 1] = false
w.tail -= 1
end
end
return kit.past == true
end

function kit.check(paving: boolean, metres: number)
if not paving then return end
local found = false
local z0 = LAY_Z - (if loader ~= nil and loader.is_host ~= nil and not loader.is_host() then 3.0 else 1.2)
for k = -1, 1 do
if kit.slabAt(if kit.widen then -kit.side * (0.6 + 0.4 * k) else k * 0.5, z0) then found = true break end
end
if found then
kit.bare, kit.none = 0, false
elseif pour.dist > 1.8 - (z0 - LAY_Z) then
kit.bare += metres
if kit.bare > 1.5 then
local x, y, z = toWorld(if kit.widen then -kit.side * 0.7 else 0, panY(), z0)
local h = terrain.height(x, z)
local name = if h ~= nil then materialAt(x, h - 0.05, z) else nil
if h ~= nil and y - h > 0.95 then
kit.none, kit.why = true, "ground too low"
warnEvery("low", 8, string.format("Ground %.1f m too low here: fill it first", y - h))
elseif h ~= nil and name ~= nil and math.abs(y - h) < 0.2 and (kit.bare < 8 or kit.watch.alive > 0) and kit.watch.idle < 1.5 then
warnEvery("loose", 10, "Concrete isn't taking on this " .. name)
else
kit.none, kit.why = true, "no concrete going down"
warnEvery("bare", 10, kit.noPour())
end
end
end
end

kit.pedal, kit.parked, kit.revs = machine.value("pedal"), machine.value("hold_brake"), machine.value("revs")
kit.crawlers = { { 1, 1.7, machine.value("crawler_fl") }, { -1, 1.7, machine.value("crawler_fr") }, { 1, -1.7, machine.value("crawler_rl") }, { -1, -1.7, machine.value("crawler_rr") } }
kit.bend, kit.crab = 0, 0
kit.led, kit.push, kit.standing, kit.said = 0, 0, true, 0
local TOP_SPEED = 5.6
local FULL_SPEED = 1.25
local BACK_MOST = 0.35
function kit.go(want: number, range: number, busy: boolean, dt: number)
local v = machine.forward_speed()
local running = machine.running()
kit.revs:set(if not running then 0 elseif busy or want ~= 0 or math.abs(v) > 0.1 then ({ 0.62, 0.85, 1, 1 })[range] else 0)
if machine.lever("brake") > 0.05 or not running then
kit.led, kit.push, kit.standing = v, 0, math.abs(v) < 0.15
kit.pedal:set(0)
kit.parked:set(if kit.standing then 1 elseif running then 0 else 0.5)
return
end
local quick = if range == 4 then 1.5 else 0.8
if math.abs(want) < math.abs(kit.led) then quick = if range == 4 or math.abs(v) > 1.2 then 2.5 else 0.8 end
kit.led += math.clamp(want - kit.led, -quick * dt, quick * dt)
kit.led = math.clamp(kit.led, v - 1, v + 1)
kit.standing = want == 0 and math.abs(kit.led) < 0.03 and (kit.standing or math.abs(v) < 0.08)
if kit.standing then
kit.push = 0
kit.pedal:set(0)
kit.parked:set(1)
return
end
kit.parked:set(0)
local able = math.min(1, FULL_SPEED / math.max(math.abs(v), 0.01))
local fore = if v < -0.05 then BACK_MOST else able
local back = if v > 0.05 then BACK_MOST else able
local err = kit.led - v
kit.push = math.clamp(kit.push + err * dt * 1.2, -back, fore)
local pedal = math.clamp(err * 0.5 + kit.push, -back, fore)
kit.pedal:set(pedal)
kit.said -= dt
if range == 4 and kit.said <= 0 then
kit.said = 5
log(string.format("travel: %.1f km/h of %.1f asked, push %.0f of %.0f kN, slope %.0f%%", v * 3.6, want * 3.6, pedal * 200, fore * 200, hull:forward().y * 100))
end
end

function kit.steer(lift: number, dt: number)
local s = -machine.lever("steer")              -- the control's right end is its positive one
local down = lift < 0.25
local cap = if down then 50 else 60
local ahead = if steerMode == 1 then 1.7 elseif steerMode == 2 then -1.7 elseif down then -LAY_Z else 0
local most = 1 / (1.0 + (1.7 + math.abs(ahead)) / math.tan(math.rad(cap)))
local v = machine.forward_speed()
most = math.min(most, 3.5 / math.max(v * v, 0.01))
kit.bend += math.clamp((if steerMode == 3 then 0 else s * most) - kit.bend, -0.1 * dt, 0.1 * dt)
kit.crab += math.clamp((if steerMode == 3 then s * math.min(cap, 45) else 0) - kit.crab, -30 * dt, 30 * dt)
for _, c in kit.crawlers do
local deg = math.deg(math.atan((c[2] + ahead) * kit.bend / (1 - c[1] * 1.0 * kit.bend))) + kit.crab
c[3]:set(math.clamp(deg / 60, -1, 1))
end
end

function kit.travel(dt: number, paveOn: boolean, laying: boolean, estop: boolean)
local throttle = machine.lever("throttle")
local share = machine.lever("range")
local range = if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4
kit.lost = if paveOn and kit.widen and kit.side == 0 then kit.lost + dt else 0
local stop: string? = nil
if estop then stop = "emergency stop"
elseif not machine.running() then stop = "engine stopped"
elseif not machine.occupied() then stop = "seat empty"
elseif machine.lever("brake") > 0.1 then stop = "brake"
elseif throttle < -0.1 then stop = "reverse"
elseif laying and range == 4 then stop = "range 4 is too fast to pave"
elseif kit.ended then stop = "slab finished"
elseif kit.none then stop = kit.why
elseif kit.lost > 0.6 then stop = if kit.full then "pan all on old slab" else "no old slab under the pan" end
local pressed = machine.occupied() and machine.pressed("cruise")
if kit.cruise and (pressed or stop ~= nil) then
kit.cruise = false
local text = if stop ~= nil then "Cruise off: " .. stop else "Cruise off"
if machine.occupied() then machine.toast(text) end
log(text)
elseif pressed then
if stop ~= nil then
machine.toast("No cruise: " .. stop)
else
kit.cruise = true
machine.toast(string.format("Cruise on, range %d (X, brake or reverse to stop)", range))
log(string.format("cruise on, range %d", range))
end
end
local ask = if kit.cruise then 1 elseif math.abs(throttle) < 0.03 then 0 else math.clamp(throttle, -1, 1)
kit.go(ask * share * TOP_SPEED, range, laying, dt)
end

function kit.lapAt(side: number, lz: number): number?
local function old(o: number): boolean
return (kit.slabAt(side * (1.35 - o), lz))
end
local a, b
if old(0.1) then
a, b = 0.1, 0.6
while old(b) do
if b > 2.4 then return 2.7 end
a, b = b, b + 0.5
end
else
a, b = -0.4, 0.1
while not old(a) do
if a < -2.8 then return nil end
a, b = a - 0.5, a
end
end
for _ = 1, 5 do
local m = (a + b) / 2
if old(m) then a = m else b = m end
end
return (a + b) / 2
end

function kit.pins(dt: number, paveOn: boolean)
if loader == nil or loader.marker == nil or not hasTerrain then return end
if not kit.widen or not machine.occupied() then
if kit.pinned then
kit.pinned = false
for _, s in { 1, -1 } do pcall(loader.marker, "paver_edge_" .. s, nil) end
end
kit.laps = {}
return
end
kit.pinned = true
kit.lapLook -= dt
if kit.lapLook <= 0 then
kit.lapLook = 0.1
kit.lapRow = kit.lapRow % 4 + 1
for _, s in { 1, -1 } do
local rows = kit.laps[s] or {}
kit.laps[s] = rows
rows[kit.lapRow] = if kit.side == -s then false else (kit.lapAt(s, 4.35 + 0.25 * kit.lapRow) or false)
end
end
local lap = {}
for _, s in { 1, -1 } do
local n, sum = 0, 0
for _, v in kit.laps[s] or {} do
if v then n += 1 sum += v end
end
if n >= 2 then lap[s] = sum / n end
end
local side = kit.side
if side == 0 and (lap[1] == nil) ~= (lap[-1] == nil) then side = if lap[1] ~= nil then 1 else -1 end
for _, s in { 1, -1 } do
local id = "paver_edge_" .. s
if side == -s then
pcall(loader.marker, id, nil)
else
local x, y, z = toWorld(s * 0.35, panY(), 4.9)
local text = kit.full or "Old slab's edge here"
if side == s then
local v = lap[s]
if v == nil then
text = "No old slab ahead"
else
local d = 1 - v
local turn = if (d > 0) == (s > 0) then "left" else "right"
local way = if math.abs(d) <= 0.3 then "OK" else string.format("steer %s %.1f m", turn, math.abs(d))
text = if v < 0 then string.format("Old slab %.1f m outside, %s", -v, way)
else string.format("Overlap %.1f m, %s", v, way)
if paveOn and kit.side ~= 0 and machine.forward_speed() > 0.01 and (v < 0.4 or v > 1.8) then
warnEvery("lap", 10, text)
end
kit.lapLogged -= dt
if kit.lapLogged <= 0 then
kit.lapLogged = 5
log(string.format("overlap ahead %.2f m, old slab %s", v, s > 0 and "left" or "right"))
end
end
end
pcall(loader.marker, id, x, terrain.height(x, z) or y, z, text, 0.5)
end
end
end

local function autoGrade(lift: number, rise: number?)
if rise ~= nil then
local want = lift + rise
if not kit.widen and (want < LIFT_MIN - 0.02 or want > PAVE_LIFT) then
warnEvery("reach", 8, string.format("Grade out of the mould's reach (%+.2f m)", rise))
end
local go = math.clamp(rise, LIFT_MIN - lift, PAVE_LIFT - lift)
if math.abs(go) > 0.005 then mouldRam:ask(math.clamp(go / 0.06, -1, 1), 1) end
return
end
if not lockOn or tuneOr("auto_grade", 1) < 0.5 then
autoHeld = false
return
end
local ok, hand = pcall(machine.lever, "kit_lift")
if ok and type(hand) == "number" and handRest == nil then handRest = hand end
if ok and type(hand) == "number" and handRest ~= nil and math.abs(hand - handRest) > 0.1 then
if not autoHeld then
autoHeld = true
machine.toast("Auto grade paused: mould by hand")
end
return
end
if autoHeld then
autoHeld = false
machine.toast("Auto grade back on")
end
local _, y, _ = toWorld(0, panY(), LAY_Z)
local err = lockY - y
local want = lift + err
if want < LIFT_MIN - 0.02 or want > PAVE_LIFT then
warnEvery("reach", 8, string.format("Grade lock out of reach (%+.2f m): G to relock", err))
return
end
if math.abs(err) > 0.008 then
mouldRam:ask(math.clamp(err / 0.06, -1, 1), 1)
end
end

kit.legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
kit.lev = { front = 0, rear = 0, nose = 0, mean = 0, state = "legs home", roll = nil :: number?, pitch = nil :: number?, slope = nil :: number?, known = false, full = false }
function kit.level(dt: number, on: boolean, lean: number, world: boolean)
local L, UP, DOWN, ZC = kit.lev, 0.15, 0.45, 1.7
if not L.known then
L.known = true
local at = {}
for i, v in kit.legs do
local x = v:get()
at[i] = if x > 0 then x * UP else x * DOWN
end
L.front, L.rear, L.nose = (at[1] - at[2]) / 2, (at[3] - at[4]) / 2, (at[3] + at[4] - at[1] - at[2]) / 2
L.mean = (at[1] + at[2] + at[3] + at[4]) / 4
end
local roll, pitch = -math.deg(math.asin(math.clamp(hull:right().y, -1, 1))), math.deg(math.asin(math.clamp(hull:forward().y, -1, 1)))
L.roll = if L.roll == nil then roll else L.roll + (roll - L.roll) * math.min(1, dt / 0.1)
L.pitch = if L.pitch == nil then pitch else L.pitch + (pitch - L.pitch) * math.min(1, dt / 0.2)
local v = machine.forward_speed()
local ground = L.pitch - math.deg(math.atan(L.nose / (2 * ZC)))
L.slope = if L.slope == nil then ground else L.slope + (ground - L.slope) * math.min(1, math.abs(v) * dt / 3.4)
L.full = false
if not machine.running() then
L.state = "legs as they stand"
return
end
local span = (UP + DOWN) / 2 - 0.005
if on and math.abs(v) < 2 then
local err, nose = L.roll - lean, L.pitch - (if world then 0 else L.slope)
if math.abs(nose) > 0.05 then L.nose -= math.clamp(nose * 0.067, -0.2, 0.2) * dt end
if math.abs(err) > 0.05 then
local by = math.clamp(err * 0.042, -0.15, 0.15) * dt
L.full = math.abs(L.rear + by) > span
L.front += by
L.rear += by
end
local l, r = machine.signal("track_fl.load"), machine.signal("track_fr.load")      -- the front pair shares its load
local off = if l + r > 20000 then (l - r) / (l + r) else 0
if math.abs(off) > 0.04 then L.front += off * 0.09 * dt end
if world and math.abs(nose) > 0.5 and L.stuck then L.full = true end
L.state = if L.full then "LEGS AT THEIR END" elseif math.abs(err) > 0.3 then "levelling" else "level"
else
for _, n in { "front", "rear", "nose" } do L[n] -= math.clamp(L[n], -0.05 * dt, 0.05 * dt) end
L.state = if L.front == 0 and L.rear == 0 and L.nose == 0 then "legs home" else "legs going home"
end
L.front, L.rear = math.clamp(L.front, -span, span), math.clamp(L.rear, -span, span)
local most = 2 * (span - math.max(math.abs(L.front), math.abs(L.rear)))
L.stuck = math.abs(L.nose) >= most
L.nose = math.clamp(L.nose, -most, most)
L.mean = math.min(0, UP - math.max(math.abs(L.front) - L.nose / 2, math.abs(L.rear) + L.nose / 2))
local a, b = L.mean - L.nose / 2, L.mean + L.nose / 2
for i, x in { a + L.front, a - L.front, b + L.rear, b - L.rear } do kit.legs[i]:set(math.clamp(x / (if x > 0 then UP else DOWN), -1, 1)) end
end

kit.showWait = 0
function kit.tell(id: string, text: string)
if loader ~= nil then pcall(rgc_diagnostics and rgc_diagnostics.note or loader.show, id, text, 0.5) end
end
function kit.levelText(on: boolean): string
local L = kit.lev
return string.format("%s, side %+.1f%%, climb %+.1f%%", if on then L.state else "auto level OFF (I)", 100 * math.tan(math.rad(L.roll or 0)), 100 * math.tan(math.rad(L.pitch or 0)))
end
function kit.driveText(): string
local share = machine.lever("range")
return string.format("range %d%s, %.1f m/min, %s", if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4,
if kit.cruise then ", CRUISE" else "", machine.forward_speed() * 60, ({ "all steer", "front steer", "rear steer", "CRAB" })[steerMode + 1])
end
function kit.pack(code: number)
kit.sw:set((if code >= 4096 then code - 8192 else code) / 8)
end

local TOGGLES = { "auto_level", "lights", "beacon", "work_lights", "vibrators", "mist", "estop", "stringline", "grooves", "widen" }

local function lever(name: string): boolean
local ok, v = pcall(machine.lever, name)
return ok and type(v) == "number" and v >= 0.5
end

local function engineLoad(): number
return math.clamp(math.max(machine.pump_load(), math.abs(kit.pedal:get() * machine.forward_speed()) / FULL_SPEED), 0, 1)
end

function start()
steerMode = math.round(kit.sw:get() * 8) % 4
for _, n in TOGGLES do was[n] = lever(n) end
end

function kit.guides(dt: number, transport: boolean)
if kit.side ~= 0 then
kit.armSide, kit.armLost = kit.side, 0
else
kit.armLost += dt
if kit.armLost > 4 or not kit.widen then kit.armSide = 0 end
end
local out = kit.widen and not transport
kit.guide = if not out then 0 elseif kit.armSide == 0 then 1 elseif kit.armSide > 0 then 2 else 3
end

function step(dt)
clock += 1
now += dt
local transport = machine.lever("transport_mode") >= 0.5
local sw = {}
for _, n in TOGGLES do sw[n] = lever(n) end
if was.lights == nil then for _, n in TOGGLES do was[n] = sw[n] end end
local vibrOn = not sw.vibrators
local estop = sw.estop
if sw.vibrators ~= was.vibrators then machine.toast(vibrOn and "Vibrators on" or "Vibrators off (J)") end
if sw.mist ~= was.mist then machine.toast(sw.mist and "Mist bar on" or "Mist bar off") end
if sw.grooves ~= was.grooves then
machine.toast(sw.grooves and string.format("Joint grooves on, every %.1f m", tuneOr("joint_spacing", 4.5)) or "Joint grooves off")
nextJointAt = 0
end
if estop ~= was.estop then
machine.toast(estop and "EMERGENCY STOP: paving off, mould held (P to release)" or "Emergency stop released")
end
if machine.occupied() then
if machine.pressed("steer_mode_next") then
steerMode = (steerMode + 1) % 4
machine.toast(MODE_NAMES[steerMode + 1])
end
if transport and machine.joint("mould_lift") < 0.54 then
mouldRam:ask(1, 1)
end
end
local paveOn = machine.lever("pave") >= 0.5 and not estop
if sw.auto_level ~= was.auto_level then machine.toast(sw.auto_level and "Auto level off: legs going home" or "Auto level on") end
if not sw.widen or kit.side == 0 then kit.lapLean = nil end
kit.level(dt, not sw.auto_level and not transport, math.deg(math.atan((if kit.widen then kit.lapLean or 0 elseif kit.engaged then kit.lean else 0) / 100)), false)
local lockLever = machine.lever("grade_lock") >= 0.5
local lift = machine.joint("mould_lift")
if estop then
mouldRam:ask(0, 1)
end

if sw.stringline ~= was.stringline then
if sw.stringline then
if lift < 0.25 then
local x, y, z = toWorld(0, panY(), LAY_Z)
local r = hull:right()
local rl = math.max(1e-6, math.sqrt(r.x * r.x + r.z * r.z))
strX, strY, strZ, strRX, strRZ = x, y, z, r.x / rl, r.z / rl
stringOn = true
lockOn, lockPending, lockY, handRest = true, false, y, nil
machine.toast(string.format("Stringline set: line and grade %.2f m held (T)", y))
else
machine.toast("Stringline: lower the mould to set it")
end
elseif stringOn then
stringOn = false
machine.toast("Stringline cleared")
end
end
if stringOn then
local x, _, z = toWorld(0, panY(), LAY_Z)
strOff = (x - strX) * strRX + (z - strZ) * strRZ
if math.abs(strOff) > tuneOr("string_tol", 0.04) * 2.5 then
warnEvery("string", 6, string.format("Stringline: steer %s, %.2f m off", strOff > 0 and "left" or "right",
math.abs(strOff)))
end
else
strOff = 0
end
if hasTerrain then calibrate() end

if lockLever and not lockOn and not lockPending then
lockPending = true
elseif not lockLever and not stringOn and (lockOn or lockPending) then
lockOn, lockPending = false, false
machine.toast("Grade lock off: the slab follows the pan")
end
if lockPending and lift < 0.25 then
local _, y, _ = toWorld(0, panY(), LAY_Z)
lockY = y
lockOn, lockPending = true, false
handRest = nil
local auto = tuneOr("auto_grade", 1) >= 0.5 and ", auto grade on" or ""
machine.toast(string.format("Grade lock on at %.2f m%s", lockY, auto))
log(string.format("grade lock at %.3f", lockY))
end
if sw.widen ~= was.widen then
machine.toast(sw.widen and "Widen on: one side of the pan over the old slab" or "Widen off")
end
kit.widen = sw.widen
local laying = kit.finish(dt, paveOn, transport, estop, lift)
local rise = kit.follow(dt, transport)
kit.travel(dt, paveOn, laying, estop)
kit.steer(lift, dt)
kit.pins(dt, paveOn)
kit.guides(dt, transport)
if machine.occupied() and not transport and machine.running() and not estop and (laying or (rise ~= nil and not kit.widen)) then
if rise ~= nil then autoGrade(lift, rise) elseif not kit.widen and not kit.engaged then autoGrade(lift) end
end

local hand = math.abs(machine.lever("kit_lift")) > 0.1
if laying and lift < 0.25 and rise == nil and not lockOn and not hand and not estop then
kit.owed = math.clamp(kit.owed + kit.lev.mean - kit.lastMean - (lift - kit.lastLift), -0.5, 0.5)
if math.abs(kit.owed) > 0.005 then mouldRam:ask(math.clamp(kit.owed / 0.06, -1, 1), 1) end
else
kit.owed = 0
end
kit.lastMean, kit.lastLift = kit.lev.mean, lift

local speed = machine.forward_speed()
local paving = laying and not transport and machine.running() and speed > 0.01 and lift < 0.25
if paving and paveOn and kit.widen and kit.side == 0 then
paving = false
if not kit.full then warnEvery("noslab", 6, "Widen: no old slab under either side, not pouring") end
end
if laying and not wasPaving then
kit.bare, kit.none = 0, false
machine.toast(string.format("Paving on: %.1f m x %.2f m", tune.slab_width, tune.slab_thickness))
log(string.format("paving on: width %.2f, thickness %.2f, lift %.2f", tune.slab_width, tune.slab_thickness, lift))
pour = { dist = 0, m3 = 0, time = 0, joints = 0, on = true }
wasSkipped = skipped
elseif not laying and wasPaving then
kit.none = false
log(string.format("paving off: %.1f m, %.1f m3", pour.dist, pour.m3))
if pour.on and pour.dist >= 1 then
local loads = pour.m3 / tuneOr("load_m3", 8)
local joints = pour.joints > 0 and string.format(", %d jt", pour.joints) or ""
machine.toast(string.format("Pour done: %.1f m, %.1f m3 (%.1f loads)%s, %s",
pour.dist, pour.m3, loads, joints, clockText(pour.time)))
end
pour.on = false
end
wasPaving = laying
if hasTerrain then
local past = kit.pastEnd(laying, paveOn)
if past then kit.bare = 0 end
kit.check(paving and not past, speed * dt)
kit.pourWatch(laying, paving or past and speed > 0.01 and lift < 0.25, speed * dt)
end

local grade, cross = slopes()
if paving then
local m3 = speed * dt * (if kit.widen then kit.new else tune.slab_width) * tune.slab_thickness
pour.dist += speed * dt
pour.time += dt
pour.m3 += m3
laidM3 += m3
paveDist += speed * dt
rate += (speed * 60 - rate) * math.min(1, dt * 0.5)
local spacing = tuneOr("joint_spacing", 4.5)
if sw.grooves and spacing >= 0.5 then
if nextJointAt <= 0 or nextJointAt > paveDist + spacing then nextJointAt = paveDist + spacing end
if paveDist >= nextJointAt then
pour.joints += 1
jointsCut += 1
nextJointAt += spacing
end
end
if paveDist >= nextMilestone then
machine.toast(string.format("%d m of slab down, %.1f m3 (%.1f loads)", nextMilestone, laidM3,
laidM3 / tuneOr("load_m3", 8)))
nextMilestone += MILESTONE_M
end
if math.abs(grade) > 8 then
warnEvery("steep", 12, string.format("Steep grade %+.1f%%: slab slumps past 8%%", grade))
end
if not vibrOn then
warnEvery("vibr", 20, "Vibrators off: the slab won't consolidate (J)")
end
if speed > tuneOr("max_pave_speed", 1.2) then
warnEvery("behind", 8, "Slow down: the slab can't keep up")
end
else
rate += (0 - rate) * math.min(1, dt * 1.5)
end

local behind = false

local running = machine.running()
local load = if running then engineLoad() else 0
local hot = 0.06
if running then
hot = 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 + ((vibrOn and paving) and 0.03 or 0)
end
local tauC, tauH = 240, 360
if running then tauC, tauH = 30, 70 end
coolant += (hot - coolant) * math.min(1, dt / tauC)
hydOil += (hot - 0.04 - hydOil) * math.min(1, dt / tauH)
if running and load > 0.95 then
lugFor += dt
else
lugFor = 0
end
if running then
if coolant > 0.92 then
warnEvery("overheat", 10, "Engine overheating: ease off and let it idle")
elseif coolant > 0.80 then
warnEvery("coolant", 20, "Coolant running hot: ease off the load")
end
if hydOil > 0.85 then
warnEvery("hydoil", 20, "Hydraulic oil hot: ease off")
end
if lugFor > 8 then
warnEvery("lug", 15, "Engine lugging: drop a range or slow down")
end
end
if estop then lastWarnAt = now end

kit.showWait -= dt
if kit.showWait <= 0 and machine.occupied() then
kit.showWait = 0.25
local _, y, _ = toWorld(0, panY(), LAY_Z)
local lift = machine.joint("mould_lift")
local state = if estop then "EMERGENCY STOP (P)" elseif transport then "TRANSPORT (V)" elseif not hasTerrain then "No paving: Extended Luau is off"
elseif kit.none and laying then "NO CONCRETE GOING DOWN" elseif kit.fin ~= nil then string.format("FINISHING: %.1f m to go", math.max(0, FINISH_M - kit.fin))
elseif laying and lift >= 0.25 then "Lower the pan to pave" elseif paving then "PAVING" elseif laying then "Paving on: drive forward" else "Paving off (N)"
if kit.widen then state ..= if kit.side ~= 0 then string.format(", widening, old slab %s, %.1f m new", kit.side > 0 and "left" or "right", kit.new) else ", widen: no old slab" end
local set = if kit.widen and kit.side ~= 0 then y + kit.err elseif kit.engaged then y + kit.hold:error() elseif lockOn then lockY else nil
local off = if set ~= nil then set - y else 0
kit.tell("concrete_paver", string.format("%s | %s | slab %.2f m wide, %.2f m thick%s | %.1f m, %.1f m3", state,
if set ~= nil then string.format("grade set %.2f m%s, pan %s", set, if stringOn then " (stringline)" else "", if math.abs(off) < 0.005 then "on it" else string.format("%.1f cm %s", math.abs(off) * 100, off > 0 and "low" or "high"))
else string.format("no grade set (G), pan at %.2f m", y),
tune.slab_width, tune.slab_thickness, if math.abs(tuneOr("crown", 0)) > 0.01 then string.format(", crown %.1f%%", tuneOr("crown", 0)) else "", pour.dist, pour.m3))
kit.tell("concrete_paver_2", string.format("%s | pan %.2f m over the tracks | %s | vibrators %s, mist %s, grooves %s", kit.levelText(not sw.auto_level),
PAN_Y + lift + 1.60 - kit.lev.mean, kit.driveText(), vibrOn and "on" or "OFF", sw.mist and "on" or "off", sw.grooves and "on" or "off"))
end
for _, n in TOGGLES do was[n] = sw[n] end

local tol = tuneOr("string_tol", 0.04)
kit.pack(steerMode + 4 * (if not stringOn then 0 elseif strOff > tol then 2 elseif strOff < -tol then 3 else 1) + (sw.lights and 16 or 0) + (sw.beacon and 32 or 0)
+ (sw.work_lights and 64 or 0) + (vibrOn and 128 or 0) + (estop and 256 or 0) + (lockOn and 512 or 0) + ((now - lastWarnAt < 3 or behind) and 1024 or 0) + 2048 * kit.guide)
local code = kit.mode + (sw.grooves and 3 or 0) + (sw.mist and 6 or 0)
kit.work:set(if kit.working > 0 then 1 + code + (if kit.working == 2 then 12 else 0) else -code)

logWait -= dt
if logWait <= 0 then
logWait = 5
if paving then
log(string.format("paving: speed %.2f m/s, %.1f m, %.1f m3, %d grooves", speed, paveDist, laidM3, jointsCut))
end
end
end

function rgc_shared()
local wait, mine, ask, quiet, last, tell = 0, false, 0, 0, 0, 0
local seen: any = {}
local function try(f, ...): (any, any)
local ok, a, b = pcall(f, ...)
if ok then return a, b end
return nil, nil
end
local function num(n: string): number
return tonumber((try(function() return (machine :: any)[n]() end))) or 0
end
local asks = 0
function rgc_held(dt, b, held, svc, fuel, read): (any, any)
local w: any, r: any = world, rgc_diagnostics
if loader == nil or w == nil or w.nearest == nil then return held, svc end
local taken = machine.occupied()
wait -= dt
if wait <= 0 then
wait = 0.25
local c = try(loader.controlled)
mine = false
if taken and type(c) == "string" then
local t, d = try(w.nearest, b:position(), c)
mine = t ~= nil and d ~= nil and d <= 10 and t.name == c
end
for _, part in { "rgc_fuel_truck", "asp_rgc_fuel" } do
local t, d = try(w.nearest, b:position(), part)
local name = if t ~= nil and d ~= nil and d <= 18 then t.name else nil
local said = if name ~= nil and store ~= nil then tostring((try(store.get, "rgc_fuel", "ask/" .. name))) else ""
local was = seen[part]
seen[part] = if name ~= nil then { name, said } else nil
if name ~= nil and was ~= nil and was[1] == name and was[2] ~= said then
local kind, who = string.match(said, "|([fs])|(.+)$")
if who ~= nil then
local t2, d2 = try(w.nearest, b:position(), who)
if t2 ~= nil and t2.name == who and d2 <= 10 then
if kind == "f" then ask, quiet = 300, 0 else asks = (tune.service_s or 8) + 5 end
end
end
end
end
end
quiet = if fuel > last + 0.0001 then 0 else quiet + dt
if ask > 0 then
ask -= dt
if quiet > 4 then ask = 0 end
end
if asks > 0 and quiet > 0.2 then asks -= dt end
if math.abs(machine.speed()) > 0.5 then ask, asks = 0, 0 end
last = fuel
if mine then
if not held and (try(loader.key_held, "rgc_diagnostics", "fuel key") == true or r ~= nil and r.held ~= nil and try(r.held) == true) then held = true end
if not svc and (try(loader.key_held, "rgc_diagnostics", "service key") == true or r ~= nil and r.held_service ~= nil and try(r.held_service) == true) then svc = true end
tell -= dt
if tell <= 0 and read ~= nil and r ~= nil and r.machine ~= nil then
tell = 0.1
local f = read()
pcall(r.machine, string.format("%s|%s|%d|%.1f|%.0f|%.2f|%.0f|%.1f|%d|%d|%.1f|%.1f|%.1f|%.0f|%.0f|%d|%.3f|%.0f|%.3f%s", f[1], f[2], f[3], fuel, tune.tank_l,
f[4], f[7], f[5], f[6] % 10, if f[6] >= 10 then 1 else 0, f[8], f[9], f[10], f[11], f[12], if machine.running() then 1 else 0, num("load"), num("rpm"), num("pump_load"), rgc_tail()))
end
end
return held or ask > 0, svc or asks > 0
end
local kt, kn, kf, ku, ki, kx, kz = 0.4, nil, nil, nil, nil, 0, 0
function rgc_back(dt, b, f, u, down): (any, any)
kt -= dt
if kt > 0 or world == nil or store == nil or store.get == nil then return nil, nil end
kt = if f == nil or kn == nil then 0.2 else 2
local at = b:position()
if kn == nil then
local t, d = try((world :: any).nearest, at)
if t == nil or d == nil or d > 10 or string.find(t.name, "walker", 1, true) then return nil, nil end
kn = t.name
end
if f == nil then
local r = string.split(tostring((try(store.get, "rgc_fuel", "back/" .. kn))), " ")
local x, y = tonumber(r[1]), tonumber(r[2])
if x == nil or y == nil then return nil, nil end
if r[6] then rgc_mem(tonumber(r[3]) or -1, math.sqrt((at.x - (tonumber(r[4]) or at.x)) ^ 2 + (at.z - (tonumber(r[5]) or at.z)) ^ 2), r[6] == "1") end
return x, y
end
local i = rgc_mem()
if u ~= 0 and (kf == nil or math.abs(f - kf) >= 0.1 or u ~= ku or i ~= ki or math.abs(at.x - kx) + math.abs(at.z - kz) > 5) then
kf, ku, ki, kx, kz = f, u, i, at.x, at.z
pcall(store.set, "rgc_fuel", "back/" .. kn, string.format("%.1f %.3f %d %.0f %.0f %d", f, u, i, kx, kz, if down then 1 else 0))
end
return nil, nil
end
function rgc_read()
local v = machine.value("upkeep"):get()
local size = math.abs(v)
local a = math.floor(size / 10 + 0.0005)
local at, rest = if v < 0 then a + 100 else a, size - a * 10 - 0.25
local h, w, k = (at % 50) / 49 * tune.service_h * 2, math.clamp(rest / 0.09, 0, 100), at // 50 + (if rest >= 9.1 then 10 else 0)
return { "Concrete Paver 2.7 m", "Pan and vibrators", if true then 1 else 0, h, w, k, tune.service_h, tune.idle_lph, tune.full_lph, tune.burn_x, tune.service_price, tune.parts_price }
end
end
rgc_shared()
function rgc_care_new()
local K = { grease_h = 25, air_h = 35, care_s = 10, patch_s = 120, tow = 250, tow_m = 60 }
local v = machine.value("care")
local g, a, p, t, s, hold, left, top, got = 0, 0, 0, 0, 0, 0, nil, nil, false
rgcHeat, rgcMore, rgcWear, rgcDrag, rgcStop = 0, 0, 1, 0, false
local function put(): number
local i = s + 4 * (t + 3 * (p + 4 * (math.floor(g * 0.09 + 0.5) + 10 * math.floor(a * 0.09 + 0.5))))
v:set((i + 1) * 0.2)
return i
end
local function take(i: number)
got = true
if i < 0 then return end
t, p, g, a = i // 4 % 3, i // 12 % 4, i // 48 % 10 / 0.09, i // 480 / 0.09
end
function rgc_fee(): number return t * K.tow end
function rgc_cared(parts)
g, a = 0, 0
if parts then p, t = 0, 0 end
end
function rgc_mem(i, far, down)
if i == nil then return put() end
take(i)
if (down or p > 0) and far > K.tow_m then
t = math.min(2, t + 1)
machine.toast(string.format("Towed: $%d on top of its next repair", K.tow))
end
put()
end
function rgc_tail(): string return string.format("|%.0f|%.0f|%d|%d|%.0f", g, a, p, rgc_fee(), left or 0) end
function rgc_care(dt, engine, broken, w, old, hot, heat, held, near, say): boolean
if not got then take(math.floor(v:get() * 5 + 0.5) - 1) end
if engine then
local h = dt / tune.hour_s * (0.25 + 0.75 * math.clamp(machine.load(), 0, 1)) * 100
local g0, a0 = g, a
g, a = math.min(100, g + h / K.grease_h), math.min(100, a + h / K.air_h)
if g0 < 60 and g >= 60 then say("Joints are running dry: stop and hold F6 to grease them, free", 1)
elseif g0 < 100 and g >= 100 then say("Joints are DRY: parts wear 3x faster. Stop and hold F6, free", 2) end
if a0 < 60 and a >= 60 then say("Air filter is clogging: stop and hold F6 to blow it out, free", 1)
elseif a0 < 100 and a >= 100 then say("Air filter CLOGGED: hot and thirsty. Stop and hold F6, free", 2) end
end
local v0 = math.abs(machine.speed())
local still, fixed = v0 < 0.5, false
if broken then
hold = 0
if left then
local b = left
left -= dt
if near then left = nil
elseif not still then left = nil say("Patch stopped: the machine moved. Press F6 to start again", 1)
elseif left <= 0 then
left, p, fixed = nil, math.min(3, p + 1), true
say("Patched up. It only limps: get it to a fuel or service truck", 1)
elseif b // 30 ~= left // 30 then say(string.format("Patching: %d s to go", b // 30 * 30), 0) end
elseif held and still and not near then
left = K.patch_s * (1 + 0.5 * p)
say(string.format("Patching it up: %d s. Stay in, leave it standing", left), 0)
end
else
left = nil
if not (held and still) or near then hold = 0
elseif hold >= 0 then
if g < 20 and a < 20 then hold = -1 say("Joints and air filter are fine", 0)
else
if hold == 0 then say(string.format("Greasing, and blowing out the filter: hold F6 (%d s)", K.care_s), 0) end
hold += dt
if hold >= K.care_s then hold = -1 rgc_cared(false) say("Greased, and the air filter is clean. No charge", 0) end
end
end
end
broken = broken and not fixed
local lame = p > 0 and not broken
rgcHeat, rgcMore, rgcWear = math.max(0, a - 60) * 0.35, math.max(0, a - 50) * 0.012, 1 + math.max(0, g - 60) * 0.05
if top == nil then
local ok, x = pcall(machine.top_speed)
top = math.max(1.2, (if ok then tonumber(x) else nil) or 3) * 0.5
end
rgcDrag = if lame then math.clamp(v0 - top, 0, 0.5) else 0
s = if broken then 3 elseif hot or engine and heat >= 105 then 1 elseif not engine then 0
elseif lame or w >= 99.9 then 3 elseif w >= 90 or old >= 0.4 then 2 else 0
put()
return fixed
end
end
rgc_care_new()

function rgcFuelSystem()
local UNIT = 1
local tankRaw = machine.value("fuel_l")
local tankValue = {}
function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
function tankValue.set(_self: any, litres: number) tankRaw:set(litres / UNIT) end
local function work(): number
local drive = math.abs(machine.value("pedal"):get() * machine.forward_speed()) / 1.25
return math.clamp(math.max(machine.pump_load(), drive) + (if machine.value("kit_work"):get() > 0.5 and math.abs(machine.forward_speed()) > 0.02 then 0.25 else 0), 0, 1)
end
local pedal = machine.value("pedal")
local LABEL, TANK_CONTROL = "Concrete Paver 2.7 m", "refuel"
local TRUCKS = true
local body = machine.body("hull")
local value, lock = tankValue, machine.value("fuel_lock")
local rams = {}
for _, n in { "mould_ram" } do table.insert(rams, machine.ram(n)) end
local locked = false
local l: number? = nil
local wait, near, filling_was, held_was = 0, false, false, false
local stalled, warned, can_s, can_done, log_wait = false, 100, 0, false, 0
local native = loader ~= nil and loader.fuel_stall ~= nil

local function log(text: string)
if loader ~= nil and loader.log ~= nil then pcall(loader.log, "fuel " .. LABEL .. ": " .. text) end
end

local start_before = start
function start(how)
if start_before ~= nil then start_before(how) end
if how ~= "load" and how ~= "taken" then
l = tune.tank_l
rgc_stood = if how == "stood" then 3 else nil
value:set(l :: number)
end
end

local function at_pumps(dt: number): boolean
if world == nil or world.nearest == nil then return true end
wait -= dt
if wait > 0 then return near end
wait = 0.5
local pos = body:position()
local function within(part: string, m: number): (boolean, boolean, string?)
local ok, t, d = pcall(world.nearest, pos, part)
if not ok or t == nil or type(d) ~= "number" then return false, false, nil end
return true, d <= m, if type(t) == "table" then t.name else nil
end
near = false
if TRUCKS then
local _, beside, name = within("rgc_fuel_truck", 12)
if beside then
local ok, has = pcall(function() return store.get("rgc_fuel", "truck/" .. tostring(name) .. "/l") end)
local has_l = if ok then tonumber(has) else nil
near = has_l == nil or has_l > 5
end
end
if not near then
local any, beside = within("asp_rgc_fuel", 16)
near = beside
end
return near
end

local function refuel_held(engine: boolean): boolean
if not machine.occupied() then return false end
if engine then return machine.lever(TANK_CONTROL) > 0.5 end
if not native or loader.fuel_key == nil or loader.player_pos == nil then return false end
local okp, me = pcall(loader.player_pos)
local p = body:position()
if not okp or me == nil or (me.x - p.x) ^ 2 + (me.y - p.y) ^ 2 + (me.z - p.z) ^ 2 > 144 then return false end
local ok, down = pcall(loader.fuel_key)
return ok and down == true
end

local PART = "Pan and vibrators"
local up = machine.value("upkeep")
local hours: number? = nil
local wear, extra, shold, swait, splace, hsaid, wsaid, sat, offered = 0, 0, 0, 0, "", 0, 0, false, ""
local function note(text: string, grade: number)
if not machine.occupied() then return end
if loader ~= nil and loader.rgc_note ~= nil then pcall(loader.rgc_note, text, grade, 7, "RGC SERVICE") else machine.toast(string.sub(text, 1, 60)) end
end
local pm, heat, hot, speed_was = 0, 60, false, 0
local POWER = true
local broken, drag, roll = false, 0, 0
local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
local PM_X = { [0] = 1, 1.6, 1, 2.5 }
local function health(dt: number, engine: boolean, h: number, w: number, due: number): number
local old = math.clamp((h - due) / due, 0, 1)
local want = if engine then 82 + rgcHeat + (14 + 24 * old) * work() else 20
heat += (want - heat) * math.min(1, dt / (if engine then 60 else 100))
if engine and not hot and heat >= 112 then
hot = true
note("COOLANT 112 C: engine protection. Service it, fluids are worn out", 2)
end
if hot then
local can = loader ~= nil and loader.fuel_stall ~= nil and tune.heat_stop >= 0.5
if can and heat >= 95 then pcall(loader.fuel_stall, true) end
if heat < 95 then
hot = false
if can then pcall(loader.fuel_stall, false) end
note("Engine cooled down. Start it and take it for service", 1)
end
end
local v = math.abs(machine.speed())
local lost = speed_was - v
speed_was = if lost > 3 then v else math.max(v, speed_was - 15 * dt)
if lost > 3 and lost < 40 then
w = math.min(100, w + lost * tune.crash_wear)
note(string.format("Hard hit: %.0f%% more wear", lost * tune.crash_wear), 1)
end
if broken then
w = 100
elseif engine and tune.breakdowns >= 0.5 then
roll += dt / tune.hour_s
if roll >= 0.25 then
roll = 0
local risk = tune.break_per_h * 0.25 * (old + math.clamp((w - 80) / 20, 0, 1))
local s = math.sin(h * 12.9898 + heat * 78.233 + body:position().x * 3.7 + w * 0.731) * 43758.5453
if s - math.floor(s) < risk then
broken, w = true, 100
note(if POWER and pm % 2 == 1 then "TURBO FAILED: it only crawls. Bring the service truck, or stop and F6 to patch it" else "HYDRAULIC HOSE BLOWN: bring the service truck, or stop and F6 to patch it", 2)
end
end
end
drag = math.max(rgcDrag, if broken and POWER and pm % 2 == 1 then math.clamp((v - 1.2) / 1.5, 0, 0.6) else 0)
return w
end
local function service_place(): string
if world == nil or world.nearest == nil then return "workshop" end
local pos = body:position()
local function by(part: string, m: number): (boolean, boolean)
local ok, t, d = pcall(world.nearest, pos, part)
local any = ok and t ~= nil and type(d) == "number"
return any, any and d <= m
end
local shop, at_shop = by("asp_rgc_workshop", tune.workshop_m)
if at_shop then return "workshop" end
if not shop then
local _, station = by("forward_station", 20)
if station then return "workshop" end
end
for _, t in { "rgc_fuel_truck", "service_truck" } do
local _, beside = by(t, 12)
if beside then return "truck" end
end
return ""
end
local function upkeep(dt: number, engine: boolean, held: boolean, still: boolean, filling: boolean)
local due = tune.service_h
local fresh = hours == nil
if fresh then
local v = up:get()
local size = math.abs(v)
local a = math.floor(size / 10 + 0.0005)
local index = if v < 0 then a + 100 else a
pm = math.floor(index / 50)
hours, wear = (index % 50) / 49 * due * 2, math.clamp((size - a * 10 - 0.25) / 0.09, 0, 100)
broken = size - a * 10 > 9.4
end
local h, w = hours :: number, wear
extra = tune.idle_lph * rgcMore
if engine then
local hrs = dt / tune.hour_s
h = math.min(h + hrs, due * 2)
w = math.min(w + 100 * hrs * (0.25 + 0.75 * math.clamp(work(), 0, 1)) / tune.wear_h * rgcWear, 100)
if h > due then extra += tune.idle_lph * tune.overdue_x * math.min(1, (h - due) / (due * 0.5) + 0.5) end
if w > 75 then extra += tune.idle_lph * tune.worn_x * (w - 75) / 25 end
end
w = health(dt, engine, h, w, due)
local hs = if h >= due then 2 elseif h >= due * 0.9 then 1 else 0
local ws = if w >= 99.9 then 2 elseif w >= 80 then 1 else 0
if fresh then hsaid, wsaid = hs, ws end
if hs > hsaid then
note(if hs == 2 then "Service OVERDUE: burning extra fuel. Go to a fuel or service truck" else string.format("Service due in %.0f h", due - h), hs)
end
if ws > wsaid then
note(if ws == 2 then PART .. " worn out: burning extra fuel. Go to a fuel or service truck" else string.format("%s %.0f%% worn", PART, w), ws)
end
hsaid, wsaid = hs, ws

swait -= dt
if swait <= 0 then
swait = 0.5
splace = service_place()
end
local want_h = splace ~= "" and h >= due * tune.service_min
local want_w = splace ~= "" and w >= tune.parts_min
local seated = machine.occupied()
if seated and not sat then
note(string.format("%s  |  %s %.0f%% worn", if h >= due then "Service OVERDUE" else string.format("Service in %.0f h", due - h), PART, w), math.max(hs, ws))
end
sat = seated
local offer = if want_h and want_w then "both" elseif want_h then "service" elseif want_w then "parts" else ""
if offer ~= offered and offer ~= "" and still and seated then
local cost = (if want_w then rgc_fee() else 0) + (if want_h then math.floor(tune.service_price * PM_X[pm] + 0.5) else 0) + (if want_w then math.floor(tune.parts_price * w / 100 + 0.5) else 0)
note(string.format("%shold F6: %s, $%d", "Stop and ", if broken then "repair it" elseif offer == "both" then PM[pm] .. " service and new " .. string.lower(PART) elseif offer == "parts" then "new " .. string.lower(PART) else PM[pm] .. " service", cost), 1)
offered = offer
elseif offer == "" then
offered = ""
end
if rgc_care(dt, engine, broken, w, math.clamp((h - due) / due, 0, 1), hot, heat, held and not filling, offer ~= "", note) then broken, w, wsaid = false, 95, 1 end
if offer ~= "" and still and held and not filling then
if shold == 0 then note(string.format("Servicing... keep holding F6 (%.0f s)", tune.service_s), 0) end
shold += dt
if shold >= tune.service_s then
shold = 0
log(string.format("serviced at %.1f h, %s %.0f%% worn (%s)", h, PART, w, offer))
if want_h then h, hsaid, pm = 0, 0, (pm + 1) % 4 end
if want_w then w, wsaid, broken = 0, 0, false end
rgc_cared(want_w)
note(if want_w then "Done: new " .. string.lower(PART) .. " fitted" else "Service done", 0)
end
else
shold = 0
end
hours, wear = h, w
local index = math.floor(h / (due * 2) * 49 + 0.5) + pm * 50
local rest = if broken then 9.65 else 0.25 + w * 0.09
up:set(if index < 100 then index * 10 + rest else -((index - 100) * 10 + rest))
end
local before = step
function step(dt)
before(dt)
local back = rgc_stood ~= nil
if back then
rgc_stood -= dt
local f, u = rgc_back(dt, body)
if f ~= nil then
l, hours, rgc_stood = math.clamp(f, tune.tank_l * 0.05, tune.tank_l), nil, nil
up:set(u)
elseif rgc_stood <= 0 then
l, rgc_stood = tune.tank_l * 0.1, nil
end
elseif l ~= nil then
rgc_back(dt, body, l, up:get(), broken)
end
if l == nil then
local kept = value:get()
l = if kept < 0.25 then tune.tank_l elseif kept <= 0.51 then 0 else kept
end
local fuel, tank = l :: number, tune.tank_l
local engine = machine.running()
if engine and fuel > 0 then
fuel = math.max(0, fuel - (tune.idle_lph + (tune.full_lph - tune.idle_lph) * work() + extra) * tune.burn_x * dt / 3600)
end

local held, svc_held = rgc_held(dt, body, refuel_held(engine), machine.occupied() and machine.lever("rgc_service") > 0.5, fuel, rgc_read)
local pumps = at_pumps(dt)
local still = math.abs(machine.speed()) < 0.5
if held and not held_was and machine.occupied() then
if fuel >= tank - 1 then machine.toast("Tank full")
elseif not still then machine.toast("Stop to refuel")
elseif not pumps and not stalled then machine.toast("Drive to the RGC fuel tanks or pumps to refuel") end
end
held_was = held
local filling = held and pumps and still and fuel < (if filling_was then tank else tank - 1)
if filling then
fuel = math.min(tank, fuel + tune.refuel_lps * dt)
if fuel >= tank then machine.toast("Tank full") end
end
if filling_was and not filling or filling and fuel >= tank then log(string.format("refuelled to %.1f L", fuel)) end
filling_was = filling and fuel < tank

if stalled and held and not pumps and not can_done then
can_s += dt
if can_s >= 5 then
fuel = math.min(tank, fuel + tune.can_l)
can_done = true
machine.toast(string.format("Jerry can: +%d L. Let go to start", tune.can_l))
end
elseif not held then
can_s, can_done = 0, false
end

if fuel <= 0 then
if native then
local ok, done = pcall(loader.fuel_stall, true)
if ok and done == true and not stalled then
stalled = true
log("empty: engine stalled")
end
end
for _, r in rams do pcall(r.ask, r, 0, 1) end
locked = true
else
if stalled then
if engine then stalled = false elseif not held then pcall(loader.fuel_stall, false) end
end
if not held or engine and not filling then locked = false end
end

lock:set(math.max(if locked then 1 else drag, machine.lever("brake")))
if locked then
pedal:set(0)
end
local p = 100 * fuel / tank
if fuel <= 0 and warned > 0 then
warned = 0
machine.toast(if native then "Out of fuel: stalled. Hold F5 for the jerry can" else "Out of fuel: fill it at the RGC fuel tanks")
elseif p > 0 and p <= 10 and warned > 10 then
warned = 10
machine.toast("Fuel 10%: refuel soon")
elseif p > 10 and p <= 25 and warned > 25 then
warned = 25
machine.toast("Fuel 25%")
elseif p > 25 then
warned = 100
end
log_wait -= dt
if log_wait <= 0 then
log_wait = 30
log(string.format("%.1f of %d L, engine %s", fuel, tank, if engine then "on" else "off"))
end
if not back then upkeep(dt, engine, svc_held, still, filling) end
rgcStop = fuel <= 0 or broken and not (POWER and pm % 2 == 1)
if broken and not (POWER and pm % 2 == 1) then for _, r in rams do pcall(r.ask, r, 0, 1) end end
l = fuel
value:set(math.max(fuel, 0.5))
end
end
rgcFuelSystem()
