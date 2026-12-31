package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestCloudLanguagePreference(t *testing.T) {
	c := &controller{host: "127.0.0.1:8000", key: nonce(), base: t.TempDir()}
	c.slots[0] = &account{}
	if _, e := c.profile(true, settings{"mt.target": "ja", "manga_keys_v1": "private-example", "mtV2Library": "[]"}, nil); e != nil {
		t.Fatal(e)
	}
	call := func(lang string, expected int) string {
		t.Helper()
		body, _ := json.Marshal(map[string]any{"Op": "language", "Language": lang, "Preferred": []string{"fr-CA"}})
		r := httptest.NewRequest(http.MethodPost, "http://"+c.host+"/api", strings.NewReader(string(body)))
		r.Header.Set("X-Cloud", c.key)
		r.Header.Set("Origin", "http://"+c.host)
		w := httptest.NewRecorder()
		c.ServeHTTP(w, r)
		if w.Code != expected || strings.Contains(w.Body.String(), "private-example") {
			t.Fatal("unexpected locale response", w.Code)
		}
		if expected != 200 {
			return ""
		}
		var result struct {
			Code     string
			Messages map[string]string
		}
		if err := json.Unmarshal(w.Body.Bytes(), &result); err != nil || result.Messages["login"] == "" {
			t.Fatal(err)
		}
		return result.Code
	}
	if call("", 200) != "fr" || call("ar", 200) != "ar" {
		t.Fatal("language detection or selection failed")
	}
	call("../bad", 400)
	if call("", 200) != "ar" {
		t.Fatal("user choice did not persist")
	}
	data, e := c.profile(false, nil, nil)
	if e != nil || data["mt.target"] != "ja" || data["mtV2Library"] != "[]" || data["manga_keys_v1"] != "private-example" {
		t.Fatal("language change damaged profile")
	}
}

func TestCloudLocaleCatalog(t *testing.T) {
	for tag, want := range map[string]string{"zh-TW": "zh-Hant", "zh-Hant-HK": "zh-Hant", "zh-CN": "zh", "fa_IR": "fa", "ar-EG": "ar", "iw": "he", "unknown": "en"} {
		if deviceLanguage([]string{tag}) != want {
			t.Fatal(tag)
		}
	}
	seen := map[string]bool{}
	for _, option := range catalog.Options {
		if seen[option.Code] || option.Name == "" || option.Dir != "ltr" && option.Dir != "rtl" {
			t.Fatal(option)
		}
		seen[option.Code] = true
		var words map[string]string
		if e := json.Unmarshal(catalog.Messages[option.Code], &words); e != nil {
			t.Fatal(option.Code, e)
		}
		for _, key := range []string{"language", "login", "start", "open", "direct", "check", "home", "accept", "skip"} {
			if strings.TrimSpace(words[key]) == "" {
				t.Fatal(option.Code, key)
			}
		}
	}
	if !seen["fa"] || !seen["en"] || len(seen) != len(catalog.Messages) {
		t.Fatal("inconsistent catalog")
	}
}
