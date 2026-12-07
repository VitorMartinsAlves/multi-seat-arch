#!/usr/bin/env bash
set -euo pipefail

[[ $EUID -eq 0 ]] || {
  echo "Execute com sudo/root." >&2
  exit 1
}

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
WORK=${WORK:-/var/lib/multi-seat-arch/build}
JOBS=${JOBS:-$(nproc)}
ENGINE_REV=plasma-drm-v5
DLM_REF=68c48758c46d93c8e83abb2fb1ec168fa13d1a53
TOML_REF=62ce93ceb713dc49909d0fef1411f9d37bef83f2

export PKG_CONFIG_PATH="/usr/local/lib/pkgconfig:/usr/local/lib64/pkgconfig:${PKG_CONFIG_PATH:-}"

pacman -S --needed --noconfirm git make meson ninja gcc cmake pkgconf patch libdrm python systemd-libs

cat >/etc/ld.so.conf.d/multi-seat-arch.conf <<'EOF'
/usr/local/lib
/usr/local/lib64
EOF
ldconfig

mkdir -p "$WORK"
cd "$WORK"

clone_or_checkout() {
  local url=$1 dir=$2 ref=${3:-} fallback=${4:-}

  if [[ -d "$dir/.git" ]]; then
    if ! git -C "$dir" fetch --all --tags --prune; then
      echo "Aviso: falha ao atualizar $dir pela origem; usando checkout local existente." >&2
    fi
    git -C "$dir" reset --hard
    git -C "$dir" clean -fdx
  else
    if ! git clone "$url" "$dir"; then
      if [[ -n "$fallback" ]]; then
        echo "Origem indisponível; tentando mirror: $fallback"
        git clone "$fallback" "$dir"
      else
        echo "Falha ao clonar $url e não há mirror configurado." >&2
        exit 11
      fi
    fi
  fi

  if [[ -n "$ref" ]]; then
    if ! git -C "$dir" checkout --force "$ref"; then
      echo "Falha ao selecionar ref $ref em $dir." >&2
      exit 12
    fi
  else
    local branch
    branch=$(git -C "$dir" symbolic-ref --short HEAD 2>/dev/null || true)
    if [[ -n "$branch" ]]; then
      if ! git -C "$dir" pull --ff-only origin "$branch"; then
        echo "Aviso: pull falhou em $dir; mantendo checkout local." >&2
      fi
    fi
  fi
}

build_make() {
  local dir=$1
  make -C "$dir" -j"$JOBS"
  make -C "$dir" install
}

build_meson() {
  local dir=$1
  shift
  rm -rf "$dir/build"
  meson setup "$dir/build" "$dir" \
    --prefix=/usr/local \
    --buildtype=release \
    "$@"
  ninja -C "$dir/build" -j"$JOBS"
  ninja -C "$dir/build" install
}

clone_or_checkout https://github.com/cktan/tomlc99.git tomlc99 "$TOML_REF"
build_make tomlc99

if [[ -e /usr/local/lib/pkgconfig && ! -d /usr/local/lib/pkgconfig ]]; then
  legacy_pkgconfig_backup="/usr/local/lib/pkgconfig.msa-legacy-$(date +%Y%m%d%H%M%S)"
  echo "Corrigindo instalação legada: /usr/local/lib/pkgconfig era um arquivo."
  mv /usr/local/lib/pkgconfig "$legacy_pkgconfig_backup"
  echo "Backup salvo em: $legacy_pkgconfig_backup"
fi
install -d /usr/local/lib/pkgconfig

cat >/usr/local/lib/pkgconfig/libtoml.pc <<'EOF'
prefix=/usr/local
exec_prefix=${prefix}
libdir=${exec_prefix}/lib
includedir=${prefix}/include

Name: libtoml
Description: TOML C99 library
Version: 1.0
Libs: -L${libdir} -ltoml
Cflags: -I${includedir}
EOF

if [[ -f /usr/local/lib/libtoml.so.1.0 && ! -e /usr/local/lib/libtoml.so ]]; then
  ln -s libtoml.so.1.0 /usr/local/lib/libtoml.so
fi
ldconfig

if ! pkg-config --exists libtoml; then
  echo "Falha: pkg-config não consegue localizar libtoml." >&2
  echo "PKG_CONFIG_PATH=$PKG_CONFIG_PATH" >&2
  cat /usr/local/lib/pkgconfig/libtoml.pc >&2 || true
  exit 6
fi
link_check=$(mktemp -d)
trap 'rm -rf "$link_check"' EXIT
if ! printf '#include <toml.h>\nint main(void){return 0;}\n' \
  | cc -x c - -o "$link_check/libtoml-check" $(pkg-config --cflags --libs libtoml); then
  echo "Falha: libtoml foi encontrada pelo pkg-config, mas não pode ser vinculada." >&2
  exit 7
fi
rm -rf "$link_check"
trap - EXIT

echo "libtoml detectada: $(pkg-config --modversion libtoml)"

# Pin the reviewed mirror revision so upgrades cannot silently change lease
# allocation behavior. A new directory avoids an old Gerrit checkout.
clone_or_checkout https://github.com/AGLExport/drm-lease-manager.git drm-lease-manager-pinned "$DLM_REF"
python "$SCRIPT_DIR/patch-dlm-ownership.py" "$WORK/drm-lease-manager-pinned"
python "$SCRIPT_DIR/patch-dlm-transport.py" "$WORK/drm-lease-manager-pinned"
build_meson drm-lease-manager-pinned -Denable-systemd=true -Denable-docs=false
ldconfig

bin=/usr/local/bin/drm-lease-manager
[[ -x "$bin" ]] || { echo "Falha: $bin não foi instalado." >&2; exit 4; }
missing=$(ldd "$bin" | grep 'not found' || true)
[[ -z "$missing" ]] || { echo "$missing" >&2; exit 5; }
pkg-config --exists libdlmclient
install -d /usr/local/share/multi-seat-arch
printf '%s\n' "$ENGINE_REV" >/usr/local/share/multi-seat-arch/engine-version
echo "Engine DRM lease para Plasma instalada."
