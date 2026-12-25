#!/bin/bash
# Runs in a container without network: builds the package in /package (its source) with AddressSanitizer
# and writes the Python package as a tar file to standard output.
set -euo pipefail
exec 3>&1 1>&2
name=$1
cp -r /package /work/src && cd /work/src
export TMPDIR=/work/tmpdir; mkdir -p /work/out/"$name" $TMPDIR
suffix=$(python3 -c 'import sysconfig; print(sysconfig.get_config_var("EXT_SUFFIX"))')
export HOME=/work CARGO_HOME=/work/cargo CARGO_TARGET_DIR=/work/target CARGO_NET_OFFLINE=true RUSTC_BOOTSTRAP=1
export RUSTUP_TOOLCHAIN=$(basename /usr/local/rustup/toolchains/*)
export CC=clang CXX=clang++ PYO3_PYTHON=$(command -v python3)
export RUSTFLAGS="-Zsanitizer=address -Cforce-frame-pointers=yes"
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_DEBUG=1 CARGO_PROFILE_RELEASE_STRIP=none
C="-fsanitize=address -shared-libsan -fno-omit-frame-pointer -g"

crate() {  # The crate's folder, the folder of its Python files, and more arguments for cargo
    local folder=$1 files=$2
    shift 2
    export CFLAGS=$C PYO3_BUILD_EXTENSION_MODULE=1
    (cd "$folder" && cargo build --release --lib --target x86_64-unknown-linux-gnu "$@")
    cp "$files"/*.py /work/out/"$name"/
    cp target/x86_64-unknown-linux-gnu/release/lib"$name".so /work/out/"$name"/"$name$suffix" 2>/dev/null ||
        cp /work/target/x86_64-unknown-linux-gnu/release/lib"$name".so /work/out/"$name"/"$name$suffix"
}

case $name in
    orjson | meteorjson) crate . pysrc/"$name" 2>&1 ;;
    armorjson) crate . python/armorjson --features extension-module ;;
    xorjson) crate rust xorjson ;;
    braced)
        BRACED_SANITIZE=1 LDSHARED="clang -shared -shared-libsan" python3 setup.py -q build_ext --build-lib /work/lib --build-temp /work/tmp
        cp src/braced/*.py /work/lib/braced/*.so /work/out/braced/ ;;
    nbjson)
        cmake -S . -B /work/build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_FLAGS="$C" -DCMAKE_CXX_FLAGS="$C -DNBJSON_VERSION='\"0\"'" \
            -DCMAKE_MODULE_LINKER_FLAGS="$C -fuse-ld=lld" -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=OFF
        cmake --build /work/build
        cp src/nbjson/*.py /work/build/*.so /work/out/nbjson/ ;;
    planted)  # A module of one C file, for checking that errors are found
        clang $C -shared -fPIC -O1 $(python3-config --includes) planted.c -o /work/out/planted/__init__"$suffix" ;;
    *)
        echo "build.sh doesn't know how to build $name"
        exit 2 ;;
esac
tar -C /work/out -cf - . >&3
