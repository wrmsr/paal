#!/bin/bash
# Cross-compiles CPython 3.14.10 (free-threaded, shared) for aarch64 glibc Linux with the host clang + lld against
# $A64/sysroot, installs it into $A64/py, and replaces bin/python3.14t by a shell script that re-enters qemu (there
# is no binfmt_misc here, and sys.executable has to be something execve() can start).
set -euo pipefail
. "$(dirname -- "$0")/env.sh"

if [ ! -d "$A64_CPYTHON_SRC" ]; then
    cp -r "$A64_REPO/ref/cpython" "$A64_CPYTHON_SRC"    # never build in the repository's ref/cpython itself
fi
rm -f "$A64_CPYTHON_SRC/.git"                           # a dangling submodule pointer in the copy

rm -rf "$A64_CPYTHON_BUILD" "$A64_PREFIX"
mkdir -p "$A64_CPYTHON_BUILD"
cd "$A64_CPYTHON_BUILD"

# pkg-config must only ever see the sysroot's .pc files (the host's would hand out x86-64 paths).
export PKG_CONFIG_LIBDIR="$A64_SYSROOT/usr/lib/$A64_TARGET/pkgconfig:$A64_SYSROOT/usr/share/pkgconfig"
export PKG_CONFIG_SYSROOT_DIR="$A64_SYSROOT"
unset PKG_CONFIG_PATH || true

"$A64_CPYTHON_SRC/configure" \
    --host=$A64_TARGET \
    --build=x86_64-linux-gnu \
    --with-build-python="$A64_BUILD_PYTHON" \
    --prefix="$A64_PREFIX" \
    --enable-shared \
    --disable-gil \
    --without-ensurepip \
    CC="$A64_CC" \
    CXX="$A64_CXX" \
    AR=llvm-ar \
    RANLIB=llvm-ranlib \
    READELF=llvm-readelf \
    LDFLAGS="-fuse-ld=lld -Wl,-rpath,$A64_PREFIX/lib" \
    ac_cv_file__dev_ptmx=no \
    ac_cv_file__dev_ptc=no \
    ac_cv_buggy_getaddrinfo=no \
    > configure.log 2>&1

make -j"$A64_JOBS" > make.log 2>&1
make install > install.log 2>&1

# The real ELF moves aside; a script takes its name. `-0 "$0"` makes argv[0] (and so sys.executable, and the
# prefix search) the script itself, so every child started through sys.executable re-enters qemu the same way.
mv "$A64_PREFIX/bin/python3.14t" "$A64_PYTHON_ELF"
cat > "$A64_PYTHON" <<EOF
#!/bin/sh
exec qemu-aarch64 -L "$A64_SYSROOT" -0 "\$0" "$A64_PYTHON_ELF" "\$@"
EOF
chmod +x "$A64_PYTHON"

"$A64_PYTHON" -c "import platform, sysconfig, sys; print(sys.executable); print(platform.machine(), sysconfig.get_config_var('Py_GIL_DISABLED'), sys.version)"
