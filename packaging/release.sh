#!/usr/bin/env bash
# Publish the version in btweakz/__init__.py:
#   build the .deb and .rpm, sign them, rebuild the update repos on the gh-pages branch
#   (GitHub Pages serves them), tag, and make the GitHub release with both files.
#
#   packaging/release.sh NOTES.md            the real thing
#   packaging/release.sh --dry-run DIR       build + sign + write the Pages tree into DIR, publish nothing
#
# Before a real release it runs ~/.config/btweakz-release/pre-release VERSION, if that exists
# (it may commit and push: the clean-tree check comes after it). After one, post-release VERSION.
#
# Needs the signing key in ~/.config/btweakz-release (gnupg/ + fingerprint), which only the
# maintainer's computer has; it never goes to GitHub. Needs dpkg-deb, rpmbuild, rpmsign,
# apt-ftparchive (apt-utils), createrepo_c, gh.
#
# Every package installs its own repo file + key (packaging/repo/), so a person installs once
# from the Releases page and their system's own updates bring every later version from here.
# The gh-pages branch is rebuilt as ONE commit each time: only the latest packages, no history
# of 40 MB files.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/btweakz/__init__.py")"
PAGES_URL="https://spudalicious1969.github.io/btweakz"
REPO="spudalicious1969/btweakz"
die() { echo "release: $*" >&2; exit 1; }

DRY=""; NOTES=""
case "${1:-}" in
    --dry-run) DRY="${2:?--dry-run needs a directory}";;
    "") die "usage: packaging/release.sh NOTES.md | --dry-run DIR";;
    *) NOTES="$1"; [[ -s "$NOTES" ]] || die "no notes in $NOTES";;
esac

KEYDIR="${BTWEAKZ_RELEASE_KEYS:-$HOME/.config/btweakz-release}"
[[ -s "$KEYDIR/fingerprint" ]] || die "no signing key in $KEYDIR"
export GNUPGHOME="$KEYDIR/gnupg"
FPR="$(cat "$KEYDIR/fingerprint")"
# The key the packages carry must be the key that signs, or every update fails its check.
cmp -s <(gpg --export "$FPR") "$HERE/repo/btweakz.gpg" \
    || die "packaging/repo/btweakz.gpg is not the signing key's public half"

cd "$ROOT"
# Anything this maintainer's computer folds in first (e.g. pictures promoted on the gallery onto
# shipped themes). Its failure stops the release: what it was meant to carry would be missing.
if [[ -z "$DRY" && -x "$KEYDIR/pre-release" ]]; then
    echo "running $KEYDIR/pre-release"
    "$KEYDIR/pre-release" "$VERSION" || die "pre-release failed (exit $?); nothing was published"
fi
# The Software app shows this list as the version history.
grep -q "<release version=\"$VERSION\"" "$HERE/us.spudalicio.btweakz.metainfo.xml" \
    || die "add <release version=\"$VERSION\" date=...> to packaging/us.spudalicio.btweakz.metainfo.xml"
if [[ -z "$DRY" ]]; then
    git diff --quiet && git diff --cached --quiet || die "uncommitted changes"
    git fetch -q origin
    [[ "$(git rev-parse HEAD)" == "$(git rev-parse origin/main)" ]] || die "main isn't pushed (or is behind)"
    git rev-parse -q --verify "refs/tags/v$VERSION" >/dev/null && die "v$VERSION is already tagged: bump the version"
fi

# ---- build + sign -----------------------------------------------------------------------
"$HERE/build.sh"
DEB="dist/btweakz_${VERSION}_all.deb"
RPM="dist/btweakz-${VERSION}-1.noarch.rpm"
rpmsign --addsign --define "_gpg_name $FPR" --define "_gpg_path $GNUPGHOME" "$RPM" >/dev/null
echo "signed $RPM"

# ---- the Pages tree ---------------------------------------------------------------------
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
P="${DRY:-$WORK/pages}"
rm -rf "$P"; mkdir -p "$P/deb" "$P/rpm"

# apt: a flat repo (Suites: ./), signed Release + InRelease.
cp "$DEB" "$P/deb/"
(
    cd "$P/deb"
    apt-ftparchive packages . > Packages
    gzip -9kn Packages
    apt-ftparchive -o APT::FTPArchive::Release::Origin=Btweakz \
        -o APT::FTPArchive::Release::Label=Btweakz \
        -o APT::FTPArchive::Release::Description="Btweakz updates" release . > Release
    gpg --batch --yes -q -u "$FPR" --clearsign -o InRelease Release
    gpg --batch --yes -q -u "$FPR" -abs -o Release.gpg Release
)
# dnf: signed packages (gpgcheck=1). repomd.xml is signed too, for anyone who turns on
# repo_gpgcheck by hand; the shipped repo file can't (see packaging/repo/btweakz.repo).
cp "$RPM" "$P/rpm/"
createrepo_c -q "$P/rpm"
gpg --batch --yes -q -u "$FPR" --detach-sign --armor "$P/rpm/repodata/repomd.xml"

cp "$HERE/repo/btweakz.gpg" "$HERE/repo/btweakz.asc" "$HERE/repo/btweakz.sources" "$HERE/repo/btweakz.repo" "$P/"
touch "$P/.nojekyll"
cat > "$P/index.html" <<EOF
<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Btweakz updates</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:40em;margin:3em auto;padding:0 1em}code{background:#eee;padding:0 .3em}</style>
</head><body>
<h1>Btweakz updates</h1>
<p>This is where Btweakz's updates come from. You don't need to do anything here: installing
Btweakz once from its <a href="https://github.com/$REPO/releases/latest">Releases page</a> sets this
up, and new versions arrive with your system's own updates.</p>
<p>Latest: <strong>$VERSION</strong>. More about Btweakz: <a href="https://github.com/$REPO">github.com/$REPO</a>.</p>
<p>Signing key fingerprint: <code>$FPR</code></p>
</body></html>
EOF
echo "pages tree ready in $P"

if [[ -n "$DRY" ]]; then
    echo "dry run: nothing published"
    exit 0
fi

# ---- publish ----------------------------------------------------------------------------
(
    cd "$P"
    git init -q -b gh-pages
    git add -A
    git -c user.name="$(git -C "$ROOT" config user.name)" -c user.email="$(git -C "$ROOT" config user.email)" \
        commit -qm "Btweakz $VERSION"
    git push -q --force "$(git -C "$ROOT" remote get-url origin)" gh-pages
)
echo "pushed gh-pages"
# A first push of gh-pages usually turns Pages on by itself; asking again answers 409.
if ! gh api "repos/$REPO/pages" >/dev/null 2>&1; then
    gh api -X POST "repos/$REPO/pages" -f "source[branch]=gh-pages" -f "source[path]=/" >/dev/null 2>&1 || true
    gh api "repos/$REPO/pages" >/dev/null 2>&1 || die "couldn't turn on GitHub Pages (Settings > Pages > gh-pages)"
    echo "turned on GitHub Pages"
fi

git tag -a "v$VERSION" -m "Btweakz $VERSION"
git push -q origin "v$VERSION"
gh release create "v$VERSION" "$DEB" "$RPM" --repo "$REPO" --title "Btweakz $VERSION" --notes-file "$NOTES"
echo "released v$VERSION; Pages updates in a minute or two: $PAGES_URL"

# Anything else this maintainer's computer does per release (e.g. rebuilding a gallery site):
# an executable post-release in the key folder, given the version. Its failure is reported,
# not fatal: the release itself is already out.
HOOK="$KEYDIR/post-release"
if [[ -x "$HOOK" ]]; then
    echo "running $HOOK"
    "$HOOK" "$VERSION" || echo "release: post-release failed (exit $?); the release itself is out" >&2
fi
