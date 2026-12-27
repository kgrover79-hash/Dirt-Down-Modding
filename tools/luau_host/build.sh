R=luau-0.700; Z=../zig/ziglang/zig.exe; I="-I$R/VM/include -I$R/VM/src -I$R/Compiler/include -I$R/Ast/include -I$R/Common/include"
if [ ! -e obj/done ]; then (cd obj; for f in ../$R/VM/src/*.cpp ../$R/Compiler/src/*.cpp ../$R/Ast/src/*.cpp ../$R/Common/src/*.cpp; do echo $f; done | xargs -P 6 -I{} ../../zig/ziglang/zig.exe c++ -O2 -std=c++17 -w -c {} -I../$R/VM/include -I../$R/VM/src -I../$R/Compiler/include -I../$R/Ast/include -I../$R/Common/include) && touch obj/done; fi
$Z c++ -O2 -std=c++17 -w -o host.exe host.cpp obj/*.o* $I
