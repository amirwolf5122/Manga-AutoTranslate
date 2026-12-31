package aistudio

import (
        "context"
        "crypto/sha256"
        "encoding/hex"
        "encoding/json"
        "errors"
        "fmt"
        "io"
        "maps"
        "net"
        "net/http"
        "net/url"
        "os"
        "path/filepath"
        "runtime"
        "strings"
        "sync"
        "time"

        "github.com/Mag1cFall/AIStudio2API/internal/camoufoxnative"
        appconfig "github.com/Mag1cFall/AIStudio2API/internal/config"
        "github.com/Mag1cFall/AIStudio2API/internal/waa"
)

var (
        dnsOnce      sync.Once
        dnsServers   []string
        dnsOnAndroid bool
)

func systemDNSServers() ([]string, bool) {
        dnsOnce.Do(func() {
                dnsOnAndroid = androidRuntime()
                dnsServers = resolvConfServers("/etc/resolv.conf")
        })
        return dnsServers, dnsOnAndroid
}

// androidRuntime reports whether the process runs inside the Android app
// sandbox. The shipped binaries are built with GOOS=linux, so detection must
// be filesystem based: every Android ships /system/bin/linker64 (64-bit) or
// /system/bin/linker (32-bit), desktop Linux does not.
// os.Stat is safe inside untrusted_app (stat/fstatat are allowed by Android's
// seccomp filter and os.Stat already runs at startup for the state file);
// os/exec is NOT — its executable lookup probes with faccessat2, which
// Android's seccomp filter blocks, killing the process with SIGSYS. Never
// shell out (getprop and friends) from this package at runtime.
func androidRuntime() bool {
        if runtime.GOOS == "android" {
                return true
        }
        for _, probe := range []string{"/system/bin/linker64", "/system/bin/linker"} {
                if _, err := os.Stat(probe); err == nil {
                        return true
                }
        }
        return false
}

// resolvConfServers parses "nameserver" entries from a resolv.conf file.
// Android has no /etc/resolv.conf (returns nil) — the custom resolver Dial
// then falls through to the public DNS fallbacks. Loopback stubs (systemd
// 127.0.0.53) are skipped as explicit servers; on desktop the default
// resolver address is still tried first by the Dial below.
func resolvConfServers(path string) []string {
        raw, err := os.ReadFile(path)
        if err != nil {
                return nil
        }
        var servers []string
        for _, line := range strings.Split(string(raw), "\n") {
                fields := strings.Fields(line)
                if len(fields) != 2 || !strings.EqualFold(fields[0], "nameserver") {
                        continue
                }
                parsed := net.ParseIP(fields[1])
                if parsed == nil || parsed.IsLoopback() {
                        continue
                }
                server := net.JoinHostPort(fields[1], "53")
                dup := false
                for _, existing := range servers {
                        if existing == server {
                                dup = true
                                break
                        }
                }
                if !dup {
                        servers = append(servers, server)
                }
        }
        return servers
}

func init() {
        net.DefaultResolver = &net.Resolver{
                PreferGo: true,
                Dial: func(ctx context.Context, network, address string) (net.Conn, error) {
                        servers, onAndroid := systemDNSServers()
                        candidates := []string{}
                        if !onAndroid {
                                candidates = append(candidates, address)
                        }
                        candidates = append(candidates, servers...)
                        candidates = append(candidates, "8.8.8.8:53", "1.1.1.1:53", "8.8.4.4:53", "9.9.9.9:53", "[2001:4860:4860::8888]:53", "[2606:4700:4700::1111]:53")
                        var lastErr error
                        for _, server := range candidates {
                                dialer := &net.Dialer{Timeout: 5 * time.Second}
                                conn, err := dialer.DialContext(ctx, network, server)
                                if err == nil {
                                        return conn, nil
                                }
                                lastErr = err
                        }
                        if lastErr == nil {
                                lastErr = errors.New("no DNS server reachable")
                        }
                        return nil, lastErr
                },
        }
}

type ProofSolverOptions struct {
        Page camoufoxnative.Options
        SkipPage bool
}

type ProofSolver struct {
        mu        sync.Mutex
        options   ProofSolverOptions
        runtime   *goWAARuntime
        vm        *waa.Runtime
        vmExpires time.Time
        chat      []json.RawMessage
        apiKey    string
}

func NewProofSolver(ctx context.Context, options ProofSolverOptions) (*ProofSolver, error) {
        page := options.Page
        if page.Model == "" {
                return nil, errors.New("ProofSolver: missing page model")
        }
        storage, err := LoadStorageState(page.StorageStatePath)
        if err != nil {
                return nil, err
        }
        client, err := newGoWAAHTTPClient(page.Proxy)
        if err != nil {
                return nil, err
        }
        cache, err := loadPageCache(page.StorageStatePath)
        if err != nil {
                return nil, err
        }
        runtime, fingerprint, err := pageRuntime(page, client, &sessionCookies{state: storage}, cache)
        if err != nil {
                return nil, err
        }
        runtime.pageURL += "?model=" + url.QueryEscape(page.Model) + "&temporary=true"
        runtime.profile.PageURL = runtime.pageURL
        runtime.profile.HasFocus = true
        runtime.profile.Locale, _ = fingerprint["navigator.language"].(string)
        runtime.profile.TimeZone, _ = fingerprint["timezone"].(string)
        runtime.profile.LocalStorage = map[string]string{}
        for _, origin := range runtime.cookies().Origins {
                if origin.Origin != aiStudioOrigin {
                        continue
                }
                for _, item := range origin.LocalStorage {
                        runtime.profile.LocalStorage[item.Name] = item.Value
                }
        }
        if runtime.storage, err = loadPageStorage(page.StorageStatePath); err != nil {
                return nil, err
        }
        maps.Copy(runtime.profile.LocalStorage, runtime.storage.snapshot())
        appVersion, _ := fingerprint["navigator.appVersion"].(string)
        platform, _ := fingerprint["navigator.platform"].(string)
        runtime.clientDetails = clientDetails(appVersion, platform, runtime.userAgent)
        runtime.cacheDirectory = filepath.Join(filepath.Dir(filepath.Dir(page.StorageStatePath)), appconfig.WAAInterpreterCacheName)
        apiKey := ""
        if options.SkipPage {
                now := time.Now()
                runtime.pageLoaded = now
                runtime.profile.NavigationStart = now
        } else {
                var document pageDocument
                apiKey, document, err = runtime.loadPage(ctx)
                if err != nil {
                        return nil, fmt.Errorf("load AI Studio page: %w", err)
                }
                runtime.uiLocale = uiLocale(document.frontendBundle())
                runtime.pageLang = strings.TrimSpace(document.lang)
        }
        runtime.serviceStreamz = runtime.newStreamz(nil)
        var challenge waa.Challenge
        if options.SkipPage {
                challenge, err = runtime.createChallengeTolerant(ctx, nil)
        } else {
                challenge, err = runtime.createChallenge(ctx, nil)
        }
        if err != nil {
                return nil, fmt.Errorf("Waa/Create: %w", err)
        }
        vm, err := runtime.startVM(ctx, challenge)
        if err != nil {
                return nil, err
        }
        if err := vm.Settle(ctx); err != nil {
                runtime.closeVM(vm)
                return nil, err
        }
        solver := &ProofSolver{options: options, runtime: runtime, apiKey: apiKey}
        solver.vm, solver.vmExpires = vm, time.Now().Add(waaLifetime)
        return solver, nil
}

func (solver *ProofSolver) Close() {
        solver.mu.Lock()
        defer solver.mu.Unlock()
        if solver.vm != nil {
                solver.runtime.closeVM(solver.vm)
                solver.vm = nil
        }
        solver.runtime.closeTelemetry()
        solver.runtime.closeBackground()
}

func (solver *ProofSolver) APIKey() string {
        return solver.apiKey
}

func (solver *ProofSolver) SolveProof(ctx context.Context, digest string, prompt string, contents []json.RawMessage) (string, error) {
        solver.mu.Lock()
        defer solver.mu.Unlock()
        if solver.vm == nil || !time.Now().Before(solver.vmExpires) {
                previous := solver.vm
                vm, err := solver.runtime.nextVM(ctx, previous)
                if err != nil {
                        return "", fmt.Errorf("rebuild WAA VM: %w", err)
                }
                if previous != nil {
                        solver.runtime.closeVM(previous)
                }
                solver.vm, solver.vmExpires = vm, time.Now().Add(waaLifetime)
                solver.chat = nil
        }
        var newChat func(at time.Time)
        if contents == nil || camoufoxnative.StartsNewChat(solver.chat, contents) {
                if solver.runtime.analytics != nil {
                        newChat = solver.runtime.newChat
                } else {
                        newChat = func(time.Time) {}
                }
        }
        proof, err := solver.vm.RunProofAfter(ctx, digest, prompt, newChat, nil, pickedPause)
        if err != nil {
                return "", fmt.Errorf("generate fresh WAA proof: %w", err)
        }
        if !strings.HasPrefix(proof, "!") {
                return "", errors.New("fresh WAA proof has an invalid prefix")
        }
        if len(contents) > 0 {
                solver.chat = contents
        }
        return proof, nil
}

func (solver *ProofSolver) SolveBody(ctx context.Context, body []byte) (string, string, string, error) {
        contents := generateContents(body)
        prompt, _ := camoufoxnative.GeneratePrompt(body)
        binding := WireBindingPrompt(body)
        sum := sha256.Sum256([]byte(binding))
        digest := hex.EncodeToString(sum[:])
        proof, err := solver.SolveProof(ctx, digest, prompt, contents)
        if err != nil {
                return "", "", "", err
        }
        return proof, prompt, digest, nil
}

func (runtime *goWAARuntime) createChallengeTolerant(ctx context.Context, refresh []string) (waa.Challenge, error) {
        requestBody := append([]string{waaRequestKey}, refresh...)
        body, _ := json.Marshal(requestBody)
        headers, err := runtime.rpcHeaders(waaAPIKey)
        if err != nil {
                return waa.Challenge{}, err
        }
        response, err := runtime.do(ctx, http.MethodPost, waaCreateURL, body, headers)
        if err != nil {
                return waa.Challenge{}, fmt.Errorf("call Waa/Create: %w", err)
        }
        defer response.Body.Close()
        raw, err := io.ReadAll(response.Body)
        if err != nil {
                return waa.Challenge{}, err
        }
        if response.StatusCode != http.StatusOK {
                return waa.Challenge{}, fmt.Errorf("Waa/Create returned HTTP %d: %s", response.StatusCode, strings.TrimSpace(string(raw)))
        }
        return waa.ParseChallenge(raw)
}

func WireBindingPrompt(body []byte) string {
        contents := generateContents(body)
        values := make([]string, 0, 8)
        for _, content := range contents {
                var turn []json.RawMessage
                if json.Unmarshal(content, &turn) != nil || len(turn) == 0 {
                        continue
                }
                var parts [][]json.RawMessage
                if json.Unmarshal(turn[0], &parts) != nil {
                        continue
                }
                for _, part := range parts {
                        if len(part) > 1 {
                                var text string
                                if json.Unmarshal(part[1], &text) == nil && text != "" {
                                        values = append(values, text)
                                        continue
                                }
                        }
                        if len(part) > 2 {
                                var blob []string
                                if json.Unmarshal(part[2], &blob) == nil && len(blob) > 1 && blob[1] != "" {
                                        values = append(values, blob[1])
                                        continue
                                }
                        }
                        if len(part) > 5 {
                                var file []string
                                if json.Unmarshal(part[5], &file) == nil && len(file) > 0 && file[0] != "" {
                                        values = append(values, file[0])
                                }
                        }
                }
        }
        return strings.Join(values, " ")
}
