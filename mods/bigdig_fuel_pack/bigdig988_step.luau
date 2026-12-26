-- Big Dig 988 step script (written by tools/build_bigdig988.py; from the CAT 988 V19 bucket_level.luau,
-- whose grade hold and float it keeps). What it does each tick:
--   grade hold and float on the lift, as the source did;
--   the keys: a held key reads a steady half lever on a mod machine, so a steady +-0.5 is ramped to a
--   full lever over KEY_RAMP_S, as the game's own machines ramp a held key; a stick passes as it reads;
--   the bucket by hand: the tilt lever works the curl ram, rackback at RACKBACK_SHARE of the dump's
--   speed (Cat 988K: dump 2.2 s, rackback 4.5 s);
--   the Z bar: the coupler hangs on the coupler_mount gimbal, whose level turn is set to the lift ram's
--   command last in the tick (tools/coupler_988.py), so the bucket keeps its attitude on the front
--   frame through a lift and the tilt lever works that attitude; nothing is solved or corrected.
local liftRam = machine.ram("boom_ram")
local hold = machine.grade("hold")
local curl = machine.ram("curl_ram")
local function clamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end

local RACKBACK_SHARE = 0.489
-- the boom comes down faster than it goes up, its own weight helping: Cat 988K raise 8.0 s, lower 3.5 s,
-- so a lowering lever asks the ram at 8.0 / 3.5 of its rate (the user, 2026-12-14: boom down was slow)
local LOWER_GAIN = 8.0 / 3.5
local KEY_RAMP_S = 0.3
local liftKey, tiltKey = { t = 0 }, { t = 0 }
local function keyed(v: number, st, dt: number): number
    if math.abs(math.abs(v) - 0.5) < 0.002 then
        st.t = math.min(st.t + dt, KEY_RAMP_S)
        return math.sign(v) * (0.5 + 0.5 * st.t / KEY_RAMP_S)
    end
    st.t = 0
    return v
end


-- (tools/coupler_988.py) No solved Z bar: the coupler_mount gimbal's level turn keeps the bucket's
-- attitude through a lift, set at the end of the step script.
local lastErr = 0
local wasHolding = false

function step(dt: number)
    local lift = keyed(machine.lever("lift"), liftKey, dt)
    local tilt = keyed(machine.lever("tilt"), tiltKey, dt)
    local floating = machine.lever("float") > 0
    if floating and lift > 0.08 then
        machine.release("float")
        floating = false
    end
    if math.abs(lift) > 0.08 or math.abs(tilt) > 0.08 or floating then
        hold:let_go()
    end
    local holding = hold:engaged()
    if floating then
        liftRam:float()
    elseif holding then
        local err = hold:error()
        local derivative = wasHolding and (err - lastErr) / math.max(dt, 0.001) or 0
        liftRam:ask(clamp(3.0 * (err + 0.08 * derivative), -1, 1), 1)
        lastErr = err
    else
        liftRam:ask(lift, if lift < 0 then LOWER_GAIN else 1)
    end
    wasHolding = holding
    if math.abs(tilt) > 0.08 then
        curl:ask(if tilt > 0 then tilt * RACKBACK_SHARE else tilt, 1)
    end
end

-- ======================================================================
-- Big Dig 988 on a quick coupler (tools/coupler_988.py, 2026-12-23):
--   return to dig, on its own key: the bucket rolls to flat (its floor level with the front frame) and the boom
--   comes down to dig height, the bucket on the ground; either lever moved past a fifth cancels it;
--   the coupler hangs on the coupler_mount gimbal: its level turn is set to the lift's stroke at the end of the
--   tick (below), so the curl is the bucket's attitude on the front frame and no Z bar is solved.
-- The step above is wrapped here.
-- ======================================================================
local rtdInner = step
local RTD_BOOM = 0.0          -- the boom's angle with the bucket's floor on the ground
local RTD_CANCEL = 0.2
local rtdOn = false
local rtdCurl = machine.ram("curl_ram")
local rtdLift = machine.ram("boom_ram")
local rtdHold = machine.grade("hold")
local function rtdClamp(x: number, a: number, b: number): number return math.max(a, math.min(b, x)) end
local function rtdToast(s: string) pcall(machine.toast, s) end

function step(dt: number)
    if machine.pressed("rtd") then
        rtdOn = not rtdOn
        rtdToast(if rtdOn then "Return to dig" else "Return to dig off")
    end
    if rtdOn and (math.abs(machine.lever("lift")) > RTD_CANCEL or math.abs(machine.lever("tilt")) > RTD_CANCEL) then
        rtdOn = false
    end
    if not rtdOn then
        rtdInner(dt)
        return
    end
    rtdHold:let_go()
    local boom = machine.joint("boom_joint")
    local att = machine.joint("coupler_mount.curl")  -- the bucket's pitch on the front frame, 0 flat
    local eb = RTD_BOOM - boom
    rtdLift:ask(rtdClamp(eb / 4, -1, 1), if eb < 0 then LOWER_GAIN else 1)
    rtdCurl:ask(rtdClamp(-att / 6, -1, 1), 0.75)    -- the tilt at 0.75 of its rate here (user, 2026-12-24)
    if math.abs(eb) < 0.8 and math.abs(att) < 1.5 then
        rtdOn = false
        rtdLift:ask(0, 1)
        rtdCurl:ask(0, 1)
        rtdToast("Ready to dig")
    end
end

-- ======================================================================
-- RGC fuel system, for a machine that had none (rgc_tanks_patch v2). The level is the [[value]] fuel_l, in litres: saved, and
-- sent to every player. It burns by how hard the engine works. Refuel: stopped, holding the control, at RGC pumps or tanks, beside an RGC fuel truck,
-- or at a forward station while the site has no RGC pumps. Empty: the fuel_stall code mod stalls the engine and keeps it off
-- until there is fuel; and with or without it the [[value]] fuel_lock sets the brake and the hydraulics are locked.
-- ======================================================================
function rgcFuelSystem()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = 1
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    function tankValue.set(_self: any, litres: number) tankRaw:set(litres / UNIT) end
    local function work(): number return machine.load() end
    local LABEL, TANK_CONTROL = "Big Dig 988", "refuel"
    local TRUCKS = true
    local body = machine.body("rear")
    local value, lock = tankValue, machine.value("fuel_lock")
    local rams = {}
    for _, n in { "boom_ram", "curl_ram" } do table.insert(rams, machine.ram(n)) end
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
        -- a new machine comes full, a respawned one with just enough to reach the pumps
        if how ~= "load" and how ~= "taken" then
            l = if how == "stood" then tune.tank_l * 0.1 else tune.tank_l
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
            local _, beside, name = within("rgc_fuel_truck", 10)
            if beside then
                local ok, has = pcall(function() return store.get("rgc_fuel", "truck/" .. tostring(name) .. "/l") end)
                local has_l = if ok then tonumber(has) else nil
                near = has_l == nil or has_l > 5
            end
        end
        if not near then
            local any, beside = within("asp_rgc_fuel", 12)
            near = beside
        end
        return near
    end

    -- the control reads 0 with the engine off; then the fuel_stall mod's own refuel key, on the driver's game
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

    -- RGC service and wear (rgc_tanks_patch v3), as on the RGC machines: engine hours since the last service and wear on the
    -- wearing parts, together in one [[value]]: hours in ninety-ninths of twice service_h, times ten, and the wear below ten
    local PART = "Bucket teeth"
    local up = machine.value("upkeep")
    local hours: number? = nil
    local wear, extra, shold, swait, splace, hsaid, wsaid, sat, offered = 0, 0, 0, 0, "", 0, 0, false, ""
    local function note(text: string, grade: number)
        if not machine.occupied() then return end
        if loader ~= nil and loader.rgc_note ~= nil then pcall(loader.rgc_note, text, grade, 7, "RGC SERVICE") else machine.toast(string.sub(text, 1, 60)) end
    end
    local pm, heat, hot, speed_was = 0, 60, false, 0
    local POWER = false      -- a failed turbo drags the drive's brake; false: only hoses blow
    local broken, drag, roll = false, 0, 0
    -- which maintenance comes next, from how many were done: PM1, PM2, PM1, PM4, round and round
    local PM = { [0] = "PM1", "PM2", "PM1", "PM4" }
    local PM_X = { [0] = 1, 1.6, 1, 2.5 }
    -- the coolant: hot under load, and much hotter with old oil and clogged filters. At 112 C the engine protects itself
    local function health(dt: number, engine: boolean, h: number, w: number, due: number): number
        local old = math.clamp((h - due) / due, 0, 1)
        local want = if engine then 82 + (14 + 24 * old) * work() else 20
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
        -- a crash knocks the machine about
        local v = math.abs(machine.speed())
        local lost = speed_was - v
        speed_was = if lost > 3 then v else math.max(v, speed_was - 15 * dt)
        if lost > 3 and lost < 40 then
            w = math.min(100, w + lost * tune.crash_wear)
            note(string.format("Hard hit: %.0f%% more wear", lost * tune.crash_wear), 1)
        end
        -- breakdowns: only a machine run past its service, or on worn out parts, and never by surprise in good order.
        -- A hose: the hydraulics are dead. The turbo: it only crawls. New parts from a truck put it right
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
                    note(if POWER and pm % 2 == 1 then "TURBO FAILED: it can only crawl. Bring a fuel or service truck" else "HYDRAULIC HOSE BLOWN: bring a fuel or service truck beside it", 2)
                end
            end
        end
        drag = if broken and POWER and pm % 2 == 1 then math.clamp((v - 1.2) / 1.5, 0, 0.6) else 0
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
            local _, beside = by(t, 10)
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
        extra = 0
        if engine then
            local hrs = dt / tune.hour_s
            h = math.min(h + hrs, due * 2)
            w = math.min(w + 100 * hrs * (0.25 + 0.75 * math.clamp(work(), 0, 1)) / tune.wear_h, 100)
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
            local cost = (if want_h then math.floor(tune.service_price * PM_X[pm] + 0.5) else 0) + (if want_w then math.floor(tune.parts_price * w / 100 + 0.5) else 0)
            note(string.format("%shold Refuel: %s, $%d", if native then "Engine off, " else "Stop and ", if broken then "repair it" elseif offer == "both" then PM[pm] .. " service and new " .. string.lower(PART) elseif offer == "parts" then "new " .. string.lower(PART) else PM[pm] .. " service", cost), 1)
            offered = offer
        elseif offer == "" then
            offered = ""
        end
        if offer ~= "" and still and held and not filling and (not engine or not native) then
            if shold == 0 then note(string.format("Servicing... keep holding Refuel (%.0f s)", tune.service_s), 0) end
            shold += dt
            if shold >= tune.service_s then
                shold = 0
                log(string.format("serviced at %.1f h, %s %.0f%% worn (%s)", h, PART, w, offer))
                if want_h then h, hsaid, pm = 0, 0, (pm + 1) % 4 end
                if want_w then w, wsaid, broken = 0, 0, false end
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
        if l == nil then
            -- 0 is a machine saved before it had fuel: it starts full. An empty tank is kept as half a litre
            local kept = value:get()
            l = if kept < 0.25 then tune.tank_l elseif kept <= 0.51 then 0 else kept
        end
        local fuel, tank = l :: number, tune.tank_l
        local engine = machine.running()
        if engine and fuel > 0 then
            fuel = math.max(0, fuel - (tune.idle_lph + (tune.full_lph - tune.idle_lph) * work() + extra) * tune.burn_x * dt / 3600)
        end

        local held = refuel_held(engine)
        local pumps = at_pumps(dt)
        local still = math.abs(machine.speed()) < 0.5
        if held and not held_was then
            if fuel >= tank then machine.toast("Tank full")
            elseif not still then machine.toast("Stop to refuel")
            elseif not pumps and not stalled then machine.toast("Drive to the RGC fuel tanks or pumps to refuel") end
        end
        held_was = held
        local filling = held and pumps and still and fuel < tank
        if filling then
            fuel = math.min(tank, fuel + tune.refuel_lps * dt)
            if fuel >= tank then machine.toast("Tank full") end
        end
        if filling_was and not filling then log(string.format("refuelled to %.1f L", fuel)) end
        filling_was = filling

        -- stalled away from the pumps: hold Refuel to pour a jerry can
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
            for _, r in rams do r:ask(0, 1) end
            locked = true
        else
            if stalled then
                if engine then stalled = false elseif not held then pcall(loader.fuel_stall, false) end
            end
            -- without the stall it stays put until Refuel is let go
            if not held or engine and not filling then locked = false end
        end

        lock:set(if locked then 1 else drag)
        local p = 100 * fuel / tank
        if fuel <= 0 and warned > 0 then
            warned = 0
            machine.toast(if native then "Out of fuel: stalled. Hold Refuel for the jerry can" else "Out of fuel: fill it at the RGC fuel tanks")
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
        upkeep(dt, engine, held, still, filling)
        if broken and not (POWER and pm % 2 == 1) then for _, r in rams do r:ask(0, 1) end end
        l = fuel
        value:set(math.max(fuel, 0.5))
    end
end
rgcFuelSystem()

-- ======================================================================
-- The Z bar (tools/coupler_988.py, 2026-12-24, the kit loader's): the coupler_mount's level turn set to the lift
-- ram's command, last in the tick, so the coupler keeps its attitude on the front frame through a lift.
-- ======================================================================
local zbarLevel = machine.axis("coupler_mount.level")
local zbarLift = machine.ram("boom_ram")
local zbarInner = step
function step(dt: number)
    zbarInner(dt)
    zbarLevel:set(zbarLift:command())
end
