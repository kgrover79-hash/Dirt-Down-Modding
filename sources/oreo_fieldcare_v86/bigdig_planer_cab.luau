-- Big Dig Cold Planer: the dashboard (cab script, only on the game whose eye is in this cab).
--   Four dials, left to right: travel speed (0 to 90 m/min), depth of cut (0 to 35 cm), conveyor belt speed (0 to
--   10 m/s), engine revs (0 to 2200 rpm); each needle sweeps from lower left (nothing) round to lower right (full).
--   Four indicators under them, lit or dark: milling (green), grade lock (blue), transport mode (amber), conveyor full
--   or running ahead of it (red).
local SWEEP = 120
local NEEDLES = { machine.part("dash_needle_1"), machine.part("dash_needle_2"), machine.part("dash_needle_3"), machine.part("dash_needle_4") }
local LIGHTS = { machine.part("dash_ind_1"), machine.part("dash_ind_2"), machine.part("dash_ind_3"), machine.part("dash_ind_4") }
local shown = { 0, 0, 0, 0 }

local function frac(x: number, full: number): number
    return math.clamp(x / full, 0, 1)
end

local gradeOn, dashBelt = machine.value("cruise_on"), machine.value("dash_belt")
function cab(dt, fresh)
    local values = {
        frac(math.abs(machine.forward_speed()) * 60, 90),
        frac(-machine.joint("drum_lift"), 0.35),
        frac(dashBelt:get() % 20, 10),
        frac(machine.rpm(), 2200),
    }
    for i, p in NEEDLES do
        if fresh then
            shown[i] = values[i]
        else
            shown[i] += (values[i] - shown[i]) * math.min(1, dt * 6)
        end
        p:turn(SWEEP - 2 * SWEEP * shown[i])
    end
    local hands = machine.hands()
    local function lever(name: string): boolean
        if hands == nil then return false end
        local ok, v = pcall(hands.lever, hands, name)
        return ok and v >= 0.5
    end
    local lit = {
        machine.running() and dashBelt:get() > 35,
        gradeOn:get() < -0.5 or gradeOn:get() > 1.5,                -- v61: the grade hold's, or G's
        lever("transport_mode"),
        dashBelt:get() % 40 > 15,
    }
    for i, p in LIGHTS do
        p:turn(if lit[i] then 180 else 0)
    end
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
    local POWER = true
    local function work(): number
        local v = math.abs(machine.forward_speed())
        local cut = if machine.value("dash_belt"):get() > 35 then 0.15 + 3 * math.max(0, -machine.joint("drum_lift")) * math.min(v, 1) * 3.8 else 0
        return math.clamp(math.max(machine.pump_load(), cut + math.abs(machine.value("pedal"):get()) * v / 0.9), 0, 1)
    end
    local LABEL, PART = "Cold Planer", "Drum teeth"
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
            local pos = machine.body("hull"):position()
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
