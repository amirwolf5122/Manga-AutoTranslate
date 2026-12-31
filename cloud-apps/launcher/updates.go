package main

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Release builds inject VERSION. The launcher never accepts a URL from a web page.
var buildCode = "0"
var buildName = "dev"

// Builds are published by cloud-apps.yml in the release repository.
// The upstream used to fork a web runtime can lag behind these builds.
const releaseRepo = "amirwolf512k/" + project
const releaseBase = "https://github.com/" + releaseRepo + "/releases/download/clouds/"
const universalAPK = "MangaCloud-Android-universal.apk"
const maxPackage = 240 << 20

type packageInfo struct {
	Size   int64
	SHA256 string
}
type manifest struct {
	VersionCode int
	VersionName string
	Assets      map[string]packageInfo
}
type updateStatus struct {
	Current, Version, State string
	Percent                 int
	Variant                 string
	Size, UniversalSize     int64
}
type updater struct {
	sync.Mutex
	status    updateStatus
	asset     packageInfo
	universal packageInfo
	dir       string
	install   sync.Mutex
}

func packageName(osName, arch string) string {
	if osName == "android" {
		if abi := map[string]string{"arm64": "arm64-v8a", "arm": "armeabi-v7a", "386": "x86", "amd64": "x86_64"}[arch]; abi != "" {
			return "MangaCloud-Android-" + abi + ".apk"
		}
		return universalAPK
	}
	if osName == "windows" {
		if tag := map[string]string{"amd64": "x64", "386": "x86"}[arch]; tag != "" {
			return "MangaCloud-Windows-" + tag + ".zip"
		}
	}
	if osName == "linux" {
		if tag := map[string]string{"amd64": "x64", "arm64": "arm64", "arm": "armhf"}[arch]; tag != "" {
			return "MangaCloud-Linux-" + tag + ".tar.gz"
		}
	}
	return ""
}

var badUpdate = errors.New("invalid Cloud release")
var versionPattern = regexp.MustCompile("^[0-9]{1,5}[.][0-9]{1,5}[.][0-9]{1,9}$")

func (m manifest) selectAsset(current int, name string) (packageInfo, bool, error) {
	if current < 1 || m.VersionCode < 1 || !versionPattern.MatchString(m.VersionName) {
		return packageInfo{}, false, badUpdate
	}
	if m.VersionCode <= current {
		return packageInfo{}, false, nil
	}
	asset, ok := m.Assets[name]
	digest, err := hex.DecodeString(asset.SHA256)
	if !ok || asset.Size <= 0 || asset.Size > maxPackage || err != nil || len(digest) != sha256.Size {
		return packageInfo{}, false, badUpdate
	}
	return asset, true, nil
}

const versionURL = "https://raw.githubusercontent.com/" + releaseRepo + "/main/VERSION"
const releaseURL = "https://api.github.com/repos/" + releaseRepo + "/releases/tags/clouds"

func releaseFile(ctx context.Context, rawURL string) (io.ReadCloser, error) {
	client := http.Client{CheckRedirect: func(r *http.Request, prev []*http.Request) error {
		host := r.URL.Hostname()
		if len(prev) > 5 || r.URL.Scheme != "https" || r.URL.User != nil || (host != "github.com" && !strings.HasSuffix(host, ".githubusercontent.com")) {
			return badUpdate
		}
		return nil
	}}
	req, err := http.NewRequestWithContext(ctx, "GET", rawURL, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("Cache-Control", "no-cache")
	res, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	if res.StatusCode != http.StatusOK {
		res.Body.Close()
		return nil, badUpdate
	}
	return res.Body, nil
}

// VERSION announces a build. Only accept hashes for that exact published
// release, since the main branch may advance before packaging finishes.
func readRelease(ctx context.Context, current int) (manifest, error) {
	var m manifest
	body, err := releaseFile(ctx, versionURL)
	if err != nil {
		return m, err
	}
	raw, err := io.ReadAll(io.LimitReader(body, 8193))
	body.Close()
	if err != nil || len(raw) > 8192 {
		return m, badUpdate
	}
	props := map[string]string{}
	for _, line := range strings.Split(string(raw), "\n") {
		key, value, ok := strings.Cut(strings.TrimSpace(line), "=")
		if !ok {
			continue
		}
		if _, dup := props[key]; dup {
			return m, badUpdate
		}
		props[key] = value
	}
	m.VersionCode, err = strconv.Atoi(props["versionCode"])
	m.VersionName = props["versionName"]
	if err != nil || m.VersionCode < 1 || !versionPattern.MatchString(m.VersionName) || props["cloudRelease"] != "clouds" {
		return m, badUpdate
	}
	if m.VersionCode <= current {
		return m, nil
	}
	body, err = releaseFile(ctx, releaseURL)
	if err != nil {
		return m, err
	}
	defer body.Close()
	var release struct {
		Name   string
		Assets []struct {
			Name, Digest string
			Size         int64
		}
	}
	raw, err = io.ReadAll(io.LimitReader(body, 262145))
	if err != nil || len(raw) > 262144 || json.Unmarshal(raw, &release) != nil || release.Name != "Manga Cloud "+m.VersionName {
		return m, badUpdate
	}
	m.Assets = make(map[string]packageInfo)
	for _, file := range release.Assets {
		if hash, ok := strings.CutPrefix(file.Digest, "sha256:"); ok {
			m.Assets[file.Name] = packageInfo{Size: file.Size, SHA256: hash}
		}
	}
	return m, nil
}

func (u *updater) view() updateStatus {
	u.Lock()
	defer u.Unlock()
	s := u.status
	s.Current = buildName
	return s
}

func (u *updater) begin(download, universal bool) {
	u.Lock()
	defer u.Unlock()
	switch u.status.State {
	case "checking", "downloading", "installed", "ready":
		return
	}
	if buildCode == "0" || os.Getenv("MANGA_CLOUD_TEST") == "1" {
		u.status.State = "offline"
		return
	}
	name := packageName(runtime.GOOS, runtime.GOARCH)
	if download {
		if u.status.State != "available" && u.status.State != "retry" {
			return
		}
		u.status.State = "downloading"
		u.status.Percent = 0
		asset := u.asset
		if runtime.GOOS == "android" && (universal || u.status.Variant == "universal") && u.universal.Size > 0 {
			name = universalAPK
			asset = u.universal
		}
		go u.download(name, asset)
	} else {
		u.status = updateStatus{State: "checking"}
		go u.check(name)
	}
}

func (u *updater) check(name string) {
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()
	result := updateStatus{State: "offline"}
	var choice, fallback packageInfo
	defer func() { u.Lock(); defer u.Unlock(); u.status = result; u.asset = choice; u.universal = fallback }()
	current, _ := strconv.Atoi(buildCode)
	m, err := readRelease(ctx, current)
	if err != nil {
		return
	}
	if strings.HasPrefix(name, "MangaCloud-Android-") {
		if f, newer, e := m.selectAsset(current, universalAPK); e == nil && newer {
			fallback = f
			if _, present := m.Assets[name]; !present {
				name = universalAPK
			}
		}
	}
	asset, newer, err := m.selectAsset(current, name)
	if err != nil {
		return
	}
	result.State = "current"
	if newer {
		result.State = "available"
		result.Version = m.VersionName
		choice = asset
		result.Size = asset.Size
		if strings.HasPrefix(name, "MangaCloud-Android-") {
			result.Variant = strings.TrimSuffix(strings.TrimPrefix(name, "MangaCloud-Android-"), ".apk")
			if name != universalAPK {
				result.UniversalSize = fallback.Size
			}
		}
	}
}

func verifiedCopy(dst io.Writer, src io.Reader, asset packageInfo, progress func(int)) error {
	h := sha256.New()
	out := io.MultiWriter(dst, h)
	var done int64
	for done < asset.Size {
		n, err := io.CopyN(out, src, min(asset.Size-done, 256*1024))
		if err != nil {
			return err
		}
		done += n
		progress(int(done * 100 / asset.Size))
	}
	if n, err := io.CopyN(io.Discard, src, 1); n != 0 || err != io.EOF || !strings.EqualFold(fmt.Sprintf("%x", h.Sum(nil)), asset.SHA256) {
		return badUpdate
	}
	return nil
}

func (u *updater) download(name string, asset packageInfo) {
	state := "retry"
	defer func() { u.Lock(); defer u.Unlock(); u.status.State = state }()
	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Minute)
	defer cancel()
	body, err := releaseFile(ctx, releaseBase+name)
	if err != nil {
		return
	}
	defer body.Close()
	dir := os.TempDir()
	if runtime.GOOS == "android" {
		dir = filepath.Join(dir, "cloud-update")
		if os.MkdirAll(dir, 0700) != nil {
			return
		}
	}
	f, err := os.CreateTemp(dir, "package-")
	if err != nil {
		return
	}
	defer os.Remove(f.Name())
	err = verifiedCopy(f, body, asset, func(n int) { u.Lock(); u.status.Percent = n; u.Unlock() })
	if f.Close() != nil || err != nil {
		return
	}
	if runtime.GOOS == "android" {
		if os.Rename(f.Name(), filepath.Join(dir, "MangaCloud.apk")) == nil {
			state = "ready"
		}
		return
	}
	u.install.Lock()
	defer u.install.Unlock()
	if installDesktop(f.Name(), u.dir, runtime.GOOS) == nil {
		state = "installed"
	}
}
