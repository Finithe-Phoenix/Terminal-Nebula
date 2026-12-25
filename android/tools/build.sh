#!/usr/bin/env bash
# Package native PIEs in the signed APK. No installer or compiler runs on a phone.
set -euo pipefail
cd "$(dirname "$0")/../.."
repo=$PWD
bin="${ANDROID_NDK_HOME:?}/toolchains/llvm/prebuilt/linux-x86_64/bin"
assets=$PWD/android/app/src/main/assets
src=$assets/tool-sources
cache=${NEBULA_DOWNLOADS:-"$PWD/android/build/downloads"}
mkdir -p "$src" "$cache"
fetch() {
    local url=$1 hash=$2 file="$cache/${1##*/}"
    if [[ ! -f "$file" ]]; then
        curl --retry 3 --max-time 180 -fsSL --proto '=https' --proto-redir '=https' "$url" -o "$file.part"
        echo "$hash  $file.part" | sha256sum -c -
        mv "$file.part" "$file"
    fi
    echo "$hash  $file" | sha256sum -c -
}
git=git-2.56.1
fetch "https://www.kernel.org/pub/software/scm/git/$git.tar.xz" f0b0bf89264b9bd2e1c640363e7529643989da76281600473c50745cd34a607f
python=https://www.python.org/ftp/python/3.14.11
fetch "$python/python-3.14.11-aarch64-linux-android.tar.gz" 7d4ee7897a964d7045a4f0938d19491583a5e747165d69ad25dfa038189e8ab4
fetch "$python/python-3.14.11-x86_64-linux-android.tar.gz" 01b813a6500a0408a5294883dec293ccd8aff1c8a906e4701aa097176c4b0cd0
fetch "$python/Python-3.14.11.tar.xz" 700b6544c39dab58dcde2d9358e77a3408995aa1bf9fa6eb51105432fe4e6335
# Keep the complete corresponding Git source, changes and build instructions with the binary.
cp "$cache/$git.tar.xz" android/tools/{build.sh,git-bionic.patch,python.py,launcher.c,NOTICE.txt} "$src/"
tar -xOf "$cache/$git.tar.xz" "$git/COPYING" > "$src/Git-COPYING.txt"
tar -xOf "$cache/Python-3.14.11.tar.xz" Python-3.14.11/Doc/license.rst > "$src/Python-notices.txt"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
for arch in aarch64 x86_64; do
    abi=$arch
    if [[ $arch == aarch64 ]]; then abi=arm64-v8a; fi
    cc=$bin/${arch}-linux-android29-clang
    dest="$repo/android/app/src/main/jniLibs/$abi"
    mkdir -p "$dest" "$work/$arch"
    (
        cd "$work/$arch"
        tar xf "$cache/$git.tar.xz"
        tar xf "$cache/python-3.14.11-$arch-linux-android.tar.gz"
        cd "$git"
        patch --fuzz=0 -p1 < "$repo/android/tools/git-bionic.patch"
        # Bionic has no thread cancellation. Keep pthreads, and use rename
        # for loose objects because SELinux disallows app-data hard links.
        make -s -j"${JOBS:-4}" git CC="$cc" AR="$bin/llvm-ar" \
          CFLAGS="-O2 -fPIE -ffunction-sections -fdata-sections" \
          LDFLAGS="-pie -Wl,-z,max-page-size=16384 -Wl,--gc-sections" \
          NO_RUST=1 NO_CURL=1 NO_OPENSSL=1 NO_EXPAT=1 NO_GETTEXT=1 NO_TCLTK=1 \
          NO_PERL=1 NO_PYTHON=1 NO_GITWEB=1 NO_STRLCPY= PTHREAD_LIBS= \
          HAVE_SYNC_FILE_RANGE= NO_UNIX_SOCKETS=1 NO_REGEX=1 OBJECT_CREATION_USES_RENAMES=1 \
          DEFAULT_PAGER=cat DEFAULT_EDITOR='neb edit' 'SHELL_PATH_CQ_SQ="/system/bin/sh"' prefix=/system
        "$bin/llvm-strip" -o "$dest/libneb_git.so" git
    )
    python3 android/tools/python.py "$work/$arch" "$dest" "$assets" "$cc"
    for tool in git python; do
        "$bin/llvm-readelf" -l "$dest/libneb_$tool.so" | grep 'Requesting program interpreter: /system/bin/linker64'
    done
done
