"""Aktualisiert conditions.json für alle Touren der Schweiz: SLF-Lawinenbulletin, MeteoSchweiz-Lokalprognosen
für den Prognosepunkt (und Kammpunkt) jeder Tour (heute + 7 Tage, mit 10/90-%-Quantilen für Wind und Niederschlag), DAV/GeoSphere-Austria-Bergwetter für die Schweizer Regionen
(Berner/Glarner Alpen, Wallis/Tessin, Graubünden Nord und Süd), Schneehöhen-Messstationen, SLF-Schneekarte
entlang der Route (aus lines.json) und Wind in der freien Atmosphäre (Open-Meteo).
Nur Standardbibliothek + Pillow, eigenständige Datei.
Aufruf: python3 update_conditions.py <Ordner mit tours.json und lines.json>"""
import json, re, sys, os, subprocess, time, html, csv, gzip, io, urllib.request, urllib.parse, datetime as dt
from zoneinfo import ZoneInfo
ZH = ZoneInfo('Europe/Zurich')
from collections import defaultdict
import tourfmt

D = sys.argv[1] if len(sys.argv) > 1 else "out"
tours = tourfmt.load(f"{D}/tours.json")   # kompaktes Format, siehe tourfmt.py
# Vorstand: die bisherige conditions.json. Fällt eine Quelle aus, bleibt ihr letzter Abschnitt erhalten statt leer zu werden.
try:
    prev = json.load(open(f"{D}/conditions.json", encoding="utf-8"))
    print("Vorstand", prev.get("generated"))
except Exception as e:
    prev = {}; print("kein Vorstand", e, file=sys.stderr)
stale = []   # Abschnitte, die aus dem Vorstand stammen

def get(url, timeout=90):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "skitouren-planer/1.0", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                return gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
        except Exception as e:
            print("retry", i, url[:80], e, file=sys.stderr); time.sleep(3 + 4 * i)
    raise RuntimeError(url)

def strip(s):
    s = re.sub(r"<br\s*/?>", " ", s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()

# ---------------- SLF ----------------
LV = {"low": 1, "moderate": 2, "considerable": 3, "high": 4, "very_high": 5}
SUB = {"minus": -1, "neutral": 0, "plus": 1}
def fetch_slf():
    slf_raw = json.loads(get("https://aws.slf.ch/api/bulletin/caaml/de/json"))
    need = set(t["region"] for t in tours)
    regions, bulletins = {}, {}
    pub = valid = nxt = None
    for i, b in enumerate(slf_raw["bulletins"]):
        ratings = []
        for r in b.get("dangerRatings", []):
            v = LV.get(r.get("mainValue"))
            sub = SUB.get(((r.get("customData") or {}).get("CH") or {}).get("subdivision"), 0)
            el = r.get("elevation") or {}
            ratings.append(dict(v=v, s=sub, raw=r.get("mainValue"), lo=el.get("lowerBound"), hi=el.get("upperBound"), p=r.get("validTimePeriod")))
        vmax = max([(x["v"] or 0) * 3 + x["s"] for x in ratings] or [0])
        bid = str(i)
        for reg in b["regions"]:
            regions[reg["regionID"]] = [bid, vmax]
        pub = pub or b.get("publicationTime"); valid = valid or b.get("validTime"); nxt = nxt or b.get("nextUpdate")
        if not any(r["regionID"] in need for r in b["regions"]):
            continue
        probs = []
        for p in b.get("avalancheProblems", []):
            el = p.get("elevation") or {}
            cd = (p.get("customData") or {}).get("CH") or {}
            probs.append(dict(t=p.get("problemType"), lo=el.get("lowerBound"), hi=el.get("upperBound"), asp=p.get("aspects") or [],
                              p=p.get("validTimePeriod"), v=LV.get(p.get("dangerRatingValue")), s=SUB.get(cd.get("subdivision"), 0),
                              core=strip(cd.get("coreZoneText")), txt=strip(p.get("comment"))))
        wx = []
        for w in ((b.get("customData") or {}).get("CH") or {}).get("weather", []):
            ns = {str(n["elevationM"]): n["snowCm"] for n in w.get("newSnow", []) if n.get("elevationM") is not None}
            # ns: Neuschnee je gemeldeter Höhe (das SLF wechselt zwischen 1500/2500 und 2000/3000 m); ns1500/ns2500 für ältere Apps
            wx.append(dict(end=w["period"]["end"], wind=(w.get("wind") or {}).get("speedKmh"), dir=(w.get("wind") or {}).get("direction"),
                           ns1500=ns.get("1500"), ns2500=ns.get("2500"), ns=ns))
        tend = [dict(t=x.get("tendencyType"), txt=strip(x.get("comment"))) for x in (b.get("tendency") or [])]
        bulletins[bid] = dict(r=ratings, pr=probs, snow=strip((b.get("snowpackStructure") or {}).get("comment"))[:900],
                              wxf=strip((b.get("weatherForecast") or {}).get("comment")), wx=wx, tend=tend,
                              regions=[r["name"] for r in b["regions"]][:6], nregions=len(b["regions"]))
    slf = dict(pub=pub, valid=valid, next=nxt, regions=regions, bulletins=bulletins)
    print("SLF", pub, valid, "bulletins kept", len(bulletins))
    if len(regions) < 100 or not valid:
        raise RuntimeError("SLF-Bulletin unvollständig")
    return slf
try:
    slf = fetch_slf()
except Exception as e:
    if not prev.get("slf"): sys.exit(f"FEHLER: SLF-Bulletin nicht verfügbar ({e}) und kein Vorstand")
    print("SLF fehlgeschlagen, Vorstand bleibt:", e, file=sys.stderr); slf = prev["slf"]; stale.append("slf")

# ---------------- MeteoSwiss local forecast ----------------
PARAMS_H = ["fu3010h0", "fu3010h1", "dkl010h0", "tre200h0", "rre150h0", "sre000h0", "zprfr0hs", "nprolohs"]
# MeteoSchweiz-Quantile (Unsicherheit der Prognose): Wind 10/90 %, Böen 90 %, Niederschlag 10/90 %
PARAMS_Q = ["fu3q10h0", "fu3q90h0", "fu3q90h1", "rreq10h0", "rreq90h0"]
PARAMS_3 = ["rp0003i0"]
def fetch_wx():
    now = dt.datetime.now(dt.timezone.utc)
    run = None
    for back in range(0, 2):
        day = (now - dt.timedelta(days=back)).strftime("%Y%m%d")
        try:
            item = json.loads(get(f"https://data.geo.admin.ch/api/stac/v1/collections/ch.meteoschweiz.ogd-local-forecasting/items/{day}-ch"))
        except Exception:
            continue
        runs = defaultdict(dict)
        for k, a in item["assets"].items():
            m = re.match(r"vnut12\.lssw\.(\d{12})\.(\w+)\.csv", k)
            if m: runs[m.group(1)][m.group(2)] = a["href"]
        ok = [r for r, ps in runs.items() if all(p in ps for p in PARAMS_H + PARAMS_3)]
        okq = [r for r in ok if all(p in runs[r] for p in PARAMS_Q)]
        if okq: ok = okq
        if ok:
            run = max(ok); hrefs = runs[run]; break
    print("MeteoSwiss run", run)
    if not run:
        raise RuntimeError("kein vollständiger MeteoSchweiz-Prognoselauf gefunden")
    pids = sorted(set(t["wx"]["id"] for t in tours if t.get("wx")) | set(t["rx"]["id"] for t in tours if t.get("rx")))
    pat = "^(" + "|".join(pids) + ");"
    series = defaultdict(lambda: defaultdict(dict))  # pid -> param -> time -> value
    PQ = [p for p in PARAMS_Q if p in hrefs]
    for p in PARAMS_H + PARAMS_3 + PQ:
        cmd = f"curl -s --max-time 300 '{hrefs[p]}' | grep -E '{pat}'"
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout
        for line in out.splitlines():
            pid, _, t, v = line.split(";")[:4]
            try: series[pid][p][t] = float(v)
            except ValueError: pass
        print("  ", p, len(out.splitlines()))

    def local(tstr):  # UTC yyyymmddHHMM -> Europe/Zurich
        return dt.datetime.strptime(tstr, "%Y%m%d%H%M").replace(tzinfo=dt.timezone.utc).astimezone(ZH)

    points = {}
    for pid in pids:
        S = series[pid]
        byday = defaultdict(lambda: defaultdict(list))
        hourly = defaultdict(list)
        for p in PARAMS_H + PQ:
            for t, v in S[p].items():
                lt = local(t)
                byday[lt.strftime("%Y-%m-%d")][(p, lt.hour)].append(v)
        days = {}
        for d, vals in sorted(byday.items()):
            def series_h(p, h0, h1):
                return [vals[(p, h)][0] for h in range(h0, h1) if (p, h) in vals]
            win = lambda p: series_h(p, 8, 15)
            if len(win("fu3010h0")) < 5:
                continue
            night_pr = sum(series_h("rre150h0", 0, 8))
            fl = series_h("zprfr0hs", 0, 24)
            hr = []
            for h in range(6, 18):
                hr.append([h, *(round(vals[(p, h)][0], 1) if (p, h) in vals else None for p in ("fu3010h0", "fu3010h1", "dkl010h0", "tre200h0", "rre150h0", "sre000h0"))])
            # probability of precipitation (3h steps) in 08-15
            pp = []
            for t, v in S["rp0003i0"].items():
                lt = local(t)
                if lt.strftime("%Y-%m-%d") == d and 9 <= lt.hour <= 17: pp.append(v)
            dirs = win("dkl010h0"); wspd = win("fu3010h0")
            days[d] = dict(
                wind=round(max(wspd)), windAvg=round(sum(wspd) / len(wspd)), gust=round(max(win("fu3010h1"))),
                dir=round(dirs[wspd.index(max(wspd))]) if dirs and len(dirs) == len(wspd) else None,
                t9=round(vals[("tre200h0", 9)][0], 1) if ("tre200h0", 9) in vals else None,
                tmax=round(max(win("tre200h0")), 1), tmin=round(min(series_h("tre200h0", 0, 10) or [0]), 1),
                pr=round(sum(win("rre150h0")), 1), prNight=round(night_pr, 1), prDay=round(sum(series_h("rre150h0", 0, 24)), 1),
                pp=round(max(pp)) if pp else None,
                sun=round(sum(win("sre000h0")) / 60, 1), low=round(sum(win("nprolohs")) / max(1, len(win("nprolohs"))), 2),
                fl=round(vals[("zprfr0hs", 12)][0]) if ("zprfr0hs", 12) in vals else None,
                flMin=round(min(fl)) if fl else None,
                hr=hr)
            w24, g24 = series_h("fu3010h0", 0, 24), series_h("fu3010h1", 0, 24)   # Wind über den ganzen Tag (Schneeverfrachtung)
            if len(w24) >= 12: days[d]["w24"] = round(max(w24))
            if len(g24) >= 12: days[d]["g24"] = round(max(g24))
            # Unsicherheit 8–15 Uhr: [Wind q10, Wind q90, Böe q90, Niederschlag q10, Niederschlag q90]
            qw10, qw90, qg90, qr10, qr90 = (win(p) for p in PARAMS_Q)
            if PQ and qw10 and qw90 and qg90 and qr10 is not None and qr90 is not None:
                days[d]["q"] = [round(max(qw10)), round(max(qw90)), round(max(qg90)), round(sum(qr10), 1), round(sum(qr90), 1)]
        # heute + 7 Tage (ab Tag 4 als Vorschau, ohne Stundenwerte, damit die Datei klein bleibt)
        sel = sorted(days.items())[:8]
        for i, (d, v) in enumerate(sel):
            if i >= 4: v.pop("hr", None)
        points[pid] = dict(sel)
    ok_pts = sum(1 for v in points.values() if len(v) >= 3)
    if ok_pts < 0.8 * len(pids):
        raise RuntimeError(f"nur {ok_pts}/{len(pids)} Prognosepunkte mit Daten")
    return dict(run=run, points=points)
try:
    wx = fetch_wx(); points = wx["points"]   # free_wind() ergänzt diese Punkte
except Exception as e:
    if not prev.get("wx"): sys.exit(f"FEHLER: MeteoSchweiz-Prognose nicht verfügbar ({e}) und kein Vorstand")
    print("MeteoSchweiz fehlgeschlagen, Vorstand bleibt:", e, file=sys.stderr); wx = None; points = {}; stale.append("wx")

# ---------------- DAV / GeoSphere Austria Bergwetter ----------------
# Regionen mit Schweizer Anteil (id -> Seite alpenverein.de/bergwetter)
DAV_REGIONS = ("600028",   # Berner Alpen, Glarner Alpen, Schweizer Voralpen
               "600026",   # Aosta, Walliser Alpen, Tessin
               "600034",   # Bündner und Ötztaler Alpen Nord, Silvretta, Stubaier Alpen
               "600038")   # Ötztaler Alpen Süd, Ortler, Livigno-Alpen
dav = {}
try:
    s = get("https://www.alpenverein.de/bergwetter").decode("utf-8", "ignore")
    dec = json.JSONDecoder()
    regs = {}
    for rid in DAV_REGIONS:
        try:
            i = s.find('{"id":%s,' % rid)
            if i < 0:
                print("DAV Region fehlt", rid, file=sys.stderr); continue
            obj, _ = dec.raw_decode(s, i)
            days = {}
            for d, entries in sorted((obj.get("text_forecasts") or {}).items()):
                iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
                e = entries.get(rid) or next(iter(entries.values()), {}) or {}
                data = e.get("data") or {}
                blocks = {k: v for k, v in data.items() if re.match(r"\d+-\d+", k)}
                days[iso] = dict(title=e.get("title"), text=strip((e.get("text") or "").split('<span class="created"')[0]),
                                 blocks=blocks)
            regs[rid] = dict(name=obj.get("name"), days=days)
        except Exception as e:
            print("DAV Region", rid, "fehlgeschlagen", e, file=sys.stderr)
    dav["regions"] = regs
    if "600028" in regs:   # rückwärtskompatibel: bisherige Felder = Berner Alpen
        dav["region"] = regs["600028"]["name"]; dav["days"] = regs["600028"]["days"]
    try:
        texts = {}
        for m in re.finditer(r'"(\d{8})":\{"westalpen":', s):
            obj, _ = dec.raw_decode(s, m.end())
            d = m.group(1); iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            txt = obj.get("text") or ""
            txt = re.split(r"Letzte Aktualisierung", txt)[0]
            texts[iso] = dict(title=obj.get("title"), text=strip(txt.replace("\n", " ")))
        dav["westalpen"] = texts
    except Exception as e:
        print("DAV Westalpen fehlgeschlagen", e, file=sys.stderr)
    um = re.search(r"Letzte Aktualisierung durch den Wetterdienst der GeoSphere Austria[^<\"]*?(\d{2}\.\d{2}\.\d{4} um [\d:]+)", s)
    dav["updated"] = um.group(1) if um else None
except Exception as e:
    print("DAV failed", e, file=sys.stderr)
if not dav.get("regions") and (prev.get("dav") or {}).get("regions"):
    print("DAV: Vorstand bleibt", file=sys.stderr); dav = prev["dav"]; stale.append("dav")
print("DAV Regionen", {k: len(v["days"]) for k, v in (dav.get("regions") or {}).items()},
      "Tage", list((dav.get("days") or {}).keys()), "westalpen", list((dav.get("westalpen") or {}).keys()), "aktualisiert", dav.get("updated"))

# ---------------- Passstatus (TCS): offen/geschlossen, für Fahrzeit und Touren an Passstrassen ----------------
# Pro Pass [Status, Text]: "o" offen, "c" geschlossen, "r" anderes (z. B. eingeschränkt); Text nur, wenn nicht offen.
def fetch_passes():
    s = get("https://www.tcs.ch/de/tools/verkehrsinfo-verkehrslage/paesse-in-der-schweiz.php", timeout=60).decode("utf-8", "replace")
    p, ats = {}, []
    for it in s.split('<li class="item" data-search="')[1:]:
        h2 = re.search(r"<h2>(.*?)</h2>", it, re.S); st = re.search(r'alt="Status"\s*/>\s*([^<]+?)\s*<', it, re.S)
        if not h2 or not st: continue
        name = strip(h2.group(1)).split(",")[0].strip()
        word = st.group(1).strip().lower()
        code = "o" if word.startswith("offen") else "c" if word.startswith("geschlossen") else "r"
        info = re.search(r'status-additional-info">\s*(.*?)\s*</br>', it, re.S)
        p[name] = [code] if code == "o" else [code, strip(info.group(1)) if info else ""]
        a = re.search(r"Zuletzt aktualisiert am:\s*(\d\d)\.(\d\d)\.(\d{4}) (\d\d):(\d\d)", it)
        if a:
            d, mo, y, h, mi = map(int, a.groups())
            ats.append(dt.datetime(y, mo, d, h, mi, tzinfo=ZH).astimezone(dt.timezone.utc))
    if len(p) < 40: raise RuntimeError(f"nur {len(p)} Pässe gefunden")
    at = max(ats).strftime("%Y-%m-%dT%H:%M:%SZ") if ats else None
    return dict(src="TCS", at=at, p=p)
try:
    passes = fetch_passes()
    print("Passstatus", len(passes["p"]), "Pässe, Stand", passes["at"], "geschlossen:", sum(1 for v in passes["p"].values() if v[0] == "c"))
except Exception as e:
    print("Passstatus fehlgeschlagen, Vorstand bleibt:", e, file=sys.stderr); passes = prev.get("passes")
    if passes: stale.append("passes")

# ---------------- Schneehöhen (SLF IMIS + SLF Beobachter + MeteoSchweiz manuell) ----------------
def snow_stations():
    st = []
    now_utc = dt.datetime.now(dt.timezone.utc)
    try:
        meta = {m["code"]: m for m in json.loads(get("https://measurement-api.slf.ch/public/api/imis/stations")) if m.get("type") == "SNOW_FLAT"}
        last = {}
        for m in json.loads(get("https://measurement-api.slf.ch/public/api/imis/measurements", timeout=120)):
            if m.get("HS") is None or m["station_code"] not in meta: continue
            if m["station_code"] not in last or m["measure_date"] > last[m["station_code"]]["measure_date"]: last[m["station_code"]] = m
        for c, m in last.items():
            x = meta[c]
            st.append([x["label"], round(x["lat"], 4), round(x["lon"], 4), round(x["elevation"]), max(0, round(m["HS"])), "SLF IMIS", m["measure_date"]])
    except Exception as e:
        print("IMIS failed", e, file=sys.stderr)
    try:
        meta = {m["code"]: m for m in json.loads(get("https://measurement-api.slf.ch/public/api/study-plot/stations"))}
        for m in json.loads(get("https://measurement-api.slf.ch/public/api/study-plot/measurements")):
            x = meta.get(m["station_code"])
            if not x or m.get("HS") is None: continue
            st.append([x["label"], round(x["lat"], 4), round(x["lon"], 4), round(x["elevation"]), max(0, round(m["HS"])), "SLF Beobachter", m["measure_date"]])
    except Exception as e:
        print("SLF study plots failed", e, file=sys.stderr)
    try:
        raw = get("https://data.geo.admin.ch/ch.meteoschweiz.ogd-nime/ogd-nime_meta_stations.csv").decode("latin1")
        rows = list(csv.reader(io.StringIO(raw), delimiter=";"))
        hdr = rows[0]; ix = {k: hdr.index(k) for k in ("station_abbr", "station_name", "station_height_masl", "station_coordinates_wgs84_lat", "station_coordinates_wgs84_lon")}
        cands = []
        for r in rows[1:]:
            la, lo = float(r[ix["station_coordinates_wgs84_lat"]]), float(r[ix["station_coordinates_wgs84_lon"]])
            if 45.8 <= la <= 47.9 and 5.9 <= lo <= 10.6:   # ganze Schweiz
                cands.append((r[ix["station_abbr"]].lower(), r[ix["station_name"]], la, lo, float(r[ix["station_height_masl"]] or 0)))
        # Welche Stationen haben eine aktuelle Tagesdatei? (STAC-Katalog, seitenweise; spart Fehlversuche, z. B. Jungfraujoch)
        recent, url = {}, "https://data.geo.admin.ch/api/stac/v1/collections/ch.meteoschweiz.ogd-nime/items?limit=100"
        try:
            for _ in range(20):
                j = json.loads(get(url, timeout=60))
                for it in j.get("features", []):
                    href = next((a["href"] for k, a in it.get("assets", {}).items() if k.endswith("_d_recent.csv")), None)
                    if href: recent[it["id"].lower()] = href
                url = next((l["href"] for l in j.get("links", []) if l.get("rel") == "next"), None)
                if not url: break
        except Exception as e:
            recent = {}; print("STAC-Katalog nicht lesbar, alle Stationen versuchen", e, file=sys.stderr)
        if recent:
            n0 = len(cands); cands = [c for c in cands if c[0] in recent]
            print("MeteoSchweiz-Schneestationen mit Tagesdatei", len(cands), "von", n0)
        def one(c):
            abbr, name, la, lo, z = c
            try:
                href = recent.get(abbr) or f"https://data.geo.admin.ch/ch.meteoschweiz.ogd-nime/{abbr}/ogd-nime_{abbr}_d_recent.csv"
                txt = get(href, timeout=40).decode("latin1").strip().splitlines()
                h = txt[0].split(";"); k = h.index("hto000d0")
                for line in reversed(txt[1:]):
                    v = line.split(";")
                    if len(v) > k and v[k] not in ("", "-"):
                        d = dt.datetime.strptime(v[1], "%d.%m.%Y %H:%M")
                        if (now_utc.replace(tzinfo=None) - d).days > 3: return None
                        return [name, round(la, 4), round(lo, 4), round(z), max(0, round(float(v[k]))), "MeteoSchweiz", d.strftime("%Y-%m-%dT06:00:00Z")]
            except Exception:
                return None
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(8) as ex:
            for res in ex.map(one, cands):
                if res: st.append(res)
    except Exception as e:
        print("MeteoSchweiz snow failed", e, file=sys.stderr)
    # Duplikate (gleicher Ort, gleiche Höhe): neuere Messung behalten
    st.sort(key=lambda x: x[6], reverse=True)
    out = []
    for x in st:
        if any(abs(x[1] - y[1]) < 0.01 and abs(x[2] - y[2]) < 0.014 and abs(x[3] - y[3]) < 120 for y in out): continue
        out.append(x)
    return out
snow_st = snow_stations()
print("Schneestationen", len(snow_st))
if len(snow_st) < 50:
    old = (prev.get("snow") or {}).get("st") or []
    if len(old) < 50: sys.exit("FEHLER: zu wenige Schneehöhen-Messungen und kein Vorstand")
    print("Schneestationen: Vorstand bleibt", len(old), file=sys.stderr); snow_st = old; stale.append("snow")

# ---------------- SLF-Schneekarten (Modell OSHD, wie in White Risk): Schneehöhe + Neuschnee 24/48/72 h ----------------
def decode_polyline(s):
    """Google-Polyline (5 Stellen) -> [[lat, lon], ...] (gleich wie decode() in add_lines.py)."""
    pts, i, la, lo = [], 0, 0, 0
    while i < len(s):
        vals = []
        for _ in range(2):
            sh = r = 0
            while True:
                b = ord(s[i]) - 63; i += 1; r |= (b & 0x1f) << sh; sh += 5
                if b < 0x20: break
            vals.append(~(r >> 1) if r & 1 else r >> 1)
        la += vals[0]; lo += vals[1]; pts.append([la / 1e5, lo / 1e5])
    return pts

def snow_maps():
    from PIL import Image
    import math
    base = "https://snow-maps-hs.slf.ch/public"
    def fetch(url):
        req = urllib.request.Request(url, headers={"User-Agent": "skitouren-planer/1.0", "Origin": "https://whiterisk.ch"})
        with urllib.request.urlopen(req, timeout=120) as r:
            ext = json.loads(r.headers.get("ch.slf.snow-maps.extent"))
            return r.read(), ext, r.headers.get("ch.slf.snow-maps.valid-at")
    def scale(kind):
        st = json.loads(get(f"{base}/{kind}/map/colorscale"))["steps"]
        return st[0]["start"], st[-1]["start"]
    def load(url, kind):
        raw, ext, valid = fetch(url)
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
        lo, hi = scale(kind)
        return dict(px=im.load(), W=im.size[0], H=im.size[1], ext=ext, valid=valid, lo=lo, hi=hi)
    def merc(la, lo):
        return lo * 20037508.34 / 180, math.log(math.tan((90 + la) * math.pi / 360)) * 6378137
    def raw(m, la, lo):
        x, y = merc(la, lo); e = m["ext"]
        u = (x - e[0]) / (e[2] - e[0]); v = (e[3] - y) / (e[3] - e[1])
        if not (0 <= u <= 1 and 0 <= v <= 1): return None
        r, g, b, a = m["px"][min(m["W"] - 1, int(u * m["W"])), min(m["H"] - 1, int(v * m["H"]))]
        if b < 128: return (0.0, 0.0, False)                           # keine Daten = schneefrei
        return ((m["lo"] + r / 255 * (m["hi"] - m["lo"])) if r > 0 else 0.0, g / 255, True)
    def sample(m, la, lo):
        x = raw(m, la, lo)
        return x and x[:2]
    maps = {"hs": load(f"{base}/hs/map/HS1D-v2/current/encoded", "hs")}
    today = dt.datetime.now(ZH).date()
    for k in ("HN1D", "HN2D", "HN3D"):
        for back in (0, 1):
            try:
                maps[k] = load(f"{base}/hn/map/{k}/{(today - dt.timedelta(days=back)).isoformat()}/encoded", "hn"); break
            except Exception as e:
                print("Neuschneekarte", k, back, e, file=sys.stderr)
    def dens(ln, step=0.0015):
        out = []
        for (a1, o1), (a2, o2) in zip(ln, ln[1:]):
            n = max(1, int(math.hypot((a2 - a1) * 1.0, (o2 - o1) * 0.69) / step))
            out += [(a1 + (a2 - a1) * i / n, o1 + (o2 - o1) * i / n) for i in range(n)]
        return out + [tuple(ln[-1])]
    lines = {}   # Routenlinien {id: {"p": Polyline}} aus lines.json
    if os.path.exists(f"{D}/lines.json"):
        try: lines = json.load(open(f"{D}/lines.json"))
        except Exception as e: print("lines.json nicht lesbar", e, file=sys.stderr)
    # Abgleich mit Messstationen: Die Karte (Pixel ca. 365 m) liegt oft unter den Messungen, besonders in den Voralpen.
    # Abweichung je Station (Messung minus Karte am Stationsort, nur Messungen der letzten 30 h) wird auf nahe Punkte
    # der Route übertragen: höchstens 6 km und ±300 m Höhe, Gewicht nach Abstand und Höhe, gedämpft (W0 im Nenner).
    R0, RK, DMAX, ZMAX, W0 = 2.5, 150.0, 6.0, 300.0, 0.5
    now = dt.datetime.now(dt.timezone.utc)
    resid = []
    for x in snow_st:
        try: age = (now - dt.datetime.strptime(x[6][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc)).total_seconds()
        except Exception: continue
        m = raw(maps["hs"], x[1], x[2])
        if age > 30 * 3600 or not m or not m[2]: continue
        resid.append((x[1], x[2], x[3], x[4] - m[0], x[0], x[4]))
    print("Schneekarte: Stationen für Abgleich", len(resid), "Median Messung minus Karte",
          sorted(r[3] for r in resid)[len(resid) // 2] if resid else None)
    grid = defaultdict(list)   # Raster ca. 6,7 × 6,5 km: Nachbarzellen decken 6 km ab
    for i, r in enumerate(resid): grid[(int(r[0] // 0.06), int(r[1] // 0.085))].append(i)
    def km(la1, lo1, la2, lo2):
        return math.hypot((la1 - la2) * 111.2, (lo1 - lo2) * 111.2 * math.cos(math.radians(la1)))
    def fix(x, la, lo, z, wsum):
        """Kartenwert x=(cm, Bedeckung, Daten) am Punkt mit Höhe z an nahe Stationen angleichen → (cm, Bedeckung)."""
        v, c, ok = x
        if not ok or z is None or not resid: return v, c
        num = den = 0.0
        gy, gx = int(la // 0.06), int(lo // 0.085)
        for i in (i for a in (-1, 0, 1) for b in (-1, 0, 1) for i in grid.get((gy + a, gx + b), ())):
            sla, slo, sz, r = resid[i][:4]
            dz = z - sz
            if abs(dz) > ZMAX: continue
            d = km(la, lo, sla, slo)
            if d > DMAX: continue
            w = math.exp(-(d / R0) ** 2) * math.exp(-(dz / RK) ** 2)
            num += w * r; den += w; wsum[i] = wsum.get(i, 0) + w
        if not den: return v, c
        v2 = max(0.0, v + num / (den + W0))
        if v2 > v: c = max(c, min(1.0, max(0.0, (v2 - 5) / 25)))
        elif v > 0: c = c * v2 / v
        return v2, c
    res, nfix = {}, 0
    for t in tours:
        try: ln = decode_polyline((lines.get(t["id"]) or {}).get("p") or "")
        except Exception: ln = []
        prh = ((lines.get(t["id"]) or {}).get("pr") or {}).get("h") or []
        pts = dens(ln) if len(ln) >= 2 else [tuple(t["startLL"]), tuple(t["summit"])]
        z0, z1 = t.get("startElev"), t.get("elev")
        def zat(i):
            f = i / max(1, len(pts) - 1)
            if len(prh) >= 2: return prh[min(len(prh) - 1, round(f * (len(prh) - 1)))]
            return z0 + f * (z1 - z0) if z0 is not None and z1 is not None else None
        wsum = {}
        hs0 = [(raw(maps["hs"], la, lo), la, lo, zat(i)) for i, (la, lo) in enumerate(pts)]
        hs0 = [x for x in hs0 if x[0]]
        if not hs0: continue
        hs = [fix(x, la, lo, z, wsum) for x, la, lo, z in hs0]
        vals = [x[0] for x in hs]; cov = [x[1] for x in hs]
        r0 = raw(maps["hs"], *t["startLL"]); r1 = raw(maps["hs"], *t["summit"])
        s0 = fix(r0, *t["startLL"], z0, wsum) if r0 else (0, 0)
        s1 = fix(r1, *t["summit"], z1, wsum) if r1 else (0, 0)
        hn = []
        for k in ("HN1D", "HN2D", "HN3D"):
            if k in maps:
                v = [sample(maps[k], la, lo) for la, lo in pts]; v = [x[0] for x in v if x]
                hn.append(round(max(v)) if v else None)
            else: hn.append(None)
        row = [round(s0[0]), round(s1[0]), round(min(vals)), round(sum(vals) / len(vals)), round(max(vals)),
               round(100 * sum(cov) / len(cov))] + hn
        # Station mit dem grössten Einfluss, wenn der Abgleich am Start oder im Mittel spürbar ist (≥ 3 cm)
        d0 = abs(s0[0] - (r0[0] if r0 else 0)); dm = abs(sum(vals) / len(vals) - sum(x[0][0] for x in hs0) / len(hs0))
        if wsum and max(d0, dm) >= 3:
            i = max(wsum, key=wsum.get); sla, slo, _, _, name, cm = resid[i]
            row.append([name, cm, round(km(*t["startLL"], sla, slo), 1)]); nfix += 1
        res[t["id"]] = row
    print("Schneekarte: Touren mit Abgleich ≥ 3 cm", nfix)
    return dict(v=2, cols=["start", "top", "min", "mean", "max", "covPct", "hn1", "hn2", "hn3", "st"], hsValid=maps["hs"]["valid"],
                hnValid=(maps.get("HN1D") or {}).get("valid"), tours=res)
try:
    snowmap = snow_maps()
    print("SLF-Schneekarte", snowmap["hsValid"], "Neuschnee", snowmap["hnValid"], "Touren", len(snowmap["tours"]))
except Exception as e:
    print("SLF-Schneekarte fehlgeschlagen", e, file=sys.stderr); snowmap = None
    if prev.get("snowmap"): print("SLF-Schneekarte: Vorstand bleibt", file=sys.stderr); snowmap = prev["snowmap"]; stale.append("snowmap")

# ---------------- Wind in der freien Atmosphäre (Bergwetter, Kammwind) ----------------
def free_wind():
    po = {}
    for t in tours:
        if t.get("wx"): po[t["wx"]["id"]] = t["wx"]
    ids = list(po)
    n, ok, CH = 0, 0, 100   # höchstens 100 Orte pro Anfrage
    chunks = [ids[c:c + CH] for c in range(0, len(ids), CH)]
    for ci, part in enumerate(chunks):
        if ci: time.sleep(1)
        try:
            q = urllib.parse.urlencode(dict(latitude=",".join(str(po[i]["la"]) for i in part), longitude=",".join(str(po[i]["lo"]) for i in part),
                hourly="wind_speed_850hPa,wind_speed_700hPa,wind_speed_600hPa,wind_direction_700hPa", timezone="Europe/Zurich", forecast_days="8"))
            arr = json.loads(get("https://api.open-meteo.com/v1/forecast?" + q, timeout=120))
            if isinstance(arr, dict): arr = [arr]
            for pid, loc in zip(part, arr):
                h = loc.get("hourly") or {}
                rows, fx = {}, {}
                for j, ts in enumerate(h.get("time", [])):
                    d, hh = ts[:10], int(ts[11:13])
                    m = fx.setdefault(d, [None, None, None])   # Tagesmaximum 850/700/600 hPa über 24 h (Verfrachtung)
                    for i, k in enumerate(("wind_speed_850hPa", "wind_speed_700hPa", "wind_speed_600hPa")):
                        if h[k][j] is not None and (m[i] is None or h[k][j] > m[i]): m[i] = h[k][j]
                    if 8 <= hh <= 14:   # nur das Tourenfenster (die Seite rechnet den Kammwind 8–14 Uhr)
                        rows.setdefault(d, []).append([hh] + [None if h[k][j] is None else round(h[k][j]) for k in ("wind_speed_850hPa", "wind_speed_700hPa", "wind_speed_600hPa", "wind_direction_700hPa")])
                for d, r in rows.items():
                    if pid in points and d in points[pid]: points[pid][d]["fa"] = r; n += 1
                for d, m in fx.items():
                    if pid in points and d in points[pid] and None not in m:
                        points[pid][d].update(fx85=round(m[0]), fx70=round(m[1]), fx60=round(m[2]))
            ok += 1
        except Exception as e:
            print("Kammwind Block", ci + 1, "von", len(chunks), "fehlgeschlagen", str(e)[:100], file=sys.stderr)
    return n, ok, len(chunks)
try:
    if wx is None: raise RuntimeError("übersprungen, Wetter aus dem Vorstand enthält den Kammwind schon")
    n, ok, nch = free_wind()
    print("Kammwind (freie Atmosphäre): Tage", n, "Blöcke ok", ok, "von", nch)
except Exception as e:
    print("Kammwind fehlgeschlagen", e, file=sys.stderr)

def pack_wx(w):
    """Wetterpunkte spaltenweise packen (wx.pk = 1, halbiert die Datei): pro Punkt und Tag eine Liste
    [Werte in der Reihenfolge von cols, q, hr, fa]. hr/fa: [erste Stunde, Breite, Werte ohne Stundenspalte …] bei lückenlosen
    Stunden, sonst [-1, Breite inkl. Stunde, Zeilen …]. Ganzzahlige Werte ohne ".0". Die Seite entpackt beim Laden."""
    num = lambda x: int(x) if isinstance(x, float) and x.is_integer() else x
    first = ["wind", "windAvg", "gust", "dir", "t9", "tmax", "tmin", "pr", "prNight", "prDay", "pp", "sun", "low", "fl", "flMin"]
    keys = {k for p in w["points"].values() for d in p.values() for k in d if k not in ("q", "hr", "fa")}
    cols = [k for k in first if k in keys] + sorted(keys - set(first))
    def rows(rs):
        if not rs: return None
        wd = len(rs[0])
        if any(len(r) != wd for r in rs): rs = [r[:wd] + [None] * (wd - len(r)) for r in rs]
        hs = [r[0] for r in rs]
        if all(isinstance(h, int) for h in hs) and hs == list(range(hs[0], hs[0] + len(hs))):
            return [hs[0], wd - 1] + [num(v) for r in rs for v in r[1:]]
        return [-1, wd] + [num(v) for r in rs for v in r]
    pts = {}
    for pid, days in w["points"].items():
        pts[pid] = {d: [num(v.get(k)) for k in cols] + [[num(x) for x in v["q"]] if v.get("q") else None, rows(v.get("hr")), rows(v.get("fa"))]
                    for d, v in days.items()}
    return {**{k: v for k, v in w.items() if k != "points"}, "pk": 1, "cols": cols, "points": pts}

cond = dict(generated=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), slf=slf,
            wx=pack_wx(wx) if wx is not None else prev["wx"], dav=dav,
            snow=dict(cols=["name", "lat", "lon", "elev", "hs", "src", "date"], st=snow_st), snowmap=snowmap)
if passes: cond["passes"] = passes
if stale: cond["stale"] = stale
# Bulletin und Wetter beide alt: Zeitstempel nicht auffrischen, damit die Seite „Daten älter als 20 Stunden“ richtig anzeigt
if "slf" in stale and "wx" in stale and prev.get("generated"): cond["generated"] = prev["generated"]
tmp = f"{D}/conditions.json.tmp"
json.dump(cond, open(tmp, "w"), ensure_ascii=False, separators=(",", ":"))
os.replace(tmp, f"{D}/conditions.json")
print("conditions.json", os.path.getsize(f"{D}/conditions.json"), "aus dem Vorstand:", stale or "nichts")
# Bulletin oder Wetter nur aus dem Vorstand: Datei ist geschrieben (bleibt nutzbar), der Lauf meldet aber einen Fehler (GitHub-Mail)
if "slf" in stale or "wx" in stale:
    sys.exit(f"FEHLER: aus dem Vorstand übernommen: {', '.join(stale)}")
