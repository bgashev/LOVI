// Окно установщика LOVI «Сборка»: слева шаги, справа дело и сфера из искр, та же, что в LOVI AI.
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
static const F W = 760, H = 460, SIDE = 210, LEFT = SIDE + 32, RIGHT = W - 32, FOOT = H - 60, TAU = 6.2831853f, PI = 3.1415927f;
static const UINT WM_STEP = WM_APP + 1;          // от тихой установки: wParam сделано, lParam всего; ответ 1 — пора остановиться

static F clamp(F v, F a, F b) { return v < a ? a : v > b ? b : v; }
static F rnd(F n) { F v = sinf(n * 127.1f) * 43758.5f; return v - floorf(v); }

struct Theme { DWORD bg, fg, mu, card, soft, line, ac; };
static const Theme DARK = {0x161412, 0xF4F0E9, 0x9B9388, 0x1D1A18, 0x27231F, 0x34302B, 0xFF6B4A};
static const Theme LIGHT = {0xF7F5F1, 0x1D1B18, 0x77716A, 0xFFFDF9, 0xECE8E1, 0xE0DAD0, 0xFF5C39};

static Color tone(DWORD c, F a = 1) { return Color((BYTE)(clamp(a, 0, 1) * 255 + .5f), (c >> 16) & 255, (c >> 8) & 255, c & 255); }
static DWORD mix(DWORD a, DWORD b, F k) {
    DWORD out = 0;
    for (int s = 0; s <= 16; s += 8) { F v = ((a >> s) & 255) * (1 - k) + ((b >> s) & 255) * k; out |= (DWORD)(v + .5f) << s; }
    return out;
}

// --- что показываем -----------------------------------------------------------------------
struct Smart { const float* sign; const wchar_t* name; int mb; bool on; const char* key; };
static Smart SMART[] = {
    {S_image, L"Убрать фон с фото", 170, true, "cutout"},
    {S_find, L"Увеличить фото", 64, true, "upscale"},
    {S_broom, L"Стереть лишнее", 88, true, "erase"},
    {S_mic, L"Отделить голос", 64, true, "voice"},
    {S_music, L"Распознать ноты", 117, false, "notes"},
    {S_bars, L"Разобрать песню", 390, false, "analysis"},
    {S_text, L"Речь в текст", 520, false, "speech"}};
static const int SMARTS = 7;
static const wchar_t* STEPS[] = {L"Подготовка", L"Установка", L"Звук и видео", L"Завершение"};
enum { HELLO, CHOOSE, WORK, READY, SORRY, MANAGE, REMOVE, GONE };
// что делаем: новая установка или то, что выбрали, когда LOVI уже стоит
enum { PUT, AGAIN, UPDATE, REPAIR, OLDER, KEEP, DROP };
enum { ID_MIN = 1, ID_CLOSE, ID_GO, ID_DESK, ID_DIR, ID_SMART, ID_BACK, ID_ALL, ID_LLM, ID_CANCEL, ID_SHOW, ID_OPEN, ID_AGAIN, ID_DO, ID_WIPE, ID_ROW = 60, ID_ONE = 100, ID_PLACE = 200 };

struct Zone { int id; RectF r; };
struct Place { Str path, name; double free; };

// искра сферы: место на шаре и где она ждёт, пока сфера не собралась
struct Spark { F x, y, z, r, q, a, reach, o; };
static const int SPARKS = 600;
static Spark SPARK[SPARKS];
static F g_clock = 0;

static void build() {
    for (int i = 0; i < SPARKS; i++) {
        F y = 1 - 2 * (i + .5f) / SPARKS, r = sqrtf(1 - y * y), a = i * 2.399963f;
        SPARK[i] = {cosf(a) * r, y, sinf(a) * r, rnd((F)i), rnd(i + 1000.f), rnd(i + 2000.f) * TAU, .3f + 1.25f * powf(rnd(i + 3000.f), .6f), rnd(i + 4000.f)};
    }
}

// --- окно ---------------------------------------------------------------------------------
static int helper();
struct App {
    HWND wnd = 0; HDC dc = 0; HBITMAP dib = 0; DWORD* bits = 0; Bitmap* canvas = 0; int w = 0, h = 0; F zoom = 1;
    PrivateFontCollection fonts; std::vector<FontFamily*> faces; std::vector<HANDLE> loaded;
    bool light = false, still = false, desk = true, llm = false, over = false, quit = false, stopping = false, small = false, fresh = false, cleaning = false, update = false, late = false;
    HANDLE opened = 0; F fade = 1;       // обновление: программа, которую открыли сами; late — она не показалась, нужна кнопка
    Str have, remover, kept;             // что уже стоит, чем удаляется и модели, увезённые человеком на другой диск
    int deed = PUT, choice = 0; bool wipe = false, live = false, relight = false, closing = false, thread = false; volatile LONG stage = 0;
    bool stands() const { return !have.empty(); }
    Str setup, version, dir, data; int need = 1536; std::vector<Place> places; bool picking = false;
    int state = HELLO, hot = 0, down = 0, focus = 0; F born = 0, p = 0, goal = 0; int step = -1; F began = 0;
    std::vector<Zone> zones; HANDLE child = 0; HANDLE job = 0; F knob[SMARTS + 2] = {1, 1, 1, 1, 0, 0, 0, 0, 1};      // тумблеры: функции, LOVI AI, ярлык
    const Theme& T() { return light ? LIGHT : DARK; }

    void go(int s) { state = s; born = g_clock; focus = 0; picking = false; }
    int count() { int n = 0; for (auto& s : SMART) n += s.on; return n; }
    int megabytes() { int n = llm ? helper() : 0; for (auto& s : SMART) if (s.on) n += s.mb; return n; }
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
enum { MEDIUM, SEMI, BOLD, HEAD, LOGO };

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
    static F middle[5][64]; static bool known[5][64]; int slot = std::min(63, (int)(px * 2));         // где на деле середина заглавной буквы: меряем по самой букве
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
        DWORD& v = px[y * w + x]; k *= (v >> 24) / 255.f; F j = 1 - k;          // за скруглённые углы окна не красим
        v = (DWORD)(clamp(((v >> 24) & 255) * j + 255 * k, 0, 255)) << 24 | (DWORD)(((v >> 16) & 255) * j + cr * k) << 16 | (DWORD)(((v >> 8) & 255) * j + cg * k) << 8 | (DWORD)((v & 255) * j + cb * k);
    }
}

// Сфера из искр. gather < 0 — собрана; 0…1 — сколько уже слетелось (ход установки)
static void sphere(DWORD* px, int w, int h, F cx, F cy, F radius, F gather) {
    App& a = *A; const Theme& t = a.T(); const F time = a.still ? 0.f : g_clock, spin = time * .45f, z0 = a.zoom, R0 = 96;
    const DWORD colours[3] = {t.ac, 0xC4381C, 0xFF8C5A};
    struct Spot { F x, y, d; DWORD c; };
    static Spot spot[SPARKS];
    for (int i = 0; i < SPARKS; i++) {
        const Spark& s = SPARK[i];
        F c = cosf(spin * .7f), n = sinf(spin * .7f), x = s.x * c + s.z * n, z = s.z * c - s.x * n, y = s.y * cosf(.35f) - z * sinf(.35f); z = z * cosf(.35f) + s.y * sinf(.35f);
        F wave = R0 * (1 + .03f * sinf(time * 2 + s.q * 7)); x *= wave; y *= wave; z *= wave;
        F near_ = 360 / (360 - z), depth = clamp((z + 130) / 260, 0, 1), k = radius / R0; x *= near_ * k; y *= near_ * k;
        DWORD colour = colours[s.r < .5f ? 0 : s.r < .8f ? 1 : 2];
        if (gather >= 0) {                       // искра ждёт своей доли и летит на место
            F sx = (cosf(s.a) * s.reach + .03f * sinf(time * .9f + s.o * 11)) * radius * .94f, sy = (sinf(s.a) * s.reach * .82f + .03f * cosf(time * .7f + s.o * 13)) * radius * .94f;
            F g = clamp((gather * 1.12f - s.o * .92f) * 9, 0, 1), e = g * g * (3 - 2 * g); x = sx + (x - sx) * e; y = sy + (y - sy) * e;
            if (g <= 0) { colour = t.mu; depth = .2f + .3f * s.o; }
        }
        spot[i] = {x, y, depth, colour};
    }
    std::sort(spot, spot + SPARKS, [](const Spot& p, const Spot& q) { return p.d < q.d; });
    for (auto& s : spot) disc(px, w, h, (cx + s.x) * z0, (cy + s.y) * z0, (1.f + s.d * 1.6f) * sqrtf(radius / 82) * 1.05f * z0, s.c, .25f + .75f * s.d);
}

static F enter(F late) { return A->still ? 1.f : clamp((g_clock - A->born - late) / .45f, 0, 1); }
static bool hot(int id) { return A->hot == id; }

static void zone(int id, RectF r) { A->zones.push_back({id, r}); }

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

static void zone_if(int id, RectF r) { zone(id, r); }

// кнопка по ширине значка и слов; right — её правый край. Возвращает левый
static F button(Graphics& g, F right, F y, const float* icon, const Str& words, int id, bool main_) {
    const Theme& t = A->T(); F tw = wide(g, words, SEMI, 13), w = tw + 16 + 8 + 30; RectF r(right - w, y, w, 36); bool on = hot(id);
    if (main_) { fill(g, r, 9, tone(on ? mix(t.ac, 0xFFFFFF, .10f) : t.ac)); }
    else { fill(g, r, 9, tone(on ? t.soft : t.bg)); ring(g, r, 9, tone(t.line), 1.2f); }      // под кнопкой может быть сфера
    Color ink = main_ ? Color(255, 255, 255, 255) : tone(t.fg);
    sign(g, icon, r.X + 23, y + 18, 15, ink); say(g, words, r.X + 38, y + 18, SEMI, 13, ink); zone_if(id, r);
    return r.X;
}
static void toggle(Graphics& g, F right, F cy, F k, F a) {
    const Theme& t = A->T(); RectF s(right - 30, cy - 9, 30, 18); fill(g, s, 9, tone(mix(t.line, t.ac, k), a)); fill(g, RectF(s.X + 2.5f + 12 * k, s.Y + 2.5f, 13, 13), 6.5f, Color((BYTE)(a * 255), 255, 255, 255));
}
static void rule(Graphics& g, F x, F y, F w) { fill(g, RectF(x, y, w, 1), 0, tone(A->T().line)); }

static void logo(Graphics& g, F x, F y) {       // как в самой программе: слово крупным шрифтом и пилюля «Studio»
    const Theme& t = A->T(); say(g, L"LOVI", x, y, LOGO, 28, tone(t.fg)); F at = x + wide(g, L"LOVI", LOGO, 28) + 8, w = wide(g, L"Studio", LOGO, 13) + 16;
    fill(g, RectF(at, y - 10, w, 21), 10.5f, tone(t.ac)); say(g, L"Studio", at + w / 2, y + .5f, LOGO, 13, Color(255, 255, 255, 255), 1);
}
// левая колонка: знак, этапы, версия. on — текущий этап (4 — всё пройдено, -1 — этапов нет)
static void side(Graphics& g, int on) {
    App& a = *A; const Theme& t = a.T(); logo(g, 22, 38);
    static const wchar_t* names[] = {L"Начало", L"Параметры", L"Установка", L"Готово"};
    const bool subs = a.state == WORK && a.deed != DROP;                  // под «Установкой» раскрываются её этапы
    F cy = 98;
    if (on >= 0) for (int i = 0; i < 4; i++) {
        bool done = i < on, now = i == on; const F gap = i == 2 && subs ? 4 * 26 + 44.f : 44.f;
        if (i < 3) fill(g, RectF(32, cy + 14, 2, gap - 28), 1, tone(i < on ? t.ac : t.line));
        RectF r(22, cy - 11, 22, 22);
        if (done) { fill(g, r, 11, tone(t.ac)); sign(g, S_ok, 33, cy, 12, Color(255, 255, 255, 255), 3.2f); }
        else { ring(g, r, 11, tone(now ? t.ac : t.line), 2); if (now) { F q = 4 * (a.still ? 1.f : .775f + .225f * sinf(g_clock * PI)); fill(g, RectF(33 - q, cy - q, q * 2, q * 2), q, tone(t.ac)); } }
        say(g, names[i], 56, cy, now ? BOLD : MEDIUM, 13, tone(done || now ? t.fg : t.mu));
        if (i == 2 && subs) for (int k = 0; k < 4; k++) {
            const F y = cy + 30 + 26 * k; const bool past = k < a.step, here = k == std::max(0, a.step);
            if (past) sign(g, S_ok, 62, y, 10, tone(t.ac), 2.8f);
            else { F q = here ? 3.5f : 2.5f; fill(g, RectF(62 - q, y - q, q * 2, q * 2), q, tone(here ? t.ac : t.line)); }
            say(g, STEPS[k], 74, y, here ? SEMI : MEDIUM, 12, tone(here ? t.fg : t.mu));
        }
        cy += gap;
    }
    say(g, L"Версия " + a.version, 22, H - 28, MEDIUM, 12, tone(t.mu));
}
static void title(Graphics& g, const Str& words, F y, F px = 30) { say(g, words, LEFT, y, HEAD, px, tone(A->T().fg)); }
static void note(Graphics& g, const Str& words, F y, DWORD c = 0) { say(g, words, LEFT, y, MEDIUM, 13, tone(c ? c : A->T().mu)); }
static void check(Graphics& g, F cy) { const Theme& t = A->T(); ring(g, RectF(LEFT, cy - 24, 48, 48), 24, tone(t.ac), 1.6f); sign(g, S_ok, LEFT + 24, cy, 22, tone(t.ac), 2); }
static void running_bar(Graphics& g, F x, F y, F w) {       // дело без счёта процентов
    const Theme& t = A->T(); fill(g, RectF(x, y, w, 2), 1, tone(t.line));
    F run = fmodf(g_clock * .75f, 1.f), wave = run * run * (3 - 2 * run), from = std::max(0.f, wave * 1.35f - .35f), till = std::min(1.f, wave * 1.35f);
    if (A->still) { from = 0; till = 1; } if (till > from) fill(g, RectF(x + w * from, y, std::max(4.f, w * (till - from)), 2), 1, tone(t.ac));
}

struct Row { int deed; const float* sign; Str name, note; };
static std::vector<Row> rows() {
    App& a = *A; std::vector<Row> out; int way = newer(a.version, a.have);
    if (way > 0) out.push_back({UPDATE, S_get, L"Обновить до " + a.version, L"Настройки и модели останутся"});
    else if (!way) { out.push_back({REPAIR, S_again, L"Починить", L"Верну файлы, настройки не трону"});
                     out.push_back({AGAIN, S_get, L"Переустановить", L"Заново: ярлык и умные функции"}); }
    else { out.push_back({KEEP, S_ok, L"Оставить как есть", L"Твоя версия новее этого файла"});
           out.push_back({OLDER, S_get, L"Поставить старую " + a.version, L"Понижение версии"}); }
    if (!a.remover.empty()) out.push_back({DROP, S_x, L"Удалить", L"Убрать LOVI с этого компьютера"});
    return out;
}
static void back_head(Graphics& g, const wchar_t* words, F px) {       // заголовок с кнопкой «назад»
    const Theme& t = A->T(); RectF b(LEFT - 8, 42, 32, 32); if (hot(ID_BACK)) fill(g, b, 16, tone(t.soft)); sign(g, S_back, LEFT + 8, 58, 16, tone(t.fg)); zone(ID_BACK, b); say(g, words, LEFT + 32, 58, HEAD, px, tone(t.fg));
}

static void manage(Graphics& g) {
    App& a = *A; const Theme& t = a.T(); auto list = rows(); if (a.choice >= (int)list.size()) a.choice = 0; int way = newer(a.version, a.have);
    title(g, L"LOVI уже стоит", 64, 28);
    note(g, way ? L"Стоит " + a.have + L", в этом файле " + a.version : L"Версия " + a.have + L", та же, что в этом файле", 96);
    for (size_t i = 0; i < list.size(); i++) {
        F y = 118 + 62 * i; bool on = a.choice == (int)i; RectF r(LEFT, y, RIGHT - LEFT, 54);
        if (on || hot(ID_ROW + (int)i)) fill(g, r, 11, tone(t.soft, on ? 1.f : .6f));
        ring(g, r, 11, tone(on ? t.ac : t.line), 1.2f);
        sign(g, list[i].sign, LEFT + 24, y + 27, 16, tone(on ? t.ac : t.mu)); say(g, list[i].name, LEFT + 46, y + 18, SEMI, 14, tone(t.fg));
        say(g, list[i].note, LEFT + 46, y + 38, MEDIUM, 12, tone(t.mu));
        ring(g, RectF(RIGHT - 34, y + 18, 18, 18), 9, tone(on ? t.ac : t.line), 1.6f); if (on) fill(g, RectF(RIGHT - 29.5f, y + 22.5f, 9, 9), 4.5f, tone(t.ac));
        zone(ID_ROW + (int)i, r);
    }
    const Row& now = list[a.choice];
    if (now.deed == OLDER) { note(g, L"Осторожно: старая версия может не понять", 320, t.ac); note(g, L"настройки, которые сделала новая.", 338, t.ac); }
    if (a.live && now.deed != KEEP && now.deed != DROP) note(g, L"Открытую LOVI закрою сам. Сохрани работу.", 368);
    Str words = now.deed == UPDATE ? Str(L"Обновить") : now.deed == REPAIR ? Str(L"Починить") : now.deed == AGAIN ? Str(L"Дальше") : now.deed == KEEP ? Str(L"Закрыть") : now.deed == OLDER ? L"Поставить " + a.version : Str(L"Дальше");
    button(g, RIGHT, FOOT, now.sign, words, ID_DO, true);
}

static void removal(Graphics& g) {
    App& a = *A; const Theme& t = a.T(); back_head(g, L"Удалить LOVI?", 24);
    note(g, L"Уберу программу, ярлыки и пункты в меню Проводника.", 102); note(g, L"Скачанные тобой файлы не трону.", 122);
    RectF r(LEFT, 146, RIGHT - LEFT, 62); if (hot(ID_WIPE)) fill(g, r, 11, tone(t.soft)); ring(g, r, 11, tone(t.line), 1.2f);
    say(g, L"Удалить и настройки с моделями", LEFT + 16, r.Y + 21, SEMI, 14, tone(t.fg)); say(g, L"История, входы и нейросети. Вернуть будет нельзя", LEFT + 16, r.Y + 42, MEDIUM, 12, tone(t.mu));
    toggle(g, RIGHT - 14, r.Y + 31, a.wipe ? 1.f : 0.f, 1); zone(ID_WIPE, r);
    note(g, a.wipe ? L"Настройки и модели тоже удалятся." : L"Настройки и модели останутся на компьютере.", 232, a.wipe ? t.ac : t.fg);
    if (a.live) note(g, L"Открытую LOVI закрою сам. Сохрани работу.", 256);
    button(g, RIGHT, FOOT, S_x, L"Удалить", ID_DO, true);
}

static int stage_now() { App& a = *A; return a.state == HELLO ? 0 : a.state == CHOOSE ? 1 : a.state == WORK ? (a.deed == DROP ? -1 : 2) : a.state == READY ? 4 : a.state == MANAGE ? 0 : a.state == SORRY && a.deed != DROP ? 2 : -1; }

// где на этом экране сфера: 0 — её нет
static F ball_of(F& cx, F& cy, F& gather) {
    App& a = *A; cx = W - 62; cy = H - 46; gather = -1;      // крупная, выглядывает из правого нижнего угла
    if (a.state == HELLO && !a.picking) return 164;
    if (a.state == WORK && a.deed != DROP) { gather = a.p; return 164; }
    if (a.state == READY) return 164;
    return 0;
}

static void ui(Graphics& g) {
    App& a = *A; const Theme& t = a.T(); a.zones.clear(); side(g, stage_now());
    GraphicsState kept = g.Save(); F q = enter(0); q = 1 - powf(1 - q, 3); g.TranslateTransform(0, 8 * (1 - q));      // новый экран мягко встаёт на место
    if (a.state == HELLO) {
        const bool again = a.stands();
        if (again) { RectF b(LEFT - 8, 24, 32, 32); if (hot(ID_BACK)) fill(g, b, 16, tone(t.soft)); sign(g, S_back, LEFT + 8, 40, 16, tone(t.fg)); zone(ID_BACK, b); }
        title(g, again ? L"Переустановка" : L"Установка", 80); title(g, L"LOVI Studio", 116);
        double free = space(a.dir), need = a.need + a.megabytes(); bool tight = free >= 0 && free < need;
        note(g, L"Займёт " + size_of(need) + (free >= 0 ? L", свободно " + size_of(free) : L""), 156, tight ? t.ac : 0);
        note(g, L"Права администратора не нужны.", 176);
        auto lines = folded(g, a.dir, 270); F y = 216; sign(g, S_dir, LEFT + 8, y, 15, tone(t.mu));
        for (size_t i = 0; i < lines.size() && i < 4; i++) say(g, lines[i], LEFT + 24, y + 18 * i, MEDIUM, 12.5f, tone(t.mu));
        y += 18 * std::min<size_t>(lines.size(), 4) + 8;
        { Str verb = again ? L"Показать" : L"Изменить"; F w = wide(g, verb, BOLD, 12.5f) + 16; RectF b(LEFT + 16, y - 12, w, 26); if (hot(again ? ID_SHOW : ID_DIR)) fill(g, b, 8, tone(t.soft)); say(g, verb, b.X + 8, y + 1, BOLD, 12.5f, tone(t.ac)); zone(again ? ID_SHOW : ID_DIR, b); }
        F left = button(g, RIGHT, FOOT, S_get, again ? L"Переустановить" : L"Установить", ID_GO, true);
        button(g, left - 8, FOOT, S_tune, L"Параметры", ID_SMART, false);
        if (a.picking) {
            F h = 14 + 46 * (a.places.size() + 1), top = std::min(206.f, FOOT - h - 8); RectF r(LEFT, top, 340, h);
            for (int i = 5; i > 0; i--) { RectF s = r; s.Inflate((F)i * 3, (F)i * 3); s.Y += 6; fill(g, s, 14 + i * 3.f, Color(a.light ? 3 : 9, 0, 0, 0)); }
            fill(g, r, 14, tone(t.card)); ring(g, r, 14, tone(t.line), 1); a.zones.clear();
            for (size_t i = 0; i <= a.places.size(); i++) {
                RectF row(LEFT + 7, top + 7 + 46 * i, 326, 46); int id = ID_PLACE + (int)i; if (hot(id)) fill(g, row, 10, tone(t.soft)); bool last = i == a.places.size(), on = !last && a.places[i].path == a.dir;
                sign(g, last ? S_plus : on ? S_ok : S_dir, row.X + 21, row.Y + 23, 16, tone(on ? t.ac : t.fg)); say(g, last ? L"Выбрать папку…" : a.places[i].name, row.X + 41, row.Y + 23, SEMI, 14, tone(on ? t.ac : t.fg));
                if (!last) say(g, size_of(a.places[i].free), row.X + 313, row.Y + 23, MEDIUM, 13, tone(t.mu), 2);
                zone(id, row);
            }
        }
    } else if (a.state == CHOOSE) {
        title(g, L"Что добавить", 58, 22);
        { Str all = a.count() == SMARTS ? L"Снять все" : L"Выбрать все"; F w = wide(g, all, SEMI, 12.5f) + 20; RectF b(RIGHT - w, 44, w, 30); if (hot(ID_ALL)) fill(g, b, 9, tone(t.soft)); say(g, all, b.X + 10, 59, SEMI, 12.5f, tone(t.mu)); zone(ID_ALL, b); }
        for (int i = 0; i <= SMARTS + 1; i++) {
            F y = 88 + 33 * i + (i > SMARTS ? 5 : 0), c = y + 16; int id = i < SMARTS ? ID_ONE + i : i == SMARTS ? ID_LLM : ID_DESK;
            RectF r(LEFT - 6, y, RIGHT - LEFT + 12, 33); if (hot(id)) fill(g, r, 9, tone(t.soft)); if (i < SMARTS) rule(g, LEFT, y + 32, RIGHT - LEFT);
            const float* icon = i < SMARTS ? SMART[i].sign : i == SMARTS ? S_ai : S_pc; Str name = i < SMARTS ? SMART[i].name : i == SMARTS ? L"LOVI AI: личный помощник" : L"Ярлык на рабочем столе";
            sign(g, icon, LEFT + 8, c, 15, tone(t.mu)); say(g, name, LEFT + 28, c, MEDIUM, 13, tone(t.fg));
            if (i <= SMARTS) say(g, size_of(i < SMARTS ? SMART[i].mb : helper()), RIGHT - 40, c, MEDIUM, 12, tone(t.mu), 2);
            toggle(g, RIGHT, c, a.knob[i], 1); zone(id, r);
        }
        F left = button(g, RIGHT, FOOT, S_get, a.stands() ? L"Переустановить" : L"Установить", ID_GO, true);
        button(g, left - 8, FOOT, S_back, L"Назад", ID_BACK, false);
        int mb = a.megabytes(); note(g, mb ? L"Добавится " + size_of(mb) : Str(L"Добавлю потом"), FOOT + 18);
    } else if (a.state == MANAGE) {
        manage(g);
    } else if (a.state == REMOVE) {
        removal(g);
    } else if (a.state == GONE) {
        check(g, 78); title(g, L"LOVI удалена", 134); note(g, a.wipe ? L"Настройки и модели тоже удалены." : L"Настройки и модели остались на компьютере.", 170);
        if (!a.wipe) note(g, L"Поставишь LOVI снова, и всё будет на месте.", 190);
        if (!a.kept.empty()) { say(g, L"Модели на другом диске не трогал:", LEFT, 224, SEMI, 13, tone(t.fg)); auto lines = folded(g, a.kept, RIGHT - LEFT); for (size_t i = 0; i < lines.size() && i < 6; i++) note(g, lines[i], 248 + 18 * i); }
        button(g, RIGHT, FOOT, S_ok, L"Закрыть", ID_CANCEL, true);
    } else if (a.state == WORK && a.deed == DROP) {
        title(g, L"Удаляю LOVI", 74, 28); note(g, a.stage == 0 ? L"Закрываю программу" : a.stage == 1 ? L"Убираю файлы программы" : L"Удаляю настройки и модели", 110);
        running_bar(g, LEFT, 142, RIGHT - LEFT);
    } else if (a.state == WORK) {
        Str line = a.stopping ? L"Останавливаю и убираю за собой" : a.closing ? Str(L"Закрываю открытую LOVI") : Str(STEPS[std::max(0, a.step)]);
        say(g, line, LEFT, 72, HEAD, a.stopping ? 16 : 20, tone(t.fg));
        wchar_t b[20]; swprintf(b, 20, L"%d%%", (int)roundf(a.p * 100)); say(g, b, LEFT, 126, HEAD, 46, tone(t.fg));
        fill(g, RectF(LEFT, 166, 260, 2), 1, tone(t.line)); if (a.p > 0) fill(g, RectF(LEFT, 166, std::max(4.f, 260 * a.p), 2), 1, tone(t.ac));
        note(g, a.update ? L"Откроется сама, когда закончу" : a.deed >= UPDATE ? L"Настройки и файлы не трогаю" : L"Можно не ждать у экрана", 192);
        if (can_stop()) button(g, RIGHT, FOOT, S_x, L"Отменить", ID_CANCEL, false);
    } else if (a.state == READY) {
        check(g, 78); bool renewed = a.update || a.deed == UPDATE;
        title(g, renewed ? L"Обновлено" : a.deed == REPAIR ? L"Починено" : L"Готово", 134);
        note(g, L"LOVI Studio " + a.version + L" на этом компьютере.", 170);
        if (a.update) {                    // нажимать нечего: программа откроется сама, а окно уйдёт, когда она появится
            if (a.late) button(g, RIGHT, FOOT, S_play, L"Открыть LOVI", ID_OPEN, true);
            else { running_bar(g, LEFT, 204, 260); note(g, L"Открываю LOVI Studio", 228); }
        } else {
            note(g, a.deed >= UPDATE ? L"Настройки и файлы на месте." : a.desk ? L"Ярлык на рабочем столе." : L"Ищи LOVI в меню «Пуск».", 190);
            if (a.deed < UPDATE && (a.count() || a.llm)) note(g, L"Умные функции скачаются в программе.", 210);
            { F w = wide(g, L"Открыть папку", BOLD, 12.5f) + 16; RectF b(LEFT - 8, 232, w, 26); if (hot(ID_SHOW)) fill(g, b, 8, tone(t.soft)); say(g, L"Открыть папку", LEFT, 245, BOLD, 12.5f, tone(t.ac)); zone(ID_SHOW, b); }
            F left = button(g, RIGHT, FOOT, S_play, L"Открыть LOVI", ID_OPEN, true);
            button(g, left - 8, FOOT, S_x, L"Закрыть", ID_CLOSE, false);
        }
    } else {
        if (a.deed == DROP) { title(g, L"Не удалилось", 80, 28); note(g, L"Закрой LOVI, если она открыта, и попробуй ещё раз.", 118); }
        else { title(g, L"Не установилось", 80, 28); note(g, L"Прошлая версия и твои файлы на месте.", 118); note(g, L"Закрой LOVI, если она открыта, проверь место", 140); note(g, L"на диске и попробуй ещё раз.", 160); }
        button(g, RIGHT, FOOT, S_again, L"Попробовать ещё раз", ID_AGAIN, true);
    }
    g.Restore(kept);
    for (int n = 0; n < 2; n++) { int id = n ? ID_CLOSE : ID_MIN; RectF r(W - 70 + 32 * n, 8, 30, 26); if (hot(id)) fill(g, r, 7, tone(t.soft)); sign(g, n ? S_x : S_min, r.X + 15, r.Y + 13, 13, tone(hot(id) ? t.fg : t.mu)); zone(id, r); }
    if (a.focus) for (auto& z : a.zones) if (z.id == a.focus) { RectF r = z.r; r.Inflate(3, 3); ring(g, r, std::min(r.Height / 2, 11.f), tone(t.ac), 2); }
}

static void frame(F d) {
    App& a = *A; const Theme& t = a.T();
    for (int i = 0; i <= SMARTS + 1; i++) { F to = (i < SMARTS ? SMART[i].on : i == SMARTS ? a.llm : a.desk) ? 1.f : 0.f; a.knob[i] += (to - a.knob[i]) * std::min(1.f, d * 14); }
    F cx, cy, gather, radius = ball_of(cx, cy, gather);
    {
        Graphics g(a.canvas); g.SetSmoothingMode(SmoothingModeAntiAlias); g.SetPixelOffsetMode(PixelOffsetModeHalf); g.Clear(Color(0, 0, 0, 0)); g.ScaleTransform(a.zoom, a.zoom);
        fill(g, RectF(0, 0, W, H), 14, tone(t.bg));
        { GraphicsPath path; round_path(path, RectF(0, 0, W, H), 14); g.SetClip(&path); SolidBrush b(tone(t.card)); g.FillRectangle(&b, 0.f, 0.f, SIDE, H); g.ResetClip(); }
        fill(g, RectF(SIDE, 1, 1, H - 2), 0, tone(t.line));
        if (radius > 0) {
            GraphicsPath glow; glow.AddEllipse(cx - radius * 1.45f, cy - radius * 1.45f, radius * 2.9f, radius * 2.9f); PathGradientBrush light(&glow); Color none = tone(t.ac, 0); INT one = 1;
            light.SetCenterColor(tone(t.ac, gather >= 0 ? .05f + .16f * gather : .18f)); light.SetSurroundColors(&none, &one);
            GraphicsPath window; round_path(window, RectF(0, 0, W, H), 14); g.SetClip(&window); g.FillPath(&light, &glow); g.ResetClip();
        }
        g.Flush(FlushIntentionSync);
    }
    GdiFlush(); if (radius > 0) sphere(a.bits, a.w, a.h, cx, cy, radius, gather);
    {
        Graphics g(a.canvas); g.SetSmoothingMode(SmoothingModeAntiAlias); g.SetPixelOffsetMode(PixelOffsetModeHalf); g.SetTextRenderingHint(TextRenderingHintAntiAlias); g.ScaleTransform(a.zoom, a.zoom);
        ui(g); ring(g, RectF(0, 0, W, H), 14, tone(t.line), 1);
    }
    GdiFlush(); RECT r; GetWindowRect(a.wnd, &r); POINT where = {r.left, r.top}, zero = {0, 0}; SIZE size = {a.w, a.h}; BLENDFUNCTION how = {AC_SRC_OVER, 0, (BYTE)(255 * a.fade), AC_SRC_ALPHA};
    UpdateLayeredWindow(a.wnd, 0, &where, &size, a.dc, &zero, 0, &how, ULW_ALPHA);
}

static void surface(F zoom) {
    App& a = *A; a.zoom = zoom; a.w = (int)ceilf(W * zoom); a.h = (int)ceilf(H * zoom); delete a.canvas; if (a.dib) DeleteObject(a.dib); if (!a.dc) a.dc = CreateCompatibleDC(0);
    BITMAPINFO info = {}; info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER); info.bmiHeader.biWidth = a.w; info.bmiHeader.biHeight = -a.h; info.bmiHeader.biPlanes = 1; info.bmiHeader.biBitCount = 32;
    a.dib = CreateDIBSection(a.dc, &info, DIB_RGB_COLORS, (void**)&a.bits, 0, 0); SelectObject(a.dc, a.dib); a.canvas = new Bitmap(a.w, a.h, a.w * 4, PixelFormat32bppPARGB, (BYTE*)a.bits);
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
    a.go(WORK);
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
    if (id >= ID_ONE) { int n = id - ID_ONE; SMART[n].on = !SMART[n].on; return; }
    if (id >= ID_ROW && id < ID_ONE) { a.choice = id - ID_ROW; return; }
    switch (id) {
    case ID_MIN: ShowWindow(a.wnd, SW_MINIMIZE); break;
    case ID_CLOSE: if (a.state == WORK) stop_it(); else a.quit = true; break;
    case ID_DESK: a.desk = !a.desk; break;
    case ID_DIR: find_places(); a.picking = true; break;
    case ID_SMART: a.go(CHOOSE); break;
    case ID_BACK: if (a.state == CHOOSE) a.go(HELLO); else { a.deed = PUT; a.go(MANAGE); } break;
    case ID_WIPE: a.wipe = !a.wipe; break;
    case ID_DO:
        if (a.state == REMOVE) { a.deed = DROP; begin(); break; }
        if (a.state == MANAGE) {
            auto list = rows(); int deed = list[a.choice < (int)list.size() ? a.choice : 0].deed;
            if (deed == KEEP) a.quit = true;
            else if (deed == DROP) { a.wipe = false; a.go(REMOVE); }
            else if (deed == AGAIN) { a.deed = AGAIN; for (auto& s : SMART) s.on = false; a.llm = false; a.desk = exists(folder_of(CSIDL_DESKTOPDIRECTORY) + L"\\LOVI.lnk"); a.knob[SMARTS + 1] = a.desk ? 1.f : 0.f; a.go(HELLO); }
            else { a.deed = deed; begin(); }
        }
        break;
    case ID_ALL: { bool v = a.count() != SMARTS; for (auto& s : SMART) s.on = v; break; }
    case ID_LLM: a.llm = !a.llm; break;
    case ID_AGAIN: case ID_GO: begin(); break;
    case ID_CANCEL: if (a.state == GONE) a.quit = true; else stop_it(); break;
    case ID_SHOW: ShellExecuteW(a.wnd, L"open", a.dir.c_str(), 0, 0, SW_SHOWNORMAL); break;
    case ID_OPEN: { a.relight = false; Str exe = a.dir + L"\\LOVI.exe"; AllowSetForegroundWindow(ASFW_ANY); ShellExecuteW(a.wnd, L"open", exe.c_str(), 0, a.dir.c_str(), SW_SHOWNORMAL); a.quit = true; } }
}

static void think(F d) {
    App& a = *A;
    if (a.state != WORK) return;
    if (a.child && a.thread && !a.cleaning) {
        if (WaitForSingleObject(a.child, 0) != WAIT_OBJECT_0) { a.p = std::min(.05f, a.p + d * .02f); a.step = 0; return; }
        DWORD code = 1; GetExitCodeThread(a.child, &code); CloseHandle(a.child); a.child = 0; a.thread = false;
        if (a.deed == DROP) { a.go(code ? SORRY : GONE); return; }
        a.closing = false;
        if (a.deed == AGAIN && !a.desk) DeleteFileW((folder_of(CSIDL_DESKTOPDIRECTORY) + L"\\LOVI.lnk").c_str());
        if (!start()) a.go(SORRY);
        return;
    }
    if (!a.goal) a.p = std::min(.05f, a.p + d * .02f);                    // установщик распаковывает сам себя: ход уже виден
    a.p += (std::max(a.p, a.goal) - a.p) * std::min(1.f, d * 5);
    a.step = a.p < .06f ? 0 : a.p < .72f ? 1 : a.p < .95f ? 2 : 3;
    if (a.child && WaitForSingleObject(a.child, 0) == WAIT_OBJECT_0) {
        DWORD code = 1; GetExitCodeProcess(a.child, &code); CloseHandle(a.child); a.child = 0;
        if (a.stopping && !a.cleaning && code) { a.cleaning = true; a.thread = true; a.child = CreateThread(0, 0, clean, new Str(a.dir), 0, 0); if (!a.child) a.go(HELLO); }
        else if (a.cleaning) a.go(HELLO);
        else if (code == 0) { wish(); a.p = 1; a.go(READY); FLASHWINFO f = {sizeof f, a.wnd, FLASHW_TRAY | FLASHW_TIMERNOFG, 3, 0}; if (GetForegroundWindow() != a.wnd) FlashWindowEx(&f); }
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
        a.hot = under(x, y); a.focus = 0; TRACKMOUSEEVENT t = {sizeof t, TME_LEAVE, w, 0}; TrackMouseEvent(&t); SetCursor(LoadCursor(0, a.hot ? IDC_HAND : IDC_ARROW)); return 0; }
    case WM_MOUSELEAVE: a.hot = 0; return 0;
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
    for (int id = 1; id <= 5; id++) {
        HRSRC r = FindResourceW(g_dll, MAKEINTRESOURCEW(id), RT_RCDATA); if (r) a.fonts.AddMemoryFont(LockResource(LoadResource(g_dll, r)), SizeofResource(g_dll, r));
    }
    INT n = a.fonts.GetFamilyCount(), got = 0; std::vector<FontFamily> all(n > 0 ? n : 1); a.fonts.GetFamilies(n, all.data(), &got); a.faces.assign(5, 0);
    const wchar_t* names[] = {L"Medium", L"SemiBold", L"", L"ExtraBold", L"Black"};          // Bold внутри файла зовётся просто «LOVI Text»
    for (int k = 0; k < 5; k++) for (int i = 0; i < got; i++) {
        wchar_t s[LF_FACESIZE] = L""; all[i].GetFamilyName(s); Str f = s; bool ok = k == 2 ? f == L"LOVI Text" || f == L"LOVI Text Bold" : f.find(names[k]) != Str::npos;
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
        App app; A = &app; app.setup = setup; app.version = version; app.dir = dir; app.data = data; app.need = need; app.update = update; app.have = have ? have : L""; app.remover = remover ? remover : L"";      // пустую строку Inno передаёт как «ничего»
        app.light = system_light(); BOOL moves = TRUE; SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, &moves, 0); app.still = !moves;
        build(); load_fonts();
        WNDCLASSW c = {}; c.lpfnWndProc = proc; c.hInstance = g_dll; c.lpszClassName = L"LOVISetupHalf"; c.hIcon = LoadIconW(GetModuleHandleW(0), L"MAINICON"); RegisterClassW(&c);
        POINT mouse; GetCursorPos(&mouse); HMONITOR mon = MonitorFromPoint(mouse, MONITOR_DEFAULTTOPRIMARY); MONITORINFO mi = {sizeof mi}; GetMonitorInfoW(mon, &mi);
        HWND w = CreateWindowExW(WS_EX_LAYERED | WS_EX_APPWINDOW, L"LOVISetupHalf", update ? L"Обновление LOVI Studio" : L"Установка LOVI Studio", WS_POPUP | WS_MINIMIZEBOX | WS_SYSMENU, mi.rcWork.left, mi.rcWork.top, 10, 10, 0, 0, g_dll, 0);
        if (w) {
            typedef UINT(WINAPI * Dpi)(HWND); Dpi dpi = (Dpi)(void*)GetProcAddress(GetModuleHandleW(L"user32"), "GetDpiForWindow"); F zoom = (dpi ? dpi(w) : 96) / 96.f; F ww = (F)(mi.rcWork.right - mi.rcWork.left), wh = (F)(mi.rcWork.bottom - mi.rcWork.top);
            zoom = std::min(zoom, std::min(ww / W, wh / H)); app.wnd = w; surface(zoom); SetWindowPos(w, 0, mi.rcWork.left + (int)(ww - app.w) / 2, mi.rcWork.top + (int)(wh - app.h) / 2, app.w, app.h, SWP_NOZORDER);
                        // обновление: экран выбора не показываем вовсе, окно открывается сразу на ходе работы, уже проявленным
            if (update) { app.go(WORK); app.born = -1; }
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
                        if (shots == 1) { find_places(); app.picking = true; } if (shots == 2) press(ID_SMART); if (shots == 3 && test == 1) { app.go(WORK); app.goal = .55f; } if (shots == 3 && test > 1) press(ID_GO);
                        if (shots == 4 && test == 1) { app.p = 1; app.go(READY); } if (shots == 5 && test == 1) app.quit = true; }
                    if (test == 3 && app.state == WORK && app.goal > .1f && !app.stopping) press(ID_CANCEL);
                    if (test == 3 && app.stopping && app.state == HELLO) app.quit = true;
                    if (test == 2 && app.state == READY && shown > 20 && !app.child) { CLSID png = {0x557cf406, 0x1a04, 0x11d3, {0x9a, 0x73, 0, 0, 0xf8, 0x1e, 0xf3, 0x2e}}; app.canvas->Save((app.data + L"\\half-end.png").c_str(), &png, 0); app.quit = true; }
                }
                double spent; do { QueryPerformanceCounter(&now); spent = (now.QuadPart - last.QuadPart) / (double)rate.QuadPart; if (spent < .013) Sleep(1); } while (spent < 1 / 62.0 && (!test || test > 1)); if (IsIconic(w)) Sleep(60);
            }
            timeEndPeriod(1); DestroyWindow(w);
            if (app.relight) launch(app.dir + L"\\LOVI.exe", L"--relight", 0);      // закрыли, не открывая: вернуть то, что жило в фоне
        }
        for (auto f : app.faces) delete f; delete app.canvas; if (app.dib) DeleteObject(app.dib); if (app.dc) DeleteDC(app.dc); if (app.job) CloseHandle(app.job); if (app.opened) CloseHandle(app.opened); app.wnd = 0; A = 0;
    }
    if (SUCCEEDED(com)) CoUninitialize(); GdiplusShutdown(token); if (aware && was) aware(was); __asm__ volatile("fnclex; fldcw %0" : : "m"(x87)); __builtin_ia32_ldmxcsr(sse & ~0x3Fu); return out;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) { if (why == DLL_PROCESS_ATTACH) g_dll = h; return TRUE; }
