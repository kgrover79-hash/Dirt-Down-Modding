// RGC Shop: modded machines cost money.
//
// Dirt Town gives every loaded mod's machines away at the forward station. This plugin steps into the board's order
// (the game's own routine, dirttown.exe+0xD55010 on build 25c710534b58, called from the main loop at +0x91D030) and,
// the first time you order a mod's machine, asks you to confirm, takes its price from your account and remembers it
// as yours. After that you order it free, as the game does with machines you bought in its shop.
//
// Only build 25c710534b58 (Dirt Town 0.2.0 public, Steam 27366926). On any other build it does nothing.
//
// What it reads of the game (all checked before use):
//   site + 0x10FE8        your account, a double (the shop's own buy code reads and writes it there)
//   +0x50BD60             the station's catalog: rows of 0x20 bytes (name, display name, lower name, type)
//   +0x50BEE1             "mov r8d, 0x440": the size of the game's own rows (0x440 / 0x20 = 34); the rest are mods'
//   order request         +0x00 the row's name (pointer, length), as the loader's own F10 spawner sends it

#include "paper.h"   // modloader.h, the game's Dear ImGui 1.92.9 (sdk/imconfig_game.h) and the loader's paper look
#ifdef _WIN32
#include <mmsystem.h>                                    // joyGetPosEx: a joystick counts as being at work
#endif
#include <cstdarg>

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include <set>
#include <mutex>
#include <atomic>
#include <map>

static const char* const MOD = "rgc_shop";              // the folder name: mods\rgc_shop, mod_configs\rgc_shop.ini
static const char* const BUILD = "25c710534b58";
static const uint32_t ORDER_CALL = 0x91D030;            // call dirttown.exe+0xD55010 in the main loop's commands
static const uint32_t ORDER_FN = 0xD55010;
static const uint32_t CATALOG_FN = 0x50BD60;
static const uint32_t CAT_STOCK_AT = 0x50BEE1;
static const uint32_t MONEY = 0x10FE8;
static const uint32_t FIND_MINE = 0xCF67B0;             // (site, player, const string& row) -> your machine of that row, or -1
static const uint32_t PLAYER = 0x155B4;                 // site + this: this game's player number (int)
static const uint32_t TILE_CALL = 0x12F7614;            // the board's magnet: call +0x12E7990 (picture of the row)
static const uint32_t TILE_FN = 0x12E7990;              // (?, ImDrawList*, const char* row id, ImVec2, ImVec2, float, int)

static const MLApi* ml = nullptr;

typedef void (*OrderFn)(uintptr_t site, uint8_t* req);
static OrderFn g_order = nullptr;
struct Span { const uint8_t* p; uint64_t n; };
typedef void* (*CatalogFn)(Span* out);
static CatalogFn g_catalog = nullptr;
struct GStr { const char* p; uint64_t n; };
typedef int (*FindMineFn)(uintptr_t site, int player, const GStr* row);
static FindMineFn g_findMine = nullptr;
static uint32_t g_stock = 0;

static std::mutex g_lock;
static std::set<std::string> g_owned;                   // mod items bought (as the .ini's "owned" line)
static bool g_ownedRead = false;
static bool g_shopOnHint = false;                       // the shop part is on (for the deal note)
static uintptr_t g_site = 0;                             // the site of the last tick
static bool g_adminPanel = false;                        // the yard boss sheet is open
static void AdminTick(uintptr_t site);
static void BankTick(uintptr_t site);
static bool OwnedId(const std::string& id);
static std::string g_pending;                           // asked once, waiting for the second order
static ULONGLONG g_pendingUntil = 0;

// ---- the note on screen (drawn by the mod itself in "frame", over the station's board)
static char g_title[64] = "", g_text[192] = "";
static bool g_red = false;
static ULONGLONG g_noteUntil = 0;
static std::mutex g_noteLock;
static void Say(const char* title, const char* text, bool red, unsigned ms) {
    std::lock_guard<std::mutex> lk(g_noteLock);
    snprintf(g_title, sizeof g_title, "%s", title);
    snprintf(g_text, sizeof g_text, "%s", text);
    g_red = red;
    g_noteUntil = GetTickCount64() + ms;
}

// ---- safe reads (MinGW has no __try: ask Windows whether the memory is there first)
static bool Readable(const void* p, size_t n) {
    if (!p) return false;
    const uint8_t* a = (const uint8_t*)p;
    while (n) {
        MEMORY_BASIC_INFORMATION mbi;
        if (!VirtualQuery(a, &mbi, sizeof mbi) || mbi.State != MEM_COMMIT) return false;
        if (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)) return false;
        const DWORD ok = PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READ |
                         PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
        if (!(mbi.Protect & ok)) return false;
        size_t left = (size_t)((const uint8_t*)mbi.BaseAddress + mbi.RegionSize - a);
        if (left >= n) return true;
        a += left; n -= left;
    }
    return true;
}
static bool Writable(const void* p, size_t n) {
    MEMORY_BASIC_INFORMATION mbi;
    if (!Readable(p, n) || !VirtualQuery(p, &mbi, sizeof mbi)) return false;
    return (mbi.Protect & (PAGE_READWRITE | PAGE_EXECUTE_READWRITE)) != 0;
}
static bool SafeStr(const char* p, size_t len, std::string& out) {
    if (!p || len == 0 || len > 64 || !Readable(p, len)) return false;
    out.assign(p, len);
    return true;
}
static bool SafeCStr(const char* p, std::string& out) {
    out.clear();
    if (!p) return false;
    const bool whole = Readable(p, 96);                     // usually: one look at the page
    for (int i = 0; i < 96; i++) {
        if (!whole && !Readable(p + i, 1)) return false;
        if (!p[i]) return true;
        out += p[i];
    }
    return false;
}
static bool BytesAre(uint32_t rva, const char* hex) {
    const uint8_t* at = ml->game + rva;
    size_t n = strlen(hex) / 2;
    if (!Readable(at, n)) return false;
    for (size_t i = 0; i < n; i++) {
        unsigned v; sscanf(hex + 2 * i, "%2x", &v);
        if (at[i] != (uint8_t)v) return false;
    }
    return true;
}

// ---- settings
// The crew's file, mods\rgc_shop\crew.ini (shipped with the mod by the server), sets the shared settings for everyone:
// what it has wins over the player's mod_configs\rgc_shop.ini. A player's own state (purchases, hours, loans, rentals,
// contracts, the shift) only ever lives in the player's file, guarded by the seal (below).
static std::string Norm(const std::string& s) {           // the loader's way: "Price  Dozer_D8" -> "price dozer d8"
    std::string o; bool sp = false;
    for (char c : s) {
        if (c == ' ' || c == '\t' || c == '_') { sp = !o.empty(); continue; }
        if (sp) { o += ' '; sp = false; }
        o += (char)tolower((unsigned char)c);
    }
    return o;
}
static bool IsStateKey(const std::string& n) {
    static const char* const exact[] = { "owned", "rented", "rented ever", "career seconds", "on the clock", "shift seconds",
        "shift sold", "shift share", "shift loan", "shift sales", "shift materials", "shift bonus", "shift rent", "contract day",
        "contract 1", "contract 2", "contract 3", "rent due", "rgc id", "deeds", "bank log", "last check" };
    const std::string k = Norm(n);
    for (auto e : exact) if (k == e) return true;
    for (auto pre : { "paid ", "loan ", "hours " }) if (k.rfind(pre, 0) == 0) return true;
    return false;
}
static std::mutex g_crewLock;
static std::vector<std::pair<std::string, std::string>> g_crew;   // normalized name, value
static ULONGLONG g_crewNext = 0;
static long long g_crewStamp = -1;
static std::wstring ModDir() {
#ifdef _WIN32
    HMODULE h = nullptr;
    wchar_t p[MAX_PATH + 32];
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCWSTR)(void*)&Norm, &h)) return L"";
    DWORD n = GetModuleFileNameW(h, p, MAX_PATH);
    if (!n || n >= MAX_PATH) return L"";
    while (n && p[n - 1] != L'\\' && p[n - 1] != L'/') n--;
    return std::wstring(p, n);
#else
    return L"";
#endif
}
static std::wstring g_crewTestText;                         // tests only
static void ReadCrew() {
    const ULONGLONG now = GetTickCount64();
    if (now < g_crewNext) return;
    g_crewNext = now + 3000;                               // looked at every 3 s: edits count without a restart
    std::string text;
#ifdef _WIN32
    const std::wstring path = ModDir() + L"crew.ini";
    WIN32_FILE_ATTRIBUTE_DATA fa;
    if (!GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &fa)) { g_crew.clear(); g_crewStamp = -1; return; }
    const long long stamp = ((long long)fa.ftLastWriteTime.dwHighDateTime << 32) | fa.ftLastWriteTime.dwLowDateTime;
    if (stamp == g_crewStamp) return;
    g_crewStamp = stamp;
    FILE* f = _wfopen(path.c_str(), L"rb");
    if (!f) return;
    char buf[4096]; size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) text.append(buf, n);
    fclose(f);
#else
    text.assign(g_crewTestText.begin(), g_crewTestText.end());
#endif
    g_crew.clear();
    size_t at = 0;
    while (at < text.size()) {
        size_t e = text.find('\n', at); if (e == std::string::npos) e = text.size();
        std::string line = text.substr(at, e - at); at = e + 1;
        const size_t hash = line.find('#'); if (hash != std::string::npos) line.resize(hash);
        const size_t eq = line.find('='); if (eq == std::string::npos) continue;
        std::string name = Norm(line.substr(0, eq)), value = line.substr(eq + 1);
        while (!value.empty() && (value.back() == '\r' || value.back() == ' ' || value.back() == '\t')) value.pop_back();
        while (!value.empty() && (value.front() == ' ' || value.front() == '\t')) value.erase(value.begin());
        if (value.size() >= 2 && value.front() == '"' && value.back() == '"') value = value.substr(1, value.size() - 2);
        if (name.empty() || IsStateKey(name)) continue;    // the crew file cannot set a player's state
        g_crew.emplace_back(name, value);
    }
    ml->Log(MOD, "crew.ini: %zu setting(s) for the whole crew", g_crew.size());
}
static bool CrewGet(const char* name, std::string& out) {
    std::lock_guard<std::mutex> lk(g_crewLock);
    ReadCrew();
    const std::string k = Norm(name);
    for (auto& e : g_crew) if (e.first == k) { out = e.second; return true; }
    return false;
}
static std::string Get(const char* name) {
    std::string v;
    if (!IsStateKey(name) && CrewGet(name, v)) return v;
    char buf[4096] = "";
    ml->Setting(MOD, name, buf, sizeof buf);
    return buf;
}
static void SetState(const std::string& name, const std::string& value);   // the seal's writer (below)
static double GetNum(const char* name, double def) {
    std::string s = Get(name);
    std::string digits;
    for (char c : s) if (c != ',' && c != '$' && c != ' ' && c != '_') digits += c;   // "180,000" and "$180000" too
    char* end = nullptr;
    double v = strtod(digits.c_str(), &end);
    return (digits.empty() || !end || *end || !std::isfinite(v) || v < 0) ? def : v;
}
static std::string Low(std::string s) { for (auto& c : s) c = (char)tolower((unsigned char)c); return s; }

static std::set<std::string> SplitIds(const std::string& s);
static void ReadOwned() {
    if (g_ownedRead) return;
    g_ownedRead = true;
    g_owned = SplitIds(Get("owned"));
}
static std::string JoinIds(const std::set<std::string>& ids) {
    std::string s;
    for (auto& id : ids) { if (!s.empty()) s += ", "; s += id; }
    return s;
}
static std::set<std::string> SplitIds(const std::string& s) {
    std::set<std::string> o; std::string cur;
    for (char c : s + ",") { if (c == ',' || c == ' ') { if (!cur.empty()) o.insert(Low(cur)); cur.clear(); } else cur += c; }
    return o;
}
static void SaveOwned() { SetState("owned", JoinIds(g_owned)); }

static std::string Money(double v) {
    long long d = llround(v);
    bool neg = d < 0; if (neg) d = -d;
    std::string s = std::to_string(d), o;
    for (size_t i = 0; i < s.size(); i++) { if (i && (s.size() - i) % 3 == 0) o += ','; o += s[i]; }
    return (neg ? "-$" : "$") + o;
}

// ---- the catalog: is this row a mod's, and what kind is it (read once, again when the catalog changes)
struct RowInfo { const char* ptr = nullptr; std::string id; bool mod = false; uint16_t type = 0; std::string display; };
static std::vector<RowInfo> g_rows;
static const uint8_t* g_rowsAt = nullptr;
static uint64_t g_rowsN = 0;
static std::mutex g_rowsLock;
static void WritePriceLines();
static void Refresh() {
    Span span = {};
    g_catalog(&span);
    if (!span.p || span.n == 0 || span.n > 4096 || !Readable(span.p, span.n * 0x20)) { g_rows.clear(); g_rowsAt = nullptr; return; }
    if (span.p == g_rowsAt && span.n == g_rowsN) return;
    g_rows.clear();
    for (uint64_t i = 0; i < span.n; i++) {
        const uint8_t* row = span.p + i * 0x20;
        RowInfo r;
        r.ptr = *(const char* const*)row;
        if (!SafeCStr(r.ptr, r.id) || r.id.empty()) continue;
        r.mod = i >= g_stock;
        r.type = (uint16_t)(*(const uint64_t*)(row + 0x18) & 0xFFFF);
        if (!SafeCStr(*(const char* const*)(row + 8), r.display) || r.display.empty()) r.display = r.id;
        g_rows.push_back(r);
    }
    g_rowsAt = span.p; g_rowsN = span.n;
    WritePriceLines();
}
static bool LookUp(const std::string& id, RowInfo& out) {
    std::lock_guard<std::mutex> lk(g_rowsLock);
    Refresh();
    for (auto& r : g_rows) if (r.id == id) { out = r; return true; }
    return false;
}

// base prices (before the markup) for the RGC server's mods; the game's matching machine where there is one
struct Base { const char* id; double price; };
static const Base kBase[] = {
    {"bigdig395_fuel", 260000}, {"bigdig395_mass_fuel", 275000}, {"bigdig988_fuel", 230000},
    {"bigdig988_big_fuel", 240000}, {"concrete_paver_fuel", 210000}, {"dozer_d8_own_fuel", 190000},
    {"hauler_l30d_fuel", 120000}, {"hauler_l40d_fuel", 145000}, {"hauler_l50d_fuel", 170000},
    {"hauler_l60d_fuel", 195000}, {"paver_6908_v1_fuel", 180000}, {"street_sweeper_fuel", 65000},
    {"tracked_jaw", 110000}, {"tracked_trommel", 80000 /* game screener */}, {"twin_drum_roller", 140000 /* game compactor */},
    {"volvo_ec950e_gp_fuel", 285000}, {"cat335f", 150000}, {"mammoth_r36", 205000}, {"road160m", 165000},
    {"snow160m", 168000}, {"tracked_dump_truck", 115000},
    {"volvo_ec950e_fuel_bucket", 6500}, {"volvo_ec950e_fuel_rake", 5200},
    {"cat335f_godet_terrassement", 4200 /* game rock bucket */}, {"cat335f_godet_roches", 4800},
    {"cat335f_godet_nivellement", 3850 /* game planing bucket */}, {"cat335f_godet_tranchee", 3200},
    {"cat335f_godet_gros", 5400}, {"cat335f_godet_curage", 3600},
};
static double BaseOf(const std::string& id, uint16_t type) {
    for (auto& b : kBase) if (id == b.id) return b.price;
    // another mod: by kind, varied a little by its name so no two read the same
    unsigned h = 2166136261u; for (char c : id) h = (h ^ (unsigned char)c) * 16777619u;
    const double spread = 0.8 + (h % 41) / 100.0;           // 0.80 .. 1.20
    double base = type == 0x101 ? GetNum("attachment price", 12000) : type == 0x102 ? GetNum("trailer price", 30000)
                                                                     : GetNum("machine price", 150000);
    double step = type == 0x101 ? 100 : 1000;
    return std::round(base * spread / step) * step;
}
// once, when the catalog is first read: a "price <id> = ..." line for every mod item that has none, to edit
static bool g_linesDone = false;
static void WritePriceLines() {
    if (g_linesDone || g_rows.empty()) return;
    g_linesDone = true;
    int n = 0;
    for (auto& r : g_rows) {
        if (!r.mod || (r.type != 0x100 && r.type != 0x101 && r.type != 0x102)) continue;
        std::string key = "price " + r.id;
        if (!Get(key.c_str()).empty()) continue;
        char v[32]; snprintf(v, sizeof v, "%.0f", BaseOf(r.id, r.type));
        if (ml->SetSetting(MOD, key.c_str(), v)) n++;
    }
    if (n) ml->Log(MOD, "wrote %d price line(s) into mod_configs\\%s.ini (base prices, the markup goes on top)", n, MOD);
}

static double PriceOf(const std::string& id, uint16_t type) {
    std::string key = "price " + id;
    double own = GetNum(key.c_str(), -1);
    double base = own >= 0 ? own : BaseOf(id, type);
    double markup = GetNum("markup", 1.2);
    if (markup <= 0 || markup > 100) markup = 1.2;
    return std::round(base * markup);
}

// one of yours of this row out on the site already (delivered before the mod was installed)
static bool HaveOne(uintptr_t site, const std::string& id) {
    if (!g_findMine || !Readable((void*)(site + PLAYER), 4)) return false;
    GStr g{ id.c_str(), id.size() };
    return g_findMine(site, *(const int*)(site + PLAYER), &g) >= 0;
}

// ================================================================================================
// THE SEAL: a player's state (purchases, loans, rentals, hours, contracts, the shift) is mirrored into
// mod_configs\rgc_shop.seal with a keyed hash. A hand edit of rgc_shop.ini is undone (at load and while playing);
// an edited seal file resets the state. crew.ini "trust edits = true" lets the server owner change state by hand.
// ================================================================================================
#if __has_include("rgc_salt.h")
#include "rgc_salt.h"
#else
#define RGC_SALT_X {1, 2, 3}
#define RGC_SALT_K {4, 5, 6}
#endif
static std::string SaltStr() {
    static const unsigned char x[] = RGC_SALT_X, k[] = RGC_SALT_K;
    std::string o;
    for (size_t i = 0; i < sizeof x && i < sizeof k; i++) { char b[4]; snprintf(b, sizeof b, "%02x", x[i] ^ k[i]); o += b; }
    return o;
}
static std::mutex g_stateLock;
static std::map<std::string, std::string> g_state;          // normalized key -> value: what this mod last wrote
static bool g_stateUp = false, g_stateDirty = false;
static ULONGLONG g_stateNext = 0;
static void SetState(const std::string& name, const std::string& value) {
    ml->SetSetting(MOD, name.c_str(), value.c_str());
    std::lock_guard<std::mutex> lk(g_stateLock);
    const std::string k = Norm(name);
    if (value.empty()) g_state.erase(k); else g_state[k] = value;
    g_stateDirty = true;
}
static std::string Seal(const std::string& body) {
    uint64_t a = 1469598103934665603ull, b = 0x9E3779B97F4A7C15ull;
    const std::string salt = SaltStr(), all = salt + "\n" + body + "\n" + salt;
    for (unsigned char c : all) { a = (a ^ c) * 1099511628211ull; b = (b + c + (a >> 7)) * 0xff51afd7ed558ccdull; b ^= b >> 29; }
    for (int i = 0; i < 4; i++) { a ^= b; a *= 0xc4ceb9fe1a85ec53ull; b ^= a >> 31; b *= 1099511628211ull; }
    char h[40]; snprintf(h, sizeof h, "%016llx%016llx", (unsigned long long)a, (unsigned long long)b);
    return h;
}
static std::string Body(const std::map<std::string, std::string>& m) {
    std::string o;
    for (auto& e : m) { o += e.first; o += '='; o += e.second; o += '\n'; }
    return o;
}
// every state key there is: the fixed ones, and paid / loan / hours of each mod item (and of anything in the maps)
static std::set<std::string> StateKeys(const std::map<std::string, std::string>& extra) {
    std::set<std::string> k = { "owned", "rented", "rented ever", "career seconds", "on the clock", "shift seconds", "shift sold",
        "shift share", "shift loan", "shift sales", "shift materials", "shift bonus", "shift rent", "contract day", "contract 1",
        "contract 2", "contract 3", "rent due", "rgc id", "deeds", "bank log", "last check" };
    std::set<std::string> ids;
    {
        std::lock_guard<std::mutex> lk(g_rowsLock);
        Refresh();
        for (auto& r : g_rows) if (r.mod) ids.insert(Norm(r.id));
    }
    for (auto& e : extra) if (IsStateKey(e.first) && e.first.find(' ') != std::string::npos) {
        for (auto pre : { "paid ", "loan ", "hours " }) if (e.first.rfind(pre, 0) == 0) ids.insert(e.first.substr(strlen(pre)));
    }
    for (auto& id : ids) for (auto pre : { "paid ", "loan ", "hours " }) k.insert(pre + id);
    return k;
}
static std::map<std::string, std::string> ReadIniState(const std::map<std::string, std::string>& extra) {
    std::map<std::string, std::string> m;
    for (auto& key : StateKeys(extra)) {
        char buf[4096] = ""; ml->Setting(MOD, key.c_str(), buf, sizeof buf);
        if (buf[0]) m[key] = buf;
    }
    return m;
}
static std::wstring g_sealTest;                             // tests only: the seal file's text
static std::wstring SealPath() {
#ifdef _WIN32
    wchar_t p[MAX_PATH + 64];
    DWORD n = GetModuleFileNameW(NULL, p, MAX_PATH);
    if (!n || n >= MAX_PATH) return L"";
    while (n && p[n - 1] != L'\\' && p[n - 1] != L'/') n--;
    return std::wstring(p, n) + L"mod_configs\\rgc_shop.seal";
#else
    return L"";
#endif
}
static bool ReadSealFile(std::map<std::string, std::string>& m, bool& valid) {
    std::string text;
#ifdef _WIN32
    FILE* f = _wfopen(SealPath().c_str(), L"rb");
    if (!f) return false;
    char buf[4096]; size_t n;
    while ((n = fread(buf, 1, sizeof buf, f)) > 0) text.append(buf, n);
    fclose(f);
#else
    if (g_sealTest.empty()) return false;
    text.assign(g_sealTest.begin(), g_sealTest.end());
#endif
    std::string seal; m.clear();
    size_t at = 0;
    while (at < text.size()) {
        size_t e = text.find('\n', at); if (e == std::string::npos) e = text.size();
        const std::string line = text.substr(at, e - at); at = e + 1;
        const size_t eq = line.find('='); if (eq == std::string::npos) continue;
        if (line.compare(0, eq, "seal") == 0) seal = line.substr(eq + 1); else m[line.substr(0, eq)] = line.substr(eq + 1);
    }
    valid = !seal.empty() && seal == Seal(Body(m));
    return true;
}
static void WriteSealFile(const std::map<std::string, std::string>& m) {
    const std::string body = Body(m), text = body + "seal=" + Seal(body) + "\n";
#ifdef _WIN32
    const std::wstring p = SealPath(), tmp = p + L".tmp";
    FILE* f = _wfopen(tmp.c_str(), L"wb");
    if (!f) return;
    fwrite(text.data(), 1, text.size(), f);
    fclose(f);
    MoveFileExW(tmp.c_str(), p.c_str(), MOVEFILE_REPLACE_EXISTING);
#else
    g_sealTest.assign(text.begin(), text.end());
#endif
}
static void WriteIni(const std::map<std::string, std::string>& want, const std::map<std::string, std::string>& have) {
    for (auto& e : want) { auto h = have.find(e.first); if (h == have.end() || h->second != e.second) ml->SetSetting(MOD, e.first.c_str(), e.second.c_str()); }
    for (auto& e : have) if (!want.count(e.first)) ml->SetSetting(MOD, e.first.c_str(), "");
}
static bool Trusted() { std::string v; return CrewGet("trust edits", v) && (Low(v) == "true" || v == "1" || Low(v) == "yes"); }
static void ForgetCaches();                                  // owned list, the clock: read again from the file
// at load: the seal file against the player's file
static void StateUp() {
    if (g_stateUp || !g_catalog) return;
    g_stateUp = true;
    std::map<std::string, std::string> file; bool valid = false;
    const bool have = ReadSealFile(file, valid);
    const std::map<std::string, std::string> ini = ReadIniState(file);
    std::lock_guard<std::mutex> lk(g_stateLock);
    if (!have || Trusted()) {
        g_state = ini;
        ml->Log(MOD, have ? "seal: trust edits is on, the file's state is taken as it is" : "seal: first run, the state is sealed now");
    } else if (!valid) {
        g_state.clear();
        WriteIni(g_state, ini);
        Say("RGC: STATE RESET", "The sealed copy of your purchases and hours was edited, so they were reset.", true, 10000);
        ml->Log(MOD, "seal: mod_configs\\rgc_shop.seal was edited; the player's state was reset");
    } else {
        g_state = file;
        if (ini != file) {
            WriteIni(file, ini);
            Say("RGC: HAND EDITS UNDONE", "rgc_shop.ini was edited by hand; your purchases, hours and loans were put back.", true, 8000);
            ml->Log(MOD, "seal: rgc_shop.ini did not match the seal; put back");
        }
    }
    WriteSealFile(g_state);
    g_stateDirty = false;
    ForgetCaches();
}
// while playing: the file looked at every 5 s; this mod's own writes go to the seal file
static void StateTick() {
    StateUp();
    const ULONGLONG now = GetTickCount64();
    if (now < g_stateNext) return;
    g_stateNext = now + 5000;
    std::map<std::string, std::string> snapshot;
    { std::lock_guard<std::mutex> lk(g_stateLock); snapshot = g_state; }
    const std::map<std::string, std::string> ini = ReadIniState(snapshot);
    if (ini != snapshot) {
        if (Trusted()) {
            std::lock_guard<std::mutex> lk(g_stateLock); g_state = ini; g_stateDirty = true;
            ml->Log(MOD, "seal: hand edits taken (trust edits is on)");
            ForgetCaches();
        } else {
            WriteIni(snapshot, ini);
            Say("RGC: HAND EDITS UNDONE", "rgc_shop.ini was edited by hand while playing; it was put back.", true, 8000);
            ml->Log(MOD, "seal: a hand edit of rgc_shop.ini was put back");
        }
    }
    bool dirty; std::map<std::string, std::string> m;
    { std::lock_guard<std::mutex> lk(g_stateLock); dirty = g_stateDirty; g_stateDirty = false; m = g_state; }
    if (dirty) WriteSealFile(m);
}

// ================================================================================================
// ECONOMY: today's deal, operator certification, financing (loans) and what was paid for each machine
//   price <id>       the base price (the markup goes on top)          paid <id>   what you paid (for the sell-back)
//   loan <id>        what you still owe on it                          cert hours <id>   hours needed to buy it
//   career seconds   your certified seat time, all shifts together
// ================================================================================================
static bool On(const char* name, bool def) {
    const std::string v = Low(Get(name));
    if (v.empty()) return def;
    return !(v == "false" || v == "0" || v == "no" || v == "off");
}
static std::string Key(const char* what, const std::string& id) { return std::string(what) + " " + id; }
static double ItemNum(const char* what, const std::string& id, double def) { return GetNum(Key(what, id).c_str(), def); }
static void SetItemNum(const char* what, const std::string& id, double v) {
    char b[32]; if (v > 0) snprintf(b, sizeof b, "%.0f", v); else b[0] = 0;
    SetState(Key(what, id), b);
}
static bool Sellable(const RowInfo& r) { return r.mod && (r.type == 0x100 || r.type == 0x101 || r.type == 0x102); }

// ---- today's deal: one mod vehicle or trailer, picked by the date (the same for the whole crew)
static int Today() {
#ifdef _WIN32
    SYSTEMTIME t; GetLocalTime(&t);
    return t.wYear * 372 + t.wMonth * 31 + t.wDay;
#else
    return 20261217;
#endif
}
static std::string DealId() {
    if (GetNum("deal percent", 20) <= 0) return "";
    std::vector<std::string> ids;
    {
        std::lock_guard<std::mutex> lk(g_rowsLock);
        Refresh();
        for (auto& r : g_rows) if (Sellable(r) && r.type != 0x101) ids.push_back(r.id);
    }
    if (ids.empty()) return "";
    std::sort(ids.begin(), ids.end());
    unsigned h = (unsigned)Today() * 2654435761u; h ^= h >> 13; h *= 0x5bd1e995u; h ^= h >> 15;
    return ids[h % ids.size()];
}
static double DealPct() { double p = GetNum("deal percent", 20); return p < 0 ? 0 : p > 90 ? 90 : p; }
// the price right now: the base with the markup, less today's deal
static double PriceNow(const std::string& id, uint16_t type) {
    double p = PriceOf(id, type);
    if (id == DealId()) p = std::round(p * (1 - DealPct() / 100.0));
    return p;
}

// ---- operator certification: the hours on the clock (in a seat) you need before you may buy a machine
static double g_career = -1;                               // seconds, all shifts; read from the .ini once
static double CareerSec() { if (g_career < 0) g_career = GetNum("career seconds", 0); return g_career; }
static double CertHours(const std::string& id, uint16_t type) {
    if (!On("certification", true) || type == 0x101) return 0;
    const double own = ItemNum("cert hours", id, -1);
    if (own >= 0) return own;
    const double base = GetNum(Key("price", id).c_str(), BaseOf(id, type));
    return base >= 250000 ? 20 : base >= 180000 ? 10 : base >= 120000 ? 4 : 0;
}
static bool Certified(const std::string& id, uint16_t type) { return CareerSec() / 3600.0 + 1e-9 >= CertHours(id, type); }

// ---- loans
static double LoanPct() { double p = GetNum("loan payment", 25); return p < 0 ? 0 : p > 100 ? 100 : p; }
static std::vector<std::string> OwnedList() {
    std::lock_guard<std::mutex> lock(g_lock);
    ReadOwned();
    return std::vector<std::string>(g_owned.begin(), g_owned.end());
}
static double TotalLoan() { double t = 0; for (auto& id : OwnedList()) t += ItemNum("loan", id, 0); return t; }
// pay up to this much off the loans, oldest name first; what was paid
static double PayLoans(double amount) {
    double paid = 0;
    for (auto& id : OwnedList()) {
        if (amount - paid <= 0.005) break;
        const double owe = ItemNum("loan", id, 0);
        if (owe <= 0) continue;
        const double pay = std::min(owe, amount - paid);
        SetItemNum("loan", id, std::round(owe - pay));
        paid += pay;
        if (owe - pay < 0.5) ml->Log(MOD, "loan: %s is paid off", id.c_str());
    }
    return std::round(paid);
}


// ================================================================================================
// HOUR METERS, RENTALS, CONTRACTS
//   hours <id>   seat seconds run in that machine (any of yours or rented): resale wears with them
//   rented       machines rented now: on the board to order, charged per seat hour; rented ever: no free pass later
//   contract day / contract 1..3   today's three crew contracts: "progress,paid"
// ================================================================================================
// which mod machine you sit in: "delivered_dozer_d8_own_fuel_2" -> "dozer_d8_own_fuel"
static std::string SeatRow(uintptr_t site) {
    const uintptr_t m = ml->Controlled ? ml->Controlled(site) : 0;
    if (!m) return "";
    char name[96] = "";
    if (!ml->MachineName || !ml->MachineName(m, name, sizeof name) || !strncmp(name, "walker", 6)) return "";
    std::string n = name;
    if (n.rfind("delivered_", 0) == 0) n = n.substr(10);
    RowInfo r;
    if (LookUp(n, r)) return r.mod ? n : "";
    const size_t u = n.find_last_of('_');
    if (u != std::string::npos && u + 1 < n.size() && n.find_first_not_of("0123456789", u + 1) == std::string::npos) {
        n.resize(u);
        if (LookUp(n, r)) return r.mod ? n : "";
    }
    return "";
}
// ---- meters
static std::map<std::string, double> g_meter;               // id -> seat seconds (read once, kept here, saved every 30 s)
static std::mutex g_meterLock;
static double MeterSec(const std::string& id) {
    std::lock_guard<std::mutex> lk(g_meterLock);
    auto it = g_meter.find(id);
    if (it == g_meter.end()) it = g_meter.emplace(id, ItemNum("hours", id, 0)).first;
    return it->second;
}
static void MeterAdd(const std::string& id, double sec) { MeterSec(id); std::lock_guard<std::mutex> lk(g_meterLock); g_meter[id] += sec; }
static void MeterSave() {
    std::map<std::string, double> m; { std::lock_guard<std::mutex> lk(g_meterLock); m = g_meter; }
    for (auto& e : m) { const double was = ItemNum("hours", e.first, 0); if (std::fabs(was - std::round(e.second)) >= 1) SetItemNum("hours", e.first, std::round(e.second)); }
}
static double Wear(const std::string& id) {                  // what is left of the sell-back value after the hours
    const double per100 = GetNum("wear per 100 hours", 5), floor_ = GetNum("wear floor", 50);
    return std::max(floor_ / 100.0, 1.0 - MeterSec(id) / 3600.0 / 100.0 * per100 / 100.0);
}
// ---- rentals
static std::set<std::string> Rented() { return SplitIds(Get("rented")); }
static bool IsRented(const std::string& id) { return Rented().count(Low(id)) != 0; }
static bool RentedEver(const std::string& id) { return SplitIds(Get("rented ever")).count(Low(id)) != 0; }
static double RentRate(const std::string& id, uint16_t type) {
    return std::round(PriceOf(id, type) * GetNum("rent percent per hour", 0.5) / 100.0);
}
static std::mutex g_rentLock;
static std::string g_wantRent, g_wantReturn;
static double g_rentAcc = 0;                                  // charges not yet taken (under a dollar)
// ---- contracts
struct Contract { int kind = 0; std::string mat; double goal = 0, bonus = 0; };   // kind 0 tonnes of mat, 1 sales $, 2 seat hours
static const struct { const char* mat; double perTon; } kMats[] = {
    {"gravel", 40}, {"sand", 30}, {"rock", 50}, {"roadmix", 40}, {"topsoil", 10}, {"dirt", 10}, {"clay", 10}, {"moraine", 10} };
static double PerTon(const std::string& m) { for (auto& e : kMats) if (m == e.mat) return e.perTon; return 10; }
static std::vector<Contract> TodaysContracts() {
    unsigned h = (unsigned)Today() * 2246822519u; h ^= h >> 15; h *= 0x27d4eb2fu; h ^= h >> 13;
    const double scale = GetNum("contract bonus percent", 100) / 100.0;
    auto round100 = [](double v) { return std::round(v / 100.0) * 100.0; };
    std::vector<Contract> c(3);
    c[0].kind = 0; c[0].mat = kMats[h % 4].mat; c[0].goal = 120 + ((h >> 4) % 14) * 10;
    c[0].bonus = round100((c[0].goal * PerTon(c[0].mat) * 0.75 + 1500) * scale);
    c[1].kind = 0; c[1].mat = kMats[4 + (h >> 8) % 4].mat; c[1].goal = 150 + ((h >> 11) % 16) * 10;
    c[1].bonus = round100((c[1].goal * PerTon(c[1].mat) * 0.75 + 1500) * scale);
    if ((h >> 16) & 1) { c[2].kind = 1; c[2].goal = 6000 + ((h >> 17) % 7) * 1000; c[2].bonus = round100((c[2].goal * 0.25 + 1000) * scale); }
    else { c[2].kind = 2; c[2].goal = 2 + (h >> 17) % 3; c[2].bonus = round100((c[2].goal * 500 + 500) * scale); }
    return c;
}
static std::string ContractTitle(const Contract& c) {
    char b[96];
    if (c.kind == 0) snprintf(b, sizeof b, "Deliver %.0f t of %s", c.goal, c.mat.c_str());
    else if (c.kind == 1) snprintf(b, sizeof b, "Sell %s of material", Money(c.goal).c_str());
    else snprintf(b, sizeof b, "Run machines for %.0f h", c.goal);
    return b;
}
static void ContractDay() {                                    // a new day: the three start from zero
    char d[24]; snprintf(d, sizeof d, "%d", Today());
    if (Get("contract day") == d) return;
    SetState("contract day", d);
    for (int i = 1; i <= 3; i++) SetState("contract " + std::to_string(i), "0,0");
}
static void ContractGet(int i, double& progress, bool& paid) {
    progress = 0; paid = false; int p = 0;
    sscanf(Get(("contract " + std::to_string(i)).c_str()).c_str(), "%lf,%d", &progress, &p);
    paid = p != 0;
}
static double g_shiftBonus = 0, g_shiftRent = 0;              // this shift, for the pay stub
static void ContractAdd(int kind, const std::string& mat, double amount) {
    if (amount <= 0 || !g_site) return;
    ContractDay();
    const auto cs = TodaysContracts();
    for (int i = 0; i < 3; i++) {
        const Contract& c = cs[i];
        if (c.kind != kind || (kind == 0 && c.mat != mat)) continue;
        double prog; bool paid; ContractGet(i + 1, prog, paid);
        if (paid) continue;
        prog += amount;
        const bool done = prog >= c.goal - 1e-6;
        char v[48]; snprintf(v, sizeof v, "%.4f,%d", std::min(prog, c.goal), done ? 1 : 0);
        SetState("contract " + std::to_string(i + 1), v);
        if (done) {
            double* acct = (double*)(g_site + MONEY);
            if (Writable(acct, sizeof(double)) && std::isfinite(*acct)) *acct += c.bonus;
            g_shiftBonus += c.bonus;
            char t[200]; snprintf(t, sizeof t, "%s: done. %s bonus paid into your account.", ContractTitle(c).c_str(), Money(c.bonus).c_str());
            Say("CONTRACT DONE", t, false, 8000);
            ml->Log(MOD, "contract done: %s, bonus %.0f", ContractTitle(c).c_str(), c.bonus);
        }
    }
}

// ================================================================================================
// TIME CLOCK: F4 opens the clock. Clock in, and every minute you are in the site (and not standing idle) counts.
// Clock out and the hours are paid into your account at the hourly wage. The shift is kept in the .ini, so quitting
// the game does not lose it (time only counts while you are in a site).
// ================================================================================================
static std::atomic<bool> g_wantIn{false}, g_wantOut{false};
static bool g_clockRead = false, g_onClock = false, g_idle = false, g_seated = false, g_panel = false;
static int g_tab = 0;                                     // the card's tab: 0 time card, 1 my fleet, 2 pay stub
static double g_shiftSec = 0;
static ULONGLONG g_lastTick = 0, g_lastActive = 0, g_lastSave = 0;
static double g_lastPos[3] = {0, 0, 0};
static bool g_havePos = false;

static void ForgetCaches() {                               // the seal put the file back: read it again
    g_ownedRead = false; g_clockRead = false; g_career = -1;
    std::lock_guard<std::mutex> lk(g_meterLock); g_meter.clear();
}
// what you sold this shift (from the game's own sale lines), kept in the .ini with the shift
static std::mutex g_shiftLock;
static std::vector<std::pair<std::string, double>> g_shiftMats;   // material, tonnes
static double g_shiftValue = 0, g_shiftShare = 0, g_shiftLoanCut = 0;  // (g_shiftBonus, g_shiftRent: with the contracts)
static int g_shiftSales = 0;

// the last pay stub
struct Stub {
    bool has = false; std::string date;
    double seat = 0, wage = 0, gross = 0, loanFromPay = 0, net = 0;
    double value = 0, share = 0, loanFromSales = 0, loanLeft = 0, account = 0, bonus = 0, rent = 0;
    int sales = 0; std::vector<std::pair<std::string, double>> mats;
};
static Stub g_stub;

static double Wage() { return GetNum("hourly wage", 300); }
static void AddMat(std::vector<std::pair<std::string, double>>& v, const std::string& m, double t) {
    for (auto& e : v) if (e.first == m) { e.second += t; return; }
    v.emplace_back(m, t);
}
static void ReadClock() {
    if (g_clockRead) return;
    g_clockRead = true;
    g_onClock = On("on the clock", false);
    g_shiftSec = GetNum("shift seconds", 0);
    std::lock_guard<std::mutex> lk(g_shiftLock);
    g_shiftValue = GetNum("shift sold", 0); g_shiftShare = GetNum("shift share", 0);
    g_shiftLoanCut = GetNum("shift loan", 0); g_shiftSales = (int)GetNum("shift sales", 0);
    g_shiftBonus = GetNum("shift bonus", 0); g_shiftRent = GetNum("shift rent", 0);
    std::string m = Get("shift materials"), cur;              // "gravel 12.30, sand 4.00"
    for (char c : m + ",") {
        if (c == ',') {
            char name[64]; double t;
            if (sscanf(cur.c_str(), " %63s %lf", name, &t) == 2) AddMat(g_shiftMats, name, t);
            cur.clear();
        } else cur += c;
    }
}
static void SaveClock() {
    char v[64];
    snprintf(v, sizeof v, "%.0f", g_shiftSec); SetState("shift seconds", v);
    SetState("on the clock", g_onClock ? "true" : "false");
    snprintf(v, sizeof v, "%.0f", CareerSec()); SetState("career seconds", v);
    {
        std::lock_guard<std::mutex> lk(g_shiftLock);
        snprintf(v, sizeof v, "%.2f", g_shiftValue); SetState("shift sold", v);
        snprintf(v, sizeof v, "%.2f", g_shiftShare); SetState("shift share", v);
        snprintf(v, sizeof v, "%.2f", g_shiftLoanCut); SetState("shift loan", v);
        snprintf(v, sizeof v, "%d", g_shiftSales); SetState("shift sales", v);
        snprintf(v, sizeof v, "%.0f", g_shiftBonus); SetState("shift bonus", v);
        snprintf(v, sizeof v, "%.0f", g_shiftRent); SetState("shift rent", v);
        std::string m;
        for (auto& e : g_shiftMats) { char b[96]; snprintf(b, sizeof b, "%s%s %.2f", m.empty() ? "" : ", ", e.first.c_str(), e.second); m += b; }
        SetState("shift materials", m);
    }
    g_lastSave = GetTickCount64();
}
static std::string Hms(double sec) {
    long t = (long)sec; char b[32];
    snprintf(b, sizeof b, "%ld:%02ld:%02ld", t / 3600, (t / 60) % 60, t % 60);
    return b;
}
static double Earned() { return std::round(g_shiftSec / 3600.0 * Wage()); }

// ---- the game's sale lines: "sell: <who> sold 12.30 t for 492.00 at tick 9, 492.00 of it paid each of a crew of 1,
// 176000.00 in the account: gravel 12.30 t" (and in a session, "sell: player 2 sold ..."); a share of each sale pays
// down your loans, and on the clock the sale goes on the pay stub
typedef void (*LogFn)(const char*, ...);
static LogFn g_log1 = nullptr, g_log2 = nullptr;
static void OnSold(const char* line) {
    const char* sold = strstr(line, " sold ");
    if (!sold) return;
    const char* pl = strstr(line, "player ");
    if (pl && pl < sold) {                                    // a session's line: only this game's player
        int who = -1;
        if (sscanf(pl, "player %d", &who) != 1 || !g_site || !Readable((void*)(g_site + PLAYER), 4) || who != *(const int*)(g_site + PLAYER)) return;
    }
    double t = 0, value = 0, each = 0, acct = 0; int tick = 0, crew = 0;
    if (sscanf(sold, " sold %lf t for %lf at tick %d, %lf of it paid each of a crew of %d, %lf in the account",
               &t, &value, &tick, &each, &crew, &acct) < 4) return;
    double cut = 0;
    const double owe = TotalLoan();
    if (owe > 0 && each > 0 && g_site) {
        double* a = (double*)(g_site + MONEY);
        if (Writable(a, sizeof(double)) && std::isfinite(*a)) {
            cut = PayLoans(std::min(owe, std::min(*a, each * LoanPct() / 100.0)));
            *a -= cut;
            if (cut > 0) ml->Log(MOD, "loan: %.0f of a %.0f sale went to your loans, %.0f still owed", cut, each, TotalLoan());
        }
    }
    std::vector<std::pair<std::string, double>> mats;
    const char* m = strstr(sold, "in the account:");
    if (m) {
        m += strlen("in the account:");
        char name[64]; double tons; int n;
        while (sscanf(m, " %63s %lf t%n", name, &tons, &n) == 2) { AddMat(mats, name, tons); m += n; }
    } else AddMat(mats, "material", t);
    if (g_onClock || !On("contracts need the clock", true)) {
        for (auto& e : mats) ContractAdd(0, e.first, e.second);
        ContractAdd(1, "", each);
    }
    if (!g_onClock) return;
    std::lock_guard<std::mutex> lk(g_shiftLock);
    g_shiftValue += value; g_shiftShare += each; g_shiftLoanCut += cut; g_shiftSales++;
    for (auto& e : mats) AddMat(g_shiftMats, e.first, e.second);
}
static void Relay(LogFn orig, const char* fmt, va_list ap) {
    char line[1024];
    vsnprintf(line, sizeof line, fmt, ap);
    orig("%s", line);
    OnSold(line);
}
static void OnSaleLog1(const char* fmt, ...) { va_list ap; va_start(ap, fmt); Relay(g_log1, fmt, ap); va_end(ap); }
static void OnSaleLog2(const char* fmt, ...) { va_list ap; va_start(ap, fmt); Relay(g_log2, fmt, ap); va_end(ap); }

// ---- the pay stub: on the card, and a copy in mod_configs\rgc_paystubs.txt
static std::string StubText(const Stub& s) {
    std::string o; char b[256];
    auto line = [&](const char* fmt, auto... a) { snprintf(b, sizeof b, fmt, a...); o += b; o += "\r\n"; };
    line("RGC - REALISTIC GAMING CREW - PAY STUB  %s", s.date.c_str());
    line("  Seat time            %s", Hms(s.seat).c_str());
    line("  Hourly wage          %s", Money(s.wage).c_str());
    line("  Gross pay            %s", Money(s.gross).c_str());
    if (s.loanFromPay > 0) line("  Loan payment         -%s", Money(s.loanFromPay).c_str());
    line("  NET PAY              %s", Money(s.net).c_str());
    if (s.bonus > 0) line("  Contract bonuses     %s", Money(s.bonus).c_str());
    if (s.rent > 0) line("  Rental charges       -%s", Money(s.rent).c_str());
    line("  Sold this shift      %d sale(s)", s.sales);
    for (auto& m : s.mats) line("    %-18s %.2f t", m.first.c_str(), m.second);
    line("  Sales total          %s", Money(s.value).c_str());
    line("  Your share           %s", Money(s.share).c_str());
    if (s.loanFromSales > 0) line("  Loan from sales      -%s", Money(s.loanFromSales).c_str());
    if (s.loanLeft > 0) line("  Loan balance         %s", Money(s.loanLeft).c_str());
    line("  Account after        %s", Money(s.account).c_str());
    return o;
}
static void SaveStubFile(const Stub& s) {
#ifdef _WIN32
    wchar_t p[MAX_PATH + 64];
    DWORD n = GetModuleFileNameW(NULL, p, MAX_PATH);
    if (!n || n >= MAX_PATH) return;
    while (n && p[n - 1] != L'\\' && p[n - 1] != L'/') n--;
    const wchar_t* tail = L"mod_configs\\rgc_paystubs.txt";
    for (int i = 0; tail[i]; i++) p[n++] = tail[i];
    p[n] = 0;
    FILE* f = _wfopen(p, L"ab");
    if (!f) return;
    const std::string t = StubText(s) + "\r\n";
    fwrite(t.data(), 1, t.size(), f);
    fclose(f);
#else
    (void)s;
#endif
}
static std::string Stamp() {
#ifdef _WIN32
    SYSTEMTIME t; GetLocalTime(&t); char b[48];
    snprintf(b, sizeof b, "%04d-%02d-%02d %02d:%02d", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute);
    return b;
#else
    return "2026-12-17 15:30";
#endif
}

// ---- seat time and the AFK check
static bool InSeat(uintptr_t site) {
    const uintptr_t m = ml->Controlled ? ml->Controlled(site) : 0;
    if (!m) return false;
    char name[64] = "";
    if (!ml->MachineName || !ml->MachineName(m, name, sizeof name)) return true;
    return strncmp(name, "walker", 6) != 0;                 // on foot, the game drives your "walker"
}
static bool InputMoved() {                                  // keyboard, mouse or any joystick since the last look
#ifdef _WIN32
    static DWORD lastInput = 0;
    bool moved = false;
    LASTINPUTINFO li = { sizeof li, 0 };
    if (GetLastInputInfo(&li)) { if (li.dwTime != lastInput) moved = lastInput != 0; lastInput = li.dwTime; }
    static JOYINFOEX last[4]; static bool have[4] = {}; static ULONGLONG nextScan = 0; static bool present[4] = {};
    const ULONGLONG now = GetTickCount64();
    if (now >= nextScan) {                                  // which sticks are plugged in: once every 30 s
        nextScan = now + 30000;
        for (UINT j = 0; j < 4; j++) { JOYINFOEX ji = {}; ji.dwSize = sizeof ji; ji.dwFlags = JOY_RETURNALL; present[j] = joyGetPosEx(j, &ji) == JOYERR_NOERROR; }
    }
    for (UINT j = 0; j < 4; j++) {
        if (!present[j]) continue;
        JOYINFOEX ji = {}; ji.dwSize = sizeof ji; ji.dwFlags = JOY_RETURNALL;
        if (joyGetPosEx(j, &ji) != JOYERR_NOERROR) { present[j] = false; continue; }
        if (have[j]) {
            auto d = [](DWORD a, DWORD b) { return a > b ? a - b : b - a; };
            if (d(ji.dwXpos, last[j].dwXpos) > 900 || d(ji.dwYpos, last[j].dwYpos) > 900 || d(ji.dwZpos, last[j].dwZpos) > 900 ||
                d(ji.dwRpos, last[j].dwRpos) > 900 || d(ji.dwUpos, last[j].dwUpos) > 900 || d(ji.dwVpos, last[j].dwVpos) > 900 ||
                ji.dwButtons != last[j].dwButtons || ji.dwPOV != last[j].dwPOV) moved = true;
        }
        last[j] = ji; have[j] = true;
    }
    return moved;
#else
    return false;
#endif
}

// ---- the sell-back, asked for on the card and done here (on the game's own thread)
static std::mutex g_sellLock;
static std::string g_wantSell;
static double SellValue(const std::string& id, uint16_t type) {
    double paid = ItemNum("paid", id, -1);
    if (paid < 0) paid = PriceOf(id, type);
    double pct = GetNum("sell back percent", 60); if (pct < 0) pct = 0; if (pct > 100) pct = 100;
    return std::round(paid * pct / 100.0 * Wear(id));
}
static std::atomic<bool> g_tagsDirty{false};               // a purchase or a sale: the board's tags are read again
static void DoSellBack(uintptr_t site, const std::string& id) {
    RowInfo r; char t[200];
    if (!LookUp(id, r) || !Sellable(r) || !OwnedId(id)) return;
    if (HaveOne(site, id)) {
        snprintf(t, sizeof t, "%s is out on the site. Send it back to the depot from the board first.", r.display.c_str());
        Say("CANNOT SELL IT YET", t, true, 6000); return;
    }
    double* acct = (double*)(site + MONEY);
    if (!Writable(acct, sizeof(double)) || !std::isfinite(*acct)) return;
    const double value = SellValue(id, r.type), owe = ItemNum("loan", id, 0), net = value - owe;
    if (net < 0 && *acct < -net) {
        snprintf(t, sizeof t, "You still owe %s on %s; it sells for %s. You need %s more in the account.",
                 Money(owe).c_str(), r.display.c_str(), Money(value).c_str(), Money(-net - *acct).c_str());
        Say("CANNOT SELL IT YET", t, true, 7000); return;
    }
    *acct += net;
    { std::lock_guard<std::mutex> lock(g_lock); ReadOwned(); g_owned.erase(Low(id)); SaveOwned(); }
    SetItemNum("loan", id, 0); SetItemNum("paid", id, 0);
    g_tagsDirty = true;
    if (owe > 0 && net >= 0) snprintf(t, sizeof t, "%s sold back for %s; %s paid off the loan, %s to you.", r.display.c_str(),
                                      Money(value).c_str(), Money(owe).c_str(), Money(net).c_str());
    else if (owe > 0) snprintf(t, sizeof t, "%s sold back for %s. You owed %s, so %s came out of your account to clear the loan.",
                               r.display.c_str(), Money(value).c_str(), Money(owe).c_str(), Money(-net).c_str());
    else snprintf(t, sizeof t, "%s sold back for %s. %s in the account.", r.display.c_str(), Money(value).c_str(), Money(*acct).c_str());
    Say("SOLD BACK", t, false, 7000);
    ml->Log(MOD, "sell back: %s for %.0f (loan %.0f), %.0f in the account", id.c_str(), value, owe, *acct);
}

static void StockShop();
static void DoRent(uintptr_t site, const std::string& id) {
    RowInfo r; char t[220];
    if (!LookUp(id, r) || !Sellable(r) || r.type != 0x100 || OwnedId(id) || IsRented(id)) return;
    std::set<std::string> rs = Rented(); rs.insert(Low(id)); SetState("rented", JoinIds(rs));
    std::set<std::string> ever = SplitIds(Get("rented ever")); ever.insert(Low(id)); SetState("rented ever", JoinIds(ever));
    g_tagsDirty = true;
    snprintf(t, sizeof t, "%s rented at %s per seat hour. Order it from the board's VEHICLES tab; return it on the card when you are done.",
             r.display.c_str(), Money(RentRate(id, r.type)).c_str());
    Say("RENTED", t, false, 8000);
    ml->Log(MOD, "rent: %s at %.0f per seat hour", id.c_str(), RentRate(id, r.type));
    (void)site;
}
static void DoReturn(uintptr_t site, const std::string& id) {
    RowInfo r; char t[200];
    if (!LookUp(id, r) || !IsRented(id)) return;
    if (HaveOne(site, id)) {
        snprintf(t, sizeof t, "%s is out on the site. Send it back to the depot from the board first.", r.display.c_str());
        Say("CANNOT RETURN IT YET", t, true, 6000); return;
    }
    std::set<std::string> rs = Rented(); rs.erase(Low(id)); SetState("rented", JoinIds(rs));
    g_tagsDirty = true;
    snprintf(t, sizeof t, "%s returned to the rental yard.", r.display.c_str());
    Say("RETURNED", t, false, 5000);
    ml->Log(MOD, "rent: %s returned", id.c_str());
}

static void OnTick(uintptr_t site) {
    if (site != g_site) g_lastTick = 0;                       // another site: no time across the load
    g_site = site;
    if (!site) return;
    StateTick();
    StockShop();
    ReadClock();
    AdminTick(site);
    const ULONGLONG now = GetTickCount64();
    if (ml->KeyPressed(MOD, "clock key")) { g_panel = !g_panel; ml->FreeMouse(MOD, g_panel || g_adminPanel); }
    {   // today's deal, once a session
        static bool told = false;
        if (!told && g_shopOnHint) {
            told = true;
            const std::string d = DealId(); RowInfo r;
            if (!d.empty() && LookUp(d, r)) {
                char t[200]; snprintf(t, sizeof t, "%s is %.0f%% off today: %s in the station's shop.", r.display.c_str(), DealPct(), Money(PriceNow(d, r.type)).c_str());
                Say("TODAY'S DEAL", t, false, 7000);
            }
        }
    }
    std::string sell, rent, ret;
    { std::lock_guard<std::mutex> lk(g_sellLock); sell.swap(g_wantSell); }
    { std::lock_guard<std::mutex> lk(g_rentLock); rent.swap(g_wantRent); ret.swap(g_wantReturn); }
    if (!sell.empty()) DoSellBack(site, sell);
    if (!rent.empty()) DoRent(site, rent);
    if (!ret.empty()) DoReturn(site, ret);
    if (g_wantIn.exchange(false) && !g_onClock) {
        g_onClock = true; g_shiftSec = 0; g_lastActive = now; g_havePos = false;
        { std::lock_guard<std::mutex> lk(g_shiftLock); g_shiftMats.clear(); g_shiftValue = g_shiftShare = g_shiftLoanCut = 0; g_shiftSales = 0; g_shiftBonus = g_shiftRent = 0; }
        SaveClock();
        char t[160]; snprintf(t, sizeof t, "Clocked in at %s an hour. Time counts while you are in a seat and working.", Money(Wage()).c_str());
        Say("ON THE CLOCK", t, false, 5000);
        ml->Log(MOD, "clocked in, %.0f an hour", Wage());
    }
    if (g_wantOut.exchange(false) && g_onClock) {
        Stub s; s.has = true; s.date = Stamp(); s.seat = g_shiftSec; s.wage = Wage(); s.gross = Earned();
        double* acct = (double*)(site + MONEY);
        const bool ok = Writable(acct, sizeof(double)) && std::isfinite(*acct);
        if (ok && s.gross > 0) {
            const double owe = TotalLoan();
            s.loanFromPay = owe > 0 ? PayLoans(std::min(owe, s.gross * LoanPct() / 100.0)) : 0;
            s.net = s.gross - s.loanFromPay;
            *acct += s.net;
        }
        {
            std::lock_guard<std::mutex> lk(g_shiftLock);
            s.value = g_shiftValue; s.share = g_shiftShare; s.loanFromSales = g_shiftLoanCut; s.sales = g_shiftSales; s.mats = g_shiftMats;
            s.bonus = g_shiftBonus; s.rent = g_shiftRent;
            g_shiftMats.clear(); g_shiftValue = g_shiftShare = g_shiftLoanCut = 0; g_shiftSales = 0; g_shiftBonus = g_shiftRent = 0;
        }
        s.loanLeft = TotalLoan(); s.account = ok ? *acct : 0;
        g_stub = s;
        SaveStubFile(s);
        MeterSave();
        ml->Log(MOD, "clocked out after %.0f s in a seat: gross %.0f, loan %.0f, net %.0f; sold %.0f (share %.0f) in %d sale(s); bonus %.0f, rent %.0f",
                s.seat, s.gross, s.loanFromPay, s.net, s.value, s.share, s.sales, s.bonus, s.rent);
        char t[200]; snprintf(t, sizeof t, "You worked %s and were paid %s. Your pay stub is on the card.", Hms(s.seat).c_str(), Money(s.net).c_str());
        Say("CLOCKED OUT", t, false, 7000);
        g_onClock = false; g_shiftSec = 0;
        SaveClock();
        g_tab = 3; g_panel = true; ml->FreeMouse(MOD, 1);   // show the stub
    }
    // at work or not: who sits where, whether anyone is at the controls
    ULONGLONG dt = g_lastTick ? now - g_lastTick : 0;
    if (dt > 1000) dt = 0;                                   // a pause, a load, the menu: no time
    bool active = InputMoved();
    double pos[3];
    if (ml->PlayerPos(site, pos)) {
        if (!g_havePos || std::fabs(pos[0] - g_lastPos[0]) + std::fabs(pos[1] - g_lastPos[1]) + std::fabs(pos[2] - g_lastPos[2]) > 0.3) {
            if (g_havePos) active = true;
            memcpy(g_lastPos, pos, sizeof pos); g_havePos = true;
        }
    }
    if (active || !g_lastActive) g_lastActive = now;
    const double idleMin = GetNum("idle minutes", 5);
    g_idle = idleMin > 0 && now - g_lastActive > (ULONGLONG)(idleMin * 60000);
    const std::string seat = SeatRow(site);
    const bool inSeat = InSeat(site);
    if (!g_idle && !seat.empty() && dt) {
        MeterAdd(seat, dt / 1000.0);                          // the machine's hour meter
        if (IsRented(seat)) {                                 // a rented machine: charged by the seat hour
            RowInfo r;
            if (LookUp(seat, r)) {
                g_rentAcc += RentRate(seat, r.type) * dt / 3600000.0;
                if (g_rentAcc >= 1) {
                    double* acct = (double*)(site + MONEY);
                    const double take = std::floor(g_rentAcc);
                    if (Writable(acct, sizeof(double)) && std::isfinite(*acct)) { *acct -= take; g_rentAcc -= take; if (g_onClock) g_shiftRent += take; }
                }
            }
        }
    }
    if (g_onClock) {
        g_seated = !On("seat time only", true) || inSeat;
        static double contractSec = 0;
        if (!g_idle && g_seated) {
            g_shiftSec += dt / 1000.0; g_career = CareerSec() + dt / 1000.0;
            if (inSeat) contractSec += dt / 1000.0;
        }
        if (contractSec >= 60) { ContractAdd(2, "", contractSec / 3600.0); contractSec = 0; }
        if (now - g_lastSave > 30000) { SaveClock(); MeterSave(); }
    } else {
        static ULONGLONG meterSave = 0;
        if (now - meterSave > 30000) { meterSave = now; MeterSave(); }
    }
    g_lastTick = now;
}

// ---- RGC look: the red mark, and a few drawing helpers on the paper
static const char* const CREW = "REALISTIC GAMING CREW";
static ImFont* FBlack() { return paper::fBlack ? paper::fBlack : ImGui::GetFont(); }
static ImFont* FBold() { return paper::fBold ? paper::fBold : ImGui::GetFont(); }
static ImFont* FLabel() { return paper::fLabel ? paper::fLabel : ImGui::GetFont(); }
static ImFont* FMono() { return paper::fMonoBold ? paper::fMonoBold : FBold(); }
static void TextAt(ImDrawList* dl, ImFont* f, float size, ImVec2 at, ImU32 c, const char* t) { dl->AddText(f, size, at, c, t); }
static ImVec2 Measure(ImFont* f, float size, const char* t) { return f->CalcTextSizeA(size, FLT_MAX, 0, t); }
// a row on the card: label ........ value
static void CardRow(const char* label, const char* value, ImU32 valueCol = paper::kInk, bool bold = false) {
    const float k = paper::S();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float size = paper::kLabel * k, w = ImGui::GetContentRegionAvail().x, h = 26 * k;
    const ImVec2 p = ImGui::GetCursorScreenPos();
    ImFont* lf = bold ? FBlack() : FLabel();
    const ImVec2 ls = Measure(lf, size, label), vs = Measure(bold ? FBlack() : FBold(), size, value);
    TextAt(dl, lf, size, ImVec2(p.x, p.y + (h - ls.y) * 0.5f), paper::kInk, label);
    TextAt(dl, bold ? FBlack() : FBold(), size, ImVec2(p.x + w - vs.x, p.y + (h - vs.y) * 0.5f), valueCol, value);
    paper::Leader(dl, p.x + ls.x + 8 * k, p.x + w - vs.x - 8 * k, p.y + h * 0.5f + ls.y * 0.3f);
    ImGui::Dummy(ImVec2(w, h));
}
static void SubHead(const char* t) {                       // small red caps over a thin rule
    const float k = paper::S();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ImGui::Dummy(ImVec2(0, 6 * k));
    const ImVec2 p = ImGui::GetCursorScreenPos(); const float w = ImGui::GetContentRegionAvail().x;
    const ImVec2 ts = Measure(FBold(), 13.5f * k, t);
    TextAt(dl, FBold(), 13.5f * k, p, paper::kRed, t);
    dl->AddRectFilled(ImVec2(p.x, p.y + ts.y + 3 * k), ImVec2(p.x + w, p.y + ts.y + 4.5f * k), paper::kRule);
    ImGui::Dummy(ImVec2(w, ts.y + 8 * k));
}
// a big button: red filled (clock out) or inked (clock in)
static bool BigButton(const char* id, const char* text, bool red, float hh = 48) {
    const float k = paper::S();
    const float w = ImGui::GetContentRegionAvail().x, h = hh * k;
    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + w, a.y + h);
    const bool clicked = ImGui::InvisibleButton(id, ImVec2(w, h));
    const bool hov = ImGui::IsItemHovered(), held = ImGui::IsItemActive();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const ImU32 ink = red ? paper::kRed : paper::kInk;
    dl->AddRectFilled(ImVec2(a.x + 3 * k, a.y + 3 * k), ImVec2(b.x + 3 * k, b.y + 3 * k), paper::Col(paper::kInk, 0.25f));
    const ImVec2 o = held ? ImVec2(2 * k, 2 * k) : ImVec2(0, 0);
    dl->AddRectFilled(ImVec2(a.x + o.x, a.y + o.y), ImVec2(b.x + o.x, b.y + o.y), hov ? paper::Col(ink, 0.88f) : ink);
    const float size = (hh >= 40 ? 19 : 14.5f) * k;
    const ImVec2 ts = Measure(FBlack(), size, text);
    TextAt(dl, FBlack(), size, ImVec2(a.x + o.x + (w - ts.x) * 0.5f, a.y + o.y + (h - ts.y) * 0.5f), paper::kPaper, text);
    return clicked;
}
// a small outlined button with a set width
static bool SmallButton(const char* id, const char* text, float w, bool red) {
    const float k = paper::S(), h = 28 * k;
    const ImVec2 a = ImGui::GetCursorScreenPos(), b(a.x + w, a.y + h);
    const bool clicked = ImGui::InvisibleButton(id, ImVec2(w, h));
    const bool hov = ImGui::IsItemHovered();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const ImU32 ink = red ? paper::kRed : paper::kInk;
    if (red) dl->AddRectFilled(a, b, hov ? paper::Col(ink, 0.88f) : ink);
    else { if (hov) dl->AddRectFilled(a, b, paper::Col(ink, 0.10f)); paper::Frame(dl, a, b, paper::Px(1.5f), ink); }
    const float size = 12.5f * k; const ImVec2 ts = Measure(FBlack(), size, text);
    TextAt(dl, FBlack(), size, ImVec2(a.x + (w - ts.x) * 0.5f, a.y + (h - ts.y) * 0.5f), red ? paper::kPaper : ink, text);
    return clicked;
}

// The top of whatever the game shows in the bottom-left corner (its machine card: name, RANGE, speed), so the chip
// can sit just above it instead of over it. The card is one of the game's own windows in this context: the lowest
// visible, non-RGC window whose left edge is in the left quarter and whose bottom is near the screen's bottom. Its
// height changes with the machine and it is gone on foot, so it is looked up every frame (last frame's rect is fine).
// Nothing found: disp.y, the chip goes back to the corner.
static float CornerCardTop(const ImVec2& disp, float k) {
    ImGuiContext* g = ImGui::GetCurrentContext();
    if (!g) return disp.y;
    float top = disp.y;
    static bool logged = false;
    for (ImGuiWindow* w : g->Windows) {
        if (!w || w->Hidden || !(w->Active || w->WasActive) || w->LastFrameActive < g->FrameCount - 1) continue;
        if (w->Flags & (ImGuiWindowFlags_ChildWindow | ImGuiWindowFlags_Tooltip | ImGuiWindowFlags_Popup)) continue;
        if (strncmp(w->Name, "##rgc", 5) == 0 || strncmp(w->Name, "##Foreground", 12) == 0 || strncmp(w->Name, "##Background", 12) == 0) continue;
        const ImRect r = w->Rect();
        if (r.GetWidth() < 20 * k || r.GetHeight() < 10 * k) continue;            // empty helpers
        if (r.Min.x > disp.x * 0.25f || r.Max.y < disp.y - 60 * k) continue;        // not in the bottom-left corner
        if (r.GetHeight() > disp.y * 0.5f) continue;                                // a big panel, not a card
        if (!logged && ml) {
            ml->Log(MOD, "chip: sits over the game's corner window '%s' (%.0f,%.0f to %.0f,%.0f)", w->Name, r.Min.x, r.Min.y, r.Max.x, r.Max.y);
            logged = true;
        }
        top = std::min(top, r.Min.y);
    }
    return top;
}

static void DrawChip() {                                   // [RGC] * ON THE CLOCK  0:42:10  $210
    const float k = paper::S();
    ImDrawList* fg = ImGui::GetForegroundDrawList();
    const ImVec2 disp = ImGui::GetIO().DisplaySize;
    const float cardTop = CornerCardTop(disp, k);           // disp.y when the corner is clear
    const bool running = !g_idle && g_seated;
    const char* state = g_idle ? "PAUSED, IDLE" : !g_seated ? "ON FOOT, NOT COUNTING" : "ON THE CLOCK";
    char t[128];
    snprintf(t, sizeof t, "%s   %s   %s", state, Hms(g_shiftSec).c_str(), Money(Earned()).c_str());
    const float size = 17 * k, pad = 10 * k, mark = 20 * k, dot = running ? 16 * k : 0;
    const ImVec2 ts = Measure(FBold(), size, t), ms = Measure(FBlack(), mark, "RGC");
    const float h = std::max(ts.y, ms.y) + 2 * pad;
    // just above the game's corner card (8 px clear of it), or in the corner as before when there is none
    const float bottom = cardTop < disp.y ? cardTop - 8 * k : disp.y - 18 * k;
    const ImVec2 a(18 * k, bottom - h), split(a.x + ms.x + 2 * pad, a.y), b(split.x + dot + ts.x + 2 * pad, a.y + h);
    fg->AddRectFilled(ImVec2(a.x + 3 * k, a.y + 3 * k), ImVec2(b.x + 3 * k, b.y + 3 * k), IM_COL32(0, 0, 0, 70));
    fg->AddRectFilled(a, ImVec2(split.x, b.y), paper::kRed);
    fg->AddRectFilledMultiColor(split, b, paper::kPaperTop, paper::kPaperTop, paper::kPaperBot, paper::kPaperBot);
    fg->AddRect(a, b, paper::kInk, 0, 0, std::max(1.0f, 1.5f * k));
    TextAt(fg, FBlack(), mark, ImVec2(a.x + pad, a.y + (h - ms.y) * 0.5f), paper::kPaper, "RGC");
    if (running && (GetTickCount64() / 600) % 2 == 0) fg->AddCircleFilled(ImVec2(split.x + pad + 4 * k, a.y + h * 0.5f), 4 * k, paper::kRed);
    TextAt(fg, FBold(), size, ImVec2(split.x + pad + dot, a.y + (h - ts.y) * 0.5f), running ? paper::kInk : paper::kMuted, t);
}

static void TabTimeCard(float w) {
    const float k = paper::S();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    {   // the shift: a big time, and a stamp for the state
        const bool running = g_onClock && !g_idle && g_seated;
        const char* state = !g_onClock ? "OFF THE CLOCK" : g_idle ? "PAUSED, IDLE" : !g_seated ? "ON FOOT" : "ON THE CLOCK";
        const ImU32 sc = running ? paper::kRed : paper::kMuted;
        const std::string hms = Hms(g_onClock ? g_shiftSec : 0);
        const float tsz = 50 * k, ssz = 15 * k;
        const ImVec2 p = ImGui::GetCursorScreenPos(), ts = Measure(FMono(), tsz, hms.c_str()), ss = Measure(FBlack(), ssz, state);
        const float boxH = ts.y + 22 * k;
        dl->AddRectFilled(p, ImVec2(p.x + w, p.y + boxH), paper::Col(paper::kInk, 0.06f));
        paper::Frame(dl, p, ImVec2(p.x + w, p.y + boxH), paper::Px(1.5f), paper::kRule);
        TextAt(dl, FMono(), tsz, ImVec2(p.x + 18 * k, p.y + (boxH - ts.y) * 0.5f), g_onClock ? paper::kInk : paper::kMuted, hms.c_str());
        const ImVec2 sa(p.x + w - ss.x - 30 * k, p.y + (boxH - ss.y) * 0.5f - 7 * k), sb(p.x + w - 14 * k, sa.y + ss.y + 14 * k);
        dl->AddRect(sa, sb, sc, 0, 0, 2.5f * k);
        TextAt(dl, FBlack(), ssz, ImVec2(sa.x + 8 * k, sa.y + 7 * k), sc, state);
        if (running && (GetTickCount64() / 600) % 2 == 0) dl->AddCircleFilled(ImVec2(sa.x - 12 * k, (sa.y + sb.y) * 0.5f), 5 * k, paper::kRed);
        ImGui::Dummy(ImVec2(w, boxH + 12 * k));
    }
    char v[64];
    snprintf(v, sizeof v, "%s / hour", Money(Wage()).c_str());           CardRow("Hourly wage", v);
    if (g_onClock) { snprintf(v, sizeof v, "%s", Money(Earned()).c_str()); CardRow("Earned this shift", v, paper::kRed); }
    if (g_site && Readable((void*)(g_site + MONEY), 8)) { snprintf(v, sizeof v, "%s", Money(*(const double*)(g_site + MONEY)).c_str()); CardRow("Your account", v); }
    snprintf(v, sizeof v, "%.1f h", CareerSec() / 3600.0);                CardRow("Certified hours", v);
    const double owe = TotalLoan();
    if (owe > 0) { snprintf(v, sizeof v, "%s", Money(owe).c_str());       CardRow("Loan balance", v, paper::kRed); }
    {
        const std::string d = DealId(); RowInfo r;
        if (!d.empty() && LookUp(d, r)) { snprintf(v, sizeof v, "%s  -%.0f%%", r.display.c_str(), DealPct()); CardRow("Today's deal", v, paper::kRed); }
    }
    ImGui::Dummy(ImVec2(0, 12 * k));
    if (!g_onClock) { if (BigButton("##in", "CLOCK IN", false)) g_wantIn = true; }
    else if (BigButton("##out", "CLOCK OUT & GET PAID", true)) g_wantOut = true;
    ImGui::Dummy(ImVec2(0, 10 * k));
    char keyName[32] = ""; ml->KeyName(MOD, "clock key", keyName, sizeof keyName);
    const double idleMin = GetNum("idle minutes", 5);
    char line[260];
    snprintf(line, sizeof line, "%sTime counts in a machine's seat%s%s. Certified hours unlock the bigger machines in the shop. %s opens and closes the card.",
             On("seat time only", true) ? "" : "", On("seat time only", true) ? "" : " or on foot",
             idleMin > 0 ? (std::string(", and pauses after ") + std::to_string((int)idleMin) + " min without any input").c_str() : "", keyName);
    paper::Note(line);
}

static std::string g_sellAsk; static ULONGLONG g_sellAskUntil = 0;
static std::string g_rentAsk; static ULONGLONG g_rentAskUntil = 0;
// a list row: a name, a line under it, a button at the right; true when the button was pressed
static bool ListRow(const std::string& key, const std::string& name, const std::string& sub, ImU32 subCol,
                    const char* button, bool hot, float bw) {
    const float k = paper::S(), rowH = 46 * k;
    ImDrawList* cl = ImGui::GetWindowDrawList();
    const ImVec2 p = ImGui::GetCursorScreenPos(); const float cw = ImGui::GetContentRegionAvail().x;
    TextAt(cl, FBold(), paper::kLabel * k, ImVec2(p.x, p.y + 4 * k), paper::kInk, name.c_str());
    TextAt(cl, FLabel(), paper::kSmall * k, ImVec2(p.x, p.y + 24 * k), subCol, sub.c_str());
    bool pressed = false;
    if (button) {
        ImGui::SetCursorScreenPos(ImVec2(p.x + cw - bw, p.y + 8 * k));
        pressed = SmallButton(("##" + key).c_str(), button, bw, hot);
    }
    cl->AddRectFilled(ImVec2(p.x, p.y + rowH - 3 * k), ImVec2(p.x + cw, p.y + rowH - 2 * k), paper::Col(paper::kRule, 0.6f));
    ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + rowH));
    return pressed;
}
static void DrawAdmin();
static std::string MyId();
static void SetClip(const std::string& t);
static std::mutex g_adminLock;
static bool g_wantRedeem;
static void TabFleet(float w) {
    const float k = paper::S(), bw = 150 * k;
    const ULONGLONG now = GetTickCount64();
    struct Item { std::string id, name; uint16_t type; };
    std::vector<Item> mine, rented, forRent;
    const std::set<std::string> rs = Rented();
    {
        std::lock_guard<std::mutex> lk(g_rowsLock);
        Refresh();
        for (auto& r : g_rows) {
            if (!Sellable(r)) continue;
            const std::string low = Low(r.id);
            if (rs.count(low)) rented.push_back({ r.id, r.display, r.type });
        }
    }
    for (auto& id : OwnedList()) { RowInfo r; if (LookUp(id, r) && Sellable(r)) mine.push_back({ r.id, r.display, r.type }); }
    {
        std::lock_guard<std::mutex> lk(g_rowsLock);
        for (auto& r : g_rows) if (Sellable(r) && r.type == 0x100 && !rs.count(Low(r.id)) && !g_owned.count(Low(r.id))) forRent.push_back({ r.id, r.display, r.type });
    }
    const float rowH = 46 * k, headH = 36 * k;
    const float want = (mine.size() + rented.size() + forRent.size()) * rowH + headH * (1 + !rented.empty() + !forRent.empty()) +
                       (mine.empty() ? 44 * k : 0) + 4 * k;
    const float listH = std::min(want, 430 * k);
    ImGui::PushStyleColor(ImGuiCol_ChildBg, ImVec4(0, 0, 0, 0));
    {   // the player's RGC ID (the host needs it for a deed) and REDEEM A DEED
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const ImVec2 p = ImGui::GetCursorScreenPos();
        const std::string id = MyId();
        TextAt(dl, FBold(), 12.5f * k, ImVec2(p.x, p.y), paper::kRed, "YOUR RGC ID");
        TextAt(dl, FMono(), 22 * k, ImVec2(p.x, p.y + 15 * k), paper::kInk, id.c_str());
        const float b2 = 118 * k;
        ImGui::SetCursorScreenPos(ImVec2(p.x + w - b2 * 2 - 8 * k, p.y + 8 * k));
        if (SmallButton("##copyid", "COPY ID", b2, false)) { SetClip(id); Say("RGC ID COPIED", "Send it to the host to get a machine assigned to you.", false, 4000); }
        ImGui::SetCursorScreenPos(ImVec2(p.x + w - b2, p.y + 8 * k));
        if (SmallButton("##redeem", "REDEEM A CODE", b2, true)) { std::lock_guard<std::mutex> lk(g_adminLock); g_wantRedeem = true; }
        ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 46 * k));
        ImGui::Dummy(ImVec2(w, 0));
    }
    ImGui::BeginChild("##fleet", ImVec2(w, listH), 0, want > listH ? 0 : ImGuiWindowFlags_NoScrollbar);
    SubHead("MY MACHINES");
    if (mine.empty()) paper::Note("Nothing bought yet. Mod machines are sold in the forward station's SHOP tab.");
    for (auto& it : mine) {
        const double hours = MeterSec(it.id) / 3600.0, value = SellValue(it.id, it.type), loan = ItemNum("loan", it.id, 0);
        char sub[160];
        if (loan > 0) snprintf(sub, sizeof sub, "%.1f h  ·  sells for %s  ·  owes %s", hours, Money(value).c_str(), Money(loan).c_str());
        else snprintf(sub, sizeof sub, "%.1f h on the meter  ·  sells for %s", hours, Money(value).c_str());
        const bool asking = g_sellAsk == it.id && now < g_sellAskUntil;
        if (ListRow("sell" + it.id, it.name, sub, loan > 0 ? paper::kRed : paper::kMuted, asking ? "CONFIRM SELL" : "SELL BACK", asking, bw)) {
            if (asking) { std::lock_guard<std::mutex> lk(g_sellLock); g_wantSell = it.id; g_sellAsk.clear(); }
            else { g_sellAsk = it.id; g_sellAskUntil = now + 6000; }
        }
    }
    if (!rented.empty()) {
        SubHead("RENTED");
        for (auto& it : rented) {
            char sub[160]; snprintf(sub, sizeof sub, "%s per seat hour  ·  %.1f h on the meter", Money(RentRate(it.id, it.type)).c_str(), MeterSec(it.id) / 3600.0);
            if (ListRow("ret" + it.id, it.name, sub, paper::kRed, "RETURN", false, bw)) { std::lock_guard<std::mutex> lk(g_rentLock); g_wantReturn = it.id; }
        }
    }
    if (!forRent.empty()) {
        SubHead("RENT A MACHINE");
        for (auto& it : forRent) {
            char sub[160]; snprintf(sub, sizeof sub, "%s per seat hour  ·  no certification needed", Money(RentRate(it.id, it.type)).c_str());
            const bool asking = g_rentAsk == it.id && now < g_rentAskUntil;
            if (ListRow("rent" + it.id, it.name, sub, paper::kMuted, asking ? "CONFIRM RENT" : "RENT", asking, bw)) {
                if (asking) { std::lock_guard<std::mutex> lk(g_rentLock); g_wantRent = it.id; g_rentAsk.clear(); }
                else { g_rentAsk = it.id; g_rentAskUntil = now + 6000; }
            }
        }
    }
    ImGui::Dummy(ImVec2(0, 0));
    ImGui::EndChild();
    ImGui::PopStyleColor();
    char line[260];
    snprintf(line, sizeof line, "Selling back pays %.0f%% of what you paid, less %.0f%% per 100 machine hours (to half at most) and less what you owe. Rentals are charged while you sit in them. Send a machine back to the depot before selling or returning it.",
             GetNum("sell back percent", 60), GetNum("wear per 100 hours", 5));
    ImGui::Dummy(ImVec2(0, 6 * k));
    paper::Note(line);
}

static void TabContracts(float w) {
    const float k = paper::S();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    ContractDay();
    const auto cs = TodaysContracts();
    SubHead("TODAY'S CONTRACTS  ·  THE SAME FOR THE WHOLE CREW");
    for (int i = 0; i < 3; i++) {
        const Contract& c = cs[i];
        double prog; bool paid; ContractGet(i + 1, prog, paid);
        const ImVec2 p = ImGui::GetCursorScreenPos();
        const std::string title = ContractTitle(c);
        TextAt(dl, FBlack(), 17 * k, ImVec2(p.x, p.y), paid ? paper::kMuted : paper::kInk, title.c_str());
        const std::string bonus = Money(c.bonus);
        const ImVec2 bs = Measure(FBlack(), 17 * k, bonus.c_str());
        TextAt(dl, FBlack(), 17 * k, ImVec2(p.x + w - bs.x, p.y), paid ? paper::kMuted : paper::kRed, bonus.c_str());
        // the bar
        const float by = p.y + 28 * k, bh = 14 * k;
        const float frac = (float)std::min(1.0, c.goal > 0 ? prog / c.goal : 0);
        dl->AddRectFilled(ImVec2(p.x, by), ImVec2(p.x + w, by + bh), paper::Col(paper::kInk, 0.08f));
        dl->AddRectFilled(ImVec2(p.x, by), ImVec2(p.x + w * frac, by + bh), paid ? paper::kMuted : paper::kRed);
        paper::Frame(dl, ImVec2(p.x, by), ImVec2(p.x + w, by + bh), paper::Px(1.2f), paper::kRule);
        char v[96];
        if (c.kind == 0) snprintf(v, sizeof v, "%.1f of %.0f t", prog, c.goal);
        else if (c.kind == 1) snprintf(v, sizeof v, "%s of %s", Money(prog).c_str(), Money(c.goal).c_str());
        else snprintf(v, sizeof v, "%.1f of %.0f h", prog, c.goal);
        TextAt(dl, FLabel(), paper::kSmall * k, ImVec2(p.x, by + bh + 4 * k), paper::kMuted, v);
        if (paid) {                                          // a stamp
            const char* st = "PAID";
            const ImVec2 ss = Measure(FBlack(), 15 * k, st);
            const ImVec2 sa(p.x + w - ss.x - 18 * k, by + bh + 2 * k), sb(p.x + w, sa.y + ss.y + 8 * k);
            dl->AddRect(sa, sb, paper::kRed, 0, 0, 2.2f * k);
            TextAt(dl, FBlack(), 15 * k, ImVec2(sa.x + 9 * k, sa.y + 4 * k), paper::kRed, st);
        }
        ImGui::Dummy(ImVec2(w, 72 * k));
    }
    paper::Note(On("contracts need the clock", true)
        ? "Contracts count what you sell and the hours you run machines while you are on the clock. The bonus is paid the moment one is done. New contracts every day at midnight."
        : "Contracts count what you sell and the hours you run machines. The bonus is paid the moment one is done. New contracts every day at midnight.");
}

static void TabStub(float w) {
    const float k = paper::S();
    if (!g_stub.has) { SubHead("PAY STUB"); paper::Note("No pay stub yet. Clock out to get paid; the stub shows your hours, your pay and what you sold."); return; }
    const Stub& s = g_stub;
    char head[96]; snprintf(head, sizeof head, "PAY STUB  ·  %s", s.date.c_str());
    SubHead(head);
    char v[64];
    CardRow("Seat time", Hms(s.seat).c_str());
    snprintf(v, sizeof v, "%s / hour", Money(s.wage).c_str()); CardRow("Hourly wage", v);
    CardRow("Gross pay", Money(s.gross).c_str());
    if (s.loanFromPay > 0) { snprintf(v, sizeof v, "-%s", Money(s.loanFromPay).c_str()); CardRow("Loan payment", v, paper::kRed); }
    CardRow("NET PAY", Money(s.net).c_str(), paper::kRed, true);
    if (s.bonus > 0) CardRow("Contract bonuses (paid)", Money(s.bonus).c_str(), paper::kRed);
    if (s.rent > 0) { snprintf(v, sizeof v, "-%s", Money(s.rent).c_str()); CardRow("Rental charges", v, paper::kRed); }
    snprintf(head, sizeof head, "SOLD THIS SHIFT  ·  %d SALE%s", s.sales, s.sales == 1 ? "" : "S");
    SubHead(head);
    if (s.mats.empty()) paper::Note("Nothing sold this shift.");
    for (auto& m : s.mats) { snprintf(v, sizeof v, "%.2f t", m.second); CardRow(m.first.c_str(), v); }
    if (s.sales > 0) {
        CardRow("Sales total", Money(s.value).c_str());
        CardRow("Your share", Money(s.share).c_str(), paper::kRed);
        if (s.loanFromSales > 0) { snprintf(v, sizeof v, "-%s", Money(s.loanFromSales).c_str()); CardRow("Loan from sales", v, paper::kRed); }
    }
    ImGui::Dummy(ImVec2(0, 4 * k));
    if (s.loanLeft > 0) CardRow("Loan balance", Money(s.loanLeft).c_str(), paper::kRed);
    CardRow("Account after", Money(s.account).c_str());
    ImGui::Dummy(ImVec2(0, 6 * k));
    paper::Note("Every pay stub is also saved in mod_configs\\rgc_paystubs.txt.");
    (void)w;
}

static std::string g_payTo, g_amountText;
static bool g_confirmCheck, g_confirmFree;
static std::mutex g_bankLock;
static std::string g_wantTo;
static long long g_wantAmount;
static bool g_wantFree, g_adminKey;
static bool IsHost();
static bool On(const char* name, bool def);
static std::string GetClip();
static void TabBank(float w) {
    const float k = paper::S();
    ImDrawList* dl = ImGui::GetWindowDrawList();
    const float b2 = 128 * k;
    char v[96];
    if (g_site && Readable((void*)(g_site + MONEY), 8)) CardRow("Your account", Money(*(const double*)(g_site + MONEY)).c_str(), paper::kInk, true);
    {   // your ID, and redeem
        const ImVec2 p = ImGui::GetCursorScreenPos();
        const std::string id = MyId();
        TextAt(dl, FBold(), 12.5f * k, ImVec2(p.x, p.y + 4 * k), paper::kRed, "YOUR RGC ID");
        TextAt(dl, FMono(), 22 * k, ImVec2(p.x, p.y + 19 * k), paper::kInk, id.c_str());
        ImGui::SetCursorScreenPos(ImVec2(p.x + w - b2 * 2 - 8 * k, p.y + 12 * k));
        if (SmallButton("##bcopyid", "COPY ID", b2, false)) { SetClip(id); Say("RGC ID COPIED", "Send it to whoever is paying you.", false, 4000); }
        ImGui::SetCursorScreenPos(ImVec2(p.x + w - b2, p.y + 12 * k));
        if (SmallButton("##bredeem", "REDEEM A CODE", b2, true)) { std::lock_guard<std::mutex> lk(g_adminLock); g_wantRedeem = true; }
        ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 52 * k));
        ImGui::Dummy(ImVec2(w, 0));
    }
    SubHead("WRITE A CHECK");
    {   // pay to
        const ImVec2 p = ImGui::GetCursorScreenPos();
        TextAt(dl, FBold(), 12.5f * k, ImVec2(p.x, p.y + 2 * k), paper::kMuted, "PAY TO");
        TextAt(dl, FMono(), 22 * k, ImVec2(p.x, p.y + 17 * k), g_payTo.empty() ? paper::kMuted : paper::kInk, g_payTo.empty() ? "--------" : g_payTo.c_str());
        ImGui::SetCursorScreenPos(ImVec2(p.x + w - b2, p.y + 10 * k));
        if (SmallButton("##payto", "PASTE RGC ID", b2, false)) {
            std::string c = GetClip(), id;
            for (char ch : c) if (isalnum((unsigned char)ch)) id += (char)toupper((unsigned char)ch);
            if (id.size() == 8) { g_payTo = id; g_confirmCheck = g_confirmFree = false; }
            else Say("NO RGC ID ON THE CLIPBOARD", "Copy the other player's 8-letter RGC ID (their card, BANK tab), then press PASTE RGC ID.", true, 6000);
        }
        ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 50 * k));
        ImGui::Dummy(ImVec2(w, 0));
    }
    {   // amount: typed, or the quick buttons
        const ImVec2 p = ImGui::GetCursorScreenPos();
        TextAt(dl, FBold(), 12.5f * k, ImVec2(p.x, p.y + 2 * k), paper::kMuted, "AMOUNT ($)");
        ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 17 * k));
        char buf[16]; snprintf(buf, sizeof buf, "%s", g_amountText.c_str());
        ImGui::PushStyleColor(ImGuiCol_FrameBg, ImVec4(1, 1, 1, 0.35f));
        ImGui::PushStyleColor(ImGuiCol_FrameBgHovered, ImVec4(1, 1, 1, 0.5f));
        ImGui::PushStyleColor(ImGuiCol_FrameBgActive, ImVec4(1, 1, 1, 0.6f));
        ImGui::PushStyleColor(ImGuiCol_Text, ImGui::ColorConvertU32ToFloat4(paper::kInk));
        ImGui::PushStyleColor(ImGuiCol_Border, ImGui::ColorConvertU32ToFloat4(paper::kInk));
        ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize, 2 * k);
        ImGui::PushStyleVar(ImGuiStyleVar_FrameRounding, 0);
        ImGui::PushStyleVar(ImGuiStyleVar_FramePadding, ImVec2(8 * k, 4 * k));
        ImGui::PushFont(FMono(), 20 * k);
        ImGui::SetNextItemWidth(180 * k);
        if (ImGui::InputText("##amount", buf, 10, ImGuiInputTextFlags_CharsDecimal)) {
            std::string d; for (char* c = buf; *c; c++) if (isdigit((unsigned char)*c)) d += *c;
            while (d.size() > 1 && d[0] == '0') d.erase(d.begin());
            g_amountText = d; g_confirmCheck = g_confirmFree = false;
        }
        ImGui::PopFont();
        ImGui::PopStyleVar(3);
        ImGui::PopStyleColor(5);
        const float qb = 62 * k; float x = p.x + w - qb * 4 - 6 * k * 3;
        static const char* ql[4] = { "+1K", "+10K", "+100K", "CLEAR" };
        static const long long qv[4] = { 1000, 10000, 100000, 0 };
        for (int i = 0; i < 4; i++) {
            ImGui::SetCursorScreenPos(ImVec2(x, p.y + 19 * k));
            if (SmallButton((std::string("##q") + ql[i]).c_str(), ql[i], qb, false)) {
                const long long cur = atoll(g_amountText.c_str());
                const long long nv = qv[i] ? std::min(cur + qv[i], 999999999LL) : 0;
                g_amountText = nv ? std::to_string(nv) : ""; g_confirmCheck = g_confirmFree = false;
            }
            x += qb + 6 * k;
        }
        ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 58 * k));
        ImGui::Dummy(ImVec2(w, 0));
    }
    const long long amount = atoll(g_amountText.c_str());
    const bool ready = !g_payTo.empty() && amount > 0;
    if (g_confirmCheck) snprintf(v, sizeof v, "CONFIRM: %s TO %s", Money((double)amount).c_str(), g_payTo.c_str());
    else snprintf(v, sizeof v, "WRITE CHECK%s", ready ? (" FOR " + Money((double)amount)).c_str() : "");
    if (BigButton("##writecheck", v, ready, 44)) {
        if (!ready) Say("NOT YET", "Paste the other player's RGC ID and put in an amount first.", true, 5000);
        else if (!g_confirmCheck) { g_confirmCheck = true; g_confirmFree = false; }
        else { std::lock_guard<std::mutex> lk(g_bankLock); g_wantTo = g_payTo; g_wantAmount = amount; g_wantFree = false; g_confirmCheck = false; g_amountText.clear(); }
    }
    if (g_adminKey && IsHost()) {   // the host: a check from the yard, free
        ImGui::Dummy(ImVec2(0, 2 * k));
        if (g_confirmFree) snprintf(v, sizeof v, "CONFIRM: %s FROM THE YARD", Money((double)amount).c_str());
        else snprintf(v, sizeof v, "HOST: CHECK FROM THE YARD (FREE)");
        if (BigButton("##freecheck", v, false, 36)) {
            if (!ready) Say("NOT YET", "Paste the player's RGC ID and put in an amount first.", true, 5000);
            else if (!g_confirmFree) { g_confirmFree = true; g_confirmCheck = false; }
            else { std::lock_guard<std::mutex> lk(g_bankLock); g_wantTo = g_payTo; g_wantAmount = amount; g_wantFree = true; g_confirmFree = false; g_amountText.clear(); }
        }
    }
    const std::string last = Get("last check");
    if (!last.empty()) {
        SubHead("LAST CHECK YOU WROTE");
        const ImVec2 p = ImGui::GetCursorScreenPos();
        std::vector<std::string> lf; std::string cur;
        for (char c : last + ":") { if (c == ':') { lf.push_back(cur); cur.clear(); } else cur += c; }
        const std::string shown = lf.size() >= 3 ? Money(atof(lf[2].c_str())) + " to " + lf[1] : last.substr(0, 24);
        TextAt(dl, FBold(), 17 * k, ImVec2(p.x, p.y + 5 * k), paper::kInk, shown.c_str());
        ImGui::SetCursorScreenPos(ImVec2(p.x + w - 96 * k, p.y + 2 * k));
        if (SmallButton("##copylast", "COPY AGAIN", 96 * k, false)) { SetClip(last); Say("CHECK COPIED", "Send it to the player it is made out to.", false, 4000); }
        ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 32 * k));
        ImGui::Dummy(ImVec2(w, 0));
    }
    SubHead("HISTORY");
    {
        std::string log = Get("bank log"), cur; int n = 0;
        for (char c : log + "|") {
            if (c != '|') { cur += c; continue; }
            if (cur.empty()) continue;
            const size_t a = cur.find("  "), b = a == std::string::npos ? a : cur.find("  ", a + 2);
            if (b != std::string::npos) {
                const std::string when = cur.substr(0, a), money = cur.substr(a + 2, b - a - 2), who = cur.substr(b + 2);
                const ImVec2 p = ImGui::GetCursorScreenPos();
                TextAt(dl, FMono(), 13.5f * k, ImVec2(p.x, p.y), paper::kMuted, when.c_str());
                TextAt(dl, FBold(), 14.5f * k, ImVec2(p.x + 110 * k, p.y), paper::kInk, who.c_str());
                const ImVec2 ms = Measure(FBold(), 14.5f * k, money.c_str());
                TextAt(dl, FBold(), 14.5f * k, ImVec2(p.x + w - ms.x, p.y), money[0] == '+' ? ImU32(IM_COL32(40, 110, 50, 255)) : paper::kRed, money.c_str());
                ImGui::Dummy(ImVec2(w, 21 * k)); n++;
            }
            cur.clear();
        }
        if (!n) paper::Note("No checks yet.");
    }
    ImGui::Dummy(ImVec2(0, 6 * k));
    paper::Note("The money leaves your account when you write the check. Send the code to the player; they copy it and press REDEEM A CODE. Each check works once, only for that RGC ID. Lost the code? COPY AGAIN.");
}
static void DrawClock() {
    const float k = paper::S();
    const ImVec2 disp = ImGui::GetIO().DisplaySize;
    if (g_onClock) DrawChip();
    if (!g_panel) return;
    ImGui::SetNextWindowSize(ImVec2(500 * k, 0), ImGuiCond_Always);
    ImGui::SetNextWindowPos(ImVec2(disp.x * 0.5f, disp.y * 0.45f), ImGuiCond_Appearing, ImVec2(0.5f, 0.5f));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(26 * k, 22 * k));
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(8 * k, 4 * k));
    if (ImGui::Begin("##rgc_timeclock", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize |
                     ImGuiWindowFlags_NoCollapse | ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_AlwaysAutoResize)) {
        paper::Sheet();
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const float w = ImGui::GetContentRegionAvail().x;
        ImGui::Dummy(ImVec2(0, 10 * k));
        // header: big red RGC, the crew's name and the card's title beside it, a red X at the right
        const char* title = g_tab == 1 ? "CONTRACTS" : g_tab == 2 ? "MY FLEET" : g_tab == 3 ? "PAY STUB" : g_tab == 4 ? "BANK" : "TIME CARD";
        const ImVec2 h0 = ImGui::GetCursorScreenPos();
        const float big = 54 * k;
        const ImVec2 rs = Measure(FBlack(), big, "RGC");
        TextAt(dl, FBlack(), big, h0, paper::kRed, "RGC");
        const float x2 = h0.x + rs.x + 14 * k;
        dl->AddRectFilled(ImVec2(x2 - 7 * k, h0.y + 8 * k), ImVec2(x2 - 5 * k, h0.y + rs.y - 8 * k), paper::kRule);
        const float capsSize = 13.5f * k, titleSize = 27 * k;
        const ImVec2 cs = Measure(FBold(), capsSize, CREW), tts = Measure(FBlack(), titleSize, title);
        const float stack = cs.y + 2 * k + tts.y, y2 = h0.y + (rs.y - stack) * 0.5f;
        TextAt(dl, FBold(), capsSize, ImVec2(x2, y2), paper::kRed, CREW);
        TextAt(dl, FBlack(), titleSize, ImVec2(x2, y2 + cs.y + 2 * k), paper::kInk, title);
        {
            const float c = 22 * k;
            const ImVec2 back = ImGui::GetCursorScreenPos(), xa(h0.x + w - c, h0.y + 2 * k);
            ImGui::SetCursorScreenPos(xa);
            if (ImGui::InvisibleButton("##close", ImVec2(c, c))) { g_panel = false; ml->FreeMouse(MOD, 0); }
            const float in = ImGui::IsItemHovered() ? 2 * k : 3.5f * k;
            dl->AddLine(ImVec2(xa.x + in, xa.y + in), ImVec2(xa.x + c - in, xa.y + c - in), paper::kRed, 4.2f * k);
            dl->AddLine(ImVec2(xa.x + c - in, xa.y + in), ImVec2(xa.x + in, xa.y + c - in), paper::kRed, 4.2f * k);
            ImGui::SetCursorScreenPos(back);
        }
        ImGui::Dummy(ImVec2(w, rs.y + 4 * k));
        {   // the tabs, then a heavy ink rule and a thin red one
            static const char* names[5] = { "TIME CARD", "CONTRACTS", "MY FLEET", "PAY STUB", "BANK" };
            const ImVec2 p = ImGui::GetCursorScreenPos();
            float x = p.x; const float ts = 14.5f * k, th = 30 * k;
            for (int i = 0; i < 5; i++) {
                const ImVec2 sz = Measure(FBlack(), ts, names[i]);
                ImGui::SetCursorScreenPos(ImVec2(x, p.y));
                std::string id = std::string("##tab") + names[i];
                if (ImGui::InvisibleButton(id.c_str(), ImVec2(sz.x + 16 * k, th))) g_tab = i;
                const bool hov = ImGui::IsItemHovered(), sel = g_tab == i;
                TextAt(dl, FBlack(), ts, ImVec2(x + 8 * k, p.y + (th - sz.y) * 0.5f - 2 * k), sel ? paper::kInk : hov ? paper::kInk : paper::kMuted, names[i]);
                if (sel) dl->AddRectFilled(ImVec2(x + 8 * k, p.y + th - 5 * k), ImVec2(x + 8 * k + sz.x, p.y + th - 2 * k), paper::kRed);
                x += sz.x + 12 * k;
            }
            ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + th));
            const ImVec2 q = ImGui::GetCursorScreenPos();
            dl->AddRectFilled(q, ImVec2(q.x + w, q.y + 4 * k), paper::kInk);
            dl->AddRectFilled(ImVec2(q.x, q.y + 7 * k), ImVec2(q.x + w, q.y + 8.5f * k), paper::kRed);
            ImGui::Dummy(ImVec2(w, 16 * k));
        }
        if (g_tab == 1) TabContracts(w); else if (g_tab == 2) TabFleet(w); else if (g_tab == 3) TabStub(w); else if (g_tab == 4) TabBank(w); else TabTimeCard(w);
        paper::KeepOnScreen();
    }
    ImGui::End();
    ImGui::PopStyleVar(2);
}

// ---- the note, drawn every frame while it lasts: a paper slip at the top centre, over everything
static bool g_imgui = false;                           // the game's ImGui context is bound (after the first frame)
static void OnFrame(uintptr_t) {
    const ULONGLONG now = GetTickCount64();
    {
        MLImGui g0;
        if (!ml->ImGui(&g0)) return;
        paper::Begin(g0); g_imgui = true;
        DrawClock();
        DrawAdmin();
    }
    if (!g_noteUntil || now >= g_noteUntil) return;
    char g_title[64], g_text[192]; bool g_red; ULONGLONG g_noteUntil;
    {
        std::lock_guard<std::mutex> lk(g_noteLock);
        memcpy(g_title, ::g_title, sizeof g_title); memcpy(g_text, ::g_text, sizeof g_text);
        g_red = ::g_red; g_noteUntil = ::g_noteUntil;
    }
    MLImGui g;
    if (!ml->ImGui(&g)) return;
    paper::Begin(g);
    ImDrawList* dl = ImGui::GetForegroundDrawList();
    const float k = paper::S(), w = 620 * k, pad = 16 * k;
    const ImVec2 disp = ImGui::GetIO().DisplaySize;
    float top = ml->NoticeBottom ? ml->NoticeBottom() : 0;
    if (top < 60 * k) top = 60 * k;
    const float left = std::floor((disp.x - w) * 0.5f);
    const float fade = (g_noteUntil - now) < 400 ? (g_noteUntil - now) / 400.0f : 1.0f;
    ImFont* fb = paper::fBlack ? paper::fBlack : ImGui::GetFont();
    ImFont* fl = paper::fLabel ? paper::fLabel : ImGui::GetFont();
    const float sTitle = paper::kSection * k, sText = paper::kLabel * k;
    const float mark = 26 * k;
    const ImVec2 ms = fb->CalcTextSizeA(mark, FLT_MAX, 0, "RGC");
    const float bw = ms.x + 2 * pad;
    const ImVec2 tsz = fl->CalcTextSizeA(sText, FLT_MAX, w - bw - 2 * pad, g_text);
    const float h = pad + 11.5f * k + sTitle + 6 * k + tsz.y + pad;
    ImVec2 a(left, top), b(left + w, top + h);
    dl->AddRectFilled(ImVec2(a.x + 3 * k, a.y + 4 * k), ImVec2(b.x + 3 * k, b.y + 4 * k), IM_COL32(0, 0, 0, (int)(70 * fade)));
    dl->AddRectFilledMultiColor(a, b, paper::Col(paper::kPaperTop, fade), paper::Col(paper::kPaperTop, fade),
                                paper::Col(paper::kPaperBot, fade), paper::Col(paper::kPaperBot, fade));
    dl->AddRect(a, b, paper::Col(paper::kRule, fade), 0, 0, std::max(1.0f, k));
    // the red RGC block at the left, the crew's name over the title
    dl->AddRectFilled(a, ImVec2(a.x + bw, b.y), paper::Col(paper::kRed, fade));
    dl->AddText(fb, mark, ImVec2(a.x + pad, a.y + (h - ms.y) * 0.5f), paper::Col(paper::kPaper, fade), "RGC");
    const float tx = a.x + bw + pad;
    ImFont* fbo = paper::fBold ? paper::fBold : fl;
    const float sCrew = 11.5f * k;
    dl->AddText(fbo, sCrew, ImVec2(tx, a.y + pad - 2 * k), paper::Col(paper::kMuted, fade), "REALISTIC GAMING CREW");
    dl->AddText(fb, sTitle, ImVec2(tx, a.y + pad + sCrew), paper::Col(g_red ? paper::kRed : paper::kInk, fade), g_title);
    dl->AddText(fl, sText, ImVec2(tx, a.y + pad + sCrew + sTitle + 6 * k), paper::Col(paper::kInk, fade), g_text,
                nullptr, w - bw - 2 * pad);
}

// ---- the board's magnets: a price tag on every mod item you have not bought
struct Tag { std::string text; ULONGLONG until = 0; };
static std::vector<std::pair<std::string, Tag>> g_tags;   // id -> its tag ("" when yours), kept 1 s
static const std::string& TagFor(const RowInfo& r) {
    const ULONGLONG now = GetTickCount64();
    if (g_tagsDirty.exchange(false)) g_tags.clear();
    for (auto& t : g_tags) if (t.first == r.id) {
        if (now < t.second.until) return t.second.text;
        g_tags.erase(g_tags.begin() + (&t - &g_tags[0]));
        break;
    }
    Tag t;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        ReadOwned();
        if (!g_owned.count(Low(r.id))) { double price = PriceNow(r.id, r.type); if (price > 0) t.text = Money(price); }
    }
    if (!t.text.empty() && IsRented(r.id)) t.text = "RENTED " + Money(RentRate(r.id, r.type)) + "/h";
    {
    }
    t.until = now + 1000;
    g_tags.emplace_back(r.id, t);
    return g_tags.back().second.text;
}
static void DrawTag(void* dlv, const char* row) {
    if (!g_imgui || !dlv || !row) return;
    RowInfo hit;
    {
        std::lock_guard<std::mutex> lk(g_rowsLock);
        Refresh();
        bool found = false;
        for (auto& r : g_rows) if (r.ptr == row) { hit = r; found = true; break; }
        if (!found) return;
    }
    if (!hit.mod || (hit.type != 0x100 && hit.type != 0x101 && hit.type != 0x102)) return;
    const std::string text = TagFor(hit);
    if (text.empty()) return;
    ImDrawList* dl = (ImDrawList*)dlv;
    const ImVec2 a = ImGui::GetItemRectMin(), b = ImGui::GetItemRectMax();   // the magnet (its button was the last item)
    if (b.x - a.x < 20 || b.y - a.y < 20) return;
    const float k = paper::S();
    ImFont* f = paper::fBold ? paper::fBold : ImGui::GetFont();
    const float size = 15.0f * k, padx = 6 * k, pady = 3 * k, m = 6 * k;
    const ImVec2 ts = f->CalcTextSizeA(size, FLT_MAX, 0, text.c_str());
    const ImVec2 p1(b.x - m - ts.x - 2 * padx, a.y + m), p2(b.x - m, a.y + m + ts.y + 2 * pady);   // top right, on the picture
    dl->AddRectFilled(ImVec2(p1.x + 2 * k, p1.y + 2 * k), ImVec2(p2.x + 2 * k, p2.y + 2 * k), IM_COL32(0, 0, 0, 60));
    dl->AddRectFilled(p1, p2, paper::kPaperTop);
    dl->AddRect(p1, p2, paper::kRed, 0, 0, std::max(1.0f, 1.5f * k));
    dl->AddText(f, size, ImVec2(p1.x + padx, p1.y + pady), paper::kRed, text.c_str());
}
typedef uint64_t (*TileFn)(void*, void*, const char*, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t);
static TileFn g_tile = nullptr;
static uint64_t OnTile(void* a, void* dl, const char* row, uint64_t v, uint64_t s1, uint64_t s2, uint64_t s3, uint64_t s4) {
    uint64_t r = g_tile(a, dl, row, v, s1, s2, s3, s4);
    DrawTag(dl, row);
    return r;
}


// ================================================================================================
// THE SHOP TAB: every mod item is listed in the station's SHOP with its RGC price. Until you buy it, it is off the
// board's VEHICLES / ATTACHMENTS / TRAILERS (unless one of yours is out on the site); bought, it shows YOURS in the
// shop and is on the board to order, free.
//   +0xE5B40  the shop's list (a std::vector of 0x48-byte records: name, tagline, price float at +0x40), from shop.toml
//   +0xCEABE0 the board's "is it yours" (site, const string& row): mods' rows always are; called at +0x12F3420, +0x12F358C
//   +0x12E28B0 the owned set's find (set, name, length) -> node or set+8; the shop's tile +0x12F584F, form +0x12F66BE
//   +0xCF8EE0 the shop's buy (site, const string& row) -> bool, from the main loop at +0x91D12F
// ================================================================================================
static const uint32_t SHOP_LIST = 0xE5B40, IS_OWNED = 0xCEABE0, SET_FIND = 0x12E28B0, SHOP_BUY = 0xCF8EE0;
static const uint32_t GAME_NEW = 0x1C0E800, GAME_DELETE = 0x1C0E7A0;
static const uint32_t OWNED_CALLS[] = { 0x12F3420, 0x12F358C };
static const uint32_t FIND_CALLS[] = { 0x12F584F, 0x12F66BE };
static const uint32_t BUY_CALL = 0x91D12F;
static const uint32_t ON_SALE = 0x133C910;              // (const {size_t len; const char* name}*) -> listed for sale
static const uint32_t SHOP_LIST_CALL = 0x12F36A8;       // the SHOP tab's list: one ask per record

struct GameString { char* p; uint64_t n; union { uint64_t cap; char buf[16]; }; };   // libstdc++ std::string
struct ShopRec { GameString name; GameString tag; float price; uint32_t pad; };
static_assert(sizeof(ShopRec) == 0x48, "shop record");
struct ShopVec { ShopRec* begin; ShopRec* end; ShopRec* cap; };

typedef ShopVec* (*ShopListFn)();
typedef void* (*NewFn)(size_t);
typedef void (*DeleteFn)(void*, size_t);
typedef bool (*IsOwnedFn)(uintptr_t, const GameString*);
typedef void* (*SetFindFn)(void*, const char*, size_t);
typedef bool (*BuyFn)(uintptr_t, const GameString*);
static ShopListFn g_shopList = nullptr;
static NewFn g_new = nullptr;
static DeleteFn g_delete = nullptr;
static IsOwnedFn g_isOwned = nullptr;
static SetFindFn g_setFind = nullptr;
static BuyFn g_buy = nullptr;
static bool g_shopOn = false;
static std::set<std::string> g_inShop;                    // ids this mod put in the shop's list
static ULONGLONG g_shopNext = 0;
static const char* const TAGLINE = "Sold by the RGC yard. Buy it once, order it on any map.";

// a mod item of the kinds that cost money: its catalog line
static bool ModItem(const std::string& id, RowInfo& r) {
    return LookUp(id, r) && r.mod && (r.type == 0x100 || r.type == 0x101 || r.type == 0x102);
}
static bool OwnedId(const std::string& id) {
    std::lock_guard<std::mutex> lock(g_lock);
    ReadOwned();
    return g_owned.count(Low(id)) != 0;
}
static void SetGameString(GameString* s, const std::string& v) {
    s->n = v.size();
    if (v.size() <= 15) { s->p = s->buf; memcpy(s->buf, v.c_str(), v.size() + 1); }
    else { s->p = (char*)g_new(v.size() + 1); memcpy(s->p, v.c_str(), v.size() + 1); s->cap = v.size(); }
}

// put the mod items the shop does not list yet into its list (the game's own allocator, so the game can free it)
static void StockShop() {
    const ULONGLONG now = GetTickCount64();
    if (!g_shopOn || now < g_shopNext) return;
    g_shopNext = now + 1000;
    ShopVec* v = g_shopList();
    if (!v || !Readable(v, sizeof *v) || v->end < v->begin || v->cap < v->end) return;
    const size_t have = v->end - v->begin;
    if (have > 1000 || !Readable(v->begin, have * sizeof(ShopRec))) return;
    std::set<std::string> listed;
    for (size_t i = 0; i < have; i++) { std::string n; if (SafeStr(v->begin[i].name.p, v->begin[i].name.n, n)) listed.insert(n); }
    std::vector<RowInfo> add;
    {
        std::lock_guard<std::mutex> lk(g_rowsLock);
        Refresh();
        for (auto& r : g_rows)
            if (r.mod && (r.type == 0x100 || r.type == 0x101 || r.type == 0x102) && !listed.count(r.id)) add.push_back(r);
    }
    // prices of the ones already in: the .ini may have changed
    for (size_t i = 0; i < have; i++) {
        std::string n;
        if (!SafeStr(v->begin[i].name.p, v->begin[i].name.n, n) || !g_inShop.count(n)) continue;
        RowInfo r; if (LookUp(n, r)) v->begin[i].price = (float)PriceNow(n, r.type);
    }
    if (add.empty()) return;
    const size_t total = have + add.size();
    ShopRec* nb = (ShopRec*)g_new(total * sizeof(ShopRec));
    if (!nb) return;
    memcpy((void*)nb, (const void*)v->begin, have * sizeof(ShopRec));
    for (size_t i = 0; i < have; i++) {                       // short strings live inside the record: point them at the new one
        if (v->begin[i].name.p == v->begin[i].name.buf) nb[i].name.p = nb[i].name.buf;
        if (v->begin[i].tag.p == v->begin[i].tag.buf) nb[i].tag.p = nb[i].tag.buf;
    }
    for (size_t j = 0; j < add.size(); j++) {
        ShopRec* r = nb + have + j;
        memset((void*)r, 0, sizeof *r);
        SetGameString(&r->name, add[j].id);
        SetGameString(&r->tag, TAGLINE);
        r->price = (float)PriceNow(add[j].id, add[j].type);
        g_inShop.insert(add[j].id);
    }
    ShopRec* old = v->begin; const size_t oldCap = (v->cap - v->begin) * sizeof(ShopRec);
    v->begin = nb; v->end = nb + total; v->cap = nb + total;
    if (old) g_delete(old, oldCap);
    ml->Log(MOD, "shop: listed %zu mod item(s) for sale (%zu in the shop now)", add.size(), total);
}

// the board's "is it yours": a mod item is yours only once bought (or while one of yours is on the site: the game
// shows those anyway)
static bool OnIsOwned(uintptr_t site, const GameString* row) {
    std::string id; RowInfo r;
    if (g_shopOn && row && Readable(row, 16) && SafeStr(row->p, row->n, id) && ModItem(id, r)) return OwnedId(id) || IsRented(id);
    return g_isOwned(site, row);
}
// the shop's owned look-up: for a mod item, found when bought
static void* OnSetFind(void* set, const char* p, size_t n) {
    std::string id; RowInfo r;
    if (g_shopOn && SafeStr(p, n, id) && ModItem(id, r)) return OwnedId(id) ? set : (void*)((char*)set + 8);
    return g_setFind(set, p, n);
}
// the SHOP tab's list: what you own already (the game's own buys and the mods you bought) is left out, so the shop
// only lists what you can still buy; owned things are on the board
struct NameView { uint64_t n; const char* p; };
typedef bool (*OnSaleFn)(const NameView*);
static OnSaleFn g_onSale = nullptr;
static bool g_hideOwned = true;
static bool OnShopOnSale(const NameView* v) {
    const bool sale = g_onSale(v);
    if (!sale || !g_hideOwned || !v || !Readable(v, sizeof *v)) return sale;
    std::string id;
    if (!SafeStr(v->p, v->n, id)) return sale;
    RowInfo r;
    if (g_shopOn && ModItem(id, r)) return !OwnedId(id);
    const uintptr_t site = g_site;                           // the game's own items: its owned list, as its YOURS tag
    if (site && g_setFind && Readable((void*)(site + 0x10F88), 16)) {
        void* set = (void*)(site + 0x10F88);
        if (g_setFind(set, v->p, v->n) != (void*)(site + 0x10F90)) return false;
    }
    return sale;
}

// the shop's Buy: a mod item is bought here (the game's own buy has no way to sell one): certification first, then
// the money; short of the price but with the down payment, it is financed (press Buy twice)
static std::string g_finAsk; static ULONGLONG g_finAskUntil = 0;
static void Own(const std::string& id, double paid, double loan) {
    { std::lock_guard<std::mutex> lock(g_lock); ReadOwned(); g_owned.insert(Low(id)); SaveOwned(); }
    SetItemNum("paid", id, paid); SetItemNum("loan", id, loan);
    g_tagsDirty = true;
}
static const char* TabOf(uint16_t type) { return type == 0x101 ? "ATTACHMENTS" : type == 0x102 ? "TRAILERS" : "VEHICLES"; }
static bool OnBuy(uintptr_t site, const GameString* row) {
    std::string id; RowInfo r;
    if (!g_shopOn || !site || !row || !Readable(row, 16) || !SafeStr(row->p, row->n, id) || !ModItem(id, r)) return g_buy(site, row);
    char t[240];
    if (OwnedId(id)) { snprintf(t, sizeof t, "%s is yours already. Order it from the board.", r.display.c_str()); Say("ALREADY YOURS", t, false, 5000); return false; }
    if (!Certified(id, r.type)) {
        snprintf(t, sizeof t, "%s needs %.0f certified hours on the clock. You have %.1f h. Clock in and run the machines you own.",
                 r.display.c_str(), CertHours(id, r.type), CareerSec() / 3600.0);
        Say("NOT CERTIFIED YET", t, true, 7000); return false;
    }
    const double price = PriceNow(id, r.type);
    double* acct = (double*)(site + MONEY);
    if (!Writable(acct, sizeof(double)) || !std::isfinite(*acct)) { Say("RGC SHOP", "Your account could not be read, so nothing was bought.", true, 5000); return false; }
    if (*acct >= price) {
        *acct -= price;
        Own(id, price, 0);
        snprintf(t, sizeof t, "%s is yours for %s. Order it from the board's %s tab.", r.display.c_str(), Money(price).c_str(), TabOf(r.type));
        Say("BOUGHT", t, false, 7000);
        ml->Log(MOD, "shop: bought %s for %.0f, %.0f left in the account", id.c_str(), price, *acct);
        return true;
    }
    const double downPct = std::min(100.0, GetNum("finance down payment", 25)), charge = GetNum("finance charge", 10);
    const double down = std::round(price * downPct / 100.0), loan = std::round((price - down) * (1 + charge / 100.0));
    if (!On("financing", true) || *acct < down) {
        snprintf(t, sizeof t, "%s costs %s. You have %s.", r.display.c_str(), Money(price).c_str(), Money(*acct).c_str());
        Say("NOT ENOUGH MONEY", t, true, 6000); return false;
    }
    const ULONGLONG now = GetTickCount64();
    if (g_finAsk != id || now > g_finAskUntil) {
        g_finAsk = id; g_finAskUntil = now + 15000;
        snprintf(t, sizeof t, "%s: %s down now, then %s (with the %.0f%% finance charge) comes out of %.0f%% of your sales and pay. Press Buy again to sign.",
                 r.display.c_str(), Money(down).c_str(), Money(loan).c_str(), charge, LoanPct());
        Say("FINANCE IT?", t, false, 15000); return false;
    }
    g_finAsk.clear();
    *acct -= down;
    Own(id, price, loan);
    snprintf(t, sizeof t, "%s is yours on finance: %s down, %s to pay off. Order it from the board's %s tab.",
             r.display.c_str(), Money(down).c_str(), Money(loan).c_str(), TabOf(r.type));
    Say("BOUGHT ON FINANCE", t, false, 8000);
    ml->Log(MOD, "shop: financed %s, %.0f down, %.0f owed, %.0f left in the account", id.c_str(), down, loan, *acct);
    return true;
}

// the shop's order form asks "can it be bought?" (+0xE04F0 (record, on sale, ..., owned, money) -> the refusal or null)
// to grey out Buy; for a mod item, certification and financing decide too
typedef const char* (*CanBuyFn)(const ShopRec*, uint64_t, uint64_t, uint64_t, double);
static CanBuyFn g_canBuy = nullptr;
static const uint32_t CAN_BUY = 0xE04F0, CAN_BUY_CALL = 0x12F6708;
static char g_certWhy[96];
static const char* OnCanBuy(const ShopRec* rec, uint64_t sale, uint64_t mat, uint64_t owned, double money) {
    std::string id; RowInfo r;
    if (!g_shopOn || !rec || !Readable(rec, sizeof *rec) || !SafeStr(rec->name.p, rec->name.n, id) || !ModItem(id, r) || OwnedId(id))
        return g_canBuy(rec, sale, mat, owned, money);
    if (!Certified(id, r.type)) {
        snprintf(g_certWhy, sizeof g_certWhy, "needs %.0f certified hours (you have %.1f)", CertHours(id, r.type), CareerSec() / 3600.0);
        return g_certWhy;
    }
    const double price = PriceNow(id, r.type);
    if (money >= price) return nullptr;
    if (On("financing", true) && money >= std::round(price * std::min(100.0, GetNum("finance down payment", 25)) / 100.0)) return nullptr;
    return g_canBuy(rec, sale, mat, owned, money);               // the game's own "not enough money"
}

// the shop's tiles: a red DEAL tag on today's deal, a NEEDS ... H tag on what you are not certified for yet
static TileFn g_shopTile = nullptr;
static const uint32_t SHOP_TILE_CALL = 0x12F5AF1;
static void DrawBadges(void* dlv, const char* name) {
    if (!g_imgui || !dlv || !name || !g_shopOn) return;
    std::string id; RowInfo r;
    if (!SafeCStr(name, id) || !ModItem(id, r) || OwnedId(id)) return;
    std::vector<std::pair<std::string, bool>> tags;               // text, red
    char b[64];
    if (id == DealId()) { snprintf(b, sizeof b, "DEAL  -%.0f%%", DealPct()); tags.emplace_back(b, true); }
    if (!Certified(id, r.type)) { snprintf(b, sizeof b, "NEEDS %.0f H CERTIFIED", CertHours(id, r.type)); tags.emplace_back(b, false); }
    if (tags.empty()) return;
    ImDrawList* dl = (ImDrawList*)dlv;
    const ImVec2 a = ImGui::GetItemRectMin(), z = ImGui::GetItemRectMax();
    if (z.x - a.x < 20 || z.y - a.y < 20) return;
    const float k = paper::S(), size = 14 * k, padx = 6 * k, pady = 3 * k, m = 6 * k;
    float y = a.y + m;
    for (auto& tg : tags) {
        const ImVec2 ts = Measure(FBlack(), size, tg.first.c_str());
        const ImVec2 p1(a.x + m, y), p2(a.x + m + ts.x + 2 * padx, y + ts.y + 2 * pady);
        dl->AddRectFilled(ImVec2(p1.x + 2 * k, p1.y + 2 * k), ImVec2(p2.x + 2 * k, p2.y + 2 * k), IM_COL32(0, 0, 0, 60));
        dl->AddRectFilled(p1, p2, tg.second ? paper::kRed : paper::kPaperTop);
        if (!tg.second) dl->AddRect(p1, p2, paper::kInk, 0, 0, std::max(1.0f, 1.5f * k));
        TextAt(dl, FBlack(), size, ImVec2(p1.x + padx, p1.y + pady), tg.second ? paper::kPaper : paper::kInk, tg.first.c_str());
        y = p2.y + 4 * k;
    }
}
static uint64_t OnShopTile(void* a, void* dl, const char* row, uint64_t v, uint64_t s1, uint64_t s2, uint64_t s3, uint64_t s4) {
    uint64_t r = g_shopTile(a, dl, row, v, s1, s2, s3, s4);
    DrawBadges(dl, row);
    return r;
}

static void HookShop() {
    const std::string on = Low(Get("sell in the shop"));
    if (on == "false" || on == "0" || on == "no" || on == "off") { ml->Log(MOD, "shop: off (sell in the shop = false)"); return; }
    if (!BytesAre(SHOP_LIST, "56534881ec88000000") || !BytesAre(IS_OWNED, "56534883ec284889d3488b124889ce48") ||
        !BytesAre(SET_FIND, "41554154555756534883ec28488b7110") || !BytesAre(SHOP_BUY, "4157415641554154555756534881ec28") ||
        !BytesAre(GAME_NEW, "534883ec20b801000000") || !BytesAre(GAME_DELETE, "e9dbffffff")) {
        ml->Log(MOD, "shop: off (the game's shop is not what this was made for)"); return;
    }
    g_shopList = (ShopListFn)(void*)(ml->game + SHOP_LIST);
    g_new = (NewFn)(void*)(ml->game + GAME_NEW);
    g_delete = (DeleteFn)(void*)(ml->game + GAME_DELETE);
    int ok = 0;
    for (uint32_t c : OWNED_CALLS) ok += ml->HookCall(MOD, c, IS_OWNED, (void*)&OnIsOwned, (void**)&g_isOwned) ? 1 : 0;
    for (uint32_t c : FIND_CALLS) ok += ml->HookCall(MOD, c, SET_FIND, (void*)&OnSetFind, (void**)&g_setFind) ? 1 : 0;
    ok += ml->HookCall(MOD, BUY_CALL, SHOP_BUY, (void*)&OnBuy, (void**)&g_buy) ? 1 : 0;
    if (ok != 5 || !g_isOwned || !g_setFind || !g_buy) {
        ml->Log(MOD, "shop: off (%d of 5 hooks went in)", ok);
        return;                                               // the hooks that went in pass straight through when off
    }
    g_shopOn = true; g_shopOnHint = true;
    ml->Log(MOD, "shop: on (mod items are sold in the station's SHOP)");
    if (BytesAre(CAN_BUY, "4885c9741b80fa0175164180f801") && BytesAre(CAN_BUY_CALL, "e8") &&
        ml->HookCall(MOD, CAN_BUY_CALL, CAN_BUY, (void*)&OnCanBuy, (void**)&g_canBuy) && g_canBuy)
        ml->Log(MOD, "shop: certification and financing on the order form: on");
    else ml->Log(MOD, "shop: the order form could not be changed (Buy is greyed out by the game's own rule)");
    if (BytesAre(TILE_FN, "555756534881ec18010000") && BytesAre(SHOP_TILE_CALL, "e8") &&
        ml->HookCall(MOD, SHOP_TILE_CALL, TILE_FN, (void*)&OnShopTile, (void**)&g_shopTile) && g_shopTile)
        ml->Log(MOD, "shop: DEAL and certification tags on the shop's tiles: on");
    const std::string ho = Low(Get("hide owned in the shop"));
    g_hideOwned = !(ho == "false" || ho == "0" || ho == "no" || ho == "off");
    if (BytesAre(ON_SALE, "415641554154555756534883ec204c8b29488b7908") && BytesAre(SHOP_LIST_CALL, "e8") &&
        ml->HookCall(MOD, SHOP_LIST_CALL, ON_SALE, (void*)&OnShopOnSale, (void**)&g_onSale) && g_onSale)
        ml->Log(MOD, "shop: owned items %s the SHOP tab", g_hideOwned ? "are left out of" : "stay in");
    else ml->Log(MOD, "shop: could not change the SHOP tab's list (owned items stay in it)");
}


// ================================================================================================
// THE YARD BOSS (host only): spawn anything free, and give a player a machine with a deed code.
// The menu opens for the host (or alone) whose mods\rgc_shop\admin.key matches the key this DLL was built for.
// A deed is "RGC1:<player's RGC ID>:<item>:<nonce>:<check>"; the player's game checks it, makes the machine theirs
// and remembers the nonce, so a code works once and only for that player.
// ================================================================================================
#if __has_include("rgc_admin.h")
#include "rgc_admin.h"
#else
#define RGC_ADMIN_HASH 0ull
#endif
static const uint32_t OWN_GAME = 0xCF2B70, MACH_LIST = 0x15110, MACH_STATE = 0x15850, MACH_OWNER = 0x15868, OWNED_SET = 0x10F88;
typedef void (*OwnGameFn)(uintptr_t, const GStr*, bool, int);
static OwnGameFn g_ownGame = nullptr;
static bool g_atStation = false;
static int g_adminTab = 0, g_spawnKind = 0;
static std::string g_wantSpawn, g_assignTo, g_lastDeed;
static bool g_wantSpawnStation = false;

static uint64_t AdminHash(const std::string& key) {
    uint64_t v = 0xcbf29ce484222325ull;
    const std::string data = "rgc-yard-boss|" + key;
    for (int r = 0; r < 4096; r++) { for (unsigned char c : data) v = (v ^ c) * 0x100000001b3ull; v ^= v >> 29; }
    return v;
}
static std::string g_adminTestKey;                            // tests only
static void ReadAdminKey() {
    std::string key;
#ifdef _WIN32
    FILE* f = _wfopen((ModDir() + L"admin.key").c_str(), L"rb");
    if (f) { char b[256] = ""; size_t n = fread(b, 1, sizeof b - 1, f); fclose(f); key.assign(b, n); }
#else
    key = g_adminTestKey;
#endif
    while (!key.empty() && (key.back() == '\n' || key.back() == '\r' || key.back() == ' ')) key.pop_back();
    g_adminKey = !key.empty() && RGC_ADMIN_HASH != 0 && AdminHash(key) == RGC_ADMIN_HASH;
    if (!key.empty()) ml->Log(MOD, g_adminKey ? "yard boss: the admin key is right (host menu on %s)" : "yard boss: admin.key is not this build's key%s", g_adminKey ? Get("boss key").c_str() : "");
}
static bool IsHost() {
    int p = 0;
    const int online = (ml->version >= 5 && ml->Session) ? ml->Session(&p) : 0;
    return !online || p == 0;
}
// ---- the player's RGC ID (made once, sealed) and the clipboard
static std::string MyId() {
    std::string id = Get("rgc id");
    if (id.size() == 8) return id;
    static const char* abc = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    uint64_t r = (uint64_t)GetTickCount64() * 0x9E3779B97F4A7C15ull ^ (uint64_t)(uintptr_t)&id ^ ((uint64_t)Today() << 20);
#ifdef _WIN32
    LARGE_INTEGER q; QueryPerformanceCounter(&q); r ^= (uint64_t)q.QuadPart * 0xff51afd7ed558ccdull;
#endif
    id.clear();
    for (int i = 0; i < 8; i++) { r ^= r >> 33; r *= 0xc4ceb9fe1a85ec53ull; id += abc[r % 32]; }
    SetState("rgc id", id);
    return id;
}
static std::string g_clipTest;                                // tests only
static std::string GetClip() {
#ifdef _WIN32
    std::string out;
    if (!OpenClipboard(nullptr)) return out;
    if (HANDLE h = GetClipboardData(CF_TEXT)) { if (const char* p = (const char*)GlobalLock(h)) { out.assign(p, strnlen(p, 512)); GlobalUnlock(h); } }
    CloseClipboard();
    while (!out.empty() && (out.back() == '\n' || out.back() == '\r' || out.back() == ' ')) out.pop_back();
    while (!out.empty() && (out.front() == ' ' || out.front() == '\t')) out.erase(out.begin());
    return out;
#else
    return g_clipTest;
#endif
}
static void SetClip(const std::string& t) {
#ifdef _WIN32
    if (!OpenClipboard(nullptr)) return;
    EmptyClipboard();
    if (HGLOBAL g = GlobalAlloc(GMEM_MOVEABLE, t.size() + 1)) {
        if (char* p = (char*)GlobalLock(g)) { memcpy(p, t.c_str(), t.size() + 1); GlobalUnlock(g); }
        if (!SetClipboardData(CF_TEXT, g)) GlobalFree(g);
    }
    CloseClipboard();
#else
    g_clipTest = t;
#endif
}
// ---- deeds
static std::string DeedCheck(const std::string& who, const std::string& item, const std::string& nonce) {
    return Seal("deed|" + who + "|" + item + "|" + nonce).substr(0, 16);
}
static std::string MakeDeed(const std::string& who, const std::string& item) {
    char n[8]; const uint64_t r = (GetTickCount64() * 2654435761ull) ^ (uint64_t)(uintptr_t)&n;
    snprintf(n, sizeof n, "%04X", (unsigned)((r ^ (r >> 21)) & 0xFFFF));
    return "RGC1:" + who + ":" + item + ":" + n + ":" + DeedCheck(who, item, n);
}
static void RedeemCheck(uintptr_t site, const std::vector<std::string>& f);
static void Redeem(const std::string& code, uintptr_t site = 0) {
    char t[220];
    std::vector<std::string> f; std::string cur;
    for (char c : code + ":") { if (c == ':') { f.push_back(cur); cur.clear(); } else cur += c; }
    if (f.size() == 6 && f[0] == "RGC$") { RedeemCheck(site, f); return; }
    if (f.size() != 5 || f[0] != "RGC1") { Say("NO CODE ON THE CLIPBOARD", "Copy the whole code you were sent (a deed starts with RGC1:, a check with RGC$:), then press REDEEM A CODE.", true, 7000); return; }
    const std::string& who = f[1]; const std::string& item = f[2]; const std::string& nonce = f[3];
    if (who != MyId()) { snprintf(t, sizeof t, "That deed is for RGC ID %s; yours is %s.", who.c_str(), MyId().c_str()); Say("NOT YOUR DEED", t, true, 7000); return; }
    if (f[4] != DeedCheck(who, item, nonce)) { Say("DEED NOT VALID", "That code does not check out. Ask the host for a new one.", true, 7000); return; }
    std::set<std::string> used = SplitIds(Get("deeds"));
    if (used.count(Low(nonce + "-" + item))) { Say("DEED USED ALREADY", "That deed was redeemed before.", true, 6000); return; }
    RowInfo r;
    if (!LookUp(item, r) || !Sellable(r)) { snprintf(t, sizeof t, "%s is not a mod item on this game (is the mod installed?).", item.c_str()); Say("DEED NOT VALID", t, true, 7000); return; }
    used.insert(Low(nonce + "-" + item)); SetState("deeds", JoinIds(used));
    if (!OwnedId(item)) {
        { std::lock_guard<std::mutex> lock(g_lock); ReadOwned(); g_owned.insert(Low(item)); SaveOwned(); }
        SetItemNum("paid", item, 0); SetItemNum("loan", item, 0);
        if (IsRented(item)) { std::set<std::string> rs = Rented(); rs.erase(Low(item)); SetState("rented", JoinIds(rs)); }
        g_tagsDirty = true;
    }
    snprintf(t, sizeof t, "The host gave you %s. It is yours: order it from the board's %s tab.", r.display.c_str(),
             r.type == 0x101 ? "ATTACHMENTS" : r.type == 0x102 ? "TRAILERS" : "VEHICLES");
    Say("ASSIGNED TO YOU", t, false, 8000);
    ml->Log(MOD, "deed: %s assigned by the host", item.c_str());
}
// ---- spawning, free: the game's own order, called straight (no price), the row made the host's first if it is the
// game's, and the new machines claimed for this player (mods' machines come without an owner)
static uint64_t MachCount(uintptr_t s) {
    if (!Readable((void*)(s + MACH_LIST), 16)) return 0;
    const uintptr_t b = *(const uintptr_t*)(s + MACH_LIST), e = *(const uintptr_t*)(s + MACH_LIST + 8);
    return b && e > b ? (e - b) / 8 : 0;
}
static void ClaimNew(uintptr_t s, uint64_t from, uint64_t to) {
    if (!Readable((void*)(s + MACH_STATE), 16) || !Readable((void*)(s + MACH_OWNER), 16) || !Readable((void*)(s + PLAYER), 4)) return;
    const int player = *(const int*)(s + PLAYER);
    uint8_t* st = *(uint8_t* const*)(s + MACH_STATE); uint8_t* ste = *(uint8_t* const*)(s + MACH_STATE + 8);
    uint8_t* ow = *(uint8_t* const*)(s + MACH_OWNER); uint8_t* owe = *(uint8_t* const*)(s + MACH_OWNER + 8);
    if (!st || !ow || ste < st || owe < ow || player < 0 || player > 250) return;
    for (uint64_t i = from; i < to && i < (uint64_t)(ste - st) && i < (uint64_t)(owe - ow); i++) {
        if (!Writable(st + i, 1) || !Writable(ow + i, 1)) continue;
        if (ow[i] && ow[i] != (uint8_t)(player + 1)) continue;
        st[i] = 2; ow[i] = (uint8_t)(player + 1);
    }
}
static void SpawnNow(uintptr_t site, const std::string& id, bool station) {
    RowInfo r; char t[200];
    if (!LookUp(id, r)) return;
    if (!r.mod && g_ownGame) {                                  // a game row: the host's, as the loader's spawner does
        SetFindFn find = (SetFindFn)(void*)(ml->game + SET_FIND);
        if (find((void*)(site + OWNED_SET), id.c_str(), id.size()) == (void*)(site + OWNED_SET + 8)) { GStr g{ id.c_str(), id.size() }; g_ownGame(site, &g, false, -1); }
    }
    uint32_t flags = station ? 0x10001 : 1;
    if (!station && InSeat(site)) { flags = 0x10001; station = true; }   // the game brings only to one on foot
    alignas(16) uint8_t req[0x50] = {};
    *(const char**)(req + 0x00) = id.c_str(); *(uint64_t*)(req + 0x08) = id.size();
    *(uint8_t**)(req + 0x20) = req + 0x30;
    *(uint32_t*)(req + 0x40) = flags;
    const uint64_t before = MachCount(site);
    g_order(site, req);                                        // the game's order itself: this mod's price check is not in it
    const uint64_t after = MachCount(site);
    if (after > before) {
        ClaimNew(site, before, after);
        snprintf(t, sizeof t, "%s %s.", r.display.c_str(), station ? "is waiting at the forward station" : "is on its way to you");
        Say("SPAWNED (FREE)", t, false, 5000);
        ml->Log(MOD, "yard boss: spawned %s (%s), %llu machine(s) new", id.c_str(), station ? "at the station" : "to the host", (unsigned long long)(after - before));
    } else {
        snprintf(t, sizeof t, "%s did not come (the site may be full, or one is out already: send it back first).", r.display.c_str());
        Say("NOT SPAWNED", t, true, 6000);
        ml->Log(MOD, "yard boss: %s was ordered, nothing new on the site", id.c_str());
    }
}
// ================================================================================================
// THE BANK: a player writes a check to another player's RGC ID. The money leaves the writer's account when the
// check is written; the code "RGC$:<to>:<amount>:<from>:<nonce>:<check>" puts it into the other player's account
// when they redeem it, once. The host (with admin.key) can also write a check from THE YARD, which costs nobody.
// ================================================================================================
static std::string CheckMac(const std::string& to, const std::string& amt, const std::string& from, const std::string& nonce) {
    return Seal("check|" + to + "|" + amt + "|" + from + "|" + nonce).substr(0, 16);
}
static std::string MakeCheck(const std::string& to, long long amount, const std::string& from) {
    static uint64_t c = 0;
    uint64_t r = (GetTickCount64() + ++c) * 0x9E3779B97F4A7C15ull ^ (uint64_t)(uintptr_t)&r;
#ifdef _WIN32
    LARGE_INTEGER q; QueryPerformanceCounter(&q); r ^= (uint64_t)q.QuadPart * 0xff51afd7ed558ccdull;
#endif
    r ^= r >> 31;
    char n[12]; snprintf(n, sizeof n, "%08X", (unsigned)(r & 0xFFFFFFFFu));
    const std::string amt = std::to_string(amount);
    return "RGC$:" + to + ":" + amt + ":" + from + ":" + n + ":" + CheckMac(to, amt, from, n);
}
static void BankLog(const std::string& line) {          // the last 8 lines, newest first
    std::vector<std::string> v; std::string cur;
    for (char c : Get("bank log") + "|") { if (c == '|') { if (!cur.empty()) v.push_back(cur); cur.clear(); } else cur += c; }
    v.insert(v.begin(), line);
    if (v.size() > 8) v.resize(8);
    std::string out; for (auto& e : v) { if (!out.empty()) out += "|"; out += e; }
    SetState("bank log", out);
}
static std::string BankStamp() {
    time_t t = time(nullptr); struct tm m; 
#ifdef _WIN32
    localtime_s(&m, &t);
#else
    localtime_r(&t, &m);
#endif
    char b[24]; strftime(b, sizeof b, "%m-%d %H:%M", &m); return b;
}
static void RedeemCheck(uintptr_t site, const std::vector<std::string>& f) {
    char t[220];
    const std::string& to = f[1]; const std::string& amt = f[2]; const std::string& from = f[3]; const std::string& nonce = f[4];
    if (to != MyId()) { snprintf(t, sizeof t, "That check is made out to RGC ID %s; yours is %s.", to.c_str(), MyId().c_str()); Say("NOT YOUR CHECK", t, true, 7000); return; }
    const long long amount = atoll(amt.c_str());
    if (amount <= 0 || amt.size() > 12 || f[5] != CheckMac(to, amt, from, nonce)) { Say("CHECK NOT VALID", "That code does not check out. Ask for a new one.", true, 7000); return; }
    std::set<std::string> used = SplitIds(Get("deeds"));
    const std::string key = Low("chk-" + nonce);
    if (used.count(key)) { Say("CHECK CASHED ALREADY", "That check was redeemed before.", true, 6000); return; }
    if (!site || !Writable((void*)(site + MONEY), 8)) { Say("NOT NOW", "Get into the game (on the site) to cash a check.", true, 5000); return; }
    used.insert(key); SetState("deeds", JoinIds(used));
    double* acct = (double*)(site + MONEY);
    *acct += (double)amount;
    const std::string who = from == "YARD" ? "the yard (host)" : from;
    BankLog(BankStamp() + "  +" + Money((double)amount) + "  from " + who);
    snprintf(t, sizeof t, "%s from %s is in your account. %s now.", Money((double)amount).c_str(), who.c_str(), Money(*acct).c_str());
    Say("MONEY RECEIVED", t, false, 7000);
    ml->Log(MOD, "bank: cashed %lld from %s", amount, from.c_str());
}
static void BankTick(uintptr_t site) {
    std::string to; long long amount = 0; bool freeCheck = false;
    { std::lock_guard<std::mutex> lk(g_bankLock); to.swap(g_wantTo); amount = g_wantAmount; freeCheck = g_wantFree; g_wantAmount = 0; }
    if (to.empty() || amount <= 0) return;
    char t[220];
    if (freeCheck && !(g_adminKey && IsHost())) { Say("HOST ONLY", "Only the host can write a check from the yard.", true, 5000); return; }
    if (!freeCheck && !On("send money", true)) { Say("BANK CLOSED", "Sending money is turned off on this server (crew.ini: send money).", true, 6000); return; }
    const double cap = GetNum("max check", 0);
    if (!freeCheck && cap > 0 && amount > cap) { snprintf(t, sizeof t, "The most one check can be is %s on this server.", Money(cap).c_str()); Say("CHECK TOO BIG", t, true, 6000); return; }
    if (to == MyId()) { Say("THAT'S YOU", "You can't write a check to your own RGC ID.", true, 5000); return; }
    if (!Writable((void*)(site + MONEY), 8)) return;
    double* acct = (double*)(site + MONEY);
    if (!freeCheck) {
        if (*acct < (double)amount) { snprintf(t, sizeof t, "You have %s; the check is %s.", Money(*acct).c_str(), Money((double)amount).c_str()); Say("NOT ENOUGH MONEY", t, true, 6000); return; }
        *acct -= (double)amount;
    }
    const std::string code = MakeCheck(to, amount, freeCheck ? "YARD" : MyId());
    SetClip(code);
    SetState("last check", code);
    BankLog(BankStamp() + "  -" + Money((double)amount) + "  to " + to + (freeCheck ? " (yard)" : ""));
    snprintf(t, sizeof t, "A check for %s to %s is on your clipboard: send it to them.%s", Money((double)amount).c_str(), to.c_str(),
             freeCheck ? " (From the yard: it cost you nothing.)" : "");
    Say("CHECK WRITTEN", t, false, 7000);
    ml->Log(MOD, "bank: check for %lld to %s%s", amount, to.c_str(), freeCheck ? " (from the yard)" : "");
}

static void AdminTick(uintptr_t site) {
    if (ml->KeyPressed(MOD, "boss key")) {
        if (!g_adminKey) Say("YARD BOSS", "This menu is for the server owner: mods\\rgc_shop\\admin.key is missing or wrong.", true, 5000);
        else if (!IsHost()) Say("HOST ONLY", "The yard boss menu works on the host's game.", true, 5000);
        else { g_adminPanel = !g_adminPanel; ml->FreeMouse(MOD, g_adminPanel || g_panel); }
    }
    if (g_adminPanel && (!g_adminKey || !IsHost())) { g_adminPanel = false; ml->FreeMouse(MOD, g_panel); }
    std::string spawn; bool station = false, redeem = false;
    { std::lock_guard<std::mutex> lk(g_adminLock); spawn.swap(g_wantSpawn); station = g_wantSpawnStation; redeem = g_wantRedeem; g_wantRedeem = false; }
    if (!spawn.empty() && g_adminKey && IsHost()) SpawnNow(site, spawn, station);
    if (redeem) Redeem(GetClip(), site);
    BankTick(site);
}

// ---- the yard boss's sheet
static void DrawAdmin() {
    if (!g_adminPanel) return;
    const float k = paper::S();
    const ImVec2 disp = ImGui::GetIO().DisplaySize;
    ImGui::SetNextWindowSize(ImVec2(560 * k, 0), ImGuiCond_Always);
    ImGui::SetNextWindowPos(ImVec2(disp.x * 0.70f, disp.y * 0.45f), ImGuiCond_Appearing, ImVec2(0.5f, 0.5f));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding, ImVec2(26 * k, 22 * k));
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing, ImVec2(8 * k, 4 * k));
    if (ImGui::Begin("##rgc_boss", nullptr, ImGuiWindowFlags_NoTitleBar | ImGuiWindowFlags_NoResize | ImGuiWindowFlags_NoCollapse |
                     ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_AlwaysAutoResize)) {
        paper::Sheet();
        ImDrawList* dl = ImGui::GetWindowDrawList();
        const float w = ImGui::GetContentRegionAvail().x;
        ImGui::Dummy(ImVec2(0, 10 * k));
        const ImVec2 h0 = ImGui::GetCursorScreenPos();
        const ImVec2 rs = Measure(FBlack(), 54 * k, "RGC");
        TextAt(dl, FBlack(), 54 * k, h0, paper::kRed, "RGC");
        const float x2 = h0.x + rs.x + 14 * k;
        dl->AddRectFilled(ImVec2(x2 - 7 * k, h0.y + 8 * k), ImVec2(x2 - 5 * k, h0.y + rs.y - 8 * k), paper::kRule);
        const ImVec2 cs = Measure(FBold(), 13.5f * k, CREW), tts = Measure(FBlack(), 27 * k, "YARD BOSS");
        const float y2 = h0.y + (rs.y - cs.y - 2 * k - tts.y) * 0.5f;
        TextAt(dl, FBold(), 13.5f * k, ImVec2(x2, y2), paper::kRed, CREW);
        TextAt(dl, FBlack(), 27 * k, ImVec2(x2, y2 + cs.y + 2 * k), paper::kInk, "YARD BOSS");
        {   // the HOST ONLY stamp, and the X
            const ImVec2 hs = Measure(FBlack(), 13 * k, "HOST ONLY");
            const ImVec2 sa(x2 + tts.x + 16 * k, y2 + cs.y + 6 * k), sb(sa.x + hs.x + 14 * k, sa.y + hs.y + 8 * k);
            dl->AddRect(sa, sb, paper::kRed, 0, 0, 2 * k);
            TextAt(dl, FBlack(), 13 * k, ImVec2(sa.x + 7 * k, sa.y + 4 * k), paper::kRed, "HOST ONLY");
            const float c = 22 * k;
            const ImVec2 back = ImGui::GetCursorScreenPos(), xa(h0.x + w - c, h0.y + 2 * k);
            ImGui::SetCursorScreenPos(xa);
            if (ImGui::InvisibleButton("##bossclose", ImVec2(c, c))) { g_adminPanel = false; ml->FreeMouse(MOD, g_panel); }
            const float in = ImGui::IsItemHovered() ? 2 * k : 3.5f * k;
            dl->AddLine(ImVec2(xa.x + in, xa.y + in), ImVec2(xa.x + c - in, xa.y + c - in), paper::kRed, 4.2f * k);
            dl->AddLine(ImVec2(xa.x + c - in, xa.y + in), ImVec2(xa.x + in, xa.y + c - in), paper::kRed, 4.2f * k);
            ImGui::SetCursorScreenPos(back);
        }
        ImGui::Dummy(ImVec2(w, rs.y + 4 * k));
        // tabs
        auto tabs = [&](const char* const* names, int n, int& sel, const char* idp) {
            const ImVec2 p = ImGui::GetCursorScreenPos(); float x = p.x; const float ts = 14.5f * k, th = 30 * k;
            for (int i = 0; i < n; i++) {
                const ImVec2 sz = Measure(FBlack(), ts, names[i]);
                ImGui::SetCursorScreenPos(ImVec2(x, p.y));
                if (ImGui::InvisibleButton((std::string(idp) + names[i]).c_str(), ImVec2(sz.x + 16 * k, th))) sel = i;
                TextAt(dl, FBlack(), ts, ImVec2(x + 8 * k, p.y + (th - sz.y) * 0.5f - 2 * k), sel == i || ImGui::IsItemHovered() ? paper::kInk : paper::kMuted, names[i]);
                if (sel == i) dl->AddRectFilled(ImVec2(x + 8 * k, p.y + th - 5 * k), ImVec2(x + 8 * k + sz.x, p.y + th - 2 * k), paper::kRed);
                x += sz.x + 22 * k;
            }
            ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + th));
        };
        static const char* top[2] = { "SPAWN", "ASSIGN" };
        tabs(top, 2, g_adminTab, "##bt");
        {
            const ImVec2 q = ImGui::GetCursorScreenPos();
            dl->AddRectFilled(q, ImVec2(q.x + w, q.y + 4 * k), paper::kInk);
            dl->AddRectFilled(ImVec2(q.x, q.y + 7 * k), ImVec2(q.x + w, q.y + 8.5f * k), paper::kRed);
            ImGui::Dummy(ImVec2(w, 16 * k));
        }
        std::vector<RowInfo> rows;
        { std::lock_guard<std::mutex> lk(g_rowsLock); Refresh(); rows = g_rows; }
        const float rowH = 46 * k, bw = 150 * k;
        if (g_adminTab == 0) {
            static const char* kinds[3] = { "VEHICLES", "ATTACHMENTS", "TRAILERS" };
            tabs(kinds, 3, g_spawnKind, "##bk");
            ImGui::Dummy(ImVec2(0, 4 * k));
            const float half = (w - 8 * k) * 0.5f;
            if (SmallButton("##bring", "BRING TO ME", half, !g_atStation)) g_atStation = false;
            ImGui::SameLine(0, 8 * k);
            if (SmallButton("##station", "AT THE STATION", half, g_atStation)) g_atStation = true;
            ImGui::Dummy(ImVec2(0, 6 * k));
            const uint16_t want = g_spawnKind == 1 ? 0x101 : g_spawnKind == 2 ? 0x102 : 0x100;
            int n = 0; for (auto& r : rows) if (r.type == want) n++;
            const float listH = std::min(n * rowH + 4 * k, 420 * k);
            ImGui::PushStyleColor(ImGuiCol_ChildBg, ImVec4(0, 0, 0, 0));
            ImGui::BeginChild("##bosslist", ImVec2(w, listH), 0, n * rowH > listH ? 0 : ImGuiWindowFlags_NoScrollbar);
            for (auto& r : rows) {
                if (r.type != want) continue;
                if (ListRow("sp" + r.id, r.display, r.mod ? "mod  ·  " + r.id : "the game's  ·  " + r.id, paper::kMuted, "SPAWN FREE", false, bw)) {
                    std::lock_guard<std::mutex> lk(g_adminLock); g_wantSpawn = r.id; g_wantSpawnStation = g_atStation;
                }
            }
            ImGui::Dummy(ImVec2(0, 0));
            ImGui::EndChild();
            ImGui::PopStyleColor();
            ImGui::Dummy(ImVec2(0, 6 * k));
            paper::Note("Spawned machines cost nothing and are the host's. A game item spawned here becomes the host's for good, as with the loader's own spawner. In a seat, everything comes to the forward station.");
        } else {
            SubHead("THE PLAYER");
            {
                const ImVec2 p = ImGui::GetCursorScreenPos();
                const std::string who = g_assignTo.empty() ? "no RGC ID yet" : g_assignTo;
                TextAt(dl, FMono(), 26 * k, ImVec2(p.x, p.y + 4 * k), g_assignTo.empty() ? paper::kMuted : paper::kInk, who.c_str());
                ImGui::SetCursorScreenPos(ImVec2(p.x + w - bw, p.y + 4 * k));
                if (SmallButton("##pasteid", "PASTE RGC ID", bw, false)) {
                    std::string c = GetClip(), id;
                    for (char ch : c) if (isalnum((unsigned char)ch)) id += (char)toupper((unsigned char)ch);
                    if (id.size() == 8) g_assignTo = id; else Say("NO RGC ID ON THE CLIPBOARD", "Copy the player's 8-letter RGC ID (on their card's MY FLEET tab), then press PASTE RGC ID.", true, 6000);
                }
                ImGui::SetCursorScreenPos(ImVec2(p.x, p.y + 40 * k));
                ImGui::Dummy(ImVec2(w, 0));
            }
            SubHead("GIVE A MACHINE");
            int n = 0; for (auto& r : rows) if (Sellable(r)) n++;
            const float listH = std::min(n * rowH + 4 * k, 330 * k);
            ImGui::PushStyleColor(ImGuiCol_ChildBg, ImVec4(0, 0, 0, 0));
            ImGui::BeginChild("##deedlist", ImVec2(w, listH), 0, n * rowH > listH ? 0 : ImGuiWindowFlags_NoScrollbar);
            for (auto& r : rows) {
                if (!Sellable(r)) continue;
                const char* kind = r.type == 0x101 ? "attachment" : r.type == 0x102 ? "trailer" : "vehicle";
                if (ListRow("dd" + r.id, r.display, std::string(kind) + "  ·  " + Money(PriceNow(r.id, r.type)), paper::kMuted, "MAKE DEED", false, bw)) {
                    if (g_assignTo.empty()) Say("WHO GETS IT?", "Paste the player's RGC ID first.", true, 5000);
                    else {
                        g_lastDeed = MakeDeed(g_assignTo, r.id);
                        SetClip(g_lastDeed);
                        char t[200]; snprintf(t, sizeof t, "A deed for %s to %s is on your clipboard. Send it to them.", r.display.c_str(), g_assignTo.c_str());
                        Say("DEED MADE", t, false, 6000);
                        ml->Log(MOD, "yard boss: deed for %s to %s", r.id.c_str(), g_assignTo.c_str());
                    }
                }
            }
            ImGui::Dummy(ImVec2(0, 0));
            ImGui::EndChild();
            ImGui::PopStyleColor();
            if (!g_lastDeed.empty()) {
                SubHead("LAST DEED (ON YOUR CLIPBOARD)");
                const ImVec2 p = ImGui::GetCursorScreenPos();
                TextAt(dl, FMono(), 15 * k, p, paper::kInk, g_lastDeed.c_str());
                ImGui::Dummy(ImVec2(w, 22 * k));
            }
            ImGui::Dummy(ImVec2(0, 6 * k));
            paper::Note("The player sends you their RGC ID (their card, MY FLEET tab). Paste it, press MAKE DEED and send them the code. They copy it and press REDEEM A CODE: the machine is theirs, free. Each code works once, for that player only.");
        }
        paper::KeepOnScreen();
    }
    ImGui::End();
    ImGui::PopStyleVar(2);
}

// ---- the hook: the board's order of a row
static void OnOrder(uintptr_t site, uint8_t* req) {
    std::string id;
    if (site && req && Readable(req, 0x10) && SafeStr(*(const char**)req, *(const uint64_t*)(req + 8), id)) {
        RowInfo r;
        if (LookUp(id, r) && r.mod && (r.type == 0x100 || r.type == 0x101 || r.type == 0x102)) {
            if (IsRented(id)) { g_order(site, req); return; }     // rented: on the board, charged by the seat hour
            const bool everRented = RentedEver(id);
            std::lock_guard<std::mutex> lock(g_lock);
            ReadOwned();
            const std::string key = Low(id);
            if (!g_owned.count(key) && !everRented && HaveOne(site, id)) {
                g_owned.insert(key);                        // already out on the site from before: it is yours, free
                SaveOwned();
                g_tagsDirty = true;
                ml->Log(MOD, "%s: one of yours is on the site already, counted as bought", id.c_str());
            }
            if (!g_owned.count(key) && !Certified(id, r.type)) {
                char t[200];
                snprintf(t, sizeof t, "%s needs %.0f certified hours on the clock. You have %.1f h.", r.display.c_str(),
                         CertHours(id, r.type), CareerSec() / 3600.0);
                Say("NOT CERTIFIED YET", t, true, 7000);
                return;
            }
            if (!g_owned.count(key)) {
                double price = PriceNow(id, r.type);
                double* acct = (double*)(site + MONEY);
                if (price > 0) {
                    if (!Writable(acct, sizeof(double)) || !std::isfinite(*acct)) {
                        ml->Log(MOD, "%s: the account could not be read, so it was not ordered", id.c_str());
                        Say("RGC SHOP", "Your account could not be read, so nothing was ordered.", true, 5000);
                        return;
                    }
                    char t[160];
                    if (*acct < price) {
                        snprintf(t, sizeof t, "%s costs %s. You have %s.", r.display.c_str(),
                                 Money(price).c_str(), Money(*acct).c_str());
                        Say("NOT ENOUGH MONEY", t, true, 6000);
                        ml->Log(MOD, "%s refused: %.0f costs more than the %.0f in the account", id.c_str(), price, *acct);
                        return;
                    }
                    const ULONGLONG now = GetTickCount64();
                    const double secs = GetNum("confirm seconds", 15);
                    if (secs > 0 && (g_pending != key || now > g_pendingUntil)) {
                        g_pending = key;
                        g_pendingUntil = now + (ULONGLONG)(secs * 1000);
                        snprintf(t, sizeof t, "%s costs %s. Order it again within %.0f s to buy it.", r.display.c_str(),
                                 Money(price).c_str(), secs);
                        Say("BUY IT?", t, false, (unsigned)(secs * 1000));
                        return;
                    }
                    g_pending.clear();
                    *acct -= price;
                    g_owned.insert(key);
                    SaveOwned();
                    SetItemNum("paid", id, price);
                    g_tagsDirty = true;
                    snprintf(t, sizeof t, "%s is yours for %s. %s left in the account.", r.display.c_str(), Money(price).c_str(), Money(*acct).c_str());
                    Say("BOUGHT", t, false, 6000);
                    ml->Log(MOD, "bought %s for %.0f, %.0f left in the account", id.c_str(), price, *acct);
                } else {
                    g_owned.insert(key);                    // price 0: free, as before
                    SaveOwned();
                }
            }
        }
    }
    g_order(site, req);
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) {
    if (why != DLL_PROCESS_ATTACH) return TRUE;
    DisableThreadLibraryCalls(h);
    if (!(ml = MLBind())) return TRUE;                       // no loader: do nothing
    if (ml->version < 3 || !ml->game_id || strncmp(ml->game_id, BUILD, 12)) {
        ml->Log(MOD, "off: made for game build %s only, this is %s", BUILD, ml->version >= 3 && ml->game_id ? ml->game_id : "unknown");
        return TRUE;
    }
    // the routines must be what this was written against (the same bytes the loader's own spawner checks)
    if (!BytesAre(ORDER_FN, "555756534883ec684889cb4889d680b9") || !BytesAre(CATALOG_FN, "4157415641554154") ||
        !BytesAre(CAT_STOCK_AT, "41b8") || !BytesAre(ORDER_CALL, "e8")) {
        ml->Log(MOD, "off: the game's order or catalog is not what this was made for");
        return TRUE;
    }
    g_catalog = (CatalogFn)(void*)(ml->game + CATALOG_FN);
    if (BytesAre(FIND_MINE, "4157415641554154555756534881ec88000000")) g_findMine = (FindMineFn)(void*)(ml->game + FIND_MINE);
    else ml->Log(MOD, "the game's find-yours is not what this was made for: machines already on the site will cost money too");
    if (!ml->Subscribe(MOD, ML_TICK, (void*)&OnTick)) ml->Log(MOD, "no tick event: the time clock is off");
    if (!ml->Subscribe(MOD, ML_FRAME, (void*)&OnFrame)) ml->Log(MOD, "no frame event: the price notes will not show");
    g_stock = *(const uint32_t*)(ml->game + CAT_STOCK_AT + 2) / 0x20;
    if (!ml->HookCall(MOD, ORDER_CALL, ORDER_FN, (void*)&OnOrder, (void**)&g_order) || !g_order) {
        ml->Log(MOD, "off: the board's order could not be hooked (see the lines above)");
        return TRUE;
    }
    HookShop();
    if (BytesAre(OWN_GAME, "4157415641554154555756534881ec48010000")) g_ownGame = (OwnGameFn)(void*)(ml->game + OWN_GAME);
    ReadAdminKey();
    {   // the game's sale lines: the pay stub's "sold this shift" and the loan payments
        static const uint32_t LOGGER = 0x19F1B10, SALE1 = 0xEF6D01, SALE2 = 0xF4E77A;
        if (BytesAre(LOGGER, "4154555756534881ec30040000") && BytesAre(SALE1, "e8") && BytesAre(SALE2, "e8")) {
            const bool a = ml->HookCall(MOD, SALE1, LOGGER, (void*)&OnSaleLog1, (void**)&g_log1) && g_log1;
            const bool b = ml->HookCall(MOD, SALE2, LOGGER, (void*)&OnSaleLog2, (void**)&g_log2) && g_log2;
            ml->Log(MOD, "sales: %s", a && b ? "on (pay stubs list what you sold; loans are paid from sales)" : "partly off (see above)");
        } else ml->Log(MOD, "sales: off (the game's sale lines are not what this was made for)");
    }
    const std::string sp = Low(Get("show prices"));
    if (sp != "false" && sp != "0" && sp != "no" && sp != "off") {
        if (BytesAre(TILE_FN, "555756534881ec18010000") && BytesAre(TILE_CALL, "e8") &&
            ml->HookCall(MOD, TILE_CALL, TILE_FN, (void*)&OnTile, (void**)&g_tile) && g_tile)
            ml->Log(MOD, "price tags on the board's magnets: on");
        else ml->Log(MOD, "price tags on the board's magnets: off (the game's board is not what this was made for)");
    }
    ml->Log(MOD, "on: mod machines cost money at the forward station (%u stock rows, markup %s)", g_stock, Get("markup").c_str());
    return TRUE;
}
