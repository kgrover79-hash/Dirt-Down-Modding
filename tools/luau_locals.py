"""Peak number of live locals in the main chunk (Luau's limit: 200 a function), by a small scanner."""
import re,sys
def toks(s):
    pat=re.compile(r'--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[.*?\]\2\]|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`|[A-Za-z_]\w*|\d[\w.]*|::|->|[^\s\w]',re.S)
    for m in pat.finditer(s):
        t=m.group(0)
        if t.startswith("--"): continue
        yield t, s.count("\n",0,m.start())+1
def peak(s):
    T=list(toks(s)); i=0
    stack=[["main",0]]   # kinds: func / block / main
    expr_if=[]; best=(0,0); prev=None
    def live():
        n=0
        for k,c in ((e[0],e[1]) for e in reversed(stack)):
            n+=c
            if k in("func","main"): return n,k
    infunc=lambda: any(e[0]=="func" for e in stack)
    stmt_start={"then","do","else","repeat","end",";",")","}"}
    pend_for=0
    while i<len(T):
        t,ln=T[i]; nxt=T[i+1][0] if i+1<len(T) else ""
        if prev==".": prev=t; i+=1; continue
        if t=="local" and nxt!="function":
            j=i+1; n=1; d=0
            while True:
                x=T[j][0]
                if x in("(","{","<"): d+=1
                elif x in(")","}",">"): d-=1
                elif d==0 and x==",": n+=1
                elif d==0 and x=="=" : break
                elif d==0 and T[j][1]>T[j-1][1] and T[j-1][0]!=",": break
                j+=1
            stack[-1][1]+=n
        elif t=="local": stack[-1][1]+=1
        elif t=="function": stack.append(["func",0])
        elif t=="for": stack.append(["loop",3])
        elif t=="while": stack.append(["loop",0])
        elif t=="do":
            if stack[-1][0]=="loop" and not stack[-1][-1]=="open" and len(stack[-1])==2: stack[-1].append("open")
            else: stack.append(["block",0])
        elif t=="repeat": stack.append(["block",0])
        elif t=="until": stack.pop()
        elif t=="if":
            # an if expression follows an operator, '=', '(', ',', return, etc.
            e = prev in("=","(",",","{","return","+","-","*","/","and","or","not","[","..",".","<",">","then_e","else_e","%","^")
            if e: expr_if.append(len(stack))
            else: stack.append(["block",0])
            if e: t="if_e"
        elif t in("then","else","elseif") and expr_if and expr_if[-1]==len(stack):
            if t=="then": t="then_e"
            elif t=="else": expr_if.pop(); t="else_e"
        elif t=="else" or t=="elseif": stack[-1][1]=0
        elif t=="end": stack.pop()
        n,k=live()
        if not infunc() and n>best[0]: best=(n,ln)
        prev=t; i+=1
    return best,len(stack)
if __name__ == "__main__":
  for f in sys.argv[1:]:
    print(f,peak(open(f,encoding="utf-8").read()))
