"""Reads the CleanNode Firebase Realtime Database over REST and normalizes it
into the snapshot shape the dashboard consumes. Falls back to a realistic
simulator when Firebase is unreachable or empty."""
import os
import time
import asyncio
from datetime import datetime, timezone

from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parent / ".env")

import requests
import google.auth.transport.requests
from google.oauth2 import service_account

import simulator

FIREBASE_URL = os.environ.get("FIREBASE_DB_URL", "").rstrip("/")
FIREBASE_SECRET = os.environ.get("FIREBASE_DB_SECRET", "") or None

# Bengaluru administrative area metadata with official BBMP Ward Identifiers and Zones
AREA_META = {
    "Jayanagar": {
        "name": "Jayanagar",
        "ward_no": "Ward 153",
        "zone": "South Zone",
        "display_name": "Ward 153 - Jayanagar (South Zone)",
        "lat": 12.9250,
        "lng": 77.5938,
    },
    "Cubbon_Park": {
        "name": "Cubbon Park",
        "ward_no": "Ward 111",
        "zone": "East Zone",
        "display_name": "Ward 111 - Cubbon Park (East Zone)",
        "lat": 12.9763,
        "lng": 77.5929,
    },
    "Indiranagar": {
        "name": "Indiranagar",
        "ward_no": "Ward 80",
        "zone": "East Zone",
        "display_name": "Ward 80 - Indiranagar (East Zone)",
        "lat": 12.9784,
        "lng": 77.6408,
    },
    "Koramangala": {
        "name": "Koramangala",
        "ward_no": "Ward 151",
        "zone": "South Zone",
        "display_name": "Ward 151 - Koramangala (South Zone)",
        "lat": 12.9352,
        "lng": 77.6245,
    },
    "Whitefield": {
        "name": "Whitefield",
        "ward_no": "Ward 84",
        "zone": "Mahadevapura Zone",
        "display_name": "Ward 84 - Whitefield (Mahadevapura Zone)",
        "lat": 12.9698,
        "lng": 77.7499,
    },
}

FACILITY_ID_ALIAS = {
    "CN-BLR-01": "Jayanagar_BBMP_01",
    "CN-BLR-02": "Jayanagar_BBMP_02",
    "CN-BLR-03": "Jayanagar_BBMP_03",
    "CN-BLR-04": "Cubbon_Park_BBMP_01",
    "CN-BLR-05": "Cubbon_Park_BBMP_02",
}

_cache = {"data": None, "ts": 0.0}
_CACHE_TTL = 25.0  # seconds

_token_cache = {"token": None, "expiry": 0.0}

_session = requests.Session()
_adapter = requests.adapters.HTTPAdapter(pool_connections=10, pool_maxsize=20, max_retries=2)
_session.mount("https://", _adapter)
_session.mount("http://", _adapter)

def get_firebase_auth_headers():
    global _token_cache
    now = time.time()
    if _token_cache["token"] and now < (_token_cache["expiry"] - 120):
        return {"Authorization": f"Bearer {_token_cache['token']}"}

    sa_candidates = [
        os.getenv("GOOGLE_APPLICATION_CREDENTIALS", ""),
        str(Path(__file__).resolve().parent / "firebase-service-account.json"),
        str(Path("c:/Users/LENOVO/Desktop/Project/admin_web-dashboard/backend/firebase-service-account.json")),
        "firebase-service-account.json",
    ]
    sa_file = next((f for f in sa_candidates if f and os.path.exists(f)), None)
    if not sa_file:
        return {"Authorization": f"Bearer {_token_cache['token']}"} if _token_cache["token"] else {}

    try:
        creds = service_account.Credentials.from_service_account_file(
            sa_file,
            scopes=[
                "https://www.googleapis.com/auth/userinfo.email",
                "https://www.googleapis.com/auth/firebase.database",
            ],
        )
        req = google.auth.transport.requests.Request()
        creds.refresh(req)
        _token_cache["token"] = creds.token
        _token_cache["expiry"] = creds.expiry.timestamp() if creds.expiry else (now + 3500)
        return {"Authorization": f"Bearer {creds.token}"}
    except Exception as e:
        print(f"[firebase] token refresh error: {e}")
        if _token_cache["token"]:
            return {"Authorization": f"Bearer {_token_cache['token']}"}
        return {}


def _auth_params():
    return {"auth": FIREBASE_SECRET} if FIREBASE_SECRET else {}


def _get(path: str, params=None):
    url = f"{FIREBASE_URL}/{path}.json"
    p = _auth_params()
    if params:
        p.update(params)
    headers = get_firebase_auth_headers()
    r = _session.get(url, params=p, headers=headers, timeout=12)
    if r.status_code != 200:
        raise RuntimeError(f"Firebase GET {path} -> {r.status_code}")
    return r.json()


def _to_ms(ts):
    """ISO string -> epoch ms."""
    if ts is None:
        return None
    if isinstance(ts, (int, float)):
        return int(ts)
    s = str(ts).strip().replace(" ", "T", 1) if " " in str(ts) and "T" not in str(ts) else str(ts)
    for fmt in None, "iso":
        pass
    try:
        return int(datetime.fromisoformat(s).timestamp() * 1000)
    except Exception:
        try:
            return int(datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").timestamp() * 1000)
        except Exception:
            return None


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def _pretty_name(fid: str) -> str:
    return fid.replace("_BBMP_", " BBMP-").replace("_", " ")


def _norm_alert(alert):
    a = (alert or "").strip()
    if a in ("", "Normal", "None"):
        return "None"
    return a


def _norm_ml(ml: dict) -> dict:
    ml = ml or {}
    pm = ml.get("predictive_maintenance", {}) or {}
    uf = ml.get("usage_forecast", {}) or {}
    ma = ml.get("multisensor_anomaly", {}) or {}
    return {
        "predictive_maintenance": {
            "risk": pm.get("risk", "Low"),
            "risk_score": _num(pm.get("risk_score", 0)),
            "reasons": pm.get("reasons", []) or [],
            "updated": _to_ms(pm.get("updated_at")) or 0,
        },
        "usage_forecast": {
            "current_usage": _num(uf.get("current_usage", 0)),
            "predicted_usage": _num(uf.get("predicted_usage", 0)),
            "trend": uf.get("trend", "stable"),
            "confidence": _num(uf.get("confidence", 0)),
            "historical_samples": int(_num(uf.get("historical_samples", 0))),
            "updated": _to_ms(uf.get("updated_at")) or 0,
        },
        "multisensor_anomaly": {
            "anomaly_detected": bool(ma.get("anomaly_detected", False)),
            "severity": ma.get("severity", "None"),
            "severity_score": _num(ma.get("severity_score", 0)),
            "anomalies": ma.get("anomalies", []) or [],
            "sensors_checked": ma.get("sensors_checked", []) or [],
            "updated": _to_ms(ma.get("updated_at")) or 0,
        },
    }


def _norm_cubicle(block_id: str, cid: str, raw: dict) -> dict:
    occ_count = _num(raw.get("occupancy_count", raw.get("occupancy", 0)))
    return {
        "id": f"{block_id}/{cid}",
        "block": block_id,
        "cubicle": cid,
        "temperature": round(_num(raw.get("temperature")), 1),
        "humidity": round(_num(raw.get("humidity")), 1),
        "gas": round(_num(raw.get("gas")), 1),
        "occupancy": occ_count > 0,
        "occupancy_count": occ_count,
        "water_status": raw.get("water_status", "OK"),
        "hours_since_cleaned": round(_num(raw.get("hours_since_cleaned")), 1),
        "PCI": round(_num(raw.get("PCI")), 1),
        "alert": _norm_alert(raw.get("alert")),
        "ml": _norm_ml(raw.get("ml")),
        "last_updated": _to_ms(raw.get("last_updated") or raw.get("timestamp")) or 0,
    }


def _build_from_firebase() -> dict:
    facilities_raw = _get("facilities") or {}
    if not facilities_raw:
        raise RuntimeError("Firebase facilities empty")

    facilities = {}
    areas = {}
    for fid, fac in facilities_raw.items():
        blocks = (fac or {}).get("blocks", {}) or {}
        cubicles = {}
        area_id = None
        block_names = []
        for bid, block in blocks.items():
            block_names.append(bid)
            for cid, raw in (block.get("cubicles", {}) or {}).items():
                nc = _norm_cubicle(bid, cid, raw)
                cubicles[nc["id"]] = nc
                area_id = area_id or raw.get("area_id")
        area_id = area_id or fid.split("_BBMP_")[0]
        meta = AREA_META.get(area_id, {
            "name": area_id.replace("_", " "),
            "ward_no": "Ward 153",
            "zone": "South Zone",
            "display_name": f"{area_id.replace('_', ' ')}",
            "lat": 12.9250,
            "lng": 77.5938,
        })
        facilities[fid] = {
            "id": fid,
            "name": _pretty_name(fid),
            "area": area_id,
            "area_name": meta.get("display_name", meta["name"]),
            "ward": meta.get("ward_no", "Ward 153"),
            "zone": meta.get("zone", "South Zone"),
            "blocks": sorted(block_names),
            "cubicles": cubicles,
        }
        areas.setdefault(area_id, {
            "id": area_id,
            "name": meta.get("display_name", meta["name"]),
            "ward": meta.get("ward_no", "Ward 153"),
            "zone": meta.get("zone", "South Zone"),
            "lat": meta.get("lat"),
            "lng": meta.get("lng"),
            "facilities": [],
        })
        areas[area_id]["facilities"].append(fid)

    # Propagate any mobile-synced clean states (e.g. from CN-BLR-01 or top-level facility sync)
    for raw_fid, raw_fac in facilities_raw.items():
        target_fid = FACILITY_ID_ALIAS.get(raw_fid, raw_fid)
        if target_fid in facilities and isinstance(raw_fac, dict):
            top_pci = raw_fac.get("pciScore")
            top_band = str(raw_fac.get("cleanlinessBand", "")).upper()
            if top_pci and (top_band == "CLEAN" or _num(top_pci) >= 75):
                for nc in facilities[target_fid]["cubicles"].values():
                    nc["PCI"] = round(_num(top_pci), 1)
                    nc["cleanlinessStatus"] = "Clean"
                    nc["alert"] = "None"
                    nc["hours_since_cleaned"] = 0.0

    # Assignments & Active Duties
    assignments = {}
    raw_assignments = dict(_get("assignments") or {})
    raw_active = dict(_get("active_duties") or {})
    # Merge active_duties from mobile app
    for did, ad in raw_active.items():
        if isinstance(ad, dict) and did not in raw_assignments:
            raw_assignments[did] = ad

    for did, duty in raw_assignments.items():
        if not isinstance(duty, dict):
            continue
        fid = duty.get("facility_id", "") or duty.get("facilityId", "")
        fid = FACILITY_ID_ALIAS.get(fid, fid)
        proof = duty.get("proof_photo") or duty.get("proofPhotoUri")
        assignments[did] = {
            "id": did,
            "facility_id": fid,
            "facility_name": duty.get("facility_name") or duty.get("facilityName", _pretty_name(fid)),
            "area_id": duty.get("area_id", fid.split("_BBMP_")[0]),
            "block_id": duty.get("block_id", "Mens"),
            "cubicle_id": duty.get("cubicle_id") or duty.get("cubicle", "Cubicle_1"),
            "staff_name": duty.get("staff") or duty.get("staff_name") or duty.get("assignedStaffName", "Unassigned"),
            "staff_uid": duty.get("staff_uid", ""),
            "staff_response": duty.get("staff_response", "Accepted" if duty.get("status") in ("Completed", "In Progress") else "Pending"),
            "status": "Completed" if str(duty.get("status", "")).upper() == "COMPLETED" else duty.get("status", "Dispatched"),
            "priority": duty.get("priority", "Medium"),
            "pci_at_dispatch": _num(duty.get("pci_at_dispatch", 0)),
            "alert_at_dispatch": _norm_alert(duty.get("alert_at_dispatch")),
            "assigned_by": duty.get("assigned_by", "Auto-Dispatch"),
            "assigned_time": _to_ms(duty.get("assigned_time") or duty.get("dispatchTime")),
            "started_time": _to_ms(duty.get("started_time") or duty.get("acceptedTime")),
            "completed_time": _to_ms(duty.get("completed_time") or duty.get("completedTime")),
            "proof_photo": proof,
            "verification": duty.get("verification") or ("Pending" if proof else None),
            "verify_note": duty.get("verify_note", ""),
            "remarks": duty.get("remarks") or duty.get("proofNotes", ""),
            "escalation_log": duty.get("escalation_log", []),
        }

    history = _build_history()

    return {
        "source": "firebase",
        "last_sync": int(time.time() * 1000),
        "areas": areas,
        "facilities": facilities,
        "assignments": assignments,
        "history": history,
    }


def _build_history(max_samples: int = 900) -> list:
    """Flatten history/{date}/{area}/{facility}/{block}/{cubicle}/{time} -> list."""
    out = []
    try:
        dates = _get("history", params={"shallow": "true"}) or {}
    except Exception:
        return out
    for date in sorted(dates.keys())[-1:]:
        try:
            tree = _get(f"history/{date}") or {}
        except Exception:
            continue
        for area_id, facs in (tree or {}).items():
            for fid, blocks in (facs or {}).items():
                for bid, cubs in (blocks or {}).items():
                    for cid, samples in (cubs or {}).items():
                        for _tk, pkt in (samples or {}).items():
                            if not isinstance(pkt, dict):
                                continue
                            occ = _num(pkt.get("occupancy_count", pkt.get("occupancy", 0)))
                            out.append({
                                "timestamp": _to_ms(pkt.get("timestamp") or pkt.get("last_updated")) or 0,
                                "area_id": area_id,
                                "facility_id": fid,
                                "block": bid,
                                "cubicle": cid,
                                "PCI": round(_num(pkt.get("PCI")), 1),
                                "gas": round(_num(pkt.get("gas")), 1),
                                "humidity": round(_num(pkt.get("humidity")), 1),
                                "temperature": round(_num(pkt.get("temperature")), 1),
                                "occupancy": occ > 0,
                                "occupancy_count": occ,
                                "water_status": pkt.get("water_status", "OK"),
                                "alert": _norm_alert(pkt.get("alert")),
                            })
    out.sort(key=lambda x: x["timestamp"], reverse=True)
    return out[:max_samples]


async def get_snapshot(force: bool = False) -> dict:
    now = time.time()
    if not force and _cache["data"] and (now - _cache["ts"] < _CACHE_TTL):
        return _cache["data"]
    data = None
    if FIREBASE_URL:
        try:
            data = await asyncio.to_thread(_build_from_firebase)
        except Exception as e:
            print(f"[firebase] fetch error: {e}")
            data = None
    if data is None:
        # Keep serving existing live Firebase data during temporary network spikes
        if _cache["data"] and _cache["data"].get("source") == "firebase":
            _cache["ts"] = now - (_CACHE_TTL / 2)  # retry again in half TTL
            return _cache["data"]
        data = simulator.build_snapshot()
    _cache["data"] = data
    _cache["ts"] = now
    return data

# Application metadata persistence. Firebase is optional for demo mode: when the
# database is unavailable these writes remain in-process and the snapshot reports DEMO.
_memory = {"settings": {}, "staff": {}, "assignments_manual": {}, "assignment_overrides": {}, "alert_acks": {}}

def _write(path, value):
    if not FIREBASE_URL: raise RuntimeError("Firebase URL is not configured")
    headers = get_firebase_auth_headers()
    r = _session.put(f"{FIREBASE_URL}/{path}.json", params=_auth_params(), headers=headers, json=value, timeout=12)
    if r.status_code not in (200,201,204): raise RuntimeError(f"Firebase PUT {path} -> {r.status_code}")

def _delete(path):
    if not FIREBASE_URL: raise RuntimeError("Firebase URL is not configured")
    headers = get_firebase_auth_headers()
    r = _session.delete(f"{FIREBASE_URL}/{path}.json", params=_auth_params(), headers=headers, timeout=12)
    if r.status_code not in (200,204): raise RuntimeError(f"Firebase DELETE {path} -> {r.status_code}")

async def get_collection(name):
    try:
        if FIREBASE_URL:
            raw = await asyncio.to_thread(_get, name)
            if isinstance(raw, dict): return [dict(v, id=v.get("id", k)) if isinstance(v, dict) else {"id": k} for k,v in raw.items()]
    except Exception: pass
    return list(_memory.get(name, {}).values())

async def upsert(name, key, value):
    doc = dict(value); doc.setdefault("id", key); _memory.setdefault(name,{})[key] = doc
    if FIREBASE_URL:
        try: await asyncio.to_thread(_write, f"{name}/{key}", doc)
        except Exception: pass

async def delete(name, key):
    _memory.setdefault(name,{}).pop(key,None)
    if FIREBASE_URL:
        try: await asyncio.to_thread(_delete, f"{name}/{key}")
        except Exception: pass

async def get_settings(default):
    merged = {k:v for k,v in default.items() if k != "_id"}
    try:
        if FIREBASE_URL:
            raw = await asyncio.to_thread(_get, "settings/thresholds")
            if isinstance(raw,dict): merged.update(raw)
    except Exception: pass
    merged.update(_memory.get("settings",{}))
    return merged

async def save_settings(doc):
    _memory["settings"] = dict(doc)
    if FIREBASE_URL:
        try: await asyncio.to_thread(_write, "settings/thresholds", doc)
        except Exception: pass

async def ensure_defaults(settings, staff):
    current = await get_collection("staff")
    if not current:
        for i,name in enumerate(staff,1): await upsert("staff", f"staff-{i}", {"id":f"staff-{i}","name":name,"phone":""})
