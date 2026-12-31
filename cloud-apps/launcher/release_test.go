package main

import (
	"context"
	"io"
	"net/http"
	"strings"
	"testing"
)

type releaseTransport func(*http.Request) (*http.Response, error)

func (f releaseTransport) RoundTrip(req *http.Request) (*http.Response, error) { return f(req) }

func TestReleaseFromVersion(t *testing.T) {
	previous := http.DefaultTransport
	defer func() { http.DefaultTransport = previous }()
	version := "versionCode=647\nversionName=1.14.647\ncloudRelease=clouds\n"
	title := "Manga Cloud 1.14.647"
	hash := strings.Repeat("a", 64)
	requests := 0
	http.DefaultTransport = releaseTransport(func(r *http.Request) (*http.Response, error) {
		requests++
		if r.Header.Get("Authorization") != "" {
			t.Fatal("unexpected auth")
		}
		var body string
		switch r.URL.String() {
		case versionURL:
			body = version
		case releaseURL:
			body = `{"name":"` + title + `","assets":[{"name":"` + universalAPK + `","size":543,"digest":"sha256:` + hash + `"}]}`
		default:
			t.Fatal("unexpected URL", r.URL)
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(body))}, nil
	})
	ctx := context.Background()
	if _, err := readRelease(ctx, 647); err != nil || requests != 1 {
		t.Fatal("unneeded asset lookup", err)
	}
	m, err := readRelease(ctx, 646)
	asset, newer, e := m.selectAsset(646, universalAPK)
	if err != nil || e != nil || !newer || asset.Size != 543 || asset.SHA256 != hash {
		t.Fatal(asset, err, e)
	}
	title = "Manga Cloud 1.14.646"
	if _, err := readRelease(ctx, 646); err == nil {
		t.Fatal("stale release")
	}
	version += "versionCode=648\n"
	if _, err := readRelease(ctx, 646); err == nil {
		t.Fatal("ambiguous version")
	}
}
