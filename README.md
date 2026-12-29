# JBL Horizon 3 for Home Assistant

>DISCLAIMER: Yes, this Project has been built with the help of AI. I let GPT-6.2 Sol analyze the BLE Protocol and adapt it to replicate the functionality the JBL One App provides. The Goal was to be able to turn off my weekday alarm when I am on the go so noboday at home gets an unexpected wake-up call.

An unofficial custom integration for controlling a JBL Horizon 3 clock over your local network. Home Assistant talks to an [ESP32 bridge](https://github.com/M4lF3s/Horizon-3-Bridge) via MQTT; the ESP32 talks to the clock over Bluetooth LE.

## Prerequisites

- A JBL Horizon 3 and a BLE-capable ESP32 running the [Horizon 3 Bridge firmware](https://github.com/M4lF3s/Horizon-3-Bridge). Follow its setup instructions and wait for `MQTT online` in the ESP32 serial monitor.
- Home Assistant’s built-in **MQTT** integration connected to the same broker as the ESP32. Use an authenticated broker on a trusted LAN; do not expose the broker to the internet.

## Install with HACS

1. In Home Assistant, open [HACS](https://www.hacs.xyz/docs/use/). From the three-dot menu, select **Custom repositories**.
2. Enter `https://github.com/M4lF3s/Horizon-3-Home-Assistant`, choose **Integration** as the category, and select **Add**.
3. Find **JBL Horizon 3** in HACS, download it, and restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration → JBL Horizon 3**. Enter the bridge’s `BRIDGE_ID` (`bedside` by default).

If you already installed the component manually, keep your existing Home Assistant integration entry. After HACS downloads the files to the same location and you restart, there’s no need to add the entry again.

<details>
<summary>Manual installation without HACS</summary>

Copy [`custom_components/jbl_horizon3`](custom_components/jbl_horizon3) into Home Assistant’s `/config/custom_components/` so the manifest is at `/config/custom_components/jbl_horizon3/manifest.json`. Restart Home Assistant, then follow step 4 above.

</details>

## Controls

- Edit existing alarms: time, recurrence, sunrise, sound and volume; toggle snooze.
- Control the ambient light, display, bedtime dimming and sleep mode.
- Start, stop and switch radio presets.
- Sync the clock from NTP in the integration’s **Configure** screen with v3 bridge firmware. The ESP32 must be able to reach the NTP server on UDP port 123.

Create or delete alarms and edit radio presets in JBL One. If the bridge can’t reach the clock, disconnect JBL One from the clock and wait for the next poll (about a minute).
