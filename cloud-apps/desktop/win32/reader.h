#pragma once
#include "chapters.h"
#include "extract.h"
#pragma comment(lib,"gdi32.lib")

// A separate WebView2 controller keeps third-party pages out of the
// controller's document, even on sites that disallow embedding in frames.
namespace Reader {
static HWND window, address;
static ComPtr<ICoreWebView2Controller> controller;
static ComPtr<ICoreWebView2> page, launcher;
static ComPtr<ICoreWebView2Environment> environment;
static unsigned generation;
static std::wstring next;

static bool https(const std::wstring& url) {
    return url.size() > 8 && url.size() < 8192 && url.compare(0,8,L"https://")==0
        && url.find_first_of(L" \t\r\n\\")==std::wstring::npos;
}
static std::wstring message(ICoreWebView2WebMessageReceivedEventArgs* args) {
    LPWSTR text=nullptr;
    if(FAILED(args->TryGetWebMessageAsString(&text)) || !text) return {};
    std::wstring data(text);
    CoTaskMemFree(text);
    return data;
}
static std::wstring go=L"Go", capture=L"Start capture", extract=L"Extract";
static bool recording;
static HBRUSH background=CreateSolidBrush(RGB(17,19,29));
static HBRUSH field=CreateSolidBrush(RGB(37,40,53));
static HBRUSH accent=CreateSolidBrush(RGB(222,55,47));
static void loading(){
    SetWindowTextW(window,L"Manga Cloud - Loading...");
    SetTimer(window,1,25000,nullptr);
}
static void layout(HWND h) {
    RECT r={};
    GetClientRect(h,&r);
    const int width=r.right>481 ? r.right-481 : 30;
    MoveWindow(address,102,5,width,32,TRUE);
    MoveWindow(GetDlgItem(h,3),width+108,5,55,32,TRUE);
    MoveWindow(GetDlgItem(h,4),width+168,5,64,32,TRUE);
    MoveWindow(GetDlgItem(h,5),width+238,5,126,32,TRUE);
    MoveWindow(GetDlgItem(h,6),width+370,5,105,32,TRUE);
    r.top=42;
    if(controller && r.bottom>r.top)controller->put_Bounds(r);
}
static void navigate(const std::wstring& url){
    if(!https(url)){
        SetWindowTextW(window,L"Manga Cloud - Enter an HTTPS address.");
        return;
    }
    next=url;
    SetWindowTextW(address,url.c_str());
    loading();
    if(page && FAILED(page->Navigate(url.c_str())))
        SetWindowTextW(window,L"Manga Cloud - Cannot open this address. Check the URL and retry.");
}
// Capture only this document. Keep recording lazy images even when the reader
// removes off-screen elements. Re-scan the DOM at extraction for reading order.
static const wchar_t *startCapture=LR"MTJS((()=>{
    if(window.__mtCapture)return;
    const seen=new Set(), urls=window.__MT_NET_URLS=[];
    const save=img=>{
        const src=img.currentSrc||img.src;
        if(img.naturalWidth>=260 && img.naturalHeight>=180 && /^https:\/\//i.test(src)
            && !seen.has(src) && seen.size<1000){
            seen.add(src);urls.push(src)
        }
    };
    window.__mtCapture=true;
    document.addEventListener('load',e=>{if(e.target instanceof HTMLImageElement)save(e.target)},true);
    for(const img of document.images)save(img);
})())MTJS";
static void toggleCapture(bool enabled){
    recording=enabled;
    SetWindowTextW(GetDlgItem(window,5),enabled?L"\u25cf REC":capture.c_str());
    if(enabled)page->ExecuteScript(startCapture,nullptr);
}
static void showImages(){
    // The chooser only receives URLs a remote server can use. Never splice
    // untrusted page strings into the JavaScript source.
    std::wstring chooser=MT_FOLDER_OVERLAY_JS;
    const std::wstring marker=L"__MT_URLS__";
    chooser.replace(chooser.find(marker),marker.size(),L"links");
    std::wstring js=L"(()=>{document.getElementById('mtFoldOv')?.remove();const found=";
    js+=MT_COLLECT_JS;
    js+=LR"MTJS(;
        const links=found.filter(raw=>{
            try{
                const u=new URL(raw);
                return u.protocol==='https:' && !u.username && !u.password && raw.length<=4096
            }catch{return false}
        });
        if(!links.length){
            alert(found.length?'No shareable HTTPS images. Use Send for the chapter URL.':
                'No images found. Open a chapter, start capture and scroll through the pages.');
            return;
        }
        window.__mtWv2=window.chrome.webview;
    )MTJS";
    js+=chooser;
    js+=L";})()";
    page->ExecuteScript(js.c_str(),nullptr);
}
static LRESULT CALLBACK procedure(HWND h,UINT m,WPARAM w,LPARAM l) {
    switch(m) {
    case WM_CREATE: {
        auto button=[h](int id,int x,LPCWSTR title) {
            CreateWindowW(L"BUTTON",title,WS_VISIBLE|WS_CHILD|WS_TABSTOP|BS_OWNERDRAW,
                x,5,44,30,h,(HMENU)(INT_PTR)id,nullptr,nullptr);
        };
        button(1,4,L"\u2190"); button(2,52,L"\u2192");
        button(3,0,go.c_str()); button(4,0,L"Send");
        button(5,0,capture.c_str());button(6,0,extract.c_str());
        address=CreateWindowExW(WS_EX_CLIENTEDGE,L"EDIT",L"",
            WS_VISIBLE|WS_CHILD|WS_TABSTOP|ES_AUTOHSCROLL,0,0,0,0,h,nullptr,nullptr,nullptr);
        SendMessageW(address,EM_SETLIMITTEXT,8191,0);
        SendMessageW(address,WM_SETFONT,(WPARAM)GetStockObject(DEFAULT_GUI_FONT),TRUE);
        SendMessageW(address,EM_SETMARGINS,EC_LEFTMARGIN|EC_RIGHTMARGIN,MAKELPARAM(7,7));
        return 0;
    }
    case WM_CTLCOLOREDIT:{
        auto dc=reinterpret_cast<HDC>(w);
        SetTextColor(dc,RGB(244,244,249));SetBkColor(dc,RGB(37,40,53));
        return reinterpret_cast<LRESULT>(field);
    }
    case WM_DRAWITEM:{
        auto item=reinterpret_cast<DRAWITEMSTRUCT*>(l);
        if(item->CtlType!=ODT_BUTTON)break;
        wchar_t label[160]={};
        GetWindowTextW(item->hwndItem,label,160);
        auto dc=item->hDC;
        RECT rect=item->rcItem;
        FillRect(dc,&rect,item->CtlID==6?accent:field);
        auto font=SelectObject(dc,GetStockObject(DEFAULT_GUI_FONT));
        SetBkMode(dc,TRANSPARENT);SetTextColor(dc,RGB(249,249,255));
        if(item->itemState&ODS_SELECTED)OffsetRect(&rect,1,1);
        DrawTextW(dc,label,-1,&rect,DT_CENTER|DT_VCENTER|DT_SINGLELINE|DT_END_ELLIPSIS|DT_NOPREFIX);
        if(item->itemState&ODS_FOCUS)DrawFocusRect(dc,&rect);
        SelectObject(dc,font);
        return TRUE;
    }
    case WM_TIMER:
        if(w==1){
            KillTimer(h,1);
            SetWindowTextW(h,L"Manga Cloud - Still loading. Check the connection or press Go to retry.");
        }
        return 0;
    case WM_GETMINMAXINFO:
        reinterpret_cast<MINMAXINFO*>(l)->ptMinTrackSize={650,320};return 0;
    case WM_SIZE:layout(h);return 0;
    case WM_COMMAND:
        if(!page)return 0;
        switch(LOWORD(w)) {
        case 1:page->GoBack();break;
        case 2:page->GoForward();break;
        case 3:{
            wchar_t buf[8192]={};
            GetWindowTextW(address,buf,8192);
            std::wstring url(buf);
            if(!url.empty() && url.find(L"://")==std::wstring::npos)url=L"https://"+url;
            navigate(url);
            break;
        }
        case 5:if(!recording)toggleCapture(true);else showImages();break;
        case 6:showImages();break;
        case 4:
            page->ExecuteScript(L"chrome.webview.postMessage('MTCHAPTER '+JSON.stringify([location.href]))",nullptr);
            break;
        }
        return 0;
    case WM_DESTROY:
        ++generation;recording=false;
        if(controller)controller->Close();
        page.Reset();controller.Reset();window=nullptr;address=nullptr;
        return 0;
    }
    return DefWindowProcW(h,m,w,l);
}
static void open(HWND owner,const std::wstring& url) {
    if(!https(url))return;
    next=url;
    if(window) {
        ShowWindow(window,SW_RESTORE);
        SetForegroundWindow(window);
        navigate(url);
        return;
    }
    window=CreateWindowW(L"MangaCloudReader",L"Manga Cloud",WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN,
        CW_USEDEFAULT,CW_USEDEFAULT,1100,800,owner,nullptr,GetModuleHandleW(nullptr),nullptr);
    if(!window)return;
    ShowWindow(window,SW_SHOW);
    navigate(url);
    const unsigned id=++generation;
    HRESULT hr=environment->CreateCoreWebView2Controller(window,
        Callback<ICoreWebView2CreateCoreWebView2ControllerCompletedHandler>(
        [id](HRESULT result,ICoreWebView2Controller* ctrl)->HRESULT {
            if(id!=generation){if(ctrl)ctrl->Close();return S_OK;}
            if(FAILED(result)||!ctrl){
                DestroyWindow(window);
                MessageBoxW(nullptr,L"Could not start WebView2. Check the Microsoft Edge WebView2 Runtime.",
                            L"Manga Cloud",MB_ICONERROR);
                return E_FAIL;
            }
            controller=ctrl;layout(window);ctrl->put_IsVisible(TRUE);
            ctrl->get_CoreWebView2(&page);
            EventRegistrationToken t={};
            page->add_NavigationStarting(Callback<ICoreWebView2NavigationStartingEventHandler>(
                [](ICoreWebView2*,ICoreWebView2NavigationStartingEventArgs* args)->HRESULT{
                    LPWSTR raw=nullptr;args->get_Uri(&raw);
                    if(!raw||!https(raw))args->put_Cancel(TRUE);
                    else {
                        toggleCapture(false);
                        loading();
                    }
                    CoTaskMemFree(raw);return S_OK;
                }).Get(),&t);
            page->add_SourceChanged(Callback<ICoreWebView2SourceChangedEventHandler>(
                [](ICoreWebView2* view,ICoreWebView2SourceChangedEventArgs*)->HRESULT{
                    LPWSTR raw=nullptr;view->get_Source(&raw);
                    if(raw&&address)SetWindowTextW(address,raw);
                    CoTaskMemFree(raw);return S_OK;
                }).Get(),&t);
            page->add_NewWindowRequested(Callback<ICoreWebView2NewWindowRequestedEventHandler>(
                [](ICoreWebView2* view,ICoreWebView2NewWindowRequestedEventArgs* args)->HRESULT{
                    args->put_Handled(TRUE);
                    LPWSTR raw=nullptr;args->get_Uri(&raw);
                    BOOL user=FALSE;args->get_IsUserInitiated(&user);
                    if(user&&raw&&https(raw))view->Navigate(raw);
                    CoTaskMemFree(raw);return S_OK;
                }).Get(),&t);
            page->add_WebMessageReceived(Callback<ICoreWebView2WebMessageReceivedEventHandler>(
                [id](ICoreWebView2*,ICoreWebView2WebMessageReceivedEventArgs* args)->HRESULT{
                    auto data=message(args);
                    if(id==generation && data.size()<=300000 && !data.empty()
                            && (data.front()=='[' || data.compare(0,10,L"MTCHAPTER ")==0))
                        launcher->PostWebMessageAsString(data.c_str());
                    return S_OK;
                }).Get(),&t);
            page->add_NavigationCompleted(Callback<ICoreWebView2NavigationCompletedEventHandler>(
                [id](ICoreWebView2* view,ICoreWebView2NavigationCompletedEventArgs* args)->HRESULT{
                    if(id!=generation)return S_OK;
                    KillTimer(window,1);
                    BOOL ok=FALSE;args->get_IsSuccess(&ok);
                    COREWEBVIEW2_WEB_ERROR_STATUS error={};
                    args->get_WebErrorStatus(&error);
                    if(ok){
                        SetWindowTextW(window,L"Manga Cloud");
                        view->ExecuteScript(MT_CHAPTER_JS,nullptr);
                    }else if(error!=COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED){
                        auto text=L"Manga Cloud - Load failed ("+std::to_wstring(error)+L"). Press Go to retry.";
                        SetWindowTextW(window,text.c_str());
                    }
                    return S_OK;
                }).Get(),&t);
            page->add_ProcessFailed(Callback<ICoreWebView2ProcessFailedEventHandler>(
                [id](ICoreWebView2*,ICoreWebView2ProcessFailedEventArgs*)->HRESULT{
                    if(id==generation){
                        KillTimer(window,1);
                        SetWindowTextW(window,L"Manga Cloud - WebView2 stopped. Reopen the reader.");
                    }
                    return S_OK;
                }).Get(),&t);
            // Navigation must not depend on registering the optional chapter picker.
            navigate(next);
            return S_OK;
        }).Get());
    if(FAILED(hr)){
        DestroyWindow(window);
        MessageBoxW(owner,L"Could not create the WebView2 reader.",L"Manga Cloud",MB_ICONERROR);
    }
}
static void attach(HWND owner,ICoreWebView2* web,const std::wstring& target) {
    launcher=web;
    WNDCLASSW c={}; c.hInstance=GetModuleHandleW(nullptr);c.lpfnWndProc=procedure;
    c.lpszClassName=L"MangaCloudReader";c.hCursor=LoadCursor(nullptr,IDC_ARROW);
    c.hbrBackground=background;
    RegisterClassW(&c);
    auto root=target.substr(0,target.find(L'#'));
    EventRegistrationToken t={};
    web->add_WebMessageReceived(Callback<ICoreWebView2WebMessageReceivedEventHandler>(
        [owner,root](ICoreWebView2*,ICoreWebView2WebMessageReceivedEventArgs* args)->HRESULT{
            LPWSTR raw=nullptr;args->get_Source(&raw);
            std::wstring source(raw?raw:L"");CoTaskMemFree(raw);
            if(source.substr(0,source.find(L'#'))!=root)return S_OK;
            auto data=message(args);
            if(data.compare(0,7,L"labels ")==0 && data.size()<512){
                auto a=data.find(L'\n',7),b=data.rfind(L'\n');
                if(a<b && b!=std::wstring::npos){
                    go=data.substr(7,a-7);capture=data.substr(a+1,b-a-1);extract=data.substr(b+1);
                }
            }else if(data==L"close" && window)PostMessageW(window,WM_CLOSE,0,0);
            else if(data.compare(0,5,L"open ")==0)open(owner,data.substr(5));
            return S_OK;
        }).Get(),&t);
}
}
