// Small Windows GUI launcher. No CRT; uses documented Win32 APIs.
typedef unsigned long DWORD;
typedef unsigned short WCHAR, WORD;
typedef int BOOL;
typedef void *HANDLE;
typedef unsigned char BYTE;
typedef struct {DWORD cb; WCHAR *lpReserved,*lpDesktop,*lpTitle; DWORD dwX,dwY,dwXSize,dwYSize,dwXCountChars,dwYCountChars,dwFillAttribute,dwFlags;WORD wShowWindow,cbReserved2;BYTE *lpReserved2;HANDLE hStdInput,hStdOutput,hStdError;} STARTUPINFOW;
typedef struct {HANDLE hProcess,hThread;DWORD dwProcessId,dwThreadId;} PROCESS_INFORMATION;
__declspec(dllimport) DWORD __stdcall GetModuleFileNameW(HANDLE,WCHAR*,DWORD);
__declspec(dllimport) DWORD __stdcall GetEnvironmentVariableW(const WCHAR*,WCHAR*,DWORD);
__declspec(dllimport) DWORD __stdcall GetFileAttributesW(const WCHAR*);
__declspec(dllimport) BOOL __stdcall CreateProcessW(const WCHAR*,WCHAR*,void*,void*,BOOL,DWORD,void*,const WCHAR*,STARTUPINFOW*,PROCESS_INFORMATION*);
__declspec(dllimport) DWORD __stdcall WaitForSingleObject(HANDLE,DWORD);
__declspec(dllimport) BOOL __stdcall GetExitCodeProcess(HANDLE,DWORD*);
__declspec(dllimport) BOOL __stdcall CloseHandle(HANDLE);
__declspec(dllimport) void __stdcall ExitProcess(DWORD);
__declspec(dllimport) int __stdcall MessageBoxW(HANDLE,const WCHAR*,const WCHAR*,unsigned int);
static WCHAR root[32768], cmd[32768], systemcmd[32768], path[32768];
static STARTUPINFOW si;
static PROCESS_INFORMATION pi;
static unsigned int length(const WCHAR *s){unsigned int i=0;while(s[i])++i;return i;}
static int append(WCHAR *dst,const WCHAR *src){unsigned int i=length(dst),j=0,n=length(src);if(i+n>=32767)return 0;while(j<=n){dst[i+j]=src[j];++j;}return 1;}
static void fail(const WCHAR *s){MessageBoxW(0,s,L"Game Archive",0x10);ExitProcess(1);}
static void add(WCHAR *dst,const WCHAR *src){if(!append(dst,src))fail(L"Installation path is too long.");}
static void quoted(WCHAR *dst,const WCHAR *s){add(dst,L"\"");add(dst,s);add(dst,L"\"");}
void mainCRTStartup(void){
 DWORD n=GetModuleFileNameW(0,root,32768),status=1;
 if(!n||n>=32767)fail(L"Cannot locate the program folder.");
 while(n&&root[n-1]!='\\'&&root[n-1]!='/')--n;
 if(!n)fail(L"Cannot locate the program folder.");root[n-1]=0;
 if(n==3&&root[1]==':'){root[2]='\\';root[3]=0;}
 n=GetEnvironmentVariableW(L"ComSpec",systemcmd,32768);
 if(!n||n>=32767)fail(L"Cannot locate the Windows command processor.");
 // Run initial dependency check/install with no console window.
 add(path,root);add(path,L"\\_internal\\Setup.bat");
 if(GetFileAttributesW(path)==0xffffffffUL)fail(L"Missing _internal\\Setup.bat. Extract the entire ZIP.");
 quoted(cmd,systemcmd);add(cmd,L" /d /s /c \"");quoted(cmd,path);add(cmd,L"\"");si.cb=sizeof(si);
 if(!CreateProcessW(systemcmd,cmd,0,0,0,0x08000000UL,0,root,&si,&pi))fail(L"Cannot start setup.");
 WaitForSingleObject(pi.hProcess,0xffffffffUL);GetExitCodeProcess(pi.hProcess,&status);CloseHandle(pi.hThread);CloseHandle(pi.hProcess);
 if(status)fail(L"Startup failed. Install Python 3.10-3.13 and read _internal\\startup.log.");
 path[0]=0;add(path,root);add(path,L"\\_internal\\.venv\\Scripts\\pythonw.exe");
 cmd[0]=0;quoted(cmd,path);add(cmd,L" \"");add(cmd,root);add(cmd,L"\\_internal\\launch_app.pyw\"");
 if(!CreateProcessW(path,cmd,0,0,0,0,0,root,&si,&pi))fail(L"Cannot launch Python GUI.");
 CloseHandle(pi.hThread);CloseHandle(pi.hProcess);ExitProcess(0);
}
