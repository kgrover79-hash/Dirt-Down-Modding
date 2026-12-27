local function H(kind,n) return setmetatable({},{__index=function(t,k) local f=__b("H."..kind,true,n,k) rawset(t,k,f) return f end}) end
local function mod(name,own) local c=own or {} setmetatable(c,{__index=function(t,k) local f=__b(name.."."..k) rawset(t,k,f) return f end}) return setmetatable({},{__index=c}) end
local h={} for _,k in {"part","voice","ram","belt","intake","jaw","shaker","axis","grade","value","body"} do h[k]=function(n) return H(k,n or "x") end end
local hd=H("hands","x") h.hands=function() return hd end h.engine_voice=function() return H("voice","e") end
machine=mod("machine",h) loader=mod("loader") world=mod("world") store={get=__b("store.get"),set=__b("store.set")}
terrain=mod("terrain")
