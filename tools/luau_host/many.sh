# many.sh src speed secs rough sour creek jit : 24 runs, three headings x eight starting memories, real engine; prints the worst
H=../../luausrc/host.exe; for a in 0 17 45; do o=$(python lay.py $1 $a $2 $4 $5 $3 $6 $4 $7|tail -1); python real.py $o; for j in 1 2 3 4 5 6 7 8; do echo "${o%.luau}.world $j"; done; done > many_$1.$2.$4$5$6.lst
xargs -P 5 -L1 sh -c 'JUNK=$2 timeout 100 ../../luausrc/host.exe $1 '$1' 2>&1 | grep -E "^REAL|rror|MOCK|SCRIPT|PRE|JUNK|WORLD|LOAD" | sed "s/^/j$2 $1 /"' x < many_$1.$2.$4$5$6.lst > many_$1.$2.$4$5$6.txt
python - many_$1.$2.$4$5$6.txt "$*" <<'P'
import re,sys
L=open(sys.argv[1]).read().split('\n'); v=[(int(m[1]),m[2]) for l in L if (m:=re.search(r'REAL top (\d+)@(\S+)',l))]
o=sum(int(re.search(r'>2000:(\d+)',l)[1]) for l in L if '>2000' in l); h=[int(re.search(r'heap (\d+)',l)[1]) for l in L if 'heap' in l]
print(sys.argv[2],'| runs',len(v),'worst',max(v),'median',sorted(v)[len(v)//2][0],'frames over 2000:',o,'heap',max(h),[l for l in L if l and 'REAL' not in l][:2])
P
