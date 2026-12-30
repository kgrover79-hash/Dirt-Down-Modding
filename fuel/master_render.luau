
-- ======================================================================
-- RGC fuel system (rgc_tanks_patch v2): the host's bill for fuel bought, the RGC fuel log, and the driver's gauge.
-- ======================================================================
function rgcFuelScreen()   -- its own function: Luau allows 200 locals in one
    -- the litres in the tank: a [[value]] holds 1000 at most, so fuel_l counts units of UNIT litres
    local UNIT = @UNIT@
    local tankRaw = machine.value("fuel_l")
    local tankValue = {}
    function tankValue.get(_self: any): number return tankRaw:get() * UNIT end
    local LABEL = "@LABEL@"
    local TRUCKS = true
    local body, value = machine.body("@BODY@"), tankValue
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
            if w < up_w - 8 then cost, jobs = cost + math.floor(tune.parts_price * (math.min(100, up_w) - w) / 100 + 0.5), jobs + 1 end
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
