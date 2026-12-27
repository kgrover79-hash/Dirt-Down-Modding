# real.py generated.luau : world part only, for host.exe
import sys,re
f=sys.argv[1]; t=open(f,encoding='utf-8').read()
a=t.index('local render, rgcFuelScreen\ndo\n'); b=re.search(r'\nend\n(for a=-12|local (HIST|worst))',t).start()
t=t[:a]+'EXP={terrain=terrain,loader=loader,machine=machine,hull=hull,tune=tune} __boot() local render=__render local PG,BG,KBT,TOP=0,0,0,{}\n'+t[b+5:]
x='  render(1/FPS)\n  __C()\n'; assert t.count(x)==1
t=t.replace(x,'  render(1/FPS) N,NM,PG,BG,KBT=__counts() KMAX=math.max(KMAX or 0,KBT) if LIVE and f%1200==1 then rt.insert(LIVE,__live()//1) end if f>200 then rt.insert(TOP,{N+NM,f,N,NM,PG,BG,KBT}) end\n').replace('collectgarbage("collect") KB=gcinfo()','')
t+='\ndo rt.sort(TOP,function(a,b) return a[1]>b[1] end) local s={} for i=1,6 do local e=TOP[i] s[i]=rs.format("%d@f%d=%d+%d(%dp %db)",e[1],e[2],e[3],e[4],e[5],e[6]) end local o1,o2=0,0 for _,e in TOP do if e[1]>1500 then o1+=1 end if e[1]>2000 then o2+=1 end end print("REAL top "..rt.concat(s," ").." | >1500:"..o1.." >2000:"..o2.." of "..#TOP.." heap "..KMAX//1 .."KB") end'
if len(sys.argv)>2: t='LIVE={} '+t+' print("LIVE KB "..rt.concat(LIVE," "))'
open(f.replace('.luau','.world'),'w',encoding='utf-8',newline='\n').write(t)
