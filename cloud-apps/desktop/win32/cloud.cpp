#include <windows.h>
#include <shellapi.h>
#include <wrl.h>
#include <string>
#include <WebView2.h>
using namespace Microsoft::WRL;
#include "reader.h"
static ComPtr<ICoreWebView2Controller> control;
static std::wstring target;
static void resize(HWND h) {
    RECT r; GetClientRect(h,&r);
    if(control)control->put_Bounds(r);
}
static LRESULT CALLBACK proc(HWND h,UINT m,WPARAM w,LPARAM l){
    if(m==WM_SIZE)resize(h);
    if(m==WM_DESTROY){PostQuitMessage(0);return 0;}
    return DefWindowProc(h,m,w,l);
}
int WINAPI wWinMain(HINSTANCE instance,HINSTANCE,LPWSTR,int){
    int argc; LPWSTR* argv=CommandLineToArgvW(GetCommandLineW(),&argc);
    if(argc!=2)return 1;
    target=argv[1];LocalFree(argv);
    if(target.find(L"http://127.0.0.1:")!=0)return 1;
    CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    WNDCLASS c={}; c.hInstance=instance;c.lpfnWndProc=proc;c.lpszClassName=L"MangaCloud";
    c.hCursor=LoadCursor(nullptr,IDC_ARROW);RegisterClass(&c);
    HWND h=CreateWindow(c.lpszClassName,L"Manga Cloud",WS_OVERLAPPEDWINDOW,
        CW_USEDEFAULT,CW_USEDEFAULT,1200,820,nullptr,nullptr,instance,nullptr);
    ShowWindow(h,SW_SHOW);
    wchar_t path[MAX_PATH]={};
    GetEnvironmentVariable(L"LOCALAPPDATA",path,MAX_PATH);
    auto dir=std::wstring(path)+L"\\MangaCloud\\Browser";
    auto hr=CreateCoreWebView2EnvironmentWithOptions(nullptr,dir.c_str(),nullptr,
        Callback<ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler>(
        [h](HRESULT result,ICoreWebView2Environment* env)->HRESULT{
            if(FAILED(result)||!env){PostQuitMessage(1);return E_FAIL;}
            Reader::environment=env;
            return env->CreateCoreWebView2Controller(h,
                Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
                [h](HRESULT res,ICoreWebView2Controller* ctrl)->HRESULT{
                    if(FAILED(res)||!ctrl){PostQuitMessage(1);return E_FAIL;}
                    control=ctrl;resize(h);
                    ComPtr<ICoreWebView2> web;ctrl->get_CoreWebView2(&web);
                    EventRegistrationToken token={};
                    web->add_NewWindowRequested(Callback<ICoreWebView2NewWindowRequestedEventHandler>(
                        [h](ICoreWebView2*,ICoreWebView2NewWindowRequestedEventArgs* args)->HRESULT{
                            BOOL user=FALSE;
                            args->get_IsUserInitiated(&user);
                            LPWSTR raw=nullptr;
                            args->get_Uri(&raw);
                            constexpr auto device=L"https://github.com/login/device";
                            bool approved=user && raw && wcscmp(raw,device)==0;
                            CoTaskMemFree(raw);
                            if(approved){
                                SHELLEXECUTEINFOW info={};
                                info.cbSize=sizeof(info);
                                info.fMask=SEE_MASK_NOASYNC|SEE_MASK_FLAG_NO_UI;
                                info.hwnd=h;info.lpVerb=L"open";info.lpFile=device;
                                info.nShow=SW_SHOWNORMAL;
                                // On association failure let WebView2 open its own window.
                                if(ShellExecuteExW(&info))args->put_Handled(TRUE);
                            }
                            return S_OK;
                        }).Get(),&token);
                    Reader::attach(h,web.Get(),target);
                    return web->Navigate(target.c_str());
                }).Get());
        }).Get());
    if(FAILED(hr))return 1;
    MSG msg={};while(GetMessage(&msg,nullptr,0,0)>0){TranslateMessage(&msg);if(msg.message==WM_KEYDOWN&&msg.wParam==VK_RETURN&&msg.hwnd==Reader::address)SendMessageW(Reader::window,WM_COMMAND,3,0);else DispatchMessage(&msg);}
    if(control)control->Close();
    return int(msg.wParam);
}
