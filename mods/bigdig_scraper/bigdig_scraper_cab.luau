-- Big Dig scraper cab script (tools/build_scraper.py, v33): the tachometer follows the engine's revs, the oil
-- pressure and water temperature gauges follow the engine, and the steering wheel turns with the hitch.
local function part(name): any
    local ok, p = pcall(machine.part, name)
    if ok then return p end
    return nil
end
local needle, oil, water, wheel = part("cab_tach"), part("cab_oil"), part("cab_water"), part("cab_wheel")
local AXIS = vector.create(-0.0062, 0.5432, -0.8396)        -- the dash's face, toward the driver, in the tractor's frame
local WHEEL_AXIS = vector.create(0.0000, 0.5283, -0.8491)  -- the steering column, toward the driver
local FULL_RPM = 2500                                -- the dial's full 270 degrees
local WHEEL_RATIO = 6                                -- wheel degrees per hitch degree: 480 each way, 2.7 turns lock to lock
local LEVER_DEG = 480                                -- if the hitch can't be read: the steer lever's full throw
local shown, oil_shown, warm, wheel_shown = 0, 0, 0, 0
local source = nil                                   -- how the wheel reads the steering, found on the first call

local function num(f, ...)
    local ok, v = pcall(f, ...)
    if ok and type(v) == "number" then return v end
    return nil
end

local function steer_deg(): number
    if source == nil then
        if num(machine.joint, "hitch.steer") ~= nil then source = "joint"
        elseif num(machine.lever, "steer") ~= nil then source = "lever"
        else source = "none" end
        if loader then loader.log("bigdig_scraper cab: the wheel follows the " .. source) end
    end
    if source == "joint" then return (num(machine.joint, "hitch.steer") or 0) * WHEEL_RATIO end
    if source == "lever" then return (num(machine.lever, "steer") or 0) * LEVER_DEG end
    return 0
end

function cab(dt, fresh)
    local rpm = num(machine.rpm) or 0
    local k = if fresh then 1 else math.min(1, dt * 8)
    if needle ~= nil then
        local want = math.clamp(rpm / FULL_RPM, 0, 1) * 270
        shown += (want - shown) * k
        needle:spin(-shown, AXIS)                    -- clockwise as the driver sees it
    end
    local running = rpm > 100
    if oil ~= nil then
        local want = if running then (0.25 + 0.55 * math.clamp(rpm / FULL_RPM, 0, 1)) * 270 else 0
        oil_shown += (want - oil_shown) * math.min(1, dt * 3)
        oil:spin(-oil_shown, AXIS)
    end
    if water ~= nil then
        if running then warm = math.min(1, warm + dt / 90) else warm = math.max(0, warm - dt / 600) end
        water:spin(-(0.15 + 0.50 * warm) * 270, AXIS)   -- climbs to two thirds over a minute and a half of running
    end
    if wheel ~= nil then
        local want = steer_deg()
        wheel_shown += (want - wheel_shown) * k
        wheel:spin(-wheel_shown, WHEEL_AXIS)         -- v33: the other way round (the owner saw it turn backward)
    end
end
