"""What a UniFi Protect event message means for a camera.

Protect's event feed sends several messages for one thing that happens: a start, zero or more "still active" updates
carrying the same event id, and an end. Which kinds of detection are named can change between those messages, and two
events can overlap on one camera. This module turns one message into the changes it causes - states to set and triggers
to fire - and remembers what is happening in the `controller` dictionary it is given.

It has no dependency on Indigo, so every case can be tested with plain dictionaries (see
tests/test_protect_events_module.py). plugin.py is the only caller: it finds the camera, calls interpret_event(), then
fires the triggers and writes the states. Moved out of plugin.py in 3.12.41 with no change in behaviour.

State kept in the controller dictionary:
    active_protect_events  set of event ids that have started and not ended (motion, smart and audio)
    detection_events       event id -> {"types": types seen so far}
    detections_live        (camera id, type) -> ids of the events currently carrying that type
    smart_motion_events    ids of smart events that are holding motion on ("Smart detections count as motion")
    handled_ring_ids       the last 50 doorbell ring ids, so one press is one ring
    last_ring_at           camera id -> when a ring was last acted on, so two ring events for one press are one ring
"""

import time
from collections import namedtuple

# One press of a doorbell can be reported as TWO ring events with different ids, started a fraction of a second apart (seen on a real doorbell: two events
# 0.3 s apart, reported about a second apart). Remembering ids (handled_ring_ids) cannot catch that, so a second ring on the same camera within this many
# seconds of the last one that was acted on is treated as the same press. A genuine second press seconds later still counts.
RING_DEBOUNCE_SEC = 3.0

# Protect smart-detect and audio types -> (state, "last seen" state or None, trigger id). The types are named in the
# events' smartDetectTypes; ones not listed here are tracked but do nothing.
SMART_DETECT_STATES = {
    "person":  ("personDetected",  "lastPersonDetection", "personDetected"),
    "vehicle": ("vehicleDetected", None,                  "vehicleDetected"),
    "package": ("packageDetected", None,                  "packageDetected"),
}
AUDIO_DETECT_STATES = {            # confirmed against the official smartDetectTypes enum, not guessed
    "alrmSmoke":      ("smokeAlarmDetected",   "smokeAlarmDetected"),
    "alrmCmonx":      ("coAlarmDetected",      "coAlarmDetected"),
    "alrmSiren":      ("sirenDetected",        "sirenDetected"),
    "alrmBabyCry":    ("babyCryDetected",      "babyCryDetected"),
    "alrmSpeak":      ("speechDetected",       "speechDetected"),
    "alrmBark":       ("barkDetected",         "barkDetected"),
    "alrmBurglar":    ("burglarAlarmDetected", "burglarAlarmDetected"),
    "alrmCarHorn":    ("carHornDetected",      "carHornDetected"),
    "alrmGlassBreak": ("glassBreakDetected",   "glassBreakDetected"),
}
SMART_EVENT_TYPES = ("smartDetectZone", "smartDetectLine", "smartDetectLoiterZone")

# What interpret_event() decided. `states` are {"key", "value"[, "uiValue"]} dicts to write; `triggers` are trigger ids,
# in the order to fire them; `doorbell_ring` means a ring just started (the caller sets the auto-clear timer);
# `fast_path_skipped` means a motion message was left to the private fast path; `ring_ignored` means it was an update of a
# ring already handled, or a second ring event moments after the first (the same press).
Interpretation = namedtuple("Interpretation", ["states", "triggers", "doorbell_ring", "fast_path_skipped", "ring_ignored"])


def track_detection(controller, cam_id, event_id, active, detect_types, aggregate=None):
    """What one motion / smart-detect / audio message changes, as (started, cleared) lists of types.

    A type STARTS the first time it is seen in any message of an event (so one named only in a later update
    still counts, and is reported once). It is CLEARED when the last event carrying it on that camera ends - an
    event that ends while another of the same type is still running leaves it on. `aggregate` is a pseudo-type
    ("_motion", "_audio") that starts with an event's first message whatever its types.

    With no event id there is nothing to follow, so an active message does nothing and an end message clears
    what it names - the behaviour before 3.12.37."""
    types = [t for t in (detect_types or []) if isinstance(t, str)]
    if not event_id:
        return ([], types + ([aggregate] if aggregate else [])) if not active else ([], [])
    events = controller.setdefault("detection_events", {})     # event id -> {"types": set of types seen so far}
    live = controller.setdefault("detections_live", {})        # (camera id, type) -> {ids of events carrying it}
    if len(events) > 500:                                      # an "end" that never arrived: don't grow forever
        events.clear()
        live.clear()
    if active:
        rec = events.get(event_id)
        wanted = types
        if rec is None:
            rec = events[event_id] = {"types": set()}
            wanted = ([aggregate] if aggregate else []) + types
        started = [t for t in dict.fromkeys(wanted) if t not in rec["types"]]
        for t in started:
            rec["types"].add(t)
            live.setdefault((cam_id, t), set()).add(event_id)
        return started, []
    rec = events.pop(event_id, None)
    ended = set(rec["types"]) if rec else set()
    ended.update(types)
    if aggregate and rec is None:
        ended.add(aggregate)
    cleared = []
    for t in sorted(ended):
        ids = live.get((cam_id, t), set())
        ids.discard(event_id)
        if not ids:
            live.pop((cam_id, t), None)
            cleared.append(t)
    return [], cleared


def motion_is_on(controller, cam_id, camera_states):
    """Motion is already on for this camera: an event we are following is running, or the state is on
    (the private fast path sets it without being tracked)."""
    return bool(controller.get("detections_live", {}).get((cam_id, "_motion"))) \
        or bool(camera_states.get("motionDetected", False))


def _smart_event_as_motion(controller, cam_id, camera_states, event_id, active, states, triggers, now_str):
    """Opt-in: a smart detection also counts as motion, for a camera that sends a person or vehicle detection
    without a plain motion event (so motionDetected and the motion trigger never fired). Built so one
    occurrence is still one trigger:
      - the trigger fires only when motion turns on from off, not when a motion event or another smart event
        is already holding it on;
      - a smart event holds motion on until it, and every other event holding it, has ended;
      - if motion was already on from the fast path (which isn't tracked), the smart event leaves it alone, and
        so doesn't switch it off early either."""
    joined = controller.setdefault("smart_motion_events", set())
    key = f"smart:{event_id}"
    if active:
        if event_id in joined:
            return
        was_on = motion_is_on(controller, cam_id, camera_states)
        tracked = bool(controller.get("detections_live", {}).get((cam_id, "_motion")))
        if was_on and not tracked:
            return
        joined.add(event_id)
        track_detection(controller, cam_id, key, True, [], aggregate="_motion")
        if not was_on:
            states.append({"key": "motionDetected", "value": True})
            states.append({"key": "onOffState", "value": True, "uiValue": "Detected"})
            states.append({"key": "lastMotion", "value": now_str})
            triggers.append("motionDetected")
    elif event_id in joined:
        joined.discard(event_id)
        _, cleared = track_detection(controller, cam_id, key, False, [], aggregate="_motion")
        if "_motion" in cleared:
            states.append({"key": "motionDetected", "value": False})
            states.append({"key": "onOffState", "value": False, "uiValue": "Clear"})


def interpret_event(controller, cam_id, event, camera_states, now_str, smart_counts_as_motion=False,
                    fast_path_active=False, now_ts=None):
    """Decide what one Protect event message does to camera `cam_id`.

    `event` is the event object (the envelope's "item"); `camera_states` is the camera device's current states (read
    only, to tell whether motion is already on); `now_str` is the time to record for "last" states; `now_ts` is the
    same moment in seconds (the clock, unless a test supplies one). Returns an Interpretation; the caller fires the
    triggers and writes the states."""
    evt_type = event.get("type", "")
    event_id = event.get("id")
    end = event.get("end")
    active_events = controller.setdefault("active_protect_events", set())
    states, triggers = [], []
    doorbell_ring = fast_path_skipped = ring_ignored = False

    def note_event():
        if event_id:
            if end is None:
                active_events.add(event_id)
            else:
                active_events.discard(event_id)

    if evt_type == "motion":
        if fast_path_active:
            # The private-WS fast path is live and already handling motionDetected/lastMotion/the trigger for this
            # controller, ~3 seconds faster than this official channel reports the same occurrence. Handling it again
            # here would fire the trigger twice for one real event - once fast, once slow - so this path is skipped
            # entirely for motion while the fast path is connected. The caller checks the fast path fresh on every
            # message, so if the private connection ever drops this resumes handling motion itself until it's back.
            fast_path_skipped = True
        else:
            # The first message for an event starts it; one with an end finishes it. Tracked per camera, so that when
            # two motion events overlap the state stays on until the LAST one has ended. With "Smart detections count
            # as motion" on, motion that is already on (from a smart detection, or the fast path) doesn't fire the
            # trigger a second time for the same occurrence.
            motion_was_on = smart_counts_as_motion and motion_is_on(controller, cam_id, camera_states)
            started, cleared = track_detection(controller, cam_id, event_id, end is None, [], aggregate="_motion")
            note_event()
            if "_motion" in started:
                states.append({"key": "motionDetected", "value": True})
                # uiValue matches the same Detected/Clear convention used for general-purpose Protect sensors (3.11.0)
                # - the camera is being used as a motion sensor, same idea.
                states.append({"key": "onOffState", "value": True, "uiValue": "Detected"})
                states.append({"key": "lastMotion", "value": now_str})
                if not motion_was_on:
                    triggers.append("motionDetected")
            if "_motion" in cleared:
                states.append({"key": "motionDetected", "value": False})
                states.append({"key": "onOffState", "value": False, "uiValue": "Clear"})

    elif evt_type in SMART_EVENT_TYPES:
        # Protect can name a detection type in a LATER update of the same event rather than the first message, and can
        # have two events overlapping on one camera. track_detection reports which types have just started (fire the
        # state and trigger once) and which have truly ended.
        detect_types = event.get("smartDetectTypes", []) or []
        started, cleared = track_detection(controller, cam_id, event_id, end is None, detect_types)
        note_event()
        for t in started:
            spec = SMART_DETECT_STATES.get(t)
            if spec:
                state_key, last_key, trigger_id = spec
                states.append({"key": state_key, "value": True})
                if last_key:
                    states.append({"key": last_key, "value": now_str})
                triggers.append(trigger_id)
        for t in cleared:
            spec = SMART_DETECT_STATES.get(t)
            if spec:
                states.append({"key": spec[0], "value": False})
        if event_id and smart_counts_as_motion:
            _smart_event_as_motion(controller, cam_id, camera_states, event_id, end is None, states, triggers, now_str)

    elif evt_type == "smartAudioDetect":
        # Confirmed official event (3.12.8) - same microphone every camera already has, no dedicated smoke/CO sensor
        # hardware needed. Deliberately NOT folded into onOffState/motion - audio is a different signal (a camera picking
        # up a sound elsewhere in the room isn't the same claim as the camera itself seeing motion), so it gets its own
        # aggregate state. As above, a type can arrive in a later update, and events can overlap.
        detect_types = event.get("smartDetectTypes", []) or []
        started, cleared = track_detection(controller, cam_id, event_id, end is None, detect_types, aggregate="_audio")
        note_event()
        for t in started:
            if t == "_audio":
                states.append({"key": "audioDetected", "value": True})
                states.append({"key": "lastAudio", "value": now_str})
            elif t in AUDIO_DETECT_STATES:
                state_key, trigger_id = AUDIO_DETECT_STATES[t]
                states.append({"key": state_key, "value": True})
                triggers.append(trigger_id)
        for t in cleared:
            if t == "_audio":
                states.append({"key": "audioDetected", "value": False})
            elif t in AUDIO_DETECT_STATES:
                states.append({"key": AUDIO_DETECT_STATES[t][0], "value": False})

    elif evt_type == "ring":
        # Protect sends more than one message for a single press (an add, then update(s) with the same event id), and a
        # ring has no "end" for the bookkeeping above to key off. Without this, one press could fire the doorbellRing
        # trigger twice and move lastDoorbellRing twice - which HomeKit bridges watching that state announce as two
        # separate rings. Remember the last few ring ids (bounded, so it can't grow forever) and act only on the first
        # message for each.
        seen_rings = controller.setdefault("handled_ring_ids", [])
        if event_id and event_id in seen_rings:
            ring_ignored = True
        else:
            if event_id:
                seen_rings.append(event_id)
                del seen_rings[:-50]
            last_ring = controller.setdefault("last_ring_at", {})
            stamp = time.time() if now_ts is None else now_ts
            if stamp - last_ring.get(cam_id, -1e12) < RING_DEBOUNCE_SEC:
                ring_ignored = True            # a second event for the same press (measured from the last ring acted on, not from this one)
            else:
                last_ring[cam_id] = stamp
                states.append({"key": "doorbellRinging", "value": True})
                states.append({"key": "lastDoorbellRing", "value": now_str})
                triggers.append("doorbellRing")
                doorbell_ring = True

    return Interpretation(states, triggers, doorbell_ring, fast_path_skipped, ring_ignored)
