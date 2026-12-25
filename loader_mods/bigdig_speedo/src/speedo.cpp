// bigdig_speedo: a speed readout always on screen, for whatever you are driving (a code mod for the Dirt Town Mod Loader).
//
// It reads no machine data: each frame it asks the loader where you are (seated, that is the machine's place) and
// works out your ground speed from how far you moved over the last ~0.4 s. So it works in any machine, modded or the
// game's own, and on foot. Drawn with the game's Dear ImGui (1.92.9 docking) on a paper slip in a corner of the screen.
// Built by loader_mods/bigdig_speedo/build.bat.
#include "paper.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <stdlib.h>

static const char* const MOD = "bigdig_speedo";
static const MLApi* ml = 0;

// ---- settings (mod_configs\bigdig_speedo.ini), read once a second
static bool g_shown = true, g_mph = false;
static int g_corner = 2;                                 // 0 top left, 1 top right, 2 bottom left, 3 bottom right
static float g_offX = 400.0f, g_offY = 0.0f;             // v1.1: moved in from the corner, pixels at 1080 lines
static ULONGLONG g_readAt = 0;

static bool Is(const char* a, const char* b) { return _stricmp(a, b) == 0; }

static void ReadSettings() {
    char v[48];
    ml->Setting(MOD, "shown", v, sizeof v);
    g_shown = !(Is(v, "false") || Is(v, "no") || Is(v, "0") || Is(v, "off"));
    ml->Setting(MOD, "units", v, sizeof v);
    g_mph = Is(v, "mph");
    ml->Setting(MOD, "corner", v, sizeof v);
    g_corner = Is(v, "top left") ? 0 : Is(v, "top right") ? 1 : Is(v, "bottom right") ? 3 : 2;
    ml->Setting(MOD, "offset x", v, sizeof v);
    g_offX = (float)atof(v);
    ml->Setting(MOD, "offset y", v, sizeof v);
    g_offY = (float)atof(v);
}

// ---- the speed: positions of the last second, the speed over the newest ~0.4 s of them
struct Sample { double t, x, z; };
static Sample g_ring[256];
static int g_head = 0, g_count = 0;
static double g_speed = 0.0;                             // m/s, ground (level) speed

static double Now() {
    static LARGE_INTEGER f = {};
    if (!f.QuadPart) QueryPerformanceFrequency(&f);
    LARGE_INTEGER c;
    QueryPerformanceCounter(&c);
    return double(c.QuadPart) / double(f.QuadPart);
}

static void Reset() { g_count = 0; g_speed = 0.0; }

static void Track(const double p[3]) {
    double t = Now();
    if (g_count) {
        const Sample& last = g_ring[(g_head + 255) & 255];
        double dx = p[0] - last.x, dz = p[2] - last.z;
        // a jump (boarding another machine, a respawn, a move) or a long gap (a pause, a load): start afresh
        if (dx * dx + dz * dz > 30.0 * 30.0 || t - last.t > 1.0) Reset();
    }
    g_ring[g_head] = { t, p[0], p[2] };
    g_head = (g_head + 1) & 255;
    if (g_count < 256) g_count++;
    // the oldest sample at least 0.4 s back (or the oldest kept), against the newest
    const Sample& now = g_ring[(g_head + 255) & 255];
    const Sample* old = 0;
    for (int i = 1; i < g_count; i++) {
        const Sample& s = g_ring[(g_head + 255 - i) & 255];
        old = &s;
        if (now.t - s.t >= 0.4) break;
    }
    if (!old || now.t - old->t < 0.1) return;             // too little time yet: keep the last reading
    double dx = now.x - old->x, dz = now.z - old->z;
    g_speed = sqrt(dx * dx + dz * dz) / (now.t - old->t);
}

// ---- drawing
static void Draw() {
    MLImGui g;
    if (!ml->ImGui(&g)) return;
    paper::Begin(g);
    const float k = paper::S();
    ImDrawList* dl = ImGui::GetForegroundDrawList();
    ImVec2 ds = ImGui::GetIO().DisplaySize;

    double v = g_speed * (g_mph ? 2.2369363 : 3.6);
    int shown = int(v + 0.5);
    char num[16];
    snprintf(num, sizeof num, "%d", shown < 0 ? 0 : shown > 999 ? 999 : shown);
    const char* unit = g_mph ? "MPH" : "KM/H";

    ImVec2 ns, us;
    { paper::Font f(paper::fMonoBold, 34.0f); ns = ImGui::CalcTextSize(num); }
    { paper::Font f(paper::fBold, paper::kCaps); us = ImGui::CalcTextSize(unit); }
    const float padX = floorf(14 * k), gap = floorf(8 * k), margin = floorf(18 * k);
    float digitsW;                                        // the box sizes to three digits
    { paper::Font f(paper::fMonoBold, 34.0f); digitsW = ImGui::CalcTextSize("000").x; }
    const float W = floorf(padX * 2 + digitsW + gap + us.x), H = floorf(ns.y + 12 * k);

    float ox = floorf(g_offX * k), oy = floorf(g_offY * k);   // in from the corner's sides
    float x = (g_corner == 1 || g_corner == 3) ? ds.x - W - margin - ox : margin + ox;
    float y = (g_corner == 0 || g_corner == 1) ? margin + oy : ds.y - H - margin - oy;
    if (x < 0) x = 0; if (x > ds.x - W) x = ds.x - W;
    if (y < 0) y = 0; if (y > ds.y - H) y = ds.y - H;
    if (g_corner <= 1) {                                  // stay below the notes at the top
        float nb = ml->NoticeBottom();
        if (nb > 0 && y < nb + floorf(6 * k)) y = nb + floorf(6 * k);
    }
    ImVec2 a(floorf(x), floorf(y)), b(floorf(x + W), floorf(y + H));
    paper::Paper(dl, a, b);
    paper::Frame(dl, a, b, paper::Px(1.5f), paper::Col(paper::kInk, 0.55f));

    float numRight = a.x + padX + digitsW;                // digits right-aligned, so the unit stays put
    { paper::Font f(paper::fMonoBold, 34.0f);
      dl->AddText(ImVec2(numRight - ns.x, a.y + floorf((H - ns.y) * 0.5f)), paper::kInk, num); }
    { paper::Font f(paper::fBold, paper::kCaps);
      dl->AddText(ImVec2(numRight + gap, a.y + floorf((H - us.y) * 0.5f) + floorf(5 * k)), paper::kMuted, unit); }
}

static void OnFrame(uintptr_t site) {
    if (!site) return;
    ULONGLONG ms = GetTickCount64();
    if (ms - g_readAt > 1000) { ReadSettings(); g_readAt = ms; }
    if (ml->KeyPressed(MOD, "toggle speedo")) {
        g_shown = !g_shown;
        ml->SetSetting(MOD, "shown", g_shown ? "true" : "false");
        g_readAt = ms;
    }
    double p[3];
    if (!ml->Controlled(site) || !ml->PlayerPos(site, p)) { Reset(); return; }
    Track(p);
    if (g_shown) Draw();
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) {
    if (why != DLL_PROCESS_ATTACH) return TRUE;
    DisableThreadLibraryCalls(h);
    if (!(ml = MLBind())) return TRUE;                    // no Mod Loader: do nothing
    if (ml->Subscribe(MOD, ML_FRAME, (void*)&OnFrame)) {
        char key[24] = "";
        ml->KeyName(MOD, "toggle speedo", key, sizeof key);
        ml->Log(MOD, "ready: speed readout on screen, %s shows or hides it", key[0] ? key : "(no key set)");
    } else
        ml->Log(MOD, "the frame event is not available on this game build: no speed readout");
    return TRUE;
}
