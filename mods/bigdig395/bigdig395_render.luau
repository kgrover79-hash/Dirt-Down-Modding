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
