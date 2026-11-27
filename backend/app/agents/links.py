"""Link analysis: applications that share devices, IP /24 blocks, phone numbers or ID photos.

Graph: one node per application plus one node per shared attribute (device fingerprint, IP /24
block, phone, ID-photo hash). An attribute node exists only when >= 2 applications share it
(for photos: >= 2 applications under DIFFERENT names, i.e. the synthetic-identity pattern;
near-identical photo hashes within a small Hamming distance count as the same photo).
Communities: Louvain (networkx, fixed seed), then communities whose applications share a device
node are merged (device reuse is the strongest tie). Clusters are communities with >= 2 applications;
the one holding the demo ring's device "D-77" is labelled C-7, the rest C-1, C-2, ...
Cluster risk = 0.6 * mean member risk score + 0.4 * min(1, size / 12).
"""
from __future__ import annotations

import ipaddress
import math
from collections import defaultdict

import networkx as nx

from app.schemas import combine, detail, make_signal

RING_DEVICE = "D-77"
PHOTO_HAMMING = 2  # dHash of A's photo crop is coarse: different faces can be ~5 bits apart
METHOD = ("Bipartite graph of applications and shared attributes (device, IP /24, phone, ID-photo dHash); "
          "Louvain communities (networkx, seed 7)")
KIND_LABEL = {"device": "Device", "ip": "IP block", "phone": "Phone", "photo": "ID photo"}


def ip_block(ip: str | None) -> str | None:
    try:
        a = ipaddress.ip_address(ip)
    except (TypeError, ValueError):
        return None
    if a.is_loopback or a.is_unspecified or a.version != 4:
        return None
    return str(ipaddress.ip_network(f"{ip}/24", strict=False))


def mask_phone(p: str) -> str:
    d = "".join(ch for ch in str(p) if ch.isdigit())
    return f"+91 {d[-10:-8]}XXX X{d[-4:]}" if len(d) >= 10 else "XXXXXXXX"


def _hamming(a: str, b: str) -> int:
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except ValueError:
        return 999


def _canon_photos(hashes: list[str]) -> dict[str, str]:
    canon: dict[str, str] = {}
    reps: list[str] = []
    for h in hashes:
        if h in canon:
            continue
        rep = next((r for r in reps if len(r) == len(h) and _hamming(r, h) <= PHOTO_HAMMING), None)
        if rep is None:
            reps.append(h)
            rep = h
        canon[h] = rep
    return canon


def _score_of(row: dict) -> float | None:
    rec = ((row.get("result") or {}).get("recommendation") or {})
    s = rec.get("score")
    return float(s) if isinstance(s, (int, float)) else None


def _attr_label(kind: str, val: str) -> str:
    if kind == "device":
        return f"Device {val if len(val) <= 8 else val[:6]}"
    if kind == "ip":
        return f"IP {val}"
    if kind == "phone":
        return f"Phone {mask_phone(val)}"
    return f"ID photo {val[:6]}"


def _merge_by_device(comms: list[set], attrs: dict) -> list[set]:
    """Louvain may split a star around one device; a shared device is the strongest tie, so
    communities whose applications share a device node are merged."""
    comms = [set(c) for c in comms]
    where = {n: i for i, c in enumerate(comms) for n in c}
    parent = list(range(len(comms)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for nid, a in attrs.items():
        if a["kind"] != "device" or nid not in where:
            continue
        for m in a["members"]:
            if m in where:
                parent[find(where[m])] = find(where[nid])
    merged: dict[int, set] = {}
    for i, c in enumerate(comms):
        merged.setdefault(find(i), set()).update(c)
    return list(merged.values())


def build(rows: list[dict]) -> dict:
    """rows: session dicts (id, name, status, device_fp, ip, phone, photo_hash, result)."""
    apps = {r["id"]: r for r in rows}
    photo_canon = _canon_photos(sorted({r["photo_hash"] for r in rows if r.get("photo_hash")}))
    groups: dict[tuple, list[str]] = defaultdict(list)
    for r in rows:
        if r.get("device_fp"):
            groups[("device", r["device_fp"])].append(r["id"])
        blk = ip_block(r.get("ip"))
        if blk:
            groups[("ip", blk)].append(r["id"])
        if r.get("phone"):
            groups[("phone", "".join(ch for ch in r["phone"] if ch.isdigit())[-10:])].append(r["id"])
        if r.get("photo_hash"):
            groups[("photo", photo_canon[r["photo_hash"]])].append(r["id"])

    G = nx.Graph()
    for sid, r in apps.items():
        G.add_node(sid, kind="app")
    attrs = {}
    for (kind, val), members in groups.items():
        members = sorted(set(members))
        if len(members) < 2:
            continue
        if kind == "photo" and len({(apps[m].get("name") or "").strip().lower() for m in members}) < 2:
            continue  # same person re-applying with their own photo is not a synthetic identity
        nid = f"{kind}:{val}"
        attrs[nid] = {"kind": kind, "value": val, "label": _attr_label(kind, val), "members": members}
        G.add_node(nid, kind=kind)
        for m in members:
            G.add_edge(m, nid, kind=kind)

    comms = nx.community.louvain_communities(G, seed=7, resolution=0.8) if G.number_of_edges() else []
    comms = _merge_by_device(comms, attrs)
    ring_node = f"device:{RING_DEVICE}"
    raw = []
    for c in comms:
        members = sorted(n for n in c if n in apps)
        if len(members) >= 2:
            raw.append((set(c), members))
    raw.sort(key=lambda t: (ring_node not in t[0], -len(t[1]), t[1][0]))
    clusters, node_cluster = [], {}
    next_id = 1
    for nodes, members in raw:
        if ring_node in nodes:
            cid = "C-7"
        else:
            if next_id == 7:
                next_id += 1
            cid = f"C-{next_id}"
            next_id += 1
        scores = [s for s in (_score_of(apps[m]) for m in members) if s is not None]
        mean = sum(scores) / len(scores) if scores else 0.5
        risk = round(0.6 * mean + 0.4 * min(1.0, len(members) / 12.0), 3)
        links = []
        for n in sorted(nodes):
            if n in attrs:
                a = attrs[n]
                links.append({"kind": a["kind"], "label": a["label"], "count": len(a["members"])})
        links.sort(key=lambda d: -d["count"])
        opened = sum(1 for m in members if apps[m].get("status") == "approved")
        clusters.append({"id": cid, "size": len(members), "risk": risk, "links": links,
                         "members": members, "opened": opened})
        for n in nodes:
            node_cluster[n] = cid
    clusters.sort(key=lambda c: -c["risk"])
    return {"G": G, "apps": apps, "attrs": attrs, "clusters": clusters, "node_cluster": node_cluster}


def _layout(G, built: dict) -> dict:
    """Lay out each cluster on its own (Kamada-Kawai) inside its own cell, so a ring stays readable
    when the UI zooms to it; unclustered applications sit in a band along the bottom.
    Canvas is 820x600: clusters in the top 470 px, singletons below."""
    W, H_TOP, M = 820, 470, 24
    clusters = built["clusters"]
    clustered = {n for n in G.nodes if built["node_cluster"].get(n)}
    pos: dict = {}
    k = len(clusters)
    if k:
        cols = math.ceil(math.sqrt(k))
        rows = math.ceil(k / cols)
        cw, ch = W / cols, H_TOP / rows
        for i, c in enumerate(clusters):
            members = [n for n in G.nodes if built["node_cluster"].get(n) == c["id"]]
            sub = G.subgraph(members)
            try:
                p = nx.kamada_kawai_layout(sub) if len(members) > 2 else nx.spring_layout(sub, seed=7)
            except Exception:
                p = nx.spring_layout(sub, seed=7, iterations=200)
            xs = [v[0] for v in p.values()]
            ys = [v[1] for v in p.values()]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            cx0, cy0 = (i % cols) * cw, (i // cols) * ch
            for n, (x, y) in p.items():
                pos[n] = (cx0 + M + (x - x0) / ((x1 - x0) or 1) * (cw - 2 * M),
                          cy0 + M + (y - y0) / ((y1 - y0) or 1) * (ch - 2 * M))
    rest = [n for n in G.nodes if n not in clustered]
    if rest:
        per_row = max(1, math.ceil(len(rest) / 3))
        step = (W - 2 * M) / max(1, per_row - 1) if per_row > 1 else 0
        for j, n in enumerate(rest):
            pos[n] = (M + (j % per_row) * step, H_TOP + 30 + (j // per_row) * 40)
    return pos


def payload_from(built: dict) -> dict:
    G = built["G"]
    if G.number_of_nodes() == 0:
        return {"nodes": [], "edges": [], "clusters": []}
    pos = _layout(G, built)

    nodes = []
    for n in G.nodes:
        x, y = pos[n]
        base = {"id": n, "x": round(x, 1), "y": round(y, 1),
                "cluster": built["node_cluster"].get(n)}
        if n in built["apps"]:
            r = built["apps"][n]
            nodes.append({**base, "kind": "app", "label": n, "status": r.get("status"),
                          "risk": _score_of(r), "name": r.get("name")})
        else:
            a = built["attrs"][n]
            nodes.append({**base, "kind": a["kind"], "label": a["label"], "status": None, "risk": None,
                          "name": None, "count": len(a["members"])})
    edges = [{"source": u if u in built["apps"] else v, "target": v if u in built["apps"] else u, "kind": d["kind"]}
             for u, v, d in G.edges(data=True)]
    return {"nodes": nodes, "edges": edges, "clusters": built["clusters"]}


def graph_payload(rows: list[dict] | None = None) -> dict:
    if rows is None:
        from app import db
        rows = db.list_sessions()
    return payload_from(build(rows))


def cluster_of(session_id: str, rows: list[dict] | None = None) -> dict | None:
    if rows is None:
        from app import db
        rows = db.list_sessions()
    b = build(rows)
    cid = b["node_cluster"].get(session_id)
    c = next((c for c in b["clusters"] if c["id"] == cid), None)
    return {"id": c["id"], "size": c["size"], "risk": c["risk"]} if c else None


WEIGHT = {"device": 0.55, "photo": 0.65, "phone": 0.4, "ip": 0.25}


def ring_signal(session_attrs: dict, rows: list[dict] | None = None) -> dict:
    """session_attrs: {"id","name","device_fp","ip","phone","photo_hash","status"}.
    Returns a Signal (agent "links", feature "ring"); cluster info in evidence["cluster"]."""
    if rows is None:
        from app import db
        rows = db.list_sessions()
    sid = session_attrs.get("id") or "NEW"
    rows = [r for r in rows if r["id"] != sid] + [{**session_attrs, "id": sid, "status": "pending", "result": None}]
    b = build(rows)
    G = b["G"]
    shared = [b["attrs"][n] for n in G.neighbors(sid)] if sid in G else []
    cid = b["node_cluster"].get(sid)
    cl = next((c for c in b["clusters"] if c["id"] == cid), None)

    details = []
    cues = []
    for a in sorted(shared, key=lambda a: -len(a["members"])):
        others = len(a["members"]) - 1
        cues.append(min(0.95, WEIGHT[a["kind"]] + 0.06 * (others - 1)))
        if a["kind"] == "photo":
            txt = f"Same ID photo as {others} application{'s' if others != 1 else ''} under different names"
        elif a["kind"] == "device":
            txt = f"Shares {a['label']} with {others} other application{'s' if others != 1 else ''}"
        elif a["kind"] == "ip":
            txt = f"Same {a['value']} block as {others} other application{'s' if others != 1 else ''}"
        else:
            txt = f"Phone number used by {others} other application{'s' if others != 1 else ''}"
        details.append(detail(KIND_LABEL[a["kind"]], txt, "bad" if a["kind"] in ("photo", "device") or others >= 3 else "warn"))

    if not shared:
        score, summary = 0.03, "No links to other applications"
        details.append(detail("Shared attributes", "none", "ok"))
    else:
        score = combine(cues)
        if cl and cl["size"] >= 3:
            score = max(score, cl["risk"])
            summary = f"Part of cluster {cl['id']}: {cl['size']} linked applications"
            if cl["opened"]:
                summary += f", {cl['opened']} accounts already opened"
            details.append(detail("Cluster", f"{cl['id']}: {cl['size']} applications, risk {cl['risk']:.2f}", "bad"))
            details.append(detail("Accounts already opened", str(cl["opened"]), "bad" if cl["opened"] else "info"))
        else:
            summary = "Shares " + ", ".join(KIND_LABEL[a["kind"]].lower() for a in shared) + " with another application"
    cluster = {"id": cl["id"], "size": cl["size"], "risk": cl["risk"]} if cl else None
    return make_signal("links", "Ring / link analysis", score, 0.8 if shared else 0.7, summary, details, METHOD,
                       features={"ring": score},
                       evidence={"cluster": cluster, "shared": [{"kind": a["kind"], "label": a["label"],
                                                                 "count": len(a["members"])} for a in shared]})
