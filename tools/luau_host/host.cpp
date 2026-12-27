// host.exe world.luau script.luau : world runs in state B; the script alone in state A, counted as the game does.
#include "lua.h"
#include "lualib.h"
#include "luacode.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <fstream>
#include <sstream>
static lua_State *A,*B; static bool on=false; static long calls=0; static double gross=0,total=0,peak=0,start_=0; static long pages=0,big=0;
static int hl[4000],hn[4000],hs[4000],hc=0; static bool tr=false;
static void note(size_t n){ int ln=0; lua_Debug d; for(int lv=0;lv<4;lv++){ if(!lua_getinfo(A,lv,"l",&d))break; if(d.currentline>0){ln=d.currentline;break;} } for(int i=0;i<hc;i++)if(hl[i]==ln&&hs[i]==(int)n){hn[i]++;return;} if(hc<4000){hl[hc]=ln;hs[hc]=n;hn[hc++]=1;} }
static void* al(void* ud,void* p,size_t o,size_t n){ if(ud){ total+=(double)n-(double)o; if(total>peak)peak=total; if(on&&n>o){gross+=n-o; if(n>1024&&tr)note(n); if(n>16000&&n<33000)pages++; else if(n>1024)big++;} } if(!n){free(p);return 0;} return realloc(p,n);}
static void intr(lua_State*,int gc){ if(on) calls++; }
static std::string rd(const char*f){std::ifstream i(f,std::ios::binary);std::stringstream s;s<<i.rdbuf();return s.str();}
static void load(lua_State*L,const char*name,const std::string&t){ size_t n; lua_CompileOptions o={}; o.optimizationLevel=1;o.debugLevel=1; char*b=luau_compile(t.c_str(),t.size(),&o,&n); if(luau_load(L,name,b,n,0)){printf("LOAD %s\n",lua_tostring(L,-1));exit(1);} free(b);}
static void copy(lua_State*f,int i,lua_State*t){ switch(lua_type(f,i)){case LUA_TNUMBER:lua_pushnumber(t,lua_tonumber(f,i));break;case LUA_TBOOLEAN:lua_pushboolean(t,lua_toboolean(f,i));break;case LUA_TSTRING:lua_pushstring(t,lua_tostring(f,i));break;case LUA_TVECTOR:{const float*v=lua_tovector(f,i);lua_createtable(t,0,3);lua_pushnumber(t,v[0]);lua_setfield(t,-2,"x");lua_pushnumber(t,v[1]);lua_setfield(t,-2,"y");lua_pushnumber(t,v[2]);lua_setfield(t,-2,"z");break;}
 case LUA_TTABLE:{ i=lua_absindex(f,i); { lua_rawgetfield(f,i,"x");lua_rawgetfield(f,i,"y");lua_rawgetfield(f,i,"z"); bool vv=getenv("VEC")&&lua_type(f,-1)==LUA_TNUMBER&&lua_type(f,-2)==LUA_TNUMBER&&lua_type(f,-3)==LUA_TNUMBER; float vx=lua_tonumber(f,-3),vy=lua_tonumber(f,-2),vz=lua_tonumber(f,-1); lua_pop(f,3); if(vv){lua_pushvector(t,vx,vy,vz);break;} } lua_createtable(t,0,3); int ti=lua_gettop(t); i=lua_absindex(f,i); lua_pushnil(f); while(lua_next(f,i)){ if(lua_type(f,-2)==LUA_TSTRING&&lua_type(f,-1)!=LUA_TFUNCTION){copy(f,-1,t);lua_setfield(t,ti,lua_tostring(f,-2));} else if(lua_type(f,-2)==LUA_TNUMBER){copy(f,-1,t);lua_rawseti(t,ti,(int)lua_tonumber(f,-2));} lua_pop(f,1);} break;}
 default:lua_pushnil(t);} }
// upvalues: ref in B, drop self?
static int bridge(lua_State*L){ int top=lua_gettop(L); int s=lua_toboolean(L,lua_upvalueindex(2)); int b=lua_gettop(B); lua_checkstack(B,20); lua_getref(B,lua_tointeger(L,lua_upvalueindex(1))); bool was=on; on=false; for(int i=1+s;i<=top;i++)copy(L,i,B); 
 if(lua_pcall(B,top-s,LUA_MULTRET,0)){printf("MOCK %s | arg count %d type %s\n%s",lua_tostring(B,-1),top-s,luaL_typename(L,1),lua_debugtrace(L));exit(1);} on=was; int r=lua_gettop(B)-b; for(int i=1;i<=r;i++)copy(B,b+i,L); lua_settop(B,b); return r;}
static int mk(lua_State*L){ // __b("a.b",self[,arg]) ; arg: call a.b(arg).get etc => path a.b then arg then field
 std::string p=luaL_checkstring(L,1); int self=lua_toboolean(L,2); int b=lua_gettop(B); lua_getglobal(B,"EXP"); size_t q=p.find('.'); lua_getfield(B,-1,p.substr(0,q).c_str()); lua_getfield(B,-1,p.substr(q+1).c_str());
 if(lua_isstring(L,3)){ lua_pushstring(B,lua_tostring(L,3)); if(lua_pcall(B,1,1,0)){printf("MK %s\n",lua_tostring(B,-1));exit(1);} lua_getfield(B,-1,luaL_checkstring(L,4)); }
 int ref=lua_ref(B,-1); lua_settop(B,b); lua_pushinteger(L,ref); lua_pushboolean(L,self); lua_pushcclosure(L,bridge,p.c_str()&&0?0:"b",2); return 1;}
static int noop(lua_State*L){lua_pushnumber(L,0);return 1;}
static int arref=0;
static int brender(lua_State*L){ double dt=luaL_checknumber(L,1); lua_getref(A,arref); lua_pushnumber(A,dt); lua_pushboolean(A,lua_toboolean(L,2)); hc=0;calls=0;gross=0;pages=big=0;start_=peak=total;on=true; int e=lua_pcall(A,2,0,0); on=false; if(tr&&(calls+gross/64)>atof(getenv("TRACE"))){printf("TRACE %.0f = %ld calls:",calls+gross/64,calls); for(int i=0;i<hc;i++)printf(" L%d %dx%dB;",hl[i],hn[i],hs[i]); printf("\n");} if(e){luaL_error(L,"render: %s",lua_tostring(A,-1));} return 0;}
static int live(lua_State*L){ lua_gc(A,LUA_GCCOLLECT,0); lua_pushnumber(L,total/1024); return 1;}
static int counts(lua_State*L){ const char*m=getenv("NETMEM"); lua_pushnumber(L,calls); lua_pushnumber(L,(int)((m?peak-start_:gross)/64)); lua_pushnumber(L,pages); lua_pushnumber(L,big); lua_pushnumber(L,total/1024); return 5;}
static int boot(lua_State*L){ // called from B once EXP is set
 extern const char*PRE; { static std::string pf; if(getenv("PREF")){pf=rd(getenv("PREF"));PRE=pf.c_str();} } load(A,"=pre",PRE); if(getenv("JUNK")){ char b[300]; snprintf(b,300,"local r=%d local function rnd(n) r=(r*1103515245+12345)%%2147483648 return r//65536%%n+1 end __keep={} for i=1,1500 do local t=table.create(rnd(60)) __keep[i]=t if rnd(3)==1 then __keep[rnd(i)]=0 end end",atoi(getenv("JUNK"))); load(A,"=junk",b); if(lua_pcall(A,0,0,0))printf("JUNK %s\n",lua_tostring(A,-1)); } if(lua_pcall(A,0,0,0)){printf("PRE %s\n",lua_tostring(A,-1));exit(1);} 
 lua_getglobal(L,"EXP"); lua_getfield(L,-1,"tune"); copy(L,-1,A); lua_setglobal(A,"tune"); luaL_sandbox(A); lua_State*T=lua_newthread(A); luaL_sandboxthread(T); extern std::string SRC; load(T,"=script",SRC); if(lua_pcall(T,0,0,0)){printf("SCRIPT %s\n",lua_tostring(T,-1));exit(1);} lua_getglobal(T,"start"); if(lua_isfunction(T,-1)){lua_pushstring(T,"new"); if(lua_pcall(T,1,0,0)){printf("START %s\n",lua_tostring(T,-1));exit(1);}} else lua_pop(T,1); lua_getglobal(T,getenv("FN")?getenv("FN"):"render"); arref=lua_ref(T,-1); lua_pop(T,1); return 0;}
std::string SRC; const char*PRE=R"(
local function V() return setmetatable({},{__index=function(t,k) rawset(t,k,__noop) return __noop end}) end
terrain={height=__b("terrain.height"),fill=__b("terrain.fill"),dig=__b("terrain.dig"),material=__b("terrain.material")}
loader={log=__b("loader.log"),is_host=__b("loader.is_host"),session=__b("loader.session")}
local hull=V() for _,k in {"position","up","forward","right","height"} do hull[k]=__b("hull."..k,true) end
machine=V() for _,k in {"running","joint","forward_speed","speed","rpm","load","drive_load","track_speed","is_copy","stream_held","driven"} do machine[k]=__b("machine."..k) end
machine.body=function() return hull end machine.part=function() return V() end machine.voice=function() return V() end machine.engine_voice=function() return V() end
machine.value=function(n) return {get=__b("machine.value",true,n,"get"),set=__b("machine.value",true,n,"set")} end
)";
int main(int c,char**v){ tr=getenv("TRACE")!=0; setvbuf(stdout,0,_IOLBF,4096); A=lua_newstate(al,(void*)1); B=lua_newstate(al,0); luaL_openlibs(A); luaL_openlibs(B); lua_callbacks(A)->interrupt=intr; SRC=rd(v[2]);
 lua_pushcfunction(A,mk,"mk");lua_setglobal(A,"__b");lua_pushcfunction(A,noop,"noop");lua_setglobal(A,"__noop");
 lua_pushcfunction(B,brender,"r");lua_setglobal(B,"__render");lua_pushcfunction(B,counts,"c");lua_setglobal(B,"__counts");lua_pushcfunction(B,live,"l");lua_setglobal(B,"__live");lua_pushcfunction(B,boot,"b");lua_setglobal(B,"__boot");
 load(B,"=world",rd(v[1])); if(lua_pcall(B,0,0,0)){printf("WORLD %s\n",lua_tostring(B,-1));return 1;} return 0;}
