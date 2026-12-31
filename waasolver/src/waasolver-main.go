package main

import (
        "context"
        "crypto/sha256"
        "encoding/hex"
        "encoding/json"
        "errors"
        "flag"
        "fmt"
        "io"
        "log/slog"
        "net/http"
        "os"
        "os/signal"
        "path/filepath"
        "slices"
        "strings"
        "sync"
        "syscall"
        "time"
        "unicode"

        "github.com/Mag1cFall/AIStudio2API/internal/aistudio"
        "github.com/Mag1cFall/AIStudio2API/internal/camoufoxnative"
        "github.com/Mag1cFall/AIStudio2API/internal/i18n"
)

type proofRequest struct {
        Body   json.RawMessage `json:"body"`
        Prompt string          `json:"prompt"`
        Digest string          `json:"digest"`
}

type service struct {
        mu      sync.Mutex
        solver  *aistudio.ProofSolver
        options aistudio.ProofSolverOptions

        rebuilding bool
        lastError  string
        lang       string
}

func (svc *service) current() *aistudio.ProofSolver {
        svc.mu.Lock()
        defer svc.mu.Unlock()
        return svc.solver
}

func (svc *service) translate(text string) string {
        return i18n.Translate(svc.lang, text)
}

func main() {
        listen := flag.String("listen", "127.0.0.1:8787", "HTTP listen address")
        dataDir := flag.String("data", "waasolver-data", "directory for account state and interpreter cache")
        cookie := flag.String("cookie", "", "Cookie request header (single line)")
        cookieFile := flag.String("cookie-file", "", "Cookie file: request header, Cookie-Editor JSON export or Netscape cookies.txt")
        stateFile := flag.String("state", "", "path to an existing storage-state.json (default auth/<label>/storage-state.json)")
        label := flag.String("label", "default", "account directory name")
        model := flag.String("model", "gemini-3.5-flash-lite", "model ID used for the page load")
        locale := flag.String("locale", "en-US", "account locale")
        timezone := flag.String("timezone", "UTC", "account timezone")
        proxy := flag.String("proxy", "", "HTTP, HTTPS or SOCKS5 proxy for the account egress")
        authUser := flag.Int("authuser", 0, "Google multi-account session number")
        timeout := flag.Duration("timeout", 5*time.Minute, "deadline for one proof")
        skipPage := flag.Bool("skip-page", false, "debug: skip the site page load and create the VM directly (proof may be rejected upstream)")
        lang := flag.String("lang", "en", "log and error language: "+strings.Join(i18n.Locales, ", "))
        flag.Parse()

        if !slices.Contains(i18n.Locales, *lang) {
                fatal(*lang, fmt.Errorf("unsupported language (use one of %s)", strings.Join(i18n.Locales, ", ")))
        }
        slog.SetDefault(slog.New(slog.NewTextHandler(os.Stderr, &slog.HandlerOptions{
                ReplaceAttr: func(groups []string, attr slog.Attr) slog.Attr {
                        if len(groups) > 0 {
                                return attr
                        }
                        if attr.Key == slog.MessageKey || attr.Key == "error" {
                                return slog.String(attr.Key, i18n.Translate(*lang, attr.Value.String()))
                        }
                        if attr.Value.Kind() == slog.KindString {
                                if text := attr.Value.String(); hasHan(text) {
                                        return slog.String(attr.Key, i18n.Translate(*lang, text))
                                }
                        }
                        return attr
                },
        })))

        if *stateFile == "" {
                *stateFile = filepath.Join(*dataDir, "auth", *label, "storage-state.json")
        }
        if err := os.MkdirAll(filepath.Dir(*stateFile), 0o700); err != nil {
                fatal("create account directory", err)
        }

        if *cookie != "" || *cookieFile != "" {
                text := *cookie
                if text == "" {
                        raw, err := os.ReadFile(*cookieFile)
                        if err != nil {
                                fatal("read cookie file", err)
                        }
                        text = string(raw)
                }
                if err := saveCookieState(*stateFile, text); err != nil {
                        fatal("import cookie", err)
                }
                slog.Info("account state saved from cookie", "path", *stateFile)
        }
        if _, err := os.Stat(*stateFile); err != nil {
                fatal("missing account state — provide it with -cookie, -cookie-file or -state", err)
        }

        page := camoufoxnative.Options{
                StorageStatePath: *stateFile,
                Model:            *model,
                Locale:           *locale,
                Timezone:         *timezone,
                Proxy:            strings.TrimSpace(*proxy),
                AuthUser:         *authUser,
                StartupProgress: func(stage camoufoxnative.StartupStage) {
                        slog.Info("startup", "stage", string(stage))
                },
        }
        svc := &service{options: aistudio.ProofSolverOptions{Page: page, SkipPage: *skipPage}, lang: *lang}

        ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
        defer stop()

        slog.Info("starting WAA VM (loading page, Waa/Create, interpreter, BotGuard program)…")
        started := time.Now()
        solver, err := aistudio.NewProofSolver(ctx, svc.options)
        if err != nil {
                fatal("start WAA VM", err)
        }
        svc.solver = solver
        slog.Info("WAA VM ready", "took", time.Since(started).Round(time.Millisecond), "api_key", solver.APIKey())

        mux := http.NewServeMux()
        mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
                svc.mu.Lock()
                ready, rebuilding, lastError := svc.solver != nil, svc.rebuilding, svc.lastError
                svc.mu.Unlock()
                writeJSON(w, http.StatusOK, map[string]any{"ok": true, "ready": ready, "rebuilding": rebuilding, "error": svc.translate(lastError)})
        })
        mux.HandleFunc("POST /proof", func(w http.ResponseWriter, r *http.Request) {
                var request proofRequest
                if err := json.NewDecoder(io.LimitReader(r.Body, 32<<20)).Decode(&request); err != nil {
                        writeJSON(w, http.StatusBadRequest, map[string]any{"error": "request is not JSON: " + err.Error()})
                        return
                }
                if len(request.Body) == 0 {
                        writeJSON(w, http.StatusBadRequest, map[string]any{"error": "missing body (GenerateContent wire array)"})
                        return
                }
                solver := svc.current()
                if solver == nil {
                        writeJSON(w, http.StatusServiceUnavailable, map[string]any{"error": "WAA VM is (re)starting, retry shortly"})
                        return
                }
                callCtx, cancel := context.WithTimeout(r.Context(), *timeout)
                defer cancel()
                proof, prompt, digest, err := solver.SolveBody(callCtx, request.Body)
                if err != nil {
                        writeJSON(w, http.StatusBadGateway, map[string]any{"error": svc.translate(err.Error())})
                        return
                }
                writeJSON(w, http.StatusOK, map[string]any{"proof": proof, "digest": digest, "prompt": prompt})
        })
        mux.HandleFunc("POST /prompt", func(w http.ResponseWriter, r *http.Request) {
                var request proofRequest
                if err := json.NewDecoder(io.LimitReader(r.Body, 4<<20)).Decode(&request); err != nil {
                        writeJSON(w, http.StatusBadRequest, map[string]any{"error": "request is not JSON: " + err.Error()})
                        return
                }
                if strings.TrimSpace(request.Prompt) == "" {
                        writeJSON(w, http.StatusBadRequest, map[string]any{"error": "missing prompt"})
                        return
                }
                digest := strings.ToLower(strings.TrimSpace(request.Digest))
                if digest == "" {
                        digest = sha256Hex(request.Prompt)
                }
                solver := svc.current()
                if solver == nil {
                        writeJSON(w, http.StatusServiceUnavailable, map[string]any{"error": "WAA VM is (re)starting, retry shortly"})
                        return
                }
                callCtx, cancel := context.WithTimeout(r.Context(), *timeout)
                defer cancel()
                proof, err := solver.SolveProof(callCtx, digest, request.Prompt, nil)
                if err != nil {
                        writeJSON(w, http.StatusBadGateway, map[string]any{"error": svc.translate(err.Error())})
                        return
                }
                writeJSON(w, http.StatusOK, map[string]any{"proof": proof, "digest": digest, "prompt": request.Prompt})
        })
        mux.HandleFunc("POST /cookie", func(w http.ResponseWriter, r *http.Request) {
                text := cookieRequestText(r)
                if strings.TrimSpace(text) == "" {
                        writeJSON(w, http.StatusBadRequest, map[string]any{"error": "missing cookie"})
                        return
                }
                if err := saveCookieState(*stateFile, text); err != nil {
                        writeJSON(w, http.StatusBadRequest, map[string]any{"error": "parse cookie: " + svc.translate(err.Error())})
                        return
                }
                svc.mu.Lock()
                if svc.rebuilding {
                        svc.mu.Unlock()
                        writeJSON(w, http.StatusConflict, map[string]any{"error": "rebuild already in progress"})
                        return
                }
                previous := svc.solver
                svc.solver, svc.rebuilding, svc.lastError = nil, true, ""
                svc.mu.Unlock()
                if previous != nil {
                        previous.Close()
                }
                slog.Info("cookie replaced, rebuilding WAA VM…")
                started := time.Now()
                solver, err := aistudio.NewProofSolver(r.Context(), svc.options)
                svc.mu.Lock()
                svc.rebuilding = false
                if err != nil {
                        svc.lastError = err.Error()
                        svc.mu.Unlock()
                        slog.Error("WAA VM rebuild failed", "error", err)
                        writeJSON(w, http.StatusBadGateway, map[string]any{"error": svc.translate(err.Error()), "ready": false})
                        return
                }
                svc.solver = solver
                svc.mu.Unlock()
                slog.Info("WAA VM ready", "took", time.Since(started).Round(time.Millisecond))
                writeJSON(w, http.StatusOK, map[string]any{"ok": true, "message": "cookie imported, WAA VM rebuilt", "ready": true})
        })

        server := &http.Server{Addr: *listen, Handler: mux, ReadHeaderTimeout: 30 * time.Second}
        go func() {
                <-ctx.Done()
                shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
                defer cancel()
                _ = server.Shutdown(shutdownCtx)
        }()
        slog.Info("waasolver ready", "listen", *listen, "endpoints", "GET /health, POST /proof, POST /prompt, POST /cookie")
        if err := server.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
                fatal("HTTP server", err)
        }
}

func cookieRequestText(r *http.Request) string {
        raw, err := io.ReadAll(io.LimitReader(r.Body, 4<<20))
        if err != nil {
                return ""
        }
        text := strings.TrimSpace(string(raw))
        if strings.HasPrefix(text, "{") {
                var payload struct {
                        Cookie string `json:"cookie"`
                }
                if json.Unmarshal(raw, &payload) == nil && payload.Cookie != "" {
                        return payload.Cookie
                }
        }
        return text
}

func saveCookieState(stateFile, text string) error {
        state, err := aistudio.ParseCookieText(text)
        if err != nil {
                return err
        }
        return aistudio.WriteStorageState(stateFile, state)
}

func writeJSON(w http.ResponseWriter, status int, value any) {
        w.Header().Set("Content-Type", "application/json; charset=utf-8")
        w.WriteHeader(status)
        _ = json.NewEncoder(w).Encode(value)
}

func sha256Hex(text string) string {
        sum := sha256.Sum256([]byte(text))
        return hex.EncodeToString(sum[:])
}

func fatal(message string, err error) {
        fmt.Fprintf(os.Stderr, "waasolver: %s: %v\n", message, i18n.Translate("en", err.Error()))
        os.Exit(1)
}

func hasHan(text string) bool {
        for _, r := range text {
                if unicode.Is(unicode.Han, r) {
                        return true
                }
        }
        return false
}
