local motor=machine.voice("motor")
local joints={"raise","crowd","curl","swing0","swing1","swing2","swing3","swing4"}
local previous={}
local load=0
function render(dt)
    if dt<=0 then return end
    local effort=math.abs(machine.drive_load())
    -- A parked arm carries weight even with its valves closed.
    for _,j in joints do
        local angle=machine.joint(j)
        local speed=math.abs(angle-(previous[j] or angle))/dt
        previous[j]=angle
        local moving=math.clamp((speed-.08)/.8,0,1)
        effort=math.max(effort,moving*math.abs(machine.joint_load(j)))
    end
    if machine.rpm()<480 then load=0 motor:load(0) return end
    local k=if effort>load then 9.6 else 6.0
    load+=(math.clamp(effort,0,1)-load)*(1-math.exp(-k*dt))
    motor:load(load)
end

