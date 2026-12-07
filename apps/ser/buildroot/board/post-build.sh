#!/bin/sh
set -eu

target=$1
ser_dir=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
app_dir="$target/opt/robotvasf-ser"
test -x "$target/usr/bin/cage"
test -x "$target/usr/bin/dbus-run-session"
test -f "$ser_dir/ui/main.py"
test -f "$ser_dir/ui/Main.qml"
test -f "$ser_dir/ui/assets/wallpaper.png"
mkdir -p "$app_dir/ui"
rsync -a --delete --delete-excluded --exclude='__pycache__' --exclude='*.md' "$ser_dir/src/" "$app_dir/"
rsync -a --delete --delete-excluded --exclude='__pycache__' --exclude='*.md' "$ser_dir/ui/" "$app_dir/ui/"
mkdir -p "$app_dir/storage"
rsync -a --delete "$ser_dir/storage/" "$app_dir/storage/"
install -m 0644 "$ser_dir/raspberry-pi-os/ui.py" "$app_dir/ui.py"
python3 "$ser_dir/buildroot/board/qt_wheels.py" install "$ser_dir/output/qt-wheels" --target "$target"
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
if [ -f "$target/usr/lib/systemd/system/bluetooth.service" ]; then
    ln -sfn /usr/lib/systemd/system/bluetooth.service "$wants/bluetooth.service"
fi
# Keep HDMI available for the Qt kiosk and leave serial diagnostics available.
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
for setting in dtparam=spi=on dtparam=i2c_arm=on dtparam=i2c_arm_baudrate=10000 dtoverlay=robotvasf-audio; do
    if ! grep -qx "$setting" "$firmware_config"; then
        printf '%s\n' "$setting" >> "$firmware_config"
    fi
done

# Aliases de áudio compartilhados com Raspberry Pi OS.
cat "$ser_dir/hardware/audio/alsa.conf" "$ser_dir/buildroot/board/rootfs/etc/asound.conf" > "$target/etc/asound.conf"
