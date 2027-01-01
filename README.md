# UniFi Plugin for Indigo Domotics

A comprehensive Indigo plugin for the UniFi ecosystem: **Network**, **Protect**,
**Access**, and **Drive (UNAS)**, with real-time updates via WebSocket and
HomeKit-friendly device types throughout.

Released under the MIT License by Durosity.

---

## What's new in 3.14

Version 3.14 rolls up the 3.12 pre-releases (3.12.34 to 3.12.55) into one numbered release, because that series grew far beyond a run of fixes.
(Full details, with the reason for each change, are in [CHANGELOG.md](CHANGELOG.md); what to try and what to send back is in [TESTING.md](TESTING.md).)

- **Your network as devices.** Networks and VLANs, Wi-Fi networks (with how many devices are on each), VPNs, and each internet connection (a main line, a
  second port, a 5G backup, shown as active, standby or offline) - all with their firewall zone. Discover buttons make them; they update the moment
  UniFi changes them.
- **Switch networks and VPNs on and off from Indigo.** A VPN or an ordinary network becomes a normal Indigo switch (the gateway takes up to about 30 seconds
  to apply a change). It never switches off the network Indigo or the controller is on, only does the right kind of network, is blocked by read-only mode,
  and reads the result back from the controller.
- **VPN.** A VPN connection (NordVPN, say) shows whether it is connected, since when, and its rates; a VPN server shows who is connected, with *User
  Connected* and *User Disconnected* triggers; so does UniFi's own **Teleport** VPN, through a **UniFi Teleport VPN** device.
- **Speed tests.** Results from the gateway's own messages (the moment a test finishes), a *Speed Test Completed* trigger and a *Run Speed Test* action.
- **New-client alerts, firewall policy / route / port-forward devices, port devices on gateways and switches, and a Protect overhaul**: detections tracked per
  event (audio, overlapping), the right sensor fields, optional smart-detections-as-motion and automatic RTSP streams, a steadier stream check.
- **Secrets are hidden** in every diagnostic dump and log (keys, passwords, public addresses, your location), and a **Capture controller messages**
  diagnostic shows what a controller really sends, so features are built on facts.
- **Triggers fire after the states they relate to are written**, so an action always reads the new values.

### Background: how it is built (from 3.2.0)

The plugin migrated to Ubiquiti's **official Integration APIs** wherever possible, and is built around real-time WebSocket events instead of
aggressive polling.

### Highlights

- **Protect** moved to the official Integration API with Bearer-token auth and
  JSON WebSockets. Motion, smart detect, and doorbell events arrive instantly
  (~100ms) over the device-update and event subscription streams.
- **Access** integration rewritten against the official Developer API on its
  dedicated port (default 12445). Door state, lock/unlock, and access events
  now actually work.
- **Network** uses the Integration API by default, with a documented
  username/password fallback for endpoints not yet exposed by the official
  Integration API (PoE port mode, client block/unblock, rich device stats).
  Each method in the Network API class is labelled `[INTEGRATION]` or
  `[LEGACY]` so it's easy to see when a method can be promoted to the
  official path as Ubiquiti expands the API surface.
- **Drive (UNAS)** continues to use legacy auth — there is no official Drive
  API yet. As soon as one ships, this plugin will adopt it.
- **Polling architecture rewritten.** Real-time events come via WebSocket, so
  polling is only used for slow-changing stats (CPU, memory, temperature,
  fan RPM). Stats and sanity-check intervals are user-configurable in the
  Controller config UI, with recommended/min/max values shown in the
  dropdowns.
- **WebSocket reliability** — exponential reconnect backoff (5s → 5min) and
  permanent-failure detection so we stop hammering services that aren't
  available.
- All `<n>` tags converted to `<Name>` per project conventions.

### Future roadmap

See [ROADMAP.md](ROADMAP.md): what is built, what is waiting on data or hardware, and the ideas not yet started. In short: as Ubiquiti exposes more of the
Network Integration API, more methods will move from `[LEGACY]` to `[INTEGRATION]`, and an official Drive API, when one is published, will replace the
current UNAS access.

---

## Authentication

The plugin uses three optional API keys plus an optional username/password
pair, depending on which features you enable:

| Feature             | Auth                                                       |
|---------------------|------------------------------------------------------------|
| Network (read/full) | **Network Integration API key** + **local admin username/password** |
| Protect             | **Protect Integration API key** (Bearer)                   |
| Access              | **Access Developer API key** (Bearer, port 12445)          |
| Drive (UNAS)        | **Local admin username/password** (no official API yet)    |

### Generating API keys

- **Network and Protect**: in the UniFi OS web UI, go to
  **Settings → Control Plane → Integrations** and create a key for each.
- **Access**: open the UniFi Access app → settings → Developer API. Note the
  port (12445 by default).

### Local admin account

The legacy username/password path **must** be a local-only admin:

1. Settings → Admins → Create New Admin
2. Set username and password
3. **Tick "Restrict to local access only"**
4. Do **not** use a UI.com cloud account
5. Do **not** enable MFA on this account

This is the most common cause of the HTTP 403 errors seen in earlier versions
of this plugin.

---

## Installation

1. Download `UniFi.indigoPlugin` from the latest release
2. Double-click to install in Indigo
3. Enable the plugin

## Configuration

### Step 1: Create the Controller device

1. **New Device → UniFi → UniFi Controller**
2. Fill in:
   - **Controller IP Address** (e.g. `10.0.1.1` for a UDM Pro)
   - **HTTPS Port** (443 for UDM Pro, 8443 for self-hosted)
   - **Site ID** (usually `default`)
3. Tick the features you want to enable (Network, Protect, Access, Drive)
4. Paste in the API keys for the enabled features
5. For Network or Drive, enter the local admin username/password
6. Configure update intervals (defaults are sensible — 5 min stats, 15 min
   sanity)
7. Click **Test All Configured APIs** to verify each path works
8. Save

### Step 2: Discover devices

In the same Controller config dialog, scroll to the **Create Devices** section
and click the buttons for whichever you want to import:

- **Cameras** — Protect cameras (one device per camera)
- **Sensors** — Protect sensors (door/window, motion, environmental)
- **Network Devices** — switches, APs, gateways
- **Access Doors** — UniFi Access doors
- **UNAS Device** — single device exposing storage stats
- **UNAS Fan** — dimmer-style device for fan mode (low/balanced/high)

### Step 3: Create port devices (optional)

To create devices for individual switch (or gateway) ports, either:

- open a switch's or gateway's **UniFi Device** in Indigo and click **Create All Port Devices**
  (one device per port), or
- make a single one by hand: **New Device → UniFi → UniFi Port**, pick the switch, then the port
  (the port list fills in once a switch is chosen).

Port devices respect a **Control Mode** prop:
- `poe` (default): on/off toggles PoE auto/off
- `link`: on/off enables/disables the port
- `powercycle`: on triggers power-cycle, off does nothing

---

## Real-time vs polled updates

| Update                                      | Method     |
|---------------------------------------------|------------|
| Camera: motion start/end                    | WebSocket  |
| Camera: person/vehicle/package detect       | WebSocket  |
| Camera: doorbell ring                       | WebSocket  |
| Camera: connection status                   | WebSocket  |
| Sensor: motion / contact / alarm            | WebSocket  |
| Network device: connect/disconnect          | WebSocket  |
| Switch port: link state, PoE state          | WebSocket  |
| Client: connect / disconnect / roam         | WebSocket  |
| Door: lock / unlock                         | WebSocket  |
| Camera/device: CPU, memory, temperature     | Polled (stats interval)     |
| UNAS: storage, RAID, disk health            | Polled (stats interval)     |
| Firewall policy / traffic route / port forward: enabled state, hit counts | Polled (about every minute) |
| Anything missed by WebSocket                | Polled (sanity interval)    |

Stats and sanity intervals are configurable per-controller from the dropdowns
in the Controller config. The `★` markers indicate recommended values.

---

## Architecture notes

### Why both Integration API and legacy?

The Network Integration API is currently narrower than the legacy
cookie-auth API. It doesn't yet expose `port_table`, `radio_table`, PoE port
overrides, client block/unblock, or per-AP client counts. Until it does,
Network device state monitoring needs the legacy path. We use the Integration
API for actions where it works, and legacy as a documented bridge.

In the source code, every Network API method is labelled `[INTEGRATION]` or
`[LEGACY]`, so promoting a method from one to the other is a one-place
change.

### Why no Drive API?

Ubiquiti has not yet published an official UniFi Drive (UNAS) API. The
plugin uses unofficial reverse-engineered endpoints over the same legacy
session as Network. When an official API ships, this will be rebuilt.

### Why is the Access port different?

UniFi Access exposes its developer API on a dedicated port (default 12445)
rather than going through the main UniFi OS proxy. The plugin connects
directly to that port with Bearer auth.

---

## Triggers (Events)

- **Camera**: motion, person, vehicle, package, doorbell ring, connect,
  disconnect, became dark, became light
- **Sensor**: motion, contact opened, contact closed, alarm triggered
- **Network device**: came online, went offline, configuration error
- **Gateway**: WAN transition (failover); **speed test completed**
- **WAN connection**: went offline, came online, became active (failover)
- **VPN**: user connected, user disconnected (for a VPN server)
- **Port**: link up, link down, PoE enabled, PoE disabled
- **Client**: connected, disconnected, blocked, unblocked; **New Client Seen** (a client with no Indigo device
  connects; see below)
- **Door**: locked, unlocked
- **Firewall policy**: was hit (for one policy or any, with a minimum number of new hits; checked
  about once a minute)

---

## Actions

- **Camera**: set recording mode, set IR mode, status light, overlays,
  status message, detections, reboot, take snapshot
- **Network device**: restart, enable/disable/toggle, set/toggle LED,
  locate (flash LEDs). A **gateway** (UDM, USG, UXG, Cloud Gateway) can never be
  disabled from Indigo - Off, Toggle and Disable are refused with a warning - but can
  always be turned On to enable it
- **Port**: enable, disable, power-cycle, set PoE mode
- **Client**: block, unblock, reconnect
- **Access**: unlock door
- **Gateway**: run a speed test

Discovery actions:

- Discover networks / VLANs (wired and VPN), Wi-Fi networks (SSIDs), and WAN connections

- Discover all clients (with last-seen filter: 24h, 7d, 30d, 90d, any)
- Create unknown clients (guests etc.)
- Remove missing clients (cleanup)

### RTSP streams

Protect only serves an RTSPS stream for a camera once it has been switched on. The **Enable
RTSP Streaming** and **Disable RTSP Streaming** actions do that (high / medium / low, and the
package camera where there is one). The camera's `rtspUrlHigh` / `rtspUrlMedium` / `rtspUrlLow` /
`rtspUrlPackage` states then mirror whichever streams exist. The plugin reads them from Protect
by itself - when it starts and every 15 minutes - so streams that are already enabled show up
without running the action again, and the states recover if they are ever reset. That read never
creates or deletes a stream.

### Access doors

A UniFi Access Door device has `isLocked`, `doorState` and the other basics, plus states that
come from the Access WebSocket and so fill in on the first event after the plugin starts:
`lastAccessUser`, `lastAccessTime`, `lastAccessMethod` (Remote / NFC / PIN / Face / Mobile ...),
`lastDeniedUser`, `lastDeniedTime`, `hubOnline`, `emergency` (none / lockdown / evacuation),
`positionSensorConnected`, `deviceType` and `firmwareVersion`.

A Door Hub wired to a **gate or garage-door opener** can be set to *Gate / garage door* with the
device's **Used for** setting: Turn On opens and Turn Off closes by pulsing the relay, and
`doorState` becomes open / closed / opening / closing / stopped, worked out from the door position
sensor and a travel time you set. The default, *Door lock*, is the ordinary behaviour.

### Read-only mode

Tick **Read-only mode** in the plugin config (off by default) if you only want the plugin as a
data source: it then never changes your UniFi Network application (firewall policies, traffic
routes, port forwards, WLANs, PoE/port and device control, client purge). Protect, Access and
Drive keep working as normal - door unlocks, camera controls, RTSP streams and UNAS fan control.

---

### Smart detections count as motion

Some cameras report a person or vehicle without a plain motion event, so Motion Detected never fires. The controller
dialog's **Smart detections count as motion** (off by default) makes a smart detection switch motion on too. The motion
trigger still fires only once per occurrence, when motion turns on from off.

### Protect sensors

Protect sensors report open/closed, motion, battery, temperature, humidity and light, a leak sensor reads Wet or Dry,
and a smoke/CO alarm or tamper switches its state on. If you own Protect sensors and want to help check them, tick
**Capture Protect sensor data** on the controller dialog (off by default), make the sensor do something, and send the
Event Log lines containing "[Sensor capture]".

### Automatically start streams

On the controller dialog, **Automatically start streams** (off by default) starts high, medium and low RTSP streams
for any camera that has an Indigo device but no stream in Protect, once, so its URL states fill in. A camera that
already has any stream is left alone, and a stream you switch off later is never switched back on. It changes the
camera's settings in Protect, so it is opt-in. It is checked about every 15 minutes.

### Wi-Fi devices

Each Wi-Fi (WLAN) device shows how many devices are connected to that Wi-Fi name, changes the moment the Wi-Fi network is switched off or
on in the UniFi app, and, like the other network devices, refreshes about once a minute as a safety net.

A **UniFi VPN Network** device for a VPN connection (a VPN client such as NordVPN) also shows whether it is connected, since when, its
tunnel address and its live rates. For a VPN *server* (WireGuard, L2TP, OpenVPN) it shows who is connected (`connectedUsers`, `connectedUserNames`, the last
user to connect or leave) and the triggers **VPN: User Connected** and **VPN: User Disconnected** fire. UniFi announces a user leaving within about half a minute (and,
if it ever doesn't, a user it stops reporting for about 80 seconds is treated as gone).

A **UniFi Teleport VPN** device shows who is connected to your Teleport VPN (UniFi's own VPN, joined with the WiFiman app): `connectedUsers`, `connectedUserNames`, the last user
to connect or leave, and the length and data of the last session. *Discover Networks / VLANs* makes it when Teleport is switched on, or add one by hand (Devices > New). The
controller's live message feed does not report Teleport, so the plugin reads the controller's system log about every 20 seconds, and the same **VPN: User Connected** and
**VPN: User Disconnected** triggers fire. UniFi notices a Teleport client has gone about 30 seconds after it left, so *User Disconnected* is that much later than the real disconnect.

### Capture controller messages (diagnostic)

If you are asked to help check something the plugin doesn't handle yet (a VPN connecting, a speed test, a Wi-Fi change), tick
**Capture controller messages** on the controller dialog, do the thing, and send the Event Log lines containing
"[Message capture]". Addresses, keys and your location are hidden. Switch it off afterwards.

### Firewall zones

If your gateway uses zone-based firewall (a UDM Pro, UCG and similar), the network, VPN, network-switch and WAN devices show their **zone** (`zoneName`: Internal,
External, VPN ...), and a firewall policy device shows its **source** and **destination zone**. The Event Log lists the zones the first time it reads them; if it
says they are not available the zone states stay blank and nothing else changes.

### Switching a network on or off

**VPN networks.** **Discover Networks / VLANs** makes a **UniFi VPN Network** device for each VPN network (a VPN server such as
WireGuard-Server, or a VPN connection such as NordVPN). It is a normal Indigo switch: Turn On / Turn Off / Toggle enable or disable
the network in UniFi.

**Ordinary networks.** To pause a LAN, VLAN or guest network, add a **UniFi Network Switch** (New Device). *Discover Networks / VLANs* skips any network that already has one, so it never makes a read-only copy beside it. Everything on that network loses its connection while it is off. It will never switch off the network the UniFi controller
or the Indigo server is on (that would cut Indigo off from UniFi, and it could not switch it back on), and it refuses a WAN or
anything it doesn't recognise.

**Both:** read-only mode blocks switching, and the plugin reads the network back from the controller and only reports a change that
really happened. If a VPN network already has a read-only "Network: ..." device from an earlier pre-release, discovery names it:
delete it and run Discover again to get the switch. Tried on one real controller (Network 11.2.51): the gateway takes up to about
30 seconds to apply a change, and the plugin's message says so. Test it first on a network with nothing on it.

### WAN connections

**Actions > UniFi > Discover WAN Connections** makes a read-only device for each internet connection your gateway
reports (a main connection, a second port, a 5G backup ...), named as you named them in UniFi. Each is **active**
(carrying the traffic), on **standby** (working but not in use) or **offline**, with latency, availability, uptime and
the current rate (in Indigo's device list the State column reads *Active*, *Standby* or *Offline*). The triggers **WAN: Went Offline**, **WAN: Came Online** and **WAN: Became Active (Failover)** fire when
that changes. The gateway's own device also shows its last speed test (`speedTest...` states, updated the moment a test finishes; download and upload are in Mbps). The trigger **Gateway: Speed Test Completed** fires when a new result arrives, and the action **Run Speed Test (gateway)** asks the gateway to run one (the result arrives about 30 seconds later).

### Networks and VLANs

**Actions > UniFi > Discover Networks / VLANs (wired and VPN)** makes a read-only device for every network on the controller - the
default LAN, VLANs, guest and VPN networks. Each shows its VLAN id, purpose, subnet, DHCP and how many clients are
on it (refreshed about once a minute), and reads Enabled or Disabled. They never change the network. You can also
make one by hand: New Device > UniFi > UniFi Network (VLAN).

### New-client alerts

To be told when an unknown device joins (the guest Wi-Fi, say), make a trigger **Client: New Client Seen**. Choose
whether it should report only devices **new to the network** or any device without an Indigo device, and
optionally a network/SSID (part of the name is enough), guests only, and ignoring private (randomised) MACs.
When it fires, the device's details are in the **controller device's** states `newClientName`, `newClientMac`,
`newClientIp`, `newClientNetwork`, `newClientVendor`, `newClientTime`, `newClientIsGuest` and `newClientIsNew`: put
them in your action (a Pushover message, for instance) with the device-state picker. To hold new arrivals apart
until you have reviewed them, tick **Auto-create on connect** on the controller and choose a folder (such as
"Quarantine") under **Put auto-created clients in**.

## Sharing logs and dumps safely

The **Dump Device Payload** buttons and the debug log print what the controller sent. The plugin hides
secrets in them - device authentication and signing keys, Wi-Fi passphrases, passwords, tokens, pairing
codes, RTSP stream URLs and public IP addresses - but it is still worth a glance before pasting a log into a
public issue: MAC addresses, serial numbers, device names and private (LAN) addresses are kept because
diagnosis needs them. A gateway's dump also carries the city, latitude and longitude its ISP assigns each internet
connection; from 3.12.40 those are hidden too, and public IPv4 addresses wherever they appear. If you have pasted a
log or dump from a release before 3.12.34, treat any keys in it as exposed; if you pasted a gateway dump from 3.12.34
to 3.12.39, it may have shown your public address and your city.

Trying a pre-release? [TESTING.md](TESTING.md) says what to check and what to send back.

## Logging

The plugin config (Plugins > UniFi > Configure) has two independent levels:

- **Event Log level** - what appears in Indigo's Event Log. Default: Informational
  (connection status, errors and major events only).
- **Log file level** - what is written to
  `Logs/com.durosity.indigoplugin.unifi/plugin.log` in Indigo's folder (Indigo keeps
  several days). Each line carries the time to the millisecond, level, thread and
  function.

Set the **log file** to *Debugging* to keep a detailed record to look back at after
a problem - API request paths, WebSocket reconnect attempts, trigger firing, and a
"Polling alive" marker every 10 minutes - while the Event Log stays quiet. Set the
Event Log to *Debugging* too to see it live. A "Show debug info" setting from an
older version carries over as Event Log level Debugging.

If polling ever stops (for instance a hung SSH command to the UNAS), a watchdog
logs an error showing where it is stuck and starts a fresh polling thread.

---

## License

MIT License. See LICENSE.

## Acknowledgements

- Thanks to the openHAB and Home Assistant projects for documenting the
  Protect Integration API event stream shape.
- Thanks to the UniFi developer community for reverse-engineering Drive
  endpoints in the absence of an official API.
