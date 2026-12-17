-- Fuel gauge only: this machine had no cab script of its own.
function cab(dt, fresh) end

-- ======================================================================
-- Fuel gauge, added after the machine's own cab script above, which is unchanged: the
-- cab it defines last is wrapped here. With the mod loader's extended Luau on it shows,
-- at a forward station, the price to fill.
-- ======================================================================
local fuelCabBody = machine.body("hull")
local FUEL_C_EMPTY_DEG, FUEL_C_FULL_DEG = -88, 88
local fuelCheck = 0
local fuelNear = false

local function fuelCLitres(): number
    local s = (machine.joint("fuel_level") - FUEL_C_EMPTY_DEG) / (FUEL_C_FULL_DEG - FUEL_C_EMPTY_DEG)
    return math.clamp(s, 0, 1) * tune.tank_l
end

local function fuelGauge(dt: number, fresh: boolean)
    if loader == nil or loader.gauge == nil then return end
    local l = fuelCLitres()
    -- (the level itself is shown by the render script, in first and third person)
    if world == nil or world.nearest == nil or loader.show == nil then return end
    fuelCheck -= dt
    if fresh or fuelCheck <= 0 then
        fuelCheck = 0.5
        local ok, name, dist = pcall(world.nearest, fuelCabBody:position(), "forward_station")
        fuelNear = ok and name ~= nil and dist ~= nil and dist <= tune.station_m
    end
    if fuelNear and l < tune.tank_l - 0.5 then
        local cost = (tune.tank_l - l) * tune.price_per_l
        pcall(loader.show, "concrete_paver_fuel", string.format("Hold Refuel: $%.2f to fill", cost), 0.5)
    end
end

local fuelOriginalCab = cab
function cab(dt, fresh)
    fuelOriginalCab(dt, fresh)
    fuelGauge(dt, fresh)
end
