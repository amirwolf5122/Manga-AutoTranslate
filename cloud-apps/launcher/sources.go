package main

import (
	"bytes"
	"compress/zlib"
	"context"
	"crypto/tls"
	_ "embed"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"strconv"
	"strings"
	"time"
)

//go:embed catalog.zlib
var directoryData []byte

//go:embed compat-sources.zlib
var compatSources []byte

//go:embed compat-bridge.zlib
var compatBridge []byte

//go:embed source-client.js
var sourceClient []byte

var sourceHosts = map[string]string{}
var metadataSlots = make(chan struct{}, 4)
var badMetadata = errors.New("invalid metadata request")

func init() {
	reader, err := zlib.NewReader(bytes.NewReader(directoryData))
	if err != nil {
		panic(err)
	}
	defer reader.Close()
	var rows [][]string
	if err = json.NewDecoder(reader).Decode(&rows); err != nil {
		panic(err)
	}
	for _, r := range rows {
		u, err := url.Parse(r[1])
		if err == nil {
			sourceHosts[r[3]] = sourceHost(u)
		}
	}
	// encoding/json escapes HTML delimiters in the inline script.
	data, _ := json.Marshal(rows)
	page = bytes.Replace(page, []byte("/*SOURCE_PARSER*/"), sourceClient, 1)
	page = bytes.Replace(page, []byte("/*DIRECTORY*/[]"), data, 1)
	previewTemplate = strings.Replace(previewTemplate, "__COMPAT_BRIDGE__", base64.StdEncoding.EncodeToString(compatBridge), 1)
	previewTemplate = strings.Replace(previewTemplate, "__COMPAT_UI__", base64.StdEncoding.EncodeToString(compatSources), 1)
}
func sourceHost(u *url.URL) string { return strings.TrimPrefix(strings.ToLower(u.Hostname()), "www.") }
func validMetadataLink(id string, u *url.URL) bool {
	host := sourceHosts[id]
	if host == "" || u == nil || u.Scheme != "https" || u.User != nil || u.Port() != "" || u.Opaque != "" || len(u.String()) > 3072 {
		return false
	}
	return sourceHost(u) == host || host == "mangadex.org" && u.Hostname() == "api.mangadex.org"
}

// Resolve once and dial only the vetted public address. TLS still verifies
// the hostname. Never use the user's cookies, proxy credentials or GitHub token.
func publicMetadataIP(ip netip.Addr) bool {
	ip = ip.Unmap()
	if !ip.IsGlobalUnicast() || ip.IsPrivate() {
		return false
	}
	for _, block := range []string{"100.64.0.0/10", "0.0.0.0/8", "198.18.0.0/15", "192.0.0.0/24", "240.0.0.0/4", "64:ff9b::/96", "2002::/16", "2001::/32"} {
		if netip.MustParsePrefix(block).Contains(ip) {
			return false
		}
	}
	return true
}
func dialSource(ctx context.Context, network, addr string) (net.Conn, error) {
	host, port, err := net.SplitHostPort(addr)
	if err != nil || port != "443" {
		return nil, badMetadata
	}
	ips, err := net.DefaultResolver.LookupNetIP(ctx, "ip", host)
	if err != nil {
		return nil, err
	}
	d := net.Dialer{Timeout: 5 * time.Second}
	for _, ip := range ips {
		if !publicMetadataIP(ip) {
			continue
		}
		c, err := d.DialContext(ctx, network, net.JoinHostPort(ip.String(), port))
		if err == nil {
			return c, nil
		}
	}
	return nil, badMetadata
}

var sourceTransport = &http.Transport{DialContext: dialSource, MaxConnsPerHost: 3, MaxIdleConns: 10, IdleConnTimeout: 30 * time.Second, TLSHandshakeTimeout: 8 * time.Second, ForceAttemptHTTP2: true}

// Respect a network proxy configured by the device (e.g. a managed desktop).
// The web page cannot supply a proxy, headers or credentials. The proxy
// handles CONNECT resolution, so check public DNS for each hop here too.
type metadataNetwork struct{}

var systemTransport = &http.Transport{
	Proxy: http.ProxyFromEnvironment, MaxConnsPerHost: 3, MaxIdleConns: 10,
	IdleConnTimeout: 30 * time.Second, TLSHandshakeTimeout: 8 * time.Second, ForceAttemptHTTP2: true,
}

func (metadataNetwork) RoundTrip(req *http.Request) (*http.Response, error) {
	proxy, err := http.ProxyFromEnvironment(req)
	if err != nil {
		return nil, err
	}
	if proxy == nil {
		return sourceTransport.RoundTrip(req)
	}
	if proxy.User != nil || (proxy.Scheme != "https" && proxy.Scheme != "http") {
		return nil, badMetadata
	}
	ips, err := net.DefaultResolver.LookupNetIP(req.Context(), "ip", req.URL.Hostname())
	if err != nil || len(ips) == 0 {
		return nil, badMetadata
	}
	for _, ip := range ips {
		if !publicMetadataIP(ip) {
			return nil, badMetadata
		}
	}
	return systemTransport.RoundTrip(req)
}

// Never expose raw transport errors, host IPs, URLs or response bodies to the frame.
func sourceFailure(err error) string {
	var dns *net.DNSError
	var cert *tls.CertificateVerificationError
	var netErr net.Error
	switch {
	case errors.As(err, &dns):
		return "DNS"
	case errors.As(err, &cert):
		return "TLS"
	case errors.As(err, &netErr) && netErr.Timeout():
		return "TIMEOUT"
	}
	var status sourceHTTPError
	if errors.As(err, &status) && status >= 400 && status < 600 {
		return status.Error()
	}
	return "NETWORK"
}

type sourceHTTPError int

func (e sourceHTTPError) Error() string { return "HTTP " + strconv.Itoa(int(e)) }

func sourceRead(ctx context.Context, id, raw string) (string, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, raw, nil)
	if err != nil || !validMetadataLink(id, req.URL) {
		return "", badMetadata
	}
	select {
	case metadataSlots <- struct{}{}:
		defer func() { <-metadataSlots }()
	case <-ctx.Done():
		return "", ctx.Err()
	}
	client := http.Client{Transport: metadataNetwork{}, Timeout: 16 * time.Second, CheckRedirect: func(r *http.Request, prior []*http.Request) error {
		if len(prior) > 3 || !validMetadataLink(id, r.URL) {
			return badMetadata
		}
		return nil
	}}
	req.Header.Set("Accept", "text/html,application/json")
	req.Header.Set("User-Agent", "MangaAutoTranslate/1.14 (+https://github.com/amirwolf512k/Manga-AutoTranslate)")
	if sourceHosts[id] == "weebcentral.com" {
		req.Header.Set("HX-Request", "true")
	}
	res, err := client.Do(req)
	if err != nil {
		return "", err
	}
	defer res.Body.Close()
	const limit = 6 << 20
	typ, _, _ := strings.Cut(strings.ToLower(res.Header.Get("Content-Type")), ";")
	if res.StatusCode != http.StatusOK {
		return "", sourceHTTPError(res.StatusCode)
	}
	typ = strings.TrimSpace(typ)
	if res.ContentLength > limit || (typ != "text/html" && typ != "application/json" && typ != "text/plain" && typ != "application/xhtml+xml") {
		return "", badMetadata
	}
	b, err := io.ReadAll(io.LimitReader(res.Body, limit+1))
	if err != nil || len(b) > limit {
		return "", badMetadata
	}
	return string(b), nil
}
