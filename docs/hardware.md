# Hardware

## Board

ESP32-CAM AI-Thinker (OV2640, 4 MB PSRAM) on an ESP32-CAM-MB carrier (USB, IO0 button).

- The MB usually has a CH340 converter (USB `1a86:7523`), which shows up as `/dev/ttyUSB0` on Linux.
  If there is no port (`pio device list` is empty and `lsusb` shows no CH340):
  - check the cable: many USB cables only charge;
  - press the board firmly into the MB socket;
  - plug it directly into the computer, without a hub;
  - watch the kernel log with `journalctl -k -f` while plugging in; it should print
    `ch341-uart converter now attached`.
- Flashing: the MB handles it itself (auto-reset). If `esptool` cannot connect, hold IO0,
  press RST and release IO0.
- On Linux your user must be allowed to use serial ports (group `uucp` on Arch/Manjaro, `dialout` on
  Debian/Ubuntu).

## Power

- 5 V / at least 1 A, preferably 2 A, with a short and thick cable. With weak power, the camera and
  Wi-Fi trigger a brownout reset (`Brownout detector was triggered` in the serial monitor).
- Image-based motion detection runs all the time (about 1–1.5 W), so use mains power, not a battery.

## Mounting at the feeder

- Distance from the lens to where birds perch: 25–50 cm. The OV2640 lens is focused at infinity.
  For close focus, gently rotate the lens (carefully break the glue first). Adjust it while watching
  the `:81/stream` preview.
- The background behind the feeder should be calm: no branches moving in the wind and no cloudy sky.
  Otherwise narrow the analysis region (ROI) in the camera tab of the gallery.
- Do not point the camera into the sun. The housing must keep the rain out, but the window in front
  of the lens must not fog up.
- With weak Wi-Fi: the ESP32-CAM has an IPEX connector for an external antenna, but you need to move
  the 0 Ω resistor next to the antenna.
- The flash LED (GPIO4) is off: the camera does not take photos at night (night mode by brightness).
