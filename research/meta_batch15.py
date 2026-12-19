"""Page copy for batch 15: gas fireplace controls. Imported at the bottom of meta.py.

Qualifying rule: the Amazon listing is a controller for a gas fireplace (millivolt valve or
electronic ignition), and the listing itself names the protocol. Searched 2026-12-19.
Wi-Fi, Z-Wave and RF made it. Z-Wave picks are Zooz dry contact relays whose listings name
gas fireplaces as a use. RF picks are the kits whose listings say R.F. or radio frequency;
popular kits that only say "wireless" (Skytech 1001-A, 1001TH-A, 3301 and most universal
kits) are left off under the strict protocol rule. Zigbee and Matter only turned up
general-purpose relays (Shelly 1 Gen4) with no fireplace use on the listing, the one
Bluetooth kit (Skytech 7060 SkyBridge) had no ratings, and Lutron had nothing. Electric
fireplaces, OEM replacement handsets and receivers, and kits that need a separate smart plug
(tv-X72, Durablow SH-Y) aren't controllers of this kind and stay off."""
from meta_batch3 import _p

VALVE_FP = {"q": "Will one of these work with my fireplace?",
            "a": "Check the gas valve first. These kits are built for millivolt valves, which have TH and TH/TP terminals where a wall switch connects, and some also list electronic (IPI) ignition modules. The listings say they don't work with latching solenoid valves. The valve type is usually in the fireplace manual's wiring diagram or on the rating plate."}
SAFETY_FP = {"q": "Is it safe to run a gas fireplace remotely?",
             "a": "Only turn it on when someone is home to watch it. Durablow's listings tell you not to use remote functions when the house is empty and to shut off the main gas supply. Keep the controller box away from the firebox: Durablow rates its boxes for 130 °F, so mount them where the fireplace stays cooler than that."}
SWITCH_FP = {"q": "How does a controller turn the fireplace on?",
             "a": "It acts like the wall switch. The controller's two wires go to the same terminals the switch uses, and the controller closes that circuit to light the burner and opens it to shut it off. It doesn't power the valve; the fireplace's own thermopile or ignition module still does that."}

WIFI_GUIDE = [
    VALVE_FP, SWITCH_FP,
    {"q": "Do these need a hub?",
     "a": "The controller boxes join Wi-Fi directly and run from an app: Smart Life for Durablow, eWeLink for TV xStream. BOND is different: it learns the signal of the fireplace's existing RF remote and sends it for you, so it only works if your fireplace already has one."},
    {"q": "Can I use them with Alexa or Google Home?",
     "a": "Yes. Every pick here lists Alexa and Google voice control. Smart Life devices also work with Home Assistant's Tuya integration, and BOND has its own Home Assistant integration."},
    SAFETY_FP,
]

ZWAVE_GUIDE = [
    {"q": "Why relays and not a fireplace controller?",
     "a": "Nobody sells a Z-Wave box made only for fireplaces. Zooz's dry contact relays list gas fireplaces as a use: the relay's contacts take the place of the wall switch, and your hub turns them on and off."},
    VALVE_FP, SWITCH_FP,
    {"q": "Do these need a hub?",
     "a": "Yes. Both pair to a Z-Wave controller such as Home Assistant with a Z-Wave stick, Hubitat or a Zooz Z-Box. Alexa and Google Home can't talk to Z-Wave directly. Neither comes with a power adapter: Zooz says to use a 5 V USB supply or a 12-24 V source, never 110 V."},
    SAFETY_FP,
]

RF_GUIDE = [
    {"q": "How do RF fireplace remotes work?",
     "a": "A receiver box wires to the fireplace's valve and listens for its paired handheld remote. There's no app and no Wi-Fi. Skytech lists 1,048,576 security codes on these kits, so a neighbor's remote won't trigger yours."},
    VALVE_FP, SWITCH_FP,
    {"q": "Can I add one to a smart home system?",
     "a": "Through a bridge that learns the remote's signal, such as BOND, which lists gas fireplaces among the remotes it can learn. Or skip the remote and use a Wi-Fi or Z-Wave controller wired to the same terminals."},
    SAFETY_FP,
]

PAGES = {
    "wifi-fireplace-controls": _p("fireplace-controls", "Fireplace controls", "controller", "The Best Wi-Fi Gas Fireplace Controllers",
        "Wi-Fi controllers that put a gas fireplace on your phone and voice assistant, ranked.",
        "We pulled the Wi-Fi gas fireplace controllers on Amazon, read each listing's ratings, and scored them on rating, review volume, and features: a built-in thermostat, a handheld remote in the box, 5 GHz Wi-Fi support, and blower fan control. Each needs a millivolt valve or a compatible ignition module, so check your fireplace before you buy.",
        500, WIFI_GUIDE),
    "z-wave-fireplace-controls": _p("fireplace-controls", "Fireplace controls", "controller", "The Best Z-Wave Gas Fireplace Controllers",
        "Z-Wave dry contact relays whose listings name gas fireplaces, ranked from live Amazon data.",
        "Nobody sells a Z-Wave box made only for fireplaces, so we pulled the Z-Wave relays whose Amazon listings name gas fireplaces as a use, and scored them on rating, review volume, and features: the number of relays and the extra sensor inputs. Only two qualify today.",
        500, ZWAVE_GUIDE),
    "rf-fireplace-controls": _p("fireplace-controls", "Fireplace controls", "remote", "The Best RF Gas Fireplace Remotes",
        "Handheld radio remote kits for gas fireplaces, ranked.",
        "We pulled the gas fireplace remote kits on Amazon whose listings say they use RF (radio frequency), and scored them on rating, review volume, and features: a thermostat, a timer, and a plug-in receiver that doesn't run on batteries. Many popular kits only say \"wireless\" and are left off.",
        1000, RF_GUIDE),
}
