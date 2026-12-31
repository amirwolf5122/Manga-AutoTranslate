package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestForkUpdateOncePerTwelveHours(t *testing.T) {
	raw := base64.StdEncoding.EncodeToString([]byte("Public Manga Web \u0024{{ steps.preview.outputs.url }}"))
	a := fakeCLI(t, `case "$*" in
   "api repos/me/Manga-AutoTranslate-Cloud") echo '{"full_name":"me/Manga-AutoTranslate-Cloud","parent":{"full_name":"amirwolf5122/Manga-AutoTranslate"}}';;
   */commits/main) echo '{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}';;
   *manga-web.yml?ref=*) echo '{"content":"`+raw+`"}';;
   *) exit 2 ;;
 esac`)
	a.Name = "me"
	a.Repo = "Manga-AutoTranslate-Cloud"
	now := time.Unix(1800000000, 0)
	ctx := context.Background()
	first, err := a.previewFork(ctx, "me", now)
	if err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(filepath.Join(a.dir, "session.json"))
	if err != nil {
		t.Fatal(err)
	}
	restarted := &account{dir: a.dir}
	if err = json.Unmarshal(b, &restarted.state); err != nil {
		t.Fatal(err)
	}
	for _, d := range []time.Duration{time.Minute, 11 * time.Hour, 12*time.Hour - time.Second} {
		next, err := restarted.previewFork(ctx, "me", now.Add(d))
		if err != nil || next != first {
			t.Fatal(next, err)
		}
	}
	before := requests(t, a)
	if strings.Count(before, "/commits/main") != 2 || strings.Count(before, "/contents/") != 1 {
		t.Fatal(before)
	}
	if first.fresh("other/"+a.Repo, now) || first.fresh("me/other", now) || first.fresh(first.OwnerRepo, now.Add(-time.Hour)) {
		t.Fatal("wrong owner/repository or clock")
	}
	next, err := restarted.previewFork(ctx, "me", now.Add(12*time.Hour))
	if err != nil || next.CheckedAt != now.Add(12*time.Hour).Unix() || strings.Count(requests(t, a), "/commits/main") != 4 {
		t.Fatal(next, err, requests(t, a))
	}
}

func TestForkFailureIsNotCached(t *testing.T) {
	a := fakeCLI(t, `echo 'HTTP 403' >&2;exit 1`)
	a.Name = "me"
	now := time.Now()
	for i := 0; i < 2; i++ {
		if _, err := a.previewFork(context.Background(), "me", now); err != access || a.view().ForkCheck.CheckedAt != 0 {
			t.Fatal(err)
		}
	}
	if strings.Count(requests(t, a), "/commits/main") != 2 {
		t.Fatal(requests(t, a))
	}
}
