#!/usr/bin/env bash
# Build btweakz_<version>_all.deb and btweakz-<version>-1.noarch.rpm into dist/.
#
#   packaging/build.sh            both
#   packaging/build.sh deb|rpm    one
#
# Both come from one staged tree:
#   /usr/share/btweakz/{bin,btweakz,themes,wallpapers}   the app, run in place
#   /usr/bin/btweakz, btweakz-nowplaying                 symlinks into it
#   desktop entry, metainfo, icon
#   the update repo + its key (each format adds its own; see packaging/repo/)
# The app finds its themes and pictures next to its own code, so nothing is patched.
# Needs dpkg-deb for the .deb and rpmbuild for the .rpm (both build fine on Ubuntu).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/btweakz/__init__.py")"
PYPROJ="$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml")"
[[ "$VERSION" == "$PYPROJ" ]] || { echo "version mismatch: __init__ $VERSION, pyproject $PYPROJ" >&2; exit 1; }
WHAT="${1:-both}"

DIST="$ROOT/dist"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$DIST"

# ---- the staged tree ------------------------------------------------------------------
STAGE="$WORK/root"
APP="$STAGE/usr/share/btweakz"
mkdir -p "$APP" "$STAGE/usr/bin"
# Only what git tracks (no venv, no caches, nothing half-made), from the working tree.
( cd "$ROOT" && git ls-files -z -- bin btweakz themes wallpapers README.md LICENSE \
    | xargs -0 -I{} cp --parents {} "$APP/" )
find "$APP" -name '__pycache__' -prune -exec rm -rf {} +
chmod 755 "$APP/bin/"*
ln -s ../share/btweakz/bin/btweakz "$STAGE/usr/bin/btweakz"
ln -s ../share/btweakz/bin/btweakz-nowplaying "$STAGE/usr/bin/btweakz-nowplaying"
install -Dm644 "$HERE/us.spudalicio.btweakz.desktop" "$STAGE/usr/share/applications/us.spudalicio.btweakz.desktop"
install -Dm644 "$HERE/us.spudalicio.btweakz.mime.xml" "$STAGE/usr/share/mime/packages/us.spudalicio.btweakz.xml"
install -Dm644 "$HERE/us.spudalicio.btweakz.metainfo.xml" "$STAGE/usr/share/metainfo/us.spudalicio.btweakz.metainfo.xml"
install -Dm644 "$ROOT/btweakz/gui/icon.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/us.spudalicio.btweakz.svg"
install -Dm644 "$HERE/us.spudalicio.btweakz-128.png" "$STAGE/usr/share/icons/hicolor/128x128/apps/us.spudalicio.btweakz.png"
find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE" -type f ! -perm -u+x -exec chmod 644 {} +

# ---- .deb -------------------------------------------------------------------------------
if [[ "$WHAT" == both || "$WHAT" == deb ]]; then
    DEB="$WORK/deb"
    cp -a "$STAGE" "$DEB"
    mkdir -p "$DEB/DEBIAN"
    SIZE="$(du -sk --exclude=DEBIAN "$DEB" | cut -f1)"
    sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" "$HERE/debian/control.in" > "$DEB/DEBIAN/control"
    install -m755 "$HERE/debian/postinst" "$HERE/debian/prerm" "$DEB/DEBIAN/"
    install -m644 "$HERE/debian/conffiles" "$DEB/DEBIAN/"
    # The update repo: Ubuntu's Software Updates finds new versions from here on.
    install -Dm644 "$HERE/repo/btweakz.sources" "$DEB/etc/apt/sources.list.d/btweakz.sources"
    install -Dm644 "$HERE/repo/btweakz.gpg" "$DEB/etc/apt/keyrings/btweakz.gpg"
    find "$DEB" -type d -exec chmod 755 {} +
    dpkg-deb --root-owner-group -Zxz --build "$DEB" "$DIST/btweakz_${VERSION}_all.deb" >/dev/null
    echo "built dist/btweakz_${VERSION}_all.deb"
fi

# ---- .rpm -------------------------------------------------------------------------------
if [[ "$WHAT" == both || "$WHAT" == rpm ]]; then
    TOP="$WORK/rpmbuild"
    mkdir -p "$TOP"/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
    RPMROOT="$WORK/rpmroot"
    cp -a "$STAGE" "$RPMROOT"
    # The update repo: Fedora's Software finds new versions from here on.
    install -Dm644 "$HERE/repo/btweakz.repo" "$RPMROOT/etc/yum.repos.d/btweakz.repo"
    install -Dm644 "$HERE/repo/btweakz.asc" "$RPMROOT/etc/pki/rpm-gpg/RPM-GPG-KEY-btweakz"
    find "$RPMROOT" -type d -exec chmod 755 {} +
    tar --owner=0 --group=0 -cf "$TOP/SOURCES/btweakz-root.tar" -C "$RPMROOT" .
    sed "s/@VERSION@/$VERSION/" "$HERE/rpm/btweakz.spec.in" > "$TOP/SPECS/btweakz.spec"
    rpmbuild --quiet -bb --define "_topdir $TOP" --define "dist %{nil}" \
        --define "_binary_payload w9.xzdio" "$TOP/SPECS/btweakz.spec"
    cp "$TOP"/RPMS/noarch/btweakz-*.rpm "$DIST/"
    echo "built dist/$(basename "$TOP"/RPMS/noarch/btweakz-*.rpm)"
fi
