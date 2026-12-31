package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestCloudPackages(t *testing.T) {
	for _, c := range [][3]string{
		{"android", "arm", "Android-armeabi-v7a.apk"},
		{"android", "arm64", "Android-arm64-v8a.apk"}, {"android", "386", "Android-x86.apk"},
		{"android", "amd64", "Android-x86_64.apk"}, {"android", "other", "Android-universal.apk"}, {"windows", "386", "Windows-x86.zip"},
		{"windows", "amd64", "Windows-x64.zip"}, {"linux", "amd64", "Linux-x64.tar.gz"},
		{"linux", "arm", "Linux-armhf.tar.gz"}, {"linux", "arm64", "Linux-arm64.tar.gz"},
	} {
		if packageName(c[0], c[1]) != "MangaCloud-"+c[2] {
			t.Fatal(c)
		}
	}
	if packageName("linux", "386") != "" {
		t.Fatal("unsupported package")
	}
}

func TestReleaseVerification(t *testing.T) {
	data := []byte("test package")
	asset := packageInfo{int64(len(data)), fmt.Sprintf("%x", sha256.Sum256(data))}
	m := manifest{645, "1.14.645", map[string]packageInfo{"asset": asset}}
	for _, v := range []int{644, 645, 646} {
		_, available, e := m.selectAsset(v, "asset")
		if e != nil || available != (v < 645) {
			t.Fatal(v, e)
		}
	}
	if _, _, e := m.selectAsset(644, "other"); e == nil {
		t.Fatal("unknown package")
	}
	for _, in := range []string{"test package", "test packagE", "test pack", "test package-more"} {
		var dest bytes.Buffer
		percent := 0
		err := verifiedCopy(&dest, strings.NewReader(in), asset, func(n int) { percent = n })
		if (err == nil) != (in == string(data)) || (err == nil && percent != 100) {
			t.Fatal(in, err)
		}
	}
}

func makeArchive(t *testing.T, extra string) string {
	t.Helper()
	file := filepath.Join(t.TempDir(), "update.zip")
	f, e := os.Create(file)
	if e != nil {
		t.Fatal(e)
	}
	z := zip.NewWriter(f)
	for _, k := range []string{"GITHUB-CLI-LICENSE", "tools/gh.exe", "MangaShell.exe", "MangaCloud.exe", extra} {
		if k == "" {
			continue
		}
		w, e := z.Create(k)
		if e != nil {
			t.Fatal(e)
		}
		if _, e = w.Write([]byte("new")); e != nil {
			t.Fatal(e)
		}
	}
	if z.Close() != nil || f.Close() != nil {
		t.Fatal("archive")
	}
	return file
}

func TestPortableInstall(t *testing.T) {
	dir := t.TempDir()
	file := filepath.Join(dir, "MangaCloud.exe")
	if err := os.WriteFile(file, []byte("old"), 0700); err != nil {
		t.Fatal(err)
	}
	for _, bad := range []string{"../outside", "settings.json", "tools/gh.exe"} {
		if installDesktop(makeArchive(t, bad), dir, "windows") == nil {
			t.Fatal(bad)
		}
		if got, _ := os.ReadFile(file); string(got) != "old" {
			t.Fatal("modified original")
		}
	}
	if e := installDesktop(makeArchive(t, ""), dir, "windows"); e != nil {
		t.Fatal(e)
	}
	if got, _ := os.ReadFile(file); string(got) != "new" {
		t.Fatal("failed to install")
	}
}

func TestUpdateRollback(t *testing.T) {
	dir := t.TempDir()
	license := filepath.Join(dir, "GITHUB-CLI-LICENSE")
	if err := os.WriteFile(license, []byte("old"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := os.Mkdir(filepath.Join(dir, "MangaShell.exe"), 0700); err != nil {
		t.Fatal(err)
	}
	if e := installDesktop(makeArchive(t, ""), dir, "windows"); e == nil {
		t.Fatal("invalid destination")
	}
	if got, _ := os.ReadFile(license); string(got) != "old" {
		t.Fatal("rollback failed")
	}
	if _, err := os.Stat(filepath.Join(dir, "tools", "gh.exe")); !os.IsNotExist(err) {
		t.Fatal("partial installation")
	}
}
