package main

import (
	"context"
	"strings"
	"testing"
)

func TestSnapshotSync(t *testing.T) {
	const github = `case "$*" in
 "api repos/amirwolf5122/Manga-AutoTranslate/commits/main")
    echo '{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","parents":[],"author":{"login":"amirwolf5122"},"commit":{"message":"Manga AutoTranslate 1.14.652","tree":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}}';;
 "api repos/me/Manga-AutoTranslate")
    echo '{"full_name":"me/Manga-AutoTranslate","parent":{"full_name":"amirwolf5122/Manga-AutoTranslate"}}';;
 "api repos/me/Manga-AutoTranslate/commits/main")
    if test -e synced; then
      echo '{"sha":"dddddddddddddddddddddddddddddddddddddddd","parents":[{"sha":"cccccccccccccccccccccccccccccccccccccccc"},{"sha":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}],"commit":{"message":"Sync Manga Cloud release aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","tree":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}}'
    else
      echo '{"sha":"cccccccccccccccccccccccccccccccccccccccc","parents":[],"author":{"login":"amirwolf5122"},"commit":{"message":"Manga AutoTranslate 1.14.651","tree":{"sha":"eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"}}}'
    fi ;;
 *"/compare/"*) echo 'HTTP 404' >&2; exit 1;;
 *"manga-web.yml?ref="*) echo '{"content":"Y2xvdWRfc2Vzc2lvbjoKY2xvdWRfcHViOg=="}';;
 *"POST repos/me/Manga-AutoTranslate/git/commits"*"parents[]=cccc"*"parents[]=aaaa"*)
    echo '{"sha":"dddddddddddddddddddddddddddddddddddddddd","tree":{"sha":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"}}';;
 *"PATCH repos/me/Manga-AutoTranslate/git/refs/heads/main -f sha=dddd"*"-F force=false") touch synced ;;
 *) exit 2 ;;
 esac`
	t.Run("fresh root, same main and no redundant writes", func(t *testing.T) {
		a := fakeCLI(t, github)
		for i := 0; i < 2; i++ {
			sha, err := a.syncFork(context.Background(), "me")
			if err != nil || sha != strings.Repeat("d", 40) {
				t.Fatal(sha, err, requests(t, a))
			}
		}
		calls := requests(t, a)
		if strings.Count(calls, "-X ") != 2 || strings.Contains(calls, "force=true") {
			t.Fatal(calls)
		}
	})
	t.Run("preserve personal commits", func(t *testing.T) {
		a := fakeCLI(t, strings.ReplaceAll(github, "Manga AutoTranslate 1.14.651", "Local modifications"))
		if _, err := a.syncFork(context.Background(), "me"); err != conflict || strings.Contains(requests(t, a), "-X ") {
			t.Fatal(err, requests(t, a))
		}
	})
	t.Run("concurrent push", func(t *testing.T) {
		a := fakeCLI(t, strings.ReplaceAll(github, "touch synced", "echo 'HTTP 409' >&2;exit 1"))
		if _, err := a.syncFork(context.Background(), "me"); err != conflict {
			t.Fatal(err)
		}
	})
}
