#!/bin/sh
# The same plugin as WebAssembly, in Docker: Blood needs lld for it, and wasm3 is what pib would have to carry.
# usage: docker build -t pib-bench bench && docker run --rm -u 0 -v "$PWD/bench/plugins:/src:ro" pib-bench sh /src/wasm/go.sh
set -e
apt-get update -qq > /dev/null; apt-get install -y -qq lld git clang > /dev/null 2>&1
export PATH=/home/node/.blood/bin:$PATH HOME=/home/node
mkdir -p /w/src; cp /src/src/gate.blood /src/src/library.blood /w/src; cp /src/wasm/host.c /w; cd /w
echo 'Package { name: "routes", toolchain: "0.0.28", ffi: Ffi { symbols: ["pib_plugin_call"] } }' > package.blood
git clone -q https://github.com/wasm3/wasm3 /wasm3; git -C /wasm3 checkout -q 28ecb9a
# With SIMD, which Blood uses by default, wasm3 refuses the module.
BLOOD_CPU=-mno-simd128 blood build routes.library --target wasm32-unknown-unknown --emit cdylib -o plugin.wasm
echo 'int main(void){return 0;}' > empty.c
for f in empty.c "host.c /wasm3/source/*.c -I/wasm3/source -lm"; do clang -O2 -ffunction-sections -Wl,--gc-sections -s $f -o "$(echo "$f" | cut -d. -f1)"; done
ls -l host empty plugin.wasm | awk '{ print $5, $9 }'
./host plugin.wasm
