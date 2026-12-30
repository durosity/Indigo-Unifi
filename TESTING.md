# Testing the UniFi plugin pre-releases

Thank you for trying a pre-release. This page says what is new, how to check each piece in a few minutes, and what to
send back. Not everything applies to every setup: skip anything you don't have (no 5G backup, no Protect sensors ...).

**First:** install the pre-release (download `UniFi.indigoPlugin.zip` from the release page, unzip, double-click), then check
the Event Log says `Starting UniFi Plugin v3.12.43` (or whichever version you installed).
Your devices, triggers and settings are kept. **Every feature below is read-only unless it says otherwise.**

## Things to try

### Everyone with a UniFi Network controller
- **Networks and VLANs** - *Actions > UniFi > Discover Networks / VLANs (wired and VPN)*. You should get one device per
  network (the default LAN, VLANs, guest and VPN networks; not the internet connections). Open a few: compare the VLAN id,
  subnet, DHCP and "connected clients" with the UniFi *Settings > Networks* page. **Tell me:** any value that is wrong or blank,
  and the device's *Dump Device Payload to Log* output if so.
- **WAN connections** - *Actions > UniFi > Discover WAN Connections*. One device per internet connection. The main one
  should read **active**; a backup that is working reads **standby**; an unplugged port reads **offline**. Compare with
  the UniFi dashboard. *Optional, and it interrupts your internet for a minute:* unplug the main connection and watch the
  backup become **active** (and the *WAN: Became Active (Failover)* trigger fire), then plug it back in.
- **Gateway speed test** - run a speed test in the UniFi app, wait a minute, then look at your gateway device's
  `speedTest...` states. **Tell me** the numbers shown in the UniFi app and the numbers in Indigo (this confirms the units).
- **New client alert** - make a trigger *Client: New Client Seen*, put a phone you have never used on a guest Wi-Fi, and
  check the controller device's *New Client* states fill in (name, network, whether it is a guest). Optionally set
  *Put auto-created clients in* on the controller to a "Quarantine" folder.
- **Firewall policy hits** - make a trigger *Firewall Policy: Was Hit* on a policy that is logging hits, and see it fire.
- **Buttons that create devices** - the *Create ...* buttons (ports, cameras ...) should return at once with
  "running in the background"; the result appears in the Event Log. You should never see Indigo's
  "timeout waiting for plugin response".
- **Dump safety** - press *Dump Device Payload to Log* on your **gateway** device and read the output. It must not show
  your public IP address, your city, your latitude/longitude, or any key. **Tell me at once if it does.**

### If you have UniFi Protect
- **Detections** - the Protect detection logic changed (a detection type named in a later update now registers; two
  overlapping events no longer switch a state off early). Walk past a camera and check *Person Detected*, *Motion Detected*
  and the audio states behave.
- **Opt-in: Automatically start streams** (controller dialog, off by default) - starts high, medium and low RTSP streams for
  a camera that has none. Only tick it if you want that; it changes the camera's settings in Protect.
- **Opt-in: Smart detections count as motion** (controller dialog, off by default) - for a camera that reports a person but
  not plain motion. With it on, one visitor should still give **one** *Motion Detected* trigger.
- **Sensors** (door, motion, leak, smoke/CO) - motion, leak and alarm readings were corrected. **Please tick
  *Capture Protect sensor data*** on the controller dialog, open a door, walk past the sensor, and (if you can do so safely)
  run a leak or alarm test, then send me the Event Log lines containing `[Sensor capture]`. They show exactly how your
  sensor reports, including how a leak or alarm *clears*, which is the one thing not yet known.

### If you have a UNAS
- *Reboot UNAS* and *Shutdown UNAS* now report a failure (no connection, wrong key, an HTTP error) instead of saying
  "command sent". Try one with the UNAS **reachable**, and read the message.

## What to send back
- Your plugin version, your Indigo version, and what controller/Network version you run.
- For anything wrong: what you did, what you expected, what happened, and the relevant Event Log lines.
- Open an issue at <https://github.com/durosity/Indigo-Unifi/issues> or reply where you were sent this.

## Sharing logs and dumps safely
The dump buttons hide keys, passwords, public IP addresses and location. Still read what you paste: **MAC addresses, device
names, serial numbers and private (LAN) addresses are kept** because diagnosis needs them. If you ever see a key, a public
address or a place name in a dump from 3.12.40 or later, tell me before sharing it further.
