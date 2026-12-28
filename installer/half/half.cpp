// Окно установщика LOVI «Половины»: слева действия, справа живой рой и то, что умеет программа.
// Живёт внутри обычного установщика Inno: тот показывает это окно вместо мастера, а само окно запускает тот же
// файл в тихом режиме и получает от него ход работы. Не открылось окно — остаётся обычный мастер.
// Сборка: build.sh (mingw-w64, 32 бита, без внешних библиотек).
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WINVER 0x0A00
#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <windowsx.h>
#include <mmsystem.h>
#include <objidl.h>
#include <shlobj.h>
#include <shobjidl.h>
#include <tlhelp32.h>
#include <gdiplus.h>
#include <algorithm>
#include <cmath>
#include <functional>
#include <string>
#include <vector>
#include "art.h"

using namespace Gdiplus;
typedef std::wstring Str;
typedef float F;

static HINSTANCE g_dll;
static const F W = 840, H = 520, PX = 424, PY = 14, PW = 402, PH = 492, MX = PX + PW / 2, MY = PY + PH * .44f, R = 108, TAU = 6.2831853f, PI = 3.1415927f;
static const UINT WM_STEP = WM_APP + 1;          // от тихой установки: wParam сделано, lParam всего; ответ 1 — пора остановиться

static F clamp(F v, F a, F b) { return v < a ? a : v > b ? b : v; }
static F ease(F q) { q = clamp(q, 0, 1); return q * q * (3 - 2 * q); }
static F frac(F v) { return v - floorf(v); }
static F rnd(F n) { return frac(sinf(n * 127.1f) * 43758.5f); }
static F rnd2(F i, F k) { return (F)(sin(i * 12.9898 + k * 78.233) * 43758.5453 - floor(sin(i * 12.9898 + k * 78.233) * 43758.5453)); }

struct Theme { DWORD bg, fg, mu, card, soft, line, ac, dk; F level; };
static const Theme DARK = {0x161412, 0xF4F0E9, 0x9B9388, 0x221F1C, 0x24211E, 0x3A352F, 0xFF6B4A, 0xFFC2AE, .12f};
static const Theme LIGHT = {0xF5F1EA, 0x1D1B18, 0x77716A, 0xFFFDF9, 0xEAE5DC, 0xD6CFC4, 0xFF5C39, 0x8A3A55, .13f};

static Color tone(DWORD c, F a = 1) { return Color((BYTE)(clamp(a, 0, 1) * 255 + .5f), (c >> 16) & 255, (c >> 8) & 255, c & 255); }
static DWORD mix(DWORD a, DWORD b, F k) {
    DWORD out = 0;
    for (int s = 0; s <= 16; s += 8) { F v = ((a >> s) & 255) * (1 - k) + ((b >> s) & 255) * k; out |= (DWORD)(v + .5f) << s; }
    return out;
}

// --- что показываем -----------------------------------------------------------------------
struct Smart { const float* sign; const wchar_t* name; int mb; int figure; bool on; const char* key; const wchar_t* say; };
static Smart SMART[] = {
    {S_image, L"Убрать фон с фото", 170, 1, true, "cutout", L"Человек или товар без лишнего фона"},
    {S_find, L"Увеличить фото", 64, 7, true, "upscale", L"Мелкий снимок станет крупным и чётким"},
    {S_broom, L"Стереть лишнее", 88, 8, true, "erase", L"Обведи предмет, и его больше нет"},
    {S_mic, L"Отделить голос", 64, 2, true, "voice", L"Минусовка и чистый голос из песни"},
    {S_music, L"Распознать ноты", 117, 3, false, "notes", L"Сфотографируй ноты и послушай их"},
    {S_wavy, L"Разобрать песню", 390, 10, false, "analysis", L"Аккорды, темп и тональность"},
    {S_text, L"Речь в текст", 520, 9, false, "speech", L"Запись разговора станет текстом"}};
static const int SMARTS = 7;
static const wchar_t* FIG_NAME[] = {L"Скачать видео", L"Убрать фон с фото", L"Отделить голос", L"Распознать ноты", L"Смонтировать ролик",
                                    L"Одно нажатие, цепочка дел", L"", L"Увеличить фото", L"Стереть лишнее с фото", L"Речь в текст", L"Разобрать песню"};
static const wchar_t* STEPS[] = {L"Подготовка", L"Установка", L"Звук и видео", L"Завершение"};
enum { HELLO, CHOOSE, WORK, READY, SORRY, MANAGE, REMOVE, GONE };
// что делаем: новая установка или то, что выбрали, когда LOVI уже стоит
enum { PUT, AGAIN, UPDATE, REPAIR, OLDER, KEEP, DROP };
enum { ID_MIN = 1, ID_CLOSE, ID_GO, ID_DESK, ID_DIR, ID_SMART, ID_BACK, ID_ALL, ID_LLM, ID_CANCEL, ID_SHOW, ID_OPEN, ID_AGAIN, ID_DO, ID_WIPE, ID_ROW = 60, ID_ONE = 100, ID_PLACE = 200 };

struct Dot { F x, y, z, h, h1, h2, h3, h4, h5, px, py; };
struct Pos { F x, y, z; int c; };
struct Zone { int id; RectF r; };
struct Place { Str path, name; double free; };

static Dot D[MANY];
static short MAP[11][MANY];

static void rot(F& x, F& y, F& z, F yaw, F pit) {
    F c = cosf(yaw), s = sinf(yaw), a = x * c - z * s, b = x * s + z * c;
    x = a; z = b; c = cosf(pit); s = sinf(pit); a = y * c - z * s; b = y * s + z * c; y = a; z = b;
}

static void build() {
    for (int i = 0; i < MANY; i++) {
        F y = 1 - 2 * (i + .5f) / MANY, r = sqrtf(1 - y * y), a = i * 2.399963f;
        D[i] = {cosf(a) * r, y, sinf(a) * r, rnd((F)i), rnd2((F)i, 1), rnd2((F)i, 2), powf(rnd2((F)i, 3), .8f), rnd2((F)i, 4), rnd2((F)i, 5), 0, 0};
    }
    std::vector<std::pair<F, int>> a(MANY), b(MANY);
    for (int f = 0; f < 11; f++) {
        for (int i = 0; i < MANY; i++) {
            a[i] = {atan2f(D[i].y, D[i].x) + .3f * D[i].z, i};
            b[i] = {atan2f(FIG[f][i * 3 + 1] / 10000.f, FIG[f][i * 3] / 10000.f), i};
        }
        std::sort(a.begin(), a.end()); std::sort(b.begin(), b.end());
        for (int i = 0; i < MANY; i++) MAP[f][a[i].second] = (short)b[i].second;
    }
}

static F g_clock = 0;

static Pos ball(int v, const Dot& o, int i) {        // девять видов роя, те же, что в LOVI AI (lovi/llm/swarm.py)
    F t = g_clock * .36f, x = 0, y = 0, z = 0;
    switch (v) {
    case 0: { F w = 1 + .03f * sinf(g_clock * 2 + o.h * 7), c = cosf(g_clock * .32f), s = sinf(g_clock * .32f), X = o.x * c + o.z * s, Z = o.z * c - o.x * s, C = cosf(.35f), S = sinf(.35f);
        x = X * w; y = (o.y * C - Z * S) * w; z = (Z * C + o.y * S) * w; break; }
    case 1: { F u = o.h3, a = u * 4.6f + (i % 3) * 2.094f + (o.h4 - .5f) * .6f * (1 - u * .5f) + t * 1.3f, r = .05f + u * 1.32f;
        x = cosf(a) * r; y = (o.h5 - .5f) * .34f * (1 - u); z = sinf(a) * r; rot(x, y, z, 0, .95f); break; }
    case 2: { int rows = std::max(8, (int)roundf(sqrtf(MANY / 3.f))), per = (MANY + rows - 1) / rows; F a = (i % per) / (F)per * TAU + t * .7f, b = (i / per) / (F)rows * TAU + t * 1.8f, q = .9f + .36f * cosf(b);
        x = cosf(a) * q; y = .36f * sinf(b); z = sinf(a) * q; rot(x, y, z, 0, .85f); break; }
    case 3: { int ac = (int)roundf(sqrtf(MANY * 1.7f)), dn = (MANY + ac - 1) / ac; x = (i % ac) / (F)(ac - 1) * 2.5f - 1.25f; z = (i / ac) / (F)(dn - 1) * 1.6f - .8f;
        y = sinf(x * 3.4f - t * 6) * .2f + sinf(z * 4 + t * 4) * .13f; rot(x, y, z, sinf(t) * .35f, .78f); break; }
    case 4: { int sd = (int)ceilf(sqrtf(ceilf(MANY / 6.f))), f = i % 6, k = i / 6; F u = (k % sd) / (F)(sd - 1) * 2 - 1, w2 = (k / sd) / (F)(sd - 1) * 2 - 1, w = f % 2 ? 1.f : -1.f, b = .7f * (1 + sinf(t * 4) * .03f);
        int q = f >> 1; x = (q == 0 ? w : u) * b; y = (q == 0 ? u : q == 1 ? w : w2) * b; z = (q == 2 ? w : w2) * b; rot(x, y, z, t * 1.2f, .55f); break; }
    case 5: { t *= 2.8f; F a = i / (F)MANY * 18.8496f + t * .7f, k = (70 + 46 * sinf(a * 1.67f + t * .4f)) / 88;
        x = cosf(a) * k + (o.h2 - .5f) * .07f; y = sinf(a * 1.33f) * k * .8f + (o.h1 - .5f) * .07f; z = sinf(a) * .55f; break; }
    case 6: { t *= 2.8f; int ray = i * 48 / MANY; F a = ray / 48.f * TAU, k = (44 + o.h2 * (34 + 46 * fabsf(sinf(t * 2.2f + ray * .7f)))) / 96; x = cosf(a) * k; y = sinf(a) * k; break; }
    case 7: { t *= 2.8f; int q = i % 3; F a = o.h2 * TAU + t * .5f, k = (106 - q * 18) / 92.f; x = cosf(a) * k; y = sinf(a) * k; F c = cosf(q * .9f + t * (.4f + q * .25f)), s = sinf(q * .9f + t * (.4f + q * .25f)), X = x * c + z * s, Z = z * c - x * s;
        x = X; z = Z; c = cosf(q * 1.05f + t * .6f); s = sinf(q * 1.05f + t * .6f); F Y = y * c - z * s; z = y * s + z * c; y = Y; break; }
    default: { t *= 2.8f; x = o.x; y = o.y; z = o.z; rot(x, y, z, t * .3f, .2f); F w = 1 + .16f * sinf(x * 3 + t * 2.1f) * sinf(y * 3 + t * 1.7f); x *= w; y *= w; z *= w; } }
    F q = 360 / (360 - z * 96) * .94f;
    return {x * q, y * q, clamp(z, -1, 1), o.h < .5f ? 0 : o.h < .8f ? 2 : 1};
}

static Pos at(int n, int i) {
    if (n < 0) return ball(-n - 1, D[i], i);
    const short* f = FIG[n] + MAP[n][i] * 3;
    return {f[0] / 10000.f + sinf(g_clock * 1.9f + i) * .006f, f[1] / 10000.f + cosf(g_clock * 2.1f + i * 1.7f) * .006f, .75f, f[2]};
}

// --- окно ---------------------------------------------------------------------------------
static int helper();
struct App {
    HWND wnd = 0; HDC dc = 0; HBITMAP dib = 0; DWORD* bits = 0; Bitmap* canvas = 0; Bitmap* plate = 0; int w = 0, h = 0; F zoom = 1;
    PrivateFontCollection fonts; std::vector<FontFamily*> faces; std::vector<HANDLE> loaded;
    bool light = false, still = false, desk = true, llm = false, over = false, quit = false, stopping = false, small = false, fresh = false, cleaning = false, update = false, late = false;
    HANDLE opened = 0; F fade = 1;       // обновление: программа, которую открыли сами; late — она не показалась, нужна кнопка
    Str have, remover, kept;             // что уже стоит, чем удаляется и модели, увезённые человеком на другой диск
    int deed = PUT, choice = 0; bool wipe = false, live = false, relight = false, closing = false, thread = false; volatile LONG stage = 0;
    bool stands() const { return !have.empty(); }
    Str setup, version, dir, data; int need = 1536; std::vector<Place> places; bool picking = false;
    int state = HELLO, from = -1, to = -1, idx = -1, orb = -1, tour = 0, hot = 0, down = 0, focus = 0; F k = 1, hold = 0, p = 0, goal = 0, born = 0, lmcap = 0; int step = -1; F began = 0;
    F mx = -999, my = -999; std::vector<F> waves; std::vector<Zone> zones; HANDLE child = 0; HANDLE job = 0; F knob = 1;
    const Theme& T() { return light ? LIGHT : DARK; }

    void shape(int n) { if (n == to) return; from = to; to = n; k = still ? 1.f : 0.f; hold = 0; }
    void sphere() { orb = (orb + 1) % 9; shape(-1 - orb); }
    void go(int s) { state = s; born = g_clock; focus = 0; picking = false; }
    int count() { int n = 0; for (auto& s : SMART) n += s.on; return n; }
    int megabytes() { int n = llm ? helper() : 0; for (auto& s : SMART) if (s.on) n += s.mb; return n; }
    void look(int n) { tour = n; if (n == SMARTS) { if (!(to < 0 && k > .2f)) sphere(); } else shape(SMART[n].figure); }
};
static App* A;

static Str size_of(double mb) {
    wchar_t b[40];
    if (mb >= 1000) swprintf(b, 40, L"%.1f ГБ", mb / 1024); else swprintf(b, 40, L"%.0f МБ", mb);
    Str s = b; for (auto& c : s) if (c == L'.') c = L','; return s;
}

static int helper() {              // LOVI AI: программа берёт модель по памяти компьютера (lovi/llm/catalog.py, starter)
    static int mb = 0; if (!mb) { MEMORYSTATUSEX m; m.dwLength = sizeof m; mb = GlobalMemoryStatusEx(&m) && m.ullTotalPhys < 7ull << 30 ? 1331 : 3482; } return mb;
}

static bool can_stop();
static double space(const Str& path) {
    Str p = path; ULARGE_INTEGER free;
    while (p.size() > 3 && GetFileAttributesW(p.c_str()) == INVALID_FILE_ATTRIBUTES) { size_t n = p.find_last_of(L'\\'); if (n == Str::npos) break; p = p.substr(0, n < 3 ? 3 : n); }
    return GetDiskFreeSpaceExW(p.c_str(), &free, 0, 0) ? free.QuadPart / 1048576.0 : -1;
}

// --- уже установленная LOVI ----------------------------------------------------------------
static int newer(const Str& a, const Str& b) {          // 1 — a новее b, -1 — старее, 0 — та же
    const wchar_t *x = a.c_str(), *y = b.c_str();
    for (int i = 0; i < 4; i++) {
        wchar_t *nx = 0, *ny = 0; long u = wcstol(x, &nx, 10), v = wcstol(y, &ny, 10);
        if (u != v) return u > v ? 1 : -1;
        x = *nx == L'.' ? nx + 1 : nx; y = *ny == L'.' ? ny + 1 : ny;
    }
    return 0;
}
static bool exists(const Str& p) { return GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES; }
static Str folder_of(int csidl) { wchar_t p[MAX_PATH] = L""; SHGetFolderPathW(0, csidl, 0, 0, p); return p; }

struct Found { DWORD pid; Str name; };
static std::vector<Found> running(const Str& dir) {        // процессы из папки программы (своё имя и удалятор не в счёт)
    std::vector<Found> out; HANDLE list = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0); if (list == INVALID_HANDLE_VALUE) return out;
    Str root = dir + L"\\"; PROCESSENTRY32W e; e.dwSize = sizeof e;
    for (BOOL more = Process32FirstW(list, &e); more; more = Process32NextW(list, &e)) {
        if (e.th32ProcessID == GetCurrentProcessId() || !_wcsnicmp(e.szExeFile, L"unins", 5) || !_wcsnicmp(e.szExeFile, L"LOVI-Setup", 10)) continue;
        HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, e.th32ProcessID); if (!h) continue;
        wchar_t path[1024]; DWORD n = 1024;
        if (QueryFullProcessImageNameW(h, 0, path, &n) && !_wcsnicmp(path, root.c_str(), root.size())) out.push_back({e.th32ProcessID, e.szExeFile});
        CloseHandle(h);
    }
    CloseHandle(list); return out;
}
static bool main_one(const Str& n) { return !_wcsicmp(n.c_str(), L"LOVI.exe") || !_wcsicmp(n.c_str(), L"LOVI-Background.exe"); }
static void end_all(const Str& dir, bool only_main) {
    for (auto& q : running(dir)) {
        if (only_main && !main_one(q.name)) continue;
        HANDLE h = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, q.pid); if (!h) continue;
        TerminateProcess(h, 0); WaitForSingleObject(h, 5000); CloseHandle(h);
    }
}
static bool launch(const Str& exe, const Str& tail, DWORD wait) {
    Str line = L"\"" + exe + L"\" " + tail; std::vector<wchar_t> b(line.begin(), line.end()); b.push_back(0);
    STARTUPINFOW si = {sizeof si}; PROCESS_INFORMATION pi = {};
    SetEnvironmentVariableW(L"PYINSTALLER_RESET_ENVIRONMENT", L"1");
    if (!CreateProcessW(exe.c_str(), b.data(), 0, 0, FALSE, 0, 0, 0, &si, &pi)) return false;
    CloseHandle(pi.hThread); if (wait && WaitForSingleObject(pi.hProcess, wait) != WAIT_OBJECT_0) TerminateProcess(pi.hProcess, 1); CloseHandle(pi.hProcess); return true;
}
// Закрыть LOVI перед работой с её файлами. Фоновый процесс сначала просим уйти сам: он вернёт панель задач.
// Потом главная программа; сторож панели (LOVI-Dock) получает полторы секунды на то же самое, и только затем остальные.
static void close_lovi(const Str& dir, const Str& have) {
    if (running(dir).empty()) return;
    Str exe = dir + L"\\LOVI.exe";
    if (newer(have, L"3.157") >= 0 && exists(exe)) launch(exe, L"--alone-stop", 20000);      // раньше этой версии такой просьбы не было
    end_all(dir, true); Sleep(1500); end_all(dir, false);
}
static void wipe_tree(const Str& d) {
    size_t n = d.find_last_of(L'\\'); if (n == Str::npos || n < 3 || _wcsicmp(d.c_str() + n + 1, L"LOVI")) return;      // только наши папки «…\LOVI»
    std::vector<wchar_t> from(d.begin(), d.end()); from.push_back(0); from.push_back(0);
    SHFILEOPSTRUCTW op = {}; op.wFunc = FO_DELETE; op.pFrom = from.data(); op.fFlags = FOF_NO_UI;
    for (int i = 0; i < 8 && exists(d); i++) { SHFileOperationW(&op); if (exists(d)) Sleep(250); }
}
static Str moved_models(const Str& data) {          // models.where: человек увёз нейросети в свою папку, её не трогаем
    HANDLE f = CreateFileW((data + L"\\models.where").c_str(), GENERIC_READ, FILE_SHARE_READ, 0, OPEN_EXISTING, 0, 0); if (f == INVALID_HANDLE_VALUE) return L"";
    char raw[2048]; DWORD n = 0; ReadFile(f, raw, sizeof raw - 1, &n, 0); CloseHandle(f);
    while (n && (raw[n - 1] == '\n' || raw[n - 1] == '\r' || raw[n - 1] == ' ')) n--;
    raw[n] = 0; wchar_t w[2048] = L""; MultiByteToWideChar(CP_UTF8, 0, raw, -1, w, 2048); Str s = w;
    return !s.empty() && exists(s) && _wcsnicmp(s.c_str(), data.c_str(), data.size()) ? s : Str();
}
// Удалятор Inno перезапускает себя из временной папки и сразу выходит, поэтому ждём всё его семейство
static bool run_family(const Str& exe, const Str& tail) {
    HANDLE job = CreateJobObjectW(0, 0); if (!job) return false;
    Str line = L"\"" + exe + L"\" " + tail; std::vector<wchar_t> b(line.begin(), line.end()); b.push_back(0);
    STARTUPINFOW si = {sizeof si}; PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(exe.c_str(), b.data(), 0, 0, FALSE, CREATE_SUSPENDED, 0, 0, &si, &pi)) { CloseHandle(job); return false; }
    bool held = AssignProcessToJobObject(job, pi.hProcess); ResumeThread(pi.hThread); CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, 300000); CloseHandle(pi.hProcess);
    for (int i = 0; held && i < 1200; i++) {
        JOBOBJECT_BASIC_ACCOUNTING_INFORMATION info = {};
        if (!QueryInformationJobObject(job, JobObjectBasicAccountingInformation, &info, sizeof info, 0) || !info.ActiveProcesses) break;
        Sleep(250);
    }
    CloseHandle(job); return true;
}
static DWORD WINAPI close_chore(void*) { close_lovi(A->dir, A->have); return 0; }
static DWORD WINAPI drop_chore(void*) {          // удаление: закрыть, убрать программу и, только по галочке, данные
    App& a = *A; a.stage = 0; close_lovi(a.dir, a.have); a.stage = 1;
    if (!run_family(a.remover, L"/VERYSILENT /SUPPRESSMSGBOXES /NORESTART")) return 1;
    for (int i = 0; i < 40 && exists(a.dir + L"\\LOVI.exe"); i++) Sleep(250);
    if (exists(a.dir + L"\\LOVI.exe")) return 1;
    RegDeleteKeyValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Run", L"LOVI");      // автозапуск, который включали в самой программе
    if (a.wipe) {
        a.stage = 2; a.kept = moved_models(a.data);
        wipe_tree(a.data); wipe_tree(folder_of(CSIDL_LOCAL_APPDATA) + L"\\LOVI");
    }
    return 0;
}

// --- рисование ----------------------------------------------------------------------------
enum { MEDIUM, SEMI, BOLD, HEAD };

static void round_path(GraphicsPath& path, RectF r, F q) {
    q = std::min(q, std::min(r.Width, r.Height) / 2);
    path.AddArc(r.X, r.Y, q * 2, q * 2, 180, 90); path.AddArc(r.X + r.Width - q * 2, r.Y, q * 2, q * 2, 270, 90);
    path.AddArc(r.X + r.Width - q * 2, r.Y + r.Height - q * 2, q * 2, q * 2, 0, 90); path.AddArc(r.X, r.Y + r.Height - q * 2, q * 2, q * 2, 90, 90); path.CloseFigure();
}
static void fill(Graphics& g, RectF r, F q, Color c) { GraphicsPath p; round_path(p, r, q); SolidBrush b(c); g.FillPath(&b, &p); }
static void ring(Graphics& g, RectF r, F q, Color c, F w) { GraphicsPath p; r.Inflate(-w / 2, -w / 2); round_path(p, r, q); Pen pen(c, w); g.DrawPath(&pen, &p); }

static void sign(Graphics& g, const float* s, F cx, F cy, F size, Color c, F width = 2, F part = 1) {
    GraphicsPath path; F zoom = size / 24, x = 0, y = 0;
    auto X = [&](F v) { return cx + (v - 12) * zoom; }; auto Y = [&](F v) { return cy + (v - 12) * zoom; };
    for (; *s >= 0;) {
        int op = (int)*s++;
        if (op == 0) { path.StartFigure(); x = s[0]; y = s[1]; s += 2; }
        else if (op == 1) { if (s[0] == x && s[1] == y) { s += 2; continue; } path.AddLine(X(x), Y(y), X(s[0]), Y(s[1])); x = s[0]; y = s[1]; s += 2; }
        else { path.AddBezier(X(x), Y(y), X(s[0]), Y(s[1]), X(s[2]), Y(s[3]), X(s[4]), Y(s[5])); x = s[4]; y = s[5]; s += 6; }
    }
    Pen pen(c, width * zoom); pen.SetStartCap(LineCapRound); pen.SetEndCap(LineCapRound); pen.SetLineJoin(LineJoinRound);
    if (part < 1) { REAL dash[2] = {24 * part / width + .01f, 60}; pen.SetDashPattern(dash, 2); }
    g.DrawPath(&pen, &path);
}

struct Ink { Font* font; StringFormat* form; };
static FontFamily* face(int kind) { return kind < (int)A->faces.size() && A->faces[kind] ? A->faces[kind] : 0; }
// у полужирного файла начертание записано как Bold, а не Regular: спрашиваем у самого семейства
static INT look_of(FontFamily* f) { return f->IsStyleAvailable(FontStyleRegular) ? FontStyleRegular : f->IsStyleAvailable(FontStyleBold) ? FontStyleBold : FontStyleItalic; }

static F wide(Graphics& g, const Str& s, int kind, F px) {
    StringFormat f(StringFormat::GenericTypographic()); f.SetFormatFlags(f.GetFormatFlags() | StringFormatFlagsMeasureTrailingSpaces);
    FontFamily plain(L"Segoe UI"); FontFamily* fam = face(kind) ? face(kind) : &plain; Font font(fam, px, look_of(fam), UnitPixel); RectF box;
    g.MeasureString(s.c_str(), (INT)s.size(), &font, PointF(0, 0), &f, &box); return box.Width;
}
// строка: x — левый край (align 0), середина (1) или правый край (2); y — середина строки по высоте
static void say(Graphics& g, const Str& s, F x, F y, int kind, F px, Color c, int align = 0, F most = 0) {
    Str out = s;
    if (most > 0 && wide(g, out, kind, px) > most) { while (out.size() > 1 && wide(g, out + L"…", kind, px) > most) out.pop_back(); out += L"…"; }
    StringFormat f(StringFormat::GenericTypographic()); f.SetFormatFlags(f.GetFormatFlags() | StringFormatFlagsNoWrap | StringFormatFlagsNoClip);
    FontFamily plain(L"Segoe UI"); FontFamily* fam = face(kind) ? face(kind) : &plain; Font font(fam, px, look_of(fam), UnitPixel);
    static F middle[4][64]; static bool known[4][64]; int slot = std::min(63, (int)(px * 2));         // где на деле середина заглавной буквы: меряем по самой букве
    if (!known[kind][slot]) { GraphicsPath p; p.AddString(L"Н", 1, fam, look_of(fam), 100, PointF(0, 0), &f); RectF b; p.GetBounds(&b); middle[kind][slot] = (b.Y + b.Height / 2) / 100; known[kind][slot] = true; }
    if (align) x -= wide(g, out, kind, px) / (align == 1 ? 2 : 1);
    SolidBrush b(c); g.DrawString(out.c_str(), (INT)out.size(), &font, PointF(x, y - middle[kind][slot] * px), &f, &b);
}

static void disc(DWORD* px, int w, int h, F cx, F cy, F r, DWORD c, F a) {      // точка роя прямо в память: GDI+ на девятистах тормозит
    int x0 = std::max(0, (int)floorf(cx - r - 1)), x1 = std::min(w - 1, (int)ceilf(cx + r + 1)), y0 = std::max(0, (int)floorf(cy - r - 1)), y1 = std::min(h - 1, (int)ceilf(cy + r + 1));
    F cr = (F)((c >> 16) & 255), cg = (F)((c >> 8) & 255), cb = (F)(c & 255);
    for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) {
        F d = sqrtf((x + .5f - cx) * (x + .5f - cx) + (y + .5f - cy) * (y + .5f - cy)), k = clamp(r + .5f - d, 0, 1) * a;
        if (k <= 0) continue;
        DWORD& v = px[y * w + x]; F j = 1 - k;
        v = (DWORD)(clamp(((v >> 24) & 255) * j + 255 * k, 0, 255)) << 24 | (DWORD)(((v >> 16) & 255) * j + cr * k) << 16 | (DWORD)(((v >> 8) & 255) * j + cg * k) << 8 | (DWORD)((v & 255) * j + cb * k);
    }
}

static void draw_plate(F d) {
    App& a = *A; const Theme& t = a.T(); F z = a.zoom; Bitmap& b = *a.plate; int w = b.GetWidth(), h = b.GetHeight();
    F e = ease(a.k), show = a.to >= 0 && a.to != 6 ? e : a.from >= 0 && a.from != 6 ? 1 - e : 0; int who = a.to >= 0 && a.to != 6 ? a.to : a.from;
    if (who == 6) who = -1;
    {
        Graphics g(&b); g.SetSmoothingMode(SmoothingModeAntiAlias); g.SetPixelOffsetMode(PixelOffsetModeHalf); g.Clear(tone(t.bg)); g.ScaleTransform(z, z); g.TranslateTransform(-PX, -PY);
        LinearGradientBrush fall(PointF(0, PY - 1), PointF(0, PY + PH + 1), tone(t.ac, .07f), tone(t.ac, .30f)); g.FillRectangle(&fall, PX - 1, PY - 1, PW + 2, PH + 2);
        if (a.state == WORK) {
            F y = PY + PH * (1 - a.p); std::vector<PointF> line; line.push_back(PointF(PX, PY + PH + 2));
            for (F q = 0; q <= PW + 6; q += 6) line.push_back(PointF(PX + q, y + sinf(q * .018f + g_clock * 1.5f) * 5 + sinf(q * .031f - g_clock * 1.1f) * 3));
            line.push_back(PointF(PX + PW + 6, PY + PH + 2)); SolidBrush s(tone(t.ac, t.level)); g.FillPolygon(&s, line.data(), (INT)line.size());
        }
        for (int i = 0; i < 9; i++) for (int j = -1; j < 8; j++) {
            F X = PX + (j + .3f + (i % 2) * .5f) * 56, Y = PY + (i + .55f) * 56, far_ = ease((hypotf(X - MX, Y - MY) - R * 1.4f) / (R * .9f)) * ease((PY + PH - 40 - Y) / 80);
            if (far_ < .04f || (i == 0 && X > PX + PW - 90)) continue;
            int n = (((j * 2 + i * 5) % 6) + 6) % 6; F hit = n == who ? show : 0;
            sign(g, FIG_SIGN[n], X, Y, 18 + 2 * hit, tone(hit > .5f ? t.ac : t.fg, far_ * (.10f + .34f * hit)), 1.8f);
        }
        GraphicsPath glow; glow.AddEllipse(MX - R * 1.75f, MY - R * 1.75f, R * 3.5f, R * 3.5f); PathGradientBrush light(&glow); Color none = tone(t.ac, 0); INT one = 1;
        light.SetCenterColor(tone(t.ac, .26f + .05f * sinf(g_clock * 1.6f))); light.SetSurroundColors(&none, &one); g.FillPath(&light, &glow);
        for (F born : a.waves) {
            F q = (g_clock - born) / 1.1f; if (q >= 1) continue;
            F r = R * (1 + .75f * (1 - powf(1 - q, 3))); Pen pen(tone(t.ac, (1 - q) * .5f), 2 * (1 - q) + .4f); g.DrawEllipse(&pen, MX - r, MY - r, r * 2, r * 2);
        }
        a.waves.erase(std::remove_if(a.waves.begin(), a.waves.end(), [](F v) { return g_clock - v > 1.1f; }), a.waves.end());
    }
    BitmapData data; Rect all(0, 0, w, h);
    if (b.LockBits(&all, ImageLockModeRead | ImageLockModeWrite, PixelFormat32bppPARGB, &data) == Ok) {
        DWORD colours[3] = {t.ac, t.dk, 0xB04A6E}; F S = R * (a.state == READY && a.to == 6 ? .92f : 1);
        for (int i = 0; i < MANY; i++) {
            Dot& o = D[i]; F dl = (atan2f(o.y, o.x) / 6.283f + .5f) * .35f + o.h * .12f, l = ease(a.k * 1.47f - dl); Pos s = at(a.from, i), f = at(a.to, i);
            F bow = sinf(PI * l), an = bow * (.55f + .35f * o.h), r = 1 + bow * (.16f + .22f * o.h), X = s.x + (f.x - s.x) * l, Y = s.y + (f.y - s.y) * l, Z = s.z + (f.z - s.z) * l, ca = cosf(an), sa = sinf(an);
            F x = (X * ca - Y * sa) * r, y = (X * sa + Y * ca) * r, tx = MX + x * S, ty = MY + y * S, dx = tx - a.mx, dy = ty - a.my, m = dx * dx + dy * dy, ph = m < 4200 ? (1 - m / 4200) * 26 : 0, ml = sqrtf(m) + .01f;
            o.px += (dx / ml * ph - o.px) * std::min(1.f, d * 9); o.py += (dy / ml * ph - o.py) * std::min(1.f, d * 9);
            F dp = (Z + 1) / 2, fig = (a.from < 0 ? 0 : 1 - l) + (a.to < 0 ? 0 : l);
            disc((DWORD*)data.Scan0, data.Stride / 4, h, (tx + o.px - PX) * z, (ty + o.py - PY) * z, ((.7f + 1.15f * dp) * (1 - fig) + 1.42f * fig) * z, colours[l > .5f ? f.c : s.c], (.22f + .78f * dp) * (1 - fig) + .95f * fig);
        }
        b.UnlockBits(&data);
    }
    Graphics g(&b); g.SetTextRenderingHint(TextRenderingHintAntiAlias); g.SetPixelOffsetMode(PixelOffsetModeHalf); g.ScaleTransform(z, z); g.TranslateTransform(-PX, -PY);
    if (who >= 0 && show > 0) {
        const wchar_t* under = 0; if (a.state == CHOOSE) for (auto& s : SMART) if (s.figure == who) under = s.say;
        F q = ease(show * 1.6f - .6f), y = 10 * (1 - show);
        say(g, FIG_NAME[who], MX, PY + PH - (under ? 72 : 58) + y, HEAD, 18, tone(t.fg, q), 1);
        if (under) say(g, under, MX, PY + PH - 47 + y, MEDIUM, 13.5f, tone(t.fg, q * .8f), 1);
    }
    a.lmcap += ((a.state == CHOOSE && a.tour == SMARTS ? 1.f : 0.f) - a.lmcap) * std::min(1.f, d * 6);
    if (a.lmcap > .02f && a.to < 0) {
        F q = a.lmcap * ease(a.k * 1.6f - .6f);
        say(g, L"LOVI AI", MX, PY + PH - 72, HEAD, 18, tone(t.fg, q), 1); say(g, L"Модель программа подберёт под твой ПК", MX, PY + PH - 47, MEDIUM, 13.5f, tone(t.fg, q * .8f), 1);
    }
}

static F enter(F late) { return A->still ? 1.f : clamp((g_clock - A->born - late) / .45f, 0, 1); }
static bool hot(int id) { return A->hot == id; }

static void zone(int id, RectF r) { A->zones.push_back({id, r}); }

struct Part {                       // строка появляется снизу, как в предпросмотре
    Graphics& g; GraphicsState kept; F a;
    Part(Graphics& g_, F late) : g(g_) { F q = enter(late); q = 1 - powf(1 - q, 3); a = q; kept = g.Save(); g.TranslateTransform(0, 10 * (1 - q)); }
    ~Part() { g.Restore(kept); }
};

static std::vector<Str> folded(Graphics& g, const Str& path, F most) {      // адрес целиком: переносится только после косой черты
    std::vector<Str> out(1); Str word;
    for (size_t i = 0; i <= path.size(); i++) {
        if (i < path.size()) word += path[i];
        if (i == path.size() || path[i] == L'\\') {
            if (!out.back().empty() && wide(g, out.back() + word, MEDIUM, 12.5f) > most) out.push_back(L"");
            out.back() += word; word.clear();
        }
    }
    return out;
}

static F folder_row(Graphics& g, F x, F y, F late, const wchar_t* title, const wchar_t* verb, int id) {
    const Theme& t = A->T(); Part part(g, late); auto lines = folded(g, A->dir, 316 - 7); F h = 9 + 36 + lines.size() * 18 + 14;
    fill(g, RectF(x, y, 340, h), 17, tone(t.soft, part.a)); sign(g, S_dir, x + 24, y + 27, 16, tone(t.mu, part.a));
    say(g, title, x + 45, y + 27, SEMI, 14, tone(t.fg, part.a));
    F w = wide(g, verb, BOLD, 13) + 26; RectF b(x + 340 - 9 - w, y + 9, w, 36); if (hot(id)) fill(g, b, 12, tone(t.line, part.a)); say(g, verb, b.X + w / 2, b.Y + 18, BOLD, 13, tone(t.fg, part.a), 1); zone(id, b);
    for (size_t i = 0; i < lines.size(); i++) say(g, lines[i], x + 16, y + 45 + 18 * i + 9, MEDIUM, 12.5f, tone(t.mu, part.a));
    return h;
}

static void tick(Graphics& g, F cx, F cy, bool on, bool lit, F a) {
    const Theme& t = A->T(); RectF r(cx - 11, cy - 11, 22, 22);
    if (on) { fill(g, r, 7, tone(t.ac, a)); sign(g, S_ok, cx, cy, 13, Color((BYTE)(a * 255), 255, 255, 255), 3.2f); } else ring(g, r, 7, tone(lit ? t.mu : t.line, a), 2);
}

static void big(Graphics& g, F x, F y, F late, const float* icon, const Str& words, int id) {
    const Theme& t = A->T(); Part part(g, late); RectF r(x, y, 340, 54); bool on = hot(id);
    fill(g, r, 27, tone(on ? t.ac : t.fg, part.a)); F w = wide(g, words, BOLD, 15); Color ink = on ? Color((BYTE)(part.a * 255), 255, 255, 255) : tone(t.bg, part.a);
    sign(g, icon, x + 170 - (w + 25) / 2 + 8, y + 27, 16, ink); say(g, words, x + 170 - (w + 25) / 2 + 25, y + 27, BOLD, 15, ink); zone(id, r);
}

struct Row { int deed; const float* sign; Str name, note; };
static std::vector<Row> rows() {
    App& a = *A; std::vector<Row> out; int way = newer(a.version, a.have);
    if (way > 0) out.push_back({UPDATE, S_get, L"Обновить до " + a.version, L"Настройки и модели останутся"});
    else if (!way) { out.push_back({REPAIR, S_again, L"Починить", L"Верну файлы программы, настройки не трону"});
                     out.push_back({AGAIN, S_get, L"Переустановить", L"Заново: ярлык и умные функции"}); }
    else { out.push_back({KEEP, S_ok, L"Оставить как есть", L"Твоя версия новее этого файла"});
           out.push_back({OLDER, S_get, L"Поставить старую " + a.version, L"Понижение версии"}); }
    if (!a.remover.empty()) out.push_back({DROP, S_x, L"Удалить", L"Убрать LOVI с этого компьютера"});
    return out;
}
static void head(Graphics& g, F x, const wchar_t* title, F px) {       // заголовок с кнопкой «назад»
    const Theme& t = A->T(); Part p(g, 0); RectF b(x - 9, 60, 34, 34); if (hot(ID_BACK)) fill(g, b, 17, tone(t.soft, p.a)); sign(g, S_back, x + 8, 77, 16, tone(t.fg, p.a)); zone(ID_BACK, b); say(g, title, x + 33, 77, HEAD, px, tone(t.fg, p.a));
}

static void manage(Graphics& g, F x) {
    App& a = *A; const Theme& t = a.T(); auto list = rows(); if (a.choice >= (int)list.size()) a.choice = 0; int way = newer(a.version, a.have);
    { Part p(g, 0); say(g, L"LOVI уже стоит", x, 108, HEAD, 28, tone(t.fg, p.a));
      say(g, way ? L"Стоит " + a.have + L", в этом файле " + a.version : L"Версия " + a.have + L", та же, что в этом файле", x, 140, MEDIUM, 14, tone(t.mu, p.a)); }
    for (size_t i = 0; i < list.size(); i++) {
        Part p(g, .05f * (i + 1)); F y = 168 + 71 * i; bool on = a.choice == (int)i; RectF r(x, y, 340, 62);
        fill(g, r, 17, tone(on || hot(ID_ROW + (int)i) ? mix(t.soft, t.line, on ? 1.f : .5f) : t.soft, p.a));
        sign(g, list[i].sign, x + 24, y + 31, 16, tone(on ? t.ac : t.mu, p.a)); say(g, list[i].name, x + 45, y + 22, SEMI, 14, tone(t.fg, p.a), 0, 250);
        say(g, list[i].note, x + 45, y + 42, MEDIUM, 12.5f, tone(t.mu, p.a), 0, 258);
        ring(g, RectF(x + 305, y + 21, 20, 20), 10, tone(on ? t.ac : t.line, p.a), 2); if (on) fill(g, RectF(x + 310, y + 26, 10, 10), 5, tone(t.ac, p.a));
        zone(ID_ROW + (int)i, r);
    }
    const Row& now = list[a.choice];
    if (now.deed == OLDER) { say(g, L"Осторожно: старая версия может не понять", x + 2, 392, SEMI, 13, tone(t.ac)); say(g, L"настройки, которые сделала новая.", x + 2, 410, SEMI, 13, tone(t.ac)); }
    if (a.live && now.deed != KEEP && now.deed != DROP) say(g, L"Открытую LOVI закрою сам. Сохрани работу.", x + 2, 428, MEDIUM, 12.5f, tone(t.mu));
    Str words = now.deed == UPDATE ? Str(L"Обновить") : now.deed == REPAIR ? Str(L"Починить") : now.deed == AGAIN ? Str(L"Дальше") : now.deed == KEEP ? Str(L"Закрыть") : now.deed == OLDER ? L"Поставить " + a.version : Str(L"Дальше");
    big(g, x, 440, .2f, now.sign, words, ID_DO);
}

static void removal(Graphics& g, F x) {
    App& a = *A; const Theme& t = a.T(); head(g, x, L"Удалить LOVI?", 22);
    { Part p(g, .05f); say(g, L"Уберу программу, ярлыки и пункты в меню", x, 130, MEDIUM, 14, tone(t.mu, p.a)); say(g, L"Проводника. Скачанные тобой файлы не трону.", x, 150, MEDIUM, 14, tone(t.mu, p.a)); }
    { Part p(g, .1f); RectF r(x, 178, 340, 74); fill(g, r, 17, tone(hot(ID_WIPE) ? mix(t.soft, t.line, .5f) : t.soft, p.a));
      say(g, L"Удалить и настройки с моделями", x + 16, r.Y + 21, SEMI, 14, tone(t.fg, p.a)); say(g, L"История, входы и нейросети.", x + 16, r.Y + 41, MEDIUM, 12.5f, tone(t.mu, p.a)); say(g, L"Вернуть будет нельзя", x + 16, r.Y + 57, MEDIUM, 12.5f, tone(t.mu, p.a));
      tick(g, x + 313, r.Y + 37, a.wipe, hot(ID_WIPE), p.a); zone(ID_WIPE, r); }
    say(g, a.wipe ? L"Настройки и модели тоже удалятся." : L"Настройки и модели останутся на компьютере.", x + 2, 274, SEMI, 13, tone(a.wipe ? t.ac : t.fg));
    if (a.live) say(g, L"Открытую LOVI закрою сам. Сохрани работу.", x + 2, 300, MEDIUM, 12.5f, tone(t.mu));
    big(g, x, 440, .15f, S_x, L"Удалить", ID_DO);
}

static void ui(Graphics& g) {
    App& a = *A; const Theme& t = a.T(); const F x = 44; a.zones.clear();
    say(g, L"LOVI", x, 37, HEAD, 17, tone(t.fg)); say(g, L"Studio", x + wide(g, L"LOVI ", HEAD, 17), 37, HEAD, 17, tone(t.ac));
    if (a.state == HELLO) {
        const bool again = a.stands();
        if (again) { Part p(g, 0); RectF b(x - 9, 56, 34, 34); if (hot(ID_BACK)) fill(g, b, 17, tone(t.soft, p.a)); sign(g, S_back, x + 8, 73, 16, tone(t.fg, p.a)); zone(ID_BACK, b); }
        F y = 92; { Part p(g, 0); say(g, again ? L"Переустановка LOVI" : L"Установка LOVI Studio", x, y + 16, HEAD, 28, tone(t.fg, p.a), 0, 366); say(g, L"Версия " + a.version, x, y + 48, MEDIUM, 14, tone(t.mu, p.a)); }
        y += 76; y += folder_row(g, x, y, .05f, again ? L"Где стоит" : L"Куда установить", again ? L"Показать" : L"Изменить", again ? ID_SHOW : ID_DIR) + 9;
        { Part p(g, .1f); fill(g, RectF(x, y, 340, 52), 17, tone(hot(ID_DESK) ? mix(t.soft, t.line, .5f) : t.soft, p.a)); sign(g, S_pc, x + 24, y + 26, 16, tone(t.mu, p.a)); say(g, L"Ярлык на рабочем столе", x + 45, y + 26, SEMI, 14, tone(t.fg, p.a));
            RectF s(x + 340 - 9 - 7 - 40, y + 14, 40, 24); fill(g, s, 12, tone(mix(t.line, t.ac, a.knob), p.a)); fill(g, RectF(s.X + 3 + 16 * a.knob, s.Y + 3, 18, 18), 9, Color((BYTE)(p.a * 255), 255, 255, 255)); zone(ID_DESK, RectF(x, y, 340, 52)); }
        y += 61;
        { Part p(g, .14f); fill(g, RectF(x, y, 340, 70), 17, tone(t.soft, p.a)); sign(g, S_ai, x + 24, y + 35, 16, tone(t.mu, p.a)); say(g, L"Умные функции", x + 45, y + 18, SEMI, 14, tone(t.fg, p.a)); bool any = a.count() || a.llm;
            say(g, any ? L"Фон с фото, голос из песни," : L"Не сейчас. Добавлю,", x + 45, y + 36, MEDIUM, 12.5f, tone(t.mu, p.a)); say(g, any ? L"ноты. Работают без интернета" : L"когда понадобятся", x + 45, y + 52, MEDIUM, 12.5f, tone(t.mu, p.a));
            F w = wide(g, L"Выбрать", BOLD, 13) + 26; RectF b(x + 340 - 9 - w, y + 14, w, 42); if (hot(ID_SMART)) fill(g, b, 12, tone(t.line, p.a)); say(g, L"Выбрать", b.X + w / 2, b.Y + 21, BOLD, 13, tone(t.fg, p.a), 1); zone(ID_SMART, b); }
        y += 70; double free = space(a.dir), need = a.need + a.megabytes(); bool tight = free >= 0 && free < need;
        { Part p(g, .17f); say(g, L"Нужно " + size_of(need) + (free >= 0 ? L", свободно " + size_of(free) : L""), x + 2, y + 18, MEDIUM, 13, tone(tight ? t.ac : t.mu, p.a)); }
        big(g, x, 440, .2f, S_get, again ? L"Переустановить" : L"Установить", ID_GO);
        if (a.picking) {
            F top = 92 + 76 + 48, h = 14 + 46 * (a.places.size() + 1); RectF r(x, top, 340, h); for (int i = 6; i > 0; i--) { RectF s = r; s.Inflate((F)i * 3, (F)i * 3); s.Y += 8; fill(g, s, 20 + i * 3.f, Color(9, 0, 0, 0)); }
            fill(g, r, 20, tone(t.card)); ring(g, r, 20, tone(t.line), 1);
            for (size_t i = 0; i <= a.places.size(); i++) {
                RectF row(x + 7, top + 7 + 46 * i, 326, 46); int id = ID_PLACE + (int)i; if (hot(id)) fill(g, row, 14, tone(t.soft)); bool last = i == a.places.size(), on = !last && a.places[i].path == a.dir;
                sign(g, last ? S_plus : on ? S_ok : S_dir, row.X + 21, row.Y + 23, 16, tone(on ? t.ac : t.fg)); say(g, last ? L"Выбрать папку…" : a.places[i].name, row.X + 41, row.Y + 23, SEMI, 14, tone(on ? t.ac : t.fg));
                if (!last) say(g, size_of(a.places[i].free), row.X + 313, row.Y + 23, MEDIUM, 14, tone(t.mu), 2);
            }
            a.zones.clear(); for (size_t i = 0; i <= a.places.size(); i++) zone(ID_PLACE + (int)i, RectF(x + 7, top + 7 + 46 * i, 326, 46));
        }
    } else if (a.state == CHOOSE) {
        F y = 60; { Part p(g, 0); RectF b(x - 9, y, 34, 34); if (hot(ID_BACK)) fill(g, b, 17, tone(t.soft, p.a)); sign(g, S_back, x + 8, y + 17, 16, tone(t.fg, p.a)); zone(ID_BACK, b); say(g, L"Умные функции", x + 33, y + 17, HEAD, 22, tone(t.fg, p.a));
            Str all = a.count() == SMARTS ? L"Снять все" : L"Выбрать все"; F w = wide(g, all, SEMI, 13); RectF q(x + 340 - w - 20, y, w + 20, 34); say(g, all, q.X + 10, y + 17, SEMI, 13, tone(hot(ID_ALL) ? t.fg : t.mu, p.a)); zone(ID_ALL, q);
            say(g, L"Работают на твоём ПК, без интернета", x + 33, y + 45, MEDIUM, 13, tone(t.mu, p.a)); }
        y += 63; fill(g, RectF(x, y, 340, 10 + 32 * SMARTS), 17, tone(t.soft));
        for (int i = 0; i < SMARTS; i++) {
            RectF r(x + 5, y + 5 + 32 * i, 330, 32); bool lit = a.tour == i; if (lit) fill(g, r, 12, tone(t.line)); F c = r.Y + 16; sign(g, SMART[i].sign, r.X + 19, c, 16, tone(t.mu)); say(g, SMART[i].name, r.X + 39, c, SEMI, 14, tone(t.fg));
            say(g, size_of(SMART[i].mb), r.X + 46 + wide(g, SMART[i].name, SEMI, 14), c, MEDIUM, 12.5f, tone(t.mu)); tick(g, r.X + 310, c, SMART[i].on, lit, 1); zone(ID_ONE + i, r);
        }
        y += 10 + 32 * SMARTS + 8; { RectF r(x, y, 340, 54); bool lit = a.tour == SMARTS; fill(g, r, 17, tone(lit ? t.line : t.soft)); sign(g, S_ai, x + 24, y + 27, 16, tone(t.mu)); say(g, L"LOVI AI", x + 45, y + 19, SEMI, 14, tone(t.fg));
            say(g, size_of(helper()), x + 53 + wide(g, L"LOVI AI", SEMI, 14), y + 19, MEDIUM, 12.5f, tone(t.mu)); say(g, L"Личный помощник: ответит и напишет", x + 45, y + 37, MEDIUM, 12.5f, tone(t.mu)); tick(g, x + 315, y + 27, a.llm, lit, 1); zone(ID_LLM, r); }
        int mb = a.megabytes(); big(g, x, 440, 0, S_ok, mb ? L"Готово, " + size_of(mb) : Str(L"Готово, добавлю потом"), ID_BACK);
    } else if (a.state == MANAGE) {
        manage(g, x);
    } else if (a.state == REMOVE) {
        removal(g, x);
    } else if (a.state == GONE) {
        { Part p(g, 0); say(g, L"LOVI удалена", x, 120, HEAD, 28, tone(t.fg, p.a)); say(g, a.wipe ? L"Настройки и модели тоже удалены." : L"Настройки и модели остались на компьютере.", x, 154, MEDIUM, 14, tone(t.mu, p.a)); }
        if (!a.wipe) { say(g, L"Поставишь LOVI снова, и всё будет на месте.", x, 176, MEDIUM, 14, tone(t.mu)); }
        if (!a.kept.empty()) { say(g, L"Модели на другом диске не трогал:", x, 200, SEMI, 13, tone(t.fg)); auto lines = folded(g, a.kept, 336); for (size_t i = 0; i < lines.size() && i < 6; i++) say(g, lines[i], x, 224 + 18 * i, MEDIUM, 12.5f, tone(t.mu)); }
        big(g, x, 440, .1f, S_ok, L"Закрыть", ID_CANCEL);
    } else if (a.state == WORK && a.deed == DROP) {
        { Part p(g, 0); say(g, L"Удаляю LOVI", x, 120, HEAD, 28, tone(t.fg, p.a)); say(g, a.stage == 0 ? L"Закрываю программу" : a.stage == 1 ? L"Убираю файлы программы" : L"Удаляю настройки и модели", x, 154, MEDIUM, 14, tone(t.mu, p.a)); }
        fill(g, RectF(x, 440, 340, 6), 3, tone(t.soft)); F run = fmodf(g_clock * .75f, 1.f), wave = run * run * (3 - 2 * run), from = std::max(0.f, wave * 1.35f - .35f), till = std::min(1.f, wave * 1.35f);
        if (a.still) { from = 0; till = 1; } if (till > from) fill(g, RectF(x + 340 * from, 440, std::max(6.f, 340 * (till - from)), 6), 3, tone(t.ac));
    } else if (a.state == WORK) {
        F y = 104; { Part p(g, 0); wchar_t b[20]; swprintf(b, 20, L"%d%%", (int)roundf(a.p * 100)); say(g, b, x, y + 16, HEAD, 28, tone(t.fg, p.a)); Str line = a.stopping ? L"Останавливаю и убираю за собой" : a.closing ? Str(L"Закрываю открытую LOVI") : Str(STEPS[std::max(0, a.step)]);
            say(g, line, x, y + 48, MEDIUM, 14, tone(t.mu, p.a)); }
        y += 78; for (int i = 0; i < 4; i++) {
            Part p(g, .05f * i); F c = y + 22 + 44 * i; bool done = i < a.step, now = i == a.step; if (i) fill(g, RectF(x + 10, c - 33, 2, 22), 1, tone(i <= a.step ? t.ac : t.line, p.a)); RectF r(x, c - 11, 22, 22);
            if (done) { fill(g, r, 11, tone(t.ac, p.a)); sign(g, S_ok, x + 11, c, 12, Color((BYTE)(p.a * 255), 255, 255, 255), 3.2f); }
            else { ring(g, r, 11, tone(now ? t.ac : t.line, p.a), 2); if (now) { F q = 4 * (.775f + .225f * sinf(g_clock * PI)); fill(g, RectF(x + 11 - q, c - q, q * 2, q * 2), q, tone(t.ac, p.a)); } }
            say(g, STEPS[i], x + 36, c, SEMI, 14, tone(done || now ? t.fg : t.mu, p.a));
        }
        RectF bar(x, 440, 340, 6); fill(g, bar, 3, tone(t.soft)); if (a.p > 0) fill(g, RectF(x, 440, std::max(6.f, 340 * a.p), 6), 3, tone(t.ac)); say(g, a.update ? L"Откроется сама, когда закончу" : a.deed >= UPDATE ? L"Настройки и файлы не трогаю" : L"Можно не ждать у экрана", x, 467, MEDIUM, 13, tone(t.mu));
        if (can_stop()) { F w = wide(g, L"Отменить", SEMI, 13); say(g, L"Отменить", x + 340, 467, SEMI, 13, tone(hot(ID_CANCEL) ? t.fg : t.mu), 2); zone(ID_CANCEL, RectF(x + 340 - w - 8, 453, w + 16, 28)); }
    } else if (a.state == READY) {
        F y = 104; { Part p(g, 0); say(g, a.update || a.deed == UPDATE ? L"LOVI Studio обновлена" : a.deed == REPAIR ? L"LOVI Studio починена" : L"LOVI Studio готова", x, y + 16, HEAD, 28, tone(t.fg, p.a)); say(g, L"Версия " + a.version + L" установлена", x, y + 48, MEDIUM, 14, tone(t.mu, p.a)); }
        if (a.update) {                    // нажимать нечего: программа откроется сама, а окно уйдёт, когда она появится
            y += 78; for (int i = 0; i < 4; i++) {
                F c = y + 22 + 44 * i; if (i) fill(g, RectF(x + 10, c - 33, 2, 22), 1, tone(t.ac)); RectF q(x, c - 11, 22, 22); fill(g, q, 11, tone(t.ac)); sign(g, S_ok, x + 11, c, 12, Color(255, 255, 255, 255), 3.2f); say(g, STEPS[i], x + 36, c, SEMI, 14, tone(t.fg));
            }
            if (a.late) { big(g, x, 440, 0, S_play, L"Открыть", ID_OPEN); }
            else {
                fill(g, RectF(x, 440, 340, 6), 3, tone(t.soft)); F run = fmodf(g_clock * .75f, 1.f), wave = run * run * (3 - 2 * run), from = std::max(0.f, wave * 1.35f - .35f), till = std::min(1.f, wave * 1.35f);
                if (a.still) { from = 0; till = 1; } if (till > from) fill(g, RectF(x + 340 * from, 440, std::max(6.f, 340 * (till - from)), 6), 3, tone(t.ac)); say(g, L"Открываю LOVI Studio", x, 467, MEDIUM, 13, tone(t.mu));
            }
        } else {
        y += 76; y += folder_row(g, x, y, .06f, L"Папка программы", L"Показать", ID_SHOW) + 9;
        if (!a.update) { Part p(g, .12f); fill(g, RectF(x, y, 340, 60), 17, tone(t.soft, p.a)); sign(g, S_pc, x + 24, y + 30, 16, tone(t.mu, p.a)); say(g, a.deed >= UPDATE ? L"Настройки и файлы на месте" : a.desk ? L"Ярлык на рабочем столе" : L"Ищи LOVI в меню «Пуск»", x + 45, y + 30, SEMI, 14, tone(t.fg, p.a)); sign(g, S_ok, x + 316, y + 30, 16, tone(t.ac, p.a)); }
        y += 69; if (!a.update && a.deed < UPDATE && (a.count() || a.llm)) { Part p(g, .16f); fill(g, RectF(x, y, 340, 60), 17, tone(t.soft, p.a)); sign(g, S_ai, x + 24, y + 30, 16, tone(t.mu, p.a)); say(g, a.count() ? L"Умные функции" : L"LOVI AI", x + 45, y + 21, SEMI, 14, tone(t.fg, p.a)); say(g, L"Скачаются в программе, ждать не нужно", x + 45, y + 40, MEDIUM, 12.5f, tone(t.mu, p.a)); }
        big(g, x, 440, .2f, S_play, L"Открыть", ID_OPEN);
        }
    } else {
        F y = 104; if (a.deed == DROP) { Part p(g, 0); say(g, L"Не удалилось", x, y + 16, HEAD, 28, tone(t.fg, p.a)); say(g, L"Закрой LOVI, если она открыта,", x, y + 50, MEDIUM, 14, tone(t.mu, p.a)); say(g, L"и попробуй ещё раз.", x, y + 70, MEDIUM, 14, tone(t.mu, p.a)); }
        else { Part p(g, 0); say(g, L"Не установилось", x, y + 16, HEAD, 28, tone(t.fg, p.a)); say(g, L"Прошлая версия и твои файлы на месте.", x, y + 50, MEDIUM, 14, tone(t.mu, p.a)); say(g, L"Закрой LOVI, если она открыта, проверь место", x, y + 70, MEDIUM, 14, tone(t.mu, p.a)); say(g, L"на диске и попробуй ещё раз.", x, y + 90, MEDIUM, 14, tone(t.mu, p.a)); }
        big(g, x, 440, .1f, S_again, L"Попробовать ещё раз", ID_AGAIN);
    }
    int n = 0; for (int id : {ID_MIN, ID_CLOSE}) { RectF r(W - 28 - 64 + 34 * n, 28, 30, 30); if (hot(id)) fill(g, r, 15, Color(40, 0, 0, 0)); sign(g, n ? S_x : S_min, r.X + 15, r.Y + 15, 14, tone(t.fg)); zone(id, r); n++; }
    if (a.focus) for (auto& q : a.zones) if (q.id == a.focus) { RectF r = q.r; r.Inflate(3, 3); ring(g, r, std::min(r.Height / 2, 20.f), tone(t.ac), 2); }
}

static void frame(F d) {
    App& a = *A; const Theme& t = a.T(); a.knob += ((a.desk ? 1.f : 0.f) - a.knob) * std::min(1.f, d * 14);
    draw_plate(d);
    {
        Graphics g(a.canvas); g.SetSmoothingMode(SmoothingModeAntiAlias); g.SetPixelOffsetMode(PixelOffsetModeHalf); g.SetTextRenderingHint(TextRenderingHintAntiAlias); g.Clear(Color(0, 0, 0, 0)); g.ScaleTransform(a.zoom, a.zoom);
        fill(g, RectF(0, 0, W, H), 26, tone(t.bg));
        { GraphicsPath path; round_path(path, RectF(PX, PY, PW, PH), 20); TextureBrush skin(a.plate); skin.ScaleTransform(1 / a.zoom, 1 / a.zoom); skin.TranslateTransform(PX * a.zoom, PY * a.zoom); g.FillPath(&skin, &path); }
        ui(g); ring(g, RectF(0, 0, W, H), 26, a.light ? Color(24, 0, 0, 0) : Color(26, 255, 255, 255), 1);
    }
    GdiFlush(); RECT r; GetWindowRect(a.wnd, &r); POINT where = {r.left, r.top}, zero = {0, 0}; SIZE size = {a.w, a.h}; BLENDFUNCTION how = {AC_SRC_OVER, 0, (BYTE)(255 * a.fade), AC_SRC_ALPHA};
    UpdateLayeredWindow(a.wnd, 0, &where, &size, a.dc, &zero, 0, &how, ULW_ALPHA);
}

static void surface(F zoom) {
    App& a = *A; a.zoom = zoom; a.w = (int)ceilf(W * zoom); a.h = (int)ceilf(H * zoom); delete a.canvas; delete a.plate; if (a.dib) DeleteObject(a.dib); if (!a.dc) a.dc = CreateCompatibleDC(0);
    BITMAPINFO info = {}; info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER); info.bmiHeader.biWidth = a.w; info.bmiHeader.biHeight = -a.h; info.bmiHeader.biPlanes = 1; info.bmiHeader.biBitCount = 32;
    a.dib = CreateDIBSection(a.dc, &info, DIB_RGB_COLORS, (void**)&a.bits, 0, 0); SelectObject(a.dc, a.dib); a.canvas = new Bitmap(a.w, a.h, a.w * 4, PixelFormat32bppPARGB, (BYTE*)a.bits);
    a.plate = new Bitmap((INT)ceilf(PW * zoom), (INT)ceilf(PH * zoom), PixelFormat32bppPARGB);
}

// --- дела ---------------------------------------------------------------------------------
static bool system_light() {
    DWORD v = 1, n = sizeof v; RegGetValueW(HKEY_CURRENT_USER, L"Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize", L"AppsUseLightTheme", RRF_RT_REG_DWORD, 0, &v, &n); return v != 0;
}

static void find_places() {
    App& a = *A; a.places.clear(); wchar_t local[MAX_PATH] = L""; SHGetFolderPathW(0, CSIDL_LOCAL_APPDATA, 0, 0, local); Str usual = Str(local) + L"\\Programs\\LOVI"; a.places.push_back({usual, L"Обычное место", space(usual)});
    if (a.dir != usual) a.places.push_back({a.dir, L"Где сейчас", space(a.dir)});
    DWORD have = GetLogicalDrives();
    for (int i = 0; i < 26 && a.places.size() < 4; i++) {
        wchar_t root[] = {(wchar_t)(L'A' + i), L':', L'\\', 0}; if (!(have >> i & 1) || GetDriveTypeW(root) != DRIVE_FIXED || towupper(usual[0]) == root[0]) continue;
        Str path = Str(root) + L"Программы\\LOVI"; if (path == a.dir) continue; double free = space(root); if (free > a.need) a.places.push_back({path, Str(L"Диск ") + root[0], free});
    }
}

static void browse() {
    IFileOpenDialog* d = 0; if (FAILED(CoCreateInstance(CLSID_FileOpenDialog, 0, CLSCTX_INPROC_SERVER, IID_IFileOpenDialog, (void**)&d))) return;
    DWORD o = 0; d->GetOptions(&o); d->SetOptions(o | FOS_PICKFOLDERS | FOS_FORCEFILESYSTEM); d->SetTitle(L"Куда установить LOVI Studio");
    if (SUCCEEDED(d->Show(A->wnd))) { IShellItem* i = 0; if (SUCCEEDED(d->GetResult(&i))) { PWSTR p = 0; if (SUCCEEDED(i->GetDisplayName(SIGDN_FILESYSPATH, &p)) && p) {
        Str s = p; CoTaskMemFree(p); while (!s.empty() && s.back() == L'\\') s.pop_back(); size_t n = s.find_last_of(L'\\'); Str tail = n == Str::npos ? L"" : s.substr(n + 1); for (auto& c : tail) c = towupper(c);
        A->dir = tail == L"LOVI" ? s : s + L"\\LOVI"; } i->Release(); } }
    d->Release();
}

static DWORD WINAPI clean(void* dir) {      // убираем недоставленное: папку завели мы сами, чужого в ней нет
    const Str& d = *(Str*)dir; std::vector<wchar_t> from(d.begin(), d.end()); from.push_back(0); from.push_back(0);
    SHFILEOPSTRUCTW op = {}; op.wFunc = FO_DELETE; op.pFrom = from.data(); op.fFlags = FOF_NO_UI;
    for (int n = 0; n < 8; n++) { SHFileOperationW(&op); if (GetFileAttributesW(d.c_str()) == INVALID_FILE_ATTRIBUTES) break; Sleep(250); } delete (Str*)dir; return 0;
}

static bool start() {
    App& a = *A; a.thread = false; a.fresh = GetFileAttributesW(a.dir.c_str()) == INVALID_FILE_ATTRIBUTES; a.cleaning = false; if (a.job) CloseHandle(a.job); a.job = CreateJobObjectW(0, 0);
    wchar_t tail[200]; swprintf(tail, 200, L" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NORUN=1 /TASKS=\"%ls\" /LOVIWND=%lu", a.desk ? L"desktopicon" : L"", (unsigned long)(ULONG_PTR)a.wnd);
    // обновление: ярлыки остаются как были, а открытую программу закрываем
    if (a.update || (a.deed >= UPDATE && a.deed < KEEP)) swprintf(tail, 200, L" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /NORUN=1 /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS /LOVIWND=%lu", (unsigned long)(ULONG_PTR)a.wnd);
    Str line = L"\"" + a.setup + L"\" /DIR=\"" + a.dir + L"\"" + tail; STARTUPINFOW si = {sizeof si}; PROCESS_INFORMATION pi = {}; std::vector<wchar_t> b(line.begin(), line.end()); b.push_back(0);
    if (!CreateProcessW(a.setup.c_str(), b.data(), 0, 0, FALSE, CREATE_SUSPENDED, 0, 0, &si, &pi)) return false;
    if (!a.job || !AssignProcessToJobObject(a.job, pi.hProcess)) a.fresh = false;       // без общей узды отмена оставила бы хвосты
    ResumeThread(pi.hThread); CloseHandle(pi.hThread); a.child = pi.hProcess; AllowSetForegroundWindow(pi.dwProcessId); return true;
}

// Отменить можно только новую установку. При обновлении прошлая версия уже убрана: прервать значит остаться без программы
static bool can_stop() { App& a = *A; return a.fresh && !a.stopping && a.goal < .93f; }
static void stop_it() { App& a = *A; if (!can_stop()) { ShowWindow(a.wnd, SW_MINIMIZE); return; } a.stopping = true; TerminateJobObject(a.job, 9); }

static bool chore(LPTHREAD_START_ROUTINE what) {
    App& a = *A; a.thread = true; a.cleaning = false; a.fresh = false; a.child = CreateThread(0, 0, what, 0, 0, 0); return a.child != 0;
}
// Начать выбранное. Пока LOVI уже стоит, сначала закрываем открытую копию, потом запускаем установку
static void begin() {
    App& a = *A; a.p = a.goal = 0; a.step = -1; a.stopping = false; a.closing = false; a.began = g_clock;
    bool ok;
    if (a.deed == DROP) ok = chore(drop_chore);
    else if (a.stands()) { for (auto& q : running(a.dir)) if (!_wcsicmp(q.name.c_str(), L"LOVI-Background.exe")) a.relight = true; a.closing = true; ok = chore(close_chore); }
    else ok = start();
    if (!ok) { a.go(SORRY); return; }
    a.go(WORK); a.idx = (a.idx + 1) % 6; a.shape(a.idx);
}

static void wish() {                // что докачать при первом запуске: читает lovi/firstwish.py
    App& a = *A; if (a.update || a.deed >= UPDATE || (!a.count() && !a.llm)) return;
    CreateDirectoryW(a.data.c_str(), 0); std::string s = "{\"want\":["; bool first = true;
    for (auto& q : SMART) if (q.on) { s += (first ? "\"" : ",\"") + std::string(q.key) + "\""; first = false; }
    s += a.llm ? "],\"llm\":true}" : "],\"llm\":false}";
    HANDLE f = CreateFileW((a.data + L"\\firstwish.json").c_str(), GENERIC_WRITE, 0, 0, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, 0); if (f == INVALID_HANDLE_VALUE) return; DWORD n; WriteFile(f, s.data(), (DWORD)s.size(), &n, 0); CloseHandle(f);
}

static void press(int id) {
    App& a = *A;
    if (id >= ID_PLACE) { size_t n = id - ID_PLACE; a.picking = false; if (n < a.places.size()) a.dir = a.places[n].path; else browse(); return; }
    if (id >= ID_ONE) { int n = id - ID_ONE; SMART[n].on = !SMART[n].on; if (SMART[n].on) a.waves.push_back(g_clock); return; }
    if (id >= ID_ROW && id < ID_ONE) { a.choice = id - ID_ROW; return; }
    switch (id) {
    case ID_MIN: ShowWindow(a.wnd, SW_MINIMIZE); break;
    case ID_CLOSE: if (a.state == WORK) stop_it(); else a.quit = true; break;
    case ID_DESK: a.desk = !a.desk; break;
    case ID_DIR: find_places(); a.picking = true; break;
    case ID_SMART: a.go(CHOOSE); a.over = false; a.look(0); break;
    case ID_BACK: if (a.state == CHOOSE) a.go(HELLO); else { a.deed = PUT; a.go(MANAGE); a.sphere(); } break;
    case ID_WIPE: a.wipe = !a.wipe; break;
    case ID_DO:
        if (a.state == REMOVE) { a.deed = DROP; begin(); break; }
        if (a.state == MANAGE) {
            auto list = rows(); int deed = list[a.choice < (int)list.size() ? a.choice : 0].deed;
            if (deed == KEEP) a.quit = true;
            else if (deed == DROP) { a.wipe = false; a.go(REMOVE); }
            else if (deed == AGAIN) { a.deed = AGAIN; for (auto& s : SMART) s.on = false; a.llm = false; a.desk = exists(folder_of(CSIDL_DESKTOPDIRECTORY) + L"\\LOVI.lnk"); a.knob = a.desk ? 1.f : 0.f; a.go(HELLO); }
            else { a.deed = deed; begin(); }
        }
        break;
    case ID_ALL: { bool v = a.count() != SMARTS; for (auto& s : SMART) s.on = v; break; }
    case ID_LLM: a.llm = !a.llm; if (a.llm) a.waves.push_back(g_clock); break;
    case ID_AGAIN: case ID_GO: begin(); break;
    case ID_CANCEL: if (a.state == GONE) a.quit = true; else stop_it(); break;
    case ID_SHOW: ShellExecuteW(a.wnd, L"open", a.dir.c_str(), 0, 0, SW_SHOWNORMAL); break;
    case ID_OPEN: { a.relight = false; Str exe = a.dir + L"\\LOVI.exe"; AllowSetForegroundWindow(ASFW_ANY); ShellExecuteW(a.wnd, L"open", exe.c_str(), 0, a.dir.c_str(), SW_SHOWNORMAL); a.quit = true; } }
}

static void think(F d) {
    App& a = *A; if (a.k < 1) a.k = std::min(1.f, a.k + d / (a.state == WORK ? .95f : 1.15f));
    else {
        a.hold += d;
        if (a.state == CHOOSE && !a.over && a.hold > 1.7f && !a.still) a.look((a.tour + 1) % (SMARTS + 1));
        if ((a.state == HELLO || a.state == SORRY || a.state >= MANAGE) && a.hold > (a.to < 0 ? 1.9f : 2.5f)) { if (a.to < 0) { a.idx = (a.idx + 1) % 6; a.shape(a.idx); } else a.sphere(); }
        if (a.state == WORK && a.hold > 1.25f) { if (a.to < 0) { a.idx = (a.idx + 1) % 6; a.shape(a.idx); } else a.sphere(); }
        if (a.state == READY && a.hold > (a.to == 6 ? 2.2f : 3.f)) a.sphere();
    }
    if (a.state != WORK) return;
    if (a.child && a.thread && !a.cleaning) {
        if (WaitForSingleObject(a.child, 0) != WAIT_OBJECT_0) { a.p = std::min(.05f, a.p + d * .02f); a.step = 0; return; }
        DWORD code = 1; GetExitCodeThread(a.child, &code); CloseHandle(a.child); a.child = 0; a.thread = false;
        if (a.deed == DROP) { a.go(code ? SORRY : GONE); a.sphere(); return; }
        a.closing = false;
        if (a.deed == AGAIN && !a.desk) DeleteFileW((folder_of(CSIDL_DESKTOPDIRECTORY) + L"\\LOVI.lnk").c_str());
        if (!start()) a.go(SORRY);
        return;
    }
    if (!a.goal) a.p = std::min(.05f, a.p + d * .02f);                    // установщик распаковывает сам себя: ход уже виден
    a.p += (std::max(a.p, a.goal) - a.p) * std::min(1.f, d * 5);
    int s = a.p < .06f ? 0 : a.p < .72f ? 1 : a.p < .95f ? 2 : 3; if (s != a.step) { if (a.step >= 0) a.waves.push_back(g_clock); a.step = s; }
    if (a.child && WaitForSingleObject(a.child, 0) == WAIT_OBJECT_0) {
        DWORD code = 1; GetExitCodeProcess(a.child, &code); CloseHandle(a.child); a.child = 0;
        if (a.stopping && !a.cleaning && code) { a.cleaning = true; a.thread = true; a.child = CreateThread(0, 0, clean, new Str(a.dir), 0, 0); if (!a.child) { a.go(HELLO); a.sphere(); } }
        else if (a.cleaning) { a.go(HELLO); a.sphere(); }
        else if (code == 0) { wish(); a.p = 1; a.waves.push_back(g_clock); a.go(READY); a.shape(6); FLASHWINFO f = {sizeof f, a.wnd, FLASHW_TRAY | FLASHW_TIMERNOFG, 3, 0}; if (GetForegroundWindow() != a.wnd) FlashWindowEx(&f); }
        else a.go(SORRY);
    }
}

static int under(F x, F y) { for (size_t i = A->zones.size(); i-- > 0;) if (A->zones[i].r.Contains(x, y)) return A->zones[i].id; return 0; }

static LRESULT CALLBACK proc(HWND w, UINT m, WPARAM wp, LPARAM lp) {
    if (!A || !A->wnd) return DefWindowProcW(w, m, wp, lp);
    App& a = *A; F x = GET_X_LPARAM(lp) / a.zoom, y = GET_Y_LPARAM(lp) / a.zoom;
    switch (m) {
    case WM_STEP: if (lp > 0) a.goal = .06f + .9f * clamp((F)((double)wp / (double)lp), 0, 1); return 0;
    case WM_MOUSEMOVE: {
        a.mx = x; a.my = y; a.hot = under(x, y); a.focus = 0; TRACKMOUSEEVENT t = {sizeof t, TME_LEAVE, w, 0}; TrackMouseEvent(&t); SetCursor(LoadCursor(0, a.hot ? IDC_HAND : IDC_ARROW));
        if (a.state == CHOOSE) { int n = a.hot >= ID_ONE && a.hot < ID_PLACE ? a.hot - ID_ONE : a.hot == ID_LLM ? SMARTS : -1; a.over = n >= 0; if (n >= 0 && n != a.tour) a.look(n); } return 0; }
    case WM_MOUSELEAVE: a.mx = a.my = -999; a.hot = 0; a.over = false; return 0;
    case WM_LBUTTONDOWN:
        a.down = under(x, y); if (a.picking && a.down < ID_PLACE) { a.picking = false; a.down = 0; return 0; }
        if (!a.down) { ReleaseCapture(); SendMessageW(w, WM_NCLBUTTONDOWN, HTCAPTION, 0); } return 0;
    case WM_LBUTTONUP: { int id = under(x, y); if (id && id == a.down) press(id); a.down = 0; return 0; }
    case WM_SETCURSOR: return TRUE;
    case WM_KEYDOWN:
        if (wp == VK_ESCAPE) { if (a.picking) a.picking = false; else if (a.state == CHOOSE || a.state == REMOVE || (a.state == HELLO && a.stands())) press(ID_BACK); else press(ID_CLOSE); }
        else if (wp == VK_TAB && !a.zones.empty()) { size_t n = a.zones.size(), i = 0; for (; i < n; i++) if (a.zones[i].id == a.focus) break; int way = GetKeyState(VK_SHIFT) < 0 ? -1 : 1; a.focus = a.zones[i == n ? (way > 0 ? 0 : n - 1) : (i + n + way) % n].id; }
        else if (wp == VK_SPACE && a.focus) press(a.focus);
        else if (wp == VK_RETURN) press(a.focus ? a.focus : a.state == HELLO ? ID_GO : a.state == CHOOSE ? ID_BACK : a.state == READY ? (a.update && !a.late ? 0 : ID_OPEN) : a.state == SORRY ? ID_AGAIN : a.state == MANAGE ? ID_DO : a.state == GONE ? ID_CANCEL : 0); return 0;
    case WM_SETTINGCHANGE: a.light = system_light(); return 0;
    case WM_DPICHANGED: { RECT* r = (RECT*)lp; surface(HIWORD(wp) / 96.f); SetWindowPos(w, 0, r->left, r->top, a.w, a.h, SWP_NOZORDER | SWP_NOACTIVATE); return 0; }
    case WM_CLOSE: press(ID_CLOSE); return 0;
    }
    return DefWindowProcW(w, m, wp, lp);
}

static void load_fonts() {
    App& a = *A;
    for (int id = 1; id <= 4; id++) {
        HRSRC r = FindResourceW(g_dll, MAKEINTRESOURCEW(id), RT_RCDATA); if (r) a.fonts.AddMemoryFont(LockResource(LoadResource(g_dll, r)), SizeofResource(g_dll, r));
    }
    INT n = a.fonts.GetFamilyCount(), got = 0; std::vector<FontFamily> all(n > 0 ? n : 1); a.fonts.GetFamilies(n, all.data(), &got); a.faces.assign(4, 0);
    const wchar_t* names[] = {L"Medium", L"SemiBold"};          // Bold внутри файла зовётся просто «LOVI Text»
    for (int k = 0; k < 4; k++) for (int i = 0; i < got; i++) {
        wchar_t s[LF_FACESIZE] = L""; all[i].GetFamilyName(s); Str f = s; bool ok = k == 3 ? f.find(L"Head") != Str::npos : k == 2 ? f == L"LOVI Text" || f == L"LOVI Text Bold" : f.find(names[k]) != Str::npos;
        if (ok && !a.faces[k]) a.faces[k] = all[i].Clone();
    }
}

// setup — путь к самому установщику, dir — куда ставить, data — папка настроек LOVI. 0 — всё сделано, 1 — окно не открылось
// Видно ли уже окно открытой программы: до этого установщик не уходит, иначе на экране на миг пусто
struct Seek { DWORD pid; bool found; };
static BOOL CALLBACK look_for(HWND w, LPARAM p) {
    Seek& s = *(Seek*)p; DWORD pid = 0; GetWindowThreadProcessId(w, &pid); RECT r; if (pid != s.pid || !IsWindowVisible(w) || !GetWindowRect(w, &r) || r.right - r.left < 300 || r.bottom - r.top < 200) return TRUE;
    s.found = true; return FALSE;
}
static bool open_quiet() {
    App& a = *A; Str exe = a.dir + L"\\LOVI.exe"; AllowSetForegroundWindow(ASFW_ANY);
    SHELLEXECUTEINFOW e = {}; e.cbSize = sizeof e; e.fMask = SEE_MASK_NOCLOSEPROCESS; e.hwnd = a.wnd; e.lpVerb = L"open"; e.lpFile = exe.c_str(); e.lpDirectory = a.dir.c_str(); e.nShow = SW_SHOWNORMAL;
    if (!ShellExecuteExW(&e)) return false;
    a.opened = e.hProcess; return true;
}
static bool in_sight() { Seek s = {A->opened ? GetProcessId(A->opened) : 0, false}; if (s.pid) EnumWindows(look_for, (LPARAM)&s); return s.found; }

extern "C" __declspec(dllexport) int __stdcall HalfShow(const wchar_t* setup, const wchar_t* version, const wchar_t* dir, const wchar_t* data, int need, int test,
                                                        const wchar_t* have, const wchar_t* remover) {
    // test: 1–3 проверки сборки, -1 обновление из программы, -2 оно же со снимками и без запуска
    // 4 меню уже установленной, 5 починка, 6 удаление, 7 удаление с данными, 8 файл старее установленной
    // have — версия, что уже стоит (пусто — не стоит); remover — удалятор этой установки
    const bool update = test < 0, snap = test == -2; if (update) test = 0;
    // Inno написан на Delphi: там деление на ноль и переполнение дробей роняют программу. Окну нужны обычные правила.
    unsigned short x87; unsigned sse = __builtin_ia32_stmxcsr(); __asm__ volatile("fnstcw %0" : "=m"(x87)); unsigned short calm = x87 | 0x3F; __asm__ volatile("fnclex; fldcw %0" : : "m"(calm)); __builtin_ia32_ldmxcsr((sse | 0x1F80) & ~0x3Fu);
    typedef DPI_AWARENESS_CONTEXT(WINAPI * Aware)(DPI_AWARENESS_CONTEXT); Aware aware = (Aware)(void*)GetProcAddress(GetModuleHandleW(L"user32"), "SetThreadDpiAwarenessContext"); DPI_AWARENESS_CONTEXT was = aware ? aware(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2) : 0;
    GdiplusStartupInput in; ULONG_PTR token = 0; if (GdiplusStartup(&token, &in, 0) != Ok) return 1;
    HRESULT com = CoInitializeEx(0, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE); int out = 1;
    {
        App app; A = &app; app.setup = setup; app.version = version; app.dir = dir; app.data = data; app.need = need; app.update = update; app.have = have ? have : L""; app.remover = remover ? remover : L"";      // пустую строку Inno передаёт как «ничего» app.light = system_light(); BOOL moves = TRUE; SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, &moves, 0); app.still = !moves;
        build(); load_fonts();
        WNDCLASSW c = {}; c.lpfnWndProc = proc; c.hInstance = g_dll; c.lpszClassName = L"LOVISetupHalf"; c.hIcon = LoadIconW(GetModuleHandleW(0), L"MAINICON"); RegisterClassW(&c);
        POINT mouse; GetCursorPos(&mouse); HMONITOR mon = MonitorFromPoint(mouse, MONITOR_DEFAULTTOPRIMARY); MONITORINFO mi = {sizeof mi}; GetMonitorInfoW(mon, &mi);
        HWND w = CreateWindowExW(WS_EX_LAYERED | WS_EX_APPWINDOW, L"LOVISetupHalf", update ? L"Обновление LOVI Studio" : L"Установка LOVI Studio", WS_POPUP | WS_MINIMIZEBOX | WS_SYSMENU, mi.rcWork.left, mi.rcWork.top, 10, 10, 0, 0, g_dll, 0);
        if (w) {
            typedef UINT(WINAPI * Dpi)(HWND); Dpi dpi = (Dpi)(void*)GetProcAddress(GetModuleHandleW(L"user32"), "GetDpiForWindow"); F zoom = (dpi ? dpi(w) : 96) / 96.f; F ww = (F)(mi.rcWork.right - mi.rcWork.left), wh = (F)(mi.rcWork.bottom - mi.rcWork.top);
            zoom = std::min(zoom, std::min(ww / W, wh / H)); app.wnd = w; surface(zoom); SetWindowPos(w, 0, mi.rcWork.left + (int)(ww - app.w) / 2, mi.rcWork.top + (int)(wh - app.h) / 2, app.w, app.h, SWP_NOZORDER);
            app.sphere(); app.k = 1; app.from = app.to;
            // обновление: экран выбора не показываем вовсе, окно открывается сразу на ходе работы, уже проявленным
            if (update) { app.go(WORK); app.born = -1; app.idx = 0; app.shape(0); }
            else if (app.stands() && (!test || test >= 4)) {          // LOVI уже на компьютере: спрашиваем, что сделать
                if (test == 8) app.have = L"999.0";
                for (auto& q : running(app.dir)) if (main_one(q.name)) app.live = true;
                app.go(MANAGE);
            }
            frame(.016f); ShowWindow(w, SW_SHOW); SetForegroundWindow(w); timeBeginPeriod(1);
            LARGE_INTEGER rate, last, now; QueryPerformanceFrequency(&rate); QueryPerformanceCounter(&last); out = 0; int shots = 0; F shown = 0; bool went = false, asked = false; F ready = 0, leaving = 0;
            while (!app.quit || app.child) {
                MSG m; while (PeekMessageW(&m, 0, 0, 0, PM_REMOVE)) { if (m.message == WM_QUIT) app.quit = true; TranslateMessage(&m); DispatchMessageW(&m); }
                QueryPerformanceCounter(&now); F d = (F)((now.QuadPart - last.QuadPart) / (double)rate.QuadPart); last = now; if (test) d = 1 / 60.f; d = std::min(d, .04f); g_clock += d; think(d); if (!IsIconic(w)) frame(d);
                if (update) {                                       // всё само: пошло, закончилось, открыло программу
                    shown += d;
                    if (!went) { went = true; app.began = g_clock; if (!start()) app.go(SORRY); }      // окно уже на экране: теперь запуск
                    auto keep = [&](const wchar_t* name) { CLSID png = {0x557cf406, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}}; app.canvas->Save((app.data + name).c_str(), &png, 0); };
                    if (snap && !shots && app.state == WORK && app.goal > .3f) { shots = 1; keep(L"\\half-update.png"); }
                    if (app.state == READY && !app.child && !app.late) {        // открыли, дождались её окна, растаяли
                        ready += d; if (snap && ready > 1.4f) { keep(L"\\half-updated.png"); app.quit = true; }
                        else if (!snap && !asked && ready > .9f) { asked = true; if (!open_quiet()) app.late = true; ready = 1; }
                        else if (asked && !leaving) {
                            bool seen = in_sight(), gone = app.opened && WaitForSingleObject(app.opened, 0) == WAIT_OBJECT_0;
                            // программа уже была открыта и передала просьбу своему окну: процесс закрылся сразу и без ошибки
                            DWORD code = 0; if (gone) GetExitCodeProcess(app.opened, &code); if (gone && code) app.late = true; else if (seen || gone || ready > 15) leaving = .001f;
                        } else if (leaving) { leaving += d; app.fade = 1 - std::min(1.f, std::max(0.f, (leaving - .2f) / .3f)); if (leaving > .52f) app.quit = true; }
                    }
                    if (snap && app.state == SORRY) app.quit = true;
                }
                if (test >= 4) {                                    // проверка сборки: меню уже установленной LOVI
                    shown += d;
                    auto keep = [&](const wchar_t* name) { CLSID png = {0x557cf406, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}}; CreateDirectoryW(app.data.c_str(), 0); app.canvas->Save((app.data + name).c_str(), &png, 0); };
                    auto pick = [&](int deed) { auto list = rows(); for (size_t i = 0; i < list.size(); i++) if (list[i].deed == deed) { app.choice = (int)i; return true; } return false; };
                    if (!app.stands()) app.quit = true;
                    else if (shots == 0 && shown > 2.5f) { shots = 1;
                        if (test == 4) keep(L"\\half-manage.png");
                        if (test == 8) { pick(OLDER); shots = 5; }
                        else if (test == 5) { if (pick(REPAIR)) press(ID_DO); else app.quit = true; }
                        else if (pick(DROP)) { press(ID_DO); if (test == 7) press(ID_WIPE); } else app.quit = true; }
                    else if (shots == 5 && shown > 4.5f) { keep(L"\\half-older.png"); app.quit = true; }
                    else if (shots == 1 && test != 5 && shown > 5.f) { shots = 2; if (test == 4) { keep(L"\\half-remove.png"); app.quit = true; } else press(ID_DO); }
                    if (test == 5 && app.state == READY && !app.child) { ready += d; if (ready > 1.6f) { keep(L"\\half-repaired.png"); app.quit = true; } }
                    if ((test == 6 || test == 7) && app.state == GONE) { ready += d; if (ready > 1.6f) { keep(L"\\half-gone.png"); app.quit = true; } }
                    if (app.state == SORRY) app.quit = true;
                }
                if (test && test < 4) {                             // проверка сборки: снимки всех экранов рядом с установщиком
                    shown += d; const F when[] = {3.0f, 4.2f, 6.4f, 9.6f, 12.0f}; if (shots < 5 && shown > when[shots]) {
                        CLSID png = {0x557cf406, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}}; wchar_t f[MAX_PATH]; swprintf(f, MAX_PATH, L"%ls\\half-%d.png", data, shots + 1); app.canvas->Save(f, &png, 0); shots++;
                        if (shots == 1) { find_places(); app.picking = true; } if (shots == 2) press(ID_SMART); if (shots == 3 && test == 1) { app.go(WORK); app.goal = .55f; app.shape(3); app.k = 0; } if (shots == 3 && test > 1) press(ID_GO);
                        if (shots == 4 && test == 1) { app.p = 1; app.go(READY); app.shape(6); } if (shots == 5 && test == 1) app.quit = true; }
                    if (test == 3 && app.state == WORK && app.goal > .1f && !app.stopping) press(ID_CANCEL);
                    if (test == 3 && app.stopping && app.state == HELLO) app.quit = true;
                    if (test == 2 && app.state == READY && shown > 20 && !app.child) { CLSID png = {0x557cf406, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}}; app.canvas->Save((app.data + L"\\half-end.png").c_str(), &png, 0); app.quit = true; }
                }
                double spent; do { QueryPerformanceCounter(&now); spent = (now.QuadPart - last.QuadPart) / (double)rate.QuadPart; if (spent < .013) Sleep(1); } while (spent < 1 / 62.0 && (!test || test > 1)); if (IsIconic(w)) Sleep(60);
            }
            timeEndPeriod(1); DestroyWindow(w);
            if (app.relight) launch(app.dir + L"\\LOVI.exe", L"--relight", 0);      // закрыли, не открывая: вернуть то, что жило в фоне
        }
        for (auto f : app.faces) delete f; delete app.canvas; delete app.plate; if (app.dib) DeleteObject(app.dib); if (app.dc) DeleteDC(app.dc); if (app.job) CloseHandle(app.job); if (app.opened) CloseHandle(app.opened); app.wnd = 0; A = 0;
    }
    if (SUCCEEDED(com)) CoUninitialize(); GdiplusShutdown(token); if (aware && was) aware(was); __asm__ volatile("fnclex; fldcw %0" : : "m"(x87)); __builtin_ia32_ldmxcsr(sse & ~0x3Fu); return out;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) { if (why == DLL_PROCESS_ATTACH) g_dll = h; return TRUE; }
