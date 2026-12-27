# lay.py src ang speed seed sour(0..9) secs creek(0/1) rough(0/1) bounce(0/1): layered ground, concrete takes only where the top layer is dug through
import subprocess,sys
src,ang,sp,seed,sour,secs,creek,rough,jit=sys.argv[1:10]; OUT='la_%s_%s.luau'%(src[:4],'_'.join(sys.argv[2:10]))
subprocess.check_call([sys.executable,'mk.py',src,OUT,'60',ang,'0',secs])
t=open(OUT,encoding='utf-8').read()
def o(a,b):
    global t
    assert t.count(a)==1,(t.count(a),a); t=t.replace(a,b)
R=int(rough)
o('local function gh(x,z) return H[kk(x,z)] or 30 end','''local YAW,PIT,ROL,HY=0,0,0,31.6
local function al(x,z) return (x-100.13)*RM.sin(ANG)+(z-200.21)*RM.cos(ANG) end
local function base(x,z) x=(x//C+.5)*C z=(z//C+.5)*C local a=al(x,z)
 local y=30+%d*(RM.sin(x*.9+%s)*.12+RM.sin(z*1.3+x*.4)*.10+RM.sin(a*.35)*.25)
 if %s==1 and a>14 and a%%40>14 and a%%40<20 then y-=2 end return y end
local function gh(x,z) return H[kk(x,z)] or base(x,z) end
local function sourc(k,x,z) return (k*7919)%%10<%s and al(x,z)>6 end
local THICK=function(k) return .05+((k*104729)%%60)/100 end
local THRU={}'''%(R,seed,creek,sour))
o('rt.insert(pend,{x,z,d,id,FR+6})','rt.insert(pend,{x,z,d,id,FR+6,r})'); o('rt.insert(pend,{x,z,-d,nil,FR+6})','rt.insert(pend,{x,z,-d,nil,FR+6,r})')
o('H[k]=(H[k] or 30)+e[3]*0.8 if e[4] then MAT[k]=e[4] end','''local s=sourc(k,e[1],e[2]) and not THRU[k]
 H[k]=(H[k] or base(e[1],e[2]))+e[3]*(e[6]<.2 and 1 or (s and e[4]) and .55 or .8)
 if s and H[k]<base(e[1],e[2])-THICK(k) then THRU[k]=true MAT[k]=1 s=false end
 if e[4] and not s then MAT[k]=e[4] end''')
o('local m=MAT[kk(x,z)] or 1 return (m==8 and "concrete" or "dirt"),m','local k=kk(x,z) local m=MAT[k] or (sourc(k,x,z) and 9 or 1) return (m==8 and "concrete" or m==9 and "gravel" or "dirt"),m')
if R:
    o('position=function() __C() return {x=px,y=31.6,z=pz} end','position=function() __C() return {x=px,y=HY,z=pz} end')
    o('up=function() __C() return {x=0,y=1,z=0} end','up=function() __C() return {x=-ROL,y=1,z=-PIT} end')
    o('{x=RM.sin(ANG),y=0,z=RM.cos(ANG)} end,right=function() __C() return {x=-RM.cos(ANG),y=0,z=RM.sin(ANG)}','{x=RM.sin(ANG+YAW),y=PIT,z=RM.cos(ANG+YAW)} end,right=function() __C() return {x=-RM.cos(ANG+YAW),y=ROL,z=RM.sin(ANG+YAW)}')
    o('return 31.6-gh(px,pz)','return HY-gh(px,pz)')
o('then speed=0.5 val.kit_work=2 end','then speed=%s val.kit_work=2 %s %s end'%(sp,('val.kit_mode=1 local w=f/60 YAW=.12*RM.sin(w*2.1)+.03*RM.sin(w*9) PIT=.2*RM.sin(w*1.7)+.06*RM.sin(w*7) ROL=.12*RM.sin(w*1.3)+.04*RM.sin(w*8.3) HY=31.6+.15*RM.sin(w*2.7) val.kit_slope=300*ROL' if R else ''),('J.mould_lift=.24+.03*RM.sin(f*.18)' if jit=='1' else '')))
t=t.replace('(f-start)/FPS*0.5','(f-start)/FPS*%s'%sp).replace('-start)/FPS*0.5','-start)/FPS*%s'%sp)
t=t.replace('  if f>start then sum+=n','  if f>start then local b=n//200 HIST[b]=(HIST[b] or 0)+1 EM=RM.max(EM,edits.fill+edits.dig-E0) end E0=edits.fill+edits.dig if f>start then sum+=n',1).replace('local worst,wn','local HIST,EM,E0={},0,0 local worst,wn',1)
t+='''\nlocal h="" for b=0,60 do if HIST[b] then h..=" "..b*200 ..":"..HIST[b] end end print("HIST"..h.." | edits/frame "..EM) local n,s,on=0,0,0 for _,l in LOGS do if l:find("never took") then n=l end if l:find("skipped %d+ cells") then s=l end if l:find("paving on") then on+=1 end end print("LAST "..tostring(n):gsub("concrete_paver %(host%): ","").." | "..tostring(s):sub(24,48).." | pour started "..on.." times") for _,l in LOGS do if l:find("error") then print(l) end end'''
open(OUT,'w',encoding='utf-8',newline='\n').write(t); print(OUT)
