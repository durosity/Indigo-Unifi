# Changelog

All notable changes to this project are documented here. This starts at
3.2.0 (the official-Integration-API rewrite); earlier history predates
public release.

## Versioning

Versions are **X.YY.ZZ** (from 3.14.01 onward): **X** is a major version (something big, such as the forthcoming UniFi Access changes, which will be 4.00.01), **YY** is a feature set (one body of
work: all the Teleport work is 3.15.xx), and **ZZ** is the build number within it, counting up with every build, whether a diagnostic, a feature or a fix. YY only moves on (3.16.xx, starting at
3.16.01) when work moves on to the next feature set. Earlier versions (3.12.xx) were numbered one step per build.

## [3.15.04] - Discovery no longer duplicates a network that already has a switch

*A further build in the Teleport feature set (3.15.xx), found while testing 3.15.03. Everything in 3.15.03, below, is in it.*

- **Discover Networks / VLANs no longer makes a read-only "Network:" device for a network that already has a "UniFi Network Switch".** Discovery makes a report-only device for each ordinary network,
  and a switch is only ever made by hand, so running discovery (as the Teleport test did) put a second, read-only device next to the switch you already had for the same network. It now skips such a
  network and says so in one line ("N network(s) already have a switch device and were not given a read-only one: ..."). Nothing is ever deleted: devices that earlier runs made stay until you delete them.
  A network with no switch still gets its read-only device, a VPN network still gets its switchable one, and a switch for a *different* network does not suppress anything.
- Tests: 875 pass (868 + 7 new).

## [3.15.03] - Teleport VPN users

*A further build in the Teleport feature set (3.15.xx). Everything in 3.15.01 and 3.15.02, below, is in it.*

- **A new "UniFi Teleport VPN" device shows who is connected to your Teleport VPN** (UniFi's own VPN, joined with the WiFiman app), and the existing **VPN: User Connected** and **VPN: User
  Disconnected** triggers work with it. It shows whether anyone is connected, how many, who (the name set in UniFi), since when, the last user to connect or leave and when, and the length and data
  (bytes each way) of the last session, plus whether Teleport is switched on and its subnet. Built on what 3.15.02 found on a real controller: Teleport is not on the live message feed but is in the
  controller's system log, so the plugin reads that log (`POST .../system-log/all`, filtered to the VPN category) about every 20 seconds for a Teleport device, and for no other reason.
- **The first read looks a day back to learn who is connected now and announces nothing;** after that each new connect or disconnect is announced, with the device's states written before the
  trigger fires (as for the other VPN devices). A read overlaps the last by a minute and ignores anything it has seen, so nothing is announced twice. A failed read shows `Error: ...` in the
  device's status, warns once for each different failure, keeps what was known, and recovers by itself.
- **UniFi notices a Teleport client has gone about 30 seconds after it left**, so *User Disconnected* is that much later than the real disconnect. That is the controller's own delay and
  the plugin cannot shorten it.
- **Discover Networks / VLANs also makes the device** (named *VPN: Teleport*) when Teleport is switched on; a controller has at most one. If Teleport's setting cannot be read (that address is not
  yet confirmed on a controller) it says so and how to add the device by hand (Devices > New > UniFi Teleport VPN).
- **Read-only mode now lets the two system-log questions through** (`system-log/all` and `system-log/count`): they are POSTs only because they carry a body, and they change nothing. Every other
  POST, PUT, PATCH and DELETE is still refused, and a test pins each.
- **The release file is named in the form your other plugins use**, `UniFi.indigoPlugin.3.15.03.zip` (dots, never underscores, which the Plugin Store rejects); 3.15.01 had named it with a hyphen.
- Tests: 868 pass (823 + 45 new).

## [3.15.02] - A diagnostic for what Teleport looks like in the controller's system log

*A further build of 3.15.01, which was never published on its own: numbered 3.15.02 because it continues the same Teleport work (X.YY.ZZ: YY is a feature set, here Teleport, and ZZ the build within it). Everything in 3.15.01, below, is in it.*

- **A new Plugins menu item: "Diagnostic: look for Teleport and VPN entries in the controller's system log".** 3.15.01 showed on a real controller that a Teleport connection sends the plugin
  nothing on the live message feed, although UniFi's *Logs* page records it. That page reads the controller's system-log store, and the address it uses could not be confirmed from outside the
  controller, so the menu item asks directly: it requests the last 30 minutes of the system log five ways (filtered to the VPN category, unfiltered, a count, the list of filters and event names,
  and the older event list) and logs, for each, what the controller answered, how many entries came back and how many mention Teleport, and a redacted sample. It only reads, and nothing runs
  unless you choose it. Read-only mode lets its two system-log questions through, since they only read (see 3.15.03); every other POST is still refused. It never raises: a failed request is a result.
- It is the plugin's first menu item (`MenuItems.xml`); the support report planned for 3.16.01 will sit beside it.
- Tests: 823 pass (798 + 25 new).

## [3.15.01] - A Teleport diagnostic, and a release file named with its version

*Never published on its own (superseded by 3.15.02, which adds the system-log diagnostic). The first builds of a new feature set, Teleport (X.YY.ZZ: YY is a feature set and ZZ the build within it).*

- **"Capture controller messages" now also logs VPN-user records that match none of your Indigo devices.** The controller reports who is connected to every VPN server in
  one kind of message (`vpn-users:sync`), and the plugin skipped the records for a network it has no device for. Seen on a real controller: a Teleport client connected, UniFi's
  own log recorded "Teleport: Client Connected", and the plugin could say nothing about it, because Teleport has no Indigo device and the message is one the plugin
  handles, so it was neither used nor captured. With capture on, up to three redacted samples of such records are logged (and how often they keep arriving), so a Teleport
  feature can be built on what the controller really sends. Nothing changes with capture off, and records for a network that does have a device behave exactly as before.
- **Finding, on a real controller:** with this diagnostic on, a Teleport client connected and disconnected (UniFi's *Logs* page recorded both, with the tunnel address) and the plugin saw
  *nothing*: no VPN-user record and no unfamiliar event. The controller's live message feed does not mention Teleport; the *Logs* page reads the controller's system-log store, a
  different thing. A Teleport feature needs another source (see ROADMAP.md: a diagnostic that reads that log comes first). Teleport's *settings* do arrive, as a `setting:sync` message.
- **The release file is named with its version** (`UniFi.indigoPlugin.<version>.zip`, for example `UniFi.indigoPlugin.3.15.03.zip`, in the form his other plugins use; every earlier release used `UniFi.indigoPlugin.zip`), so a browser or Finder cannot reuse an
  older copy: a tester installed 3.12.28 by mistake that way. The contents are unchanged.
- The docs say the firewall zone list is confirmed on a UDM Pro **and** a UCG Fiber, and ROADMAP.md now lists the planned releases (support report, Teleport, instant
  port-forward updates, Protect lights and chimes, guest vouchers, site-to-site VPN switching, and the rest), one feature per release.
- Tests: 798 pass (790 + 8 new).

## [3.14.02] - A doorbell press is one ring; the zone list is confirmed

*A respin of 3.14.01, which was installed for testing but never published: 3.14.02 is the first 3.14 release. Everything in the 3.14.01 entry below is in it.*

- **One press of a doorbell is now one ring, even when Protect reports it as two events.** On a real doorbell one press produced two ring events with different ids, started
  about 0.3 s apart and reported 0.907 s apart, so *Doorbell Ring* fired twice (and `lastDoorbellRing` moved twice, which a HomeKit bridge announces as two rings). The plugin
  already ignored repeat messages for the same event id, which cannot catch two different ids. A second ring on the same camera within 3 seconds of the last one acted on is now
  treated as the same press: no states, no trigger and no clear-timer. The window runs from the last ring that counted, so a genuine second press a few seconds later still
  fires, and each doorbell has its own window.
- **The firewall zone list is confirmed on a UDM Pro** (Network 11.2.51): the Event Log lists "Firewall zones: Internal, External, Gateway, Vpn, Hotspot, Dmz" (the app's own
  `firewall/zone` route answered; the official-API fallback was not needed). It is still unconfirmed on other gateways.
- Tests: 790 pass (780 + 10 new). Four existing ring tests modelled a second press as another event in the same instant; they now space the presses seconds apart.

## [3.14.01] - The 3.12 series rolled up: networks as devices, switches, VPN, speed tests, zones

*Never published on its own (superseded by 3.14.02, which adds the doorbell fix). The version moved from 3.12.55 to 3.14.01 because the work since the last stable release
(3.12.33) is far more than a run of fixes; the detailed entries for every step are below.*

What it adds since 3.12.33, in short:
- **Your network as devices:** networks and VLANs, Wi-Fi networks (with client counts), VPNs and each internet connection (active, standby, offline), all with their firewall
  zone, updating the moment UniFi changes them.
- **On/off switches for a VPN or an ordinary network** that cannot cut Indigo off from UniFi, respect read-only mode, and read the result back from the controller.
- **VPN status:** a VPN connection shows connected / since when / rates; a VPN server shows who is connected, with *User Connected* and *User Disconnected* triggers.
- **Speed tests:** results from the gateway's own messages, a *Speed Test Completed* trigger and a *Run Speed Test* action.
- **New-client alerts, port devices on gateways and switches (issue #11), WAN failover triggers, and background device-creating buttons** that no longer time out.
- **Protect:** per-event detection tracking (audio, overlapping), the right sensor fields, optional smart-detections-as-motion and automatic RTSP streams, and a steadier
  stream check; UNAS reboot and shutdown report failures honestly.
- **Secrets hidden** in every dump and log (keys, passwords, public addresses, your location); a **Capture controller messages** diagnostic; triggers that fire only
  after the states they relate to are written; and a README that describes the release it ships with.

Fixed in this build after a tester's report on a UCG Fiber (issue #11):
- **"Gateway: Speed Test Completed" did not fire for the first speed test on a gateway that had never run one.** The trigger only fired when an earlier result had been seen to
  compare with, and such a gateway has nothing to re-send, so its first test had no baseline (the tester thought "Any device" versus a specific gateway was the cause; both
  match). A test the plugin *watched run* is now new by definition. A result merely seen when the plugin starts still does not fire, and the controller's re-sends of a result
  still don't fire it again.
- **A VPN server's `clientCount` stayed 0 while a phone was connected**, because a VPN user is not an ordinary client. For a VPN server it is now the number of VPN users
  connected (it is 0 when the server is switched off); VPN connections and ordinary networks still count ordinary clients.
- Tests: 780 pass (766 + 14 new, 11 of which fail on the earlier build). The speed-test tests now use the plugin's real trigger matching with Any / a specific gateway /
  another gateway / a disabled trigger, instead of replacing it with a stub.

## [3.12.55] - Firewall zone names

*3.12.53 and 3.12.54 were never released on their own; a release that includes this one includes them.*

- **Network, VPN, network-switch, WAN and firewall-policy devices now show the firewall zone.** Network, VPN, network-switch and WAN devices get a `zoneName` state
  (Internal, External, VPN, Hotspot, DMZ, Gateway, or one you made); a firewall policy device gets `sourceZone` and `destinationZone`. On a UDM Pro the LANs sit in
  Internal, the internet lines and VPN *connections* in External, and the VPN *servers* in VPN. Your records already carried the ids (`firewall_zone_id` on a network,
  `source.zone_id` / `destination.zone_id` on a policy); what was missing was the zone list.
- **The zone list is read two ways, defensively.** First the way the UniFi app asks for it (v2 `firewall/zone`), then, if that gives nothing, through the official
  Integration API (`/v1/sites/{siteId}/firewall/zones`, for the site called "default"). Both addresses are documented by other projects; **neither had been seen on a
  controller when this was written**, so each field is read in either shape, and a failure just leaves the zone states blank (nothing else is affected). The list is kept for
  10 minutes; if it can't be read it is retried every 5 minutes, and an older good list is kept through a failed read.
- **The Event Log says whether it worked, once:** "Firewall zones: Internal, External, VPN ..." when the list is read (and again if it changes), or "Firewall zone names are
  not available from this controller ... so the zone states stay blank" if it can't be.
- A network is named by its own zone id, or - if that id isn't in the list - by the zone that lists it.
- Tests: 766 pass (the zone tests add 21, all of which fail on the 3.12.54 code; the VPN-user tests were rewritten and grew by 5 - see 3.12.54).

## [3.12.54] - Who is connected to a VPN server, with connect and disconnect triggers

*3.12.53 was never released on its own; a release that includes this one includes it.*

- **A VPN server's device now shows who is connected.** The controller sends `vpn-users:sync` about every 30 seconds while anyone is on a VPN server (WireGuard,
  L2TP, OpenVPN), with a record per user: the label you gave them in UniFi (`display_name`), their tunnel address, when the session began, `uptime`, and live
  rates. (Captured from a real controller while a phone connected to a WireGuard server.) The **UniFi VPN Network** device for that server gets new states:
  `connectedUsers`, `connectedUserNames` (e.g. "Alice, Bob"), `lastUserName`, `lastUserEvent` and `lastUserEventAt`, and its existing `connected` (true while at
  least one user is online), `connectionStatus` ("connected" / "no users"), `connectedSince` (the earliest current session) and `rxKbps` / `txKbps` (the users'
  rates added up, seen from the gateway) now work for servers as they did for VPN connections. A server switched off reads no users straight away.
- **New triggers: VPN: User Connected and VPN: User Disconnected** (for any VPN server or one you choose). The states above, including who it was, are written
  *before* the trigger fires, so its action can read them. A user's public address is never put in a state or the log.
- **A disconnect is announced by the controller** with a record whose status is `offline` (it keeps the user and network, but has no start time, uptime or rates), within
  about half a minute of the user leaving; *User Disconnected* fires then. As a safety net, a user not reported for about 80 seconds (two missed reports) is treated as gone
  too. A new session for the same user (a different `assoc_time`, as after an offline record) is announced as a connect.
- **`uptime` is not the length of a session.** For WireGuard it is the time since the last key exchange, so it resets to a few seconds every couple of minutes while the
  session carries on (the same `assoc_time`); that is correctly ignored. `assoc_time` is when the session began.
- **Restart-safe:** someone whose session began more than 90 seconds before the plugin first saw it (compared by `assoc_time`, not `uptime`) is shown but not announced, so a
  plugin restart does not fire *User Connected*.
- Tests: 18 in `tests/test_vpn_users.py`, built from the real records (online, offline and the uptime reset, as captured). They were rewritten after the first version
  assumed `uptime` was a session's length and that a disconnect was never announced; "a restart just after a key exchange" fails on that first version.

## [3.12.53] - States are written before triggers fire; networks update the instant they change

- **A camera's states are now written BEFORE its triggers fire.** Two Protect handlers fired the trigger first and wrote the states afterwards: the
  official events handler (smart detections - person, vehicle, animal, package - audio detections, and a doorbell ring) and the fast motion path. A
  trigger's action starts straight away and can read the camera's states (a condition, a script, a notification that inserts a state), so for a few
  milliseconds it could see the previous event's values. The states (and their mirror onto a Package Camera) are now written first, and a state write
  that fails is caught, so it can never stop a trigger from firing. No problem from the old order was ever reported; this is a correctness fix.
  Every other place that fires a trigger already wrote first. A test now reads the plugin's own code and fails if any function ever fires a trigger and
  then writes states, so it cannot creep back.
- **Network devices update the moment a network changes.** The controller sends `networkconf:sync` with the complete network record the instant one
  changes (seen when the on/off switch was pressed, and for an edit in the UniFi app). The matching network, VPN and network-switch devices are
  updated from it at once; the network itself comes from the message, and the client counts are asked for once. (The once-a-minute refresh stays as the
  safety net.) A VPN network switched off reads not connected straight away.
- Tests: 726 pass (710 from 3.12.52 + 16 new). 12 of the 15 in the new file fail on the 3.12.52 code, including the whole-plugin guard.

## [3.12.52] - Checked on a real controller; the switch says the gateway needs up to ~30 seconds

*Everything new since 3.12.43 was tried on one real controller (a UDM Pro running Network 11.2.51, Protect and Access) before this release. 3.12.44 to 3.12.51 were never released on their own; a release that includes this one includes them.*

- **Switching a network on or off works, and it takes the gateway up to about 30 seconds.** Measured with a ping to the network's gateway address, while a
  second network was watched as a control: after **Off** the network went silent 11 to 29 seconds later, after **On** it came back 17 to 19 seconds later (four
  switches, 75 samples), and the control network never missed a ping. The controller's own Audit log records each one as "paused" / "resumed". The plugin's
  "is now disabled / enabled" message confirms the *setting* the moment the controller stores it, so it now adds "(the gateway can take up to about 30
  seconds to apply it)". Switching on and off in quick succession works, but the results arrive in order and a little behind. (The UniFi app itself has no
  on/off switch for a network, so this is something only the plugin can do.)
- **Run Speed Test works.** The plain request started a test; the new result (1442 / 1706 Mbps, 13 ms) was in the gateway's states 29 seconds later and the
  90-second watch stayed silent.
- **Also confirmed on the same controller:** Wi-Fi client counts (e.g. one Wi-Fi name showing 14 devices, another 7, and the disabled ones reading disabled);
  instant Wi-Fi updates (the controller's message arrived in the same second as the change in the app); the VPN connection devices (NordVPN and AppBoxes read
  connected, since the time they were resumed, with their tunnel addresses and live rates; the VPN servers read not connected); and the RTSP check settling on
  10 of 10 cameras. Not yet seen on a real controller: who is connected to a VPN *server* (nobody has connected a phone yet) and the *Speed Test Completed*
  trigger (covered by tests, no trigger was set up).
- Tests: 710 pass.

## [3.12.51] - Speed-test results as they arrive, a "Speed Test Completed" trigger, and "Run Speed Test"

*Built from a speed test a real controller reported while "Capture controller messages" was on. 3.12.44 to 3.12.50 were never released on their own; a release that includes this one includes them.*

- **The gateway's speed-test states update the moment a test finishes.** While a test runs the controller sends `speed-test:update` with
  status_summary 1 and zero results; when it finishes, status_summary 2 with `rundate` (epoch seconds), `xput_download` and `xput_upload`
  (**Mbps** - confirmed: a 2 Gbit/s fibre line read 1466 and 2000), `latency` (ms) - and it then re-sends that last result about every 30
  seconds. The states (`speedTestDownloadMbps`, `speedTestUploadMbps`, `speedTestPingMs`, `speedTestLastRun`, `speedTestStatus`) are set from the
  finished result, `speedTestStatus` reads Running during a test, and a running test never wipes the last result.
- **New trigger: Gateway: Speed Test Completed.** Fires when a NEW result (a different `rundate`) arrives, whoever started the test (you, the UniFi
  app, a schedule). It does not fire for the old result the plugin sees when it starts, nor for the controller's re-sends of it.
- **New action: Run Speed Test (gateway).** Asks the gateway to run a test through the controller's `cmd/devmgr` interface (the family restart and
  locate already use); if the plain request is refused it retries for the active connection. Read-only mode blocks it. **Verified on a real
  controller (see 3.12.52).** It also checks itself: if the controller reports neither a running test nor a new result within 90 seconds, the Event Log
  says so, plainly, instead of leaving you waiting.
- Tests: 710 pass (691 from 3.12.50 + 19 new).

## [3.12.50] - Instant Wi-Fi updates, VPN connection status, and the capture records the end of a burst

*Built from messages a real controller sent while "Capture controller messages" was on. 3.12.44 to 3.12.49 were never released on their own; a release that includes this one includes them.*

- **Wi-Fi devices update the moment a Wi-Fi network is switched off or on in the UniFi app.** The controller sends `wlanconf:sync` with the
  complete Wi-Fi record as it changes; the matching Wi-Fi device is updated from it at once, with no further request, and its client count is
  left alone. (The once-a-minute refresh stays as the safety net.)
- **VPN connection status on the "UniFi VPN Network" devices.** The controller sends `vpn-connection:sync` every few seconds for each VPN
  connection (a VPN *client* such as NordVPN). Each device now shows `connected` (true only for the status CONNECTED), `connectionStatus`
  (the controller's own word, e.g. "connected"), `connectedSince`, `tunnelAddress`, and live `rxKbps` / `txKbps` (the rates stay out of the
  SQL Logger by default). A VPN network that is switched off reads not connected ("disabled"). Only devices that can hold the states get them (the
  switch, not the report-only device). Who is connected to a VPN *server* (a phone connecting to WireGuard) isn't covered yet: it needs a captured
  message.
- **The capture now records the end of a burst, not just its start.** It logged only the first three samples of each message type, so a speed
  test's progress messages (the first three, all zeros) were recorded but its final message, with the result, was not. It now keeps the latest
  message of each type and logs it once that type has been quiet for 5 seconds ("latest of N so far"), at most 10 times per type per run.
- **Found while capturing:** changing a firewall policy in the UniFi app sent no message at all, so firewall policy devices stay on the
  once-a-minute refresh.
- Tests: 691 pass (671 from 3.12.49 + 20 new).

## [3.12.49] - The RTSP check no longer depends on how far Indigo's startup has got

*3.12.44 to 3.12.48 were never released on their own; a release that includes this one includes them.*

- **The first RTSP check ran as soon as ONE camera was linked, so it saw however many cameras Indigo had started by then** - 9, 10,
  or on one restart only 5 of 10 - and the rest waited up to 15 minutes for the next re-sync (their RTSP URL states, and the opt-in
  "Automatically start streams", with them). Nothing was lost, but the cameras that started late were left out. A camera that links
  after the first check started now asks for another check, which runs once no camera has linked for 20 seconds: one check per
  burst, never while one is running.
- **The findings are now reported again when the number of cameras changes.** The log said what it found only once per connection,
  so after a partial first check ("found for 5 of 5 camera(s)") a later check that found all ten said nothing at normal level and
  the first line stood uncorrected. It now repeats the line when the camera count differs from the one last reported (still once
  while it stays the same).
- Tests: 671 pass (661 from 3.12.48 + 10 new). None of the new tests can run on the 3.12.48 code.

## [3.12.48] - Client counts on Wi-Fi devices, and "Capture controller messages"

*3.12.44 to 3.12.47 were never released on their own; a release that includes this one includes them.*

- **Wi-Fi (WLAN) devices now show how many devices are on them** (`clientCount`, per Wi-Fi name; wired clients and anything not
  on a Wi-Fi name aren't counted). Two networks that broadcast the same name each show the total for that name. If the controller
  can't be asked, the last count is left alone rather than reset to zero.
- **Wi-Fi devices now refresh about once a minute** with the other network devices. They used to be updated only when they
  started or were switched from Indigo, so a Wi-Fi network switched off (or on) in the UniFi app didn't show until a restart. They
  join the shared refresh: one request for the Wi-Fi list, and the active-client list is now asked for once per refresh however many
  Wi-Fi and VLAN devices want it.
- **New opt-in diagnostic: "Capture controller messages"** (a tick-box on the controller dialog, off by default). Logs, in the Event
  Log, three redacted samples of each kind of controller message the plugin doesn't act on yet - and of each unrecognised event key
  - then a line when one has arrived 10, 100, 1,000 and 10,000 times; addresses, keys and your location are hidden as in the dump
  buttons, and a very long message is cut. It's for building features on what the controller really sends instead of guessing: a VPN
  connecting (`vpn:connect`), a speed test (`speed-test:update`), a Wi-Fi or DPI change (`wlanconf:`, `dpiapp:`), and the events
  they raise. Switch it on, do the thing, then send the Event Log lines containing "[Message capture]". It can't affect normal
  handling: a capture that fails is swallowed, and a test checks the list of handled messages matches what the handler does.
- Tests: 661 pass (626 from 3.12.47 + 35 new).

## [3.12.47] - Pause an ordinary network from Indigo

*Tried on one real controller (see 3.12.52). 3.12.44 to 3.12.46 were never released on their own; a release that includes this one includes them.*

- **New device type: UniFi Network Switch (a relay) for an ordinary network** - a LAN, a VLAN or a guest network. Indigo's own
  Turn On / Turn Off / Toggle enable or disable ("pause") it in UniFi, so everything on it loses its connection while it is off
  (the VLAN you happen to have called "VPN" is a good example). Discover does NOT make these - it still makes report-only devices
  for ordinary networks - you add one on purpose with New Device.
- **It can never cut Indigo off from UniFi.** Switching off the network that the UniFi controller or this Indigo server is on
  would cut Indigo off from UniFi, and Indigo could not switch it back on. So before any network is switched OFF the plugin
  works out the controller's address and the address this server uses to reach it, and refuses (naming which, and why) if either
  is on that network - and if it can't work them out it refuses too, never guesses. Switching a network ON is always allowed. The
  same check now protects the VPN switch (you might reach Indigo over a VPN). Networks of the controller's and Indigo's own subnet
  are also left out of the menu when you add a switch.
- **Same safeguards as the VPN switch:** only the right kind of network (ordinary: corporate or guest; a WAN, an unrecognised
  network or a VPN is refused by this switch, and an ordinary network is refused by the VPN switch), in the control and again in
  the API call, which now takes the allowed purposes as a parameter whose default is still VPN only; read-only mode stops it; the
  result is read back from the controller; and switching off logs a warning.
- **Testing it:** switch a network with nothing on it first - for example your "VPN" VLAN or "Work" VLAN when no one is using it -
  then watch the Event Log (it should say "is now disabled", and the UniFi app should agree), then switch it back on. Whether the
  controller applies this change to an ordinary network is exactly what the read-back checks, and what the first real use will show.
- Tests: 626 pass (598 from 3.12.45 + 28 new).

## [3.12.45] - A VPN network you can switch on and off, as a normal Indigo switch

*Tried on one real controller (see 3.12.52). 3.12.44 was never released.*

- **New device type: UniFi VPN Network (a relay).** A VPN network - a VPN server (WireGuard, OpenVPN, L2TP) or a VPN connection
  such as NordVPN - as an Indigo switch: Indigo's own **Turn On / Turn Off / Toggle** (the buttons in the device list, actions,
  schedules, control pages) enable or disable it in UniFi. **On = enabled.** It has the same states as the report-only
  network device. It uses the same full-record update as the WLAN, port-forward and firewall-policy switches.
- **Why a new device type.** 3.12.44 first tried to do this with three actions on the existing "UniFi Network (VLAN)" device,
  but that device is a *sensor*, and Indigo locks a sensor's On/Off controls (they were greyed out). Indigo can't change an
  existing device from a sensor to a relay, so a VPN network now gets its own relay device type, and the three separate
  actions were removed (Indigo's own controls do the job). The report-only device is unchanged for ordinary networks.
- **Discover Networks / VLANs now makes a "VPN: ..." switch for each VPN network** and a "Network: ..." report-only device for
  everything else. If a VPN network already has a report-only device from an earlier version, discovery leaves it alone and
  **warns, naming them**: delete those devices, run Discover again, and you get the switchable ones. (Indigo can't convert one.)
- **Built to be hard to misuse, because it changes the router.** **VPN networks only**: a normal LAN, a guest network, a WAN or
  anything with no purpose is refused, both in the control and again inside the API call, so no other code can switch one.
  Only the two kinds actually seen on a controller (a VPN server and a VPN connection) are allowed; a site-to-site VPN is not,
  until one has been seen. **Read-only mode stops it**, like every write to the Network application, and Indigo's switch is
  put back to the true state. **The result is read back**: after the change the plugin asks the controller again and only logs
  "is now enabled/disabled" if that is what it now shows; if the controller accepted the request but did not apply it, that is
  an error, never a success. Switching a VPN off logs a warning (a server disconnects its users; a connection affects anything
  routed through it).
- **Testing it:** try it first on a VPN *server* you are not using right now (it disconnects no one), or a VPN connection you
  can afford to lose for a minute; watch the Event Log; switch it back on. Whether the controller really applies a change made
  this way to a VPN network is exactly what the read-back checks, and what the first real use will show.
- A debug line that shows an unexpected firewall-policy response is now passed through the secret filter first.
- Tests: 598 pass (562 from 3.12.43 + 36 new). 23 of the VPN tests fail on the 3.12.44 build.

## [3.12.43] - WAN devices show Active, Standby or Offline in the device list

*3.12.40, 3.12.41 and 3.12.42 were never released on their own; a release that includes this one includes them.*

- **A WAN connection's State in Indigo's device list now reads Active, Standby or Offline** (it read Online for both a
  connection carrying the traffic and a backup waiting in reserve). Only the displayed text changed: the underlying on/off
  value is still "internet reachable", so a standby backup is still on, and anything built on it is unaffected.
- Tests: 562 pass (561 from 3.12.42 + 1 new; the WAN device test now checks the three words).

## [3.12.42] - Fix: 3.12.41 could not start under Indigo

*3.12.40 and 3.12.41 were never released on their own; a release that includes this one includes them.*

- **3.12.41 as first built failed to start in Indigo** ("name '__file__' is not defined"). It added `import protect_events`
  and located the module with `__file__`, but Indigo loads `plugin.py` with `exec()`, which doesn't define `__file__`
  (the existing fan-control code already says so). It was caught on the first install, before any release. The module is
  now found the way Indigo requires - its working directory is the plugin's Server Plugin folder - with the folder on the
  path, then a search of the installed plugins, as fallbacks; and a missing module is a plain ImportError.
- **Why the tests didn't catch it:** they import `plugin` the ordinary way, where `__file__` exists. New tests load
  `plugin.py` the way Indigo does (`exec`, no `__file__`, from several working directories), check that no use of `__file__`
  can raise, and fail on the 3.12.41 code with exactly the error Indigo showed.
- Tests: 561 pass (555 from 3.12.41 + 6 new).

## [3.12.41] - The Protect event logic moves into its own module (no change in behaviour)

*3.12.40 was never released on its own: a release that includes it also includes this one.*

- **New file `protect_events.py`.** What a Protect event message *means* - which detection types started or ended, whether
  motion is on, whether a doorbell press is a new ring, the "smart detections count as motion" rules - was part of the
  1,000-line event handler in `plugin.py`. It is now a separate module with no dependency on Indigo: it takes a message and
  the current state in plain dictionaries and returns the states to write and the triggers to fire. `plugin.py` keeps the
  Indigo side (finding the camera, firing triggers, writing states, the doorbell auto-clear timer, the timing diagnostics).
  This is the separate, tested module a contributor (simons-plugins, issue #2) asked for: the event logic can now be read,
  changed and tested without Indigo.
- **No change in behaviour.** Checked three ways: every existing test passes unchanged (they exercise motion, smart and audio
  detections, rings, overlaps and the smart-as-motion rules through the handler); the module has its own 16 tests, including
  that it imports with no Indigo present; and a differential test replayed 10,000 random Protect message sequences (every
  event kind, overlapping ids, late types, the fast path on and off, the opt-in on and off, 85,000 messages) through the
  plugin from before the move and the plugin after it, and the triggers, state writes and timers were identical every time.
- One thing noted, deliberately not changed: the handler has always fired a message's triggers *before* writing its states.
  Indigo runs a trigger's actions at once, so an action that reads a state the same message sets can see the old value. Writing
  the states first would be safer, but it would change behaviour, so it is left for a release of its own.
- Tests: 555 pass (539 from 3.12.40 + 16 new).

## [3.12.40] - WAN connection devices, the gateway's speed test, and dumps that no longer reveal your location

- **Dumps no longer reveal where you are.** A real gateway's dump showed two things the filter missed: its internet
  connections' **public IP addresses** (in `address` fields, plain and as `a.b.c.d/32`, which the filter only hid under
  IP-named keys), and `geo_info` - the **city, latitude and longitude** the ISP assigns each connection. Public IPv4
  addresses are now hidden wherever they appear (also inside text), except under version-like keys, because a firmware
  number such as 3.0.0.1 also parses as an address; and city, latitude, longitude, region, postcode and street are
  hidden. Private addresses, the carrier-grade-NAT range, ISP name, country and time zone are kept, since diagnosis uses
  them. This affects the gateway's dump button and the speed-test server's location; if you pasted a gateway dump from
  3.12.34 to 3.12.39 anywhere public, it may have named your city, and it showed your public address.
- **New device type: UniFi WAN Connection.** One read-only device per internet connection the gateway reports (your
  main connection, a second port, a 5G backup ...), named as you named them in UniFi. Each shows whether it is **active**
  (carrying the traffic), on **standby** (reaching the internet but not in use) or **offline**; link up, internet
  reachable, latency, availability, uptime, how long it was last down, its current download and upload rate, link speed,
  interface, type and address; and the sensor reads Online or Offline. Create them with **Actions > UniFi > Discover WAN
  Connections**. They refresh about once a minute through the shared refresh (one request however many there are) and
  straight away, three seconds later, when the controller reports a failover. Built from a real gateway record (a fibre
  connection on PPPoE, an unplugged port and a 5G backup); the failover and recovery cases are simulated.
- **Three new triggers:** *WAN: Went Offline*, *WAN: Came Online* and *WAN: Became Active (Failover)*, for one connection
  or any. They fire on a change between two readings, never for the first reading after a start. (The existing *Gateway:
  WAN Transition* trigger is unchanged.)
- **The gateway device gains speed-test states:** `speedTestDownloadMbps`, `speedTestUploadMbps`, `speedTestPingMs`,
  `speedTestLastRun` and `speedTestStatus`, from the controller's last speed test. All 0 or blank until a test has run
  (a freshly started gateway has none). The units are taken to be Mbps; that has not been confirmed on a gateway with a
  finished test - run one from the UniFi app, press the gateway device's Dump button, and check.
- The two rate states, `rxMbps` and `txMbps`, are kept out of the SQL Logger by default.
- Tests: 539 pass (487 from 3.12.39 + 52 new). On the 3.12.39 code, 39 of the 41 new WAN tests and 6 of the 10 new
  location tests fail.

## [3.12.39] - Opt-in: smart detections count as motion

*3.12.36, 3.12.37 and 3.12.38 were built one after another and never released on their own: this release contains
all of them, and their entries follow.*

- **New controller tick-box, "Smart detections count as motion" (off by default).** A Protect camera reports plain
  motion and smart detections (person, vehicle, package ...) as separate events, and sometimes sends only the smart one -
  for example a camera set to react only to people - so `motionDetected` and the motion trigger never fired for a
  person who was clearly there (issue #2). With the setting on, a smart detection also switches motion on, and
  switches it off again when the detection ends. One occurrence is still ONE trigger, even though the camera reports
  both kinds of event: the motion trigger fires only when motion turns on from off, not when a motion event or another
  smart detection is already holding it on (and plain motion events that overlap are one trigger too, while the setting
  is on). Motion stays on until the last event holding it has ended. If motion was already on from the private fast
  path, a smart detection leaves it alone and does not switch it off early. Audio detections never count as motion.
  With the setting off, nothing changes: every new motion event still fires, and smart detections never touch motion.
- Tests: 487 pass (470 from 3.12.38 + 17 new).

## [3.12.38] - Protect sensors read the right fields; opt-in sensor data capture

- **A Protect sensor's motion, leak and alarm now register.** The plugin read `stats.motion.isTriggered` and
  `stats.alarm.isTriggered`, which are not in a sensor's record, so a sensor's motion always read Clear, a leak
  sensor always Dry, a smoke/CO alarm never triggered, and the sensor triggers (Motion Detected, Alarm Triggered)
  never fired. (Open/closed, battery, temperature, humidity and light were already right.) They come from the code the
  repository started with, not from any contributor's pull request. The names are now taken from Ubiquiti's published
  Protect API (the "Get all sensors" schema): motion from the boolean `isMotionDetected` (with `lastMotion` from
  `motionDetectedAt`); a smoke or CO alarm from `alarmTriggeredAt`; water from `leakDetectedAt` or
  `externalLeakDetectedAt`; tamper from `tamperingDetectedAt`. A timestamp that is null or 0 means it has not happened.
- **Two new sensor states, `leakDetected` and `tamperDetected`.** `alarmActive` covers a smoke/CO alarm and water, as it
  did for leak sensors before; a leak sensor's on/off state reads Wet or Dry from the leak fields.
- **Not yet known: when the controller clears an alarm or leak timestamp.** The schema doesn't say. Until it is seen on
  a real sensor, a leak or alarm may read active until it is acknowledged in the Protect app. That is why the next item
  exists.
- **New opt-in diagnostic: "Capture Protect sensor data"** (a tick-box on the controller dialog, off by default). It logs
  which fields each sensor's record has and their values the first time it is seen, then a line for every change
  (before and after), plus Protect's sensor event messages (`sensorMotion`, `sensorAlarm` ...), which the plugin doesn't
  otherwise use. Only whitelisted, non-identifying fields are logged. Switch it on for someone who owns Protect sensors,
  have them open a door, walk past, or run a leak or alarm test, and send the Event Log lines containing
  "[Sensor capture]": that shows exactly how the fields behave, including how a leak clears.
- Tests: 470 pass (445 from 3.12.37 + 25 new). On the 3.12.37 code, 22 of the 25 new tests fail; the other three check
  what already worked (door sensors, battery and temperature, and capture being off by default).

## [3.12.37] - Auto-start streams (opt-in), Protect detection fixes, UNAS power commands, a configuration-error trigger

- **Automatically start streams (new, off by default).** A tick-box on the controller dialog. When a camera that has
  an Indigo device has no RTSP stream in Protect, the plugin starts high, medium and low for it, once, so its stream
  URL states fill in without running Enable RTSP Streaming camera by camera. It runs inside the existing RTSP sync,
  about every 15 minutes. It is deliberately cautious, because it changes the camera's settings in Protect: a camera
  with any stream already is left exactly as it is and remembered, so a stream you switch off later is never switched
  back on; each camera is started at most once (remembered in the plugin's settings, so a restart doesn't repeat it);
  and a failed attempt is retried after an hour (five minutes when Protect is rate-limiting). Read-only mode doesn't
  cover Protect, so it doesn't stop this: leave the tick-box off if you don't want it.
- **Protect detections that name their type late, and overlapping events** (issue #2, review by simons-plugins).
  Protect can name a smart-detect or audio type (person, smoke alarm, speech ...) in a LATER update of an event rather
  than its first message; the plugin only read the first, so the state and trigger never fired, and the end message
  then switched it off. Types are now tracked per event: each starts once, whenever it first appears. And when two
  events of one type overlap on a camera - motion, a person, a smoke alarm - the state now stays on until the LAST
  one ends, where the first "end" used to switch it off. Each new event still fires its trigger, as before.
- **`eventFeedLive` after a restart.** If Protect never connected after a restart, a stale "live" from the previous run
  survived, because the check only ran once the event feed existed. It now runs regardless, so the flag (and the
  motion/detection states it forces off) is correct. A real drop also forgets what was being tracked.
- **UNAS Reboot and Shutdown now report honestly.** Every failure - a refused connection, a timeout, an HTTP 500 - was
  treated as success, so Indigo said "Reboot command sent" for a command that never arrived. They now raise an error.
  The opposite also happened: the UNAS dropping the connection while it restarts (which is normal) was logged as an
  error; that is now reported as sent, noting the missing reply. A wrong API key was already reported.
- **New trigger: Network Device: Configuration Error.** Your controller sends `EVT_DM_CommitError` ("There is a problem
  with applying the recent configuration") when it cannot apply a change to a device; it was the one event type seen in
  a month of logs that the plugin ignored. The device is named at the start of the message, so it is routed to that
  device (its Last Event states are set) and the trigger fires for it.
- **Clearer action names.** "Discover WLANs" is now **Discover Wi-Fi Networks (SSIDs)** and "Discover Networks (VLANs)"
  is now **Discover Networks / VLANs (wired and VPN)** - they were one letter apart in the action picker and easy to
  confuse. Their ids are unchanged, so saved action groups keep working.
- Not changed, from the same review: making `paramiko` optional (it would break UNAS fan control for anyone relying on
  it), a separate `protect_events.py` module, the sensor polling field names (can't be checked without a Protect
  sensor), and making smart detections set motion (it would fire the motion trigger twice).
- Tests: 445 pass (390 from 3.12.36 + 55 new). On the 3.12.36 code, 36 of the 55 new tests fail; the rest check
  behaviour that was already right.

## [3.12.36] - A read-only device for each network and VLAN

Requested in issue #11 ("can it track VLANs? ... WireGuard VPN, One-Click VPN").

- **New device type: UniFi Network (VLAN).** One read-only device per network on the controller: the default LAN,
  VLANs, guest networks and VPN networks (the WAN side is left out). States: `networkName`, `purpose` (corporate,
  guest, remote-user-vpn ...), `vlanId`, `subnet` (e.g. 10.0.9.0/24), `gatewayAddress`, `dhcpEnabled`, `dhcpRange`,
  `isGuest`, `vpnType` (e.g. wireguard-server), `clientCount` (active clients on it), `status`, and the native on/off
  state, which reads Enabled or Disabled. The default untagged LAN is VLAN 1; a network the controller gives no VLAN
  (a VPN network) reports 0. Create them all with **Actions > UniFi > Discover Networks / VLANs (wired and VPN)**, or one at a time
  with New Device > UniFi > UniFi Network (VLAN). They refresh about once a minute through the same shared refresh
  as policies, routes and port forwards: one request for the network list and one for the active clients, however
  many network devices there are.
- **Read-only on purpose.** It never changes a network: switching one off would cut off everything on it. (If an
  enable/disable control is wanted, it belongs behind the plugin's read-only mode, like the other controls.)
- **"Dump Device Payload to Log"** works on it. Checked against three real records from a controller (a VLAN, a
  WireGuard server and a WireGuard VPN client): the field names and values read correctly. A VPN client network's
  `ip_subnet` (e.g. 10.5.0.2/16) is the router's own end of the tunnel, so its `gatewayAddress` is left blank.
  A VPN server has no DHCP flag, so `dhcpEnabled` is off and `dhcpRange` is its client address pool.
- **Dumps now hide secrets that sit inside text, not only secrets under a secret-looking key name.** That real
  WireGuard VPN client network stores its whole configuration file as one string, with a `PrivateKey = ...` line,
  under the harmless name `wireguard_client_configuration_file`, and the filter let it through. It now hides
  `PrivateKey` and `PresharedKey` lines, PEM private-key blocks (certificates are left alone) and
  `password=` / `secret:` / `token=` / `psk=` assignments inside any text value, in every dump button and the debug
  dump, and leaves the harmless lines (address, endpoint, public key) readable for diagnosis. Public keys
  (`wireguard_public_key`) are no longer hidden - they are not secrets. The network dump only exists from this
  release, so no earlier release could print that field.
- Tests: 390 pass (338 from 3.12.35 + 52 new). Without the new code, 35 of the 36 network tests fail, and 11 of the
  15 secret-hiding and real-record tests fail on the build before the fix; an existing test that every device type
  refuses a "(none found)" selection now covers the new device too.

## [3.12.35] - New-client alerts, a folder for auto-created clients, and dialog buttons that don't time out

All three come from one user's requests (issue #11).

- **New trigger: Client: New Client Seen.** A client with no Indigo device - someone joining the guest Wi-Fi,
  say - used to be invisible to automations, and an Indigo trigger cannot carry details. When one connects
  the plugin now writes its details to new **New Client** states on the controller device (`newClientName`,
  `newClientMac`, `newClientIp`, `newClientNetwork` (the SSID), `newClientVendor`, `newClientTime`,
  `newClientIsGuest`, `newClientIsNew`) and then fires the trigger, so an action - a Pushover message, say -
  inserts them with Indigo's ordinary device-state picker. Each trigger chooses: **Only devices new to the
  network** (the controller first saw them within the last 15 minutes; the default) or **any device without an
  Indigo device**; an optional network or SSID filter (part of the name, e.g. "Guest"); guests only; and
  ignore private (randomised) MACs. A client is reported once per run, seen either from the connect event or
  the connect message, whichever arrives first; a device you deleted is not reported again. Alerts are spaced
  1.5 seconds apart so each trigger's action reads its own client's states. If the controller cannot say when
  a client was first seen, it is reported as new rather than dropped. The new states are kept out of the SQL
  Logger by default.
- **A folder for auto-created clients.** The controller's dialog gains "Put auto-created clients in:", shown
  with "Auto-create on connect": "(same as Create in folder)" (the default, so nothing moves), "(top level)",
  or any device folder - a "Quarantine" folder, for instance. Bulk discovery ("Create All Clients") still uses
  "Create in folder".
- **Dialog buttons that create devices no longer make Indigo wait.** "Create All Port Devices" ran for about
  20 seconds on a 5-port switch, and Indigo's dialog gave up first ("timeout waiting for plugin response
  ... UiAction", then "received unexpected packet response"). The eight buttons that create devices (cameras,
  sensors, network devices, doors, ports, UNAS pools, disks and fan) now hand the work to a background
  thread: the dialog answers at once ("running in the background"), the result is logged as before, and a
  closing line says how long it took. A second click while one is running is refused with a warning.
- Tests: 338 pass (298 from 3.12.34 + 40 new). Not one of the new tests can run on the 3.12.34 code.

## [3.12.34] - Secrets hidden in diagnostic dumps; port devices fixed; switch details; policy devices stay current

Requested while testing 3.12.33 against a real policy ("add the hits options"). The Firewall Policy
device already had `hits` and `lastHit` states, but looking at how they were filled showed they never
changed: policy, traffic route and port forward devices were only written when the device started or
was switched from Indigo, so a policy's hit count froze at plugin start, and a policy enabled or
disabled in the UniFi app was never noticed until a restart.

- **Policy, traffic route and port forward devices now refresh about once a minute.** One request per
  kind, shared by every device of that kind (so three policy devices cost one request, not three), and
  no requests at all when there are no such devices. A failed refresh leaves the states as they were
  rather than flagging an error for a passing network blip.
- **New Firewall Policy states:** `hitsSinceLastCheck`, `lastHitEpoch` (Unix seconds, for conditions
  such as "hit in the last 10 minutes"), `policyIndex` (the 10000+ number the UniFi UI shows),
  `sourceType` and `sourceCount` (how many devices or networks the rule's source lists), `destinationType`
  (what it matches: ANY, APP_CATEGORY...), `protocol`, `ipVersion`, `loggingEnabled` and `scheduleMode`. `hitsSinceLastCheck` reports 0 on the first look after the plugin
  starts (it has nothing to compare with, and must not report everything counted while it was off), and
  treats a counter that went down as reset on the controller.
- **New trigger, Firewall Policy: Was Hit.** Fires when a policy's hit count has gone up since the
  previous check, for one policy or any. "Minimum new hits" (default 1) stops a rule that blocks all day
  from firing for every trickle of traffic. It is checked about once a minute, so it tells you a rule
  has been hitting, not the moment of the hit. The setting is validated when the trigger is saved.
- **Fast-changing counters stay out of the SQL Logger by default.** `hits`, `hitsSinceLastCheck`,
  `lastHit` and `lastHitEpoch` on a Firewall Policy device are added to the device's SQL Logger ignore
  list (once, and never over a list you have already set), as the author's other plugins do.
- **Port Forward and Traffic Route devices gain descriptive states.** Neither record type carries hit
  counters (checked against real records from Network 11.2.51), so there is nothing like `hits` to add;
  what they do carry is now exposed. Port forward: `loggingEnabled`, `sourceAddress` ("any" or the IP
  or range it accepts connections from) and `wanInterface`. Traffic route: `targetType` (who it applies
  to, such as ALL_CLIENTS) and `domains` (the domains it matches: the first ten, then "(+N more)").
- **Switches now report their details, and every device says where it plugs in.** A switch used to have
  only two of its states filled (port count and a PoE total): client counts and satisfaction read 0 although
  the controller reports them, and its temperature was never shown, because switches send it as
  `general_temperature` rather than in the `system-stats` list the plugin read. Now, for switches:
  `connectedClients`, `userClients`, `guestClients`, `satisfaction` (not written when the controller says -1,
  meaning no data), `temperature` (when the switch has a sensor), and new `fanLevel`, `overheating`,
  `poeBudgetWatts`, `poeUsagePercent` (PoE drawn as a share of the budget) and `portsUp`. For every network
  device that reports an uplink (all but the gateway): `uplinkDevice` (its name, or the MAC if that device
  isn't one of yours in Indigo), `uplinkPort` (the port on that device), `uplinkSpeedMbps`, `uplinkMedia`
  (GE, SFP+...) and `uplinkUp` (a device that omits the flag is treated as up). For every network device:
  `serialNumber`. Nothing was removed, so existing triggers and control pages are unaffected; access points,
  the gateway and the LTE unit simply leave the switch-only states at 0 or blank.
- **Secrets no longer appear in the plugin's diagnostic dumps.** The "Dump Device Payload" buttons and the
  debug dump of every network device printed a controller's whole record unchanged, including each device's
  authentication key (`x_authkey`), its wireless-uplink key, its log-signing key, its SSH host-key fingerprint
  and the gateway's public IP address. People are asked to paste these into bug reports, and one did, in a
  public GitHub issue. Every dump now goes through one filter (`redact_payload`): values under keys that name
  a secret (auth/signing/pairing keys, passphrases, passwords, tokens, private and pre-shared keys) become
  "(redacted)", public IP addresses become "(public IP)" (IPv4 under IP-named keys; IPv6 anywhere, including
  interface addresses such as `…::1/64`, whose prefix identifies a household's ISP allocation: a real access
  point's `ipv6` field showed it), and RTSP stream URLs, which work as a password for the stream, are hidden. Private addresses, MACs, models and firmware versions are kept
  because diagnosis needs them, and booleans such as `x_has_ssh_hostkey: false` still read. Wi-Fi passphrases
  and Matter pairing codes were already hidden. **This affects every earlier release:** if you have pasted a
  log or dump anywhere public, treat the keys in it as exposed.
- **The UniFi Port dialog works, and so does "Create All Port Devices".** (Issue #11.) The Port Number list was
  built when the dialog opened and never refreshed when you picked a switch, so it said "Select a switch
  first" forever; the Parent Switch menu listed "Any Device" and every access point; a hand-made port never
  recorded its switch's MAC, which the runtime needs to link it; the Dump button looked for that MAC and so
  always said "Missing parent switch/port number"; and "Create All Port Devices", which sits in the UniFi
  Device's own dialog, looked for a "parent switch" that dialog doesn't have. Now the Parent Switch menu lists
  only devices that report ports (switches and gateways), the port list refreshes when one is picked (and
  copes with a menu that shows its only entry without storing it), saving checks that a switch and port are
  chosen and records the MAC, the Dump button works before saving, and the button creates ports for the
  device it is opened from.
- **Gateways report their port count**, so a UCG/UDM's ports can be chosen and discovered like a switch's.
  Access points and the LTE unit report 0: an access point lists its own two Ethernet ports, which briefly put it
  in the Port dialog's switch menu.
- **Port devices now report bytes as well as packets.** `rxBytes` and `txBytes` have been declared since 3.12.17
  but were never written, although the controller sends them.
- **An uplink's name no longer starts as a MAC.** The controller's record already names the device a device
  plugs into (`uplink_device_name`); asking Indigo instead only worked once that device had been linked, so the
  first update after a start showed its MAC until the next refresh.
- **Settings that did nothing were removed, and duplicate action names were told apart.** The plugin-wide
  "Client Auto-Discovery" checkboxes (one of them ticked by default) were read by no code at all; only the
  controller device's "Auto-create on connect" ever mattered, and still does. The device-targeted "Create All
  Clients", "Create Unknown Clients" and "Remove Missing Clients" actions, which shared a name with their
  pick-the-controller twins, now end "(on a controller device)", and the package-camera RTSP actions end
  "(package camera)". Action ids are unchanged, so saved actions keep working.
- **A malformed port entry can no longer stop a switch updating.**
- Tests: 298 pass (174 from 3.12.33 + 124 new, built on real records with MAC addresses, serial numbers,
  keys, domains, ids and addresses replaced). Run against the 3.12.33 code, 113 of the 124 fail; the other 11
  check behaviour that must not change or only mean something with the new code.

## [3.12.33] - Dialogs fall back to the only controller; the firewall policy list and its Dump button say what the controller returned

Reported by a user (issue #10) with a single UniFi Cloud Gateway Fiber: creating a Firewall Policy
device showed "(none found - pick the controller above first)" with the controller already
selected, and the Dump Device Payload button then reported "Policy not found (policyId=none)".

- **Dialogs no longer depend on the controller menu having been touched.** A menu with a single
  entry is *shown* as selected, but nothing is stored unless the user changes it, and with one
  controller there is nothing to change it to. Every list and "Dump Device Payload" button that read
  the controller from the dialog saw a blank value. They now go through one helper that falls back to
  the only controller when the dialog's value is blank (an explicit choice, or the device id an action
  dialog passes, still wins; with several controllers nothing is guessed). Saving a device dialog also
  stores the only controller, so the saved device is never left without one.
- **The Firewall Policy list now says what it found.** In the debug log it records how many policies
  the controller returned and how many are your own, or why it asked no one. Previously a failed
  request was only logged if the old "debug mode" was on, so with the log file at DEBUG it said nothing.
- **Dump Device Payload with nothing selected now explains itself.** Instead of "Policy not found
  (policyId=none)", it logs what the controller returned: how many firewall policies, how many are
  your own, the field names on a record, and each of your policies with its id, name, index and
  enabled state. If there are none of your own it shows a sample of what did come back, and if the
  answer isn't a list at all it shows what it was. The Port Forward and Traffic Route buttons now say
  "pick one first" in the same situation.
- **Not yet known:** whether the controller in issue #10 returns any of the user's policies at all.
  The first change is a real fix for single-controller users; the second and third exist so that, if
  the list is still empty, the log shows exactly why.
- Tests: 174 pass (153 from 3.12.32 + 21 new). Run against the 3.12.32 code, 15 of the 21 new tests
  fail; the other 6 check behaviour that must not change (a chosen controller is never overridden,
  the controller dialog is untouched, a selected policy still dumps, an unknown one still says so).

## [3.12.32] - A gateway can no longer be disabled from Indigo; the RTSP sync no longer trips Protect's rate limit; the debug dump shows every field of a device

- **A gateway can no longer be disabled from Indigo.** Turning a network device Off in Indigo
  (or Toggle, or the Disable action) sets its `disabled` flag on the controller. On a gateway -
  the router - that is never what anyone wants, and UniFi Network draws a disabled one greyed
  out, which is how it was found: a UDM Pro had been flagged disabled for weeks (it still showed
  "Online", and still routed) and nothing said so. The plugin now refuses to disable a gateway
  (device types `udm`, `ugw`, `uxg`, `ucg`) however it is asked, logs a warning saying why, and
  puts the Indigo device's real state back. Turning it On, to enable it, still works, and every
  other kind of device behaves as before. If the controller ever reports a gateway as disabled
  (set from the UniFi UI or app, which the plugin can't prevent) it warns once, naming the fix,
  and says so when it clears; it does not change anything on the controller by itself.
- **The RTSP URL sync is now paced and runs off the polling thread.** 3.12.31 read every camera's
  streams in one quick burst every 15 minutes, and Protect rate-limits its integration API: on a
  live system the later cameras got HTTP 429 "Too many requests" (6 of 10 at each re-sync; the
  start-up read, which isn't competing with anything, got all 10). It did no harm to the data - a
  failed read leaves a camera's URLs alone - but the plugin shouldn't keep rate-limiting the
  controller, and a snapshot or camera command landing in the same moment could be refused. Now
  the sync reads one camera a second, on its own thread so door and gate polling is never held
  up; on a 429 it stops, waits a minute and carries on with only the cameras it hasn't read (up
  to three times), and anything still unread is picked up by the next pass. Only one pass runs at
  a time, and a shutdown cuts the wait short. If some cameras couldn't be read the log says so
  ("... (2 more could not be read yet and will be retried)") instead of implying they were.
- **The debug dump of a network device now shows every field.** It was cut at 4,000 characters,
  and a switch's long `port_table` meant the cut landed in the middle of the ports, hiding every
  field after them (uplink, temperatures, client counts, power budget ...). Long lists are now
  cut to their first entry plus a count, so the whole payload fits (limit raised to 12,000).
  The point is to see what a switch actually reports, so that what is worth turning into a state
  can be chosen from evidence (see ROADMAP.md).
- Tests: 153 pass (120 from 3.12.31 + 33 new). Run against the 3.12.31 code, 32 of the 44 tests
  covering these changes fail; the other 12 check behaviour that must not change (turning a
  gateway On still works, other devices still turn Off, the re-sync still triggers a sync).

## [3.12.31] - Ghawken's six PRs merged (log levels, Access door states, watchdog, doorbell, gate, read-only mode) and RTSP URLs restored automatically

*(There is no 3.12.29 or 3.12.30: those numbers were local builds that were never released; their
changes are included here.)*

**Ghawken** (Glenn Hawken) split his large PR #1 into six PRs on top of 3.12.28 - #4 to #9 - and
all six are merged here in his stated order, with his commits and credit intact. They compose
cleanly (the only conflicts were two new constants added side by side). On top of them: an
automatic RTSP URL sync and a state-list refresh, which came from two bad installs.

**From Ghawken**

- **Separate Event Log and log-file levels (#4).** The single "Show debug info" checkbox is
  replaced by an **Event Log level** and a **Log file level** under Plugins > UniFi > Configure
  (Debugging / Informational / Warning / Error, independent of each other). The log file is
  Indigo's `Logs/com.durosity.indigoplugin.unifi/plugin.log`; set it to Debugging to keep a
  detailed record to look back at while the Event Log stays quiet. File lines carry the time to
  the millisecond, level, thread and function. An existing "Show debug info" setting carries over
  as Event Log level Debugging. Changing the level now also reaches the API, WebSocket and SSH
  helpers, which previously kept the setting they were created with until a restart. With debug
  on, a "Polling alive" line appears every 10 minutes. The plugin now keeps its own flag
  (`self._debug`) instead of Indigo's `self.debug` - a `PluginBase` property whose setter also
  switches the Event Log handler to DEBUG, so asking for debug in the *file* used to put it in
  the Event Log too.
- **Access door states (#5).** `lastAccessUser`, `lastAccessTime`, `deviceType` and
  `firmwareVersion` were declared but never written. They now come from the Access WebSocket
  (each granted door event; the door hub's device updates), together with new states
  `lastAccessMethod` (Remote / NFC / PIN / Face / Mobile ...), `lastDeniedUser` / `lastDeniedTime`,
  `hubOnline`, `emergency` (none / lockdown / evacuation, with a warning when one starts) and
  `positionSensorConnected` (wiring only - a reed whose magnet has fallen off still reads as
  connected). The Developer API's door object carries none of these, so they fill in on the first
  event after the plugin starts.
- **Polling watchdog (#6).** Everything not pushed by a WebSocket (stats, re-syncs, door and gate
  positions, relocks) runs on one polling thread, and nothing noticed if it got stuck - polled
  updates could silently stop for good. If the thread hasn't ticked for 5 minutes, the watchdog
  (`runConcurrentThread`, checking every 30 s) logs an error showing where it is stuck and starts
  a replacement; the stuck one exits if it ever wakes.
- **One doorbell press rings once (#7).** Protect sends more than one message per press with the
  same event id, so one press could fire the `doorbellRing` trigger twice and move
  `lastDoorbellRing` twice, which HomeKit bridges announce as two rings. Rings are now
  de-duplicated by event id (the last 50 are remembered); a second press within 5 s restarts the
  `doorbellRinging` auto-clear timer instead of being cleared early by the first press's. The
  Package Camera is kept in step too: its `doorbellRinging` is cleared along with the camera's
  (it used to stay on), and it gets the camera's event states from after the write, not before.
- **Gate / garage-door use of an Access door (#8), opt-in.** For a Door Hub wired to a gate or
  garage-door opener, a new **Used for** setting on the Access Door device: *Door lock* (the
  default - unchanged) or *Gate / garage door*. In gate use, Turn On opens and Turn Off closes,
  each by pulsing the relay (relocked after 5 s); `doorState` is open / closed / opening / closing
  / stopped, worked out from the door position sensor and a configurable travel time (Access only
  reports open or closed); a move that doesn't finish in time shows `stopped` for 30 s, and sets
  `obstructed` only if the optional Obstructed checkbox is ticked. Gate positions are re-read every
  5 s, other doors at the stats interval. Each door is also updated under its own lock, so a slow
  read can't land after a newer one; a command sent while the gate is moving the other way waits
  for that move to finish (a pulse mid-move would stop it). Ordinary doors are unaffected: the
  code path for a door not set to gate is unchanged.
- **Read-only mode for UniFi Network (#9), opt-in, off by default.** For setups that only want
  the plugin as a data source: with it on, the plugin never changes the UniFi Network application
  - firewall policies, traffic routes, port forwards, WLANs, PoE/port and device control, client
  purge (which runs as a dry run). Protect, Access and Drive are not restricted: door unlocks,
  camera controls, RTSP streams and UNAS fan control keep working.

**Mine**

- **RTSP URL states are now read from Protect automatically.** `rtspUrlHigh` / `Medium` / `Low` /
  `Package` were only ever written by the *Enable RTSP Streaming* action, so anything that reset
  them - Indigo's state lists being wiped by an install that dropped `Devices.xml`, a device
  being re-created - left them blank for good although the streams were still enabled in
  Protect, and anything reading them (a HomeKit camera bridge, for one) lost its video. The plugin
  now reads each camera's existing streams (a read-only GET; it never creates or deletes a
  stream) as soon as Protect is up with cameras linked, then with every 15-minute re-sync. A
  failed read leaves the existing URLs alone. The log says once whether streams were found
  ("RTSP streams found in Protect for 6 of 6 camera(s)") or that none are enabled.
- **A stale state list no longer floods the log.** If Indigo's cached state list for a device is
  out of date, every write used to log a "state key X not defined" error per state and re-send
  them all on every refresh - about 40 lines per device every few seconds. The plugin now asks
  Indigo to re-read the device's state list (at most every 10 minutes per device) and, for
  anything still undefined, skips it and logs a single warning for that device.
- The plugin still starts if an Indigo lacks the separate Event Log / file log handlers (it falls
  back to one logger level).
- README: new Logging, Access doors, Read-only mode and RTSP streams sections.

**Tests**: 120 pass - 73 from 3.12.28, 27 from Ghawken's PRs, 20 new. Run without the changes
they guard, 16 of my 20 fail (the other 4 guard behaviour that must not change). The gate tests'
fake device now starts with every state `Devices.xml` declares for the type, as a real Indigo
device does; it used to start with two and grow keys on write, which a real device can't do.

## [3.12.28] - Contributor PR merged; the once-a-minute reconnects explained and fixed

*(There is no 3.12.27: that number was a local build that was never released.)*

Two contributors went through the plugin and sent fixes: **Ghawken** (Glenn Hawken,
PR #1) and **simons-plugins** (Simon, issue #2 and PR #3). Everything here was checked
against the code before being taken, and each bug has a regression test.

**Merged: PR #3 (simons-plugins)** - Controller dialog improvements
- New **Create in folder** menu on the Controller dialog (default: top level, so existing
  setups behave exactly as before). Every controller-owned create path uses it: cameras,
  sensors, network devices, ports, clients, doors, firewall, routes, port forwards, WLANs,
  Matter, Thread, alarm profiles and package cameras. A deleted folder falls back to the top
  level with one warning.
- New read-only **Last result** line, e.g. "2 camera(s) created, 1 skipped (see log), in
  folder Cameras" - previously the only feedback was a line in the event log. Changing only
  the folder or that text no longer restarts the controller.
- Protect on a separate NVR: when the Protect address answers with a web page (what a gateway
  with no Protect returns) the log and the Test button now say "No Protect answered at ..."
  and point at adding a second Controller for the NVR, instead of "invalid JSON". Help text
  added next to the Protect tick; the Network-only sections hide when Network is unticked.
- Adds a `tests/` folder (pytest, mocked Indigo; run `python3 -m pytest tests`).

**The cause of the periodic Protect reconnects** (Ghawken PR #1; simons-plugins issue #2)
- The plugin's WebSocket keepalive pings and pongs were sent **unmasked**. RFC 6455 requires
  every client frame to be masked, and Protect answers an unmasked ping with a close frame
  (code 1002) - so every quiet subscription was dropped at its first keepalive, roughly once
  a minute. This was long believed to be Protect closing sockets by design (and the reconnect
  logic, the 3.12.26 grace period and its comments were built around that). It was us.
- Pings and pongs are now masked (`_send_control`). Verified three ways: simons-plugins against
  a live Protect; here, with the real client against a strict reference server (an idle
  connection now stays up instead of dying at its first ping - 14s test: 5 forced disconnects
  before, none after); and by Ghawken's identical fix. Expect the 1-minute reconnect cycle -
  and the brief window in which an event could be missed - to disappear. The 3.12.26 grace
  period stays: it still covers genuine drops. Not yet watched on a live Protect here.

**Other fixes**
- **"Enable RTSP Streaming" dialog could not be opened** (Ghawken): the `enablePackage`
  checkbox was declared twice in Actions.xml and Indigo rejects any ConfigUI with a duplicate
  field id. Introduced with the Package Camera work (3.12.9).
- **"UI dynamic list function returned illegal ID string"** (Ghawken): Indigo rejects an empty
  option id, and every "Any camera/sensor/device/port/client/door/node/router" choice and every
  "(none found ...)" placeholder used one. They now use "any" / "none". Triggers saved with
  the old empty id keep working, and a device can no longer be saved while a menu is still on
  its placeholder (extended to the Matter Node and Thread Border Router types).
- **Disabled triggers still fired** (simons-plugins): `indigo.trigger.execute()` runs a
  disabled trigger, so `_fire_trigger` now skips them.
- **Take Snapshot returned 401** (simons-plugins; Ghawken): the request sent a Bearer
  header; the snapshot endpoint wants `X-API-KEY`. The save path now accepts `~`, and the
  dialog says the path is required (it said "optional").
- **Remove Missing Clients could delete every client device** (simons-plugins): if the
  controller returned an empty client list - an API error that came back as `[]`, a controller
  still starting - every client device was deleted and every MAC added to the "don't
  re-create" list. An empty list now aborts the cleanup with an error and removes nothing.
- **Reboot Camera** (simons-plugins): the integration API has no reboot endpoint (Protect
  answers 404). It now uses the legacy API's `POST /cameras/{id}/reboot`, the route the Protect
  web UI uses, when the Protect legacy login is configured; without it the action explains
  why. Confirmed on a live camera: the action runs without error and the camera restarts.
- **A hung UNAS SSH command froze all polling** (Ghawken): `recv_exit_status()` has no
  timeout of its own, and the UNAS status checks run on the single polling thread - so one
  wedged command or dead connection silently stopped every polled update, for every controller,
  with nothing in the log. The wait is now bounded by the command's timeout; on expiry the
  connection is dropped and an error is logged.
- **Auto-relock never recognised a closed door** (Ghawken): Access reports a closed door as
  `close`, but the check compared against `closed`, so a door that had been opened and shut fell
  through to the timeout and sent a redundant lock command, logged as "no door-open detected".
  Only affects doors that have a position sensor.
- **Install failed on Intel Macs** (Ghawken): `cryptography` 49+ ships no Intel macOS wheels,
  so pip tried to build it from source (needs Rust). Capped below 49 on Intel Macs only; Apple
  silicon is unaffected.

**Tests**: 73 pass (35 from PR #3 + 38 new, covering every fix above). Run against the
pre-fix code, 28 of the 38 new ones fail (the other 10 guard behaviour that must not change).
The earlier startup-retry (59), feed-health and WebSocket/doorbell suites still pass.

Not taken yet, held for discussion - see ROADMAP.md.

## [3.12.26] - "Event feed disconnected" warnings fired on routine reconnects

User report after 3.12.23: "Protect event feed disconnected" / "restored" appearing
roughly every minute. The feed itself was fine (doorbell presses registered).

- **Cause:** Protect deliberately closes its event/device subscriptions every minute
  or two, and the plugin reconnects within a second or two - behaviour this plugin
  has long known about (see `UnifiWebSocket._read_frames`). The feed-drop warning
  added in 3.12.23 treated each of those routine reconnects as an outage. Reproduced
  in simulation: 12 routine reconnect cycles produced 12 warning/restored pairs.
- **Older side effect, same cause:** whenever the 5-second health check happened to
  land inside a reconnect gap it declared the feed down and reset `motionDetected`,
  `personDetected` and the other live-event states to False - wiping an ongoing
  motion or detection mid-event. Present since `eventFeedLive` was introduced; only
  invisible because nothing was logged.
- **Fix:** the feed only counts as down once it has been gone for more than 30
  seconds (`EVENT_FEED_GRACE_SEC`). Routine reconnects are now silent and leave
  states alone. A genuine outage (Protect restarting) is still reported: one
  warning once the 30s have passed, one "restored" line on recovery, and the
  live-event states cleared exactly as before.
- **Narrower window for lost events:** after Protect cleanly closes a connection
  that had been up for 10 seconds or more, the plugin now reconnects immediately
  instead of waiting a fixed 1 second. That second was time in which an event - a
  doorbell ring - could be lost. Short-lived connections still wait 1s so a server
  that closes every new connection can't cause a tight reconnect loop. Applies to
  all of the plugin's WebSockets (Network, Protect, Access).
- Tested with a fake clock: routine reconnects (12 cycles) log nothing and leave
  state alone; a 40s outage logs exactly one warning and one recovery line; the
  reconnect-delay rules hold at the 10s boundary. 13/13 pass on this version,
  versus 7/13 on 3.12.25. The startup-retry (59) and WebSocket/doorbell suites
  still pass.

## [3.12.25] - Nothing stays dead because it was unavailable at startup

Follow-on to 3.12.24 (which did this for Access only). Audited every connection
the plugin makes at startup for the same flaw - "try once, and if the service
isn't answering right now, give up until someone reloads the plugin" - and fixed
each one. Realistic triggers: the Mac booting before the console after a power
cut, a console or UNAS update/restart, an app (Protect, Access) restarting.

- **Protect** (previously one-shot): if it isn't answering at startup, the
  controller still connects (Network etc. are unaffected) and Protect is retried
  in the background - first after 30s, doubling up to every 5 minutes, on its own
  thread so it can't stall polling. On success it opens the devices/events
  sockets, links every existing camera, sensor, package camera and alarm profile,
  and logs once. Until then those devices show "Waiting for Protect (retrying)"
  instead of "Error: Protect not enabled".
- **Protect fast-motion channel**: if Protect connected but the legacy login
  didn't work that time, the channel used to be skipped for good. It's now
  retried separately.
- **UNAS** (previously the worst case): an unreachable UNAS at startup logged an
  error and returned *before the controller was registered* - and the poll loop
  only visits registered controllers, so nothing could ever retry it. A
  controller that fails to start in a retryable way is now retried in the
  background until it connects. Failures retrying can't fix (bad credentials,
  missing config) still stop immediately with a clear error.
- **Main controller, unexpected error mid-start**: same "never registered, never
  retried" problem, and it also leaked any sockets it had already opened. Those
  are now stopped, and the start is retried.
- **Access** folded into the same mechanism as Protect (behaviour as in 3.12.24).
- **Broader error handling at startup.** Handlers only caught `UnifiAPIError`, but
  a 404 is a separate exception class, and urllib doesn't wrap every low-level
  failure (a connection reset or read timeout while reading a response arrives
  as a raw OSError / http.client exception). Any of those at startup used to
  abort the whole controller connection. They are now treated as "unavailable".
- **Quiet while retrying.** The first failure is logged once, with "will keep
  retrying in the background"; later failed attempts log at debug only, so a
  long outage doesn't fill the log. Success logs once.
- Tested with simulated outcomes (refused, 404, connection reset, remote
  disconnect, timeout, bad credentials, down-then-up, backoff cap, controller
  stopped mid-attempt, device deleted/disabled/stopped, socket cleanup): 59/59
  pass, and the 3.12.23 WebSocket/doorbell checks still pass. Not yet exercised
  against a real console or UNAS restart.

## [3.12.24] - Access no longer gives up if it isn't reachable at startup

Hardening ahead of Protect 8.0, where Ubiquiti has announced that UniFi Access
merges into Protect (no release date or API details published yet). This plugin
talks to Access through its own developer API, so it needs to cope with Access
being absent, restarting or changing - and until now it didn't.

- **Retry in the background.** If the Access Developer API wasn't answering when
  the plugin started (Access restarting, the Mac booting before the console had
  finished), the plugin logged one warning and never tried again, leaving door
  devices offline until a manual reload. It now retries - first after 30s,
  doubling up to every 5 minutes - on its own thread, so a slow connection can't
  stall the poll loop. On success it connects the Access notification socket,
  links up the existing door devices, and logs a single info line. While waiting,
  door devices show "Waiting for Access (retrying)" instead of the misleading
  "Error: Access not enabled". A rejected token still stops retrying with a clear
  error, since retrying can't fix that.
- **A 404 from Access no longer takes the whole controller down.** The Access
  error handler caught two of the three exception types the Access client can
  raise; a 404 (`UnifiNotFoundError`, a separate class from `UnifiAPIError`)
  escaped to the outer handler, which abandoned the *entire* controller
  connection - Network and Protect included - over an optional integration. It is
  now treated as "Access unavailable" and the rest of the controller connects
  normally. This is exactly the failure a removed or moved Access API could cause.
- Tested with simulated Access outcomes (refused, 404, bad token, down-then-up,
  backoff cap, controller stopped mid-attempt): 21/21 checks pass. Not yet
  exercised against a real Access restart.

## [3.12.23] - Event feed no longer dies for good when Protect restarts

User report: the doorbell stopped registering rings. The device dump showed
the last ring on Dec 5, the last motion on Dec 8, and `eventFeedLive` false -
so the whole Protect event feed was down (motion, person/vehicle/package,
audio and rings alike), not just the doorbell.

- **Root cause (long-standing):** the WebSocket reconnect loop treated a
  502, 503 or 404 on reconnect as *permanent* and stopped for good. UniFi OS
  answers 502/503 while an app behind it (Protect, Network, Access) is
  restarting - an update, a camera firmware change, a crash - so a single
  reconnect attempt that landed mid-restart killed that socket until the
  plugin was reloaded. The only trace was a debug-level log line.
  Now: if a socket has *ever* connected, 502/503/404 and 401/403 are treated
  as transient and retried with the usual backoff. A genuinely permanent
  failure (404 or a rejected key on the very first attempt) still stops, but
  now says so at warning level instead of silently.
- **New:** one warning when the Protect event feed drops and one info line
  when it recovers (per controller, not per camera or per tick), so an outage
  can't pass unnoticed again.
- **Bug I introduced in 3.12.22, fixed:** the state-write helper compared new
  values against the device object it was handed, but Indigo device objects
  are snapshots. The doorbell's 5-second auto-clear used an object captured
  *before* the ring, saw `doorbellRinging` as already False, and skipped the
  write - so after the first ring it would have stayed True indefinitely.
  The helper now always diffs against the server's current copy, which also
  protects every other long-lived device reference (e.g. controller devices
  stored at startup).
- Verified with a simulated-socket test of both versions: on 3.12.22 a single
  503 after a good connection ended the socket permanently and the doorbell
  clear was dropped; on 3.12.23 the socket reconnects and the clear is
  written (15/15 checks pass). Not yet exercised against a real Protect
  restart.

## [3.12.22] - Plugin-wide state-write reduction

User measured this directly via SQL Logger history: every state was being
written with its own separate `updateStateOnServer()` call, so one
refresh or event became several separate Indigo writes in the same
second - contributing to the Indigo client locking up. Fixed throughout
the entire plugin, not patched in one or two places:

- **New shared helper, `_apply_device_states(dev, states)`** - diffs
  every entry against `dev.states` first and sends only genuine changes,
  in a single `updateStatesOnServer()` call. This is now the one place
  every state write in this file goes through.
- **Every individual `updateStateOnServer()` call in the file has been
  converted** - both the handful of genuinely sequential cases (a camera
  event handler writing up to 14 separate states for one message) and
  the much larger number of single-state writes scattered through
  error-handling branches (now also benefiting from the diff, so a
  persistent error state doesn't get rewritten identically every poll).
- **The two WS event handlers most likely to fire repeatedly got the
  closest attention**: the camera events handler (`_on_protect_events_ws`,
  confirmed 14 individual calls down to 1 batched+diffed call) and the
  private-WS fast motion path (5 down to 1, with the write ordered
  correctly before the existing Package Camera state mirror, which reads
  `dev.states` immediately afterward and needs it already current).
  `_check_event_feed_health` (runs every 5-second poll tick) and
  `_update_client_states` also cleaned up.
- **New `_apply_countdown_state(dev, key, seconds_remaining, force=False)`
  helper**, for any future "time remaining" style state: converts to
  whole minutes for the actual Indigo write (never seconds) and throttles
  that write to at most once per 30 seconds, while whatever internal
  logic is doing the real timing keeps using the exact value it already
  had - a `force=True` override exists for a genuine transition (started,
  or just hit zero) that shouldn't wait for the throttle. Searched this
  codebase thoroughly, by state name and by "seconds" in every Devices.xml
  label, and found no existing state actually matching this pattern -
  built as ready infrastructure for if one's added later, not a fix for
  something currently misbehaving.
- Confirmed nothing about responsiveness changed: every genuine state
  transition (on/off, open/closed, a new detection, a new value) still
  writes immediately, in the same single call as before - only the
  volume of redundant, unchanged, or unnecessarily-separate writes was
  reduced.

## [3.12.21] - Fixed auto-redeploy never actually firing after a UniFi OS update

User hit this directly: a UniFi OS update wiped the fan control script,
and the systemd service crash-looped (tens of thousands of restart
attempts logged) until they manually clicked Deploy themselves - the
"auto-redeploy" feature from 3.1.x didn't do what its name promised.

Root cause, confirmed by reading the actual logic rather than guessing:
the once-a-day auto-redeploy check gated on the `fanControlDeployed`
*state* to decide "was this deployed before, safe to fix automatically
without asking." But that state is exactly what a separate, more
frequent check sets to `False` the moment a redeploy becomes needed - so
by the time the daily check ran, it saw "not deployed," read that as
"this was never set up, wait for the user," and skipped itself. Every
single day. Indefinitely.

- **Fixed the gate**: now uses a new, persistent `fanControlEverDeployed`
  *prop* - set once when Deploy is first clicked, never touched by any
  periodic check - so "currently broken" and "never set up" can no
  longer be confused.
- **Existing installs migrate automatically**: if your fan control is
  already working, the prop gets set the next time the plugin confirms
  that (no need to manually re-click Deploy just to activate the fix).
- **Much faster recovery**: the fixed auto-redeploy logic is now folded
  into the existing 5-minute deployment-status check instead of running
  on its own separate once-a-day schedule - recovery now happens in
  minutes, not up to a day (and, as observed, not indefinitely). Retries
  are still capped (at most every 15 minutes) so a structurally broken
  redeploy - bad SSH credentials, bundled assets missing, disk full -
  doesn't hammer the UNAS forever.

## [3.12.20] - Thread Border Router - UniFi Network 11+

The infrastructure layer underneath 3.12.19's Matter Node: that device
reports a Matter device's own commissioning status, this reports whether
the border router carrying its Thread mesh (e.g. a HomePod) is actually
reachable. A border router going offline explains a Matter device
misbehaving for a reason that has nothing to do with the device itself -
a separate, complementary signal, not an overlapping one.

Confirmed real endpoint (`v2/api/site/{site}/thread-networks`), found
alongside Matter Node while investigating UniFi Network 11. Note the API
actually returns a list of Thread *networks*, each containing its own
`border_routers` array - flattened in `get_thread_border_routers()` since
a router, not the network as a whole, is what gets tracked individually.

- **New device type: Thread Border Router** (`threadBorderRouter`,
  `type="sensor"`, deliberately read-only like Matter Node - no control
  actions). States: router name, Thread network name, IP, model,
  last-seen. On/Off reflects the router's own `fresh` flag (Online/
  Offline).
- **New trigger**: "Thread Border Router: Went Offline" - fires when a
  previously-reachable router stops being reported as fresh.
- Bulk discovery ("Discover Thread Border Routers") and a diagnostic
  dump button, same conventions as every other device type.

Also investigated alongside this (see ROADMAP.md): WAN SLAs (found, but
only returns monitoring *configuration*, not live results - not built),
and whether UniFi's newer `clients/active` endpoint should replace the
existing client data source (a separate question, not acted on here).

## [3.12.19] - Matter Node (Thread status) - UniFi Network 11+

Confirmed real v2 endpoint (`/proxy/network/v2/api/site/{site}/matter/nodes`),
found while investigating whether UniFi Network 11's PostgreSQL migration
changed anything for this plugin (it didn't - this is unrelated, a
separate new feature that happened to ship in the same release).

Deliberately narrow in scope, on purpose: a dedicated Matter/Thread
controller plugin already exists for Indigo and does the actual
device-control job properly (reading/writing a device's real clusters).
This isn't trying to compete with or duplicate that. What UniFi's own
data gives us is different and much smaller: whether its Thread border
router currently has a given device commissioned and healthy - network-
side status, not device state. The one genuine use for this is
diagnostic - a second, independent signal for telling "Thread/network
problem" apart from "device/cluster problem" when a Matter device is
acting up.

- **New device type: Matter Node** (`matterNode`, `type="sensor"`,
  deliberately read-only - no control actions at all). States: node
  name, Thread status, Thread channel, Matter controller vendor (Apple/
  Google/Amazon when UniFi reports it), the linked client's MAC
  (confirmed to match an existing client device's MAC exactly), error
  code, and last-commissioned time. `onOffState` is Healthy when status
  is COMMISSIONED, the raw status otherwise.
- **New trigger**: "Matter Node: Dropped Off Thread" - fires when a
  previously-healthy node stops reporting COMMISSIONED.
- Bulk discovery ("Discover Matter Nodes") and a diagnostic dump button,
  same conventions as every other device type. The pairing code
  (`setup_code`, confirmed present in the raw payload) is always
  redacted, even in the diagnostic dump - a log file isn't where that
  belongs regardless of debug mode.

## [3.12.18] - Plugin icon added

`Contents/Resources/icon.png` (256×256, Indigo's documented "optimal"
size for this) - an upscale of the existing plugin icon design, not a
redraw. Will now be included in the bundle going forward; the Resources
folder is no longer stripped entirely from delivered builds, just
trimmed to this one file plus anything else genuinely needed there,
rather than removed outright.

Deliberately does NOT include Ubiquiti's actual UniFi/Ubiquiti "U" logo.
Checked their own published trademark guidelines directly before doing
anything here: they explicitly prohibit placing the Ubiquiti/UniFi mark
"next to products that are not made by Ubiquiti" or in any way that
"could lead to ambiguity or misunderstanding as to Your relationship
with Ubiquiti" - exactly this situation. Indigo's own plugin guide is
more permissive in general ("we believe that the vast majority of
companies won't mind... if there is an issue it's easy for us to
remove"), but that's Indigo's risk tolerance for its own store, not
Ubiquiti's stated position as the actual rights holder - followed the
latter.

## [3.12.17] - Fixed every remaining declared-but-unwritten state found in a full audit

Ran a systematic audit for the same bug class as 3.12.11/3.12.16 (states
declared in Devices.xml that no code actually writes) across every device
type, rather than waiting for the next one to surface by accident. First
pass had real false positives (loop/variable-based writes, and one
whitespace variation, don't match a naive literal-string search) - each
finding below was confirmed by directly reading the relevant function
and, where real data was needed, checking it against a live controller
(both a wired and a wireless client, and a switch port).

- **`unifiPort`** - 12 states fixed: `portNumber`, `portIdx`, `enabled`,
  `fullDuplex`, `poeCapable`, `poeVoltage`, `poeCurrent`, `hasClient`,
  `clientMac`, `clientName`, `rxPackets`, `txPackets`. `hasClient`/
  `clientMac` come from the port's own `last_connection` object
  (confirmed real) rather than needing a separate cross-reference lookup
  against the client list; `clientName` still needs one client lookup
  for the name itself.
- **`clientDevice`** - the remaining states fixed: `oui`, `clientName`,
  `rxPackets`, `txPackets`, `connectedSince`, `lastSeenAge`, `channel`,
  `signalStrength`, `radio`, `rxRate`, `txRate`, `experience`,
  `poeAvailable`, `poeEnabled`, `poePower`, `portNumber`, `apName`.
  `oui`/`portNumber` are intentional duplicates of `manufacturer`/
  `switchPort` (same source data, kept for anyone already using the
  older state name). `rxRate`/`txRate`/`channel`/`signalStrength`/
  `radio` are wireless-only - there's no equivalent "current rate"
  concept for a wired link, only its fixed speed, which isn't the same
  thing. `experience` is written only when UniFi actually reports it -
  confirmed not every client has this.
  - **Not fixed - no real data found**: `isHome`. Checked directly
    against both a wired and wireless client; UniFi's `is_guest` is a
    different concept (guest WLAN membership) and isn't a reliable
    stand-in. Left unpopulated rather than guessed.
- **`clientDevice`'s "State Column Display" setting** - now actually
  does something: populates a `display` state with whichever value you
  pick. Can't do what it originally seemed to promise, though - Indigo's
  device list always shows a relay-type device's On/Off status in its
  State column, with no per-device override mechanism, so `display` is
  useful on Control Pages and in triggers but won't change what the
  device list itself shows. Help text and the field's own label updated
  to say so plainly rather than leave that implied incorrectly.

Also noted for the roadmap, not built here (API groundwork exists, no
device/state to expose it yet): UniFi Access policies
(`get_access_policies`), and UNAS firmware/app update checking
(`get_firmware_update_info`/`get_app_update_info`, which could become an
`updateAvailable`-style state on the Drive controller).

## [3.12.16] - Real PoE control from a client device, not just block/unblock

3.12.15 removed a dead `controlMode` config field that *claimed* On/Off
would control PoE but never actually did. Turns out that was genuinely
wanted, just never built - this version builds it for real.

- **Control Mode is back**, properly wired up this time, with three real
  options: **PoE Control** (On/Off toggles power), **PoE Reboot** (Off
  power-cycles), and **Block/Unblock** (the previous network-access
  behavior, still available for anyone who wants it specifically).
  Defaults to PoE Control.
- **Dynamic port lookup**: PoE/Reboot modes fetch the client's current
  switch/port fresh at the moment of the action (`is_wired`/`sw_mac`/
  `sw_port`, all confirmed real fields) rather than requiring a separate
  fixed Port device - if a client moves to a different switch or port,
  this follows it automatically.
- **WiFi clients still can't use PoE/Reboot mode** (there's no port to
  control) - same refusal as 3.12.15, now phrased around "no port" rather
  than "block is risky," plus pointed at Block/Unblock mode as an
  alternative for that specific case.
- **Fixed four declared-but-never-written states** found while building
  this: `connectionType`, `switchMac`, `switchPort`, `switchName` were
  always blank for every client device, wired or not - same bug class as
  the Controller device's stats fixed in 3.12.11. Now populated from the
  same fresh per-action lookup described above.
- **`onOffState`'s meaning now matches whatever Control Mode is set to**:
  PoE Control/Reboot show the port's actual current PoE status ("PoE On"/
  "PoE Off"/"Not Wired"), Block/Unblock shows the original "Connected"/
  "Blocked"/"Offline" - same branching convention `unifiPort` already
  uses for its own control mode.

## [3.12.15] - Client devices no longer block/unblock WiFi clients via On/Off, and a stale config field is gone

User noticed that toggling a WiFi client device Off results in it showing
"Blocked" - correct, but concerning: On/Off here has always meant Block/
Unblock at the network level, which is a far bigger, more persistent
action than a toggle implies, and easy to trigger by accident with no
equivalent of a wired client's own PoE port toggle to reach for instead.

- **On/Off is now refused entirely for WiFi clients** - logs a clear
  explanation and changes nothing, rather than silently banning a device
  from the network on a misclick. Wired clients are unaffected: On/Off
  still blocks/unblocks them, same as before.
- The dedicated **Block Client**/**Unblock Client** actions (deviceFilter
  clientDevice - these already existed) are the way to do this
  intentionally for any client, wired or wireless, and are what the new
  error message points to.
- **Found and removed a genuinely stale config field while investigating**:
  `clientDevice`'s own config dialog had a "PoE Control Options" section
  (a `controlMode` menu, "PoE Control"/"PoE Reboot") with help text
  claiming On/Off would control PoE on a wired port. Checked every single
  reference to `controlMode` in the codebase - all five are exclusively
  for the separate `unifiPort` device; none were ever read for
  `clientDevice`. This looks like a copy-paste leftover from `unifiPort`'s
  own config that was never wired up or removed - PoE control for a
  client's connected port was never actually implemented, only promised
  by UI text that didn't match the code. Removed the dead field and
  replaced the help text with an accurate description of what On/Off
  actually does now.

## [3.12.14] - Fixed NameNotUniqueError during bulk client discovery

User hit `NameNotUniqueError` running Create All Clients. Root cause:
`_create_or_skip`'s dedup check matches by prop (e.g. `clientMac`), not by
name, so two different clients with no UniFi-assigned name both fall back
to the same computed name (name → hostname → MAC vendor/OUI, e.g. "Apple,
Inc.") - common whenever more than one of the same device type is on the
network. Indigo requires device names to be unique across the entire
install, so the second create call failed outright, which previously
aborted the whole remaining batch since nothing caught it.

Fixed at the one shared creation point every device type in this plugin
already goes through, so every discovery flow benefits, not just clients:

- **Auto-disambiguation**: a name collision now appends " 2", " 3", etc.
  until a free name is found, rather than failing.
- **Per-item resilience**: `_create_or_skip` no longer lets any creation
  failure propagate - it's logged and treated like "already exists" (skip
  and continue), so one bad item can no longer abort an entire bulk-
  discovery run.

## [3.12.13] - Auto-create client devices on connect

Client device creation was previously action-only (Create All Clients /
Create Unknown Clients, run manually or via an Indigo Schedule). Added a
genuinely automatic path: a new Controller option creates a device the
moment UniFi's own WebSocket reports a brand-new client connecting, no
scheduled action needed.

- **"Auto-create on connect"** (off by default) - new checkbox on the
  Controller device. Hooks the existing `sta:connect` WebSocket message
  specifically (not `sta:sync`, which also fires for every already-known
  client on reconnect, and not `sta:disconnect`) - the one message type
  that actually means "this is new."
- **"Skip randomised/private MACs"** (on by default once auto-create is
  enabled) - reuses the exact same MAC-randomisation detection the Purge
  Randomised Clients action already uses (the standard U/L-bit check on
  the first octet), so a phone or other device that rotates its MAC for
  privacy doesn't generate an endless stream of new "client" devices.
- Respects the same deleted-clients list the manual discovery actions
  already use - deleting an auto-created device doesn't bring it
  straight back on its next connect.
- The `sta:connect` payload itself can be partial, so a newly auto-
  created device is immediately followed by a full state refresh (same
  mechanism already used for keeping existing client devices current),
  rather than waiting for the next periodic refresh to fill in IP
  address, connected AP/switch, etc.
- Refactored the actual device-creation step (name/MAC/props, the
  `_create_or_skip` call) into one shared helper used by both the manual
  bulk-discovery actions and this new automatic path, so both stay
  identical rather than risking drift between two copies of the same
  logic.

## [3.12.12] - Package Camera rebuilt for genuine structural parity with its parent

User pointed out Package Camera looked inconsistent with the rest of the
plugin - correctly: it was `type="relay"` with a minimal 2-state list,
while every other camera device is `type="sensor"` with a rich one, and
critically, the parent camera itself controls RTSP via dedicated actions,
not an on/off toggle - the 3.12.9 design didn't even match its own
parent's convention, let alone "same structure."

Rebuilt properly rather than patched:

- **`protectPackageCamera` is now `type="sensor"`** with the exact same
  38-state structure as `protectCamera` (motion/person/vehicle/package/
  audio detection, connection/event-feed health, doorbell, recording/IR/
  video/HDR mode, mic volume, status light, RTSP URLs, firmware/model/
  network info), plus its own `rtspUrlPackage`. Genuinely reasonable to
  mirror all of it: this is the same camera object in Protect's own data
  model, not separate hardware.
- Every mirrored state is kept in sync from the parent both on refresh
  (`_update_packagecam_states` now copies the parent device's current
  states directly, no separate API calls needed for any of it except the
  RTSP check) and **immediately** via events - the WS handlers mirror
  motion/detection/audio/doorbell updates onto a linked Package Camera
  device the moment they update the parent, including the private-WS fast
  motion path, not just the official one.
- **RTSP control moved to dedicated actions** ("Enable/Disable RTSP
  Streaming"), matching the parent camera's own convention instead of a
  relay on/off - `onOffState` now mirrors the parent's motion-based
  Detected/Clear instead, consistent with every other camera-type device.
- **Completed the parent camera's own package-quality support while in
  there**: `protectCamera` gets the `rtspUrlPackage` state and an
  `enablePackage` checkbox it was missing since 3.12.8 (the backend
  already half-read this prop but never had anywhere to put the result).
  Enabling/disabling package streaming from either the parent or the
  Package Camera device keeps both in sync immediately.

## [3.12.11] - Fixed the Controller device's own stats - most were never actually wired up

User reported `cameraCount`/`apCount`/`switchCount`/`gatewayCount`/
`networkDeviceCount` all showing 0 despite having 10 cameras and 8 network
devices, plus `protectVersion: Unknown` and `storageTotal`/`storageUsed`
both 0. Checked `_update_controller_states` directly rather than guess:
the counts were never written by any code at all (not a wrong field name
- genuinely never implemented), and protectVersion/storage always read
`nvr.get("version"/...)` from the *official* NVR object, which (confirmed
directly against the local spec copy, and again live) has only `id`/
`modelKey`/`name`/`doorbellSettings` - no version, no storage, nothing
else. All fixed now, each from a confirmed-real source:

- **Counts**: computed from devices this plugin already tracks in memory
  - no extra API calls. Network device type codes confirmed directly
  against a live controller: `usw`=switch, `uap`=access point,
  `udm`=gateway/console, `umbb`=5G/mobile-broadband gateway.
  `gatewayCount` also includes `ugw`/`uxg` (older USG and newer UXG
  gateway families) as well-established Ubiquiti naming, though only
  `udm` has actually been confirmed on real hardware so far.
- **protectVersion/storageTotal/storageUsed**: confirmed legacy-bootstrap-
  only, sourced from `bootstrap.nvr.version` and `bootstrap.nvr.
  storageStats.recordingSpace.{total,used}` (converted to GB to match
  what the declared states are actually labelled as - this API returns
  raw bytes).
- **cpuUsage/memoryUsage/uptime**: checked thoroughly for an NVR-specific
  source and there isn't one, in either the official object or the full
  legacy bootstrap one - Protect runs on the same physical console as the
  gateway, not separate hardware, so these now mirror whatever that
  gateway's own networkDevice already reports instead.

Worth knowing, found while checking storage data on a live controller:
Protect recording storage utilization was at 99.74% at the time. Not
something this plugin flags or alerts on (no change made here) - just
passing along since it came up directly while confirming this fix.

## [3.12.10] - Package Camera discovery folded into regular camera discovery

3.12.9 shipped Package Camera discovery as its own standalone Action Group
action. Moved into `createCameraDevices` instead, at the user's request -
more consistent with how every other device type already works here (a
config-dialog button on the Controller, not a separate action), since
this is genuinely "the cameras discovery flow" regardless of which
specific button or action triggers it. The existing "Discover and Create
Cameras" button and the "Discover Camera Devices" Action Group action
both already called this same function, so both now pick up package
cameras automatically with no new UI needed. Runs for already-existing
camera devices too, not just newly-created ones, so re-running discovery
after upgrading picks up package cameras for cameras you created before
this feature existed. The standalone "Discover Package Cameras" action
from 3.12.9 is removed.

## [3.12.9] - Package Camera support (linked device)

Some doorbell cameras (confirmed: UVC G6 Entry) have a second, downward-
facing "package" lens alongside their main view. Checked thoroughly before
building anything: the official camera schema and its featureFlags have
nothing package-related at all, but it's real and reachable two ways,
checked directly against a live controller:

- **Officially**: the RTSP streaming endpoint's own `channelQuality` enum
  is `high`/`medium`/`low`/`package` - this is the exact same
  `/v1/cameras/{id}/rtsps-stream` mechanism protectCamera's existing
  Enable/Disable RTSP Streaming actions already use, just a quality value
  that was missing from the checkboxes. The backend already half-
  supported this (an unused `enablePackage` prop was already being read).
- **Which cameras have one**: `hasPackageCamera` (plus two package-zone
  feature flags) - legacy-bootstrap-only, confirmed against a live
  doorbell's real payload, not in the official schema.

Built as its own linked device type (`protectPackageCamera`), not a 4th
checkbox on the existing camera - deliberately chosen over the simpler
option, since a package lens is conceptually a different camera even
though it lives on the same API object as its parent. Links to an
existing protectCamera device via a parent picker, which filters to
cameras confirmed to have a package lens when legacy data is available
and falls back to listing every camera otherwise. On/Off enables/disables
RTSP streaming for the package lens specifically, reusing the existing
RTSP methods rather than duplicating them. Bulk discovery only
auto-creates where `hasPackageCamera` can actually be confirmed (legacy
credentials configured) - without that, create one manually instead.

Also: renamed `get_alarm_debug_dump()` to the more accurate
`get_bootstrap_raw()` (it was never specific to Alarm Manager, just named
that way since that's the first thing that used it) - kept the old name
as a thin alias so nothing already calling it breaks.

## [3.12.8] - Eight improvements found by comparing notes with another UniFi Indigo plugin

A friend's separate, independently-written UniFi Protect plugin for
Indigo turned out to be an excellent source of ideas worth comparing
against - not by copying its code, but by checking each idea against our
own data/spec and building it our own way where it held up. Everything
below was verified against our own local copy of Ubiquiti's official
spec and/or a live controller before being built, same discipline as
everywhere else in this project.

- **Audio detection** - smoke alarm, CO alarm, siren, baby crying,
  speech, barking, burglar alarm, car horn, and glass break, all via
  whatever microphone the camera already has - no dedicated smoke/CO
  sensor hardware needed. Confirmed official event (`smartAudioDetect`)
  and its full `smartDetectTypes` enum, checked directly against our own
  spec copy rather than taken on faith. New states and Indigo triggers on
  protectCamera, handled with the same dedup/is-active pattern already
  used for motion and person/vehicle/package detection - deliberately
  NOT folded into onOffState/motionDetected, since a camera picking up a
  sound is a different claim than the camera seeing motion.
- **"Set Smart Detection Types" extended to cover audio types too** -
  without this, the audio detection above would never actually fire:
  Protect only reports audio event types a camera's own
  `smartDetectSettings.audioTypes` has been configured to listen for, and
  the action previously only ever read-and-passed-through that field,
  never let the user set it.
- **Event feed health gating** - new `eventFeedLive` state per camera,
  checked every 5-second poll tick (cheap - just reads whether the
  socket's own `.connected` flag, not a network call). The problem this
  solves: Indigo booleans have no "unknown" value, so if the Protect
  event socket drops, every live-event-driven state (motion, person/
  vehicle/package, all the new audio ones) would otherwise just freeze at
  its last value - looking identical to "nothing is happening" to any
  automation watching it. Now the moment the feed actually goes down,
  every one of those states gets explicitly forced to False and
  `eventFeedLive` goes False too, so "the feed is down" and "genuinely
  quiet" are distinguishable.
- **Alarm Manager's `armMode` field confirmed real** - checked directly
  against a live controller: `bootstrap.nvr.armMode` really exists
  (`{"status": "disabled", "armedAt": null, "breachDetectedAt": null,
  "breachEventCount": 0, ...}`). `get_alarm_state()` now uses this as its
  primary, trusted source instead of guessing across several possible
  locations. Honest about its limit: it confirms overall armed/disarmed
  reliably, but has no field identifying *which* arm profile is active,
  so that part of the experimental feature still falls back to the
  older guess-based matching.
- **Capability-checking before writes** - `actionSetStatusLight` now
  checks the confirmed `hasLedStatus` feature flag before sending
  anything, rather than letting the controller reject (or silently
  ignore) a command for hardware that doesn't have the feature.
- **Three new camera actions**, all confirmed-writable official fields:
  Set HDR Mode (auto/on/off, capability-checked against `hasHdr`), Set
  Microphone Volume (0-100, capability-checked against `hasMic`), and Set
  Video Mode - this last one's dropdown is populated live from each
  specific camera's own reported `featureFlags.videoModes` where that
  camera is already cached, rather than a static list regardless of
  hardware; falls back to the full confirmed spec enum marked
  "(unverified)" for a camera not yet cached, same discipline as every
  other "no real data yet" situation in this project. New `videoMode`/
  `hdrType`/`micVolume` states read these back from the real camera
  object.
- **Configurable primary-state override for Protect sensors** - the
  automatic mount-type detection added in 3.11.0 (door/window/garage →
  Open/Closed, leak → Wet/Dry, general-purpose → Motion) stays the
  default ("Auto"), but can now be pinned explicitly to Open/Closed,
  Motion, Leak, or Alarm for a sensor used for something its mount type
  alone doesn't capture.
- **Trigger Alarm Manager Webhook** - a new plugin-level action
  (confirmed official endpoint, `POST .../alarm-manager/webhook/{id}`,
  no request body). Deliberately separate from the experimental Alarm
  Profile arm/disarm elsewhere in this plugin: it doesn't arm or disarm
  anything, it only fires whatever alarm action is already configured in
  Protect for a given webhook trigger ID - genuinely official rather than
  reverse-engineered. Supports Indigo variable substitution for the
  trigger ID.

Checked and found to already be covered, so not duplicated: an explicit
"delete stream URLs" action - `actionDisableRtspStreaming` already does
exactly that.

## [3.12.7] - "Dump Device Payload to Log" now on every device type

Closed the last consistency gap: `protectSensor` and `unifiPort` now have
the same config-dialog diagnostic button every other device type already
had. `dumpSensorPayload` is a direct per-sensor GET, same pattern as the
door/policy/route diagnostics. `dumpPortPayload` is slightly different
under the hood since a port has no standalone GET of its own - it reads
the matching entry off the parent switch's `port_table`, the same lookup
`_update_port_states` already does for regular refreshes, so the dump
reflects exactly what the state-refresh code actually sees.

No functional changes elsewhere - purely closing out the diagnostic
coverage gap noted after 3.12.6.

## [3.12.6] - Alarm Manager arm/disarm (EXPERIMENTAL, UNVERIFIED)

Built at the user's explicit request despite having no Alarm Manager
hardware to verify against - confirmed this directly first by checking
the user's own real bootstrap payload (read-only): `hubs`, `sirens`,
`fobs`, `relays`, `locks` are all empty, meaning Global mode isn't even
active. Everything here is based on two independent community sources
(a forum script, a recent HACS project built specifically for this), not
Ubiquiti's own documented API - re-checked the local Protect OpenAPI spec
directly and confirmed it still has nothing for this.

- **New device type: Alarm Profile** (`alarmProfile`, relay-type - one
  device per arm profile, On arms to it, Off disarms). Confirmed real
  endpoint shape: `POST /proxy/protect/api/arm/enable` and `.../disable`,
  both taking `{"armProfileId": ...}`.
- `get_alarm_profiles()`/`get_alarm_state()` check every plausible
  location in the bootstrap payload (top-level, under `nvr`, under a hub
  entry; several key-name variants each) rather than assuming one, and
  degrade to "found nothing" rather than guess wrong silently.
- Auth failures (401/403) get a specific error message pointing at the
  one confirmed real requirement: the configured Protect account must be
  Super Admin with MFA disabled - no lesser role is reported to work.
  This is a genuine security trade-off, stated plainly in the device's
  own config instructions, not just buried in code comments.
- **"Dump Device Payload to Log"**, the most important piece of this
  release: deliberately dumps more than what the extraction functions
  currently look for - every bootstrap top-level key (type/count), full
  content of anything plausibly alarm-related or tied to the hardware
  categories Alarm Manager's Global mode depends on, plus what the
  extraction functions currently pull from all of that. This is how a
  real user's bug report actually becomes fixable, rather than another
  round of guessing.
- Bulk discovery ("Discover Alarm Profiles") alongside manual single-
  device creation.

Deliberately NOT built: the WS-based instant-update path a community
source mentions (this plugin's existing Protect WS handling doesn't know
what message type to listen for, and guessing one felt like one guess
too many here), siren/output-channel control, and arm-profile CRUD -
all would compound an already entirely-unverified feature. Full
reasoning and what's confirmed vs. guessed in ROADMAP.md.

## [3.12.5] - Port Forwarding and WLAN management

Two more of the six originally-planned classic-REST/v2 features, both
confirmed against a live controller first.

- **New device type: Port Forward** (`portForward`, relay-type - on/off =
  enabled/disabled). Config picks the rule by name from a live dropdown.
  States: forwardName, destinationIP, destinationPort, forwardPort,
  protocol, status.
- **New device type: WLAN** (`wlanDevice`, relay-type - same convention).
  Enable/disable an SSID from its dropdown; a new "Change WLAN Password"
  action handles the passphrase separately. The new password is never
  logged on success or failure, the config field is marked secure, and
  the diagnostic dump redacts the password field even with debug logging
  on.
- Both get bulk-discovery actions ("Discover Port Forwards"/"Discover
  WLANs") and a "Dump Device Payload to Log" button, same pattern as
  every other device type.
- Both reuse the existing legacy cookie/CSRF session - classic REST, same
  auth already in place, no new credentials.

**Also investigated, not built**: DPI restrictions may have the same
"migrated to the newer Object system" situation as Traffic Rules -
`dpigroup` has real entries but `dpiapp` (the actual per-app rules) came
back completely empty, mirroring what was seen with `trafficrules`
before concluding that one was likely vestigial. Didn't build from zero
real examples - flagged in ROADMAP.md for a proper check next time.
Guest vouchers also not built - the list endpoint being empty doesn't
mean anything (vouchers are ephemeral by design), but the *create*
command's shape still isn't confirmed against a real payload.
VLAN/network read-only listing has a confirmed field shape from this
same session but isn't built as its own device type yet - next up.

## [3.12.4] - Traffic Rules investigated properly - and probably won't be built

No code changes - documentation only, recording a real investigation so
it isn't repeated from scratch later. With explicit go-ahead, created a
temporary test object through the Network UI to see what it actually
generates, then deleted it. Findings: the newer "Object Oriented
Networking" UI writes to `firewall-policies`, not `trafficrules` - and
this controller's unified Policy Table (which lists every policy type
that exists on this firmware: ACL Rules, DNS Records, Firewall, NAT
Rules, Policy-Based Routes, Port Forwarding, QoS Rules, Static Routes) has
no "Traffic Rules" category at all. Combined with the endpoint being live
but permanently empty with no UI path found to populate it, this looks
like a legacy/vestigial concept on current UDM-Pro-class, zone-based-
firewall hardware - likely still real on older USG-class "classic"
firewall-mode hardware, which this user doesn't have. What a traffic rule
would mean here is already covered by Firewall Policies and Traffic
Routes (3.12.1). Full reasoning in ROADMAP.md.

## [3.12.3] - Bulk discovery for Firewall Policies and Traffic Routes

New Action Group actions, same pattern as "Discover Network Devices":
"Discover Firewall Policies" (creates a device for every custom/non-
predefined policy) and "Discover Traffic Routes" (every route). Safe to
re-run - already-created devices are matched by policyId/routeId and
skipped, not duplicated (added both as new dedup keys in
`_create_or_skip`, alongside the existing cameraId/doorId/deviceMac etc.).
Manual single-device creation via the dropdown picker (3.12.1) still
works as before for anyone who'd rather add them one at a time.

## [3.12.2] - Fixed a plugin-breaking typo in 3.12.1 (wouldn't start at all)

Both new device types in 3.12.1 had `<n>` instead of the required
`<Name>` in Devices.xml - my own error writing those two blocks, confirmed
directly against the raw file: every other device in Devices.xml already
had the correct tag, these two were the only ones wrong. Indigo refused to
start the plugin at all ("required XML element <Name> is missing"). The
generic XML validation this project has used all session (just checking
the file parses as well-formed XML) doesn't catch a wrong-but-valid tag
name like this - it was structurally fine XML, just not what Indigo's
schema expects. Added a stricter check for this specifically (every
`<Device>` has a real, non-empty `<Name>` child) to the validation used
before packaging, so this exact mistake gets caught here before reaching
the user, not after a failed plugin start.

## [3.12.1] - Firewall Policies and Traffic Routes (v2 API)

First of the six long-planned v2/classic-REST network features (see
ROADMAP.md's "Buildable now" list). Confirmed everything below against
the user's own live controller via a browser session with an
authenticated cookie (not from documentation alone): real endpoint paths,
real field shapes, and a real finding that the write path requires the
full record body, not a partial update (confirmed via a real bug report
from a different open-source project that hit validation failures with
partial PUTs).

- **New device type: Firewall Policy** (`firewallPolicy`, relay-type -
  on/off = enabled/disabled). Config picks the policy by name from a live
  dropdown, filtered to exclude Ubiquiti's dozens of built-in predefined
  policies - only user-created ones are listed, since those are the ones
  worth toggling from automation (e.g. a "Block Internet" policy for
  specific client MACs). States: policyName, action (Allow/Block/Reject),
  hits, lastHit, status.
- **New device type: Traffic Route** (`trafficRoute`, relay-type - same
  on/off convention). Policy-based routing - e.g. routing specific
  domains/IPs/clients via a VPN gateway, with an optional kill switch.
  States: routeDescription, matchingTarget (Domain/Internet/IP), 
  killSwitchEnabled, status.
- Both reuse the existing legacy cookie/CSRF session (`_legacy_request`)
  against the v2 API's different base path and response shape (a plain
  array, not the legacy `{"data": [...]}` envelope) - no new credentials
  or auth mechanism needed.
- Both get a "Dump Device Payload to Log" config-dialog button, same
  pattern as every other device type that has one.

**Traffic Rules (the third v2 feature) deliberately not built yet**: the
endpoint is live and reachable on the user's controller, but currently has
zero configured rules, so there's no real payload to confirm its exact
shape against - same discipline as everywhere else in this project.
Revisit once either the user has a real example or a test rule is
created and confirmed with their permission first (this would modify
live firewall configuration, even temporarily, so it isn't done
unprompted). Port forwarding, WLAN management, VLAN read, DPI
restrictions, and guest vouchers (the three classic-REST items) are still
fully unbuilt - next up per the agreed one-at-a-time order.

## [3.12.0] - Door auto-relock, real Lock support, leave-unlocked mode

A momentary unlock (3.11.9) was staying unlocked indefinitely - there's no
built-in auto-relock from UniFi's side at all on this door; the plugin
has to drive it. Also confirmed (via a working openHAB UniFi Access
binding, cross-checked against the one official example) the full set of
valid `lock_rule` values: `keep_lock`, `keep_unlock`, `custom`, `lock_now`,
`lock_early` - this unlocks everything below.

- **Auto-relock timer**: a momentary unlock now re-locks itself
  (`lock_rule` type `lock_now`) after 10s if the door is never opened
  (covers doors with no position sensor, `doorState: none`, same as this
  user's Front Door), or waits for the door to physically close again if
  it is opened (the hardware re-locks itself once closed - this just
  stops tracking once that's observed, no redundant API call). Runs on
  every 5s poll tick, independent of the stats/sanity intervals.
- **Lock now actually does something**: cancels any active unlock/leave-
  unlocked rule and locks immediately (`lock_rule` type `lock_now`) -
  previously a no-op pending confirming the real API (see 3.11.9).
- **New `unlockMode` config option** (momentary / leave unlocked):
  controls what the device's own Unlock button does. "Leave unlocked"
  uses the confirmed-real `keep_unlock` rule and never starts the
  auto-relock timer, by design - it's supposed to stay unlocked until
  explicitly locked.
- **Three standalone Action Group actions**, available regardless of the
  device's own unlockMode setting: "Unlock Door (Momentary)" (existing
  action, renamed, now also starts the relock timer), "Unlock Door (Leave
  Unlocked)" (new), "Lock Door" (new).

**lastAccessUser/lastAccessTime**: confirmed these have no code writing to
them at all - not a bug in the usual sense, just never implemented.
Community sources disagree on whether actor/timestamp data for this is
available over WebSocket or requires a webhook receiver (a materially
bigger undertaking - an HTTP listener registered with the controller, not
just reading an existing connection) - added a debug-mode raw-event dump
to `_on_access_ws` to determine this directly against the user's own
controller before building either way. See ROADMAP.md.

## [3.11.9] - Fixed the real cause of "Unlock does nothing": wrong endpoint entirely

3.11.8 fixed the Lock/Unlock *action routing* (Indigo sending Lock/Unlock
as distinct values from TurnOn/TurnOff), but unlock still failed in
practice: `unlock_door()` was calling
`/api/v1/developer/doors/{id}/unlocking_rule`, which doesn't exist on the
real API at all - confirmed via the official UniFi Access OpenAPI docs
(unifi-access-api-openapi.pages.dev), which is also why it 404'd
("resource not found") rather than failing on auth or permissions. Fixed
to the real endpoint, `PUT .../doors/{id}/unlock`, with the actual
documented request body (`actor_name: "Indigo"`, so remote unlocks are
attributable in UniFi's own access history, rather than the old made-up
`{"type": "custom", "interval": 5}` body that belonged to neither the old
nor the new path).

Also confirmed (same source) that an explicit Lock command may genuinely
be possible via a separate real endpoint (`lock_rule`), not just "the door
re-locks on its own" as previously assumed - not implemented yet pending
confirming the full set of valid values it accepts. See ROADMAP.md.

## [3.11.8] - Access door Lock/Unlock buttons actually work now

Two real, confirmed bugs, both from the same root cause:

1. **Lock/Unlock buttons did nothing.** Confirmed via Indigo's own
   official action-class documentation: `indigo.kDeviceAction.Lock` and
   `.Unlock` are distinct enum values, separate from `TurnOn`/`TurnOff`/
   `Toggle` (each other's "complementary action", per Indigo's own docs) -
   sent instead of TurnOn/TurnOff for IsLockSubType devices. The shared
   `actionControlDevice` handler never checked for these at all, so
   clicking Lock or Unlock matched nothing, `target` stayed `None`, and
   the function returned immediately - confirmed, not guessed, before
   fixing.
2. **Icon showed "Unlocked" while text correctly showed "Locked".**
   Confirmed from the onOffState boolean actually used (3.9.3 set it to
   `not is_locked` - "on" = unlocked) against the icon Indigo actually
   displayed for that value - Indigo's own IsLockSubType icon convention
   is onState=True → Locked, the opposite of what 3.9.3 used. Flipped to
   `value: is_locked`.

Both fixed together: `is_on()` in `actionControlDevice` now recognises
Lock (→ True) and Unlock (→ False), matching the corrected onOffState
convention, and the accessDoor branch now unlocks on `target=False`
(covers Unlock and a plain TurnOff should Indigo ever send that too)
instead of the old `target=True`.

Also added "Dump Device Payload to Log" to accessDoor's config dialog
(same pattern as networkDevice/clientDevice, 3.11.3-3.11.5) - directly
useful for confirming this fix, and for any door issue going forward.
Also corrected the device's instructions text, which still said "Use the
On/Off buttons."

## [3.11.7] - networkDevice onOffState now means online/offline, not enabled/disabled

Reconsidered from 3.11.0: prompted by the UDM Pro case (reported
disabled=true while fully online and passing traffic, cause never
confirmed), connectivity is the more generally useful thing to see at a
glance for a network device than an admin-enabled flag whose meaning
isn't even reliable for every device class. onOffState now reflects
isConnected ("Online"/"Offline"); the separate `disabled` state is
unchanged and still tracks the raw admin-enabled flag for anyone who
wants it specifically. `actionToggleDevice` already read `disabled`
directly rather than onOffState, so this doesn't affect enable/disable
actions - checked before making the change, not after.

**Worth knowing if you have existing triggers**: anything set up against
this device's generic on/off (Indigo's built-in "turns on"/"turns off"
trigger, not the plugin's own "Device Online"/"Device Offline" custom
trigger, which already existed separately and is unaffected) will now
fire on connectivity changes instead of admin-enable/disable changes.

## [3.11.6] - 5G/LTE gateway support, plus a real onOffState bug fix

**5G gateway (U5G Backup) states added**, built entirely from a real
payload - closes out a roadmap item open since the original `aiounifi`
research. Confirmed `type="umbb"`, not `ucg`/`uxg` as speculated. New
cellular states on networkDevice (populated only when `device_type ==
"umbb"`): cellularMode/State, cellularHasCarrier/CarrierName/
NetworkOperator, cellularRAT, cellularSignalPercent/RSRP/RSRQ/RSSI/SNR,
cellularRoaming, cellularDataRxMB/TxMB (converted from the payload's
string byte counts), cellularDataLimited/Warning, cellularRejectReason.

**Also found and fixed**: three device types (protectCamera, networkDevice,
protectSensor) had an illegal explicit `<State id="onOffState">`
redeclaration in Devices.xml - onOffState is a native state for relay/
sensor base types and Indigo rejects redeclaring it ("illegal state
key... native state keys cannot be overridden"), silently falling back to
its own definition and discarding the custom trigger/control-page labels
that redeclaration specified. Likely long-standing (predates this
session) and functionally harmless in practice - Indigo's fallback kept
onOffState/uiValue writes working regardless - but alarming-looking in the
log and worth being correct regardless. All three redeclarations removed.

## [3.11.5] - Dump Device Payload moved into the device's own config dialog

networkDevice and clientDevice's "Dump Device Payload to Log" (3.11.3/
3.11.4) moved from an Action Group action to a button in the device's own
config dialog, at the user's request - makes more sense there than needing
a separate Action Group for a one-off diagnostic. Same underlying logic,
just invoked differently (`dumpNetworkDevicePayload`/`dumpClientPayload`,
now `(valuesDict, typeId, devId)` signature, same convention as
`createPortDevices`/`testFanControl`). protectCamera's version stays as an
Action Group action, unchanged.

## [3.11.4] - "Dump Device Payload to Log" extended to clientDevice

Same diagnostic action as 3.11.3's networkDevice version, now also on
client devices.

## [3.11.3] - On-demand "Dump Device Payload to Log" action for network devices

User's suggestion, and a better one than 3.11.2's debug-mode dump: a
standing action, same pattern as the existing camera payload diagnostic -
logs a device's full current payload at info level immediately, no debug
mode or plugin restart needed. Useful generally for any networkDevice
whose states look wrong/blank, not just the 5G gateway it was originally
needed for.

Also: talkback (two-way audio) has been dropped from the roadmap - turns
out it's already working via a separate project (HomeKitLink-Siri +
HomeKit's own native camera audio), unrelated to anything built or planned
here. See ROADMAP.md for the full note.

## [3.11.2] - Network device payload diagnostic (5G gateway support pending real data)

The roadmap has flagged the U5G/5G gateway as "needs real hardware" since
the original `aiounifi` research - cellular-specific fields (signal
strength, carrier, data usage) aren't in any reference checked. User now
has one (U5G Backup). Added a debug-mode raw payload dump to the existing
generic network device state update, matching the diagnostic pattern used
for cameras/doors/fan control all session. Dumps every network device
(not just the gateway) since we don't yet know what `type` string Ubiquiti
uses for it to filter on specifically. No functional change - purely
diagnostic, pending what the dump actually shows.

## [3.11.1] - protectCamera gets the same Detected/Clear treatment

Requested as a follow-up to 3.11.0 - camera `onOffState` now shows
"Detected"/"Clear" instead of generic on/off, matching the general-purpose
Protect sensor convention, since cameras are being used here as motion
sensors. Fixed in both places that write it: the official events WS
handler and the private fast-path handler (3.9.0), so it's consistent
regardless of which one is actively driving a given camera's motion state.

One pre-existing edge case worth knowing about, not changed here: a
freshly linked camera has no onOffState write at all until its first real
motion event, so it'll show Indigo's own blank default until then rather
than "Clear" - same as before this fix, just noting it.

## [3.11.0] - Meaningful on/off text across the board, not just Access doors

Follow-up to the Locked/Unlocked fix: audited every other device type
showing generic on/off to find what each one's boolean actually represents
in code, then gave each the same `uiValue` treatment rather than leaving
them all meaningless by default.

- **networkDevice** (switches/APs/gateway): `onOffState` was always tied
  to admin-disabled state, not online/offline (that's `status`, separate
  and unaffected). Now shows "Enabled"/"Disabled".
- **clientDevice**: was `connected AND not blocked` collapsed into one
  on/off. Now distinguishes "Blocked" from "Offline" from "Connected" -
  two different reasons to be "off" that a bare on/off couldn't tell apart.
- **unifiPort**: already had two different control modes (PoE vs. link-
  state) driving the same boolean depending on a per-port setting. Now
  shows "PoE On"/"PoE Off" or "Link Up"/"Link Down" - whichever this
  specific port is actually configured for, not a generic on/off that
  doesn't say which.
- **protectSensor**: was always tied to motion, even for pure door/window/
  garage contact sensors with no motion component - meaning some sensors
  would've sat at "Clear" forever, never reflecting what they actually
  monitor. Confirmed the real `sensorMountType` enum against the official
  schema (`door`/`window`/`garage`/`leak`/`none`) rather than guessing, and
  made both the underlying value and its text match what each sensor
  actually is: door/window/garage → Open/Closed (from `isOpened`), leak →
  Wet/Dry (from `alarmActive`, the only "triggered" signal available for
  these), general-purpose (`none`) → Detected/Clear (from `motionDetected`,
  matching the DSC Alarm plugin's convention).

protectCamera (motion → Detected/Clear) deliberately left as-is for now -
lower priority, can revisit later.

## [3.10.3] - Individual per-fan RPM states

3.10.2 collapsed all fan tachometer readings into one `fanRPM` summary
(fastest fan) without surfacing that as a deliberate trade-off - asked
directly why 2+ real readings weren't all shown. Added `fan1RPM`..`fan4RPM`
alongside the existing `fanRPM` summary, each written only when hwmon
actually reports that fan (an unpopulated header on a given board just
keeps Indigo's own unwritten-state default rather than this asserting a
reading for hardware that isn't there).

## [3.10.2] - fanRPM now reads real hardware data, plus a deployment-detection bug found along the way

**fanRPM**: the 3.10.1 diagnostic confirmed `/sys/class/hwmon/hwmon0/fan1_input`
and `fan2_input` return real, plausible RPM values on this hardware (fan3/
fan4 read 0 - almost certainly unpopulated headers on this board, not a
read failure, since the files exist and return a valid number). `fanRPM`
now reads these via the same SSH access already used for fan control,
reporting the fastest-spinning fan as the single representative figure.
Only attempted when SSH fan control is confirmed deployed; falls back to
the REST field (which has no RPM data at all, confirmed earlier) otherwise.

**Found while investigating this - a real, independent bug**: the
diagnostic also showed `indigo_fan_control.service` crash-looping on the
user's UNAS (restart counter climbing every ~10s, `/usr/local/sbin/
indigo_fan_control.sh: No such file or directory`). `is_deployed()` was
only checking for the marker file and the systemd *unit* file, never the
actual script the service tries to execute - so if the script alone ever
goes missing while the marker and unit file are untouched, every check
(including the periodic one that's supposed to catch exactly this) kept
reporting "deployed" and nothing flagged the problem. `is_deployed()` now
also checks for the script file itself.

This is a detection fix, not an automatic repair - it stops the plugin
from wrongly trusting a non-functional SSH path (mode-setting and the
previously-wrong RPM source), but **does not by itself redeploy the
missing script or stop the crash loop**. If you're seeing this, click
"Install/Update Fan Control on UNAS" on the Drive controller device to
fix it directly - don't wait for a background check to do it for you,
since none currently does.

## [3.10.1] - fanRPM diagnostic (no fix yet, pending real hardware data)

fanRPM always reads 0 because the fan-control REST payload only ever
contained `availableProfiles`/`currentProfile` (confirmed against a real
payload back when the Drive API was first built) - there's no RPM field in
it to read. Rather than guess at a different field name (the mistake this
whole session has been about avoiding), checked whether the SSH access
already deployed for fan control might expose real tachometer data
instead: standard Linux hwmon convention pairs a `pwmN` (write, controls
speed - already read by the existing fan diagnostic) with a `fanN_input`
(read, actual measured RPM) in the same hwmon directory, but this is
driver/board-specific and needs confirming against the real hardware
before building anything.

Added a read-only probe for `/sys/class/hwmon/hwmon*/fan*_input` to the
existing "Run Fan Control Diagnostic" action, alongside the PWM register
read it already does. No behaviour change otherwise - this is purely
diagnostic, same as the camera payload/motion timing diagnostics earlier
this session, pending what the probe actually finds on this UNAS.

## [3.10.0] - UNAS fan is now a proper speedcontrol device, not a dimmer

The fan has three real modes (Quiet/Balance/Cooling) plus Default
(hand control back to firmware) - a fixed set of named states, not a
continuous level. It was modeled as a dimmer with modes mapped onto 0/50/
100% brightness purely because that's what got built first; `speedcontrol`
is Indigo's actual built-in type for "a fixed number of speeds" and fits
this far better - confirmed via the official Device Base Class reference
(`speedIndex`/`speedIndexCount`/`speedIndex.ui`).

- `driveFan` changed from `type="dimmer"` to `type="speedcontrol"`.
  **Existing fan devices need to be deleted and recreated** (via the
  normal "Create Fan Device" button) - same unavoidable cost as the Access
  door fix in 3.9.3, for the same reason: a device's fundamental type
  isn't something that updates in place.
- Default `speedIndexCount` is 4, confirmed to map directly onto our four
  modes with no XML override: 0=Default, 1=Quiet, 2=Balance, 3=Cooling.
- Replaced `actionControlDimmerRelay` (brightness-snapping logic, now
  gone entirely) with `actionControlSpeedControl`, handling SetSpeedIndex,
  SetSpeedLevel (0-100, rounded to the nearest of our 4 indices),
  IncreaseSpeedIndex/DecreaseSpeedIndex, RequestStatus, TurnOn/Toggle (map
  to Default), and TurnOff (logs a clear warning and does nothing - there's
  no real "off" for a NAS cooling fan, and actually stopping it risks the
  hardware overheating).
- Callback name, its exact `(action, dev)` signature, and the
  `kSpeedControlAction.*` enum were confirmed against the real source of a
  production Indigo plugin rather than assumed by analogy with the dimmer
  handler - an initial single-argument draft would have been wrong, the
  same kind of mistake this whole session has been about avoiding.
- Device state display uses the same `uiValue` mechanism confirmed for
  Access doors in 3.9.3 (`speedIndex.ui`), not `UiDisplayStateId` - that
  still does nothing for built-in device types like this one.

## [3.9.3] - Found the actual mechanism for Locked/Unlocked (3.9.2 was wrong)

3.9.2's `UiDisplayStateId` fix did nothing - confirmed the hard way, across
a programmatic refresh, a manual dialog dismiss, and a full delete-and-
recreate of the device, none of which changed the displayed state even
though the installed Devices.xml was verified correct on disk throughout.
That ruled out caching entirely and pointed at something more fundamental.

Checked docs.indigodomo.com/2026.1 directly (prompted by a real working
counter-example - a lock device from another plugin in this same Indigo
install correctly showing "unlocked", not generic on/off). The actual
mechanism, confirmed in the official Device Base Class reference:

- For `type="relay"` devices, the device list's State column always shows
  `onOffState` - `UiDisplayStateId` does not override this, which is why
  3.9.2 had no effect no matter how the device was created or refreshed.
- What DOES control the displayed *text* is the optional `uiValue`
  parameter on `updateStateOnServer()` - e.g.
  `dev.updateStateOnServer("onOffState", value=True, uiValue="Unlocked")`.
  This sets a display-only string for that state without affecting the
  raw value used in triggers/conditions.
- `pluginProps["IsLockSubType"] = True` is a separate, Indigo-recognized
  marker that unlocks the native `indigo.device.lock()`/`unlock()`
  commands for a relay device.

Access doors now set `IsLockSubType` on creation (with a one-time
migration for existing devices, since pluginProps don't retroactively
update any more than states or display-state do), and `_update_door_states`
passes `uiValue="Locked"`/`"Unlocked"` when writing `onOffState`. The
`UiDisplayStateId` addition from 3.9.2 is left in place (harmless, and may
still matter for other UI surfaces like Control Pages) but the real fix is
this one.

## [3.9.2] - Access doors now show Locked/Unlocked as their primary status

`accessDoor` had no `UiDisplayStateId` set, so as a relay-type device it
defaulted to showing the generic on/off indicator as its status - which is
what lock/unlock actually control, but reads as meaningless for something
called a door. Set to show `status` (locked/unlocked) instead, which is
always meaningful - every Access door has a lock, not every one has a
position sensor wired in. `doorState` (open/closed) is untouched and still
populates normally for doors that do have a position sensor; this only
changes which state is shown as the device's primary status in the device
list.

## [3.9.1] - Visibility fix for the fast-path suppression check

First live test of 3.9.0 showed the private channel reporting the same
~3.3s latency as the official one for a single motion event - directly
contradicting the expected speedup. Before drawing any conclusion from
that: the timing diagnostic logs unconditionally on both channels
regardless of whether the official handler's double-fire suppression
actually triggered, so there was no way to tell from the log alone
whether a duplicate trigger fired or the suppression correctly stepped
aside. Added a debug line for the skip case specifically
(`"skipped (fast path active) - not fired again here"`) so this is
directly verifiable next time rather than inferred.

Also worth noting: that same test event landed immediately after all
three Protect WebSockets (devices, events, and private) reconnected
together at the same moment, which is a plausible confound - a message
arriving right as a connection recovers could easily be delayed
regardless of which channel carries it. Need a few motion events from a
stretch where the private connection has been stable (not mid-reconnect)
before concluding anything about whether it's actually faster.

Private connection also reconnects considerably more often than the
other two (~24s apart in that log, versus ~1-2 minutes for the devices
channel) - checked uiprotect's own heartbeat settings, which are
identical (180s) across all three connection types, so this isn't a
missing client-side keepalive on our end. Most likely this specific
legacy endpoint simply has a more aggressive server-side connection
lifetime than the official API's channels - the existing fast 1-second
clean-close reconnect (3.8.4) already minimises the gap this causes.

## [3.9.0] - Fast motion detection via Protect's private update channel

3.8.3 established that motion detection via the official Integration API's
events subscription has a consistent ~3.3s delay. Before accepting that as
an immovable floor, we tested it properly: timed the Protect app's own
live-view motion indicator against the clock. The app reacts near-
instantly - so the delay is specific to the official API's events
subscription, not the camera's own detection pipeline.

The app almost certainly runs on `/proxy/protect/ws/updates` - Protect's
original real-time channel, in continuous use for years before the
official Integration API existed. Confirmed this is still live and
decoded its wire format by reading uilibs/uiprotect (MIT License), the
library behind Home Assistant's Protect integration:

- It's a binary protocol, not JSON text: each message is two consecutive
  frames (an "action" frame, then a "data" frame), each with an 8-byte
  header (`packet_type`, `payload_format`, `deflated`, `unknown`,
  `payload_size`) followed by its payload. `payload_format == 1` means
  JSON (optionally zlib-compressed if `deflated` is set) - confirmed
  against synthetic test data before relying on it against a live system.
- The camera-reference field on this channel's event objects is called
  `camera`, not `device` like the official API - confirmed against
  uiprotect's `Event` model rather than assumed, since getting a field
  name wrong here would silently drop every message the same way the
  original events-WS envelope bug did in 3.8.1.
- Authenticates with the exact same session the legacy bootstrap login
  (added in 3.8.0) already established - no new credentials needed.

Added:
- `UnifiWebSocket` gained a `binary_passthrough` mode so a connection can
  hand raw bytes to its handler instead of assuming every frame is JSON
  text.
- A new private-channel connection, started automatically whenever legacy
  bootstrap auth is already working, used *only* for motion detection.
  Smart-detect (person/vehicle/package) and doorbell remain on the
  official events WS, which continues to work correctly - just more
  slowly - for those.
- The official events handler now checks this connection's live state on
  every message and steps aside for motion specifically while it's up, so
  one real occurrence doesn't fire `motionDetected` twice (once fast, once
  ~3s later). If the private connection ever drops, the official handler
  resumes covering motion itself automatically until it reconnects - this
  is a live check each time, not a cached flag that could go stale.
- Entirely additive and optional: with no legacy credentials configured,
  behaviour is unchanged from 3.8.4.

## [3.8.4] - Found a third, silent WebSocket reconnect path - and an unnecessary delay on it

Full debug logs across an 8-minute live session (several different
cameras, including a different model) confirmed the ~3.2-3.4s "new motion"
and ~1.6-3.3s "noticed it ended" numbers from 3.8.3 are rock solid -
treating that as the genuine, inherent floor now.

Separately, the same logs showed `[...-protect-devices] WebSocket
connected` recurring every 1-2 minutes throughout the whole session, with
neither of the two debug lines that would indicate our own zombie-connection
detection or a read error ever appearing. That ruled out both, and pointed
at a third return path in `_read_frames` that had no logging at all: when
the **server** sends a proper WebSocket close frame (not an error - a
deliberate "I'm done with this connection"), the code just returned
silently. Looks like Ubiquiti's NVR applies some kind of periodic
connection-cycling policy specifically to the Protect "devices" subscription
- plausible given it's a much quieter channel than "events", which never
disconnected once in the same window.

- That clean-close path is now logged (`"Server closed the connection
  (clean close)"`), so this kind of thing is visible directly instead of
  needing a multi-message log-correlation exercise to prove by elimination.
- More importantly: `_loop` was applying the *same exponential backoff*
  meant for genuine connectivity failures to this completely normal case,
  needlessly delaying reconnection by several seconds every time the server
  did this - dozens of times over a session. A clean server-initiated close
  now reconnects after a short fixed 1-second delay instead, while actual
  failures still back off exponentially as before (5s up to 5min) - the two
  cases are no longer conflated.
- Practical effect: brief windows of missed live camera/sensor property
  updates (connection status, settings changes) via this specific
  WebSocket should now be substantially shorter and more frequent-but-
  brief rather than occasional multi-second gaps.

## [3.8.3] - The "lag" wasn't lag - fixed the diagnostic and a real dedup bug

User-supplied debug logs from 3.8.2 showed numbers in consistent pairs -
one reading around 3.2-3.4s, then a second, larger one (8s, 12s, 22s, up to
47s) - with zero WebSocket reconnects anywhere in a 9-minute, dozens-of-
events sample. That ruled out the connection-dropping theory and pointed
at the diagnostic itself.

**Root cause:** a single physical motion/smart-detect occurrence generates
more than one WebSocket message over its lifetime - an initial one when it
starts, zero or more "still active" continuations while it's ongoing (same
event id, `end` still null), and a final one once it ends. `start` never
changes across any of them. The 3.8.2 diagnostic computed `now - start` for
every message indiscriminately, so for the end-of-event message it was
really measuring total event duration, not latency - a 47-second reading
meant a 47-second-long motion event that was actually noticed in ~3 seconds,
not 47 seconds of lag. The true "time to detect brand new motion" was the
~3.2-3.4s cluster all along - consistent across different cameras, most
likely UniFi's own camera-side confirmation debounce before it publishes the
event at all, which isn't something a plugin sitting on the other end of a
WebSocket can speed up.

**Also found and fixed a real bug while digging into this:** the handler
didn't distinguish a genuinely new event from a continuation of one already
in progress, so a long-running or repeatedly-updated motion/smart-detect
zone could re-fire the `motionDetected`/`personDetected`/etc. trigger on
every interim update, not just once at the true start. Event ids are now
tracked per controller so triggers fire exactly once per occurrence.

The debug-mode timing log now reports what actually happened: `"Xs to
detect new event start"` for genuine new detections, `"still-active update
... (not a new detection)"` for continuations, and `"event lasted Xs, Ys to
notice it ended"` for the close-out message - three different, honestly
labelled numbers instead of one misleading one.

## [3.8.2] - Motion event timing diagnostic

User reported a noticeable lag between real-world motion and
`motionDetected` updating, now that 3.8.1 fixed the dead events handler.
Audited the WebSocket read path for anything that could add delay on our
side: the socket read is a plain blocking call processed the instant bytes
arrive (no polling interval, no batching), and the motion handler itself
only does local state writes - no network round-trip before updating
Indigo. Found nothing in our own code that should add seconds of delay.

Added a debug-mode log line comparing Ubiquiti's own reported event start
time (millisecond precision, set when their camera/NVR decided the event
began) against the moment we actually process it - covers every event type
(motion, smart detect, ring), not just motion. This gives a precise number
for whether the lag happens before the event reaches us (camera detection +
NVR publish time - not something a plugin can speed up) or between the
message landing on our socket and us handling it (which would point back at
our own code). No behaviour change otherwise.

## [3.8.1] - Protect WebSocket events were never actually firing

Found while chasing why `lastMotion` never populated despite motion being
confirmed in the Protect app. The real bug was much bigger than one state:
**neither Protect WebSocket handler has ever matched a real message**,
confirmed against developer.ui.com/protect/*/openapi.json.

- **Events WS** (`_on_protect_events_ws` - motion, person/vehicle/package/
  animal detection, doorbell rings): the real message envelope is
  `{"type": "add"|"update", "item": {"type": "motion"|..., "device": "...",
  ...}}` - the actual event lives under `item`, not `event`. The old code
  checked `message.get("event")`, which is never present, silently fell
  back to treating the *whole envelope* as the event, read its outer
  `type` ("add"/"update" - never "motion"), and returned early every time
  because `device` (nested inside `item`) was never found at the top
  level. Result: `lastMotion`, `lastPersonDetection`, `vehicleDetected`,
  `packageDetected`, `doorbellRinging`/`lastDoorbellRing`, and their
  matching triggers have not fired via this path since Protect moved to
  the official Integration API - motion-related automations that appeared
  to work were relying on something else (a trigger on `isConnected`/
  `status`, or coincidence), not this.
- **Devices WS** (`_on_protect_devices_ws` - live camera/sensor state
  changes): same family of bug. The real envelope's `item` is the full (or
  partial) device object, discriminated by `modelKey` ("camera"/"sensor"/
  etc.), with the device's own `id` nested inside it - not a separate
  top-level `id`/`itemType` pair as the old code assumed. This meant
  camera/sensor state changes (connection status, settings changes made in
  the Protect app, etc.) only ever appeared after the next periodic stats
  poll, never instantly as the WebSocket is meant to provide.
- Also added `smartDetectLoiterZone` to the recognised smart-detect event
  types (loitering detection), confirmed as a real, same-shaped event type
  in the official schema - a trivial addition once the envelope fix was in.

Both fixes are a straight unwrap-the-right-key correction; no other logic
changed. If you have triggers on motion/person/vehicle/package/doorbell
that never seemed to fire, they should start working now.

## [3.8.0] - Camera monitoring fields now populate via legacy bootstrap auth

The fields restored in 3.7.3 (firmwareVersion, ipAddress, linkSpeed, uptime,
voltage, recordingMode, irMode) now actually populate. Confirmed against
uilibs/uiprotect (MIT License - the library behind Home Assistant's Protect
integration): this data lives on the older private/local Protect API
(`GET /proxy/protect/api/bootstrap`), behind the exact same console login
(`POST /api/auth/login`) already used for Network's and Drive's legacy
auth - not a Protect-specific credential, so no new setup is needed if
you've already got a local admin account configured for Network.

- `UnifiProtectAPI` now optionally authenticates against this private API
  when the controller's existing local admin username/password are
  present, following the identical pattern already proven for Network and
  Drive (`_legacy_login`, retry-once-on-401, etc.) - this time reading the
  CSRF token straight from the login response's `x-csrf-token` header
  (confirmed as the real mechanism via uiprotect's source), rather than
  decoding it out of the JWT cookie.
- The bootstrap payload returns every camera in one request regardless of
  count, so this rides the existing bulk-refresh cycle with no added
  per-camera request burst - same discipline as the 3.6.4 rate-limit fix.
- Entirely optional and silent if not configured: no local admin account
  on the controller means these specific fields just stay blank, same as
  before, nothing else is affected.
- RTSP URLs are NOT sourced from here. Recent uiprotect releases have
  themselves dropped the old private-API RTSP alias fields ("Drop private
  model members home assistant no longer uses"), indicating HA's own
  integration has moved to the same official `rtsps-stream` endpoint this
  plugin already uses (since 3.7.0) - that remains the current, correct
  mechanism.
- Connection test button and controller startup log now report legacy
  bootstrap auth status for Protect alongside the existing API key check.

## [3.7.3] - Restored camera states removed in 3.7.2

- 3.7.2 removed firmwareVersion, ipAddress, linkSpeed, uptime, voltage,
  recordingMode, and irMode after confirming none of them are populatable
  via the official Protect API. Restored at the user's request: device
  states shouldn't be removed without asking first, confirmed-unpopulatable
  or not.
- These states are not written to by anything right now (removing them
  wasn't the issue - writing a misleading "Unknown"/0 into them forever
  was), so they'll stay blank until a real data source exists. See
  ROADMAP.md for the plan: a legacy/local-credential Protect client reading
  the private bootstrap endpoint, reusing the same local admin account
  already configured for Network/Drive, which does carry this data per
  camera. Not built yet.

## [3.7.2] - Camera states and actions fixed against the real schema

The 3.7.1 diagnostic confirmed the bulk camera list and a fresh single-
camera GET return byte-for-byte identical payloads (17 top-level keys,
matching the published OpenAPI schema exactly) - so 3.6.4's rate-limit fix
cost nothing, there's no second hidden bug, and camera monitoring data is
genuinely limited to what that 17-key object contains. That, plus an
exhaustive re-check of every documented camera endpoint, surfaced several
more places where code was written against the old/legacy Protect API's
field names rather than the official Integration API this plugin actually
uses. All fixed in this release:

**States removed (confirmed unavailable via any camera endpoint - no field
exists anywhere to populate them from, same conclusion as RTSP in 3.7.0):**
firmwareVersion, ipAddress, linkSpeed, uptime, voltage, recordingMode,
irMode. These always showed "Unknown"/0/blank for every camera, regardless
of model or firmware - not a bug to fix, just data the official API doesn't
expose yet. Removed rather than left perpetually misleading.

**Fixed:**
- `model` now reads the camera's `type` field (e.g. "UVC G3 Flex") before
  `modelKey` (a generic device-class string, always "camera" regardless of
  actual hardware - confirmed against a live payload). Previously checked
  `modelKey` first, so the specific model name was never reached.
- **Enable Detection Types** → renamed **Set Smart Detection Types** and
  rebuilt entirely. Previously sent `{"recordingSettings":
  {"enableMotionDetection": ...}}` - not a real field, would never have
  changed anything. The real schema has no on/off "motion detection"
  toggle; smart detection is a specific list of AI object types
  (person/vehicle/package/animal/face/licensePlate) sent as
  `smartDetectSettings.objectTypes`, alongside a required `audioTypes`
  array the action now reads from the camera and carries through unchanged
  so it doesn't silently clear audio-alarm detection settings it wasn't
  asked to touch.
- **Set Status Message** now sends the correct `lcdMessage` shape
  (`{"type": "CUSTOM_MESSAGE", "text": ...}`). The schema is a
  discriminated union with four fixed shapes; a bare `{"text": ...}`
  (what this previously sent) matches none of them.

**Recording Mode and IR Mode actions now fail clearly instead of silently
no-op'ing or erroring cryptically.** Both previously sent fields
(`recordingSettings`, `ispSettings`) that don't exist in the writable
schema at all - confirmed via the complete list of fields the camera PATCH
endpoint accepts (name, osdSettings, ledSettings, lcdMessage, micVolume,
videoMode, hdrType, smartDetectSettings). There's currently no supported
way to control either via the official API; the actions now log a clear
explanation and point to the Protect app instead of attempting a call that
was always going to fail.

**Confirmed working correctly already, no changes needed:** Set Status
Light (ledSettings), Set Overlays (osdSettings), macAddress and statusLight
states, all WebSocket-driven motion/person/vehicle/package/doorbell
detection.

## [3.7.1] - Camera payload diagnostics (no functional fix yet)

- User reports that beyond RTSP, several other camera states
  (uptime, voltage, recordingMode, model, linkSpeed) are also blank, and
  specifically recalls RTSP URLs having worked before - which doesn't fully
  square with 3.7.0's finding that the official schema has no `channels`
  field. The published OpenAPI spec documents Ubiquiti's intent, not
  necessarily every field a specific console/firmware actually sends, so
  this needs checking against a real payload rather than settling it from
  docs alone.
- Also worth ruling out: 3.6.4 switched routine camera refreshes from an
  individual `GET /cameras/{id}` to the bulk `GET /cameras` list (to fix
  the HTTP 429 rate-limit burst) - if the list endpoint returns a less
  complete object than the single-camera endpoint in practice (even though
  the OpenAPI spec says both use the same schema), that fix could have
  traded one bug for a different one.
- Added a debug-mode dump of the raw camera payload on every refresh,
  tagged with whether it came from the bulk list or a fresh single-camera
  GET, so the two can be compared.
- Added a new **Run Camera Payload Diagnostic** camera action that fetches
  both in one go, logs each in full, and reports any difference in which
  top-level fields each response includes - no need to enable debug mode or
  wait for a natural refresh to catch it.
- No states were changed by this release - it's purely diagnostic, pending
  what the dumps actually show.

## [3.7.0] - Fixed RTSP URLs (were never populated)

- `rtspUrlHigh`/`rtspUrlMedium`/`rtspUrlLow` read `camera.channels[].isRtspEnabled`/
  `rtspAlias` - fields that belong to the old, unofficial local Protect API
  (the one community tools like pyunifiprotect reverse-engineered), not the
  official Integration API this plugin actually uses. Confirmed against
  Ubiquiti's published OpenAPI spec (developer.ui.com/protect/*/openapi.json):
  the official `camera` schema has no `channels` field at all, so this loop
  could never populate anything, for anyone, on any camera, ever.
- The official API treats RTSPS streaming as a separate, opt-in resource:
  `GET /v1/cameras/{id}/rtsps-stream` reports which qualities (high/medium/
  low/package) currently have an active stream (all null until something
  creates one), `POST` with a `qualities` array creates them, `DELETE`
  removes them. Added `get_rtsps_streams`/`create_rtsps_streams`/
  `delete_rtsps_streams` to UnifiProtectAPI matching this exactly.
- Added two new camera actions: **Enable RTSP Streaming** (checkboxes for
  high/medium/low/package, default high+medium+low; idempotent - already-
  active qualities are left alone) and **Disable RTSP Streaming** (removes
  whatever's currently active). RTSP URL states are populated as a direct
  result of running these, not during routine polling.
- Deliberately NOT polled automatically: there's no bulk-list endpoint for
  RTSPS stream status, only a per-camera GET, and checking it on every
  camera during a routine refresh would reintroduce exactly the kind of
  request burst that tripped Protect's 10-requests/second rate limit in
  3.6.4. Run the action once per camera when you actually want streaming;
  it'll stay set until you explicitly disable it.

Known related issue not fixed in this release: several other camera states
(firmwareVersion, ipAddress, linkSpeed, uptime, voltage, irMode,
recordingMode) also read fields that don't exist in the official camera
schema and will likely need the same treatment - see ROADMAP.md.

## [3.6.4] - Fixed Protect HTTP 429 burst on startup

- Every protectCamera/protectSensor device was forcing its own individual
  `GET /cameras/{id}` (or `/sensors/{id}`) request the moment its
  communication started, completely redundant with the bulk
  `refresh_cache()` the controller had just run moments earlier covering
  every camera/sensor/light/chime in one shot. With enough cameras starting
  up in the same second (10 in this case, matching Protect's own
  10-requests-per-second rate limit exactly), this produced a repeating
  `Protect API HTTP 429: Too many requests` error for every camera beyond
  the first ~10, every time the plugin started.
- Camera/sensor device startup now reads from the cache the controller just
  warmed (`refresh=False`) instead of re-fetching individually - the same
  bulk-refresh-then-cached-read pattern the periodic stats poll already
  used correctly. Confirmed safe: `controller["protect_api"]` is only ever
  set after `refresh_cache()` completes, so a device can never see the
  controller as "Protect enabled" with a cold/empty cache.

## [3.6.3] - Fixed "state key not defined" on existing devices

- Devices created before v3.6.0 didn't have the new lastEventKey/
  lastEventMessage/lastEventAt states (added to unifiController,
  networkDevice, and clientDevice) - Indigo caches each device's actual
  state list at creation time, so editing Devices.xml doesn't retroactively
  extend devices that already exist. This caused a repeating
  `state key lastEventKey not defined (ignoring update request)` error
  for anyone who installed 3.6.0+ on top of an existing setup rather than a
  fresh install.
- `deviceStartComm` now calls `dev.stateListOrDisplayStateIdChanged()` for
  every device on every plugin start, refreshing its state list to match
  the current Devices.xml. This fixes the immediate issue on upgrade to
  this version with no manual action needed, and prevents the same class of
  bug for any states added in future releases - existing devices just pick
  them up on the next plugin start instead of needing to be deleted and
  recreated.

## [3.6.2] - Fixed "Menu Action" calling convention

- The 5 standalone plugin actions with no deviceFilter - Discover Camera
  Devices, Discover Network Devices, Discover All Clients, Discover Unknown
  Clients, Remove Missing Clients - were written as
  `def menuXxx(self, valuesDict, typeId):`, the calling convention for
  MenuItems.xml (the Plugins-menu dropdown) and for device ConfigUI button
  callbacks. Actions.xml always calls its callbacks with a single
  `indigo.PluginAction` argument regardless of whether a deviceFilter is
  present, so running any of these from an Action Group failed with
  `'PluginAction' object has no attribute 'get'` the moment someone actually
  used one that way instead of through a device's config dialog. Rewrote all
  5 to `def menuXxx(self, action):`, reading the user's controller selection
  from `action.props` instead.

## [3.6.1] - WebSocket reliability fixes

Reviewed aiohttp's `heartbeat=` dead-connection handling and Home
Assistant's UniFi websocket reconnect wrapper for architectural gaps in our
own from-scratch WebSocket client (we don't depend on aiohttp, so we
implement the WS protocol ourselves). Found and fixed two real bugs:

- **Zombie connection detection.** Previously, on a read timeout we sent a
  ping and kept waiting indefinitely - with no limit on how many consecutive
  timeouts we'd tolerate. A half-open TCP connection (the far end stops
  responding but never sends a close/RST - common behind NAT, a sleeping
  host, or a hung remote process) would cause us to ping into the void
  forever without ever reconnecting, silently losing real-time updates
  until the plugin was restarted. Now, after `WS_MAX_MISSED_PINGS` (2)
  consecutive timeout cycles with zero frames received - not even a pong -
  we force the connection closed and let the normal reconnect/backoff loop
  take over.
- **401/403 on the Network WebSocket no longer gives up permanently.**
  Previously any auth rejection during the WS handshake was treated as a
  dead end requiring a plugin restart. For the Network controller
  specifically, this is wrong: the legacy cookie session can expire during
  normal operation, and a 401 on reconnect usually just means "log in
  again", not "these credentials are permanently bad". The WebSocket client
  now accepts an optional `on_auth_failure` callback; the Network WS wires
  this to force a fresh legacy login before its next reconnect attempt,
  which then picks up the refreshed session cookie automatically. Protect
  and Access use static Bearer/API-key auth with no login flow to retry, so
  they're left with the original behaviour (correctly giving up and logging
  clearly, since there's nothing to self-heal).

Both fixes found by reviewing Kane610/aiounifi (MIT) and
home-assistant/core's `unifi` component (Apache 2.0) - see ROADMAP.md for
how that review was scoped and what else came out of it.

## [3.6.0] - Expanded event taxonomy

- The legacy Network WebSocket connection carries an "events" (and "alert")
  message type, keyed by EVT_* strings, that this plugin was never reading -
  only device:sync/sta:sync/device-port:sync were handled. Added parsing for
  it, with event key names and payload field semantics cross-checked against
  Kane610/aiounifi (MIT License).
- 16 new triggers: Network Device Overheating, PoE Overload, PoE Disconnected,
  Rogue AP/DHCP Detected, Radar Detected, Possible Interference, STP Port
  Blocking, Restarted, Firmware Upgraded, Firmware Upgrade Failed, Adopted;
  Gateway WAN Transition (failover); Client Roamed; Controller UniFi OS
  Update Available, IPS/IDS Alert, and Admin Login.
- Every networkDevice/clientDevice/unifiController now has
  lastEventKey/lastEventMessage/lastEventAt states, updated on every
  recognised event even when there's no dedicated trigger for it yet - use
  these in a conditional trigger to react to event keys we haven't
  special-cased.
- Client/device connect, disconnect, block, and unblock events are
  intentionally NOT re-wired to new triggers here, since they're already
  covered by the existing state-diff-driven triggers and would have fired
  twice for the same real-world occurrence.
- Added ROADMAP.md cataloguing further features found while reviewing
  aiounifi/Home Assistant's UniFi integration (firewall policies, traffic
  rules/routes, port forwarding, WLAN management, guest vouchers, DPI
  restriction groups) plus hardware-dependent items (SmartPower/UPS, 5G
  gateway, smoke detectors) that need real payload data before they can be
  built reliably.

## [3.5.1] - Auto-redeploy fan control

- Drive controller now checks once a day whether the SSH-deployed fan
  control service is still present on the UNAS, and silently redeploys it if
  a UniFi OS update has wiped it. Opt-out checkbox provided (default on).
  Only acts if the plugin previously did a manual deploy - first-time setup
  is never automatic.

## [3.5.0] - Randomised client purge

- New per-controller settings and a Purge Randomised Clients action.
  Detects locally-administered/randomised MAC addresses (iPhone Private
  Address, Android random MAC, etc.) per the IEEE 802 U/L bit rule, skips
  anything named, fixed-IP'd, grouped, or already tracked as an Indigo
  device, and removes stale entries from both UniFi (forget-sta) and
  Indigo. Configurable age threshold and a dry-run mode for safe testing.

## [3.4.2] - Fan control UX and correctness fixes

- Deploy/Test/Remove fan control buttons now build their SSH session from
  the values currently in the config dialog, so they work without saving
  first.
- Dimmer state for the fan device now sources its "current mode" from the
  SSH-deployed config file when fan control is deployed, instead of the
  UniFi REST API (which kept reporting a stale profile since the API can't
  be told about the SSH-driven changes). Fixes dimmer resetting to 100%
  every poll cycle.
- Added a Run Fan Control Diagnostic action: one-shot script run,
  service status, last 30 systemd journal lines, and current PWM register
  values, all returned in a single log block.
- Fan control script now logs to the systemd journal in service mode
  (previously silent) and reads back PWM values after every write to
  confirm they stuck.

## [3.4.1] - Startup crash fix

- Fixed NameError: name '__file__' is not defined on plugin startup.
  Indigo's plugin host runs plugin.py via exec(), so __file__ isn't
  set in the module namespace. Asset loading now falls back to the current
  working directory (which Indigo does set correctly) and then to known
  Indigo install paths.

## [3.4.0] - SSH-based fan control

- UniFi's own fan-control write API (PUT /proxy/drive/api/v2/systems/fan-control)
  was confirmed broken on current UNAS firmware - every payload shape
  returns HTTP 500, verified with a standalone probe script trying ~20
  variants (verbs, paths, payload wrappers). This is a firmware limitation,
  not a plugin bug.
- Added SSH-based fan control as a workaround: a bundled script (adapted
  from hoxxep/UNAS-Pro-fan-control) and systemd service, deployed to the
  UNAS on demand, that writes fan PWM directly via sysfs.
- New controller config fields: enable SSH, username/password/port, deploy
  and remove buttons.
- paramiko added to requirements.txt.

## [3.3.8] - Dimmer routing bug

- Found and fixed a routing bug where, because the plugin defines both
  actionControlDevice and actionControlDimmerRelay, Indigo routes ALL
  device actions (including dimmer brightness) through
  actionControlDevice. The fan dimmer's brightness changes were silently
  swallowed as a result. actionControlDevice now delegates to the dimmer
  handler for fan devices.

## [3.3.7] - Fan mode mapping

- Fan dimmer brightness anchors changed to 0% / 50% / 100% for
  Quiet / Balance / Cooling, with snap-to-nearest behaviour for
  intermediate values.
- Fan mode API write now tries multiple payload variants
  (profile/mode fields, with/without an apply flag).

## [3.3.6] - Duplicate-device detection bug

- Fixed _create_or_skip's uniqueness check silently treating every
  existing device of a type as a duplicate when the device type's key prop
  (e.g. diskKey, poolKey) wasn't in its recognised list - caused by
  Python's all([]) == True. Only the first disk/pool of a given type was
  ever being created; subsequent discovery runs reported "0 new" even
  though more existed. Added diskKey/poolKey to the match logic and a
  name-based fallback.

## [3.3.5] - Drive payload field corrections

- Corrected disk parsing to match real UNAS firmware payloads: disks live
  at the top level of the storage response (not nested per-pool), linked to
  their pool via poolId. Field names corrected (state not status,
  size not capacity, slotId for naming). RAID level sourced from
  preferLevel, rebuild progress from raidGroups[0].progress. At-risk
  detection uses the riskReasons array.
- Added fullyOperational/optimal (and other firmware-specific spellings)
  to the healthy-status whitelist.

## [3.3.4] - Access WebSocket crash fix

- Fixed 'str' object has no attribute 'get' in the Access WebSocket
  handler - some messages arrive as plain strings or JSON-as-string rather
  than parsed dicts. Handler now normalises and safely ignores anything it
  can't turn into a usable event.

## [3.3.3] - Drive device consolidation

- Removed the standalone unifiDrive appliance device type. All UNAS
  appliance-level data (storage totals, system info, pool/disk counts) now
  lives directly on the Drive controller device, avoiding duplicate state
  across two devices.

## [3.3.2] - Device creation crash fix

- Fixed indigo.device.create() failing with a C++ signature mismatch
  across every discovery button in the plugin (cameras, sensors, network
  devices, doors, pools, disks). The required protocol keyword argument
  was missing from the call.

## [3.3.1] - Drive Pool and Disk device types

- Corrected Drive API endpoints to the /proxy/drive/api/v2/ paths
  (confirmed against community reverse-engineering, since no official Drive
  API exists).
- Added unifiDrivePool and unifiDriveDisk device types with discovery
  actions, so multi-pool/multi-disk UNAS systems get one device per
  pool/disk rather than a single aggregate.

## [3.3.0] - Drive controller split

- Split the single controller device type into unifiController (Network /
  Protect / Access) and unifiDriveController (Drive/UNAS), since a UNAS is
  a separate appliance with its own IP and auth.
- Added device-name prefix/suffix options, applied consistently across all
  discovery types.

## [3.2.0] - Integration API rewrite

- Migrated Protect and Access to Ubiquiti's official Integration APIs
  (Bearer auth, JSON WebSockets). Motion, smart detection, and doorbell
  events now arrive in ~100ms over WebSocket instead of polling.
- Network uses the Integration API by default with a documented legacy
  fallback for endpoints not yet covered (port tables, radio tables, PoE
  overrides, client block/unblock).
- Rearchitected polling: WebSocket for real-time state, polling only for
  slow-changing stats, with configurable stats/sanity intervals.
- Exponential WebSocket reconnect backoff (5s to 5min).
