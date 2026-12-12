#!/bin/sh
set -eu
[ "$(id -u)" -eq 0 ] || { echo 'Run with sudo.' >&2; exit 1; }
command -v python3 >/dev/null
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
target=/opt/spike-recorder
for path in "$target" /var/log/spike-recorder /etc/systemd/system/spike-recorder.service; do
    [ ! -L "$path" ] || { echo "Refusing symlink path: $path" >&2; exit 1; }
done
if [ -e /var/log/spike-recorder ]; then
    [ "$(cat /var/log/spike-recorder/.managed-by-spike-recorder 2>/dev/null || true)" = spike-recorder-v1 ] || {
        echo 'Refusing an unrecognized capture directory.' >&2; exit 1;
    }
fi
if [ -e /usr/local/sbin/spike-recorder-uninstall ]; then
    grep -q '^# managed-by=spike-recorder-v1$' /usr/local/sbin/spike-recorder-uninstall || {
        echo 'Refusing an unrecognized uninstall command.' >&2; exit 1;
    }
fi
if [ -e /etc/systemd/system/spike-recorder.service ]; then
    grep -q '^# managed-by=spike-recorder-v1$' /etc/systemd/system/spike-recorder.service || {
        echo 'Refusing to overwrite an unrecognized service.' >&2; exit 1;
    }
fi
if [ -e "$target" ] && [ "$(cat "$target/.managed-by-spike-recorder" 2>/dev/null || true)" != spike-recorder-v1 ]; then
    echo 'Refusing to overwrite an unrecognized installation.' >&2
    exit 1
fi
install -d -m 0755 "$target"
printf '%s\n' spike-recorder-v1 > "$target/.managed-by-spike-recorder"
install -m 0644 "$source_dir/recorder.py" "$target/recorder.py"
install -m 0644 "$source_dir/spike-recorder.service" /etc/systemd/system/spike-recorder.service
install -m 0755 "$source_dir/uninstall.sh" /usr/local/sbin/spike-recorder-uninstall
install -d -m 0700 /var/log/spike-recorder
printf '%s\n' spike-recorder-v1 > /var/log/spike-recorder/.managed-by-spike-recorder
systemctl daemon-reload
systemctl enable spike-recorder.service
systemctl restart spike-recorder.service
echo 'Installed. Stop: sudo systemctl stop spike-recorder'
echo 'Uninstall, keeping captures: sudo spike-recorder-uninstall'
echo 'Uninstall and delete captures: sudo spike-recorder-uninstall --purge'
