#!/bin/sh
set -eu

target=$1
ser_dir=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
app_dir="$target/opt/robotvasf-ser"
test -f "$ser_dir/ui/dist/index.html"
mkdir -p "$app_dir/web"
rsync -a --delete --exclude='__pycache__' --exclude='/web/' "$ser_dir/src/" "$app_dir/"
rsync -a --delete "$ser_dir/ui/dist/" "$app_dir/web/"
# Um upgrade incremental preserva metadados da versão Python anterior.
# Manter somente os metadados correspondentes ao código FastAPI instalado.
for ser_site in "$target"/usr/lib/python3*/site-packages; do
    [ -f "$ser_site/fastapi/__init__.py" ] || continue
    ser_fastapi_version=$(sed -n 's/^__version__ = "\([^"]*\)"/\1/p' "$ser_site/fastapi/__init__.py")
    [ -n "$ser_fastapi_version" ] || continue
    for ser_metadata in "$ser_site"/fastapi-*.dist-info; do
        [ -d "$ser_metadata" ] || continue
        if [ "${ser_metadata##*/}" != "fastapi-$ser_fastapi_version.dist-info" ]; then
            rm -rf -- "$ser_metadata"
        fi
    done
done
wants="$target/etc/systemd/system/multi-user.target.wants"
mkdir -p "$wants"
ln -sfn ../ser-backend.service "$wants/ser-backend.service"
ln -sfn ../ser-kiosk.service "$wants/ser-kiosk.service"
ln -sfn /usr/lib/systemd/system/connman.service "$wants/connman.service"
# Keep HDMI available for Cog and leave serial diagnostics available.
ln -sfn /dev/null "$target/etc/systemd/system/getty@tty1.service"

firmware_config="$BINARIES_DIR/rpi-firmware/config.txt"
if ! grep -qx 'dtoverlay=vc4-kms-v3d' "$firmware_config"; then
    printf '\ndtoverlay=vc4-kms-v3d\nenable_uart=1\n' >> "$firmware_config"
fi
if [ -x "$HOST_DIR/bin/dtc" ]; then
    mkdir -p "$BINARIES_DIR/rpi-firmware/overlays"
    "$HOST_DIR/bin/dtc" -@ -I dts -O dtb \
        -o "$BINARIES_DIR/rpi-firmware/overlays/robotvasf-audio.dtbo" \
        "$ser_dir/hardware/audio/overlay.dts"
fi
for setting in dtparam=spi=on dtparam=i2c_arm=on dtoverlay=robotvasf-audio; do
    if ! grep -qx "$setting" "$firmware_config"; then
        printf '%s\n' "$setting" >> "$firmware_config"
    fi
done

# Aliases de áudio compartilhados com Raspberry Pi OS.
cat "$ser_dir/hardware/audio/alsa.conf" "$ser_dir/buildroot/board/rootfs/etc/asound.conf" > "$target/etc/asound.conf"
