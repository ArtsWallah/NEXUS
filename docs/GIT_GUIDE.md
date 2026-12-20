# Git and GitHub with NEXUS

**Git** tracks snapshots on your machine. **GitHub** hosts a copy you can share, review, and test. You can work with Git offline.

## From edits to a commit

`git init` creates the local repository metadata in `.git`. NEXUS already has a repository. Your **working directory** is where you edit files. The **staging area** contains the versions selected for the next **commit**, which is a named snapshot with a parent in history.

```mermaid
flowchart LR
    W["Working directory"] -->|git add| S["Staging area"]
    S -->|git commit| L["Local branch"]
    L -->|git push| R["GitHub branch"]
    R -->|git fetch| T["Remote-tracking branch"]
    T -->|merge or fast-forward| L
```

```powershell
git status --short
git diff
git add -- docs/GIT_GUIDE.md
git diff --cached
git commit -m "docs: explain the NEXUS Git workflow"
```

A conventional commit starts with a type such as `feat`, `fix`, `docs`, `test`, or `ci`, followed by a short description.

## Branches, remotes, and review

A branch is a movable name that points to a commit. Use `main` for stable snapshots, `develop` for integration, and feature branches while actively developing a phase. To inspect the connections, run `git remote -v`, `git branch -vv`, and `git log --all --oneline --decorate`. The conventional remote name is `origin`.

A **push** sends local commits and updates the named remote branch. A **fetch** updates your local knowledge of GitHub branches. A **pull** fetches and integrates remote work. Use `git pull --ff-only` when you expect your branch to have no divergent local commits.

A **merge** brings two histories together. A feature **pull request** asks maintainers to review a branch and merge it into a target such as `develop`. If Git reports a merge conflict, inspect `git status`, open the conflicting files, decide how to combine both changes, remove the conflict markers, and run the tests. Stage the resolved files and follow Git's instructions to finish the merge.

## Tags, releases, and automation

A **tag** names a specific commit. NEXUS's existing `v0.1.0` marks the repository-intelligence milestone. Inspect it with `git show --stat v0.1.0`. A GitHub **release** can attach notes and downloadable assets to a tag.

**GitHub Actions** runs workflows when events occur. The NEXUS CI workflow exercises the supported Python versions for pushes and PRs on `main` and `develop`. **Continuous integration** checks changes as they come together. **Continuous delivery or deployment** adds steps for shipping the tested artifact. NEXUS currently configures CI testing. Check a run under the repository's Actions tab and open the failing job for its Python version and test output.
