# merge_pavers.sh <new pack folder>: Oreo's pack changes to the big paver's fuel code, laid onto the two small pavers too
B=mods_pack76/bigdig_fuel_pack; O=incoming/oreo_pack_v86_20261230/bigdig_fuel_pack; bad=0
for n in concrete_paver_narrow concrete_wall_paver; do for k in .toml _step.luau _render.luau _fuel_cab.luau; do
  f="$1/$n$k"; cmp -s "$B/concrete_paver$k" "$O/concrete_paver$k" && continue
  T=$(mktemp -d); for x in b:$B o:$O; do sed 's/^[ \t]*//;/^--/d' "${x#*:}/concrete_paver$k" > "$T/${x%%:*}"; done
  sed 's/^[ \t]*//;/^--/d' "$f" > "$T/n"                                # without indents and comments, as one side has them and the other not
  git merge-file -L ours -L base -L theirs "$T/n" "$T/b" "$T/o"; r=$?
  if [ $r = 0 ]; then cp "$T/n" "$f"; echo "$n$k merged, $(stat -c %s "$f") bytes"; else echo "$n$k $r CLASHES"; cp "$T/n" "$S/clash_$n$k" 2>/dev/null; bad=1; fi
  rm -r "$T"
done; done; exit $bad
