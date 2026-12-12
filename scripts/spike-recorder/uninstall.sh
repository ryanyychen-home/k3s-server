#!/bin/sh
# managed-by=spike-recorder-v1
set -eu
[ "$(id -u)" -eq 0 ] || { echo 'Run with sudo.' >&2; exit 1; }
case "${1:-}" in ''|--purge) ;; *) echo 'Usage: spike-recorder-uninstall [--purge]' >&2; exit 1 ;; esac
[ "$#" -le 1 ] || exit 1
target=/opt/spike-recorder
[ ! -e /etc/systemd/system/spike-recorder.service ] ||
    grep -q '^# managed-by=spike-recorder-v1$' /etc/systemd/system/spike-recorder.service || {
        echo 'Unrecognized service unit; nothing removed.' >&2; exit 1;
    }
[ ! -L "$target" ] || { echo 'Refusing a symlink installation path.' >&2; exit 1; }
if [ -e "$target" ]; then
    [ "$(cat "$target/.managed-by-spike-recorder" 2>/dev/null || true)" = spike-recorder-v1 ] || {
        echo 'Unrecognized installation; nothing removed.' >&2; exit 1;
    }
fi
systemctl disable --now spike-recorder.service 2>/dev/null || true
rm -f /etc/systemd/system/spike-recorder.service
rm -rf -- /opt/spike-recorder
systemctl daemon-reload
systemctl reset-failed spike-recorder.service 2>/dev/null || true
if [ "${1:-}" = --purge ]; then
    [ ! -L /var/log/spike-recorder ] || { echo 'Refusing a symlink capture directory.' >&2; exit 1; }
    [ "$(cat /var/log/spike-recorder/.managed-by-spike-recorder 2>/dev/null || true)" = spike-recorder-v1 ] || {
        echo 'Unrecognized capture directory; retained.' >&2; exit 1;
    }
    rm -rf -- /var/log/spike-recorder
fi
rm -f /usr/local/sbin/spike-recorder-uninstall
echo 'Recorder removed. Captures retained unless --purge was specified.'
