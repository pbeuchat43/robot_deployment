"""Reviewable account/storage/USB setup for an explicitly selected site."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import shlex


def script(site):
    account = site["runtime_account"]
    paths = [site["storage"]["installation_root"], site["storage"]["data_root"]]
    profiles = site.get("camera_profiles", {"oak": None, "d455": None})
    rules = "# Managed robot_deployment compatible-device permissions.\n"
    if "oak" in profiles:
        rules += f'SUBSYSTEM=="usb", ENV{{DEVTYPE}}=="usb_device", ATTR{{idVendor}}=="03e7", OWNER="{account}", MODE="0660"\n'
    if "d455" in profiles:
        rules += f'SUBSYSTEM=="usb", ENV{{DEVTYPE}}=="usb_device", ATTR{{idVendor}}=="8086", ATTR{{idProduct}}=="0b5c", OWNER="{account}", MODE="0660"\n'
    setup = ""
    if "oak" in profiles or "d455" in profiles:
        setup += f'setup_rule /etc/udev/rules.d/99-robot-deployment-{account}.rules {shlex.quote(rules)}\n'
    camera = site.get("hardware", {}).get("front_camera", {})
    if camera.get("variant") == "zed_2i":
        serial = camera["device_ids"]["zed_2i"]
        port = camera["zed_video_usb_port"]
        video = camera["zed_video_usb_serial"]
        zed_rules = ("# Managed robot_deployment ZED 2i permissions.\n"
            f'SUBSYSTEM=="usb", ENV{{DEVTYPE}}=="usb_device", ATTR{{idVendor}}=="2b03", ATTR{{idProduct}}=="f881", ATTR{{serial}}=="{serial}", OWNER="{account}", MODE="0660"\n'
            f'SUBSYSTEM=="hidraw", ATTRS{{idVendor}}=="2b03", ATTRS{{idProduct}}=="f881", ATTRS{{serial}}=="{serial}", OWNER="{account}", MODE="0660"\n'
            f'SUBSYSTEM=="video4linux", KERNELS=="{port}", ATTRS{{idVendor}}=="2b03", ATTRS{{idProduct}}=="f880", ATTRS{{serial}}=="{video}", OWNER="{account}", MODE="0660"\n')
        setup += f'setup_rule /etc/udev/rules.d/99-robot-deployment-zed-{account}.rules {shlex.quote(zed_rules)}\n'
    return f'''#!/bin/bash
set -euo pipefail
test "$(id -u)" = 0
account={shlex.quote(account)}
if ! id "$account" >/dev/null 2>&1; then useradd --create-home --shell /bin/bash "$account"; fi
owner=$(id -u "$account")
group=$(id -gn "$account")
for directory in {shlex.join(paths)}; do
  test ! -L "$directory" || {{ echo "Refusing symlink storage: $directory" >&2; exit 2; }}
  if test -d "$directory" && test "$(stat -c %u "$directory")" != "$owner"; then
    test -z "$(find "$directory" -mindepth 1 -maxdepth 1 -print -quit)" || {{ echo "Refusing nonempty storage owned by another account: $directory" >&2; exit 2; }}
  fi
  install -d -o "$account" -g "$group" -m 0700 "$directory"
done
setup_rule() {{
  local rule=$1 expected=$2
  test ! -L "$rule"
  if test -e "$rule"; then
    test "$(cat "$rule")" = "${{expected%$'\\n'}}" || {{ echo 'Existing USB rule differs from the selected content' >&2; exit 2; }}
  else
    printf '%s' "$expected" > "$rule"
    chmod 0644 "$rule"
  fi
}}
{setup}udevadm control --reload-rules
printf '%s\\n' 'Account and storage ready. Replug compatible cameras to apply USB permissions. No firmware was flashed and no workload was started.'
'''
