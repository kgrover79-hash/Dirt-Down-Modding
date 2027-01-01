local X0, LAY_Z, GROUND = 1.70, -3.80, -1.60        -- the wall's near face, the line it is poured at, the tracks' ground
local PARK_UP = 0.35
local hull = machine.body("hull")
local steerMode = 0
local MODE_NAMES = { "Steering: all pods", "Steering: front pods", "Steering: rear pods", "Steering: crab" }
local hasTerrain = terrain ~= nil and terrain.fill ~= nil and terrain.dig ~= nil and terrain.height ~= nil
local now, lastToast, lastWarnAt, logWait = 0, {}, -100, 0
local stringOn, strX, strZ, strRX, strRZ, strOff = false, 0, 0, 1, 0, 0
local was = {}
local coolant, hydOil, lugFor = 0.08, 0.06, 0
local pour = { dist = 0, m3 = 0, time = 0, on = false }
local wall = { x = machine.value("wall_x"), top = machine.value("wall_top"),
work = machine.value("kit_work"), lift = machine.value("wall_h"), on = false, plumb = true,
ground = nil :: number?, base = 0, hold = nil :: number?, said = 0, held = false, ready = false, spot = nil :: any, side = nil :: any, set = nil :: any, bare = 0, none = false }
for _, n in { "up", "h", "w", "side", "set" } do
wall[n] = { v = 0, get = function(b: any): number return b.v end, set = function(b: any, v: number) b.v = v end }
end
local kit = { sw = machine.value("sw"), cruise = false }

local function log(...)
if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then pcall(loader.log, "concrete_wall_paver:", ...) end
end
local function warnEvery(key: string, every: number, text: string)
local t = lastToast[key]
if t == nil or now - t >= every then
lastToast[key], lastWarnAt = now, now
machine.toast(text)
log(text)
end
end
local function toWorld(lx: number, ly: number, lz: number)
local p, u, f, r = hull:position(), hull:up(), hull:forward(), hull:right()
return p.x - r.x * lx + u.x * ly + f.x * lz, p.y - r.y * lx + u.y * ly + f.y * lz, p.z - r.z * lx + u.z * ly + f.z * lz
end
local function materialAt(x: number, y: number, z: number)
if terrain.material == nil then return nil end
local ok, name = pcall(terrain.material, x, y, z)
return if ok then name else nil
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
local s = -machine.lever("steer")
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


kit.legs = { machine.value("leg_fl"), machine.value("leg_fr"), machine.value("leg_rl"), machine.value("leg_rr") }
kit.lev = { front = 0, rear = 0, nose = 0, mean = 0, state = "legs home", roll = nil :: number?, pitch = nil :: number?, slope = nil :: number?, known = false, full = false }
function kit.level(dt: number, on: boolean, lean: number, world: boolean)
local L, UP, DOWN, ZC = kit.lev, 0.15, 0.45, 1.7
if not L.known then                       -- loaded or taken over: as the legs stand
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

local TOGGLES = { "auto_level", "plumb", "lights", "beacon", "work_lights", "vibrators", "estop", "stringline" }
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
local packed = math.abs(wall.work:get())
if packed < 0.5 then                -- a new machine
wall.w:set(math.round(tune.start_width * 4) / 4)
wall.set:set(tune.start_height)
wall.side:set(1)
wall.up:set(PARK_UP)
else
local code = math.floor((packed - 1) / 10 + 1e-4)
wall.w:set((code % 4 + 1) / 4)
wall.side:set(if math.floor(code / 4) % 2 == 1 then -1 else 1)
wall.set:set(math.clamp(math.round((packed - 1 - 10 * code) / 3 * 100) / 100, 0, 3))
wall.h:set(math.max(0, wall.lift:get()))
wall.up:set(math.max(0, -wall.lift:get()))
end
wall.hold = if lever("grade_lock") and wall.top:get() ~= 0 then wall.top:get() else nil
end

function wall.say()
machine.toast(string.format("Wall %.2f m high, %.2f m wide, on the %s", wall.set:get(), wall.w:get(), if wall.side:get() > 0 then "left" else "right"))
end

function wall.store(pouring: boolean)
local code = math.round(wall.w:get() * 4) - 1 + (if wall.side:get() < 0 then 4 else 0) + (if wall.plumb then 0 else 8)
wall.work:set((1 + 10 * code + 3 * wall.set:get()) * (if pouring then 1 else -1))
wall.lift:set(if wall.up:get() > 0 then -wall.up:get() else wall.h:get())
end

function wall.line(): (number, number)
local y, x = GROUND + kit.lev.mean, wall.x:get()
if not wall.plumb then
local wx, _, wz = toWorld(x, y, LAY_Z)
return wx, wz
end
local p, u, f, r = hull:position(), hull:up(), hull:forward(), hull:right()
local fl, rl = math.max(0.01, math.sqrt(f.x * f.x + f.z * f.z)), math.max(0.01, math.sqrt(r.x * r.x + r.z * r.z))
return p.x + u.x * y - r.x / rl * x + f.x / fl * LAY_Z, p.z + u.z * y - r.z / rl * x + f.z / fl * LAY_Z
end

function wall.follow(dt: number)
local sum, n = 0, 0
for k = -1, 1 do
local x, _, z = toWorld(k * 0.4, GROUND, LAY_Z + 1)
local h = if hasTerrain then terrain.height(x, z) else nil
if h ~= nil then sum += h n += 1 end
end
if n == 0 then return end
local h = sum / n
local g = wall.ground or h
wall.ground = if math.abs(h - g) > 1 then h else g + (h - g) * math.min(1, math.abs(machine.speed()) * dt / 0.5 + 0.01)
end

function wall.move(dt: number, seated: boolean, transport: boolean)
local side, set, w = wall.side:get(), wall.set:get(), wall.w:get()
local pouring = wall.on
if seated then
local hand = machine.lever("height")
if math.abs(hand) > 0.1 then
local new = math.clamp(set + hand * tune.height_rate * dt, 0, 3)
if wall.hold ~= nil then wall.hold += new - set end
set = new
wall.said = 0.4
end
local wide = machine.lever("width")
if math.abs(wide) > 0.5 and not wall.held then
w = math.clamp(w + (if wide > 0 then 0.25 else -0.25), 0.25, 1)
wall.w:set(w)
wall.said = 0.05
end
wall.held = math.abs(wide) > 0.5
if machine.pressed("side") then
if pouring then machine.toast("Stop the pour (N) before changing sides")
else
side = -side
wall.side:set(side)
wall.said = 0.05
end
end
if wall.said > 0 then
wall.said -= dt
if wall.said <= 0 then wall.set:set(math.round(set * 100) / 100) wall.say() else wall.set:set(set) end
end
end
local x, up, h = wall.x:get(), wall.up:get(), wall.h:get()
local goal = if transport then 0 else side * (X0 + w / 2)
local across = math.abs(goal - x) > 0.3 or transport
local ground = wall.ground or 0
local tall = if across or up > 0 then 0 elseif wall.hold ~= nil then math.clamp(wall.hold - ground, 0, 3) else set
h += math.clamp(tall - h, -1.2 * dt, 1.2 * dt)
local lift = if across then PARK_UP else 0          -- a change of width only slides the faces
if not across or h <= 0 then
up += math.clamp(lift - up, -0.4 * dt, 0.4 * dt)
if up >= PARK_UP - 0.01 or not across then x += math.clamp(goal - x, -0.8 * dt, 0.8 * dt) end
end
wall.x:set(x) wall.up:set(up) wall.h:set(h)
wall.ready = not transport and math.abs(goal - x) < 0.15 and up < 0.02
wall.top:set(wall.hold or ground + set)
end

function wall.check()
local spot = wall.spot
if spot == nil then
local x, z = wall.line()
wall.spot = { x = x, z = z, top = wall.top:get(), at = pour.dist }
return
end
if pour.dist - spot.at < 3 or spot.at < 1 then
if spot.at < 1 then wall.spot = nil end
return
end
wall.spot = nil
local h = terrain.height(spot.x, spot.z)
if h == nil then return end
if spot.top - h > 0.3 or materialAt(spot.x, h - 0.05, spot.z) ~= "concrete" then wall.bare += 1 else wall.bare, wall.none = 0, false end
if wall.bare >= 2 then
local guest = loader ~= nil and loader.is_host ~= nil and not loader.is_host()
if not wall.none then log(string.format("the wall is not coming up: top %.2f, ground %.2f there", spot.top, h)) end
wall.none = true
warnEvery("bare", 10, if guest then "Host's game stopped pouring: stop and order a new paver" else "The wall isn't coming up: stop and drive that part again")
end
end

function kit.travel(dt: number, laying: boolean, estop: boolean)
local throttle, share = machine.lever("throttle"), machine.lever("range")
local range = if share < 0.05 then 1 elseif share < 0.13 then 2 elseif share < 0.5 then 3 else 4
local stop: string? = nil
if estop then stop = "emergency stop"
elseif not machine.running() then stop = "engine stopped"
elseif not machine.occupied() then stop = "seat empty"
elseif machine.lever("brake") > 0.1 then stop = "brake"
elseif throttle < -0.1 then stop = "reverse"
elseif laying and range == 4 then stop = "range 4 is too fast to pour"
elseif laying and wall.none then stop = "the wall isn't coming up" end
local pressed = machine.occupied() and machine.pressed("cruise")
if kit.cruise and (pressed or stop ~= nil) then
kit.cruise = false
if machine.occupied() then machine.toast(if stop ~= nil then "Cruise off: " .. stop else "Cruise off") end
elseif pressed then
if stop ~= nil then machine.toast("No cruise: " .. stop) else
kit.cruise = true
machine.toast(string.format("Cruise on, range %d (X, brake or reverse to stop)", range))
end
end
local ask = if kit.cruise then 1 elseif math.abs(throttle) < 0.03 then 0 else math.clamp(throttle, -1, 1)
kit.go(ask * share * TOP_SPEED, range, laying, dt)
end

function step(dt)
now += dt
local seated, running = machine.occupied(), machine.running()
local transport = machine.lever("transport_mode") >= 0.5
local sw = {}
for _, n in TOGGLES do sw[n] = lever(n) end
local vibrOn, estop = not sw.vibrators, sw.estop
if sw.vibrators ~= was.vibrators then machine.toast(vibrOn and "Vibrators on" or "Vibrators off (J)") end
if sw.estop ~= was.estop then machine.toast(estop and "EMERGENCY STOP: pouring off (P to release)" or "Emergency stop released") end
if seated and machine.pressed("steer_mode_next") then
steerMode = (steerMode + 1) % 4
machine.toast(MODE_NAMES[steerMode + 1])
end
if sw.auto_level ~= was.auto_level then machine.toast(sw.auto_level and "Auto level off: legs going home" or "Auto level on") end
if sw.plumb ~= was.plumb then machine.toast(sw.plumb and "Plumb off: the wall's mould leans with the machine" or "Plumb on: the wall's mould stays upright") end
wall.plumb = not sw.plumb
kit.level(dt, not sw.auto_level and not transport, 0, true)

wall.follow(dt)
local want = machine.lever("grade_lock") >= 0.5
if want ~= (wall.hold ~= nil) and seated and wall.ground ~= nil then
wall.hold = if want then wall.ground + wall.set:get() else nil
machine.toast(if want then "Top held level here (G to follow the ground)" else "Top follows the ground again")
end
wall.move(dt, seated and running and not estop, transport)
local paveOn = machine.lever("pave") >= 0.5 and not estop and not transport
if paveOn and wall.hold ~= nil and wall.ground ~= nil and (wall.hold - wall.ground > 3.02 or wall.hold - wall.ground < 0.05) then
warnEvery("reach", 8, if wall.hold > wall.ground + 1 then "Level top is over 3 m up here: G to let it follow" else "Ground is up at the level top here")
end
kit.travel(dt, paveOn, estop)
kit.steer(if paveOn then 0 else 1, dt)

if sw.stringline ~= was.stringline then
stringOn = sw.stringline
if stringOn then
local x, z = wall.line()
local r = hull:right()
local rl = math.max(1e-6, math.sqrt(r.x * r.x + r.z * r.z))
strX, strZ, strRX, strRZ = x, z, r.x / rl, r.z / rl
end
machine.toast(if stringOn then "Stringline set: the wall's line is held (T)" else "Stringline cleared")
end
strOff = 0
if stringOn then
local x, z = wall.line()
strOff = (x - strX) * strRX + (z - strZ) * strRZ
if math.abs(strOff) > tune.string_tol * 2.5 then
warnEvery("string", 6, string.format("Stringline: steer %s, %.2f m off", strOff > 0 and "left" or "right", math.abs(strOff)))
end
end

local speed = machine.forward_speed()
local laying = paveOn and running and wall.ready
local pouring = laying and speed > 0.01
wall.on = laying
if paveOn ~= pour.on then
pour.on = paveOn
if paveOn then
pour.dist, pour.m3, pour.time, wall.bare, wall.none, wall.spot = 0, 0, 0, 0, false, nil
machine.toast(if hasTerrain then string.format("Pouring: %.2f m high, %.2f m wide, %s side", wall.set:get(), wall.w:get(), if wall.side:get() > 0 then "left" else "right")
else "No pouring: Extended Luau is off")
elseif pour.dist >= 1 then
machine.toast(string.format("Wall done: %.1f m, %.1f m3 (%.1f loads), %d:%02d", pour.dist, pour.m3, pour.m3 / tune.load_m3, pour.time // 60, pour.time // 1 % 60))
end
end
if pouring then
pour.dist += speed * dt
pour.time += dt
pour.m3 += speed * dt * wall.w:get() * (if wall.hold ~= nil and wall.ground ~= nil then math.clamp(wall.hold - wall.ground, 0, 3) else wall.set:get())
if hasTerrain then wall.check() end
if speed > tune.max_pave_speed then warnEvery("fast", 8, "Slow down: the wall can't keep up") end
if not vibrOn then warnEvery("vibr", 20, "Vibrators off: the wall won't consolidate (J)") end
end

local load = if running then engineLoad() else 0
local hot = if running then 0.48 + 0.25 * load + 0.35 * math.max(0, load - 0.8) / 0.2 else 0.06
coolant += (hot - coolant) * math.min(1, dt / (if running then 30 else 240))
hydOil += (hot - 0.04 - hydOil) * math.min(1, dt / (if running then 70 else 360))
lugFor = if running and load > 0.95 then lugFor + dt else 0
if running and coolant > 0.92 then warnEvery("overheat", 10, "Engine overheating: ease off and let it idle") end
if lugFor > 8 then warnEvery("lug", 15, "Engine lugging: drop a range or slow down") end
local tol = tune.string_tol
kit.pack(steerMode + 4 * (if not stringOn then 0 elseif strOff > tol then 2 elseif strOff < -tol then 3 else 1) + (sw.lights and 16 or 0) + (sw.beacon and 32 or 0)
+ (sw.work_lights and 64 or 0) + (vibrOn and 128 or 0) + (estop and 256 or 0) + (wall.hold ~= nil and 512 or 0) + ((now - lastWarnAt < 3 or estop) and 1024 or 0) + (transport and 2048 or 0))
wall.store(laying)
kit.showWait -= dt
if kit.showWait <= 0 and seated then
kit.showWait = 0.25
local g = wall.ground or 0
local tall = if wall.hold ~= nil then math.clamp(wall.hold - g, 0, 3) else wall.set:get()
kit.tell("concrete_paver", string.format("%s | %s | wall %.2f m high, %.2f m wide, on the %s | %.1f m, %.1f m3",
if estop then "EMERGENCY STOP (P)" elseif transport then "TRANSPORT (V)" elseif not hasTerrain then "No pouring: Extended Luau is off" elseif wall.none and laying then "THE WALL ISN'T COMING UP"
elseif pouring then "POURING" elseif paveOn and not wall.ready then "Mould moving into place" elseif paveOn then "Pouring on: drive forward" else "Pouring off (N)",
if wall.hold ~= nil then string.format("top set at %.2f m, %.2f m over the ground here", wall.hold, wall.hold - g) else string.format("top follows the ground (G holds it level), now %.2f m", g + tall),
tall, wall.w:get(), if wall.side:get() > 0 then "left" else "right", pour.dist, pour.m3))
kit.tell("concrete_paver_2", string.format("%s | plumb wall %s | %s | vibrators %s%s", kit.levelText(not sw.auto_level), wall.plumb and "on" or "OFF (Y)", kit.driveText(), vibrOn and "on" or "OFF",
if stringOn then string.format(" | stringline %.0f cm %s", math.abs(strOff) * 100, strOff > 0 and "right" or "left") else ""))
end
for _, n in TOGGLES do was[n] = sw[n] end
logWait -= dt
if logWait <= 0 then
logWait = 5
if pouring then log(string.format("pouring: speed %.2f m/s, %.1f m, %.1f m3, %.2f high, %.2f wide, side %d, top %.2f, ground %.2f",
speed, pour.dist, pour.m3, wall.set:get(), wall.w:get(), wall.side:get(), wall.top:get(), wall.ground or 0)) end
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
return { "Concrete Wall Paver", "Mould and vibrators", if true then 1 else 0, h, w, k, tune.service_h, tune.idle_lph, tune.full_lph, tune.burn_x, tune.service_price, tune.parts_price }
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

function rgcFuelSystem()   -- its own function: Luau allows 200 locals in one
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
local LABEL, TANK_CONTROL = "Concrete Wall Paver", "refuel"
local TRUCKS = true
local body = machine.body("hull")
local value, lock = tankValue, machine.value("fuel_lock")
local rams = {}
for _, n in {  } do table.insert(rams, machine.ram(n)) end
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

local PART = "Mould and vibrators"
local up = machine.value("upkeep")
local hours: number? = nil
local wear, extra, shold, swait, splace, hsaid, wsaid, sat, offered = 0, 0, 0, 0, "", 0, 0, false, ""
local function note(text: string, grade: number)
if not machine.occupied() then return end
if loader ~= nil and loader.rgc_note ~= nil then pcall(loader.rgc_note, text, grade, 7, "RGC SERVICE") else machine.toast(string.sub(text, 1, 60)) end
end
local pm, heat, hot, speed_was = 0, 60, false, 0
local POWER = true      -- a failed turbo drags the drive's brake; false: only hoses blow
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
l, hours, rgc_stood = math.clamp(f, tune.tank_l * 0.05, tune.tank_l), nil, nil       -- enough to reach the pumps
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
filling_was = filling and fuel < tank      -- full: said once, and no topping up of a burnt drop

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
if locked then              -- no drive on an empty tank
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
