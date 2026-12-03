"""Kompaktes Format von web/tours.json (kleinere Datei für App und Web-App). Die Seite entpackt beim Laden (expandTours).
Gepackt wird nur Redundantes:
- sac: "187/2731" statt der ganzen SAC-Adresse (auch in desc[][2])
- wx/rx: [id, Name, Höhe, lat, lon, km] statt Objekt; rx fehlt, wenn gleich wx
- Standardwerte fehlen: lift "", park null, startEst false, same false, parkLL = startLL
load() nimmt beide Formate an und gibt immer das volle Format zurück; save() schreibt kompakt."""
import json, re

SAC = 'https://www.sac-cas.ch/de/huetten-und-touren/sac-tourenportal/'
SAC_RE = re.compile(r'https://www\.sac-cas\.ch/de/huetten-und-touren/sac-tourenportal/(\d+)/skitouren/(\d+)$')
PT = ('id', 'name', 'h', 'la', 'lo', 'km')

def _sac_long(s): return s if not s or s.startswith('http') else SAC + s.replace('/', '/skitouren/', 1)
def _sac_short(s):
    m = SAC_RE.match(s or '')
    return f'{m.group(1)}/{m.group(2)}' if m else s
def _pt_obj(p): return dict(zip(PT, p)) if isinstance(p, list) else p
def _pt_arr(p): return [p.get(k) for k in PT] if isinstance(p, dict) else p

def expand(T):
    for t in T:
        t['sac'] = _sac_long(t.get('sac'))
        for d in t.get('desc') or []:
            if len(d) > 2: d[2] = _sac_long(d[2])
        t['wx'] = _pt_obj(t.get('wx'))
        t['rx'] = _pt_obj(t['rx']) if t.get('rx') else t['wx']
        t.setdefault('lift', ''); t.setdefault('park', None); t.setdefault('startEst', False)
        if 'parkLL' not in t: t['parkLL'] = t.get('startLL')
    return T

def compact(T):
    out = []
    for t in T:
        c = dict(t)
        c['sac'] = _sac_short(c.get('sac'))
        if c.get('desc'): c['desc'] = [[*d[:2], _sac_short(d[2]), *d[3:]] if len(d) > 2 else d for d in c['desc']]
        if c.get('rx') == c.get('wx'): c.pop('rx', None)
        c['wx'] = _pt_arr(c.get('wx'))
        if c.get('rx'): c['rx'] = _pt_arr(c['rx'])
        for k, v in (('lift', ''), ('park', None), ('startEst', False), ('same', False)):
            if k in c and c[k] == v: c.pop(k)
        if c.get('parkLL') == c.get('startLL'): c.pop('parkLL', None)
        out.append(c)
    return out

def load(path): return expand(json.load(open(path)))

def save(T, path):
    json.dump(compact(T), open(path, 'w'), ensure_ascii=False, separators=(',', ':'))
