#!/usr/bin/env python3
"""birdcam setup: starts the gallery server, asks for Wi-Fi details, flashes the ESP32-CAM and checks
that the camera comes online.

    tools/setup.py                 # interactive
    tools/setup.py --help          # options (e.g. --server-url for a server on another machine)

Steps:
  1. server: downloads the models if missing and starts the Docker container (deploy/docker-compose.yml);
  2. camera token: creates the device in the server's database (or rotates its token);
  3. firmware/include/secrets.h: Wi-Fi, server address, token, OTA password (file mode 600);
  4. flashing over USB with PlatformIO (`pio`, or `uvx --from platformio` when pio is missing);
  5. reads the camera's serial log until it reports its IP, then checks http://<ip>/status.

Requirements: Linux or macOS, Python 3.9+, Docker with compose (for the local server), and either
PlatformIO or uv. The Wi-Fi password and the tokens are never printed.
"""

from __future__ import annotations

import argparse
import getpass
import glob
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPLOY = ROOT / "deploy"
FIRMWARE = ROOT / "firmware"
SECRETS = FIRMWARE / "include" / "secrets.h"
MODELS = ROOT / "backend" / "models"
PORT = 8077


# --- helpers -------------------------------------------------------------------------------------

def say(msg: str) -> None:
    print(f"\033[1;32m==>\033[0m {msg}", flush=True)


def warn(msg: str) -> None:
    print(f"\033[1;33m!!\033[0m {msg}", flush=True)


def die(msg: str) -> None:
    print(f"\033[1;31mxx\033[0m {msg}", file=sys.stderr)
    sys.exit(1)


def ask(prompt: str, default: str | None = None, yes: bool = False) -> str:
    if yes and default is not None:
        return default
    suffix = f" [{default}]" if default else ""
    while True:
        v = input(f"{prompt}{suffix}: ").strip()
        if v or default is not None:
            return v or default  # type: ignore[return-value]


def confirm(prompt: str, default: bool = True, yes: bool = False) -> bool:
    if yes:
        return default
    v = input(f"{prompt} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    return default if not v else v.startswith(("y", "t"))


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=True, **kw)


def http_json(url: str, timeout: float = 3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def lan_ip() -> str:
    """The address of this machine on the LAN (the interface used for outgoing traffic)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # TEST-NET address: no packet is sent for a UDP connect
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def c_string(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


# --- 1. server -----------------------------------------------------------------------------------

def compose_cmd() -> list[str]:
    if shutil.which("docker"):
        if subprocess.run(["docker", "compose", "version"], capture_output=True).returncode == 0:
            return ["docker", "compose"]
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    die("Docker with compose is required for the local server (or use --server-url for an existing server).")
    raise AssertionError


def local_timezone() -> str:
    tz = os.environ.get("TZ")
    if tz:
        return tz
    try:
        out = subprocess.run(["timedatectl", "show", "-p", "Timezone", "--value"], capture_output=True, text=True)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except FileNotFoundError:
        pass
    link = Path("/etc/localtime")
    if link.is_symlink():
        m = re.search(r"zoneinfo/(.+)$", str(link.resolve()))
        if m:
            return m.group(1)
    return "UTC"


def start_server(yes: bool) -> None:
    if not (MODELS / "detector.tflite").exists():
        say("downloading the ML models (~8 MB)")
        run([str(ROOT / "tools" / "fetch_models.sh")], stdout=subprocess.DEVNULL)
    dc = compose_cmd()
    env_file = DEPLOY / ".env"
    if not env_file.exists():
        tz = ask("Time zone of the gallery (the journal groups visits by local day)", local_timezone(), yes)
        env_file.write_text(f"BIRDCAM_UID={os.getuid()}\nBIRDCAM_GID={os.getgid()}\nBIRDCAM_TZ={tz}\n")
    (DEPLOY / "data").mkdir(exist_ok=True)
    say("building and starting the server container (the first build takes a few minutes)")
    run([*dc, "up", "-d", "--build"], cwd=DEPLOY)
    for _ in range(60):
        try:
            http_json(f"http://127.0.0.1:{PORT}/api/system")
            say(f"server is up: http://{lan_ip()}:{PORT}")
            return
        except OSError:
            time.sleep(2)
    die(f"the server does not respond; logs: cd deploy && {' '.join(dc)} logs birdcam")


def device_token(name: str) -> str:
    out = subprocess.run(
        ["docker", "exec", "birdcam", "python", "-m", "app.cli", "token", name],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        die(f"could not create the camera token: {out.stderr.strip()}")
    return out.stdout.strip().splitlines()[-1]


# --- 2. Wi-Fi --------------------------------------------------------------------------------------

def visible_networks() -> list[str]:
    if not shutil.which("nmcli"):
        return []
    out = subprocess.run(["nmcli", "-t", "-f", "SSID,FREQ", "dev", "wifi", "list"], capture_output=True, text=True)
    nets = []
    for line in out.stdout.splitlines():
        ssid, _, freq = line.rpartition(":")
        ssid = ssid.replace("\\:", ":")
        if ssid and freq.startswith("2") and ssid not in nets:  # ESP32 supports 2.4 GHz only
            nets.append(ssid)
    return nets


def ask_wifi(args) -> tuple[str, str]:
    ssid = args.ssid
    if not ssid:
        nets = visible_networks()
        if nets:
            print("2.4 GHz networks in range (the ESP32 cannot use 5 GHz):")
            for i, n in enumerate(nets[:15], 1):
                print(f"  {i:2}. {n}")
        v = ask("Wi-Fi network for the camera (number or name)")
        ssid = nets[int(v) - 1] if v.isdigit() and 0 < int(v) <= len(nets[:15]) else v
    password = os.environ.get("BIRDCAM_WIFI_PASS")
    if password is None:
        password = getpass.getpass(f"Password for {ssid} (not shown): ")
    if len(ssid) > 32:
        die("an SSID has at most 32 characters")
    return ssid, password


# --- 3. secrets.h ----------------------------------------------------------------------------------

def write_secrets(ssid: str, password: str, server_url: str, token: str, hostname: str, yes: bool, force: bool) -> None:
    if SECRETS.exists():
        # never replace an existing configuration silently: it holds the OTA password the camera expects
        if yes and not force:
            die(f"{SECRETS.relative_to(ROOT)} already exists; pass --force to replace it (a .bak copy is kept)")
        if not force and not confirm(f"{SECRETS.relative_to(ROOT)} exists. Replace it (a .bak copy is kept)?", False):
            die("cancelled")
        backup = SECRETS.with_suffix(".h.bak")
        shutil.copy2(SECRETS, backup)
        backup.chmod(0o600)
        say(f"previous configuration saved as {backup.relative_to(ROOT)}")
    ota = secrets.token_urlsafe(12)
    SECRETS.write_text(
        "// Generated by tools/setup.py. Keep it private (it is in .gitignore).\n"
        "#pragma once\n\n"
        f"#define WIFI_SSID {c_string(ssid)}\n"
        f"#define WIFI_PASS {c_string(password)}\n\n"
        f"#define SERVER_URL {c_string(server_url)}\n"
        f"#define DEVICE_TOKEN {c_string(token)}\n\n"
        f"#define DEVICE_HOSTNAME {c_string(hostname)}   // mDNS: {hostname}.local\n"
        f"#define OTA_PASSWORD {c_string(ota)}\n"
    )
    SECRETS.chmod(0o600)
    say(f"wrote {SECRETS.relative_to(ROOT)} (the OTA password is in that file)")


# --- 4. flashing -----------------------------------------------------------------------------------

def pio_cmd() -> list[str]:
    if shutil.which("pio") and subprocess.run(["pio", "--version"], capture_output=True).returncode == 0:
        return ["pio"]
    if shutil.which("uvx"):
        return ["uvx", "--python", "3.12", "--from", "platformio", "--with", "intelhex", "pio"]
    die("PlatformIO is required: install it (https://platformio.org/install/cli) or install uv")
    raise AssertionError


def serial_ports() -> list[str]:
    pats = ["/dev/ttyUSB*", "/dev/ttyACM*", "/dev/cu.usbserial*", "/dev/cu.wchusbserial*", "/dev/cu.SLAB*"]
    return sorted(p for pat in pats for p in glob.glob(pat))


def choose_port(arg: str | None, yes: bool) -> str:
    if arg:
        return arg
    while True:
        ports = serial_ports()
        if len(ports) == 1:
            return ports[0]
        if ports:
            print("Serial ports:", ", ".join(f"{i}. {p}" for i, p in enumerate(ports, 1)))
            v = ask("Port of the ESP32-CAM", "1", yes)
            return ports[int(v) - 1] if v.isdigit() else v
        warn("no USB serial port found. Connect the ESP32-CAM (on the ESP32-CAM-MB board) with a data cable.")
        if yes:
            die("no serial port")
        input("Press Enter to look again… ")


def flash(port: str) -> None:
    say(f"building and flashing the firmware on {port} (the first build downloads the toolchain)")
    try:
        run([*pio_cmd(), "run", "-e", "esp32cam", "-t", "upload", "--upload-port", port], cwd=FIRMWARE)
    except subprocess.CalledProcessError:
        die("flashing failed. If esptool cannot connect: hold IO0, press RST, release IO0 and run again. "
            "On Linux your user needs access to serial ports (group dialout or uucp).")


# --- 5. first boot ---------------------------------------------------------------------------------

def read_serial_ip(port: str, timeout: float = 60) -> str | None:
    """Read the boot log at 115200 baud until the firmware prints its IP address."""
    import termios

    fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        attrs = termios.tcgetattr(fd)
        attrs[0] = 0                                     # iflag
        attrs[1] = 0                                     # oflag
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0                                     # lflag: raw
        attrs[4] = attrs[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        buf, end = b"", time.time() + timeout
        while time.time() < end:
            try:
                chunk = os.read(fd, 1024)
            except BlockingIOError:
                chunk = b""
            if not chunk:
                time.sleep(0.1)
                continue
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for raw in lines:
                line = raw.decode("utf-8", "replace").strip()
                if line.startswith(("[wifi]", "[cam]", "[birdcam]")):
                    print("   ", line)
                m = re.match(r"\[wifi\] (\d+\.\d+\.\d+\.\d+), RSSI", line)
                if m:
                    return m.group(1)
                if "disconnected, reason 15" in line or "reason 202" in line:
                    warn("Wi-Fi authentication failed: check the password")
                if "camera failed to start" in line:
                    warn("the camera module did not start: check the ribbon cable and the power supply")
        return None
    finally:
        os.close(fd)


def check_camera(ip: str) -> None:
    for _ in range(10):
        try:
            st = http_json(f"http://{ip}/status")
            say(f"camera online: http://{ip}/ (sensor {st.get('sensor')}, Wi-Fi {st.get('rssi')} dBm)")
            return
        except OSError:
            time.sleep(2)
    warn(f"the camera got {ip} but does not answer over HTTP from this machine")


# --- main ------------------------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Set up the birdcam server and flash the ESP32-CAM.")
    ap.add_argument("--server-url", help="use an existing server instead of starting one here, e.g. http://192.168.1.10:8077")
    ap.add_argument("--token", help="camera token (with --server-url; create it on the server: python -m app.cli token <name>)")
    ap.add_argument("--name", default="feeder", help="camera name in the gallery (default: feeder)")
    ap.add_argument("--hostname", default="birdcam", help="camera mDNS name (default: birdcam)")
    ap.add_argument("--ssid", help="Wi-Fi network (the password is read from BIRDCAM_WIFI_PASS or asked for)")
    ap.add_argument("--port", help="serial port of the ESP32-CAM (default: autodetect)")
    ap.add_argument("--no-flash", action="store_true", help="only start the server and write secrets.h")
    ap.add_argument("-y", "--yes", action="store_true", help="accept the defaults without asking")
    ap.add_argument("--force", action="store_true", help="replace an existing firmware/include/secrets.h (a .bak copy is kept)")
    args = ap.parse_args()

    print("birdcam setup\n")
    if args.server_url:
        base = args.server_url.rstrip("/")
        try:
            http_json(f"{base}/api/system")
        except OSError as e:
            die(f"{base} does not respond ({e})")
        token = args.token or getpass.getpass("Camera token from that server (not shown): ").strip()
    else:
        start_server(args.yes)
        base = f"http://{ask('Address the camera should use to reach this server', lan_ip(), args.yes)}:{PORT}"
        token = device_token(args.name)
        say(f"camera token for '{args.name}' created")

    ssid, password = ask_wifi(args)
    write_secrets(ssid, password, f"{base}/api/ingest", token, args.hostname, args.yes, args.force)

    if args.no_flash:
        say(f"done. Flash later with: cd firmware && pio run -t upload. Gallery: {base}")
        return
    port = choose_port(args.port, args.yes)
    flash(port)
    say("waiting for the camera to join Wi-Fi")
    ip = read_serial_ip(port)
    if ip:
        check_camera(ip)
    else:
        warn("the camera did not report an IP within 60 s. Check the serial log: cd firmware && pio device monitor")
    print()
    say(f"gallery: {base}  (the camera tab appears after the first photo)")
    say("next: mount the camera at the feeder and tune detection, see docs/tuning.md")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
        sys.exit(130)
