package main

import (
	"archive/tar"
	"archive/zip"
	"compress/gzip"
	"io"
	"os"
	"path/filepath"
	"strings"
)

// Only the packaged desktop distributions are supported. Never unpack arbitrary
// archive paths, links or user configurations into the application directory.
func extractDesktop(file, stage, system string) ([]string, error) {
	exe := ""
	if system == "windows" {
		exe = ".exe"
	} else if system != "linux" {
		return nil, badUpdate
	}
	files := []string{"GITHUB-CLI-LICENSE", "tools/gh" + exe, "MangaShell" + exe, "MangaCloud" + exe}
	if system == "linux" {
		files = append([]string{"resources.neu"}, files...)
	}
	missing := map[string]bool{}
	for _, name := range files {
		missing[name] = true
	}
	left := int64(400 << 20)
	write := func(name string, r io.Reader) error {
		name = strings.TrimPrefix(strings.ReplaceAll(name, "\\", "/"), "./")
		if !missing[name] {
			return badUpdate
		}
		delete(missing, name)
		dest := filepath.Join(stage, name)
		if err := os.MkdirAll(filepath.Dir(dest), 0700); err != nil {
			return err
		}
		mode := os.FileMode(0700)
		if name == "resources.neu" || name == "GITHUB-CLI-LICENSE" {
			mode = 0600
		}
		out, err := os.OpenFile(dest, os.O_CREATE|os.O_EXCL|os.O_WRONLY, mode)
		if err != nil {
			return err
		}
		n, err := io.Copy(out, io.LimitReader(r, left+1))
		if out.Close() != nil || err != nil || n == 0 || n > left {
			return badUpdate
		}
		left -= n
		return nil
	}
	if system == "windows" {
		z, err := zip.OpenReader(file)
		if err != nil {
			return nil, err
		}
		defer z.Close()
		for _, f := range z.File {
			if f.FileInfo().IsDir() {
				continue
			}
			if !f.Mode().IsRegular() {
				return nil, badUpdate
			}
			in, e := f.Open()
			if e != nil {
				return nil, e
			}
			e = write(f.Name, in)
			in.Close()
			if e != nil {
				return nil, e
			}
		}
	} else {
		f, e := os.Open(file)
		if e != nil {
			return nil, e
		}
		defer f.Close()
		gz, e := gzip.NewReader(f)
		if e != nil {
			return nil, e
		}
		defer gz.Close()
		tr := tar.NewReader(gz)
		for {
			h, e := tr.Next()
			if e == io.EOF {
				break
			}
			if e != nil {
				return nil, e
			}
			if h.Typeflag == tar.TypeDir {
				continue
			}
			if h.Typeflag != tar.TypeReg {
				return nil, badUpdate
			}
			if e = write(h.Name, tr); e != nil {
				return nil, e
			}
		}
	}
	if len(missing) > 0 {
		return nil, badUpdate
	}
	return files, nil
}

// The portable app continues running from its mapped files until the user
// reopens it. Replace the launcher last. Preserve backups if rollback fails.
func installDesktop(file, dir, system string) error {
	if dir == "" {
		return badUpdate
	}
	stage, err := os.MkdirTemp(dir, ".cloud-stage-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)
	files, err := extractDesktop(file, stage, system)
	if err != nil {
		return err
	}
	tools := filepath.Join(dir, "tools")
	if err = os.Mkdir(tools, 0700); err != nil && !os.IsExist(err) {
		return err
	}
	fi, err := os.Lstat(tools)
	if err != nil || !fi.IsDir() {
		return badUpdate
	}
	backup, err := os.MkdirTemp(dir, ".cloud-previous-")
	if err != nil {
		return err
	}
	var moved []string
	var fresh []string
	success := false
	defer func() {
		if !success {
			restored := true
			for _, name := range fresh {
				if os.Remove(filepath.Join(dir, name)) != nil {
					restored = false
				}
			}
			for _, name := range moved {
				if os.Rename(filepath.Join(backup, filepath.Base(name)), filepath.Join(dir, name)) != nil {
					restored = false
				}
			}
			if !restored {
				return
			}
		}
		os.RemoveAll(backup)
	}()
	for _, name := range files {
		dest := filepath.Join(dir, name)
		if fi, e := os.Lstat(dest); e == nil {
			if !fi.Mode().IsRegular() {
				return badUpdate
			}
			if err = os.Rename(dest, filepath.Join(backup, filepath.Base(name))); err != nil {
				return err
			}
			moved = append(moved, name)
		} else if !os.IsNotExist(e) {
			return e
		}
		if err = os.Rename(filepath.Join(stage, name), dest); err != nil {
			return err
		}
		fresh = append(fresh, name)
	}
	success = true
	return nil
}
