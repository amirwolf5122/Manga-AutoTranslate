package main

import (
	"bytes"
	"net/netip"
	"net/url"
	"strings"
	"testing"
)

func TestLocalCatalog(t *testing.T) {
	if len(sourceHosts) < 1000 || bytes.Contains(page, []byte("/*SOURCE_PARSER*/")) || !bytes.Contains(page, []byte("async function sourceMetadata(")) || bytes.Contains(page, []byte("/*DIRECTORY*/")) || strings.Contains(previewTemplate, "__COMPAT_UI__") {
		t.Fatal("missing source bundle")
	}
	for _, tt := range []struct {
		addr   string
		accept bool
	}{
		{"https://api.mangadex.org/manga", true}, {"https://mangadex.org/title/example", true}, {"https://api.mangadex.org.invalid/manga", false}, {"https://mangadex.org:444", false}, {"https://user@mangadex.org", false}, {"http://mangadex.org", false}, {"https://127.0.0.1", false},
	} {
		u, _ := url.Parse(tt.addr)
		if validMetadataLink("2499283573021220255", u) != tt.accept || validMetadataLink("unknown", u) {
			t.Errorf("invalid destination check %s", tt.addr)
		}
	}
}
func TestMetadataIP(t *testing.T) {
	for _, addr := range []string{"::1", "::ffff:127.0.0.1", "192.168.0.1", "169.254.169.254", "100.64.1.1", "fc00::1", "64:ff9b::a00:1", "0.0.0.0", "10.0.0.1"} {
		if publicMetadataIP(netip.MustParseAddr(addr)) {
			t.Error(addr)
		}
	}
	if !publicMetadataIP(netip.MustParseAddr("1.1.1.1")) {
		t.Error("public IP")
	}
}

func TestSourceFailureDoesNotLeakURLs(t *testing.T) {
	err := &url.Error{Op: "Get", URL: "https://example.org/private", Err: sourceHTTPError(403)}
	if got := sourceFailure(err); got != "HTTP 403" {
		t.Fatal(got)
	}
	err.Err = badMetadata
	if got := sourceFailure(err); got != "NETWORK" {
		t.Fatal(got)
	}
}
