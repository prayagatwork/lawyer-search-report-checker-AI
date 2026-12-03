/* Native Windows setup launcher. Source included so the handoff is reviewable. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdio.h>
#include <wchar.h>

static void pause_console(void) {
    wprintf(L"\nPress Enter to close this window.\n");
    fflush(stdout);
    (void)getwchar();
}

int wmain(void) {
    wchar_t app_dir[32768], script[32768], shell_dir[MAX_PATH], shell[MAX_PATH];
    wchar_t command[32768];
    DWORD size = GetModuleFileNameW(NULL, app_dir, 32768);
    if (!size || size >= 32768) {
        fwprintf(stderr,L"Cannot locate the setup folder.\n");
        pause_console(); return 1;
    }
    wchar_t *last = wcsrchr(app_dir,L'\\');
    if (!last) { pause_console(); return 1; }
    *last = L'\0';
    if (swprintf(script,32768,L"%ls\\windows\\setup.ps1",app_dir) < 0 ||
        GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) {
        fwprintf(stderr,L"Extract the entire ZIP first. The windows\\setup.ps1 file is missing.\n");
        pause_console(); return 1;
    }
    size = GetSystemDirectoryW(shell_dir,MAX_PATH);
    if (!size || size >= MAX_PATH ||
        swprintf(shell,MAX_PATH,L"%ls\\WindowsPowerShell\\v1.0\\powershell.exe",shell_dir) < 0 ||
        swprintf(command,32768,L"\"%ls\" -NoProfile -ExecutionPolicy Bypass -File \"%ls\"",shell,script) < 0) {
        fwprintf(stderr,L"Unable to construct the Windows setup command.\n");
        pause_console(); return 1;
    }
    SetDllDirectoryW(L"");
    SetConsoleTitleW(L"Legal Review LAN - Windows Setup");
    wprintf(L"LEGAL REVIEW LAN\nNative Windows setup launcher\n\n");
    fflush(stdout);
    STARTUPINFOW startup = {0};
    PROCESS_INFORMATION process = {0};
    startup.cb = sizeof(startup);
    if (!CreateProcessW(shell,command,NULL,NULL,TRUE,0,NULL,app_dir,&startup,&process)) {
        fwprintf(stderr,L"Windows could not start setup (error %lu). Try SETUP_WINDOWS.cmd.\n",GetLastError());
        pause_console(); return 1;
    }
    WaitForSingleObject(process.hProcess,INFINITE);
    DWORD result = 1;
    GetExitCodeProcess(process.hProcess,&result);
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    if (result) fwprintf(stderr,L"\nSetup stopped. Read the message above before retrying.\n");
    pause_console();
    return (int)result;
}
