package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"regexp"
	"runtime"
	"strconv"
	"strings"
	"time"
)

const project = "Manga-AutoTranslate"
const upstream = "amirwolf5122/" + project
const workflow = "/actions/workflows/manga-web.yml"

var deviceCode = regexp.MustCompile(`(?i)\b(?:one[- ]time|device|user|verification)\s+code\s*:?\s*([A-Z0-9]{4})[- ]?([A-Z0-9]{4})\b`)
var ansi = regexp.MustCompile("\\x1b\\[[0-9;?]*[ -/]*[@-~]")

// gh can print its browser prompt to either stream without a terminating
// newline. os/exec serializes writes when Stdout and Stderr share this writer.
type loginOutput struct {
	tail, last string
	show       func(string)
}

func (w *loginOutput) Write(p []byte) (int, error) {
	w.tail += string(p)
	if len(w.tail) > 2048 {
		w.tail = w.tail[len(w.tail)-2048:]
	}
	matches := deviceCode.FindAllStringSubmatch(ansi.ReplaceAllString(w.tail, ""), -1)
	if len(matches) > 0 {
		m := matches[len(matches)-1]
		code := strings.ToUpper(m[1] + "-" + m[2])
		if w.last != code {
			w.last = code
			w.show(code)
		}
	}
	return len(p), nil
}

var origin = regexp.MustCompile("^https://[a-zA-Z0-9-]+[.]gradio[.]live$")
var username = regexp.MustCompile("^[A-Za-z0-9-]{1,39}$")
var missing = errors.New("missing")
var access = errors.New("access")
var offline = errors.New("network")
var conflict = errors.New("conflict")

func nonce() string { b := make([]byte, 16); rand.Read(b); return hex.EncodeToString(b) }

func (a *account) command(ctx context.Context, args ...string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, cli, args...)
	hideConsole(cmd)
	cmd.Dir = a.dir
	for _, s := range os.Environ() {
		key, _, _ := strings.Cut(s, "=")
		k := strings.ToUpper(key)
		if strings.HasPrefix(k, "GH_") || strings.HasPrefix(k, "GITHUB_") || strings.HasPrefix(k, "GIT_") || k == "NO_COLOR" {
			continue
		}
		cmd.Env = append(cmd.Env, s)
	}
	cmd.Env = append(cmd.Env, "GH_CONFIG_DIR="+a.dir, "GH_PROMPT_DISABLED=1", "GH_NO_UPDATE_NOTIFIER=1", "NO_COLOR=1", "GH_NO_EXTENSION_UPDATE_NOTIFIER=1")
	return cmd
}

func (a *account) call(ctx context.Context, out any, args ...string) error {
	return a.callInput(ctx, out, nil, args...)
}
func (a *account) callInput(ctx context.Context, out any, input []byte, args ...string) error {
	ctx, done := context.WithTimeout(ctx, 45*time.Second)
	defer done()
	cmd := a.command(ctx, args...)
	if input != nil {
		cmd.Stdin = bytes.NewReader(input)
	}
	data, err := cmd.Output()
	if err != nil {
		var ex *exec.ExitError
		if errors.As(err, &ex) {
			msg := string(ex.Stderr)
			// gh api may put the GitHub error body on stdout. Never display
			// the raw response (which can contain session data).
			detail := strings.ToLower(msg + "\n" + string(data))
			switch {
			case strings.Contains(detail, "scale of github actions usage"),
				strings.Contains(detail, "workflows are not currently being run on this fork"):
				return actionsLimited
			case strings.Contains(msg, "HTTP 429"), strings.Contains(detail, "rate limit exceeded"),
				strings.Contains(detail, "secondary rate limit"):
				return rateLimited
			case len(args) >= 4 && strings.HasSuffix(args[3], "/dispatches") &&
				(strings.Contains(msg, "HTTP 422") || strings.Contains(msg, "HTTP 403")) &&
				(strings.Contains(detail, "actions is disabled") || strings.Contains(detail, "workflow is disabled") || strings.Contains(detail, "workflows have been disabled") || strings.Contains(detail, "workflows on this fork have been disabled")):
				return actionsOff
			case strings.Contains(msg, "HTTP 404"):
				return missing
			case strings.Contains(msg, "HTTP 403"):
				return access
			case strings.Contains(msg, "HTTP 409"):
				return conflict
			case strings.Contains(msg, "HTTP 422"):
				if len(args) < 4 || !strings.HasSuffix(args[3], "/dispatches") {
					return invalidRequest
				}
				// A failed validation does not imply a transient registration delay.
				// Keep account/policy failures out of the dispatch fallback.
				switch {
				case strings.Contains(detail, "disabled"), strings.Contains(detail, "not allowed"), strings.Contains(detail, "suspended"), strings.Contains(detail, "restricted"), strings.Contains(detail, "blocked"):
					return access
				case strings.Contains(detail, "no ref found"), strings.Contains(detail, "workflow_dispatch"), strings.Contains(detail, "workflow not found"):
					return missing
				case strings.Contains(detail, "unexpected inputs"), strings.Contains(detail, "required input"):
					return badInputs
				}
				return invalidRequest
			case strings.Contains(msg, "HTTP 401"), strings.Contains(msg, "gh auth login"):
				return errors.New("relogin")
			}
		}
		return offline
	}
	if out != nil && json.Unmarshal(data, out) != nil {
		return errors.New("invalidReply")
	}
	return nil
}
func (a *account) get(ctx context.Context, path string, out any) error {
	return a.call(ctx, out, "api", path)
}
func (a *account) user(ctx context.Context) (string, error) {
	var u struct{ Login string }
	if err := a.get(ctx, "user", &u); err != nil {
		return "", err
	}
	if !username.MatchString(u.Login) {
		return "", access
	}
	return u.Login, nil
}
func (a *account) login(ctx context.Context) error {
	cmd := a.command(ctx, "auth", "login", "--web", "--hostname", "github.com", "--git-protocol", "https", "--skip-ssh-key", "--scopes", "workflow")
	output := &loginOutput{show: func(code string) {
		if ctx.Err() != nil {
			return
		}
		a.update(func(s *state) { s.Code = code; s.Message = "waiting" })
		if runtime.GOOS == "windows" {
			go func() {
				if !openURL("https://github.com/login/device") && a.view().Code == code {
					a.say("noBrowser")
				}
			}()
		}
	}}
	cmd.Stdout, cmd.Stderr = output, output
	if cmd.Start() != nil {
		return errors.New("cli")
	}
	if cmd.Wait() != nil {
		return errors.New("expiredCode")
	}
	name, err := a.user(ctx)
	if err != nil {
		return err
	}
	a.update(func(s *state) { s.Name = name; s.Code = ""; s.Message = "readyStart" })
	return nil
}
func (a *account) check(ctx context.Context, repo string) error {
	var p struct{ Enabled bool }
	if err := a.get(ctx, repo+"/actions/permissions", &p); err != nil {
		return err
	}
	if !p.Enabled {
		return actionsOff
	}
	return nil
}
func pause(ctx context.Context, d time.Duration) error {
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-time.After(d):
		return nil
	}
}

type repository struct {
	FullName string `json:"full_name"`
	Parent   struct {
		FullName string `json:"full_name"`
	}
}

func (a *account) syncFork(ctx context.Context, owner string) (string, error) {
	var base, head forkRevision
	if err := a.get(ctx, "repos/"+upstream+"/commits/main", &base); err != nil {
		return "", err
	}
	if len(base.SHA) != 40 {
		return "", missing
	}
	if strings.EqualFold(owner+"/"+project, upstream) {
		a.update(func(s *state) { s.Repo = project })
		return base.SHA, nil
	}
	selected, err := a.selectFork(ctx, owner)
	if err != nil {
		return "", err
	}
	a.update(func(s *state) { s.Repo = selected })
	repo := "repos/" + owner + "/" + selected
	for i := 0; i < 8; i++ {
		err = a.get(ctx, repo+"/commits/main", &head)
		if err == nil {
			break
		}
		if err != missing || i == 7 {
			return "", err
		}
		if err = pause(ctx, 2*time.Second); err != nil {
			return "", err
		}
	}
	if len(head.SHA) != 40 {
		return "", missing
	}
	if len(head.Parents) == 2 && head.Parents[1].SHA == base.SHA &&
		head.Commit.Message == syncMessage+base.SHA && head.Commit.Tree.SHA == base.Commit.Tree.SHA && len(base.Commit.Tree.SHA) == 40 {
		return head.SHA, nil
	}
	need, err := a.compareFork(ctx, repo, base.SHA, head.SHA)
	if (err == missing || err == conflict || err == invalidRequest) && base.release() {
		return a.syncSnapshot(ctx, repo, base, head)
	}
	if err != nil || !need {
		return head.SHA, err
	}
	a.say("updatingFork")
	if err = a.call(ctx, nil, "api", "-X", "POST", repo+"/merge-upstream", "-f", "branch=main"); err != nil {
		return "", err
	}
	if head.SHA, err = a.waitForMain(ctx, repo, head.SHA, ""); err != nil {
		return "", err
	}
	need, err = a.compareFork(ctx, repo, base.SHA, head.SHA)
	if err != nil {
		return "", err
	}
	if need {
		return "", conflict
	}
	return head.SHA, nil
}

type run struct {
	Path, Event string
	Branch      string `json:"head_branch"`
	Attempt     int    `json:"run_attempt"`
	Actor       struct{ Login string }
	ID          int64

	SHA    string `json:"head_sha"`
	Status string
}
type endpoint struct {
	URL     string
	Expires int64
	Proof   string
}

// Read the public URL from the running preview step of this dispatch only.
// Never open a URL taken from another run, a log message, or a stale attempt.
type previewJobs struct {
	Jobs []struct {
		RunID  int64  `json:"run_id"`
		SHA    string `json:"head_sha"`
		Status string
		Steps  []struct {
			Name, Status string
			Started      time.Time `json:"started_at"`
		}
	}
}

func (list previewJobs) endpoint(id int64, sha string, now time.Time) (endpoint, error) {
	for _, job := range list.Jobs {
		if job.Status != "in_progress" || job.RunID != id || job.SHA != sha {
			continue
		}
		for _, step := range job.Steps {
			if step.Status != "in_progress" {
				continue
			}
			url, ok := strings.CutPrefix(step.Name, "Public Manga Web ")
			if !ok || url == "" || step.Started.IsZero() || strings.HasPrefix(url, "${{") {
				continue
			}
			expires := step.Started.Add(time.Hour)
			if !origin.MatchString(url) || len(url) > 83 || !expires.After(now) || step.Started.After(now.Add(5*time.Minute)) {
				return endpoint{}, errors.New("invalidSession")
			}
			// The window handshake stays local; GitHub only receives the preview URL.
			return endpoint{URL: url, Expires: expires.Unix(), Proof: nonce()}, nil
		}
	}
	return endpoint{}, nil
}

func (a *account) preview(ctx context.Context, path string, id int64, sha string) (endpoint, error) {
	var current run
	if err := a.get(ctx, path, &current); err != nil {
		return endpoint{}, err
	}
	if current.ID != id || current.SHA != sha || current.Attempt != 1 ||
		(current.Path != ".github/workflows/manga-web.yml" && current.Path != bridgePath) ||
		current.Event != "workflow_dispatch" || current.Branch != "main" {
		return endpoint{}, errors.New("invalidSession")
	}
	if current.Status == "completed" {
		return endpoint{}, fmt.Errorf("ended#%d", id)
	}
	// GitHub can use the localized workflow name until a runner starts.
	if current.Status != "in_progress" {
		if a.view().Message != "queued" {
			a.say("queued")
		}
		return endpoint{}, nil
	}
	if a.view().Message != "startingWeb" {
		a.say("startingWeb")
	}
	var jobs previewJobs
	if err := a.get(ctx, path+"/jobs?filter=latest", &jobs); err != nil {
		return endpoint{}, err
	}
	return jobs.endpoint(id, sha, time.Now())
}

func (a *account) start(ctx context.Context) error {
	name, err := a.user(ctx)
	if err != nil {
		return err
	}
	if a.view().Name != name {
		return access
	}

	check, err := a.previewFork(ctx, name, time.Now())
	if err != nil {
		return err
	}
	repo := "repos/" + check.OwnerRepo
	personal := !strings.EqualFold(check.OwnerRepo, upstream)
	sha, pathWF := check.SHA, check.workflow()
	if err = a.prepareActions(ctx, repo, personal, pathWF); err != nil {
		if err == missing || err.Error() == "notRegistered" {
			a.invalidateFork()
		}
		return err
	}
	wf := repo + pathWF
	id, err := a.dispatch(ctx, wf)
	// A fork can be disabled between preflight and dispatch. Recheck once
	// after a definitive rejection. Never repeat an ambiguous POST.
	if personal && errors.Is(err, actionsOff) {
		if err = a.prepareActions(ctx, repo, true, pathWF); err != nil {
			return err
		}
		id, err = a.dispatch(ctx, wf)
	}
	if err != nil {
		if errors.Is(err, missing) || errors.Is(err, invalidRequest) {
			a.invalidateFork()
		}
		return err
	}
	a.update(func(s *state) { s.Run = id; s.UnconfirmedRun = 0; s.Message = "queued" })
	path := repo + "/actions/runs/" + strconv.FormatInt(id, 10)
	for attempt := 0; ; attempt++ {
		if err = pause(ctx, 7*time.Second); err != nil {
			return err
		}
		e, err := a.preview(ctx, path, id, sha)
		if err == offline || (err == missing && attempt < 5) {
			continue
		}
		if err != nil {
			if err.Error() == "invalidSession" || err == missing {
				a.invalidateFork()
			}
			if strings.HasPrefix(err.Error(), "ended#") {
				a.update(func(s *state) { s.Run = 0 })
			}
			return err
		}
		if e.URL != "" {
			a.update(func(s *state) { s.Endpoint = e; s.Message = "webReady" })
			return nil
		}
	}
}
