"""Page copy for batch 14: 240 V relays and timer boxes. Imported at the bottom of meta.py.

Qualifying rule: the Amazon listing itself says the device switches 240 V loads (a 240 V,
208-277 V or 120-277 V rating in the title or bullets) at 15 A or more. Searched 2026-12-17.
Wi-Fi, Z-Wave and 433 MHz RF made it. Zigbee only turned up EU-style DIN rail modules
(TONGOU SY1/SY2, IEC rated, 5 and 7 ratings) and 120 V parts; Matter only the DEWENWILS
Matter timer box (one product on two listings); Thread, Bluetooth and Lutron had nothing.
SONOFF POW Elite / TH Elite and the Shelly Pro and Gen4 relays don't state a 240 V rating
on their Amazon listings, and the Ogemray 25 A relay gives no voltage, so they're left off."""
from meta_batch3 import _p

SAFETY_240 = {"q": "Can I install a 240 V relay myself?",
              "a": "240 V circuits carry enough current to start a fire through a loose connection or an undersized device. Have a licensed electrician do the install, or follow your local electrical code and pull a permit where one is required. Turn the breaker off and check every wire with a tester before you touch it."}
POLE_240 = {"q": "Do I need a double-pole device?",
            "a": "Most 240 V loads in a US home, such as water heaters, well pumps, baseboard heaters and dryers, run on two hot legs. A single-pole relay opens one leg: the load turns off, but the other leg stays live, so it's a control, not a disconnect. If the appliance's instructions or local code call for both legs to be opened, use a double-pole device or have the relay switch a double-pole contactor rated for the load."}
SIZE_240 = {"q": "How do I size a relay for my load?",
            "a": "Read the appliance's nameplate. A 4,500 W water heater draws about 19 A at 240 V, so the relay needs a rating above that. Motors, like pool and well pumps, need a horsepower rating that covers the motor, not just an amp rating. Water heaters count as continuous loads, so keep them at or below 80% of the device's rating."}
CONTACTOR_240 = {"q": "What's a contactor and when do I need one?",
                 "a": "A contactor is a heavy-duty relay that a small control signal switches on and off. Use one when the load is bigger than the smart device's rating, or when you need both legs opened and the smart device only switches one. The smart relay drives the contactor's coil, and the contactor switches the load."}

WIFI_GUIDE = [
    {"q": "Why are most of these pool timer boxes?",
     "a": "Outdoor timer boxes are the most common Wi-Fi devices rated for 240 V loads. They hold a 40 A relay or contactor in a weatherproof box and work just as well on a water heater or well pump as on a pool pump. Small in-wall Wi-Fi relays are usually rated 10 to 16 A and their listings rarely give a 240 V rating."},
    SAFETY_240, POLE_240, SIZE_240,
    {"q": "Do these need a hub?",
     "a": "No. They join 2.4 GHz Wi-Fi and run from the maker's app, usually Smart Life or Tuya. Alexa and Google Assistant can switch them by voice. If your router only broadcasts 5 GHz, they won't connect."},
]

ZWAVE_GUIDE = [
    {"q": "Why are there only two?",
     "a": "Few Z-Wave devices on Amazon list a 240 V rating. When we searched in December 2026, Zooz's two 800 Series models were the only ones in stock whose listings did."},
    SAFETY_240, POLE_240, SIZE_240, CONTACTOR_240,
    {"q": "Do these need a hub?",
     "a": "Yes. Both pair to a Z-Wave controller such as Home Assistant with a Z-Wave stick, Hubitat, SmartThings or a Zooz Z-Box. Alexa and Google Home can't talk to Z-Wave directly."},
]

RF_GUIDE = [
    {"q": "How do 433 MHz remote relays work?",
     "a": "The relay box sits in the circuit and listens for its paired key fob. There's no app, no Wi-Fi and no hub: press the fob and the relay switches. Most can learn more fobs, and one fob can run several boxes."},
    SAFETY_240, POLE_240, SIZE_240,
    {"q": "Can I add one to a smart home system?",
     "a": "Only through an RF bridge that learns 433 MHz codes, such as a SONOFF RF Bridge flashed for Home Assistant. Out of the box they work only with their own remotes."},
]

PAGES = {
    "wifi-240v-relays": _p("240v-relays", "240-volt relays", "relay", "The Best Wi-Fi 240V Relays and Timer Boxes",
        "Wi-Fi switches rated for 240 V water heaters, pool pumps and well pumps, ranked.",
        "We pulled the Wi-Fi switches on Amazon whose listings give a 240 V rating at 15 A or more, read each listing's ratings, and scored them on rating, review volume, and features: a 3 HP motor rating, a metal enclosure, a UL or ETL listing, and a sunrise/sunset timer. 240 V work belongs with a licensed electrician or under your local code.",
        500, WIFI_GUIDE),
    "z-wave-240v-relays": _p("240v-relays", "240-volt relays", "relay", "The Best Z-Wave 240V Relays",
        "Z-Wave switches whose listings give a 240 V rating, ranked from live Amazon data.",
        "We pulled the Z-Wave relays and switches on Amazon whose listings give a 240 V rating, and scored them on rating, review volume, and features: Long Range, power metering, and a 40 A rating. Only one is in stock today. 240 V work belongs with a licensed electrician or under your local code.",
        100, ZWAVE_GUIDE),
    "rf-240v-relays": _p("240v-relays", "240-volt relays", "relay", "The Best 433 MHz 240V Remote Relays",
        "Key fob remote relays rated for 240 V pumps and motors, ranked.",
        "We pulled the 433 MHz remote relay kits on Amazon whose listings give a 240 V rating at 30 A, and scored them on rating, review volume, and features: an outdoor-rated box, remotes in the box, and switchable operating modes. 240 V work belongs with a licensed electrician or under your local code.",
        500, RF_GUIDE),
}
