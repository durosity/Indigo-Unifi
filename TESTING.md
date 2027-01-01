# Testing the UniFi plugin pre-releases

Thank you for trying a pre-release. This page says what is new, how to check each piece in a few minutes, and what to
send back. Not everything applies to every setup: skip anything you don't have (no 5G backup, no Protect sensors ...).

**First:** install the pre-release (download `UniFi.indigoPlugin.<version>.zip` from the release page, unzip, double-click, and check the version in its name), then check
the Event Log says `Starting UniFi Plugin v3.15.04` (or whichever version you installed).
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
- **Gateway speed test** - run a speed test in the UniFi app; the gateway device's `speedTest...` states (download and upload in Mbps, ping in ms,
  when it ran) update when it finishes, and a trigger *Gateway: Speed Test Completed* fires. **Compare** the numbers in the UniFi app with Indigo's.
- **Run Speed Test** (works on the author's controller) - the action *Run Speed Test (gateway)* on your gateway device. It should log "speed test
  requested" and the result should appear 20-30 seconds later. If it doesn't, the Event Log says so after 90 seconds: **tell me** exactly what it said.
- **New client alert** - make a trigger *Client: New Client Seen*, put a phone you have never used on a guest Wi-Fi, and
  check the controller device's *New Client* states fill in (name, network, whether it is a guest). Optionally set
  *Put auto-created clients in* on the controller to a "Quarantine" folder.
- **Firewall policy hits** - make a trigger *Firewall Policy: Was Hit* on a policy that is logging hits, and see it fire.
- **Buttons that create devices** - the *Create ...* buttons (ports, cameras ...) should return at once with
  "running in the background"; the result appears in the Event Log. You should never see Indigo's
  "timeout waiting for plugin response".
- **Dump safety** - press *Dump Device Payload to Log* on your **gateway** device and read the output. It must not show
  your public IP address, your city, your latitude/longitude, or any key. **Tell me at once if it does.**

### Firewall zones (new; confirmed on a UDM Pro and a UCG Fiber)
- Soon after the plugin starts, the Event Log should say **"Firewall zones: Internal, External, ..."**. Then a network, VPN or WAN device's *Firewall Zone* state and a
  firewall policy device's *Source Zone* and *Destination Zone* should name the zone (compare with Settings > Policy Engine > Zones in the UniFi app).
- If instead it says **"Firewall zone names are not available from this controller"**, tell me your Network version and your gateway model: the zone states stay blank
  and nothing else is affected.

### Help us see what your controller sends (new diagnostic)
- Tick **Capture controller messages** on the controller dialog. Then, one at a time: **connect a phone to your VPN** (if you have a
  VPN server), **run a speed test** in the UniFi app, **switch a Wi-Fi network off and on**, and **change a firewall or port-forward
  setting**. Send me the Event Log lines containing `[Message capture]` (addresses, keys and your location are hidden). Then untick it.
  This is how new features (who is connected to a VPN, speed-test results, instant updates) get built on what your controller really
  sends, not on a guess.
- **A VPN server the plugin has no device for:** with capture ticked, connect to it; lines that say `vpn-users:sync (no matching device)` show the people the
  controller says are connected to a network the plugin has no device for (3.15.01). Send me those lines. (Teleport itself sends nothing on this feed; see ROADMAP.md.)
- **Teleport (3.15.02):** connect to your Teleport VPN, then choose **Plugins > UniFi > Diagnostic: look for Teleport and VPN entries in the controller's system log**. It asks
  the controller for the last 30 minutes of its system log (the log the UniFi *Logs* page shows) five ways and writes the answers to the Event Log. Send me the lines that
  start `[System log probe]`. It only reads; addresses and keys are hidden; nothing runs unless you choose it.
- **Wi-Fi devices** now show how many devices are on that Wi-Fi name (compare one with the UniFi app's client list), and change the moment you switch a Wi-Fi network off or on in the UniFi app.
- **VPN connections** (a VPN client such as NordVPN): the VPN device shows whether it is connected, since when, its tunnel address and live rates. **If you run a VPN server** (WireGuard, L2TP, OpenVPN): connect a phone to it from outside your Wi-Fi, wait a minute, then disconnect. The VPN device for that server should show your label under *Connected User Names* (*Connected Users* 1), a trigger *VPN: User Connected* should fire, and within about half a minute of you disconnecting, *VPN: User Disconnected*. Tell me what you see, especially if the disconnect is slow or never arrives.

- **Teleport** (3.15.03): run *Discover Networks / VLANs (wired and VPN)*. If Teleport is switched on, a **UniFi Teleport VPN** device appears (named *VPN: Teleport*); if the Event Log says
  its setting could not be read, make one by hand (Devices > New > UniFi Teleport VPN, then pick the controller). Connect to Teleport from your phone with the WiFiman app and wait about 20
  seconds: the device should show you as connected (`connectedUsers` 1, your name in `connectedUserNames`) and a *VPN: User Connected* trigger on it should fire. Disconnect: *User Disconnected*
  arrives about 30 seconds later (the controller's own delay) and the device shows how long and how much data that session used. Send me the Event Log lines if anything is off.

### Switching networks on and off (works on the author's controller; the gateway takes up to ~30 seconds to apply a change)
- **A VPN** - run *Discover Networks / VLANs (wired and VPN)*: each VPN network (a VPN server, or a connection such as NordVPN)
  becomes a **UniFi VPN Network** device with working On / Off buttons. Press **Off**, read the Event Log (it should say "is now
  disabled" and the UniFi app should agree), then **On**. **Try a VPN server you aren't using, or a connection you can afford to lose
  for a minute.** If a VPN network already has an older read-only device from a pre-release, discovery says so: delete it and run Discover again.
- **An ordinary network (a LAN, VLAN or guest network)** - add a **UniFi Network Switch** (New Device) and
  switch a network **with nothing on it** off and on. It must refuse the network your controller or Indigo is on (try it: you
  should see an error naming why, and nothing change), and a WAN.
- The Event Log's "is now disabled" means the controller has *stored* the change; the network itself goes quiet up to about 30 seconds later (to check: ping
  the network's gateway address, e.g. `ping 10.0.3.1`, while you switch it).
- **Tell me** exactly what the Event Log said, especially if it says the controller "still shows" the old state.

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
