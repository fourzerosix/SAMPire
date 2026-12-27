# Releasing SAMPire

Publishing a GitHub Release does everything:

| Workflow file | What it does | Result |
| --- | --- | --- |
| `.github/workflows/python-publish.yml` | tests on Linux and macOS, checks tag == version, builds, `twine check`, publishes | https://pypi.org/project/sampire/ and wheel + sdist attached to the release |
| `.github/workflows/docker-deploy.yml` | builds a multi-arch image (amd64, arm64) and pushes it | `fourzerosix/sampire` on Docker Hub and `ghcr.io/fourzerosix/sampire`, tags `X.Y.Z`, `X.Y`, `latest` |
| `.github/workflows/static.yml` | builds the site from `site/` plus README, CHANGELOG, docs and the gallery images | https://fourzerosix.github.io/SAMPire/ |
| `.github/workflows/ci.yml` | tests on every push and pull request (Linux x4 Python versions, macOS), plus a build-and-check of the package | green badge |

## One-time setup

Do these once, before the first release. Each takes a minute.

1. **PyPI trusted publishing** (no token needed). Go to https://pypi.org/manage/account/publishing/ and add a
   *pending publisher*: project `sampire`, owner `fourzerosix`, repository `SAMPire`, workflow `python-publish.yml`,
   environment `pypi`.
2. **GitHub environment**: repo Settings > Environments > New environment named `pypi`. Leave "Deployment branches and tags"
   on *No restriction* (or add a tag rule `v*`), because release runs come from a tag.
3. **GitHub Pages**: repo Settings > Pages > Build and deployment > Source: **GitHub Actions**. Then Settings > Environments >
   `github-pages` > Deployment branches and tags > add a **tag** rule `v*` (the default only allows `main`, which blocks
   release-triggered deploys).
4. **Docker Hub** (optional): create an access token at https://hub.docker.com/settings/security with **Read, Write, Delete**
   permission (Read & Write can push images but is refused when the workflow updates the repository description), then in the repo
   Settings > Secrets and variables > Actions add `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN`. Without them only GHCR is published.
   The Docker Hub page text comes from `docker/HUB_README.md` (Docker Hub caps it at 25,000 bytes, the main README is longer).
5. **GHCR visibility**: after the first push, open the package at https://github.com/fourzerosix?tab=packages, Package settings,
   and set it to Public.
6. Settings > Actions > General > Workflow permissions: leave the default; the workflows request what they need.

## Every release

```bash
make bump V=0.4.1              # edits sampire/__init__.py and adds a CHANGELOG section
$EDITOR CHANGELOG.md           # describe the changes
git commit -am "Release 0.4.1" && git push
make release-check             # version, changelog and clean tree are consistent
gh release create v0.4.1 --generate-notes      # or the web UI: Releases > Draft a new release
```

For a release whose version and changelog section are already in the tree (0.4.1 ships that way), skip `make bump`:

```bash
git add -A && git commit -m "SAMPire 0.4.1" && git push
gh release create v0.4.1 --title "SAMPire 0.4.1" --generate-notes
```

The tag must be `v` plus the version in `sampire/__init__.py`. The PyPI workflow refuses to publish if they differ.
Watch progress in the Actions tab. PyPI never accepts the same version twice, so a failed publish needs a new version number
(for example 0.4.1).

## Package size

The wheel carries about 50 MB of sounds (the packs are FLAC and Ogg, which do not compress further). PyPI accepts files up to
100 MB by default, so there is headroom, but think twice before adding a 40 MB pack. `scripts/build_packs.py` writes
16-bit FLAC to keep things small; see `docs/SOUND_PACKS.md`.

## If something fails

| Symptom | Fix |
| --- | --- |
| PyPI step: "invalid-publisher" | The pending publisher on PyPI does not match owner, repo, workflow name (`python-publish.yml`) or environment (`pypi`) exactly |
| "Tag vX does not match version" | Bump `sampire/__init__.py`, push, delete the release and tag, create them again |
| PyPI: "File size too large" | The wheel went over the limit: trim a pack or ask PyPI for a size increase |
| Docker Hub login fails | Re-create the token; the username is your Docker Hub login, not your email |
| Pages: "Get Pages site failed" or 404 | Settings > Pages > Source must be "GitHub Actions" |
| Pages: "Tag vX is not allowed to deploy to github-pages" | Add a tag rule `v*` under Settings > Environments > github-pages |
| The macOS test job fails | The release is blocked on purpose; fix the test, bump the version, release again |
| Need the logs | `gh run list --limit 5` then `gh run view RUN_ID --log-failed` |
| Workflows do not start | The release must be *published* (not a draft), and created by you, not by another workflow using `GITHUB_TOKEN` |

## Re-releasing after a failed run

If PyPI never received the version (the publish job did not run), you can delete the release and tag and recreate them.
If anything was already published (for example the Docker image), bump to the next patch version instead.
After a fix: `make bump V=0.4.1`, edit `CHANGELOG.md`, commit, push, `gh release create v0.4.1 --generate-notes`.

## README images

Use absolute URLs for images in `README.md` (`https://raw.githubusercontent.com/fourzerosix/SAMPire/main/assets/images/...`).
Relative paths work on GitHub but break on PyPI and Docker Hub, which render the same README. Do **not** use
`github.com/.../blob/main/...` links for images: they point at a web page, not at the picture, so the image does not show.
