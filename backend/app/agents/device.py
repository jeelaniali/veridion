"""Device, velocity and network agent.

- device_reuse: how many earlier applications came from the same device fingerprint.
- velocity: how many of those arrived in the last 2 hours.
- network: IP in a small DEMO list of VPN/hosting ranges, browser geolocation outside India
  (RBI V-CIP requires geotagging the customer in India), timezone mismatch, automation flag.
The CIDR list below is illustrative only, not an authoritative VPN/hosting database.
"""
from __future__ import annotations

import ipaddress
import math
from datetime import timedelta

from app.schemas import combine, detail, make_signal
from app.util import now_ist, parse_iso

# Demo list only. A production deployment would use a commercial IP-intelligence feed.
DEMO_HOSTING_RANGES = {
    "104.28.0.0/16": "Cloudflare WARP egress",
    "146.70.0.0/16": "M247 hosting (commercial VPN exits)",
    "138.199.0.0/17": "Datacamp/CDN77 hosting (VPN exits)",
    "185.220.100.0/22": "Tor exit relays",
    "45.83.220.0/22": "Hosting provider (demo)",
}
_NETS = [(ipaddress.ip_network(c), lbl) for c, lbl in DEMO_HOSTING_RANGES.items()]
INDIA_BBOX = (6.5, 35.7, 68.1, 97.4)  # lat_min, lat_max, lon_min, lon_max (coarse)
INDIA_TZ = {"Asia/Kolkata", "Asia/Calcutta"}
METHOD = ("Fingerprint lookup in application history (all time and last 2 h); IP vs demo VPN/hosting CIDR list; "
          "browser geolocation vs India bounding box; timezone check")


def hosting_label(ip: str | None) -> str | None:
    try:
        addr = ipaddress.ip_address(ip)
    except (TypeError, ValueError):
        return None
    for net, lbl in _NETS:
        if addr in net:
            return lbl
    return None


def ip_usable(ip: str | None) -> bool:
    try:
        a = ipaddress.ip_address(ip)
    except (TypeError, ValueError):
        return False
    return not (a.is_loopback or a.is_unspecified)


def in_india(geo: dict | None) -> bool | None:
    if not geo:
        return None
    try:
        lat, lon = float(geo["lat"]), float(geo["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    a, b, c, d = INDIA_BBOX
    return a <= lat <= b and c <= lon <= d


def analyze_device(device: dict | None, ip: str | None, geo: dict | None, db_lookup=None) -> dict:
    """db_lookup(fingerprint) -> list of earlier applications [{"id","created_at",...}] (may be None)."""
    device = device or {}
    fp = device.get("fingerprint") or ""
    details = []

    # Device reuse and velocity
    history = []
    if fp and db_lookup:
        try:
            history = list(db_lookup(fp) or [])
        except Exception:
            history = []
    n = len(history)
    cutoff = now_ist() - timedelta(hours=2)
    recent = 0
    for h in history:
        try:
            if parse_iso(h["created_at"]) >= cutoff:
                recent += 1
        except (KeyError, TypeError, ValueError):
            pass
    reuse = 0.03 if n == 0 else min(0.98, 1 - math.exp(-0.35 * n))
    velocity = 0.03 if recent == 0 else min(0.97, 1 - math.exp(-0.55 * recent))
    short_fp = fp if len(fp) <= 8 else fp[:8]
    if not fp:
        details.append(detail("Device fingerprint", "not provided", "warn"))
    elif n == 0:
        details.append(detail("Device fingerprint", f"{short_fp}: first time seen", "ok"))
    else:
        details.append(detail("Device fingerprint", f"Seen in {n} application{'s' if n != 1 else ''} this week",
                              "bad" if n >= 3 else "warn"))
    details.append(detail("Velocity", f"{recent} application{'s' if recent != 1 else ''} in 2 hours" if recent
                          else "no other applications in 2 hours", "bad" if recent >= 3 else ("warn" if recent else "ok")))

    # Network
    net_cues = []
    hl = hosting_label(ip)
    if hl:
        net_cues.append(0.85)
        details.append(detail("IP address", f"VPN exit on hosting range (demo list): {hl}", "bad"))
    elif ip_usable(ip):
        details.append(detail("IP address", f"{ip}: residential/mobile (not on demo VPN list)", "ok"))
    else:
        details.append(detail("IP address", "unknown (local or not provided)", "info"))

    inside = in_india(geo)
    if inside is None:
        net_cues.append(0.2)
        details.append(detail("Geotag", "Browser location not shared (V-CIP requires geotagging)", "warn"))
    elif inside:
        details.append(detail("Geotag", "Browser location in India", "ok"))
    else:
        net_cues.append(0.7)
        details.append(detail("Geotag", "Browser location outside India", "bad"))

    tz = device.get("timezone")
    if tz and tz not in INDIA_TZ:
        net_cues.append(0.45)
        details.append(detail("Timezone", f"{tz} (expected Asia/Kolkata)", "warn"))
    elif tz:
        details.append(detail("Timezone", tz, "ok"))

    if device.get("webdriver"):
        net_cues.append(0.7)
        details.append(detail("Automation", "navigator.webdriver = true", "bad"))

    network = max(0.03, combine(net_cues))
    score = combine([reuse, velocity, network])
    parts = []
    if n >= 3:
        parts.append(f"device seen in {n} applications")
    if recent >= 2:
        parts.append(f"{recent} in the last 2 hours")
    if hl:
        parts.append("VPN/hosting IP")
    if inside is False:
        parts.append("location outside India")
    summary = ("Device and network risk: " + ", ".join(parts)) if parts else \
        ("New device on an ordinary Indian network" if network < 0.3 else "Minor network anomalies")
    conf = 0.85 if fp else 0.5
    if not ip_usable(ip) and inside is None:
        conf -= 0.2
    return make_signal("device", "Device and network", score, conf, summary, details, METHOD,
                       features={"device_reuse": reuse, "velocity": velocity, "network": network},
                       evidence={"history_count": n, "recent_count": recent, "hosting": hl, "in_india": inside})
