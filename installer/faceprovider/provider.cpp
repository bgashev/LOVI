// Вход в Windows по лицу: поставщик входа (Credential Provider) для экрана блокировки.
// Он только ДОБАВЛЯЕТ свою плитку: пароль и PIN Windows остаются на месте, никого не фильтруем.
// Камеру и узнавание ведёт помощник (LOVI.exe --face-signin из Program Files), сюда приходят
// готовые картинки плитки, слова и, если это хозяин, учётные данные. Сборка: build.sh
#ifndef UNICODE
#define UNICODE
#define _UNICODE
#endif
#define SECURITY_WIN32
#include <initguid.h>
#include <windows.h>
#include <credentialprovider.h>
#include <ntsecapi.h>
#include <sddl.h>
#include <math.h>
#include <shlwapi.h>
#include <process.h>
#include <new>
#include <string>
#include <vector>

// {7C1B6A52-3E0D-4B8E-9C4A-1F6C2D7A9E31}
DEFINE_GUID(CLSID_LoviSignin, 0x7c1b6a52, 0x3e0d, 0x4b8e, 0x9c, 0x4a, 0x1f, 0x6c, 0x2d, 0x7a, 0x9e, 0x31);

static const wchar_t *KEY = L"SOFTWARE\\LOVI\\FaceSignin";
static const int SIDE = 192;
static LONG g_refs = 0;
static HINSTANCE g_dll = NULL;

enum Field { TILE, NAME, STATUS, AGAIN, FIELDS };

static const CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR DESCRIPTORS[FIELDS] = {
    {TILE, CPFT_TILE_IMAGE, (LPWSTR)L"LOVI"},
    {NAME, CPFT_LARGE_TEXT, (LPWSTR)L"Вход по лицу"},
    {STATUS, CPFT_SMALL_TEXT, (LPWSTR)L"Состояние"},
    {AGAIN, CPFT_COMMAND_LINK, (LPWSTR)L"Ещё раз"},
};

static std::wstring setting(const wchar_t *name) {
    wchar_t value[1024];
    DWORD size = sizeof(value);
    if (RegGetValueW(HKEY_LOCAL_MACHINE, KEY, name, RRF_RT_REG_SZ | RRF_SUBKEY_WOW6464KEY, NULL, value, &size) != ERROR_SUCCESS)
        return L"";
    return value;
}

static HRESULT copy(const std::wstring &from, LPWSTR *to) { return SHStrDupW(from.c_str(), to); }

static std::wstring wide(const std::string &bytes) {
    int n = MultiByteToWideChar(CP_UTF8, 0, bytes.data(), (int)bytes.size(), NULL, 0);
    std::wstring out(n, 0);
    if (n) MultiByteToWideChar(CP_UTF8, 0, bytes.data(), (int)bytes.size(), &out[0], n);
    return out;
}

static std::string unbase64(const std::string &text) {
    std::string out;
    unsigned buffer = 0;
    int bits = 0;
    for (char c : text) {
        int v = c >= 'A' && c <= 'Z' ? c - 'A' : c >= 'a' && c <= 'z' ? c - 'a' + 26 : c >= '0' && c <= '9' ? c - '0' + 52
              : c == '+' ? 62 : c == '/' ? 63 : -1;
        if (v < 0) continue;
        buffer = (buffer << 6) | v;
        bits += 6;
        if (bits >= 8) { bits -= 8; out.push_back((char)((buffer >> bits) & 255)); }
    }
    return out;
}

static HBITMAP bitmap(const std::string &bgra) {
    if (bgra.size() != (size_t)SIDE * SIDE * 4) return NULL;
    BITMAPINFO info = {};
    info.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    info.bmiHeader.biWidth = SIDE;
    info.bmiHeader.biHeight = -SIDE;
    info.bmiHeader.biPlanes = 1;
    info.bmiHeader.biBitCount = 32;
    void *bits = NULL;
    HBITMAP made = CreateDIBSection(NULL, &info, DIB_RGB_COLORS, &bits, NULL, 0);
    if (made) memcpy(bits, bgra.data(), bgra.size());
    return made;
}

// Плитка «Кольцо» в покое (то же, что рисует lovi/signin/helper.py): силуэт в круге и 60 неярких штрихов.
// Цвета с предумноженной прозрачностью, края сглажены девятью пробами на точку.
static std::string waiting() {
    const double PI = 3.14159265358979, MID = SIDE / 2.0;
    std::string out((size_t)SIDE * SIDE * 4, 0);
    for (int y = 0; y < SIDE; y++)
        for (int x = 0; x < SIDE; x++) {
            double b = 0, g = 0, r = 0, a = 0;
            for (int s = 0; s < 9; s++) {
                double dx = x + (s % 3 + .5) / 3 - MID, dy = y + (s / 3 + .5) / 3 - MID;
                double dist = sqrt(dx * dx + dy * dy);
                if (dist <= 66) {
                    bool head = dx * dx / (26 * 26) + (dy + 10) * (dy + 10) / (32.0 * 32) <= 1;
                    bool body = dy < 58 && dx * dx / (49 * 49) + (dy - 58) * (dy - 58) / (28.0 * 28) <= 1;
                    if (head || body) { b += 108; g += 94; r += 88; }
                    else { b += 51; g += 28; r += 19; }
                    a += 255;
                } else {
                    double turn = atan2(dx, -dy) / (2 * PI) * 60, off = fabs(turn - floor(turn + .5)) * 2 * PI / 60 * dist;
                    double along = dist < 75 ? 75 - dist : dist > 83 ? dist - 83 : 0;
                    if (off * off + along * along <= 1.3 * 1.3) { b += 72; g += 72; r += 72; a += 72; }
                }
            }
            unsigned char *px = (unsigned char *)&out[(y * SIDE + x) * 4];
            px[0] = (unsigned char)(b / 9); px[1] = (unsigned char)(g / 9); px[2] = (unsigned char)(r / 9); px[3] = (unsigned char)(a / 9);
        }
    return out;
}

static void wipe(std::wstring &s) {
    if (!s.empty()) SecureZeroMemory(&s[0], s.size() * sizeof(wchar_t));
    s.clear();
}

class Credential;

// Один заход камеры. Живёт сам по себе: LogonUI не ждёт его, а только просит закончить.
struct Job {
    HANDLE stop;
    Credential *owner;
    IStream *events, *provider;     // интерфейсы LogonUI, переданные в этот поток
    UINT_PTR context;
};

class Credential : public ICredentialProviderCredential2 {
public:
    LONG refs = 1;
    CREDENTIAL_PROVIDER_USAGE_SCENARIO scenario;
    ICredentialProviderCredentialEvents *events = NULL;
    ICredentialProviderEvents *parent = NULL;      // от поставщика: «пора входить»
    UINT_PTR context = 0;
    HANDLE stop = NULL;
    CRITICAL_SECTION lock;
    std::wstring user, domain, password, status = L"Нажми любую клавишу и посмотри в камеру";
    bool ready = false;

    Credential(CREDENTIAL_PROVIDER_USAGE_SCENARIO s) : scenario(s) {
        InitializeCriticalSection(&lock);
        InterlockedIncrement(&g_refs);
    }
    ~Credential() {
        finish();
        wipe(password);
        if (events) events->Release();
        if (parent) parent->Release();
        DeleteCriticalSection(&lock);
        InterlockedDecrement(&g_refs);
    }

    IFACEMETHODIMP QueryInterface(REFIID riid, void **out) {
        if (riid == IID_IUnknown || riid == IID_ICredentialProviderCredential || riid == IID_ICredentialProviderCredential2) {
            *out = static_cast<ICredentialProviderCredential2 *>(this);
            AddRef();
            return S_OK;
        }
        *out = NULL;
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&refs); }
    IFACEMETHODIMP_(ULONG) Release() {
        LONG left = InterlockedDecrement(&refs);
        if (!left) delete this;
        return left;
    }

    void start() {
        finish();
        stop = CreateEventW(NULL, TRUE, FALSE, NULL);
        Job *job = new (std::nothrow) Job{NULL, this, NULL, NULL, context};
        if (!job || !stop) { delete job; return; }
        DuplicateHandle(GetCurrentProcess(), stop, GetCurrentProcess(), &job->stop, 0, FALSE, DUPLICATE_SAME_ACCESS);
        if (events) CoMarshalInterThreadInterfaceInStream(IID_ICredentialProviderCredentialEvents, events, &job->events);
        if (parent) CoMarshalInterThreadInterfaceInStream(IID_ICredentialProviderEvents, parent, &job->provider);
        AddRef();
        HANDLE thread = (HANDLE)_beginthreadex(NULL, 0, &Credential::work, job, 0, NULL);
        if (thread) CloseHandle(thread);
        else { CloseHandle(job->stop); delete job; Release(); }
    }

    void finish() {
        if (stop) {
            SetEvent(stop);
            CloseHandle(stop);
            stop = NULL;
        }
    }

    static unsigned __stdcall work(void *raw) {
        Job *job = (Job *)raw;
        CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
        ICredentialProviderCredentialEvents *events = NULL;
        ICredentialProviderEvents *provider = NULL;
        if (job->events) CoGetInterfaceAndReleaseStream(job->events, IID_ICredentialProviderCredentialEvents, (void **)&events);
        if (job->provider) CoGetInterfaceAndReleaseStream(job->provider, IID_ICredentialProviderEvents, (void **)&provider);
        job->owner->run(job, events, provider);
        if (events) events->Release();
        if (provider) provider->Release();
        CloseHandle(job->stop);
        job->owner->Release();
        delete job;
        CoUninitialize();
        return 0;
    }

    bool stopped(Job *job) { return WaitForSingleObject(job->stop, 0) == WAIT_OBJECT_0; }

    void say(Job *job, ICredentialProviderCredentialEvents *to, const std::wstring &words) {
        EnterCriticalSection(&lock);
        status = words;
        LeaveCriticalSection(&lock);
        if (to && !stopped(job)) to->SetFieldString(this, STATUS, words.c_str());
    }

    // Камера включается только после нового нажатия клавиши или движения мыши: иначе сразу после
    // Win+L компьютер тут же открылся бы обратно, пока человек ещё сидит перед ним.
    bool awaken(Job *job) {
        LASTINPUTINFO before = {sizeof(LASTINPUTINFO), 0}, now = before;
        if (WaitForSingleObject(job->stop, 1200) == WAIT_OBJECT_0) return false;
        GetLastInputInfo(&before);
        while (WaitForSingleObject(job->stop, 100) == WAIT_TIMEOUT) {
            if (GetLastInputInfo(&now) && now.dwTime != before.dwTime) return true;
        }
        return false;
    }

    void run(Job *job, ICredentialProviderCredentialEvents *to, ICredentialProviderEvents *provider) {
        say(job, to, L"Нажми любую клавишу и посмотри в камеру");
        if (!awaken(job)) return;
        std::wstring helper = setting(L"Helper");
        if (helper.empty() || GetFileAttributesW(helper.c_str()) == INVALID_FILE_ATTRIBUTES) {
            say(job, to, L"Модуль лица не найден: включи заново в LOVI");
            return;
        }
        say(job, to, L"LOVI смотрит…");
        SECURITY_ATTRIBUTES share = {sizeof(share), NULL, TRUE};
        HANDLE read = NULL, write = NULL;
        if (!CreatePipe(&read, &write, &share, 1 << 20)) return;
        SetHandleInformation(read, HANDLE_FLAG_INHERIT, 0);
        HANDLE nul = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, &share, OPEN_EXISTING, 0, NULL);
        STARTUPINFOW si = {sizeof(si)};
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = nul;
        si.hStdOutput = write;
        si.hStdError = nul;
        si.lpDesktop = (LPWSTR)L"winsta0\\winlogon";
        std::wstring line = L"\"" + helper + L"\" --face-signin";
        std::vector<wchar_t> command(line.begin(), line.end());
        command.push_back(0);
        PROCESS_INFORMATION pi = {};
        HANDLE group = CreateJobObjectW(NULL, NULL);          // помощник умирает вместе с заходом
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION limit = {};
        limit.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
        if (group) SetInformationJobObject(group, JobObjectExtendedLimitInformation, &limit, sizeof(limit));
        BOOL made = CreateProcessW(helper.c_str(), command.data(), NULL, NULL, TRUE, CREATE_NO_WINDOW | CREATE_SUSPENDED, NULL, NULL, &si, &pi);
        CloseHandle(write);
        if (nul != INVALID_HANDLE_VALUE) CloseHandle(nul);
        if (!made) {
            CloseHandle(read);
            if (group) CloseHandle(group);
            say(job, to, L"Не получилось включить камеру");
            return;
        }
        if (group) AssignProcessToJobObject(group, pi.hProcess);
        ResumeThread(pi.hThread);
        std::string pending;
        ULONGLONG deadline = GetTickCount64() + 60000;
        bool done = false;
        while (!done && !stopped(job) && GetTickCount64() < deadline) {
            DWORD have = 0;
            if (!PeekNamedPipe(read, NULL, 0, NULL, &have, NULL)) break;
            if (!have) { Sleep(30); continue; }
            char chunk[65536];
            DWORD got = 0;
            if (!ReadFile(read, chunk, have < sizeof(chunk) ? have : sizeof(chunk), &got, NULL) || !got) break;
            pending.append(chunk, got);
            SecureZeroMemory(chunk, got);
            size_t end;
            while (!done && (end = pending.find('\n')) != std::string::npos) {
                std::string row = pending.substr(0, end);
                pending.erase(0, end + 1);
                if (!row.empty() && row.back() == '\r') row.pop_back();
                done = handle(job, row, to, provider);
                if (!row.empty()) SecureZeroMemory(&row[0], row.size());
            }
        }
        if (!done && !stopped(job)) say(job, to, L"Не узнаю. Войди паролем или PIN");
        TerminateProcess(pi.hProcess, 0);
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        CloseHandle(read);
        if (group) CloseHandle(group);
    }

    // строки помощника: F картинка · S слова · NO слова · OK логин домен пароль (всё в base64)
    bool handle(Job *job, const std::string &row, ICredentialProviderCredentialEvents *to, ICredentialProviderEvents *provider) {
        if (row.compare(0, 2, "F ") == 0) {
            HBITMAP picture = bitmap(unbase64(row.substr(2)));
            if (picture && to && !stopped(job)) to->SetFieldBitmap(this, TILE, picture);
            return false;       // картинкой владеет LogonUI
        }
        if (row.compare(0, 2, "S ") == 0) { say(job, to, wide(unbase64(row.substr(2)))); return false; }
        if (row.compare(0, 3, "NO ") == 0) { say(job, to, wide(unbase64(row.substr(3)))); return true; }
        if (row.compare(0, 3, "OK ") == 0) {
            size_t a = row.find(' ', 3), b = a == std::string::npos ? a : row.find(' ', a + 1);
            if (b == std::string::npos || stopped(job)) return true;
            EnterCriticalSection(&lock);
            user = wide(unbase64(row.substr(3, a - 3)));
            domain = wide(unbase64(row.substr(a + 1, b - a - 1)));
            password = wide(unbase64(row.substr(b + 1)));
            ready = true;
            LeaveCriticalSection(&lock);
            say(job, to, L"Узнал тебя. Вхожу");
            if (provider) provider->CredentialsChanged(job->context);
            return true;
        }
        return false;
    }

    IFACEMETHODIMP Advise(ICredentialProviderCredentialEvents *e) {
        if (events) events->Release();
        events = e;
        if (events) events->AddRef();
        return S_OK;
    }
    IFACEMETHODIMP UnAdvise() {
        finish();
        if (events) events->Release();
        events = NULL;
        return S_OK;
    }
    IFACEMETHODIMP SetSelected(BOOL *autoLogon) {
        *autoLogon = ready;
        if (!ready) start();
        return S_OK;
    }
    IFACEMETHODIMP SetDeselected() {
        finish();
        ready = false;
        wipe(password);
        return S_OK;
    }
    IFACEMETHODIMP GetFieldState(DWORD id, CREDENTIAL_PROVIDER_FIELD_STATE *state, CREDENTIAL_PROVIDER_FIELD_INTERACTIVE_STATE *active) {
        if (id >= FIELDS) return E_INVALIDARG;
        *state = id == TILE || id == NAME ? CPFS_DISPLAY_IN_BOTH : CPFS_DISPLAY_IN_SELECTED_TILE;
        *active = CPFIS_NONE;
        return S_OK;
    }
    IFACEMETHODIMP GetStringValue(DWORD id, LPWSTR *value) {
        if (id == NAME) return copy(L"Вход по лицу", value);
        if (id == AGAIN) return copy(L"Посмотреть ещё раз", value);
        if (id == STATUS) {
            EnterCriticalSection(&lock);
            HRESULT hr = copy(status, value);
            LeaveCriticalSection(&lock);
            return hr;
        }
        return E_INVALIDARG;
    }
    IFACEMETHODIMP GetBitmapValue(DWORD id, HBITMAP *picture) {
        if (id != TILE) return E_INVALIDARG;
        *picture = bitmap(waiting());
        return *picture ? S_OK : E_OUTOFMEMORY;
    }
    IFACEMETHODIMP GetCheckboxValue(DWORD, BOOL *, LPWSTR *) { return E_NOTIMPL; }
    IFACEMETHODIMP GetSubmitButtonValue(DWORD, DWORD *) { return E_NOTIMPL; }
    IFACEMETHODIMP GetComboBoxValueCount(DWORD, DWORD *, DWORD *) { return E_NOTIMPL; }
    IFACEMETHODIMP GetComboBoxValueAt(DWORD, DWORD, LPWSTR *) { return E_NOTIMPL; }
    IFACEMETHODIMP SetStringValue(DWORD, LPCWSTR) { return E_NOTIMPL; }
    IFACEMETHODIMP SetCheckboxValue(DWORD, BOOL) { return E_NOTIMPL; }
    IFACEMETHODIMP SetComboBoxSelectedValue(DWORD, DWORD) { return E_NOTIMPL; }
    IFACEMETHODIMP CommandLinkClicked(DWORD id) {
        if (id != AGAIN) return E_INVALIDARG;
        start();
        return S_OK;
    }
    IFACEMETHODIMP GetUserSid(LPWSTR *sid) {
        std::wstring own = setting(L"Sid");
        if (own.empty()) return E_UNEXPECTED;
        return copy(own, sid);
    }

    IFACEMETHODIMP GetSerialization(CREDENTIAL_PROVIDER_GET_SERIALIZATION_RESPONSE *response,
                                    CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION *out, LPWSTR *text,
                                    CREDENTIAL_PROVIDER_STATUS_ICON *icon) {
        *response = CPGSR_NO_CREDENTIAL_NOT_FINISHED;
        *text = NULL;
        *icon = CPSI_NONE;
        ZeroMemory(out, sizeof(*out));
        EnterCriticalSection(&lock);
        HRESULT hr = S_OK;
        if (ready) {
            ready = false;                        // пароль отдаём один раз: без повторов, чтобы не запереть учётную запись
            hr = pack(out);
            if (SUCCEEDED(hr)) *response = CPGSR_RETURN_CREDENTIAL_FINISHED;
            wipe(password);
        }
        LeaveCriticalSection(&lock);
        return hr;
    }

    // Как в примере Microsoft: KERB_INTERACTIVE_UNLOCK_LOGON, строки следом, вместо указателей смещения.
    HRESULT pack(CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION *out) {
        const std::wstring *parts[3] = {&domain, &user, &password};
        DWORD size = sizeof(KERB_INTERACTIVE_UNLOCK_LOGON);
        for (auto part : parts) size += (DWORD)(part->size() * sizeof(wchar_t));
        BYTE *raw = (BYTE *)CoTaskMemAlloc(size);
        if (!raw) return E_OUTOFMEMORY;
        ZeroMemory(raw, size);
        KERB_INTERACTIVE_UNLOCK_LOGON *logon = (KERB_INTERACTIVE_UNLOCK_LOGON *)raw;
        logon->Logon.MessageType = scenario == CPUS_UNLOCK_WORKSTATION ? KerbWorkstationUnlockLogon : KerbInteractiveLogon;
        UNICODE_STRING *slots[3] = {(UNICODE_STRING *)&logon->Logon.LogonDomainName, (UNICODE_STRING *)&logon->Logon.UserName,
                                    (UNICODE_STRING *)&logon->Logon.Password};
        BYTE *at = raw + sizeof(KERB_INTERACTIVE_UNLOCK_LOGON);
        for (int i = 0; i < 3; i++) {
            USHORT bytes = (USHORT)(parts[i]->size() * sizeof(wchar_t));
            memcpy(at, parts[i]->data(), bytes);
            slots[i]->Length = slots[i]->MaximumLength = bytes;
            slots[i]->Buffer = (PWSTR)(at - raw);
            at += bytes;
        }
        HANDLE lsa = NULL;
        ULONG package = 0;
        LSA_STRING name = {9, 10, (PCHAR) "Negotiate"};
        NTSTATUS status_ = LsaConnectUntrusted(&lsa);
        if (status_ == 0) {
            status_ = LsaLookupAuthenticationPackage(lsa, &name, &package);
            LsaDeregisterLogonProcess(lsa);
        }
        if (status_ != 0) { SecureZeroMemory(raw, size); CoTaskMemFree(raw); return HRESULT_FROM_NT(status_); }
        out->rgbSerialization = raw;
        out->cbSerialization = size;
        out->ulAuthenticationPackage = package;
        out->clsidCredentialProvider = CLSID_LoviSignin;
        return S_OK;
    }

    IFACEMETHODIMP ReportResult(NTSTATUS result, NTSTATUS, LPWSTR *text, CREDENTIAL_PROVIDER_STATUS_ICON *icon) {
        *text = NULL;
        *icon = CPSI_NONE;
        if (result < 0) {
            status = L"Пароль не подошёл: обнови его в LOVI";
            SHStrDupW(status.c_str(), text);
            *icon = CPSI_ERROR;
            if (events) events->SetFieldString(this, STATUS, status.c_str());
        }
        return S_OK;
    }
};

class Provider : public ICredentialProvider {
public:
    LONG refs = 1;
    Credential *credential = NULL;

    Provider() { InterlockedIncrement(&g_refs); }
    ~Provider() {
        if (credential) { credential->finish(); credential->Release(); }
        InterlockedDecrement(&g_refs);
    }
    IFACEMETHODIMP QueryInterface(REFIID riid, void **out) {
        if (riid == IID_IUnknown || riid == IID_ICredentialProvider) {
            *out = static_cast<ICredentialProvider *>(this);
            AddRef();
            return S_OK;
        }
        *out = NULL;
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&refs); }
    IFACEMETHODIMP_(ULONG) Release() {
        LONG left = InterlockedDecrement(&refs);
        if (!left) delete this;
        return left;
    }
    IFACEMETHODIMP SetUsageScenario(CREDENTIAL_PROVIDER_USAGE_SCENARIO scenario, DWORD) {
        // только вход и разблокировка: в запросы прав администратора и прочие окна не лезем
        if (scenario != CPUS_LOGON && scenario != CPUS_UNLOCK_WORKSTATION) return E_NOTIMPL;
        if (setting(L"Helper").empty() || setting(L"Sid").empty()) return E_NOTIMPL;
        if (!credential) credential = new (std::nothrow) Credential(scenario);
        return credential ? S_OK : E_OUTOFMEMORY;
    }
    IFACEMETHODIMP SetSerialization(const CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION *) { return E_NOTIMPL; }
    IFACEMETHODIMP Advise(ICredentialProviderEvents *events, UINT_PTR context) {
        if (credential) {
            if (credential->parent) credential->parent->Release();
            credential->parent = events;
            if (events) events->AddRef();
            credential->context = context;
        }
        return S_OK;
    }
    IFACEMETHODIMP UnAdvise() {
        if (credential && credential->parent) { credential->parent->Release(); credential->parent = NULL; }
        return S_OK;
    }
    IFACEMETHODIMP GetFieldDescriptorCount(DWORD *count) { *count = FIELDS; return S_OK; }
    IFACEMETHODIMP GetFieldDescriptorAt(DWORD index, CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR **out) {
        if (index >= FIELDS) return E_INVALIDARG;
        CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR *made =
            (CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR *)CoTaskMemAlloc(sizeof(CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR));
        if (!made) return E_OUTOFMEMORY;
        *made = DESCRIPTORS[index];
        HRESULT hr = SHStrDupW(DESCRIPTORS[index].pszLabel, &made->pszLabel);
        if (FAILED(hr)) { CoTaskMemFree(made); return hr; }
        *out = made;
        return S_OK;
    }
    IFACEMETHODIMP GetCredentialCount(DWORD *count, DWORD *chosen, BOOL *autoLogon) {
        *count = credential ? 1 : 0;
        *chosen = credential ? 0 : CREDENTIAL_PROVIDER_NO_DEFAULT;
        *autoLogon = credential && credential->ready;
        return S_OK;
    }
    IFACEMETHODIMP GetCredentialAt(DWORD index, ICredentialProviderCredential **out) {
        if (index || !credential) return E_INVALIDARG;
        return credential->QueryInterface(IID_ICredentialProviderCredential, (void **)out);
    }
};

class Factory : public IClassFactory {
    LONG refs = 1;

public:
    IFACEMETHODIMP QueryInterface(REFIID riid, void **out) {
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *out = static_cast<IClassFactory *>(this);
            AddRef();
            return S_OK;
        }
        *out = NULL;
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&refs); }
    IFACEMETHODIMP_(ULONG) Release() {
        LONG left = InterlockedDecrement(&refs);
        if (!left) delete this;
        return left;
    }
    IFACEMETHODIMP CreateInstance(IUnknown *outer, REFIID riid, void **out) {
        if (outer) return CLASS_E_NOAGGREGATION;
        Provider *made = new (std::nothrow) Provider();
        if (!made) return E_OUTOFMEMORY;
        HRESULT hr = made->QueryInterface(riid, out);
        made->Release();
        return hr;
    }
    IFACEMETHODIMP LockServer(BOOL on) {
        if (on) InterlockedIncrement(&g_refs);
        else InterlockedDecrement(&g_refs);
        return S_OK;
    }
};

extern "C" HRESULT WINAPI DllGetClassObject(REFCLSID clsid, REFIID riid, void **out) {
    *out = NULL;
    if (clsid != CLSID_LoviSignin) return CLASS_E_CLASSNOTAVAILABLE;
    Factory *factory = new (std::nothrow) Factory();
    if (!factory) return E_OUTOFMEMORY;
    HRESULT hr = factory->QueryInterface(riid, out);
    factory->Release();
    return hr;
}
extern "C" HRESULT WINAPI DllCanUnloadNow() { return g_refs > 0 ? S_FALSE : S_OK; }
extern "C" BOOL WINAPI DllMain(HINSTANCE dll, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) { g_dll = dll; DisableThreadLibraryCalls(dll); }
    return TRUE;
}
