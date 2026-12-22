# ESPHome ComfoAir Ventilation Controller

ESPHome configuration for Zehnder ComfoAir 180 / 200 series ventilation units powered by an ESP32-S3 board.

## Features

- **Zehnder ComfoAir Integration**: Full monitoring and control over fan speeds, bypass valves, temperatures (outside, supply, return, exhaust), and operating hours.
- **Pass-through Proxy**: Supports dual UART to allow an original external remote controller to operate concurrently with ESPHome.
- **Wi-Fi & Home Assistant**: Built-in Home Assistant Native API discovery, Improv Serial, and Web Server UI on port 80.
- **Visual Status LED**: Single WS2812 RGB LED providing clear visual feedback for system state, network status, filter warnings, and fan adjustments.
- **Configurable High-Speed Fan Boost**: Temporarily boosts ventilation fan to High speed (level 3) for a configurable duration (10–60 minutes, default 30m). Automatically reverts to pre-boost fan speed after timeout or ESP32 reboot.
- **Multifunction Boot Button**: Trigger high-speed fan boost or execute hardware factory reset.
- **Optional PTX YK1 BLE Button**: Support for PTX_YK1 wireless Bluetooth button for triggering fan boost remotely.

---

## 1. How to Compile and Flash

### Prerequisites
- ESPHome installed locally (or run via Docker: `docker run --rm --net=host -v "${PWD}":/config ghcr.io/esphome/esphome <command>`).
- An ESP32-S3 board (default target: `esp32-s3-n16r8`).

### Commands

1. **Validate Configuration**:
   ```bash
   esphome config comfoair.yaml
   ```

2. **First-Time Compile & Install (Web Flashing)**:
   - Compile the firmware binary:
     ```bash
     esphome compile comfoair.yaml
     ```
   - The compiled factory firmware file is located at:
     `.esphome/build/comfoair/.pioenvs/comfoair/firmware.factory.bin`
   - Press and hold the **BOOT** button on the ESP32-S3 board, connect the board to your computer via USB, and then release the **BOOT** button.
   - Open [web.esphome.io](https://web.esphome.io/) in your web browser and flash `firmware.factory.bin` to the ESP32-S3 board.

3. **Follow-up Development / OTA Flow**:
   - Find the IP address of the device on your local network.
   - Flash updates directly over Wi-Fi:
     ```bash
     esphome run comfoair.yaml --device=<ip_address>
     ```

---

## 2. First-Run Experience

When you power on the board for the first time (or after a factory reset):

1. **Access Point (AP) & Setup Mode**:
   - The board will automatically launch a Wi-Fi Access Point named `comfoair` (or prompt via Improv Serial / Bluetooth).
   - The status LED will **fast-pulse YELLOW** to indicate setup mode is active.

2. **Wi-Fi Configuration**:
   - Connect your phone or computer to the `comfoair` Wi-Fi access point.
   - A Captive Portal page will open automatically (if not, navigate to `http://192.168.4.1` in your browser).
   - Select your local Wi-Fi network, enter your password, and click **Save**.

3. **Connection Status Confirmation**:
   - Once successfully connected to your Wi-Fi network, the status LED will turn **solid GREEN for 10 seconds**.
   - After 10 seconds, the LED automatically turns **OFF** for normal silent operation.

4. **Home Assistant & Web Server Setup**:
   - **Home Assistant**: The device will automatically be discovered via the ESPHome integration. Click **Configure** in Home Assistant to add it.
   - **Custom UI Card**: You can install the dedicated ComfoAir Lovelace card in Home Assistant from [lovelace-comfoair](https://github.com/zb87/lovelace-comfoair).
   - **Web Interface**: Access the local web dashboard at `http://comfoair.local` or via the device's IP address.

---

## 3. LED Signals & Button Controls

### RGB Status LED Signals (WS2812 on GPIO2)

The RGB status LED provides real-time visual feedback:

| Signal / Effect | Color | Meaning / State |
| :--- | :--- | :--- |
| **Fast Pulse** (250ms) | 🔴 Red | **Wi-Fi Disconnected** (AP inactive, searching for network) |
| **Fast Pulse** (250ms) | 🟡 Yellow | **Access Point Active** (Captive Portal / Setup Mode ready) |
| **Solid On** (10s) | 🟢 Green | **Wi-Fi Connected** (Displays for 10s upon successful connection) |
| **Off** | ⚪ None | **Normal Status** (Wi-Fi connected & filter status healthy) |
| **Solid On** | 🟣 Purple | **Filter Replacement Required** (Filter status marked as Full) |
| **Fast Pulse** | 🔵 Blue | **Fan Level Change / Boost** (Pulses 1x for Low, 2x for Medium, 3x for High) |
| **Solid On** (2s window) | 🔴 Red | **Factory Reset Armed** (After holding Boot button 10s; release within 2s to reset) |

---

### Boot Button Functions (GPIO0)

The physical Boot button on GPIO0 provides manual control:

- **Short Press** (50ms – 1.5s):
  - Starts or extends the **High-Speed Fan Boost** for the configured duration (default 30m, range 10–60m).
  - Triggers 3 **BLUE fast pulses** on the status LED.
  - Reverts to the original pre-boost fan speed automatically when the timer finishes (or immediately upon ESP32 reboot if power was lost during boost).
- **Hold 10s, release within 2s** (10s – 12s):
  - Initiates a **Factory Reset**.
  - After holding for **10 seconds**, the LED turns solid **RED** to arm the reset; release within the **2-second** confirmation window to erase stored Wi-Fi credentials and reset device configuration. Releasing early (< 10s) or holding past 12s cancels and restores normal LED status.

---

## 4. Fan High Speed Boost & Optional Packages

### Fan Boost Package (`config/fan-boost.yaml`)
Included by default in `comfoair.yaml`. Exposes the following entities in Home Assistant:
- **`number.boost_duration`**: Configurable duration slider/box (10–60 minutes, saved to flash across reboots).
- **`button.start_fan_boost`**: Manual boost trigger button entity.
- **`binary_sensor.fan_boost_status`**: Status indicator (`ON` / `OFF`) showing whether fan boost is running.

### Optional: PTX YK1 BLE Remote Button (`config/ptx-yk1-button.yaml`)
*Note: This package is **optional and not included by default**.*

If you have a PTX_YK1 BLE wireless button:
1. Open `comfoair.yaml` and uncomment the package line:
   ```yaml
   packages:
     ...
     ptx_yk1_button: !include config/ptx-yk1-button.yaml
   ```
2. Open `secrets.yaml` and set your button's Bluetooth MAC address:
   ```yaml
   ptx_yk1_mac: "A4:C1:38:F6:E2:A4"
   ```

### Optional: Tailscale VPN (`config/tailscale.yaml`)
*Note: This package is **optional and not included by default**.* Powered by [esphome-tailscale](https://github.com/Csontikka/esphome-tailscale).

Allows your ComfoAir ESP32-S3 to join your Tailscale tailnet directly as a native node with its own `100.x.y.z` IP address (requires ESP32-S3 with PSRAM, such as the default `n16r8` board):

1. Generate a reusable Tailscale auth key (`tskey-auth-...`) from the [Tailscale Admin Console](https://login.tailscale.com/admin/settings/keys).
2. Open `secrets.yaml` and add your auth key:
   ```yaml
   tailscale_auth_key: "tskey-auth-xxxxxxxxxxxxxxxxxxxxxxxxxxx"
   ```
3. Open `comfoair.yaml` and uncomment the Tailscale package:
   ```yaml
   packages:
     ...
     tailscale: !include config/tailscale.yaml
   ```
4. Flash the firmware to your device. Once registered on your tailnet, open the Tailscale Admin Console -> **Machines** -> click `⋯` next to your device and select **Disable key expiry** so the node key remains valid permanently.


---

## Credits

The code is based on the following GitHub projects:
- https://github.com/wichers/esphome-comfoair
- https://github.com/julianpas/esphome-comfoair
