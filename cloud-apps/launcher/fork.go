package main

import (
	"context"
	"encoding/base64"
	"errors"
	"regexp"
	"strconv"
	"strings"
	"time"
)

var validRepo = regexp.MustCompile("^[A-Za-z0-9._-]{1,100}$")

func (s state) repoName() string {
	if validRepo.MatchString(s.Repo) && s.Repo != "." && s.Repo != ".." {
		return s.Repo
	}
	return project
}

func (f repository) owned(owner string) string {
	who, name, _ := strings.Cut(f.FullName, "/")
	if strings.EqualFold(who, owner) && strings.EqualFold(f.Parent.FullName, upstream) && validRepo.MatchString(name) && name != "." && name != ".." {
		return name
	}
	return ""
}

// GitHub can redirect a renamed repo. Verify the canonical owner and parent
// again through REST before changing permissions, syncing or dispatching.
func (a *account) findFork(ctx context.Context, owner string) string {
	const q = "query($cursor:String){viewer{repositories(first:100,after:$cursor,isFork:true,ownerAffiliations:[OWNER]){nodes{nameWithOwner parent{nameWithOwner}} pageInfo{hasNextPage endCursor}}}}"
	cursor := ""
	for {
		var r struct {
			Data struct {
				Viewer struct {
					Repositories struct {
						Nodes []struct {
							NameWithOwner string
							Parent        struct{ NameWithOwner string }
						}
						PageInfo struct {
							HasNextPage bool
							EndCursor   string
						}
					}
				}
			}
		}
		args := []string{"api", "graphql", "-f", "query=" + q}
		if cursor != "" {
			args = append(args, "-f", "cursor="+cursor)
		}
		if a.call(ctx, &r, args...) != nil {
			return ""
		}
		repos := r.Data.Viewer.Repositories
		for _, node := range repos.Nodes {
			var f repository
			f.FullName = node.NameWithOwner
			f.Parent.FullName = node.Parent.NameWithOwner
			if n := f.owned(owner); n != "" {
				return n
			}
		}
		if !repos.PageInfo.HasNextPage || repos.PageInfo.EndCursor == cursor || repos.PageInfo.EndCursor == "" {
			return ""
		}
		cursor = repos.PageInfo.EndCursor
	}
}

func (a *account) selectFork(ctx context.Context, owner string) (string, error) {
	check := func(name string) (string, error) {
		var f repository
		err := a.get(ctx, "repos/"+owner+"/"+name, &f)
		return f.owned(owner), err
	}
	if cached := a.view().repoName(); cached != project {
		if n, e := check(cached); n != "" && e == nil {
			return n, nil
		} else if e != nil && e != missing {
			return "", e
		}
	}
	n, err := check(project)
	if n != "" && err == nil {
		return n, nil
	}
	if err != nil && err != missing {
		return "", err
	}
	if existing := a.findFork(ctx, owner); existing != "" {
		if n, e := check(existing); e == nil && n != "" {
			return n, nil
		}
		return "", conflict
	}
	for i := 0; i < 100; i++ {
		name := project
		if i > 0 {
			name += "-Cloud"
			if i > 1 {
				name += "-" + strconv.Itoa(i)
			}
			n, err = check(name)
			if n != "" && err == nil {
				return n, nil
			}
		}
		if err == nil {
			continue
		}
		if err != missing {
			return "", err
		}
		a.say("creatingFork#" + name)
		var made repository
		err = a.call(ctx, &made, "api", "-X", "POST", "repos/"+upstream+"/forks", "-F", "default_branch_only=true", "-f", "name="+name)
		if err == invalidRequest {
			if n, e := check(name); e == nil {
				if n != "" {
					return n, nil
				}
				continue
			}
		}
		if err != nil {
			return "", err
		}
		if alt := made.owned(owner); alt != "" {
			name = alt
		}
		for j := 0; j < 20; j++ {
			n, err = check(name)
			if err == nil && n != "" {
				return n, nil
			}
			if err != nil && err != missing {
				return "", err
			}
			if err = pause(ctx, 3*time.Second); err != nil {
				return "", err
			}
		}
		return "", missing
	}
	return "", conflict
}

const bridgePath = ".github/workflows/manga-cloud.yml"
const bridgeWorkflow = "/actions/workflows/manga-cloud.yml"

// Upgrade only exact managed revisions. Preserve all user edits.
const beforeReaderBridgeBlob = "0a918ba86d1b16d49fcf1a3e886e6806a90c9fa0"
const beforePublicBridgeBlob = "1667754706c4a91c3e073b75f1c23c41740f383f"
const beforeDeviceBridgeBlob = "a88345caa02d4e569fb700d26808d1bae8ab230b"
const beforeBookmarksBlob = "7a92651739a2d1ee0f86fc016dcac0882ff8d1b1"
const localOnlyBridgeBlob = "dfb9a701b260eda4dedab63477b430c9d117d250"
const twoHourBridgeBlob = "4b74a1cb7ab0b7e1d1d3fe2a1ada5379c4570d97"
const beforeCompactBlob = "d6b3b6a6174bd0733d55e3599cd37fa67455c5d8"
const beforeClockBlob = "7bf6dd7dd62743317a0717f2402c009a784a9268"

var upgradeBridge = errors.New("Cloud workflow upgrade available")

func (a *account) checkBridge(ctx context.Context, repo, rev string) (string, error) {
	var f sourceFile
	if err := a.get(ctx, repo+"/contents/"+bridgePath+"?ref="+rev, &f); err != nil {
		return "", err
	}
	if f.SHA == beforeReaderBridgeBlob || f.SHA == beforePublicBridgeBlob || f.SHA == beforeDeviceBridgeBlob || f.SHA == beforeBookmarksBlob || f.SHA == localOnlyBridgeBlob || f.SHA == twoHourBridgeBlob || f.SHA == beforeClockBlob || f.SHA == beforeCompactBlob {
		return f.SHA, upgradeBridge
	}
	raw, err := base64.StdEncoding.DecodeString(f.Content)
	if err != nil || string(raw) != previewTemplate {
		return "", conflict
	}
	return "", nil
}

// The only permitted local delta is the unmodified compatibility workflow.
func (a *account) compareFork(ctx context.Context, repo, base, head string) (bool, error) {
	if base == head {
		return false, nil
	}
	var comp struct {
		Status string
		Files  []struct{ Filename, Status string }
	}
	if err := a.get(ctx, repo+"/compare/"+base+"..."+head, &comp); err != nil {
		return false, err
	}
	if comp.Status == "behind" {
		return true, nil
	}
	if (comp.Status != "ahead" && comp.Status != "diverged") || len(comp.Files) != 1 || comp.Files[0].Filename != bridgePath || (comp.Files[0].Status != "added" && comp.Files[0].Status != "modified") {
		return false, conflict
	}
	if comp.Files[0].Status == "modified" {
		if _, err := a.checkBridge(ctx, repo, base); err != upgradeBridge {
			return false, conflict
		}
	}
	if _, err := a.checkBridge(ctx, repo, head); err != nil && err != upgradeBridge {
		return false, err
	}
	return comp.Status == "diverged", nil
}

// The public distribution sometimes publishes a new parentless snapshot.
// GitHub's compare and merge-upstream APIs then have no common ancestor.
type forkRevision struct {
	SHA    string
	Commit struct {
		Tree    struct{ SHA string }
		Message string
	}
	Author  struct{ Login string }
	Parents []struct{ SHA string }
}

const syncMessage = "Sync Manga Cloud release "

func (r forkRevision) release() bool {
	owner, _, _ := strings.Cut(upstream, "/")
	return r.Parents != nil && len(r.Parents) == 0 && strings.EqualFold(r.Author.Login, owner) &&
		strings.HasPrefix(r.Commit.Message, "Manga AutoTranslate ") && len(r.Commit.Tree.SHA) == 40
}

func (a *account) syncSnapshot(ctx context.Context, repo string, base, head forkRevision) (string, error) {
	if !base.release() || len(head.SHA) != 40 || strings.EqualFold(repo, "repos/"+upstream) {
		return "", conflict
	}
	// Only replace a pristine release, our previous sync, or our own unedited
	// compatibility workflow. Stop if the user has committed any custom work.
	if len(head.Parents) == 1 && head.Commit.Message == "Set up Manga Cloud compatibility workflow" {
		parent := head.Parents[0].SHA
		if _, err := a.compareFork(ctx, repo, parent, head.SHA); err != nil {
			return "", err
		}
		var prior forkRevision
		if err := a.get(ctx, repo+"/commits/"+parent, &prior); err != nil {
			return "", err
		}
		if prior.SHA != parent {
			return "", conflict
		}
		head.Commit = prior.Commit
		head.Author = prior.Author
		head.Parents = prior.Parents
	}
	if !head.release() {
		if len(head.Parents) != 2 || head.Commit.Message != syncMessage+head.Parents[1].SHA {
			return "", conflict
		}
		var previous forkRevision
		if err := a.get(ctx, repo+"/commits/"+head.Parents[1].SHA, &previous); err != nil {
			return "", err
		}
		if !previous.release() || previous.Commit.Tree.SHA != head.Commit.Tree.SHA {
			return "", conflict
		}
	}
	if _, err := a.workflowSource(ctx, "repos/"+upstream, base.SHA); err != nil {
		return "", err
	}
	a.say("updatingFork")
	// Preserve the old history and fast-forward only. A concurrent push
	// cannot be overwritten and no additional branch is needed.
	var merged struct {
		SHA  string
		Tree struct{ SHA string }
	}
	if err := a.call(ctx, &merged, "api", "-X", "POST", repo+"/git/commits",
		"-f", "message="+syncMessage+base.SHA, "-f", "tree="+base.Commit.Tree.SHA,
		"-f", "parents[]="+head.SHA, "-f", "parents[]="+base.SHA); err != nil {
		return "", err
	}
	if len(merged.SHA) != 40 || merged.Tree.SHA != base.Commit.Tree.SHA {
		return "", conflict
	}
	if err := a.call(ctx, nil, "api", "-X", "PATCH", repo+"/git/refs/heads/main", "-f", "sha="+merged.SHA, "-F", "force=false"); err != nil {
		return "", err
	}
	return a.waitForMain(ctx, repo, head.SHA, merged.SHA)
}

func (a *account) waitForMain(ctx context.Context, repo, old, want string) (string, error) {
	for i := 0; i < 6; i++ {
		if i > 0 {
			if err := pause(ctx, time.Second); err != nil {
				return "", err
			}
		}
		var current struct{ SHA string }
		if err := a.get(ctx, repo+"/commits/main", &current); err != nil {
			return "", err
		}
		if current.SHA == old {
			continue
		}
		if len(current.SHA) != 40 || want != "" && current.SHA != want {
			return "", conflict
		}
		return current.SHA, nil
	}
	return "", conflict
}

// Stored with the local account. Opening another preview does not extend the TTL.
const forkCheckInterval = 12 * time.Hour

type forkCheck struct {
	OwnerRepo string
	SHA       string
	Legacy    bool
	CheckedAt int64
}

func (f forkCheck) workflow() string {
	if f.Legacy {
		return bridgeWorkflow
	}
	return workflow
}

func (f forkCheck) fresh(ownerRepo string, now time.Time) bool {
	elapsed := now.Sub(time.Unix(f.CheckedAt, 0))
	return f.CheckedAt > 0 && elapsed >= 0 && elapsed < forkCheckInterval &&
		len(f.SHA) == 40 && strings.EqualFold(f.OwnerRepo, ownerRepo)
}

func (a *account) invalidateFork() {
	a.update(func(s *state) { s.ForkCheck = forkCheck{} })
}

func (a *account) previewFork(ctx context.Context, name string, now time.Time) (forkCheck, error) {
	s := a.view()
	if name != s.Name || !username.MatchString(name) {
		return forkCheck{}, access
	}
	cached := s.ForkCheck
	full := name + "/" + s.repoName()
	if cached.fresh(full, now) {
		if strings.EqualFold(full, upstream) && !cached.Legacy {
			return cached, nil
		}
		// An old name can redirect to a different owner. Check ownership before
		// touching Actions, without fetching commits or comparing against upstream.
		var repo repository
		err := a.get(ctx, "repos/"+full, &repo)
		if err == nil && strings.EqualFold(repo.owned(name), s.repoName()) {
			return cached, nil
		}
		if err != nil && err != missing {
			return forkCheck{}, err
		}
	}
	if cached.CheckedAt != 0 {
		a.invalidateFork()
	}
	a.say("checkingFork")
	sha, err := a.syncFork(ctx, name)
	if err != nil {
		return forkCheck{}, err
	}
	full = name + "/" + a.view().repoName()
	path := "repos/" + full
	legacy, err := a.workflowSource(ctx, path, sha)
	if err != nil {
		return forkCheck{}, err
	}
	if legacy {
		if strings.EqualFold(full, upstream) {
			return forkCheck{}, access
		}
		sha, err = a.ensureBridge(ctx, path, sha)
		if err != nil {
			return forkCheck{}, err
		}
	}
	result := forkCheck{OwnerRepo: full, SHA: sha, Legacy: legacy, CheckedAt: now.Unix()}
	a.update(func(s *state) { s.ForkCheck = result })
	return result, nil
}
