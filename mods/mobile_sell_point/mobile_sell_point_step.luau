-- Mobile Sell Point: sells the loose material dumped onto its deck.
-- The grains (loose dirt, gravel, sand...) that land on the deck or fall into the space over it are taken through the
-- crusher_rocks code mod's grains call, as the tracked jaw's hopper takes loose soil, and paid out with world.add_money
-- at the game's own price for each material (materials.toml `price`), times tune.pay. A dump is sold, with one note
-- on screen, once nothing more has come in for tune.quiet_s.

-- materials.toml's prices; the site's other names for the same ground (space_gravel, blue_ore, blue_ore_3) too
local PRICE = {
    sand = 30, gravel = 40, clay = 10, asphalt = 10, rock = 50, roadmix = 40, concrete = 10, duff = 10,
    topsoil = 10, moraine = 10, dirt = 10, quartz = 550, quartz_gravel = 550, rusty_ore = 200, blue_ore_2 = 600,
    rusty_ore_2 = 200, space_gravel = 550, blue_ore = 200, blue_ore_3 = 200, ice = 0, snow = 0,
}
local UNKNOWN_PRICE = 10

-- the space over the deck, in the hull's frame (+x left, +y up, +z forward): inside the curb, from the deck's top
-- to 4 m over it
local X0, Y0, Z0, X1, Y1, Z1 = -2.400, 0.050, -2.400, 2.400, 4.100, 2.400
local GRAINS_A_CALL = 8

local hull = machine.body("hull")
local slot: number? = nil
local slotWait = 0
local pending: { [string]: number } = {}
local pendingM3 = 0
local quiet = 0
local soldM3, soldCash = 0, 0
local lastSale = ""
local warned: { [string]: boolean } = {}

local function log(...)
    if tune.log >= 0.5 and loader ~= nil and loader.log ~= nil then
        pcall(loader.log, "mobile_sell_point:", ...)
    end
end

local function warnOnce(key: string, text: string)
    if warned[key] then return end
    warned[key] = true
    log(text)
    if loader ~= nil and loader.toast ~= nil then pcall(loader.toast, text) end
end

local function priceOf(name: string): number
    local p = PRICE[name]
    if p == nil then
        warnOnce("price:" .. name, "Sell point: no price known for " .. name .. ", paying " .. UNKNOWN_PRICE)
        return UNKNOWN_PRICE
    end
    return p
end

local function openSlot(dt: number)
    if slot ~= nil then return end
    slotWait -= dt
    if slotWait > 0 then return end
    slotWait = 1
    local p = hull:position()
    local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
    local ok, s = pcall(crusher_rocks.open, "sellpoint_" .. tostring(if okn and n then n else 0))
    if ok and s then
        slot = s
        log("crusher_rocks slot", s)
    end
end

-- what has fallen onto the deck since the last tick
local function take(): number
    local p, u, f = hull:position(), hull:up(), hull:forward()
    local got = 0
    for _ = 1, math.floor(tune.calls) do
        local ok, name, _, m3 = pcall(crusher_rocks.grains, slot, p.x, p.y, p.z, u.x, u.y, u.z, f.x, f.y, f.z,
            X0, Y0, Z0, X1, Y1, Z1, Y1, X0, Z0, X1, Z1, Y1, GRAINS_A_CALL)
        if not ok then
            warnOnce("grains", "Sell point: the crusher_rocks grains call refused: " .. tostring(name))
            return got
        end
        if not name or (m3 or 0) <= 0 then return got end
        pending[name] = (pending[name] or 0) + m3
        pendingM3 += m3
        got += m3
    end
    return got
end

local function money(n: number): string
    local s = tostring(math.floor(n + 0.5))
    local out = s:reverse():gsub("(%d%d%d)", "%1,"):reverse()
    if out:sub(1, 1) == "," then out = out:sub(2) end
    return "$" .. out
end

local function sell()
    local total, parts = 0, {}
    for name, m3 in pending do
        local cash = m3 * priceOf(name) * tune.pay
        total += cash
        if m3 >= 0.05 then table.insert(parts, string.format("%.1f m3 %s", m3, name)) end
    end
    local m3all = pendingM3
    pending, pendingM3 = {}, 0
    if m3all <= 0 then return end
    local bal = nil
    if world ~= nil and world.add_money ~= nil then
        local ok, b = pcall(world.add_money, total)
        if ok then bal = b else warnOnce("money", "Sell point: world.add_money refused: " .. tostring(b)) end
    else
        warnOnce("money", "Sell point: this loader has no world.add_money")
    end
    soldM3 += m3all
    soldCash += total
    lastSale = string.format("Sold %s for %s", table.concat(parts, ", "), money(total))
    if loader ~= nil and loader.toast ~= nil then pcall(loader.toast, lastSale) end
    log(lastSale, "balance", tostring(bal))
end

function step(dt)
    if crusher_rocks == nil or crusher_rocks.grains == nil or crusher_rocks.open == nil then
        warnOnce("mod", "Sell point: needs the tracked crusher's code mod (crusher_rocks) to take what is dumped")
        return
    end
    openSlot(dt)
    if slot == nil then return end
    if take() > 0 then quiet = 0 else quiet += dt end
    -- a trickle (the last grains settling off a dump) waits for the next dump rather than a sale of its own
    if pendingM3 >= 0.1 and (quiet >= tune.quiet_s or pendingM3 > 200) then sell() end
    if machine.occupied() and loader ~= nil and loader.show ~= nil then
        local now = if pendingM3 > 0 then string.format(", taking %.1f m3", pendingM3) else ""
        pcall(loader.show, "sellpoint", string.format("Sell point: sold %.1f m3 for %s this session%s",
            soldM3, money(soldCash), now))
    end
end
