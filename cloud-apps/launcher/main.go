package main

import (
	"context"
	_ "embed"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"time"
)

//go:embed index.html
var page []byte
var cli string

type state struct {
	Name, Repo, Code, Message, Busy string
	Run, UnconfirmedRun             int64
	Endpoint                        endpoint
	ForkCheck                       forkCheck
}
type account struct {
	sync.Mutex
	state
	dir    string
	cancel context.CancelFunc
}

func (a *account) view() state {
	a.Lock()
	defer a.Unlock()
	if a.Endpoint.Expires > 0 && a.Endpoint.Expires <= time.Now().Unix() {
		a.Endpoint = endpoint{}
		a.Message = "expired"
		a.Run = 0
	}
	return a.state
}
func writePrivate(path string, b []byte) error {
	f, err := os.CreateTemp(filepath.Dir(path), ".tmp-")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.Write(b)
	if e := f.Close(); err == nil {
		err = e
	}
	if err == nil {
		err = os.Rename(f.Name(), path)
	}
	return err
}
func (a *account) update(fn func(*state)) {
	a.Lock()
	defer a.Unlock()
	fn(&a.state)
	stored := a.state
	stored.Code = ""
	stored.Busy = ""
	data, _ := json.Marshal(stored)
	if writePrivate(filepath.Join(a.dir, "session.json"), data) != nil {
		a.Message = "noSave"
	}
}
func (a *account) say(s string) { a.update(func(v *state) { v.Message = s }) }

// Keep cancellation bounded even when the start context has already expired.
// A network failure must not leave the local account locked on an old run.
func (a *account) stop(ctx context.Context) error {
	v := a.view()
	if v.Run == 0 {
		v.Run = v.UnconfirmedRun
	}
	a.update(func(s *state) {
		s.Endpoint = endpoint{}
		s.Run = 0
		s.UnconfirmedRun = v.Run
		s.Message = "stopping"
	})
	ctx, cancel := context.WithTimeout(ctx, 25*time.Second)
	defer cancel()
	if v.Run > 0 {
		if err := a.cancelPreview(ctx, v); err != nil {
			a.say("cancelUnconfirmed")
			return errors.New("cancelUnconfirmed")
		}
	}
	a.update(func(s *state) { s.UnconfirmedRun = 0; s.Message = "closed" })
	return nil
}

func (a *account) cancelPreview(ctx context.Context, v state) error {
	path := "repos/" + v.Name + "/" + v.repoName() + "/actions/runs/" + strconv.FormatInt(v.Run, 10)
	requested, forced, conflictSeen := false, false, false
	for attempt := 0; attempt < 9; attempt++ {
		if attempt > 0 {
			if err := pause(ctx, time.Duration(min(attempt, 3))*time.Second); err != nil {
				return err
			}
		}
		var j run
		if err := a.get(ctx, path, &j); err != nil {
			if (err == offline || err == missing) && attempt < 2 {
				continue
			}
			return err
		}
		if j.ID != v.Run || j.Event != "workflow_dispatch" || j.Branch != "main" ||
			(j.Path != ".github/workflows/manga-web.yml" && j.Path != bridgePath) || j.Attempt != 1 ||
			!strings.EqualFold(j.Actor.Login, v.Name) {
			return access
		}
		if j.Status == "completed" {
			return nil
		}
		// A 202 acknowledges the request only. Wait for the same dispatch
		// to complete before clearing its ID, including on a second Stop.
		if requested || (conflictSeen && j.Status != "queued") {
			continue
		}
		suffix := "/cancel"
		if conflictSeen && j.Status == "queued" && !forced {
			suffix = "/force-cancel"
			forced = true
		}
		err := a.call(ctx, nil, "api", "-X", "POST", path+suffix)
		if err == nil {
			requested = true
			continue
		}
		if err == offline && attempt < 2 {
			continue
		}
		if err != conflict || forced {
			return err
		}
		conflictSeen = true
		// A conflict may also mean that completion raced cancellation.
	}
	return conflict
}

func (a *account) action(op string) bool {
	a.Lock()
	defer a.Unlock()
	if a.Busy != "" {
		if op == "stop" && a.cancel != nil && a.Busy != "stop" {
			a.Busy = "stop"
			a.Message = "stopping"
			a.cancel()
			return true
		}
		return false
	}
	var fn func(context.Context) error
	switch op {
	case "login":
		if a.Name != "" {
			return false
		}
		fn = a.login
	case "start":
		if a.Name == "" || a.Run != 0 {
			return false
		}
		fn = a.start
	case "stop":
		fn = a.stop
	case "logout":
		if a.Name == "" || a.Run != 0 {
			return false
		}
		fn = func(ctx context.Context) error {
			if err := a.call(ctx, nil, "auth", "logout", "--hostname", "github.com", "--user", a.view().Name); err != nil {
				return err
			}
			a.update(func(s *state) { *s = state{Busy: "logout"} })
			return nil
		}
	default:
		return false
	}
	ctx, done := context.WithTimeout(context.Background(), 20*time.Minute)
	a.cancel = done
	a.Busy = op
	a.Message = "connectingGit"
	if op == "stop" {
		a.Message = "stopping"
	}
	go func() {
		defer done()
		err := fn(ctx)
		if ctx.Err() != nil && op != "stop" {
			err = errors.New("cancelled")
			if ctx.Err() == context.DeadlineExceeded {
				err = errors.New("timeout")
			}
		}
		// Check for a late Stop under the same lock as completion. A response
		// can arrive after the click but before the start goroutine exits.
		pendingStop := false
		finish := func(s *state) {
			if op != "stop" && s.Run != 0 && (ctx.Err() != nil || s.Busy == "stop") {
				pendingStop = true
				s.Busy = "stop"
				return
			}
			a.cancel = nil
			s.Busy = ""
			s.Code = ""
			if err != nil {
				s.Message = err.Error()
			}
		}
		a.update(finish)
		if pendingStop {
			err = a.stop(context.Background())
			a.update(finish)
		}
	}()
	return true
}

var savedKeys = strings.Fields("mtSourceModeV2 mtAdult mangaLiveFabPos2 mangaLiveOv mangaRdrFab manga_prov_keys_v1 mt.ui mt.target mt.targetDir mt.promptStyle mt.userPrompt mtV2Library mtV2Read mtV2History mtV2Lang mtV2Status mtV2Sort mtV2Order mtPinnedSources mtPinnedMeta manga_keys_v1 manga_custom_models manga_autotranslate_form_v2")

func sanitize(data map[string]string) map[string]string {
	result := map[string]string{}
	for _, k := range savedKeys {
		v, ok := data[k]
		if !ok {
			continue
		}
		if k == "manga_autotranslate_form_v2" {
			var form map[string]any
			if json.Unmarshal([]byte(v), &form) != nil || form == nil {
				continue
			}
			for _, name := range []string{"sid", "inp", "_jobLog", "_jobBtn", "_jobRunning", "cookies", "cookie"} {
				delete(form, name)
			}
			b, _ := json.Marshal(form)
			v = string(b)
		}
		result[k] = v
	}
	return result
}

type controller struct {
	storage         sync.Mutex
	updates         updater
	slots           [3]*account
	host, key, base string
}

func (c *controller) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Referrer-Policy", "no-referrer")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-src https:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
	if r.Host != c.host {
		http.Error(w, "", 403)
		return
	}
	if r.URL.Path == "/" && r.Method == "GET" {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write(page)
		return
	}
	if r.URL.Path != "/api" || r.Method != "POST" || r.Header.Get("Origin") != "http://"+c.host || r.Header.Get("X-Cloud") != c.key {
		http.Error(w, "", 403)
		return
	}
	var in struct {
		Op        string
		Slot      int
		URL       string
		Data      map[string]string
		Removed   []string
		Language  string
		Preferred []string
		Source    string
	}
	if json.NewDecoder(http.MaxBytesReader(w, r.Body, 8<<20)).Decode(&in) != nil || in.Slot < 0 || in.Slot >= len(c.slots) {
		http.Error(w, "", 400)
		return
	}
	a := c.slots[in.Slot]
	w.Header().Set("Content-Type", "application/json")
	v := a.view()
	switch in.Op {
	case "sourceRead":
		body, err := sourceRead(r.Context(), in.Source, in.URL)
		if err != nil {
			w.Header().Set("X-Source-Error", sourceFailure(err))
			http.Error(w, "", http.StatusBadGateway)
			return
		}
		json.NewEncoder(w).Encode(body)
		return
	case "language":
		c.language(w, in.Language, in.Preferred)
		return
	case "updateCheck", "updateDownload", "updateUniversal", "updateState":
		if in.Op != "updateState" {
			c.updates.begin(in.Op != "updateCheck", in.Op == "updateUniversal")
		}
		json.NewEncoder(w).Encode(c.updates.view())
		return
	case "status":
		var all []state
		for _, s := range c.slots {
			all = append(all, s.view())
		}
		json.NewEncoder(w).Encode(map[string]any{"slots": all, "keys": savedKeys, "android": runtime.GOOS == "android", "windows": runtime.GOOS == "windows"})
		return
	case "device":
		if v.Code == "" {
			http.Error(w, "", 403)
			return
		}
		go func() {
			if !openURL("https://github.com/login/device") && a.view().Code == v.Code {
				a.say("noBrowser")
			}
		}()
	case "site", "directSite":
		u, err := url.Parse(in.URL)
		if err != nil || u.Hostname() == "" || u.User != nil || u.Scheme != "https" || (in.Op == "site" && v.Endpoint.URL == "") {
			http.Error(w, "", 400)
			return
		}
		go openURL(u.String())
	case "load", "save", "directLoad", "directSave":
		if in.Op == "load" || in.Op == "save" {
			if v.Endpoint.URL == "" || in.URL != v.Endpoint.URL || !username.MatchString(v.Name) {
				http.Error(w, "", 403)
				return
			}
		} else if u, err := url.Parse(in.URL); err != nil || u.Scheme != "https" || u.User != nil || u.Hostname() == "" || u.Path != "" || u.RawQuery != "" || u.Fragment != "" {
			http.Error(w, "", 403)
			return
		}
		save := in.Op == "save" || in.Op == "directSave"
		data, err := c.profile(save, in.Data, in.Removed)
		if err != nil {
			http.Error(w, "", 500)
			return
		}
		if !save {
			raw, _ := json.Marshal(data)
			w.Write(raw)
			return
		}

	default:
		if !a.action(in.Op) {
			http.Error(w, "", 409)
			return
		}
	}
	fmt.Fprint(w, "{}")
}
func main() {
	exe, err := os.Executable()
	if err != nil {
		panic(err)
	}
	dir := filepath.Dir(exe)
	base, err := os.UserConfigDir()
	if err != nil {
		panic(err)
	}
	c := &controller{base: filepath.Join(base, "MangaCloud"), key: nonce() + nonce()}
	c.updates.dir = dir
	for i := range c.slots {
		a := &account{dir: filepath.Join(c.base, strconv.Itoa(i))}
		if err = os.MkdirAll(a.dir, 0700); err != nil {
			panic(err)
		}
		if b, e := os.ReadFile(filepath.Join(a.dir, "session.json")); e == nil {
			json.Unmarshal(b, &a.state)
			// Pre-648 saved localized prose, which cannot follow language switches.
			if strings.IndexFunc(a.Message, func(r rune) bool { return r > 127 }) >= 0 {
				a.Message = ""
				if a.Name != "" {
					a.Message = "readyStart"
				}
				if a.Endpoint.URL != "" {
					a.Message = "webReady"
				}
			}
		}
		c.slots[i] = a
	}
	cli = filepath.Join(dir, "tools", "gh")
	if runtime.GOOS == "windows" {
		cli += ".exe"
	} else if runtime.GOOS == "android" {
		cli = filepath.Join(dir, "libgh.so")
	}
	if _, err := os.Stat(cli); runtime.GOOS != "android" && os.IsNotExist(err) {
		cli = filepath.Join(dir, filepath.Base(cli))
	}
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	c.host = ln.Addr().String()
	link := "http://" + c.host + "/#" + c.key
	srv := &http.Server{Handler: c, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 20 * time.Second}
	if runtime.GOOS == "android" || os.Getenv("MANGA_CLOUD_TEST") == "1" {
		fmt.Println(link)
		srv.Serve(ln)
		return
	}
	go srv.Serve(ln)
	var shell *exec.Cmd
	if runtime.GOOS == "windows" {
		shell = exec.Command(filepath.Join(dir, "MangaShell.exe"), link)
	} else {
		shell = exec.Command(filepath.Join(dir, "MangaShell"), "--url="+link, "--enable-native-api=false")
	}
	shell.Dir = dir
	if shell.Run() != nil {
		openURL(link)
		select {}
	}
	// Wait for any in-progress file replacement before leaving the process.
	c.updates.install.Lock()
	c.updates.install.Unlock()
}
