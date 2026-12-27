# gen.py <mod> <script.luau> <step|render|cab> <diag 0/1> -> x.world
import sys,tomllib,glob,os
mod,scr,kind,diag=[a.strip() for a in sys.argv[1:5]]; tune=None; item=''
for f in glob.glob(mod+'/*.toml'):
    try: t=tomllib.load(open(f,'rb'))
    except Exception: continue
    if scr in t.get('scripts',{}).values(): tune={k:(v['value'] if isinstance(v,dict) else v) for k,v in t.get('tune',{}).items()}; item=os.path.basename(f)[:-5]; break
q=lambda v:('true' if v is True else 'false' if v is False else repr(v) if isinstance(v,(int,float)) else '"%s"'%v)
tl='{'+','.join('["%s"]=%s'%(k,q(v)) for k,v in tune.items() if isinstance(v,(int,float,str,bool)))+'}'
out='%s__%s_%s.world'%(item,scr[:-5],diag)
W='''local rs,rt=string,table local F=0 local T=0
local function hs(s) local h=0 for i=1,#s do h=(h*31+rs.byte(s,i))%%1000 end return h end
local function vary(k,n) local p=hs(k..tostring(n)) return math.sin(T*(.3+p/700)+p) end
local tune=%s local FUEL=1 local VAL={} local STORE={} local X,Z,A=100,200,0
local function vec(x,y,z) return {x=x,y=y,z=z} end
local M={running=function() return F%%3600>100 end,rpm=function() return 1300+600*vary("rpm","") end,occupied=function() return F%%5000<4600 end,time=function() return T end,
 load=function() return .5+.5*vary("load","") end,pump_load=function() return .5+.5*vary("pl","") end,drive_load=function() return .5+.5*vary("dl","") end,
 forward_speed=function() return 2*vary("fs","") end,speed=function() return math.abs(2*vary("fs","")) end,top_speed=function() return 5 end,
 track_speed=function() return 2*vary("fs",""),2*vary("fs2","") end,stream_held=function() return false end,is_copy=function() return false end,
 lever=function(n) local v=vary("lv",n)*1.6 return math.clamp(v,-1,1) end,pressed=function(n) return hs(n)%%97==F%%97 end,joint=function(n) return 20*vary("j",n) end,
 joint_range=function() return -30,30 end,impacts=function() return {} end,latch=function() return false end,stick=function(n) return hs(n)%%4+1,(hs(n)%%2)*2-1 end,stalled=function() return false end,cut_force=function() return 40000*(1+vary("cf","")) end}
local machine=setmetatable(M,{__index=function(t,k) return function(n) return vary(k,n) end end})
local HM={hands={lever=function(n,m) return M.lever(m or n) end,travel=function() return vary('tl',''),vary('tr','') end,brake=function() return F%%700>600 and 1 or 0 end,pedals=function() return vary('p1',''),vary('p2',''),0 end},
 body={position=function() return vec(X,31,Z) end,up=function() return vec(.05*vary("u",""),1,0) end,forward=function() return vec(math.sin(A),.05*vary("p",""),math.cos(A)) end,right=function() return vec(-math.cos(A),0,math.sin(A)) end,velocity=function() return vec(vary("v",""),0,1) end,height=function() return 1.6 end,spin=function() return vec(vary('w1',''),vary('w2',''),0) end,angular_velocity=function() return vec(vary('w1',''),vary('w2',''),0) end,contacts=function() local l={} for i=1,6 do l[i]={against='ground',material=({'gravel','dirt','clay','concrete','rock','topsoil'})[i],force=9000*i,cap=5000,yielded=i%%2==0,depth=.1,holds=4000,impulse=5,normal=vec(0,1,0),point=vec(X,30,Z),position=vec(X,30,Z),speed=1,strength=4000} end return l end,mass=function() return 40000 end,},
 belt={},
 value={}}
for _,k in {'intake','belt','jaw','shaker'} do HM[k]=setmetatable({},{__index=function(_,m) return nil end}) end
local Hh=setmetatable({},{__index=function(_,kind) return function(n) return setmetatable({},{__index=function(_,m)
  if kind=="value" then if m=="get" then return function() if n=="fuel_l" then return math.max(0,FUEL) end if n=="upkeep" then return VAL[n] or (math.floor((F//600*7)%%100)*10+.25+.09*((F//40)%%100))*(F%%4000<2000 and 1 or -1) end return VAL[n] or 0 end elseif m=="set" then return function(v) assert(type(v)=="number" and v==v,"set "..n) if n~="upkeep" and n~="fuel_l" then VAL[n]=v end end end end
  if HM[kind] and HM[kind][m] then return HM[kind][m] end
  return function(a) if m=="engaged" or m=="locked" then return F%%900>400 end return vary(kind..m,n) end end}) end end})
local ME="delivered_%s"
local loader=setmetatable({log=function() end,is_host=function() return true end,controlled=function() return ME end,player_pos=function() return vec(X,31,Z) end,session=function() return {online=true,host=true,player=0} end,
 key_pressed=function() return F%%1500==700 end,fuel_key=function() return F%%2000>1700 end,fuel_stall=function() return F%%3000>2800 end,get=function(k) return STORE[k] end,set=function(k,v) STORE[k]=v end,rgc_note=function() return true end,tracked_jaw_fuel=function() return true end},{__index=function(_,k) return function() return nil end end})
local list={} for i=1,14 do list[i]={name=(i%%3==0 and "forward_station_"..i or "machine_"..i),position=vec(X+i*7,30,Z+i*3)} end
local world=setmetatable({nearest=function(p,n) if n==nil then return {name=ME,position=vec(X,31,Z)},1 end if F%%2400>1600 then return {name=n,position=vec(X,31,Z)},4 end return {name=n,position=vec(X,31,Z)},60 end,machines=function() return list end,add_money=function() return true end},{__index=function(_,k) return function() return nil end end})
STORE["rgc_fuel|trucks"]="1,2,3"
local store={get=function(m,k) if k=="trucks" then return "1,2,3" end if rs.sub(k,1,4)=="trk/" then return rs.format("%%.1f,31.0,%%.1f,900,%%d",X+3,Z+2,F//60) end return STORE[m.."|"..k] end,set=function(m,k,v) STORE[m.."|"..k]=v end}
local terrain=setmetatable({height=function(x,z) return 30+.1*math.sin(x) end,material=function() return "dirt",1 end,fill=function(x,z,r,d) return d*.05 end,dig=function(x,z,r,d) return d*.05 end},{__index=function() return function() return 0 end end})
EXP={machine=machine,H=Hh,loader=loader,world=world,store=store,terrain=terrain,tune=tune,rgc_diagnostics={panel=function() return true end,fuel=function() return true end,hint=function() return true end,note=function() return true end,ini=function() return nil end}}
__boot()
local top,over,kmax,lim={},0,0,%d
for f=1,60*60 do F=f T=f/60 A=.3*math.sin(T*.2) X+=math.sin(A)*.02 Z+=math.cos(A)*.02
 FUEL=tune.tank_l and math.min(tune.tank_l,1000)*(.5+.55*math.sin(T*.13)) or 500
 __render(1/60,f==1 or f%%2700==0) local a,b,p,g,k=__counts() kmax=math.max(kmax,k) if f>3 then rt.insert(top,{a+b,f,a,b,p}) if a+b>lim then over+=1 end end end
rt.sort(top,function(a,b) return a[1]>b[1] end) local e=top[1] local mc=0 for _,x in top do mc=math.max(mc,x[3]) end
print(rs.format("REAL %%d f%%d calls %%d mem %%d (%%dp) | most calls %%d | over %%d | heap %%d",e[1],e[2],e[3],e[4],e[5],mc,over,kmax))
'''%(tl,item,10000 if kind=='step' else 2000)
open(out,'w',encoding='utf-8',newline='\n').write(W)
p=open('pre.luau').read()
if diag=='1': p+='\nrgc_diagnostics=mod("rgc_diagnostics")\n'
open('pre%s.luau'%diag,'w',newline='\n').write(p); print(out)
