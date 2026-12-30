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
local SWEEP = { 85.3, 160 }
local phase, running_w = 0, false
local hornb = part("cab_horn_btn")
local wblade = part("bd_wiper_fb")
local function wipe(dt)
	turn(hornb, if hand("horn") > 0.5 then -14 else 0)
	local on = hand("wipers") > 0.5
	if on or phase > 0 then
		phase += dt * (2 * math.pi / 1.5)
		if phase >= 2 * math.pi then phase = if on then phase - 2 * math.pi else 0 end
	end
	local s = (1 - math.cos(phase)) / 2
	for i, w in wipers do turn(w, s * SWEEP[i]) end
	turn(wblade, -s * SWEEP[1])          -- the blade stays upright, a pantograph
end

local levers = {}
local function lever(name, value, deg, k) levers[name] = ease(levers[name] or 0, value, k) return levers[name] * deg end

local stic = part("cab_stic")
local L1, L2, L3 = part("cab_lever_lift"), part("cab_lever_tilt"), part("cab_lever_aux")
local PD = { part("cab_pedal_throttle"), part("cab_pedal_brake_r"), part("cab_pedal_brake_l") }
local TOP = math.max(1, num(machine.top_speed))
local RANGE = { 0.187, 0.334, 0.588, 1.000 }
function cab(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.08)
	local fs = num(machine.forward_speed)
	local thr, steer, lift, tilt, brake = hand("throttle"), hand("turn"), hand("lift"), hand("tilt"), hand("brake")
	display(dt, fresh, {
		rpm = num(machine.rpm) / 2200, spd = math.abs(fs) / TOP, dir = direction(thr, fs),
		gear = gearIndex(RANGE, hand("range")),
		t1 = hand("park") > 0.5, t2 = hand("float") > 0.5,
		att = num(machine.joint, "coupler_mount.curl"),
		work = math.max(math.abs(lift), math.abs(tilt), math.abs(steer) * 0.6), load = math.abs(thr),
	})
	turn(stic, lever("stic_fa", thr, 12, k), lever("stic_lr", steer, 16, k))
	turn(L1, lever("lift", -lift, 20, k))
	turn(L2, lever("tilt", -tilt, 20, k))
	turn(L3, lever("aux", (if hand("float") > 0.5 then -1 else 0), 20, k))
	turn(PD[1], lever("p1", math.abs(thr), 14, k))
	turn(PD[2], lever("p2", math.clamp(brake, 0, 1), 14, k))
	turn(PD[3], lever("p3", math.clamp(brake, 0, 1), 14, k))
	wipe(dt)
end

-- second screen: loader side view (arm + bucket follow the real joints) and a LEVEL tile
local S2 = { boom = part("cab_scr2_boom"), bkt = part("cab_scr2_bkt"), lvl = part("cab_scr2_lvl") }
local s2 = { boom = 0, bkt = 0, lvl = 0 }
local _cab_page1 = cab
function cab(dt, fresh)
	_cab_page1(dt, fresh)
	local k = if fresh then 1 else 1 - math.exp(-dt / 0.1)
	local bj = num(machine.joint, "boom_joint")
	local cj = num(machine.joint, "coupler_mount.curl") - bj
	s2.boom = ease(s2.boom, bj, k)
	s2.bkt = ease(s2.bkt, cj, k)
	s2.lvl = ease(s2.lvl, if math.abs(bj + cj) < 4 then 180 else 0, k)
	turn(S2.boom, s2.boom)
	turn(S2.bkt, s2.bkt)
	turn(S2.lvl, s2.lvl)
end

-- dash gauges: centre RPM x100 (0-25, needle at 2200 rpm = 22) and KM/H (0-40); pods COOLANT, TRANS, HYD, FUEL
local G = { tach = part("cab_scr_g_tach"), spd = part("cab_scr_g_spd"), cool = part("cab_scr_g_cool"),
            trans = part("cab_scr_g_trans"), hyd = part("cab_scr_g_hyd"), fuel = part("cab_scr_g_fuel") }
local oil = { trans = 0.15, hyd = 0.15 }
local _cab_page2 = cab
function cab(dt, fresh)
	_cab_page2(dt, fresh)
	local kt = if fresh then 1 else 1 - math.exp(-dt / 120)
	oil.trans = ease(oil.trans, shown.temp * 0.92, kt)
	oil.hyd = ease(oil.hyd, math.clamp(shown.temp * 0.85 + 0.12 * shown.hyd, 0, 1), kt)
	turn(G.tach, math.clamp(shown.rpm * 22 / 25, 0, 1) * 160)
	turn(G.spd, math.clamp(shown.spd * TOP * 3.6 / 40, 0, 1) * 160)
	turn(G.cool, shown.temp * 100)
	turn(G.trans, oil.trans * 100)
	turn(G.hyd, oil.hyd * 100)
	turn(G.fuel, shown.fuel * 100)
end

-- ======================================================================
-- RGC DIAGNOSTICS: the readout on screen while you look out of this cab. The key is set in mod_configs\rgc_diagnostics.ini
-- (the rgc_diagnostics mod): full page, one line, off. Without that mod: the full page on getting in, then one line.
-- ======================================================================
function rgcDiagnostics()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = 1
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    local POWER = false
    local function work(): number return machine.load() end
    local LABEL, PART = "Big Dig 988", "Bucket teeth"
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
            local pos = machine.body("rear"):position()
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
