import re,sys,tomllib
src,out,fps,heading,ang=sys.argv[1],sys.argv[2],float(sys.argv[3]),0,float(sys.argv[4])
grooves=sys.argv[5]; secs=sys.argv[6]
fuel='fuel' in src or src.endswith('_f.luau')
M=(r"C:/AI Work/mods_pack15/bigdig_fuel_pack" if fuel else r"C:/AI Work/mods_groove1/concrete_paver")+"/concrete_paver.toml"
t=tomllib.load(open(M,'rb'))
tune={k:(v['value'] if isinstance(v,dict) else v) for k,v in t['tune'].items()}
s=open(src,encoding='utf-8').read()
s=s.replace('--!strict','')
L=[]
for l in s.split('\n'):
    code=l.split('--')[0]
    # function headers and loops: count one
    l=re.sub(r'(\bfunction\b\s*[\w.:]*\s*\([^()]*\)(?:\s*:\s*(?:\([^)]*\)|[\w?]+))?)(?=\s|$)',r'\1 __C()',code) if 'function' in code else code
    l=re.sub(r'^(\s*(?:for|while)\b.*?\bdo\b)',r'\1 __C()',l)
    L.append(l)
s='\n'.join(L)
s=s.replace('(number) -> () = function(_dt: number) __C() end','(number) -> () = function(_dt: number) end')
pre='''
local N,NM,KB=0,0,gcinfo()
local function __C() N+=1 local g=gcinfo() if g>KB then NM+=(g-KB)*16 end KB=g end
local RM,rs,rt=math,string,table
local function wrap(lib) local o={} for k,v in lib do if type(v)=="function" then o[k]=function(...) __C() return v(...) end else o[k]=v end end return o end
local math,string,table=wrap(RM),wrap(rs),wrap(rt)
local rp=pcall
local function pcall(f,...) __C() return rp(f,...) end
local FPS,ANG=%f,RM.rad(%f)
local px,pz=100.13,200.21
local speed=0
local H,MAT={},{}
local C=0.25
local function kk(x,z) return RM.floor(x/C)*1000003+RM.floor(z/C) end
local function gh(x,z) return H[kk(x,z)] or 30 end
local edits={fill=0,dig=0,m3=0}
local pend={}
local function edit(x,z,r,d,id) -- game: lands a moment later; cone-ish brush, 0.8 at the centre with neighbours
  rt.insert(pend,{x,z,r,d,id,now=0}) end
local FR=0
local terrain={height=function(x,z) __C() return gh(x,z) end,
 fill=function(x,z,r,d,id) __C() edits.fill+=1 rt.insert(pend,{x,z,d,id,FR+6}) return d*C*C end,
 dig=function(x,z,r,d) __C() edits.dig+=1 rt.insert(pend,{x,z,-d,nil,FR+6}) return d*C*C end,
 material=function(x,y,z) __C() local m=MAT[kk(x,z)] or 1 return (m==8 and "concrete" or "dirt"),m end}
local function land() local keep={} for _,e in pend do if FR>=e[5] then local k=kk(e[1],e[2]) H[k]=(H[k] or 30)+e[3]*0.8 if e[4] then MAT[k]=e[4] end else rt.insert(keep,e) end end pend=keep end
local LOGS={}
local loader={log=function(...) __C() rt.insert(LOGS,rt.concat({...}," ")) end,is_host=function() __C() return true end,session=function() __C() return {online=false,player=0} end}
local tune=%s
local world,store=nil,nil
local J={mould_lift=0,steer_mode=0,status=0,switch_a=0,switch_b=0,string_off=30}
J.switch_a=%d*4; J.switch_b=%d*4
local V=setmetatable({},{__index=function() return function() __C() return 0 end end})
local hull=setmetatable({position=function() __C() return {x=px,y=31.6,z=pz} end,up=function() __C() return {x=0,y=1,z=0} end,
 forward=function() __C() return {x=RM.sin(ANG),y=0,z=RM.cos(ANG)} end,right=function() __C() return {x=-RM.cos(ANG),y=0,z=RM.sin(ANG)} end,height=function() __C() return 31.6-gh(px,pz) end},{__index=V})
local val=%s
local machine=setmetatable({body=function() __C() return hull end,part=function() return V end,value=function(n) return {get=function() __C() return val[n] or 0 end,set=function() end} end,
 voice=function() return V end,engine_voice=function() return V end,running=function() __C() return true end,joint=function(n) __C() return J[n] or 0 end,forward_speed=function() __C() return speed end,
 speed=function() __C() return speed end,rpm=function() __C() return 1500 end,load=function() __C() return 0.4 end,drive_load=function() __C() return 0.3 end,track_speed=function() __C() return speed,speed end,
 is_copy=function() __C() return false end,stream_held=function() __C() return false end,driven=function() return true end,toast=function() error("step only") end},{__index=function(_,k) return function() __C() return 0 end end})
local render, rgcFuelScreen
do
''' % (float(sys.argv[3]),ang,'{'+','.join('["%s"]=%r'%(k,v) for k,v in tune.items() if isinstance(v,(int,float)) and not isinstance(v,bool))+'}',15,8 if grooves=='1' else 0,'{fuel_l=600}')
post='''
end
local worst,wn,sum,cnt,over,first=0,"",0,0,0,nil
local start=FPS*2
for f=1,FPS*%s do
  FR=f land()
  if f>start then speed=0.5 J.status=1*4 end
  if FPS>0 then px+=RM.sin(ANG)*speed/FPS pz+=RM.cos(ANG)*speed/FPS end
  collectgarbage("collect") KB=gcinfo() N,NM=0,0
  render(1/FPS)
  __C()
  local n=N+NM
  if f>start then sum+=n cnt+=1 if n>worst then worst=n wn=string.format("frame %%d (%%.1f m): %%d calls+loops, %%d memory",f,(f-start)/FPS*0.5,N,NM) end
   if n>2000 then over+=1 first=first or (f-start)/FPS*0.5 end end
end
-- slab check: cells wholly inside the paved strip
local L=(FPS*%s-start)/FPS*0.5
local good,bad,wrongmat,maxe=0,0,0,0
local sx,sz=px-RM.sin(ANG)*L,pz-RM.cos(ANG)*L
for a=6,L-3,0.25 do for b=-3.3,3.3,0.25 do
  local x=sx+RM.sin(ANG)*a+RM.cos(ANG)*b local z=sz+RM.cos(ANG)*a-RM.sin(ANG)*b
  local want=31.6-1.30-RM.abs(b)*0.015
  local e=RM.abs(gh(x,z)-want)
  if MAT[kk(x,z)]~=8 then wrongmat+=1 end
  if e<0.03 then good+=1 else bad+=1 end if e>maxe then maxe=e end
end end

do -- grooves: residual depth of the drawn (bilinear) ground along lines across the slab
 local fx,fz,rx,rz=RM.sin(ANG),RM.cos(ANG),RM.cos(ANG),-RM.sin(ANG)
 local function dep(a,b) local x,z=(sx+fx*a+rx*b)/C-0.5,(sz+fz*a+rz*b)/C-0.5 local i,j=RM.floor(x),RM.floor(z) local f,g=x-i,z-j
  local function w(p,q) local X,Z=(p+0.5)*C,(q+0.5)*C local B=(X-sx)*rx+(Z-sz)*rz return 31.6-1.30-RM.abs(B)*0.015-gh(X,Z) end
  return (w(i,j)*(1-f)*(1-g)+w(i+1,j)*f*(1-g)+w(i,j+1)*(1-f)*g+w(i+1,j+1)*f*g)*1000 end
 local peak={}
 for a=4,L-4,0.05 do local s,n=0,0 for b=-3,3,0.05 do s+=dep(a,b) n+=1 end rt.insert(peak,{a,s/n}) end
 local out={}
 for i=2,#peak-1 do local p=peak[i] if p[2]>8 and p[2]>=peak[i-1][2] and p[2]>peak[i+1][2] then
  local lo,hi=99,-99 for b=-3,3,0.02 do local d=dep(p[1],b) lo=RM.min(lo,d) hi=RM.max(hi,d) end
  rt.insert(out,string.format("at %%.2f m: mean %%.0f mm, %%.0f to %%.0f",p[1],p[2],lo,hi)) end end
 print("grooves: "..rt.concat(out,"; "))
end
print(string.format("avg %%.0f, worst %%d [%%s], over 2000: %%d frames, first at %%s m",sum/cnt,worst,wn,over,tostring(first)))
print(string.format("slab over %%.0f m: %%d ok, %%d off by >3 cm (max %%.3f), %%d not concrete; fills %%d digs %%d",L,good,bad,maxe,wrongmat,edits.fill,edits.dig))
print(LOGS[#LOGS])
''' % (secs,secs)
post=post.replace('J.status=1*4','val.kit_work=2')
open(out,'w',encoding='utf-8',newline='\n').write(pre+s+post)
