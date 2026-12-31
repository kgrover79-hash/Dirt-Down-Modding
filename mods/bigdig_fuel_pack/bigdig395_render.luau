-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: rotating beacons. The reflector strips inside each amber beacon spin while the engine runs
-- (always, if this game does not report revs to the render script).
local bd_beacons = {}
for i = 1, 4 do local ok, p = pcall(machine.part, "beacon_rot_" .. i) if ok and p then table.insert(bd_beacons, p) end end
local bd_angle = 0
local function bd_spin(dt)
	local ok, rpm = pcall(machine.rpm)
	local on = (not ok) or type(rpm) ~= "number" or rpm > 100
	if on then bd_angle = (bd_angle + dt * 540) % 360 end
	for _, p in bd_beacons do pcall(function() p:turn(bd_angle) end) end
end


-- ---------------------------------------------------------------------------------------------------------------
-- Big Dig: brake / reverse / indicator lamps, exhaust rain-cap, radiator fan and powered ladder.
-- Render scripts see only what every game has, so the lamps follow the machine's own motion: brake lamps when it
-- slows hard, reverse lamps when it backs up, indicators from the articulation (988) or as amber warning flashers.
local function bdp(n) local ok, p = pcall(machine.part, n) if ok then return p end return nil end
local function bdn(f, ...) local ok, v = pcall(f, ...) if ok and type(v) == "number" then return v end return 0 end
local function bdturn(p, a) if p then pcall(function() p:turn(a) end) end end
local BD = { kind = "395", t = 0, v = 0, hold = 0, flap = 0, fan = 0, lad = 0, ladhold = 0, slew = nil }
local L = { brake = { bdp("lamp_brake_l"), bdp("lamp_brake_r") }, rev = { bdp("lamp_rev_l"), bdp("lamp_rev_r") },
            ind_l = { bdp("lamp_ind_l"), bdp("lamp_ind_fl") }, ind_r = { bdp("lamp_ind_r"), bdp("lamp_ind_fr") } }
local flaps = { bdp("bd_flap_1"), bdp("bd_flap_2") }
local fanp, ladp = bdp("bd_fan"), bdp("bd_ladder")
local function setl(list, on) for _, p in list do bdturn(p, if on then 180 else 0) end end
local function bd_extra(dt)
	if dt <= 0 then return end
	BD.t += dt
	local v = bdn(machine.forward_speed)
	local a = (v - BD.v) / dt
	BD.v = v
	if math.abs(v) > 0.2 and v * a < -0.6 then BD.hold = 0.7 end
	BD.hold = math.max(0, BD.hold - dt)
	local blink = (BD.t * 1.4) % 1 < 0.5
	local left, right = false, false
	if BD.kind == "988" then
		local art = bdn(machine.joint, "articulate")
		left, right = art > 6, art < -6
	elseif BD.kind == "d11" then
		left = v < -0.1
		right = left
	else
		left = math.abs(v) > 0.1
		right = left
	end
	setl(L.brake, BD.hold > 0)
	setl(L.rev, v < -0.1)
	setl(L.ind_l, left and blink)
	setl(L.ind_r, right and blink)
	local effort = math.clamp(bdn(machine.drive_load) + 0.5 * math.clamp(math.abs(bdn(machine.cut_force)) / 200000, 0, 1), 0, 1)
	local ok_run, run_now = pcall(machine.running)
	local want = if ok_run and run_now then 10 + 45 * effort + 6 * math.sin(BD.t * (17 + 20 * effort)) else 0
	BD.flap += (want - BD.flap) * (1 - math.exp(-dt / 0.06))
	for _, f in flaps do bdturn(f, BD.flap) end
	BD.fan = (BD.fan + dt * (900 + 1300 * effort)) % 360
	bdturn(fanp, BD.fan)
	if ladp then
		local s = bdn(machine.joint, "slew_joint")
		local slewing = BD.slew ~= nil and math.abs(s - BD.slew) > 0.02
		BD.slew = s
		if math.abs(v) > 0.05 or slewing then BD.ladhold = 3 end
		BD.ladhold = math.max(0, BD.ladhold - dt)
		BD.lad += ((if BD.ladhold > 0 then 55 else 0) - BD.lad) * (1 - math.exp(-dt / 0.5))
		bdturn(ladp, BD.lad)
	end
end

function render(dt)
	bd_spin(dt)
	bd_extra(dt)
end

-- ======================================================================
-- The hydraulic breaker (tools/breaker.py) while the step script says one is on: its sound, on every game, and on the host's game the
-- breaking of hard ground for a guest who works it, since only the host's may change the ground. The game keeps every cutting body out of its hard materials (rock,
-- concrete, asphalt, quartz, ice), so where the chisel's point has hammered on one spot of it for BITE_S a patch is dug off, DEEP a time, and
-- put back as rubble, which a bucket can dig. Rubble under the point is struck through to the hard ground beneath, as deep as DEEPEST.
-- ======================================================================
do
    local bRender = render
    local bValue, bRot = machine.value("breaking"), machine.body("rotator")
    local bVoice = machine.voice("breaker")
    local REACH = 3.95       -- m from the pins to the chisel's point
    local RADIUS, DEEP = 0.75, 0.2
    local BITE_S, SETTLE_S = 2.0, 0.15      -- s of hammering on one spot before it breaks
    local STAY = 0.35       -- m the point may wander on it
    local DEEPEST, FACE = 1.2, 1.5      -- m: rubble left standing over a spot, and the most a bite takes off a face
    local HARD: { [string]: string } = { rock = "gravel", concrete = "gravel", asphalt = "gravel", quartz = "quartz_gravel", ice = "snow", walk = "gravel", space_rock = "quartz_gravel" }
    local able = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil and terrain.material ~= nil
    local time = 0
    local gap, on, bites = 99, "nothing", 0      -- for the log: the point over the ground, what lies there, and the bites taken
    local spots: { any } = {}           -- where hard ground lies under rubble of ours: { x, z, its height, its name }
    local open: any = nil               -- a patch dug off, to be filled in a moment
    local noted: { [string]: boolean } = {}

    local function say(text: string)
        if noted[text] then return end
        noted[text] = true
        print("breaker: " .. text)
    end
    local function top(x: number, z: number): (number?, string?)
        local h = terrain.height(x, z)
        if h == nil then say("no ground height here") return nil, nil end
        local ok, name = pcall(terrain.material, x, h - 0.03, z)
        if not ok or name == nil then say("the ground's material cannot be read: " .. tostring(name)) return h, nil end
        return h, tostring(name)
    end
    local function rubble(name: string): number?
        if crusher_rocks ~= nil and crusher_rocks.material ~= nil then
            local ok, id = pcall(crusher_rocks.material, HARD[name])
            if ok and type(id) == "number" and id >= 0 then return id end
        end
        return nil
    end
    local function under(x: number, z: number): any
        for i, s in spots do
            if (s[1] - x) ^ 2 + (s[2] - z) ^ 2 < (0.5 * RADIUS) ^ 2 then return i end
        end
        return nil
    end

    local function fill(o: any)
        local h, name = top(o.x, o.z)
        if h == nil then return end
        local i = under(o.x, o.z)
        if i ~= nil then table.remove(spots, i) end
        if name ~= nil and HARD[name] ~= nil then
            if #spots >= 40 then table.remove(spots, 1) end
            table.insert(spots, { o.x, o.z, h, name })
        end
        local id = rubble(o.name)
        if id == nil then say("no rubble without crusher_rocks: the broken ground is taken away") return end
        local v = terrain.fill(o.x, o.z, RADIUS, o.cut, id)
        say(string.format("broke %s %.2f m deep, %.2f m3 out, %.2f m3 of %s back, on %s", o.name, o.cut, o.v, v, HARD[o.name], tostring(name)))
    end

    -- the hard ground the point stands on or in: its place, how far a bite goes, and what it is
    local function hard(): any
        -- Body:position() is the machine's zero carried along with the body, not the body's own origin, which stands breaker_y and _z from it
        local up, fwd = bRot:up(), bRot:forward()
        local tip = bRot:position() + up * tune.breaker_y + fwd * tune.breaker_z + (fwd * 0.98482 - up * 0.1736) * REACH
        local h, name = top(tip.x, tip.z)
        if h ~= nil then gap, on = tip.y - h, tostring(name) end
        if h == nil or name == nil or tip.y > h + 0.25 then return nil end
        say("the point is in " .. name)
        if HARD[name] ~= nil then
            return { x = tip.x, z = tip.z, cut = math.clamp(h - tip.y + DEEP, DEEP, FACE), name = name }
        end
        local i = under(tip.x, tip.z)
        if i == nil then return nil end                     -- soft ground: the chisel cuts that itself
        local s = spots[i]
        local over = h - s[3]
        if tip.y > s[3] + 0.25 or over > DEEPEST then return nil end
        return { x = tip.x, z = tip.z, cut = math.max(over, 0) + DEEP, name = s[4] or "rock" }
    end
    local look, sx, sz = 0, 0, 0

    -- a guest's own game: did the host's break the ground where this one saw a bite due?
    local missed = 0
    local function check(o: any)
        local h, name = top(o.x, o.z)
        if h == nil then return end
        if name ~= o.name or math.abs(h - o.h) > 0.03 then
            bites, missed = bites + 1, 0
            return
        end
        missed += 1
        if missed == 2 then
            print("breaker: the host's game leaves the ground as it is: no mod loader there, or its extended Luau is off")
            machine.toast("Breaker: the host's game is not breaking ground")
        end
    end

    -- mine: this game may change the ground
    local function ground(dt: number, go: boolean, mine: boolean)
        if not able then
            if go then say("no ground edits in this game") end
            return
        end
        if open ~= nil then
            open.at -= dt
            if open.at <= 0 then
                local o = open
                open = nil
                if o.h ~= nil then check(o) else fill(o) end
            end
            return
        end
        if not go then time, look = 0, 0 return end
        look += dt
        if look < 0.1 then return end
        local spent = look
        look = 0
        local o = hard()
        if o == nil then time = math.max(0, time - spent) return end
        if time <= 0 or (o.x - sx) ^ 2 + (o.z - sz) ^ 2 > STAY ^ 2 then time, sx, sz = 0, o.x, o.z end
        time += spent
        if time < BITE_S then return end
        time = 0
        if not mine then
            o.h, o.at = terrain.height(o.x, o.z), 2.5
            if o.h ~= nil then open = o end
            return
        end
        o.v = terrain.dig(o.x, o.z, RADIUS, o.cut)
        if o.v > 0 then
            bites += 1
            o.at = SETTLE_S
            open = o
        else
            say("the ground would not be dug: " .. o.name)
        end
    end

    function render(dt)
        bRender(dt)
        local v = bValue:get()
        bVoice:play(if v > 0.5 then 1 else 0)
        -- 2: worked by a guest, whose step script may not change the ground
        if loader ~= nil and loader.is_host ~= nil and loader.is_host() then ground(dt, v > 1.5, true) end
    end
end

-- ======================================================================
-- RGC fuel system (rgc_tanks_patch v2): the host's bill for fuel bought, the RGC fuel log, and the driver's gauge.
-- ======================================================================
function rgcFuelScreen()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = 2
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    local LABEL = "Big Dig 395"
    local TRUCKS = true
    local body, value = machine.body("frame"), tankValue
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
local b, v = machine.body("house"), machine.value("care")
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
local q = b:position() - b:right() * (-0.9) + b:up() * 4.0 + b:forward() * (-2.7)
pcall(r.smoke, q.x, q.y, q.z, i % 4)
end
end
end
rgc_smoke_new()
