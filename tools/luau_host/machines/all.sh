P="C:/AI Work/mods_pack28/bigdig_fuel_pack"; I="$APPDATA/Dirt Town/$STEAM_ID/mods"
python - "$P" "$I" > all.lst <<'Q'
import sys,glob,tomllib,os
P,I=sys.argv[1:]; seen=set()
for m in [P]+[I+'/'+x for x in ('bigdig352','bigdig395','bigdig988','bigdig988_planer','bigdig_scraper','bigdig_track_crusher','mobile_sell_point')]:
    for f in sorted(glob.glob(m+'/*.toml')):
        try: s=tomllib.load(open(f,'rb')).get('scripts',{})
        except Exception: continue
        for k,v in s.items():
            if (m,v) not in seen and 'concrete' not in v: seen.add((m,v)); sys.stdout.write('%s|%s|%s\n'%(m,v,k))
Q
rm -f w.lst; while IFS='|' read m s k; do for d in 0 1; do w=$(python gen.py "$m" $s $k $d | tail -1); n=$(basename "$m")__$w; mv $w $n; for j in ${SEEDS:-0}; do echo "$n|$m/$s|$k|$d|$j" >> w.lst; done; done; done < <(tr -d '\r' < all.lst)
tr '\n' '\0' < w.lst | xargs -0 -P 6 -I{} bash -c 'IFS="|" read n s k d j <<< "{}"; [ $j != 0 ] && export JUNK=$j; echo "$n $k j$j $(VEC=1 PREF=pre$d.luau FN=$k timeout 60 ../luausrc/host.exe $n "$s" 2>&1 | tail -1 | cut -c1-200)"' > res.txt
