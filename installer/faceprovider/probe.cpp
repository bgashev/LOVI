// Проверка собранного модуля без экрана блокировки: создаётся, отдаёт поля и не лезет в чужие окна.
#include <initguid.h>
#include <windows.h>
#include <credentialprovider.h>
#include <stdio.h>
DEFINE_GUID(CLSID_LoviSignin, 0x7c1b6a52, 0x3e0d, 0x4b8e, 0x9c, 0x4a, 0x1f, 0x6c, 0x2d, 0x7a, 0x9e, 0x31);
typedef HRESULT(WINAPI *Get)(REFCLSID, REFIID, void **);
int wmain(int argc, wchar_t **argv) {
    CoInitialize(NULL);
    HMODULE dll = LoadLibraryW(argv[1]);
    if (!dll) { printf("load %lu\n", GetLastError()); return 1; }
    Get get = (Get)(void *)GetProcAddress(dll, "DllGetClassObject");
    IClassFactory *factory = NULL;
    ICredentialProvider *provider = NULL;
    if (!get || FAILED(get(CLSID_LoviSignin, IID_IClassFactory, (void **)&factory))) return 2;
    if (FAILED(factory->CreateInstance(NULL, IID_ICredentialProvider, (void **)&provider))) return 3;
    DWORD fields = 0;
    provider->GetFieldDescriptorCount(&fields);
    printf("fields %lu\n", fields);
    printf("credui %08lx\n", (unsigned long)provider->SetUsageScenario(CPUS_CREDUI, 0));
    HRESULT unlock = provider->SetUsageScenario(CPUS_UNLOCK_WORKSTATION, 0);
    DWORD count = 9, chosen = 0;
    BOOL automatic = TRUE;
    provider->GetCredentialCount(&count, &chosen, &automatic);
    printf("unlock %08lx count %lu auto %d\n", (unsigned long)unlock, count, automatic);
    if (count) {
        ICredentialProviderCredential *tile = NULL;
        provider->GetCredentialAt(0, &tile);
        HBITMAP picture = NULL;
        tile->GetBitmapValue(0, &picture);
        LPWSTR words = NULL;
        tile->GetStringValue(2, &words);
        printf("picture %d words %d\n", picture != NULL, words ? lstrlenW(words) : 0);
        tile->Release();
    }
    provider->Release();
    factory->Release();
    return 0;
}
