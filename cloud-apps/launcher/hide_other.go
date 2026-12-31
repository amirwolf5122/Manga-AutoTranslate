//go:build !windows

package main

import "os/exec"

func hideConsole(*exec.Cmd) {}

func openURL(raw string) bool {
	cmds := []*exec.Cmd{exec.Command("xdg-open", raw), exec.Command("gio", "open", raw)}
	for _, cmd := range cmds {
		hideConsole(cmd)
		if cmd.Run() == nil {
			return true
		}
	}
	return false
}
