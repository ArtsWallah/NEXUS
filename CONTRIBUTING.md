# Contributing to NEXUS

Discuss the behavior you want to change in an issue. Include a minimal synthetic example, the command you ran, and your Python version and OS. Keep reports from private repositories out of public issues.

## Work on a change

Use `main` for stable checkpoints and `develop` for integration. Branch ongoing phase work from `develop` and target `develop` in pull requests. Names reserved for phase work include `feature/code-intelligence`, `feature/knowledge-graph`, `feature/backend`, and `feature/dashboard`. Create a branch when the corresponding work starts.

```powershell
git switch develop
git pull --ff-only
git switch -c feature/example-change
python -m unittest discover -s tests -v
python .github/scripts/verify_cli.py
git diff
```

Use focused conventional commits such as `fix: preserve relative paths in analysis reports`. Keep Python 3.10 compatibility and standard-library runtime dependencies. Use temporary test fixtures and protect both JSON schemas. Explain changes to public behavior in the PR. See the [Git guide](docs/GIT_GUIDE.md).
