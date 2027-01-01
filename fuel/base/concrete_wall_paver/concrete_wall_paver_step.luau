-- Concrete Wall Paver: the seat's side (step script, on the game of whoever drives). Made by tools/paver_wall.py.
-- It moves the mould (which side, how wide, how high), drives the machine and says when to pour; the host's game pours, in the
-- render script, from the values set here.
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
-- these live here while somebody drives, and go out packed at the end of every step (wall.store)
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

-- the drive and the steering are the slab pavers' own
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


-- The four legs. Auto level holds the machine level across (or at the held grade's slope) and smooths the ground out along it; off,
-- in transport or over 2 m/s they go home. (This one stands level along too, as far as the legs reach.)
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

-- A line in the driver's window, four times a second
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
-- The switches and lamps for every game's drawing, one number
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

-- Where the wall goes now: from the ground between the tracks out to its side. Plumb, straight out and back level, so the machine's
-- lean does not swing the line; else square to the machine.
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

-- The ground the machine runs on, between its tracks beside the mould, followed over half a metre: the wall's height is from there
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

-- The mould: the height and the width by hand, the side, and its way out, across and in. It goes across behind the machine with its
-- panels down, never through the frame.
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

-- Is the wall coming up? A spot on its line is kept and looked at once it is 3 m behind, where the host's game has had its time.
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

-- Cruise: full ahead in the range picked (X), let go by the brake, reverse or whatever stops the pour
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

    -- the gauges' heat, the switches and the lamps, for the render script's dials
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
