-- Big Dig scraper step script (tools/build_scraper.py).
-- Loading: the bowl fills by pushing; "Loading" shows while it is lowered past LOAD_DEG.
-- Unloading (v14): the eject lever works the tipping floor's ram through the value "tipcmd". It raises the floor only
-- with the apron open past APRON_OPEN, and lowers it whenever asked; the load pours over the front lip once the floor
-- stands past 2 degrees.
local LOAD_DEG = -2.0
local APRON_OPEN = 1.0
local tipcmd: any = nil
local mode = ""
local LOG = false         -- true for a test build: a status line to the game log every LOG_S while anything works
local LOG_S = 1.0
local logT = 0.0

function step(dt)
    if tipcmd == nil then
        tipcmd = machine.value("tipcmd")
    end
    local running = machine.running()
    local open = machine.joint("apron_slide") > APRON_OPEN
    local lever = machine.lever("eject")
    local tip = machine.joint("tip_pin")
    -- v20: hold the floor down: unless it is being tipped (or left tipped with the apron open), drive it onto its stop,
    -- so dirt under the bowl cannot lift it past the game's 2 degree pour.
    local ask = -1
    if lever < -0.05 then ask = lever
    elseif open and lever > 0.1 then ask = lever
    elseif open and tip >= 2 then ask = 0 end
    tipcmd:set(ask)
    local ejecting = running and (tip > 2 or (open and lever > 0.1))
    local lowered = running and not ejecting and machine.joint("lift") < LOAD_DEG
    if LOG then
        logT += dt
        local apron = machine.joint("apron_slide")
        if logT >= LOG_S and running and (lowered or ejecting or apron > 0.05 or tip > 0.5 or math.abs(lever) > 0.05) then
            logT = 0
            print(string.format("scraper lift %.1f deg load %.3f | apron %.2f m tip %.1f deg lever %.2f | %s%s | speed %.1f m/s cut %.0f kN",
                machine.joint("lift"), machine.joint_load("lift"), apron, tip, lever,
                if lowered then "LOADING" else "", if ejecting then "EJECTING" else "",
                machine.forward_speed(), machine.cut_force() / 1000))
        end
    end
    local now = if ejecting then "Ejecting" elseif lowered then "Loading" else ""
    if now ~= mode then
        if now ~= "" then machine.toast(now) elseif mode == "Loading" then machine.toast("Bowl up") end
        mode = now
    end
end
