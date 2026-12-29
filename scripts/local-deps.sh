# Source from the repository root when using locally unpacked Debian packages.

export base="$PWD/build"
export PATH="$base/deps/usr/bin:$PATH"
export LD_LIBRARY_PATH="$base/deps/usr/lib/x86_64-linux-gnu"
export BISON_PKGDATADIR="$base/deps/usr/share/bison"
export HOSTCFLAGS="-I$base/deps/usr/include -I$base/deps/usr/include/x86_64-linux-gnu"
export HOSTLDFLAGS="-L$base/deps/usr/lib/x86_64-linux-gnu"
if [[ -x "$base/br/host/bin/m4" ]]; then export M4="$base/br/host/bin/m4"; fi
