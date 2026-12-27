
    -- Sent back to the station, a machine keeps the fuel it had: the game clears every [[value]] then and starts this script
    -- afresh, so the litres are also kept in the loader's store by the machine's own name, by whichever game runs it.
    local ITEM = "@ITEM@"
    local kept_wait, kept_last, back_s = 0, -1, 0
    local function own_name(): string?
        if world == nil or world.nearest == nil then return nil end
        local ok, t, d = pcall(world.nearest, body:position(), ITEM)
        if not ok or type(t) ~= "table" or type(d) ~= "number" or d > 3 then return nil end
        return t.name
    end
    local function keep_fuel(dt: number)
        if store == nil or store.get == nil or store.set == nil then return end
        if back_s > 0 then
            -- just stood again: until the site knows where it stands now, nothing is written over the litres kept
            back_s -= dt
            local name = own_name()
            if name == nil then return end
            back_s = 0
            local ok, v = pcall(store.get, "bigdig_fuel", "kept/" .. name)
            local litres = if ok then tonumber(v) else nil
            if litres ~= nil and litres > (l :: number) then
                l = math.min(litres, tune.tank_l)
                value:set(l :: number)
                log(string.format("sent back with the fuel it had, %.1f L", l :: number))
            end
            return
        end
        kept_wait -= dt
        if kept_wait > 0 or math.abs((l :: number) - kept_last) < 0.5 then return end
        kept_wait = 1
        local name = own_name()
        if name ~= nil and pcall(store.set, "bigdig_fuel", "kept/" .. name, math.floor((l :: number) * 10 + 0.5) / 10) then
            kept_last = l :: number
        end
    end
