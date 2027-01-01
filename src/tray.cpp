#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shellapi.h>
#include <cwchar>
#define API extern "C" __declspec(dllexport)
static HWND wnd;
static HANDLE guard;
static NOTIFYICONDATAW ni{};
static UINT restart;
static int command=0,mode=-1;
static bool visible=false;
static const wchar_t* cls=L"FocusStudio.CapturePreview.013.Notification";
static void add(){
 visible=Shell_NotifyIconW(NIM_ADD,&ni)!=0;
}
static LRESULT CALLBACK proc(HWND h,UINT m,WPARAM w,LPARAM l){
 if(m==restart && restart){add();return 0;}
 if(m==WM_APP+2){command=1;return 0;}
 if(m==WM_APP+1){
  if(l==WM_LBUTTONUP || l==NIN_SELECT || l==NIN_KEYSELECT) command=1;
  if(l==WM_RBUTTONUP || l==WM_CONTEXTMENU){
   HMENU menu=CreatePopupMenu();
   AppendMenuW(menu,MF_STRING,1,L"Открыть Focus Studio");
   AppendMenuW(menu,MF_STRING|(mode<=0?MF_GRAYED:0),2,mode==2?L"Вернуть голос":L"Заглушить голос");
   AppendMenuW(menu,MF_STRING|(mode<=0?MF_GRAYED:0),4,L"Остановить звук");
   AppendMenuW(menu,MF_SEPARATOR,0,nullptr);
   AppendMenuW(menu,MF_STRING,3,L"Выйти из Focus");
   POINT pt{};GetCursorPos(&pt);SetForegroundWindow(h);
   command=TrackPopupMenu(menu,TPM_RETURNCMD|TPM_RIGHTBUTTON,pt.x,pt.y,0,h,nullptr);
   DestroyMenu(menu);PostMessageW(h,WM_NULL,0,0);
  }
  return 0;
 }
 return DefWindowProcW(h,m,w,l);
}
API int trayOpen(int quiet,int simulate){
 guard=CreateMutexW(nullptr,FALSE,simulate?L"Local\\FocusStudio.CapturePreview.Test.013":L"Local\\FocusStudio.CapturePreview.013");
 if(guard && GetLastError()==ERROR_ALREADY_EXISTS){
  if(!quiet&&!simulate){
   HWND other=FindWindowW(cls,nullptr);
   if(other){DWORD pid; GetWindowThreadProcessId(other,&pid);AllowSetForegroundWindow(pid);PostMessageW(other,WM_APP+2,0,0);}
  }
  CloseHandle(guard);guard=nullptr;return -1;
 }
 WNDCLASSW c{};c.lpfnWndProc=proc;c.hInstance=GetModuleHandleW(nullptr);c.lpszClassName=simulate?L"FocusStudio.TrayTest":cls;
 RegisterClassW(&c);
 wnd=CreateWindowExW(WS_EX_TOOLWINDOW,c.lpszClassName,L"",WS_POPUP,0,0,0,0,nullptr,nullptr,c.hInstance,nullptr);
 if(!wnd){if(guard)CloseHandle(guard);guard=nullptr;return 0;}
 restart=simulate?0:RegisterWindowMessageW(L"TaskbarCreated");
 ni.cbSize=sizeof(ni);ni.hWnd=wnd;ni.uID=1;ni.uFlags=NIF_ICON|NIF_TIP|NIF_MESSAGE;ni.uCallbackMessage=WM_APP+1;
 ni.hIcon=(HICON)LoadImageW(nullptr,L"Focus.ico",IMAGE_ICON,GetSystemMetrics(SM_CXSMICON),GetSystemMetrics(SM_CYSMICON),LR_LOADFROMFILE);
 if(!ni.hIcon)ni.hIcon=LoadIconW(nullptr,IDI_APPLICATION);
 wcscpy_s(ni.szTip,L"Focus Studio  •  0.13");
 if(simulate){PostMessageW(wnd,WM_APP+2,0,0);return 1;}
 add();return visible;
}
API int trayPoll(int state){
 if(mode!=state){
  mode=state;wcscpy_s(ni.szTip,state==2?L"Focus Studio  •  Голос заглушён":state==1?L"Focus Studio  •  Микрофон включён":L"Focus Studio  •  Звук остановлен");
  if(visible)Shell_NotifyIconW(NIM_MODIFY,&ni);
 }
 int n=command;command=0;return n;
}
API void trayClose(){
 if(visible)Shell_NotifyIconW(NIM_DELETE,&ni);
 visible=false;
 if(wnd)DestroyWindow(wnd);
 if(guard)CloseHandle(guard);
 wnd=nullptr;guard=nullptr;command=0;mode=-1;
}
