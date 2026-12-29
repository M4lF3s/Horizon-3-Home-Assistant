# JBL Horizon 3 for Home Assistant

>DISCLAIMER: Yes, this Project has been built with the help of AI. I let GPT-6.2 Sol analyze the BLE Protocol and adapt it to replicate the functionality the JBL One App provides. The Goal was to be able to turn off my weekday alarm when I am on the go so noboday at home gets an unexpected wake-up call.

An unofficial custom integration for controlling a JBL Horizon 3 clock over your local network. Home Assistant talks to an [ESP32 bridge](https://github.com/M4lF3s/Horizon-3-Bridge) via MQTT; the ESP32 talks to the clock over Bluetooth LE.

## Prerequisites

- A JBL Horizon 3 and a BLE-capable ESP32 running the [Horizon 3 Bridge firmware](https://github.com/M4lF3s/Horizon-3-Bridge). Follow its setup instructions and wait for `MQTT online` in the ESP32 serial monitor.
- Home Assistant’s built-in **MQTT** integration connected to the same broker as the ESP32. Use an authenticated broker on a trusted LAN; do not expose the broker to the internet.

## Install with Marketplace (Home Assistant 2026.11 or newer)

1. Go to **Settings → Marketplace → Add from link**. Connect GitHub if prompted.
2. Paste `https://github.com/M4lF3s/Horizon-3-Home-Assistant` and select **Add**. If prompted for a type, select **Integration**.
3. Open **JBL Horizon 3** in Marketplace and select **Install**. Restart Home Assistant if prompted.

Use [Marketplace](https://next.home-assistant.io/integrations/marketplace/#custom-repositories), not **Settings → Apps → Install app → Repositories**. This is a custom integration, not a Home Assistant app (formerly called an add-on). The GitHub URL above uses the repository’s current spelling, `Assistnat`.

<details>
<summary>Home Assistant 2026.10 or earlier (HACS)</summary>

In [HACS](https://www.hacs.xyz/docs/use/), open **⋮ → Custom repositories**, paste the same GitHub URL, select **Integration**, and add it. Download **JBL Horizon 3** and restart Home Assistant.

</details>

<details>
<summary>Manual installation</summary>

Copy [`custom_components/jbl_horizon3`](custom_components/jbl_horizon3) into Home Assistant’s `/config/custom_components/` so the manifest is at `/config/custom_components/jbl_horizon3/manifest.json`. Restart Home Assistant.

</details>

## Set up the integration

Go to **Settings → Devices & services → Add integration → JBL Horizon 3** and enter the bridge’s `BRIDGE_ID` (`bedside` by default). If you’ve already configured the integration, keep your existing entry; there’s no need to add it again.

## Controls

- Edit existing alarms: time, recurrence, sunrise, sound and volume; toggle snooze.
- Control the ambient light, display, bedtime dimming and sleep mode.
- Start, stop and switch radio presets.
- Sync the clock from NTP in the integration’s **Configure** screen with v3 bridge firmware. The ESP32 must be able to reach the NTP server on UDP port 123.

Create or delete alarms and edit radio presets in JBL One. If the bridge can’t reach the clock, disconnect JBL One from the clock and wait for the next poll (about a minute).
