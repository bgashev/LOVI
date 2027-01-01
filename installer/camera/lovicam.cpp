// LOVI Camera: веб-камера DirectShow. Кадры кладёт LOVI в общую память, а программы (Zoom, браузеры, OBS, Discord)
// берут их отсюда, как у обычной камеры. Обычная библиотека пользователя: без драйвера ядра и без прав администратора.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <dshow.h>
#include <dvdmedia.h>
#include <stdint.h>
#include <string.h>
#include <new>

#include "shared.h"

// {7C1E5B0A-3C0E-4D5B-9E57-1A0B7F2C9D41}
static const GUID CLSID_LoviCam = {0x7c1e5b0a, 0x3c0e, 0x4d5b, {0x9e, 0x57, 0x1a, 0x0b, 0x7f, 0x2c, 0x9d, 0x41}};
static const GUID PROPSET_Pin = {0x9b00f101, 0x1567, 0x11d1, {0xb3, 0xf1, 0x00, 0xaa, 0x00, 0x37, 0x61, 0xc5}};      // AMPROPSETID_Pin
static const GUID CATEGORY_Capture = {0xfb6c4281, 0x0353, 0x11d1, {0x90, 0x5f, 0x00, 0x00, 0xc0, 0xcc, 0x16, 0xba}}; // PIN_CATEGORY_CAPTURE
static const GUID SUB_YUY2 = {0x32595559, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};

static LONG live_objects = 0;

struct Mode { int w, h; bool yuy2; };
static const Mode MODES[] = {{1280, 720, true}, {1280, 720, false}, {1920, 1080, true}, {1920, 1080, false}, {640, 480, true}, {640, 480, false}, {640, 360, true}};
static const int MODE_COUNT = sizeof(MODES) / sizeof(MODES[0]);
static const REFERENCE_TIME FRAME_TIME = 10000000 / 30;

static DWORD bytes_of(const Mode &m) { return (DWORD)m.w * m.h * (m.yuy2 ? 2 : 3); }

static void free_type(AM_MEDIA_TYPE &mt) {
    if (mt.cbFormat) CoTaskMemFree(mt.pbFormat);
    if (mt.pUnk) mt.pUnk->Release();
    mt.cbFormat = 0; mt.pbFormat = NULL; mt.pUnk = NULL;
}

static HRESULT copy_type(AM_MEDIA_TYPE &to, const AM_MEDIA_TYPE &from) {
    to = from;
    if (from.cbFormat) {
        to.pbFormat = (BYTE *)CoTaskMemAlloc(from.cbFormat);
        if (!to.pbFormat) { to.cbFormat = 0; return E_OUTOFMEMORY; }
        memcpy(to.pbFormat, from.pbFormat, from.cbFormat);
    }
    if (to.pUnk) to.pUnk->AddRef();
    return S_OK;
}

static HRESULT make_type(const Mode &m, AM_MEDIA_TYPE &mt) {
    ZeroMemory(&mt, sizeof(mt));
    VIDEOINFOHEADER *v = (VIDEOINFOHEADER *)CoTaskMemAlloc(sizeof(VIDEOINFOHEADER));
    if (!v) return E_OUTOFMEMORY;
    ZeroMemory(v, sizeof(*v));
    v->AvgTimePerFrame = FRAME_TIME;
    v->dwBitRate = bytes_of(m) * 8 * 30;
    v->bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    v->bmiHeader.biWidth = m.w;
    v->bmiHeader.biHeight = m.h;                              // RGB лежит снизу вверх, как принято в Windows
    v->bmiHeader.biPlanes = 1;
    v->bmiHeader.biBitCount = m.yuy2 ? 16 : 24;
    v->bmiHeader.biCompression = m.yuy2 ? MAKEFOURCC('Y', 'U', 'Y', '2') : BI_RGB;
    v->bmiHeader.biSizeImage = bytes_of(m);
    mt.majortype = MEDIATYPE_Video;
    mt.subtype = m.yuy2 ? SUB_YUY2 : MEDIASUBTYPE_RGB24;
    mt.formattype = FORMAT_VideoInfo;
    mt.bFixedSizeSamples = TRUE;
    mt.lSampleSize = bytes_of(m);
    mt.cbFormat = sizeof(VIDEOINFOHEADER);
    mt.pbFormat = (BYTE *)v;
    return S_OK;
}

// Какой из наших режимов просят; -1 — такого не умеем
static int mode_of(const AM_MEDIA_TYPE *mt) {
    if (!mt || mt->majortype != MEDIATYPE_Video || mt->formattype != FORMAT_VideoInfo || mt->cbFormat < sizeof(VIDEOINFOHEADER) || !mt->pbFormat) return -1;
    const BITMAPINFOHEADER &b = ((VIDEOINFOHEADER *)mt->pbFormat)->bmiHeader;
    bool yuy2 = mt->subtype == SUB_YUY2;
    if (!yuy2 && mt->subtype != MEDIASUBTYPE_RGB24) return -1;
    for (int i = 0; i < MODE_COUNT; i++)
        if (MODES[i].w == b.biWidth && MODES[i].h == b.biHeight && MODES[i].yuy2 == yuy2) return i;
    return -1;
}

class Filter;



class TypeEnum : public IEnumMediaTypes {
    LONG refs; int at, first;
public:
    TypeEnum(int first_mode, int start = 0) : refs(1), at(start), first(first_mode) { InterlockedIncrement(&live_objects); }
    virtual ~TypeEnum() { InterlockedDecrement(&live_objects); }
    STDMETHODIMP QueryInterface(REFIID id, void **out) override {
        if (id == IID_IUnknown || id == IID_IEnumMediaTypes) { *out = this; AddRef(); return S_OK; }
        *out = NULL; return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&refs); }
    STDMETHODIMP_(ULONG) Release() override { LONG n = InterlockedDecrement(&refs); if (!n) delete this; return n; }
    // выбранный режим (SetFormat) идёт первым, остальные следом
    STDMETHODIMP Next(ULONG count, AM_MEDIA_TYPE **out, ULONG *done) override {
        ULONG n = 0;
        while (n < count && at < MODE_COUNT) {
            int index = first < 0 ? at : at == 0 ? first : at <= first ? at - 1 : at;
            AM_MEDIA_TYPE *mt = (AM_MEDIA_TYPE *)CoTaskMemAlloc(sizeof(AM_MEDIA_TYPE));
            if (!mt || FAILED(make_type(MODES[index], *mt))) { if (mt) CoTaskMemFree(mt); break; }
            out[n++] = mt; at++;
        }
        if (done) *done = n;
        return n == count ? S_OK : S_FALSE;
    }
    STDMETHODIMP Skip(ULONG n) override { at += n; return at <= MODE_COUNT ? S_OK : S_FALSE; }
    STDMETHODIMP Reset() override { at = 0; return S_OK; }
    STDMETHODIMP Clone(IEnumMediaTypes **out) override { *out = new (std::nothrow) TypeEnum(first, at); return *out ? S_OK : E_OUTOFMEMORY; }
};

class Pin : public IPin, public IAMStreamConfig, public IKsPropertySet, public IQualityControl {
public:
    Filter *filter;
    IPin *peer = NULL;
    IMemInputPin *input = NULL;
    IMemAllocator *allocator = NULL;
    AM_MEDIA_TYPE type;
    int mode = -1, wanted = -1;
    HANDLE thread = NULL, quit = NULL;

    explicit Pin(Filter *f) : filter(f) { ZeroMemory(&type, sizeof(type)); quit = CreateEventW(NULL, TRUE, FALSE, NULL); }
    virtual ~Pin() { stop(); drop(); if (quit) CloseHandle(quit); }

    STDMETHODIMP QueryInterface(REFIID id, void **out) override;
    STDMETHODIMP_(ULONG) AddRef() override;
    STDMETHODIMP_(ULONG) Release() override;

    void drop() {
        if (input) { input->Release(); input = NULL; }
        if (allocator) { allocator->Release(); allocator = NULL; }
        if (peer) { peer->Release(); peer = NULL; }
        free_type(type);
        mode = -1;
    }

    HRESULT try_mode(IPin *to, const AM_MEDIA_TYPE &mt, int index) {
        HRESULT hr = to->ReceiveConnection(this, &mt);
        if (FAILED(hr)) return hr;
        IMemInputPin *in = NULL;
        IMemAllocator *alloc = NULL;
        hr = to->QueryInterface(IID_IMemInputPin, (void **)&in);
        if (SUCCEEDED(hr)) {
            ALLOCATOR_PROPERTIES want = {4, (long)bytes_of(MODES[index]), 1, 0}, got = {0, 0, 0, 0};
            ALLOCATOR_PROPERTIES asked = {0, 0, 0, 0};
            if (SUCCEEDED(in->GetAllocatorRequirements(&asked)) && asked.cbAlign > 1) want.cbAlign = asked.cbAlign;
            hr = in->GetAllocator(&alloc);                                       // сначала память получателя
            if (SUCCEEDED(hr)) hr = alloc->SetProperties(&want, &got);
            if (SUCCEEDED(hr) && got.cbBuffer >= want.cbBuffer) hr = in->NotifyAllocator(alloc, FALSE);
            else if (SUCCEEDED(hr)) hr = E_FAIL;
            if (FAILED(hr)) {                                                    // не дал — берём свою
                if (alloc) { alloc->Release(); alloc = NULL; }
                hr = CoCreateInstance(CLSID_MemoryAllocator, NULL, CLSCTX_INPROC_SERVER, IID_IMemAllocator, (void **)&alloc);
                if (SUCCEEDED(hr)) hr = alloc->SetProperties(&want, &got);
                if (SUCCEEDED(hr)) hr = in->NotifyAllocator(alloc, FALSE);
            }
        }
        if (SUCCEEDED(hr)) hr = copy_type(type, mt);
        if (FAILED(hr)) {
            if (alloc) alloc->Release();
            if (in) in->Release();
            to->Disconnect();
            return hr;
        }
        input = in; allocator = alloc; peer = to; peer->AddRef(); mode = index;
        return S_OK;
    }

    // IPin
    STDMETHODIMP Connect(IPin *to, const AM_MEDIA_TYPE *pmt) override;
    STDMETHODIMP ReceiveConnection(IPin *, const AM_MEDIA_TYPE *) override { return E_UNEXPECTED; }   // мы только отдаём
    STDMETHODIMP Disconnect() override;
    STDMETHODIMP ConnectedTo(IPin **out) override { if (!peer) { *out = NULL; return VFW_E_NOT_CONNECTED; } *out = peer; peer->AddRef(); return S_OK; }
    STDMETHODIMP ConnectionMediaType(AM_MEDIA_TYPE *mt) override { if (!peer) { ZeroMemory(mt, sizeof(*mt)); return VFW_E_NOT_CONNECTED; } return copy_type(*mt, type); }
    STDMETHODIMP QueryPinInfo(PIN_INFO *info) override;
    STDMETHODIMP QueryDirection(PIN_DIRECTION *dir) override { *dir = PINDIR_OUTPUT; return S_OK; }
    STDMETHODIMP QueryId(LPWSTR *id) override {
        *id = (LPWSTR)CoTaskMemAlloc(16);
        if (!*id) return E_OUTOFMEMORY;
        memcpy(*id, L"Video", 12);
        return S_OK;
    }
    STDMETHODIMP QueryAccept(const AM_MEDIA_TYPE *mt) override { return mode_of(mt) >= 0 ? S_OK : S_FALSE; }
    STDMETHODIMP EnumMediaTypes(IEnumMediaTypes **out) override { *out = new (std::nothrow) TypeEnum(wanted); return *out ? S_OK : E_OUTOFMEMORY; }
    STDMETHODIMP QueryInternalConnections(IPin **, ULONG *) override { return E_NOTIMPL; }
    STDMETHODIMP EndOfStream() override { return E_UNEXPECTED; }
    STDMETHODIMP BeginFlush() override { return E_UNEXPECTED; }
    STDMETHODIMP EndFlush() override { return E_UNEXPECTED; }
    STDMETHODIMP NewSegment(REFERENCE_TIME, REFERENCE_TIME, double) override { return S_OK; }

    // IAMStreamConfig
    STDMETHODIMP SetFormat(AM_MEDIA_TYPE *mt) override {
        if (!mt) { wanted = -1; return S_OK; }
        int index = mode_of(mt);
        if (index < 0) return VFW_E_INVALIDMEDIATYPE;
        wanted = index;
        return S_OK;
    }
    STDMETHODIMP GetFormat(AM_MEDIA_TYPE **out) override {
        *out = (AM_MEDIA_TYPE *)CoTaskMemAlloc(sizeof(AM_MEDIA_TYPE));
        if (!*out) return E_OUTOFMEMORY;
        HRESULT hr = peer ? copy_type(**out, type) : make_type(MODES[wanted < 0 ? 0 : wanted], **out);
        if (FAILED(hr)) { CoTaskMemFree(*out); *out = NULL; }
        return hr;
    }
    STDMETHODIMP GetNumberOfCapabilities(int *count, int *size) override { *count = MODE_COUNT; *size = sizeof(VIDEO_STREAM_CONFIG_CAPS); return S_OK; }
    STDMETHODIMP GetStreamCaps(int i, AM_MEDIA_TYPE **out, BYTE *caps) override {
        if (i < 0) return E_INVALIDARG;
        if (i >= MODE_COUNT) return S_FALSE;
        *out = (AM_MEDIA_TYPE *)CoTaskMemAlloc(sizeof(AM_MEDIA_TYPE));
        if (!*out || FAILED(make_type(MODES[i], **out))) return E_OUTOFMEMORY;
        VIDEO_STREAM_CONFIG_CAPS *c = (VIDEO_STREAM_CONFIG_CAPS *)caps;
        ZeroMemory(c, sizeof(*c));
        c->guid = FORMAT_VideoInfo;
        SIZE size = {MODES[i].w, MODES[i].h};
        c->InputSize = c->MinCroppingSize = c->MaxCroppingSize = c->MinOutputSize = c->MaxOutputSize = size;
        c->MinFrameInterval = c->MaxFrameInterval = FRAME_TIME;
        c->MinBitsPerSecond = c->MaxBitsPerSecond = bytes_of(MODES[i]) * 8 * 30;
        return S_OK;
    }

    // IKsPropertySet: программы так узнают, что это выход «захват»
    STDMETHODIMP Set(REFGUID, DWORD, LPVOID, DWORD, LPVOID, DWORD) override { return E_NOTIMPL; }
    STDMETHODIMP Get(REFGUID set, DWORD id, LPVOID, DWORD, LPVOID data, DWORD size, DWORD *returned) override {
        if (set != PROPSET_Pin) return E_PROP_SET_UNSUPPORTED;
        if (id != 0) return E_PROP_ID_UNSUPPORTED;
        if (returned) *returned = sizeof(GUID);
        if (!data) return returned ? S_OK : E_POINTER;
        if (size < sizeof(GUID)) return E_UNEXPECTED;
        *(GUID *)data = CATEGORY_Capture;
        return S_OK;
    }
    STDMETHODIMP QuerySupported(REFGUID set, DWORD id, DWORD *support) override {
        if (set != PROPSET_Pin) return E_PROP_SET_UNSUPPORTED;
        if (id != 0) return E_PROP_ID_UNSUPPORTED;
        if (support) *support = KSPROPERTY_SUPPORT_GET;
        return S_OK;
    }

    // IQualityControl: получатель жалуется, что не успевает, а мы и так шлём 30 кадров
    STDMETHODIMP Notify(IBaseFilter *, Quality) override { return S_OK; }
    STDMETHODIMP SetSink(IQualityControl *) override { return S_OK; }

    void start();
    void stop() {
        if (!thread) return;
        SetEvent(quit);
        if (allocator) allocator->Decommit();          // поток мог ждать свободный буфер
        WaitForSingleObject(thread, INFINITE);
        CloseHandle(thread);
        thread = NULL;
        ResetEvent(quit);
    }
    void run();
};

class PinEnum : public IEnumPins {
    LONG refs; int at; Pin *pin;
public:
    PinEnum(Pin *p, int start = 0) : refs(1), at(start), pin(p) { pin->AddRef(); }
    virtual ~PinEnum() { pin->Release(); }
    STDMETHODIMP QueryInterface(REFIID id, void **out) override {
        if (id == IID_IUnknown || id == IID_IEnumPins) { *out = this; AddRef(); return S_OK; }
        *out = NULL; return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&refs); }
    STDMETHODIMP_(ULONG) Release() override { LONG n = InterlockedDecrement(&refs); if (!n) delete this; return n; }
    STDMETHODIMP Next(ULONG count, IPin **out, ULONG *done) override {
        ULONG n = 0;
        if (count && at == 0) { out[0] = pin; pin->AddRef(); n = 1; at = 1; }
        if (done) *done = n;
        return n == count ? S_OK : S_FALSE;
    }
    STDMETHODIMP Skip(ULONG n) override { at += n; return at <= 1 ? S_OK : S_FALSE; }
    STDMETHODIMP Reset() override { at = 0; return S_OK; }
    STDMETHODIMP Clone(IEnumPins **out) override { *out = new (std::nothrow) PinEnum(pin, at); return *out ? S_OK : E_OUTOFMEMORY; }
};

class Filter : public IBaseFilter, public IAMFilterMiscFlags {
    LONG refs = 1;
public:
    FILTER_STATE state = State_Stopped;
    IFilterGraph *graph = NULL;
    IReferenceClock *clock = NULL;
    REFERENCE_TIME started = 0;
    WCHAR name[128];
    Pin pin;

    Filter() : pin(this) { name[0] = 0; InterlockedIncrement(&live_objects); }
    virtual ~Filter() { pin.stop(); pin.drop(); if (clock) clock->Release(); InterlockedDecrement(&live_objects); }

    STDMETHODIMP QueryInterface(REFIID id, void **out) override {
        if (id == IID_IUnknown || id == IID_IPersist || id == IID_IMediaFilter || id == IID_IBaseFilter) *out = static_cast<IBaseFilter *>(this);
        else if (id == IID_IAMFilterMiscFlags) *out = static_cast<IAMFilterMiscFlags *>(this);
        else if (id == IID_IAMStreamConfig) *out = static_cast<IAMStreamConfig *>(&pin);
        else if (id == IID_IKsPropertySet) *out = static_cast<IKsPropertySet *>(&pin);
        else { *out = NULL; return E_NOINTERFACE; }
        AddRef();
        return S_OK;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&refs); }
    STDMETHODIMP_(ULONG) Release() override { LONG n = InterlockedDecrement(&refs); if (!n) delete this; return n; }
    STDMETHODIMP GetClassID(CLSID *id) override { *id = CLSID_LoviCam; return S_OK; }
    STDMETHODIMP_(ULONG) GetMiscFlags() override { return AM_FILTER_MISC_FLAGS_IS_SOURCE; }

    STDMETHODIMP Stop() override { pin.stop(); state = State_Stopped; return S_OK; }
    STDMETHODIMP Pause() override { if (state == State_Stopped) { state = State_Paused; pin.start(); } else state = State_Paused; return S_OK; }
    STDMETHODIMP Run(REFERENCE_TIME start) override { started = start; if (state == State_Stopped) pin.start(); state = State_Running; return S_OK; }
    STDMETHODIMP GetState(DWORD, FILTER_STATE *out) override { *out = state; return state == State_Paused ? VFW_S_CANT_CUE : S_OK; }
    STDMETHODIMP SetSyncSource(IReferenceClock *c) override { if (c) c->AddRef(); if (clock) clock->Release(); clock = c; return S_OK; }
    STDMETHODIMP GetSyncSource(IReferenceClock **out) override { *out = clock; if (clock) clock->AddRef(); return S_OK; }

    STDMETHODIMP EnumPins(IEnumPins **out) override { *out = new (std::nothrow) PinEnum(&pin); return *out ? S_OK : E_OUTOFMEMORY; }
    STDMETHODIMP FindPin(LPCWSTR id, IPin **out) override {
        if (!lstrcmpW(id, L"Video")) { *out = &pin; pin.AddRef(); return S_OK; }
        *out = NULL; return VFW_E_NOT_FOUND;
    }
    STDMETHODIMP QueryFilterInfo(FILTER_INFO *info) override {
        lstrcpynW(info->achName, name, 128);
        info->pGraph = graph;
        if (graph) graph->AddRef();
        return S_OK;
    }
    STDMETHODIMP JoinFilterGraph(IFilterGraph *g, LPCWSTR n) override {
        graph = g;                                     // без AddRef, иначе граф и фильтр держали бы друг друга
        lstrcpynW(name, n ? n : L"", 128);
        return S_OK;
    }
    STDMETHODIMP QueryVendorInfo(LPWSTR *) override { return E_NOTIMPL; }
};

STDMETHODIMP Pin::QueryInterface(REFIID id, void **out) {
    if (id == IID_IUnknown || id == IID_IPin) *out = static_cast<IPin *>(this);
    else if (id == IID_IAMStreamConfig) *out = static_cast<IAMStreamConfig *>(this);
    else if (id == IID_IKsPropertySet) *out = static_cast<IKsPropertySet *>(this);
    else if (id == IID_IQualityControl) *out = static_cast<IQualityControl *>(this);
    else { *out = NULL; return E_NOINTERFACE; }
    AddRef();
    return S_OK;
}
STDMETHODIMP_(ULONG) Pin::AddRef() { return filter->AddRef(); }
STDMETHODIMP_(ULONG) Pin::Release() { return filter->Release(); }

STDMETHODIMP Pin::Connect(IPin *to, const AM_MEDIA_TYPE *pmt) {
    if (!to) return E_POINTER;
    if (peer) return VFW_E_ALREADY_CONNECTED;
    if (filter->state != State_Stopped) return VFW_E_NOT_STOPPED;
    for (int k = 0; k <= MODE_COUNT; k++) {
        int index = k == 0 ? (wanted < 0 ? 0 : wanted) : k - 1;
        AM_MEDIA_TYPE mt;
        if (FAILED(make_type(MODES[index], mt))) return E_OUTOFMEMORY;
        bool fits = !pmt || ((pmt->majortype == GUID_NULL || pmt->majortype == mt.majortype) && (pmt->subtype == GUID_NULL || pmt->subtype == mt.subtype)
                             && (pmt->formattype == GUID_NULL || mode_of(pmt) == index));
        HRESULT hr = fits ? try_mode(to, mt, index) : E_FAIL;
        free_type(mt);
        if (SUCCEEDED(hr)) return S_OK;
    }
    return VFW_E_NO_ACCEPTABLE_TYPES;
}

STDMETHODIMP Pin::Disconnect() {
    if (filter->state != State_Stopped) return VFW_E_NOT_STOPPED;
    if (!peer) return S_FALSE;
    drop();
    return S_OK;
}

STDMETHODIMP Pin::QueryPinInfo(PIN_INFO *info) {
    info->pFilter = filter;
    filter->AddRef();
    info->dir = PINDIR_OUTPUT;
    lstrcpynW(info->achName, L"Video", 128);
    return S_OK;
}

static DWORD WINAPI pump(LPVOID arg) {
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    ((Pin *)arg)->run();
    CoUninitialize();
    return 0;
}

void Pin::start() {
    if (thread || !input || !allocator) return;
    ResetEvent(quit);
    allocator->Commit();
    thread = CreateThread(NULL, 0, pump, this, 0, NULL);
}

void Pin::run() {
    Source source;
    const Mode m = MODES[mode];
    REFERENCE_TIME stamp = 0;
    DWORD next = GetTickCount();
    while (WaitForSingleObject(quit, 0) != WAIT_OBJECT_0) {
        if (filter->state == State_Running) {
            IMediaSample *sample = NULL;
            if (FAILED(allocator->GetBuffer(&sample, NULL, NULL, 0))) break;
            BYTE *out = NULL;
            if (SUCCEEDED(sample->GetPointer(&out)) && sample->GetSize() >= (long)bytes_of(m)) {
                source.draw(out, m.w, m.h, m.yuy2);
                REFERENCE_TIME end = stamp + FRAME_TIME;
                sample->SetActualDataLength(bytes_of(m));
                sample->SetTime(&stamp, &end);
                sample->SetSyncPoint(TRUE);
                stamp = end;
                input->Receive(sample);
            }
            sample->Release();
        }
        next += 33;
        long wait = (long)(next - GetTickCount());
        if (wait < 0 || wait > 100) { next = GetTickCount(); wait = 0; }
        if (WaitForSingleObject(quit, (DWORD)wait) == WAIT_OBJECT_0) break;
    }
}

class Factory : public IClassFactory {
public:
    STDMETHODIMP QueryInterface(REFIID id, void **out) override {
        if (id == IID_IUnknown || id == IID_IClassFactory) { *out = this; return S_OK; }
        *out = NULL; return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return 2; }
    STDMETHODIMP_(ULONG) Release() override { return 1; }
    STDMETHODIMP CreateInstance(IUnknown *outer, REFIID id, void **out) override {
        *out = NULL;
        if (outer) return CLASS_E_NOAGGREGATION;
        Filter *f = new (std::nothrow) Filter();
        if (!f) return E_OUTOFMEMORY;
        HRESULT hr = f->QueryInterface(id, out);
        f->Release();
        return hr;
    }
    STDMETHODIMP LockServer(BOOL lock) override { if (lock) InterlockedIncrement(&live_objects); else InterlockedDecrement(&live_objects); return S_OK; }
};

static Factory factory;

extern "C" __declspec(dllexport) HRESULT WINAPI DllGetClassObject(REFCLSID cls, REFIID id, void **out) {
    if (cls != CLSID_LoviCam) { *out = NULL; return CLASS_E_CLASSNOTAVAILABLE; }
    return factory.QueryInterface(id, out);
}
extern "C" __declspec(dllexport) HRESULT WINAPI DllCanUnloadNow() { return live_objects ? S_FALSE : S_OK; }
BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID) { if (why == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(h); return TRUE; }
