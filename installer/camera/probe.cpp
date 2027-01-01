// Проверка камеры без Windows (под wine): кладём кадр в общую память, строим обычный граф DirectShow
// «камера → захват кадра → пустой выход» и смотрим, что пришло. Запуск: probe.exe lovicam64.dll [--register]
#include <windows.h>
#include <dshow.h>
#include <stdio.h>
#include "shared.h"

static const GUID CLSID_LoviCam = {0x7c1e5b0a, 0x3c0e, 0x4d5b, {0x9e, 0x57, 0x1a, 0x0b, 0x7f, 0x2c, 0x9d, 0x41}};
static const GUID CLSID_Grabber = {0xc1f400a0, 0x3f08, 0x11d3, {0x9f, 0x0b, 0x00, 0x60, 0x08, 0x03, 0x9e, 0x37}};
static const GUID CLSID_Null = {0xc1f400a4, 0x3f08, 0x11d3, {0x9f, 0x0b, 0x00, 0x60, 0x08, 0x03, 0x9e, 0x37}};
static const GUID IID_Grabber = {0x6b652fff, 0x11fe, 0x4fce, {0x92, 0xad, 0x02, 0x66, 0xb5, 0xd7, 0xc7, 0x8f}};
static const GUID SUB_YUY2 = {0x32595559, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};

struct ISampleGrabber : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE SetOneShot(BOOL) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetMediaType(const AM_MEDIA_TYPE *) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetConnectedMediaType(AM_MEDIA_TYPE *) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetBufferSamples(BOOL) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetCurrentBuffer(long *, long *) = 0;
    virtual HRESULT STDMETHODCALLTYPE GetCurrentSample(IMediaSample **) = 0;
    virtual HRESULT STDMETHODCALLTYPE SetCallback(IUnknown *, long) = 0;
};

#define OK(call) do { HRESULT hr_ = (call); if (FAILED(hr_)) { printf("FAIL line %d: 0x%08lx\n", __LINE__, (unsigned long)hr_); return 1; } } while (0)

static IPin *pin_of(IBaseFilter *f, PIN_DIRECTION want) {
    IEnumPins *pins = NULL; IPin *pin = NULL;
    if (FAILED(f->EnumPins(&pins))) return NULL;
    while (pins->Next(1, &pin, NULL) == S_OK) {
        PIN_DIRECTION dir; pin->QueryDirection(&dir);
        if (dir == want) break;
        pin->Release(); pin = NULL;
    }
    pins->Release();
    return pin;
}

int main(int argc, char **argv) {
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    HMODULE dll = LoadLibraryA(argc > 1 ? argv[1] : "lovicam64.dll");
    if (!dll) { printf("FAIL: no dll %lu\n", GetLastError()); return 1; }
    typedef HRESULT (WINAPI *Get)(REFCLSID, REFIID, void **);
    Get get = (Get)(void *)GetProcAddress(dll, "DllGetClassObject");
    if (!get) { printf("FAIL: no export\n"); return 1; }

    // кадр 320x240: слева красное, справа синее
    HANDLE map = CreateFileMappingW(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, CAM_SIZE, CAM_NAME);
    BYTE *view = (BYTE *)MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, 0);
    CamHead *head = (CamHead *)view;
    for (int y = 0; y < 240; y++)
        for (int x = 0; x < 320; x++) {
            BYTE *p = view + 32 + (y * 320 + x) * 3;
            p[0] = x < 160 ? 0 : 255; p[1] = y < 40 ? 255 : 0; p[2] = x < 160 ? 255 : 0;
        }
    head->magic = CAM_MAGIC; head->width = 320; head->height = 240; head->seq = 2; head->tick = GetTickCount();

    const char *names[] = {"rgb24", "yuy2"};
    for (int pass = 0; pass < 2; pass++) {
        IClassFactory *factory = NULL; IBaseFilter *camera = NULL, *grab = NULL, *null = NULL;
        IGraphBuilder *graph = NULL; ISampleGrabber *grabber = NULL; IMediaControl *control = NULL;
        OK(get(CLSID_LoviCam, IID_IClassFactory, (void **)&factory));
        OK(factory->CreateInstance(NULL, IID_IBaseFilter, (void **)&camera));
        OK(CoCreateInstance(CLSID_FilterGraph, NULL, CLSCTX_INPROC_SERVER, IID_IGraphBuilder, (void **)&graph));
        OK(CoCreateInstance(CLSID_Grabber, NULL, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void **)&grab));
        OK(CoCreateInstance(CLSID_Null, NULL, CLSCTX_INPROC_SERVER, IID_IBaseFilter, (void **)&null));
        OK(grab->QueryInterface(IID_Grabber, (void **)&grabber));
        AM_MEDIA_TYPE want; ZeroMemory(&want, sizeof(want));
        want.majortype = MEDIATYPE_Video; want.subtype = pass ? SUB_YUY2 : MEDIASUBTYPE_RGB24;
        OK(grabber->SetMediaType(&want));
        OK(grabber->SetBufferSamples(TRUE));
        OK(graph->AddFilter(camera, L"cam"));
        OK(graph->AddFilter(grab, L"grab"));
        OK(graph->AddFilter(null, L"null"));
        OK(graph->ConnectDirect(pin_of(camera, PINDIR_OUTPUT), pin_of(grab, PINDIR_INPUT), NULL));
        OK(graph->ConnectDirect(pin_of(grab, PINDIR_OUTPUT), pin_of(null, PINDIR_INPUT), NULL));
        AM_MEDIA_TYPE got; OK(grabber->GetConnectedMediaType(&got));
        BITMAPINFOHEADER b = ((VIDEOINFOHEADER *)got.pbFormat)->bmiHeader;
        OK(graph->QueryInterface(IID_IMediaControl, (void **)&control));
        OK(control->Run());
        Sleep(500);
        long size = 0;
        OK(grabber->GetCurrentBuffer(&size, NULL));
        BYTE *data = (BYTE *)malloc(size);
        OK(grabber->GetCurrentBuffer(&size, (long *)data));
        int w = b.biWidth, h = b.biHeight;
        // кадр 4:3 в окне 16:9: поля по бокам, красное слева от середины, синее справа, зелёная полоса сверху
        int xs[5] = {20, w / 2 - 200, w / 2 + 200, w / 2 - 200, w - 20}, ys[5] = {h / 2, h / 2, h / 2, 30, h / 2};
        printf("%s %dx%d size=%ld", names[pass], w, h, size);
        for (int i = 0; i < 5; i++) {
            if (pass) { const BYTE *p = data + (size_t)ys[i] * w * 2 + (xs[i] & ~1) * 2; printf(" [%d %d %d]", p[0], p[1], p[3]); }
            else { const BYTE *p = data + (size_t)(h - 1 - ys[i]) * w * 3 + xs[i] * 3; printf(" [%d %d %d]", p[2], p[1], p[0]); }
        }
        printf("\n");
        head->tick = GetTickCount() - 10000; head->seq += 2;               // LOVI замолчала — должна появиться заставка
        Sleep(300);
        OK(grabber->GetCurrentBuffer(&size, (long *)data));
        if (!pass) { const BYTE *p = data + (size_t)(h / 2) * w * 3 + 20 * 3; printf("idle [%d %d %d]\n", p[2], p[1], p[0]); }
        head->tick = GetTickCount();
        OK(control->Stop());
        free(data);
        control->Release(); grabber->Release(); graph->Release(); grab->Release(); null->Release(); camera->Release(); factory->Release();
    }
    printf("done\n");
    return 0;
}
