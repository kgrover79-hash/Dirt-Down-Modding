# rr.sh src layargs... : real-engine count, both memory readings
H=../../luausrc/host.exe; o=$(python lay.py $* | tail -1); python real.py $o; w=${o%.luau}.world
for m in gross net; do ( [ $m = net ] && export NETMEM=1; echo "== $* [$m]: $(timeout 100 $H $w $1 2>&1 | grep -E '^REAL|^avg|^slab|rror|MOCK|SCRIPT|PRE|WORLD|LOAD' | cut -c1-330)") & done; wait
