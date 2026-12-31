package main

import (
	"context"
	"strings"
	"testing"
	"time"
)

const queuedRun = `{"id":12,"run_attempt":1,"display_title":"Manga Web (موقت)","event":"workflow_dispatch","head_branch":"main","head_sha":"abc","path":".github/workflows/manga-web.yml","actor":{"login":"me"},"status":"queued"}`

func TestQueuedRunWithTemporaryName(t *testing.T) {
	a := fakeCLI(t, `echo '`+queuedRun+`'`)
	e, err := a.preview(context.Background(), "repos/me/reader/actions/runs/12", 12, "abc")
	if err != nil || e.URL != "" || a.view().Message != "queued" || strings.Contains(requests(t, a), "/jobs") {
		t.Fatal(e, err)
	}
	for _, bad := range []string{"main", "workflow_dispatch", "manga-web.yml", "abc"} {
		b := fakeCLI(t, `echo '`+strings.Replace(queuedRun, bad, "other", 1)+`'`)
		if _, err := b.preview(context.Background(), "repos/me/reader/actions/runs/12", 12, "abc"); err == nil {
			t.Fatal(bad)
		}
	}
}

func TestStopClearsLocalState(t *testing.T) {
	for _, tc := range []struct {
		name, reply, cancel, force string
		confirmed                  bool
	}{
		{"queued", queuedRun, ":", "exit 2", true},
		{"completed", strings.Replace(queuedRun, "queued", "completed", 1), "exit 2", "exit 2", true},
		{"stuck", queuedRun, "echo 'HTTP 409' >&2;exit 1", ":", true},
		{"rejected", queuedRun, "echo 'HTTP 409' >&2;exit 1", "echo 'HTTP 409' >&2;exit 1", false},
		{"foreign", strings.Replace(queuedRun, "\"me\"", "\"someone\"", 1), ":", ":", false},
		{"offline", "", ":", ":", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			a := fakeCLI(t, `case "$*" in
   *runs/12) if test -f accepted; then echo '`+strings.Replace(queuedRun, "queued", "completed", 1)+`'; else echo '`+tc.reply+`'; fi;;
   *runs/12/cancel) `+tc.cancel+`;touch accepted;;
   *runs/12/force-cancel) `+tc.force+`;touch accepted;;
   *) exit 2;;
   esac`)
			a.state = state{Name: "me", Repo: "reader", Run: 12, Message: "conflict", Endpoint: endpoint{URL: "https://reader.gradio.live"}}
			if !a.action("stop") {
				t.Fatal("stop rejected")
			}
			deadline := time.Now().Add(6 * time.Second)
			for a.view().Busy != "" && time.Now().Before(deadline) {
				time.Sleep(5 * time.Millisecond)
			}
			v := a.view()
			if v.Run != 0 || v.Busy != "" || v.Endpoint.URL != "" || v.Name != "me" {
				t.Fatal(v)
			}
			if tc.confirmed && (v.Message != "closed" || v.UnconfirmedRun != 0) {
				t.Fatal(v)
			}
			if !tc.confirmed && (v.Message != "cancelUnconfirmed" || v.UnconfirmedRun != 12) {
				t.Fatal(v)
			}
			if tc.name == "foreign" && strings.Contains(requests(t, a), "POST") {
				t.Fatal("cancelled foreign job")
			}
		})
	}
}

func TestDisableDuringDispatch(t *testing.T) {
	a := fakeCLI(t, `echo 'HTTP 422 Workflow is disabled' >&2;exit 1`)
	if _, err := a.dispatch(context.Background(), "repos/me/reader"+workflow); err != actionsOff {
		t.Fatal(err)
	}
	b := fakeCLI(t, `case "$*" in
 *actions/permissions) echo '{"enabled":true}';;
 *manga-web.yml) if test -f enabled; then echo '{"state":"active"}'; else echo '{"state":"disabled_inactivity"}';fi;;
 *manga-web.yml/enable) touch enabled;;
 *) exit 2;;
 esac`)
	if err := b.prepareActions(context.Background(), "repos/me/reader", true, workflow); err != nil || strings.Count(requests(t, b), "PUT") != 1 {
		t.Fatal(err)
	}
}

func TestRetryUnconfirmedStop(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *runs/12) echo '`+strings.Replace(queuedRun, "queued", "completed", 1)+`';;
   *) exit 2;;
 esac`)
	a.state = state{Name: "me", Repo: "reader", UnconfirmedRun: 12}
	if err := a.stop(context.Background()); err != nil || !strings.Contains(requests(t, a), "reader/actions/runs/12") || a.view().UnconfirmedRun != 0 {
		t.Fatal(a.view(), err)
	}
}

func TestPromptWithoutNewline(t *testing.T) {
	var codes []string
	w := &loginOutput{show: func(code string) { codes = append(codes, code) }}
	for _, piece := range []string{"First copy your one-", "time code: \x1b[1;3", "2mabcd-", "9911\x1b[0m", " please continue", "\rDevice code: QWER 9852"} {
		w.Write([]byte(piece))
	}
	if strings.Join(codes, ",") != "ABCD-9911,QWER-9852" {
		t.Fatal(codes)
	}
}

func TestPublishedCloudRepository(t *testing.T) {
	for _, url := range []string{versionURL, releaseURL, releaseBase} {
		if !strings.Contains(url, "/amirwolf512k/Manga-AutoTranslate/") {
			t.Fatal(url)
		}
	}
}
