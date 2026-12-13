"""Page copy for batch 13: glass break sensors. Imported at the bottom of meta.py.

Only Wi-Fi made it. Z-Wave, Zigbee, Matter, Thread, Bluetooth, Lutron and 433 MHz searches
(2026-12-13) turned up no buyable, rated glass break sensor: Ring's is Sidewalk/Ring Alarm,
SimpliSafe, Abode, eufy, Honeywell 5800 and Qolsys are locked to their own panels, and the only
Zigbee "glass break detector" is the Aqara vibration sensor already on zigbee-vibration-sensors."""
from meta_batch3 import _p

GLASS_GUIDE = [
    {"q": "Acoustic or vibration: which kind do I need?",
     "a": "An acoustic sensor listens for the sound of breaking glass and can cover every window in a room from a wall or ceiling. A vibration sensor sticks to one pane and reacts to knocks and shocks, so you need one per window, and a hard bump can set it off."},
    {"q": "Where should I put a glass break sensor?",
     "a": "Acoustic sensors go on a wall or ceiling within the range on the listing, with a clear line to the glass. Vibration sensors go in a corner of the pane itself. Keep both away from things that rattle, like a door that slams."},
    {"q": "Do I need one if I have door and window sensors?",
     "a": "A contact sensor only trips when a window opens. Someone who breaks the glass and climbs through without opening the frame won't set it off, so glass break sensors cover large windows and sliding glass doors."},
    {"q": "Can I use these as a security system?",
     "a": "They can send alerts and sound a siren, but they aren't a monitored alarm. For police dispatch or an insurance discount you need a professionally monitored system with its own glass break sensors."},
]

PAGES = {
    "wifi-glass-break-sensors": _p("glass-break-sensors", "Glass break sensors", "sensor", "The Best Wi-Fi Glass Break Sensors",
        "Wi-Fi sensors that alert your phone when someone breaks a window, ranked.",
        "We pulled the Wi-Fi glass break and window vibration sensors on Amazon and scored them on rating, review volume, and features: acoustic detection, a built-in alarm, adjustable sensitivity, and voice assistant support.",
        500, GLASS_GUIDE),
}
