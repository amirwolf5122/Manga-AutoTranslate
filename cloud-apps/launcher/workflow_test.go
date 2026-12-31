package main

import (
	"context"
	"encoding/base64"
	"os"
	"strings"
	"testing"
)

func fakeCLI(t *testing.T, script string) *account {
	t.Helper()
	old := cli
	t.Cleanup(func() { cli = old })
	cli = t.TempDir() + "/gh"
	if err := os.WriteFile(cli, []byte("#!/bin/sh\nset -eu\necho \"$*\" >> requests\ncase \"$*\" in *--input*) cat > body;; esac\n"+script), 0700); err != nil {
		t.Fatal(err)
	}
	return &account{dir: t.TempDir()}
}

func requests(t *testing.T, a *account) string {
	t.Helper()
	b, err := os.ReadFile(a.dir + "/requests")
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func TestEnablePersonalFork(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   "api repos/me/Manga-AutoTranslate/actions/permissions") echo '{"enabled":false}' ;;
   "api -X PUT repos/me/Manga-AutoTranslate/actions/permissions -F enabled=true") touch enabled ;;
   "api repos/me/Manga-AutoTranslate/actions/workflows/manga-web.yml") test -f enabled; echo '{"state":"active"}' ;;
   *) exit 2 ;;
 esac`)
	if err := a.prepareActions(context.Background(), "repos/me/"+project, true, workflow); err != nil {
		t.Fatal(err)
	}
	if strings.Count(requests(t, a), "enabled=true") != 1 {
		t.Fatal("unexpected permission change")
	}
}
func TestWorkflowRegistrationAfter404(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *actions/permissions) echo '{"enabled":true}' ;;
   *actions/workflows/manga-web.yml) if [ -e registered ];then echo '{"state":"active"}';else echo 'HTTP 404' >&2;exit 1;fi ;;
   *actions/permissions*enabled=true) touch registered ;;
   *) exit 2 ;;
 esac`)
	if err := a.prepareActions(context.Background(), "repos/me/"+project, true, workflow); err != nil {
		t.Fatal(err)
	}
}
func TestRespectPermissions(t *testing.T) {
	for _, test := range []struct {
		response string
		personal bool
	}{
		{`echo '{"enabled":false}'`, false},
		{`echo 'HTTP 403' >&2;exit 1`, true},
		{`case "$*" in *actions/permissions) echo '{"enabled":true}';; *) echo '{"state":"disabled_manually"}';; esac`, true},
	} {
		a := fakeCLI(t, test.response)
		if err := a.prepareActions(context.Background(), "repos/me/"+project, test.personal, workflow); err == nil {
			t.Fatal("expected blocked")
		}
		if strings.Contains(requests(t, a), " -X ") {
			t.Fatal("must not change explicit policy")
		}
	}
}
func TestLegacyWorkflow(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *"manga-web.yml?ref="*) echo '{"sha":"c213883c0894f282ef93fc47f233a52e50be995b"}' ;;
   *"PUT repos/me/Manga-AutoTranslate/contents/"*) echo '{"commit":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}';;
   *"manga-cloud.yml?ref=aa"*) echo 'HTTP 404' >&2;exit 1;;
   *"manga-cloud.yml?ref=bb"*) echo '{"content":"`+base64.StdEncoding.EncodeToString([]byte(previewTemplate))+`"}';;
   *"/compare/"*) echo '{"status":"ahead","files":[{"filename":".github/workflows/manga-cloud.yml","status":"added"}]}';;
   *"dispatches"*) echo '{"workflow_run_id":42}' ;;
   *) exit 2 ;;
 esac`)
	repo := "repos/me/" + project
	ctx := context.Background()
	sha := strings.Repeat("a", 40)
	if old, e := a.workflowSource(ctx, repo, sha); !old || e != nil {
		t.Fatal(e)
	}
	for i := 0; i < 2; i++ {
		rev, err := a.ensureBridge(ctx, repo, sha)
		if err != nil || rev != strings.Repeat("b", 40) {
			t.Fatal(err)
		}
		sha = rev
		if id, e := a.dispatch(ctx, repo+bridgeWorkflow); id != 42 || e != nil {
			t.Fatal(e)
		}
	}
	calls := requests(t, a)
	if strings.Contains(calls, "git/ref") || strings.Count(calls, "--input -") != 3 || strings.Count(calls, "manga-cloud.yml/dispatches --input -") != 2 {
		t.Fatal("unexpected branch operations")
	}
}
func TestCurrentWorkflow(t *testing.T) {
	body, err := os.ReadFile("../../.github/workflows/manga-web.yml")
	if err != nil {
		t.Fatal(err)
	}
	raw := base64.StdEncoding.EncodeToString(body)
	a := fakeCLI(t, `case "$*" in
   *dispatches*) echo '{"workflow_run_id":8123}' ;;
   *) echo '{"content":"`+raw+`"}' ;;
 esac`)
	repo := "repos/me/" + project
	ctx := context.Background()
	if old, err := a.workflowSource(ctx, repo, "rev"); err != nil || old {
		t.Fatal(err)
	}
	if id, err := a.dispatch(ctx, repo+workflow); err != nil || id != 8123 {
		t.Fatal(id, err)
	}
	calls := requests(t, a)
	sent, readErr := os.ReadFile(a.dir + "/body")
	if readErr != nil || string(sent) != `{"ref":"main","inputs":{"web_minutes":"60"}}` || !strings.Contains(calls, "--input - -H X-GitHub-Api-Version: 2026-03-10") {
		t.Fatal(calls)
	}
	for _, src := range []string{string(body), previewTemplate} {
		for _, invalid := range []string{"cloud_session", "cloud_pub", "upload-artifact", "endpoint.bin", "__COMPAT_BRIDGE__"} {
			if strings.Contains(src, invalid) {
				t.Fatal(invalid)
			}
		}
		if !strings.Contains(src, "Public Manga Web ${{ steps.preview.outputs.url }}") {
			t.Fatal("missing public step")
		}
	}
}
func TestKeepExistingFiles(t *testing.T) {
	a := fakeCLI(t, `echo '{"content":"dXNlcg=="}'`)
	if _, e := a.ensureBridge(context.Background(), "repos/me/"+project, "rev"); e != conflict {
		t.Fatal(e)
	}
	if strings.Contains(requests(t, a), "PUT") {
		t.Fatal("changed user file")
	}
}
func TestCollision(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
  *"graphql"*) echo '{}' ;;
  *"POST"*"name=Manga-AutoTranslate-Cloud-2") touch made;echo '{}';;
  *"repos/me/Manga-AutoTranslate-Cloud-2")
  if [ -e made ];then echo '{"full_name":"me/Manga-AutoTranslate-Cloud-2","parent":{"full_name":"amirwolf5122/Manga-AutoTranslate"}}';else echo 'HTTP 404' >&2;exit 1;fi ;;
  *"repos/me/Manga-AutoTranslate"|*"repos/me/Manga-AutoTranslate-Cloud") echo '{"full_name":"me/unrelated"}';;
  *"commits/main") echo '{"sha":"1111111111111111111111111111111111111111"}';;
  *) exit 1;;
 esac`)
	for i := 0; i < 2; i++ {
		if _, e := a.syncFork(context.Background(), "me"); e != nil || a.view().Repo != project+"-Cloud-2" {
			t.Fatal(e)
		}
	}
	if strings.Count(requests(t, a), "-X POST") != 1 {
		t.Fatal("unnecessary fork")
	}
}
func TestRenamedFork(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
  *"graphql"*) echo '{"data":{"viewer":{"repositories":{"nodes":[{"nameWithOwner":"me/custom","parent":{"nameWithOwner":"amirwolf5122/Manga-AutoTranslate"}}]}}}}';;
  *"repos/me/custom") echo '{"full_name":"me/custom","parent":{"full_name":"amirwolf5122/Manga-AutoTranslate"}}';;
  *) echo 'HTTP 404' >&2;exit 1;;
 esac`)
	if n, e := a.selectFork(context.Background(), "me"); e != nil || n != "custom" {
		t.Fatal(e)
	}
	if strings.Contains(requests(t, a), "-X") {
		t.Fatal("unnecessary write")
	}
}

func TestOnlyEnableWebOnDisabledFork(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *actions/permissions) echo '{"enabled":true}' ;;
   *actions/workflows/manga-web.yml)
      if [ -e registered ];then echo '{"state":"active"}';else echo '{"state":"disabled_fork"}';fi ;;
   *actions/workflows/manga-web.yml/enable) touch registered ;;
   *) exit 2 ;;
 esac`)
	if err := a.prepareActions(context.Background(), "repos/me/"+project, true, workflow); err != nil {
		t.Fatal(err)
	}
	if strings.Contains(requests(t, a), "enabled=true") {
		t.Fatal("already enabled")
	}
}

func TestClockUpgrade(t *testing.T) {
	a := fakeCLI(t, `case "$*" in
   *"PUT repos/me/custom/contents/"*) grep -q '"sha":"`+beforeClockBlob+`"' body; echo '{"commit":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}';;
   *"manga-cloud.yml?ref=aa"*) echo '{"sha":"`+beforeClockBlob+`"}';;
   *"manga-cloud.yml?ref=bb"*) echo '{"content":"`+base64.StdEncoding.EncodeToString([]byte(previewTemplate))+`"}';;
   *"/compare/"*) echo '{"status":"ahead","files":[{"filename":".github/workflows/manga-cloud.yml","status":"modified"}]}';;
   *) exit 2 ;;
 esac`)
	rev, err := a.ensureBridge(context.Background(), "repos/me/custom", strings.Repeat("a", 40))
	if err != nil || rev != strings.Repeat("b", 40) {
		t.Fatal(err)
	}
}

func TestUsageRestriction(t *testing.T) {
	const warning = "Workflows are not currently being run on this fork due to the scale of GitHub Actions usage. A repository maintainer can choose to re-enable these."
	ctx := context.Background()
	repo := "repos/me/" + project
	t.Run("permissions", func(t *testing.T) {
		a := fakeCLI(t, "echo '"+warning+" (HTTP 403)' >&2;exit 1")
		if err := a.prepareActions(ctx, repo, true, workflow); err != actionsLimited || strings.Contains(requests(t, a), " -X ") {
			t.Fatal(err, requests(t, a))
		}
	})
	t.Run("dispatch body", func(t *testing.T) {
		a := fakeCLI(t, "echo '{\"message\":\""+warning+"\"}';echo 'HTTP 422' >&2;exit 1")
		if _, err := a.dispatch(ctx, repo+workflow); err != actionsLimited || strings.Count(requests(t, a), "POST") != 1 {
			t.Fatal(err, requests(t, a))
		}
	})
	t.Run("API throttled", func(t *testing.T) {
		a := fakeCLI(t, "echo 'HTTP 429' >&2;exit 1")
		if _, err := a.dispatch(ctx, repo+workflow); err != rateLimited || strings.Count(requests(t, a), "POST") != 1 {
			t.Fatal(err, requests(t, a))
		}
	})
	t.Run("enable declined", func(t *testing.T) {
		a := fakeCLI(t, `case "$*" in
   *actions/permissions) echo '{"enabled":true}' ;;
   *actions/workflows/manga-web.yml) echo '{"state":"disabled_fork"}' ;;
   *actions/workflows/manga-web.yml/enable) echo 'HTTP 403' >&2;exit 1 ;;
   *) exit 2 ;;
 esac`)
		if err := a.prepareActions(ctx, repo, true, workflow); err == nil || err.Error() != "activationFailed" || strings.Count(requests(t, a), "PUT") != 1 {
			t.Fatal(err, requests(t, a))
		}
	})
	t.Run("registration is delayed", func(t *testing.T) {
		a := fakeCLI(t, `case "$*" in
   *actions/permissions) echo '{"enabled":true}' ;;
   *actions/workflows/manga-web.yml)
   if test -f seen;then echo '{"state":"active"}';else
    if test -f enabled;then touch seen;fi
    echo '{"state":"disabled_fork"}';fi ;;
   *actions/workflows/manga-web.yml/enable) touch enabled ;;
   *) exit 2 ;;
 esac`)
		if err := a.prepareActions(ctx, repo, true, workflow); err != nil || strings.Count(requests(t, a), "PUT") != 1 {
			t.Fatal(err, requests(t, a))
		}
	})
}

func TestHourLimit(t *testing.T) {
	raw, err := os.ReadFile("../../.github/workflows/manga-web.yml")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(raw), "MINUTES=60\n") || strings.Contains(string(raw), "MINUTES=120") || !strings.Contains(previewTemplate, "+ 3600 ))") {
		t.Fatal("both preview workflows must expire after 60 minutes")
	}
	for _, blob := range []string{twoHourBridgeBlob, localOnlyBridgeBlob, beforeBookmarksBlob, beforeDeviceBridgeBlob, beforePublicBridgeBlob, beforeReaderBridgeBlob} {
		a := fakeCLI(t, "echo '{\"sha\":\""+blob+"\"}'")
		if _, err := a.checkBridge(context.Background(), "repos/me/"+project, "old"); err != upgradeBridge {
			t.Fatal("previous managed workflow should be upgradable", err)
		}
	}
}
