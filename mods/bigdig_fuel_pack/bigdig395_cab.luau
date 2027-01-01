-- Big Dig cab script: live screen (needles, F/N/R + gear number, warning tiles, attitude icon, fuel/temp/hyd),
-- the operator's levers and pedals, the horn button and the wipers. Runs only while the eye is in this machine's cab.
-- Every lookup is guarded, so a value the game does not give just rests its gauge or lever.
local function part(n) local ok, p = pcall(machine.part, n) if ok then return p end return nil end
local function num(f, ...) local ok, v = pcall(f, ...) if ok and type(v) == "number" then return v end return 0 end
local function turn(p, a, b) if p then if b then pcall(function() p:turn(a, b) end) else pcall(function() p:turn(a) end) end end end
local function ease(a, b, k) return a + (b - a) * k end
local scr = {}
for _, n in { "rpm", "spd", "fuel", "temp", "hyd", "gear", "gnum", "t1", "t2", "att" } do scr[n] = part("cab_scr_" .. n) end
local shown = { rpm = 0, spd = 0, fuel = 0, temp = 0, hyd = 0, gear = 0, gnum = 0, t1 = 0, t2 = 0, att = 0 }
local fuel, temp, hydv = 0.86, 0.25, 0.0

local function hands() local ok, h = pcall(machine.hands) if ok then return h end return nil end
local function hand(name)
	local h = hands()
	if h then local ok, v = pcall(function() return h:lever(name) end) if ok and type(v) == "number" then return v end end
	return num(machine.lever, name)
end
local function direction(throttle, speed)
	if throttle > 0.05 then return 1 elseif throttle < -0.05 then return -1 end
	if speed > 0.2 then return 1 elseif speed < -0.2 then return -1 end
	return 0
end
local function gearIndex(positions, value)
	local best, bi = 1e9, 1
	for i, p in positions do local d = math.abs(p - value) if d < best then best, bi = d, i end end
	return bi
end

-- v: rpm, spd (0..1), dir (-1/0/1), gear (1..), t1, t2 (bool), att (deg), work (0..1 hydraulic demand), load (0..1)
local function display(dt, fresh, v)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.15)
	local kd = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local running = v.rpm > 0.15
	-- simulated fuel burn, coolant warm-up and hydraulic pressure (the game has no such values)
	if running then fuel = math.max(0.08, fuel - dt * (0.00004 + 0.00012 * v.rpm)) end
	local hot = if running then 0.48 + 0.2 * v.load + 0.08 * v.rpm else 0.1
	temp += (hot - temp) * (1 - math.exp(-dt / 90))
	local want = if running then 0.18 + 0.75 * v.work else 0
	hydv += (want - hydv) * (1 - math.exp(-dt / 0.25))
	shown.rpm = ease(shown.rpm, math.clamp(v.rpm, 0, 1), k)
	shown.spd = ease(shown.spd, math.clamp(v.spd, 0, 1), k)
	shown.fuel = ease(shown.fuel, fuel, k)
	shown.temp = ease(shown.temp, math.clamp(temp, 0, 1), k)
	shown.hyd = ease(shown.hyd, math.clamp(hydv, 0, 1), k)
	shown.gear = ease(shown.gear, v.dir * 120, kd)
	shown.gnum = ease(shown.gnum, (v.gear - 1) * 60, kd)
	shown.t1 = ease(shown.t1, if v.t1 then 180 else 0, kd)
	shown.t2 = ease(shown.t2, if v.t2 then 180 else 0, kd)
	shown.att = ease(shown.att, v.att, k)
	turn(scr.rpm, shown.rpm * 270)
	turn(scr.spd, shown.spd * 270)
	turn(scr.fuel, shown.fuel * 180)
	turn(scr.temp, shown.temp * 180)
	turn(scr.hyd, shown.hyd * 180)
	turn(scr.gear, shown.gear)
	turn(scr.gnum, shown.gnum)
	turn(scr.t1, shown.t1)
	turn(scr.t2, shown.t2)
	turn(scr.att, shown.att)
end

-- wipers: a toggle named "wipers"; a stroke always finishes and parks
local wipers = { part("bd_wiper_f"), part("bd_wiper_r") }
local SWEEP = { 100, 0 }
local phase, running_w = 0, false
local hornb = part("cab_horn_btn")
local function wipe(dt)
	turn(hornb, if hand("horn") > 0.5 then -14 else 0)
	local on = hand("wipers") > 0.5
	if on or phase > 0 then
		phase += dt * (2 * math.pi / 1.5)
		if phase >= 2 * math.pi then phase = if on then phase - 2 * math.pi else 0 end
	end
	local s = (1 - math.cos(phase)) / 2
	for i, w in wipers do turn(w, s * SWEEP[i]) end
end

local levers = {}
local function lever(name, value, deg, k) levers[name] = ease(levers[name] or 0, value, k) return levers[name] * deg end

local SL, SR = part("cab_stick_l"), part("cab_stick_r")
local TL, TR = part("cab_travel_l"), part("cab_travel_r")
local TOP = math.max(0.5, num(machine.top_speed))
local SLEW = { "slew_joint" }
local RANGE = { 0.18375, 0.275625, 1 }   -- travel_range.py: three ranges
local function tracks()
	local ok, l, r = pcall(machine.track_speed)
	if ok and type(l) == "number" then return l, r end
	local s = num(machine.forward_speed) return s, s
end
function cab(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local l, r = tracks()
	local swing = 0
	for _, j in SLEW do swing += num(machine.joint, j) end
	local tl, tr, slew, lift, reach, tilt = hand("track_l"), hand("track_r"), hand("slew"), hand("lift"), hand("reach"), hand("tilt")
	display(dt, fresh, {
		rpm = num(machine.rpm) / 2300, spd = math.max(math.abs(l), math.abs(r)) / TOP,
		dir = direction(0.5 * (tl + tr), 0.5 * (l + r)), gear = gearIndex(RANGE, hand("range")),
		t1 = math.abs(l) + math.abs(r) > 0.1, t2 = math.abs(slew) > 0.05, att = swing,
		work = math.max(math.abs(slew), math.abs(lift), math.abs(reach), math.abs(tilt)), load = math.max(math.abs(tl), math.abs(tr)),
	})
	-- ISO pattern: left stick = stick in/out (fore-aft) and swing (sideways); right stick = boom and bucket
	turn(SL, lever("l_fa", -reach, 18, k), lever("l_lr", -slew, 18, k))
	turn(SR, lever("r_fa", -lift, 18, k), lever("r_lr", tilt, 18, k))
	turn(TL, lever("tl", tl, 16, k))
	turn(TR, lever("tr", tr, 16, k))
	wipe(dt)
end

-- console screens: front attachment side view (boom / stick / bucket follow the real joints) and a top-view swing page
local S2 = { boom = part("cab_scr2_boom"), stick = part("cab_scr2_stick"), bkt = part("cab_scr2_bkt"),
	house = part("cab_scr3_house"), tl = part("cab_scr3_tl"), tr = part("cab_scr3_tr") }
local s2 = { boom = 0, stick = 0, bkt = 0, house = 0, tl = 0, tr = 0 }
local function dirOf(v) if v > 0.05 then return 1 elseif v < -0.05 then return -1 end return 0 end
local _cab_page1 = cab
function cab(dt, fresh)
	_cab_page1(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.1)
	local kd = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local sw = 0
	for _, j in SLEW do sw += num(machine.joint, j) end
	local l, r = tracks()
	s2.boom = ease(s2.boom, num(machine.joint, "boom_joint"), k)
	s2.stick = ease(s2.stick, num(machine.joint, "stick_joint"), k)
	s2.bkt = ease(s2.bkt, num(machine.joint, "bucket_joint"), k)
	s2.house = ease(s2.house, sw, k)
	s2.tl = ease(s2.tl, dirOf(l) * 120, kd)
	s2.tr = ease(s2.tr, dirOf(r) * 120, kd)
	turn(S2.boom, s2.boom)
	turn(S2.stick, s2.stick)
	turn(S2.bkt, s2.bkt)
	turn(S2.house, s2.house)
	turn(S2.tl, s2.tl)
	turn(S2.tr, s2.tr)
end

-- ======================================================================
-- Dig page (tools/dig_page.py), on the lower tablet: the machine from the side, the ground along the arm, the held grade, cut or
-- fill to it, the teeth's depth under the tracks and their reach from the swing axis, and the revs. The game's own page needs its
-- own coupler. The work is spread over the frames: the arm every one, a quarter of the ground, the figures in turn.
-- ======================================================================
local function digPage()
    local R, U, N = vector.create(-0.942215, 0.000000, -0.335010), vector.create(-0.100383, 0.954052, 0.282326), vector.create(0.319617, 0.299641, -0.898922)
    local S = 0.0084131                       -- metres on the page for one on the site
    local NG, Z0, DZ = 24, -4.7050, 0.9296
    local LOW, TOP = -5.6, 13.13        -- the picture's floor and ceiling, m from the tracks' level
    local HY, HZ = 1.3240, -0.0080            -- the swing axis in the machine
    local RY, RZ = 2.9937, 12.8988            -- the bracket's origin in the machine
    local TOOLS = {                      -- teeth and origin in the bracket's frame
        { key = "bigdig395_gp", y = 0.344, z = 2.364, oy = -1.491, oz = 0.460 },
        { key = "bigdig395_mass_bucket", y = 0.541, z = 2.293, oy = -1.547, oz = 0.460 },
        { key = "bigdig395_90t_rock", y = 0.482, z = 2.499, oy = -1.437, oz = 0.567 },
        { key = "bigdig395_90t_sorting", y = -0.331, z = 2.186, oy = -1.721, oz = 0.460 },
        { key = "bigdig395_90t_claw", y = 1.769, z = 1.483, oy = -2.583, oz = 0.166 },
        { key = "bigdig395_breaker", y = -0.682, z = 3.870, oy = -0.806, oz = -0.000 },
        { key = "bigdig352_gd2050", y = 0.353, z = 1.956, oy = -1.451, oz = 0.460 },
        { key = "bigdig352_gd1750", y = 0.353, z = 1.956, oy = -1.451, oz = 0.460 },
        { key = "bigdig352_sd", y = 0.253, z = 1.891, oy = -1.126, oz = 0.460 },
        { key = "bigdig352_hd", y = 0.221, z = 1.889, oy = -1.028, oz = 0.460 },
        { key = "bigdig352_breaker", y = -0.569, z = 3.230, oy = -0.693, oz = -0.000 },
    }
    local function p(n: string): any return machine.part("cab_dig_" .. n) end
    local house, rot, frame = machine.body("house"), machine.body("rotator"), machine.body("frame")
    local err = machine.value("dig_err")
    local pic, boom, stick, cpl, line = p("pic"), p("boom"), p("stick"), p("cpl"), p("grade")
    local ground, gy, gd, gon = {}, {}, {}, {}      -- the strips, their heights as read, as drawn, and whether they show
    for i = 1, NG do ground[i], gy[i], gd[i], gon[i] = p("g" .. i), 0, 0, true end
    local seen: { [any]: boolean } = {}
    -- Hidden is slid back behind the screen, never Part:show: each change in how many parts are drawn makes the whole cab twitch
    -- for a frame, and the figures change all the time while the machine moves (shake tests of 1 January 2027).
    local HERE, AWAY = vector.create(0, 0, 0), N * -0.010
    local function show(part: any, on: boolean)
        if seen[part] ~= on then
            seen[part] = on
            part:slide(if on then HERE else AWAY)
        end
    end
    local tools = {}
    for i = 1, #TOOLS do tools[i] = { p("t" .. i .. "n"), p("t" .. i .. "f") } end
    local SEGS = { "a", "b", "c", "d", "e", "f", "g" }
    local ON = { [0] = "abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg" }
    local digits, was = {}, {}
    for _, n in { "v1", "v2", "v3", "d1", "d2", "d3", "r1", "r2", "r3", "e1", "e2", "e3" } do
        local d = {}
        for i, s in SEGS do d[i] = p(n .. s) end
        digits[n] = d
    end
    local function put(n: string, v: number)      -- -1 is blank
        if was[n] == v then return end
        was[n] = v
        local on = ON[v] or ""
        for i, s in SEGS do show(digits[n][i], string.find(on, s, 1, true) ~= nil) end
    end
    local function number3(n: string, v: number, first: number)      -- three figures of a whole number, blank before `first`
        v = math.clamp(math.floor(v + 0.5), 0, 999)
        local a, b = v // 100, v // 10 % 10
        put(n .. "1", if a == 0 and first > 1 then -1 else a)
        put(n .. "2", if a == 0 and b == 0 and first > 2 then -1 else b)
        put(n .. "3", v % 10)
    end
    local cut, fill, onGrade, off, val, minus = p("cut"), p("fill"), p("on"), p("off"), p("val"), p("minus")
    local dot = vector.dot
    local tick, tool, ask, pan = -1, 1, 0, 0
    local isNear = false
    local kept: { [string]: number } = {}
    local function steady(n: string, v: number): number      -- a figure that hangs between two numbers stays on the one it shows
        local w = kept[n]
        if w == nil or math.abs(v - w) > 0.8 then
            w = math.floor(v + 0.5)
            kept[n] = w
        end
        return w
    end

    -- the tool on the coupler: by the loader's list of machines, the one that stands where a tool hung there would;
    -- 0 none of ours. Without the loader's list the first is drawn.
    local function which(at: vector, up: vector, fwd: vector): number
        if world == nil or world.nearest == nil then return 1 end
        local best, near = 0, 1.5
        for i, t in TOOLS do
            local ok, found, d = pcall(world.nearest, at + up * t.oy + fwd * t.oz, t.key)
            if ok and found ~= nil and type(d) == "number" and d < near then best, near = i, d end
        end
        -- a pinned tool may be listed where it was picked up: then the one whose seat, its carrier's, is taken
        local list = ""
        if best == 0 then
            for i, t in TOOLS do
                local ok, found, d = pcall(world.nearest, at, t.key)
                if ok and found ~= nil and type(d) == "number" then
                    local ok2, x = pcall(world.info, found.name)
                    local sat = ok2 and type(x) == "table" and x.occupied == true
                    list ..= string.format(" %d:%.1f%s", i, d, if sat then "*" elseif ok2 and x ~= nil then "" else "?")
                    if sat and best == 0 then best = i end
                end
            end
        end
        if best ~= tool and list ~= "" then print("dig page: listed" .. list) end
        if best ~= tool then print(string.format("dig page: tool %d at %.2f m", best, near)) end
        return best
    end

    local cBefore = cab
    function cab(dt, fresh)
        cBefore(dt, fresh)
        tick += 1
        if fresh then ask = 0 end
        local b, s, k, f = machine.joint("boom_joint"), machine.joint("stick_joint"), machine.joint("bucket_joint"), machine.joint("flip_joint")
        boom:spin(b, N)
        stick:spin(-s, N)
        cpl:spin(-k, N)
        local hp, hu, hf = house:position(), house:up(), house:forward()
        local rp, ru, rf = rot:position(), rot:up(), rot:forward()
        -- a body's position is the machine's zero carried along with it, not its own origin: from there to the swing axis and the bracket
        hp += hu * HY + hf * HZ
        rp += ru * RY + rf * RZ
        ask -= dt
        if ask <= 0 then
            ask = 1
            tool = which(rp, ru, rf)
        end
        local way = if f > 90 then 1 else 2
        for i, t in tools do
            show(t[1], i == tool and way == 1)
            show(t[2], i == tool and way == 2)
        end
        local t = TOOLS[tool]
        local lip = if t then rp + ru * t.y + rf * t.z else rp
        local d = lip - hp
        local ly, lz = dot(d, hu) + HY, dot(d, hf) + HZ      -- the teeth in the machine as it leans
        local pin = rp - hp
        local top = math.max(ly, dot(pin, hu) + HY, 2.731 + 8.384 * math.sin(math.rad(b))) + 1.2
        local want = if ly < LOW + 0.6 then LOW + 0.6 - ly elseif top > TOP then math.max(TOP - top, -4) else 0
        pan += (want - pan) * (if fresh then 1 else math.min(1, dt / 0.3))
        pic:slide(U * (pan * S))

        -- the ground along the arm: a quarter of its strips a frame
        local part = tick % 4
        for i = 1, NG do
            if fresh or i % 4 == part then
                gy[i] = HY + 2 - house:height(vector.create(0, HY + 2, Z0 + (i - 1) * DZ)) / math.max(0.3, hu.y)
            end
        end
        -- drawn every frame, eased to what was read, so that a swing over uneven ground rolls by and does not jump
        local kg = if fresh then 1 else 1 - math.exp(-dt / 0.12)
        for i = 1, NG do gd[i] += (gy[i] - gd[i]) * kg end
        for i = 1, NG do
            local y = gd[i]
            local slack = if gon[i] then 0.15 else -0.15
            local on = y + pan > LOW + 0.45 - slack and y + pan < TOP - 0.1 + slack
            local back = on and not gon[i]
            gon[i] = on
            show(ground[i], on)
            if on and (fresh or back or i % 2 == tick % 2) then      -- half of them a tick, for the game's limit of work
                local a, z = if i > 1 then i - 1 else 1, if i < NG then i + 1 else NG
                ground[i]:slide(U * (y * S))
                ground[i]:spin(math.clamp(math.deg(math.atan2(gd[z] - gd[a], (z - a) * DZ)), -60, 60), N)
            end
        end

        -- the held grade, level through the point over or under the teeth
        local e = err:get()
        local held = e < 900
        local lean = math.atan2(hf.y, hu.y)
        local gl = ly + e / math.max(0.3, hu.y) - math.tan(lean) * (5.985 - lz)
        local on = held and gl + pan > LOW + 0.4 and gl + pan < TOP - 0.2 and math.abs(lean) < 0.2
        show(line, on)
        if on then
            line:slide(U * (gl * S))
            line:spin(-math.deg(lean), N)
        end

        -- the figures, about ten times a second, one set a frame
        local turn = if fresh then -1 else tick % 6
        if turn == 0 or fresh then
            isNear = math.abs(e) < (if isNear then 0.025 else 0.02)
            local near = isNear
            show(off, not held)
            show(onGrade, held and near)
            show(cut, held and not near and e < 0)
            show(fill, held and not near and e > 0)
            show(val, held)
            if held then number3("v", steady("v", math.abs(e) * 100), 1) else for i = 1, 3 do put("v" .. i, -1) end end
        end
        if turn == 2 or fresh then
            local deep = frame:position().y - lip.y
            local cm = steady("d", deep * 100)
            show(minus, cm < 0)
            number3("d", math.min(999, math.abs(cm)), 1)
        end
        if turn == 3 or fresh then
            local level = vector.normalize(vector.create(hf.x, 0, hf.z))
            number3("r", steady("r", math.max(0, dot(lip - hp, level)) * 10), 2)
        end
        if turn == 4 or fresh then number3("e", steady("e", machine.rpm() / 10), 3) end
    end
end
digPage()

-- ======================================================================
-- RGC DIAGNOSTICS: the readout on screen while you look out of this cab. The key is set in mod_configs\rgc_diagnostics.ini
-- (the rgc_diagnostics mod): full page, one line, off. Without that mod: the full page on getting in, then one line.
-- ======================================================================
function rgcDiagnostics()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = 2
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    local POWER = false
    local function work(): number return machine.load() end
    local LABEL, PART = "Big Dig 395", "Bucket teeth"
    local tank, up = tankValue, machine.value("upkeep")
    -- litres in the tank, hours since the service, percent of wear, and maintenances done (0 to 3)
    local function readings(): (number, number, number, number, number)
        local l = tank:get()
        if l <= 0.51 then l = 0 end
        local v = up:get()
        local size = math.abs(v)
        local a = math.floor(size / 10 + 0.0005)
        local index, rest = if v < 0 then a + 100 else a, size - a * 10 - 0.25
        return l, (index % 50) / 49 * tune.service_h * 2, math.clamp(rest / 0.09, 0, 100), index // 50, if rest < 9.1 then 0 elseif POWER and index // 50 % 2 == 1 then 2 else 1
    end
    local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
    local PM_X = { [0] = 1, 1.6, 1, 2.5 }
    local IDS = {}
    for i = 1, 14 do IDS[i] = string.format("rgc_diag_%02d", i) end
    local mode, full_s, wait, last, load, shown = 1, 15, 0, 0, 0, 0
    local heat, oil_heat = 60, 40
    local lines: { string } = {}
    local keyed = false

    local function bar(p: number): string
        local n = math.clamp(math.floor(p / 10 + 0.5), 0, 10)
        return "[" .. string.rep("|", n) .. string.rep(".", 10 - n) .. string.format("] %.0f%%", math.max(0, p))
    end

    local function page()
        local litres, h, w, k, down = readings()
        local due, on, rpm = tune.service_h, machine.running(), machine.rpm()
        local old = math.clamp((h - due) / due, 0, 1)
        local oil = 100 * (1 - h / due)
        local filters = 100 * (1 - (k % 2 * due + h) / (2 * due))
        local fluids = 100 * (1 - (k * due + h) / (4 * due))
        local bars = if on then math.clamp(1.4 + rpm / 700, 1.4, 4.6) * (1 - 0.45 * old) else 0
        local volts = if on then 27.8 else 24.6
        local lph = (tune.idle_lph + (tune.full_lph - tune.idle_lph) * load) * tune.burn_x
        local share = litres / tune.tank_l

        local faults = {}
        local function fault(code: string, text: string) table.insert(faults, code .. "  " .. text) end
        if down == 1 then fault("E330-1", "HYDRAULIC HOSE BLOWN") elseif down == 2 then fault("E340-1", "TURBO FAILED: crawl only") end
        if heat >= 112 then fault("E361-1", "ENGINE OVERHEATED") elseif heat >= 104 then fault("E361-2", "Coolant hot") end
        if on and bars < 1.6 then fault("E360-1", "Low oil pressure") end
        if h >= due then fault("E100-1", string.format("Service overdue %.0f h", h - due)) elseif h >= due * 0.9 then fault("E100-3", "Service due soon") end
        if down > 0 then w = 100 elseif w >= 99.9 then fault("E210-1", PART .. " worn out") elseif w >= 80 then fault("E210-2", PART .. " nearly worn out") end
        if oil_heat >= 95 then fault("E120-2", "Hydraulic oil hot") end
        if share <= 0.05 then fault("E096-1", "Fuel nearly empty") elseif share <= 0.1 then fault("E096-3", "Fuel low") end

        lines = {}
        -- the RGC panel, when the rgc_diagnostics add-on is in; plain lines when it is not
        if rgc_diagnostics ~= nil and rgc_diagnostics.panel ~= nil then
            local t = {
                string.format("mode=%d\non=%d\nname=%s\npart=%s", mode, if on then 1 else 0, LABEL, PART),
                string.format("rpm=%.0f\nload=%.2f\nvolt=%.1f\nheat=%.0f\nbar=%.1f\nhyd=%.0f", rpm, load, volts, heat, bars, oil_heat),
                string.format("fl=%.0f\nfp=%.3f\nmin=%.0f", litres, share, if on and lph > 0 then litres / lph * 60 else 0),
                string.format("oil=%.0f\nfilt=%.0f\nfluid=%.0f\nwear=%.0f", oil, filters, fluids, 100 - w),
                if down > 0 then string.format("state=2\nnext=BROKEN DOWN: call a service truck, $%.0f", tune.parts_price) else string.format("state=%d\nnext=%s, $%.0f", if h >= due then 2 elseif h >= due * 0.9 then 1 else 0,
                    if h >= due then PM[k] .. " service OVERDUE" else string.format("Next: %s service in %.0f h", PM[k], due - h), tune.service_price * PM_X[k]),
            }
            for i = 1, math.min(3, #faults) do
                local code, text = string.sub(faults[i], 1, 6), string.sub(faults[i], 9)
                table.insert(t, string.format("fault=%s|%d|%s", code, if string.sub(code, 6) == "1" then 2 else 1, text))
            end
            local ok, drawn = pcall(rgc_diagnostics.panel, table.concat(t, "\n"))
            if ok and drawn == true then return end
        end
        local function add(text: string) table.insert(lines, text) end
        if mode == 2 then
            add(string.format("RGC DIAG  %.0f C  |  oil %.1f bar  |  fuel %.0f%%  |  %s  |  %s", heat, bars, share * 100,
                if down > 0 then "BROKEN DOWN" elseif h >= due then "SERVICE OVERDUE" else string.format("%s in %.0f h", PM[k], due - h), if #faults == 0 then "OK" else string.format("%d fault%s", #faults, if #faults == 1 then "" else "s")))
            if #faults > 0 then add("! " .. faults[1]) end
            return
        end
        add("RGC DIAGNOSTICS  |  " .. LABEL)
        add(string.format("Engine  %.0f rpm  |  load %.0f%%  |  %.1f V", rpm, load * 100, volts))
        add(string.format("Coolant  %.0f C  |  oil pressure %.1f bar", heat, bars))
        add(string.format("Hydraulic oil  %.0f C", oil_heat))
        add(string.format("Fuel  %.0f L (%.0f%%)%s", litres, share * 100, if on and lph > 0 then string.format("  |  %.0f min left", litres / lph * 60) else ""))
        add("Engine oil  " .. bar(oil))
        add("Filters  " .. bar(filters))
        add("Coolant and hydraulic oil  " .. bar(fluids))
        add(PART .. "  " .. bar(100 - w))
        if down > 0 then add(string.format("BROKEN DOWN: bring a fuel or service truck, $%.0f", tune.parts_price)) end
        add(string.format("%s, $%.0f", if h >= due then PM[k] .. " service OVERDUE" else string.format("Next: %s service in %.0f h", PM[k], due - h), tune.service_price * PM_X[k]))
        if #faults == 0 then add("No faults") else
            for i = 1, math.min(3, #faults) do add("! " .. faults[i]) end
        end
    end

    -- parked at the pumps or beside a fuel truck with room in the tank: what a fill would cost
    local hint_wait, hint_near, hint_truck = 0, false, false
    local function hint(dt: number, fresh: boolean)
        if world == nil or world.nearest == nil then return end
        hint_wait -= dt
        if fresh or hint_wait <= 0 then
            hint_wait = 0.5
            local pos = machine.body("frame"):position()
            local function within(part: string, m: number): boolean
                local ok, t, d = pcall(world.nearest, pos, part)
                return ok and t ~= nil and type(d) == "number" and d <= m
            end
            hint_truck = within("rgc_fuel_truck", 12)
            hint_near = hint_truck or within("asp_rgc_fuel", 16)
        end
        local room = tune.tank_l - tank:get()
        if hint_near and room > 0.5 then
            pcall(rgc_diagnostics and rgc_diagnostics.hint or loader.show, "rgc_fuel_hint", string.format("Hold F5: $%.2f to fill", if hint_truck then 0 else room * tune.fuel_price), 0.5)
        end
    end

    local before = cab
    function cab(dt, fresh)
        fuel = math.clamp(tank:get() / tune.tank_l, 0.08, 1)      -- the dash's own fuel needle reads it
        before(dt, fresh)
        if loader == nil or loader.show == nil then return end
        hint(dt, fresh)
        if rgc_diagnostics ~= nil and rgc_diagnostics.busy ~= nil and rgc_diagnostics.busy() then return end      -- the step script feeds the panel, in any view
        local now = machine.time()
        local on, pull = machine.running(), work()
        local gone = if fresh then math.clamp(now - last, 0, 600) else dt
        last = now
        load += (pull - load) * math.min(1, dt / 0.5)
        if fresh then load = pull end
        local _, h = readings()
        local old = math.clamp((h - tune.service_h) / tune.service_h, 0, 1)
        heat += ((if on then 82 + (14 + 24 * old) * pull else 20) - heat) * math.min(1, gone / (if on then 60 else 100))
        oil_heat += ((if on then 48 + (30 + 22 * old) * machine.pump_load() else 20) - oil_heat) * math.min(1, gone / 80)
        if loader.key_pressed ~= nil then
            local ok, down = pcall(loader.key_pressed, "rgc_diagnostics", "diagnostics key")
            if ok and down then
                keyed = true
                mode = (mode + 1) % 3
                wait = 0
            end
        end
        if fresh then
            wait = 0
            if not keyed then mode, full_s = 1, 15 end
        end
        if not keyed and mode == 1 then
            full_s -= dt
            if full_s <= 0 then mode, wait = 2, 0 end
        end
        wait -= dt
        if wait > 0 then return end
        wait = 0.25
        if mode == 0 then
            lines = {}
            if rgc_diagnostics ~= nil and rgc_diagnostics.panel ~= nil then pcall(rgc_diagnostics.panel, "mode=0") end      -- the key is this cab's
        else
            page()
        end
        for i, text in lines do pcall(loader.show, IDS[i], text, 0.7) end
        for i = #lines + 1, shown do pcall(loader.show, IDS[i], nil) end
        shown = #lines
    end
end
rgcDiagnostics()
