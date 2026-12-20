-- Komatsu PC900LC-11. All angular speeds are degrees per second.
local RAISE, CROWD, CURL = 14, 25, 46
local CARRY_PITCH = -170
-- v11: swing as the Volvo's: tops out at 0.75 of the 40.8 deg/s (about 31 deg/s), a progressive stick (small
-- movements swing slowly) and a heavier start (full speed in about 1.3 s instead of 0.6 s).
local SWING_MAX, SWING_CURVE, SWING_RISE = 0.75, 1.8, 0.6
local grade = machine.grade("grade")
local lifts = machine.ram("raise_ram")
local arm = machine.ram("crowd_ram")
local bucket = machine.ram("curl_ram")
local rocker = machine.ram("link_ram")
local swing = {}
for i=0,0,-1 do   -- one swing ram (2026-12-20 build: the hinge turns for ever)
    local id = "swing"..i
    table.insert(swing, {id=id, motor=machine.ram(id.."_ram")})
end

-- Two circle intersections give the outboard knee of the bucket linkage.
local function bearing(c)
    local t = math.rad(42-c)
    local x = -.06*math.cos(t)-.64*math.sin(t)+.61
    local y = -.06*math.sin(t)+.64*math.cos(t)-.07
    local d2 = x*x+y*y
    local u = (.1881+d2)/(2*d2)
    local v = math.sqrt(math.max(0,.8281/d2-u*u))
    return math.deg(math.atan2(y*u+x*v,x*u-y*v))
end
local zero = bearing(0)
local function lever(name)
    local x=machine.lever(name)
    return math.sign(x)*math.clamp((math.abs(x)-.065)/.935,0,1)
end
local function approach(q,x,dt,rise,fall)
    local slowing = q*x<0 or math.abs(q)>math.abs(x)
    local accel = if slowing then fall else rise
    return q+math.clamp(x-q,-accel*dt,accel*dt)
end
local function stop(v,x,lo,hi,rate)
    local room=if v>0 then hi-x else x-lo
    if room<=.015 then return 0 end
    return math.clamp(v,-1,1)*math.clamp(room/(rate*.105),0,1)
end
local u,v,w,yaw = 0,0,0,0
local level = false
-- Carry is opt-in. Keep a load level in the frame as the front opens.
local carry = false
local reached = false
local holdPitch = nil
local previous = nil
local function idle()
    u,v,w,yaw=0,0,0,0
    level=false
    carry=false
    reached=false
    holdPitch=nil
    previous=nil
    lifts:ask(0) arm:ask(0) bucket:ask(0) rocker:ask(0)
    for _,s in swing do s.motor:ask(0) end
end
function step(dt)
    if dt<=0 then return end
    if not machine.occupied() or machine.rpm()<480 then idle() return end
    dt=math.min(.1,dt)
    -- The native swing brake catches the actual resting angle only at
    -- zero demand. Cut flow at neutral, with no return-to-angle command.
    local a,b,c=machine.joint("raise"),machine.joint("crowd"),machine.joint("curl")
    local pitch=a-b-c
    -- A rolled-back scoop usually carries a load. Ease the swing even
    -- without assist. Keep the full rate for the empty return.
    local rolled=math.clamp((-pitch-128)/28,0,1)
    local handling=if carry then 1 else rolled
    local slew=lever("slew")
    local demand=math.sign(slew)*math.abs(slew)^SWING_CURVE*SWING_MAX*(1-.28*handling)
    if demand==0 or demand*yaw<0 then
        yaw=0
    else
        yaw=approach(yaw,demand,dt,SWING_RISE*(1-.33*handling),3.15)
    end
    local left=yaw
    for _,s in swing do
        local share=0
        if left~=0 then
            local room=1e9   -- no stop on a turning hinge
            -- Finish the hand-off cleanly so a nearly closed valve cannot
            -- keep the brake released. Leave two degrees beyond the taper.
            if room>.10 then
                share=left*math.min(1,room/6)
                if math.abs(share)<.001 then share=0 end
            end
        end
        s.motor:ask(share)
        left-=share
    end
    local x,z,t=lever("lift"),lever("reach"),lever("tilt")
    if machine.pressed("plane") then
        local wasCarrying=carry
        carry=false
        level=not level
        holdPitch=nil
        machine.toast(if wasCarrying then "Leveling on. Carry off" elseif level then "Bucket leveling on" else "Bucket leveling off")
    end
    if machine.pressed("carry") then
        carry=not carry
        level=false
        holdPitch=nil
        if carry then grade:let_go() end
        machine.toast(if carry then "Carry on" else "Carry off")
    end
    if t~=0 then
        if (level or carry or holdPitch~=nil) and t*w<0 then w=0 end
        level=false
        carry=false
    end
    if x~=0 or t~=0 then grade:let_go() end
    local active=grade:engaged() and x==0 and t==0
    if active then carry=false end
    if active and holdPitch==nil then holdPitch=pitch end
    if not active then holdPitch=nil end
    -- Crowd feed-forward holds wrist height. The grade signal removes drift at the lip.
    local span=3.7*math.cos(math.rad(-42+a-b))
    local reach=8.4*math.cos(math.rad(16+a))+span
    if active then
        z*=.50
    else
        local gain=if carry then .82 else 1-.12*rolled
        if carry then
            -- If the wrist lags, let it recover before opening the arm
            -- farther. Never resist movement that helps correct the pitch.
            local achievable=math.max(CARRY_PITCH,a-b-165)
            local miss=pitch-achievable
            if miss*(x*RAISE-z*CROWD)>0 then
                gain*=math.clamp((8-math.abs(miss))/7,0,1)
            end
        end
        x*=gain
        z*=gain
    end
    v=approach(v,z,dt,3.15,9.0)
    local crowd=stop(v,b,-29,82,CROWD)
    if active then
        local err=grade:error()
        local corr=math.sign(err)*math.max(0,math.abs(err)-.004)
        local demand=math.deg(4.0*corr)+span*crowd*CROWD
        x=math.clamp(demand/(math.max(reach,2.8)*RAISE),-.69,.69)
    end
    u=approach(u,x,dt,if active then 7 else 3.0,9.0)
    local boom=stop(u,a,-51,45,RAISE)
    if carry then
        -- Ease approaching the end of the wrist stroke. Allow lift and
        -- crowd together whenever their net rotation stays inside the arc.
        local open=boom*RAISE-crowd*CROWD
        if open>0 then
            local limit=math.max(0,2-(a-b))/.32
            local scale=math.min(1,limit/open)
            boom*=scale
            crowd*=scale
            if not reached and a-b>.5 then
                machine.toast("Carry limit. U for full reach")
                reached=true
            end
        end
    end
    if not carry or a-b<0 then reached=false end
    if level or active or carry then
        local target=if level then -108 elseif carry then math.max(CARRY_PITCH,a-b-165) else holdPitch or pitch
        local cap=if carry then 1 else .77
        t=math.clamp((boom*RAISE-crowd*CROWD+5.4*(pitch-target))/CURL,-cap,cap)
    end
    w=approach(w,t,dt,if level or active or carry then 8.0 else 3.85,if level or active or carry then 9.25 else 10.0)
    -- Carry already eases toward its reachable target. Avoid tapering twice.
    if math.abs(boom)<.0005 then boom=0 end
    if math.abs(crowd)<.0005 then crowd=0 end
    local curl=if carry then math.clamp(w,math.min(0,-5-c)/(dt*CURL),math.max(0,165-c)/(dt*CURL)) else stop(w,c,-5,165,CURL)
    local rate=if previous then math.clamp((c-previous)/dt,-55,55) else 0
    previous=c
    local now=bearing(c)
    local ahead=(now-bearing(c+dt*rate))/dt
    local error=zero-now-machine.joint("link")
    -- Suppress sensor noise in the follower and automatic pitch hold at rest.
    local follower=math.clamp((ahead+math.min(37,.85/dt)*error)/155,-1,1)
    if math.abs(error)<.035 and math.abs(rate)<.12 then follower=0 end
    if boom==0 and crowd==0 and math.abs(curl)<.0015 then curl=0 end
    rocker:ask(follower)
    lifts:ask(boom)
    arm:ask(crowd)
    bucket:ask(curl)
end

-- ======================================================================
-- Boom float and the travel parking brake (float_park.py, 2026-12-20 build), wrapped round the step above.
-- Float: the seat's Float toggle (N, pad B), latched until pressed again. While it is on, boom down lowers
-- the boom, stick and bucket on their own weight with no down pressure (the ram's float position), metered
-- to the lever's speed in the air; boom up and a released lever work as usual.
-- Parking brake: the travel brake comes on by itself once both travel levers have rested a moment, and
-- while the engine is off, as a real excavator's spring brake does with no drive pressure; it lets go the
-- tick a travel lever moves.
-- ======================================================================
local FP_BOOM = "raise_ram"
local FP_HOLD = "grade"
local FP_PARK_S = 0.3     -- s both travel levers rest before the brake comes on
local FP_DEAD = 0.04      -- travel lever share counted as rest
local fpBoom: any = nil
local fpHold: any = nil
local fpPark: any = nil
local fpRest = 0.0
local fpWas = false
local fpMeter = false
local FP_BOOM_JOINT = "raise"
local FP_METER_OUT = 0.5  -- metering lets go once the boom lowers slower than this share of the lever's speed
local FP_GROUND = 0.4     -- touching, float once the cylinder holds under this share of its load in the air
local FP_PUSH = 1.6       -- or once it pushes over this share of it (the load reads either way)
local FP_SINK = 1.5       -- touching and floating, meter again only if it sinks this much faster than asked
local fpAir: number? = nil -- the cylinder's load while lowering in the air: the arm's own weight
local fpMeterT = 0.0      -- s metering so far
local fpStep = step
function step(dt)
    fpStep(dt)
    if fpBoom == nil then
        local ok, r = pcall(machine.ram, FP_BOOM)
        fpBoom = if ok then r else false
        local okh, h = pcall(machine.grade, FP_HOLD)
        fpHold = if okh then h else false
        local okp, p = pcall(machine.value, "park")
        fpPark = if okp then p else false
    end

    -- v2 (user, 2026-12-20): float stays on until toggled off. In float, boom up raises as usual and no boom
    -- lever holds (both left to the script above); boom down lowers on the arm's own weight alone, never
    -- pushing down: the valve floats, and only while the boom would fall faster than the lever asks does
    -- the ram meter it to that speed, so it comes down smoothly and stops pushing the tick it meets
    -- the ground or slows.
    local floating = machine.lever("float") > 0
    local lift = machine.lever("lift")
    if floating and fpBoom and lift < -FP_DEAD then
        if fpHold then fpHold:let_go() end
        local speed = machine.joint_speed(FP_BOOM_JOINT)    -- deg/s, negative lowering
        local target = lift * fpBoom:rate()                   -- the lowering speed the lever asks
        -- v3: the bucket touching the dirt no longer floats it at once (it dropped the last bit): metering goes
        -- on until the ground carries most of the arm, read off the cylinder's load against what it held in
        -- the air, or the cylinder starts to push, or the ground slows the boom.
        local load = machine.joint_load(FP_BOOM_JOINT)       -- 0..1 of the relief, either way
        local touching = machine.cut_force() > 0
        if fpMeter then
            fpMeterT += dt
            -- the load reads the last tick's, so skip the metering's first moments, which still read the float
            if not touching and fpMeterT > 0.1 then
                fpAir = if fpAir then fpAir + (load - fpAir) * math.min(1, dt * 5) else load
            end
            local carried = touching and fpAir ~= nil and fpAir > 0.001
                and (load < FP_GROUND * fpAir or load > FP_PUSH * fpAir)
            if carried or speed > FP_METER_OUT * target then fpMeter = false end   -- the ground has it: float
        elseif speed < (if touching then FP_SINK else 1) * target then
            fpMeter = true                                    -- falling faster than asked: meter it
            fpMeterT = 0
        end
        if fpMeter then fpBoom:ask(lift, 1) else fpBoom:float() end
    else
        fpMeter = false
        fpAir = nil
    end
    if floating ~= fpWas then
        fpWas = floating
        machine.toast(if floating then "Boom float on" else "Boom float off")
    end

    if fpPark then
        local moving = math.abs(machine.lever("track_l")) > FP_DEAD or math.abs(machine.lever("track_r")) > FP_DEAD
        if moving then fpRest = 0 else fpRest += dt end
        fpPark:set(if (fpRest >= FP_PARK_S or not machine.running()) then 1 else 0)
    end
end
