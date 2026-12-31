package main

import (
	"os/exec"
	"runtime"
	"syscall"
	"unsafe"
)

func hideConsole(cmd *exec.Cmd) {
	cmd.SysProcAttr = &syscall.SysProcAttr{HideWindow: true, CreationFlags: 0x08000000}
}

func openURL(raw string) bool {
	path, err := syscall.UTF16PtrFromString(raw)
	if err != nil {
		return false
	}
	runtime.LockOSThread()
	defer runtime.UnlockOSThread()
	ole := syscall.NewLazyDLL("ole32.dll")
	hr, _, _ := ole.NewProc("CoInitializeEx").Call(0, 2)
	if hr == 0 || hr == 1 {
		defer ole.NewProc("CoUninitialize").Call()
	}
	// ShellExecute reports association failures directly. Never hide the browser.
	result, _, _ := syscall.NewLazyDLL("shell32.dll").NewProc("ShellExecuteW").Call(
		0, 0, uintptr(unsafe.Pointer(path)), 0, 0, 1)
	if result > 32 {
		return true
	}
	return exec.Command("explorer.exe", raw).Run() == nil
}
