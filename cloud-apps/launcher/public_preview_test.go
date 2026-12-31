package main

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"testing"
	"time"
)

func TestPublicEndpoint(t *testing.T) {
	now := time.Now().UTC().Truncate(time.Second)
	var list previewJobs
	fixture := fmt.Sprintf(`{"jobs":[{"run_id":42,"head_sha":"abc","status":"in_progress","steps":[{"status":"in_progress","name":"Public Manga Web https://abc-12.gradio.live","started_at":%q}]}]}`, now.Add(-time.Minute).Format(time.RFC3339))
	if err := json.Unmarshal([]byte(fixture), &list); err != nil {
		t.Fatal(err)
	}
	endpoint, err := list.endpoint(42, "abc", now)
	if err != nil || endpoint.Expires != now.Add(59*time.Minute).Unix() || endpoint.URL != "https://abc-12.gradio.live" || len(endpoint.Proof) != 32 {
		t.Fatal(endpoint, err)
	}
	for _, change := range [][2]string{{"abc-12.gradio.live", "abc.gradio.live.bad"}, {"https:", "http:"}, {"https://", "https://a@"}, {"gradio.live", "gradio.live/path"}, {"in_progress", "completed"}, {"42,", "43,"}, {"abc-12", "bad.host"}, {"\"abc\"", "\"old\""}} {
		if err := json.Unmarshal([]byte(strings.ReplaceAll(fixture, change[0], change[1])), &list); err != nil {
			t.Fatal(err)
		}
		if got, _ := list.endpoint(42, "abc", now); got.URL != "" {
			t.Fatal(change)
		}
	}
	if err := json.Unmarshal([]byte(fixture), &list); err != nil {
		t.Fatal(err)
	}
	if _, err := list.endpoint(42, "abc", now.Add(time.Hour)); err == nil {
		t.Fatal("expired preview")
	}
}

func TestPublicDispatchBinding(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *dispatches*) echo '{"workflow_run_id":88}' ;;
   *actions/runs/88) echo '{"id":88,"run_attempt":1,"path":".github/workflows/manga-web.yml","event":"workflow_dispatch","head_branch":"main","display_title":"Manga Web public preview","status":"in_progress","head_sha":"abc"}' ;;
   *actions/runs/88/jobs*) echo '{"jobs":[{"run_id":88,"head_sha":"abc","status":"in_progress","steps":[{"name":"Public Manga Web https://reader.gradio.live","status":"in_progress","started_at":"`+time.Now().UTC().Format(time.RFC3339)+`"}]}]}' ;;
   *) exit 2 ;;
 esac`)
	ctx := context.Background()
	id, err := a.dispatch(ctx, "repos/me/reader"+workflow)
	if err != nil || id != 88 {
		t.Fatal(id, err)
	}
	path := "repos/me/reader/actions/runs/88"
	e, err := a.preview(ctx, path, id, "abc")
	if err != nil || e.URL != "https://reader.gradio.live" {
		t.Fatal(e, err)
	}
	if _, err := a.preview(ctx, path, id, "other"); err == nil {
		t.Fatal("wrong commit")
	}
	if _, err := a.preview(ctx, path, 89, "abc"); err == nil {
		t.Fatal("wrong run")
	}
	calls := requests(t, a)
	if strings.Contains(calls, "artifacts") || strings.Contains(calls, "run download") || strings.Count(calls, "/jobs?") != 1 {
		t.Fatal(calls)
	}
}

func TestNoDuplicateDispatchOnEmptyReply(t *testing.T) {
	a := fakeCLI(t, "exit 0")
	if _, err := a.dispatch(context.Background(), "repos/me/reader"+workflow); err == nil || strings.Count(requests(t, a), "POST") != 1 {
		t.Fatal(err)
	}
}

func TestDispatchRejectedNameUsesVerifiedID(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *manga-web.yml/dispatches*) echo 'HTTP 422' >&2;exit 1 ;;
   *manga-web.yml) echo '{"id":77,"state":"active","path":".github/workflows/manga-web.yml"}' ;;
   *workflows/77/dispatches*) echo '{"workflow_run_id":88}' ;;
   *) exit 2 ;;
 esac`)
	if id, err := a.dispatch(context.Background(), "repos/me/reader"+workflow); err != nil || id != 88 || strings.Count(requests(t, a), "POST") != 2 {
		t.Fatal(id, err)
	}
}
func TestDispatchStopsOnPolicyAndInputErrors(t *testing.T) {
	for _, reason := range []string{"Actions is disabled", "Required input missing", "account suspended", "Unexpected inputs provided"} {
		a := fakeCLI(t, `echo 'HTTP 422 `+reason+`' >&2;exit 1`)
		if _, err := a.dispatch(context.Background(), "repos/me/reader"+workflow); err == nil || strings.Count(requests(t, a), "api ") != 1 {
			t.Fatal(reason, err)
		}
	}
}
