package main

import (
	"context"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"
)

func TestControllerOriginAndIsolation(t *testing.T) {
	c := &controller{host: "127.0.0.1:8000", key: nonce(), base: t.TempDir()}
	for i := range c.slots {
		c.slots[i] = &account{dir: t.TempDir()}
	}
	req := func(key, site, body string) *httptest.ResponseRecorder {
		r := httptest.NewRequest("POST", "http://"+c.host+"/api", strings.NewReader(body))
		r.Header.Set("X-Cloud", key)
		r.Header.Set("Origin", site)
		w := httptest.NewRecorder()
		c.ServeHTTP(w, r)
		return w
	}
	local := "http://" + c.host
	if req(c.key, "https://other.invalid", "{}").Code != 403 || req("", local, "{}").Code != 403 {
		t.Fatal("untrusted request")
	}
	if req(c.key, local, `{"op":"status","slot":3}`).Code != 400 {
		t.Fatal("invalid slot")
	}
	for i, n := range []string{"alice", "bob"} {
		c.slots[i].Name = n
		c.slots[i].Endpoint = endpoint{URL: "https://test.gradio.live", Expires: time.Now().Unix() + 60}
	}
	if req(c.key, local, `{"op":"save","url":"https://test.gradio.live","data":{"mtV2Library":"story","manga_sid":"not-shared","manga_autotranslate_form_v2":"{\"sid\":\"not-shared\",\"model\":\"test\"}"}}`).Code != 200 {
		t.Fatal("save")
	}
	own := req(c.key, local, `{"op":"load","url":"https://test.gradio.live"}`).Body.String()
	if strings.Contains(own, "not-shared") || !strings.Contains(own, "story") || !strings.Contains(own, "model") {
		t.Fatal("allowlist")
	}
	if req(c.key, local, `{"op":"load","url":"https://test.gradio.live","slot":1}`).Body.String() != own {
		t.Fatal("device settings did not follow account change")
	}
	c.slots[0].Endpoint.Expires = 1
	if req(c.key, local, `{"op":"load","url":"https://test.gradio.live"}`).Code != 403 {
		t.Fatal("expired")
	}
}
func TestLoginForkAndPolicy(t *testing.T) {
	t.Setenv("GH_TOKEN", "must-not-pass")
	old := cli
	defer func() { cli = old }()
	cli = t.TempDir() + "/gh"
	a := &account{dir: t.TempDir()}
	err := os.WriteFile(cli, []byte(`#!/bin/sh
[ -z "$GH_TOKEN" ] && [ "$GH_CONFIG_DIR" -ef "$PWD" ] || exit 1
case "$*" in
 "auth login --web"*) echo 'First copy your one-time code: AAAA-FFFF' >&2;;
 "api user") echo '{"login":"Reader"}';;
 *actions/permissions) echo '{"enabled":false}';;
 *commits/main) echo '{"sha":"1111111111111111111111111111111111111111"}';;
 "api repos/Reader/Manga-AutoTranslate") echo '{"full_name":"Reader/Manga-AutoTranslate","parent":{"full_name":"amirwolf5122/Manga-AutoTranslate"}}';;
 *actions/workflows*) echo 'HTTP 403' >&2;exit 1;;
 *) exit 2;;
esac
`), 0700)
	if err != nil {
		t.Fatal(err)
	}
	ctx := context.Background()
	if err = a.login(ctx); err != nil || a.Name != "Reader" {
		t.Fatal(err)
	}
	if err = a.check(ctx, "repos/Reader/"+project); err != actionsOff {
		t.Fatal("login must not change policy", err)
	}
	if _, err = a.syncFork(ctx, a.Name); err != nil {
		t.Fatal(err)
	}
	if err = a.get(ctx, "repos/x"+workflow, nil); err != access {
		t.Fatal("403")
	}
	if !deviceCode.MatchString("! First copy your one-time code: 1234-ABCD") {
		t.Fatal("device login")
	}
}

func TestDeviceProfileMigrationAndDeletion(t *testing.T) {
	dir := t.TempDir()
	c := controller{base: dir}
	for account, book := range map[string]string{"alice": "one", "bob": "two"} {
		if err := storeSettings(dir+"/data-"+account+".json", settings{
			"mtV2Library":   `[{"k":"common"},{"k":"` + book + `"}]`,
			"mtV2Read":      `{"` + book + `":42}`,
			"mt.userPrompt": "custom",
			"manga_keys_v1": "demo",
			"manga_sid":     "excluded",
		}); err != nil {
			t.Fatal(err)
		}
	}
	data, err := c.profile(false, nil, nil)
	if err != nil || data["manga_sid"] != "" || data["manga_keys_v1"] != "demo" || strings.Count(data["mtV2Library"], "common") != 1 || strings.Count(data["mtV2Library"], "k") != 3 || data["mtV2Read"] != `{"one":42,"two":42}` {
		t.Fatal(data, err)
	}
	if _, err := c.profile(true, settings{"mtV2Library": "[]", "mt.ui": "fa", "cookie": "excluded"}, []string{"manga_keys_v1"}); err != nil {
		t.Fatal(err)
	}
	restart := controller{base: dir}
	data, err = restart.profile(false, nil, nil)
	if err != nil || data["mtV2Library"] != "[]" || data["mt.userPrompt"] != "custom" || data["manga_keys_v1"] != "" || data["cookie"] != "" {
		t.Fatal(data, err)
	}
}
