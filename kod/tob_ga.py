"""TOB-Skor v3 icin %95 guven araligi: kategori icinde katmanli belge bootstrap (her kategoride belgeler yerine koyarak
yeniden orneklenir), 1.000 tekrar, yuzdelik aralik. tob_v3.py'nin formulu sayfa agirliklariyla yeniden hesaplanir:
  - Dogruluk_metin: (birim, kategori) gecen/toplam agirlikli; birim = kategoriler boyunca sqrt(n) agirlikli (n: birimi
    iceren sayfa agirligi), aile = birimlerin ortalamasi, dogruluk = ailelerin ortalamasi.
  - Kullanilabilirlik_metin, Tablo, Formul: tob_v3_sayfa.jsonl'deki sayfa degerleri; kategori ici agirlikli ortalama,
    kategoriler sqrt(n) agirlikli.
Kullanim (kod/ icinden): python tob_ga.py [--depo ..] [--tekrar 1000] [--modeller a,b]  -> <depo>/sonuclar/tob_v3_ga.json
Once tekrarsiz (agirlik 1) hesap tob_v3.json ile karsilastirilir (dogrulama)."""
import argparse, collections, json, sys
from pathlib import Path
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--depo", default=str(Path(__file__).resolve().parent.parent))
ap.add_argument("--tekrar", type=int, default=1000)
ap.add_argument("--tohum", type=int, default=0)
ap.add_argument("--modeller", default="")
a = ap.parse_args()
D = Path(a.depo).expanduser()
sys.path.insert(0, str(D / "kod"))
import oku_ortak as O  # noqa: E402

meta = {}
for x in map(json.loads, open(D / "veri/sayfalar.jsonl", encoding="utf-8")):
    meta[x["id"]] = x
sayfalar = sorted(meta)
si = {s: i for i, s in enumerate(sayfalar)}
KAT = sorted({m["kategori"] for m in meta.values()})
ki = {k: i for i, k in enumerate(KAT)}
pk = np.array([ki[meta[s]["kategori"]] for s in sayfalar])
NP, NK = len(sayfalar), len(KAT)

testler = {}
for t in map(json.loads, open(D / "testler/testler.jsonl", encoding="utf-8")):
    if t["aile"] in {"metin", "turkce", "sayi", "tire"}:
        testler[t["id"]] = (O.birim(t), t["sayfa"])

tob = json.load(open(D / "sonuclar/tob_v3.json", encoding="utf-8"))
modeller = a.modeller.split(",") if a.modeller else list(tob)

sayfa_deger = collections.defaultdict(dict)
for x in map(json.loads, open(D / "sonuclar/tob_v3_sayfa.jsonl", encoding="utf-8")):
    sayfa_deger[x["model"]][x["sayfa"]] = x

# belge listesi kategori basina (bir belge birden cok kategoride olabilir: belge+kategori birimi)
birim_belge = collections.defaultdict(list)
for s in sayfalar:
    birim_belge[(meta[s]["kategori"], meta[s]["belge"])].append(si[s])
kat_belgeler = collections.defaultdict(list)
for (k, b), idx in birim_belge.items():
    kat_belgeler[k].append(idx)


def agirlik_ornek(rng):
    w = np.zeros(NP)
    for k, bl in kat_belgeler.items():
        sec = rng.integers(0, len(bl), len(bl))
        for j in sec:
            w[bl[j]] += 1
    return w


def makro(v, var, w):
    """v: sayfa degeri (NP,), var: sayfada oge var mi (bool), w: sayfa agirligi -> yuzde."""
    ww = w * var
    n = np.bincount(pk, weights=ww, minlength=NK)
    t = np.bincount(pk, weights=ww * np.nan_to_num(v), minlength=NK)
    ort = np.divide(t, n, out=np.full(NK, np.nan), where=n > 0)
    kw = np.where(n > 0, np.sqrt(n), 0)
    return 100 * float((kw * np.nan_to_num(ort)).sum() / kw.sum())


def hazirla(m):
    # dogruluk icin (birim) -> (NP,) gecen ve toplam
    g, t = collections.defaultdict(lambda: np.zeros(NP)), collections.defaultdict(lambda: np.zeros(NP))
    for x in map(json.loads, open(D / f"sonuclar/{m}_test.jsonl", encoding="utf-8")):
        b = testler.get(x["id"])
        if not b or x["gecti"] is None or b[1] not in si:
            continue
        g[b[0]][si[b[1]]] += x["gecti"]
        t[b[0]][si[b[1]]] += 1
    birimler = sorted(t)
    G = np.stack([g[b] for b in birimler]); T = np.stack([t[b] for b in birimler])
    aile = [b.split("/")[0] for b in birimler]
    sd = sayfa_deger[m]
    def kol(ad):
        v = np.array([sd[s][ad] if sd[s][ad] is not None else np.nan for s in sayfalar], float)
        return v, ~np.isnan(v)
    return G, T, aile, kol("u_metin"), kol("teds"), kol("formul")


def skor(h, w):
    G, T, aile, (u, uv), (tb, tv), (fm, fv) = h
    Gk = np.stack([np.bincount(pk, weights=G[i] * w, minlength=NK) for i in range(len(G))])
    Tk = np.stack([np.bincount(pk, weights=T[i] * w, minlength=NK) for i in range(len(T))])
    Nk = np.stack([np.bincount(pk, weights=(T[i] > 0) * w, minlength=NK) for i in range(len(T))])
    oran = np.divide(Gk, Tk, out=np.zeros_like(Gk), where=Tk > 0)
    kw = np.where((Nk > 0) & (Tk > 0), np.sqrt(Nk), 0)
    birim = (kw * oran).sum(1) / kw.sum(1)
    ai = collections.defaultdict(list)
    for b, x in zip(aile, birim):
        ai[b].append(x)
    d = 100 * np.mean([np.mean(v) for v in ai.values()])
    k = makro(u, uv, w)
    mt = np.sqrt(d * k)
    return (mt + makro(tb, tv, w) + makro(fm, fv, w)) / 3, mt


rng = np.random.default_rng(a.tohum)
W = [agirlik_ornek(rng) for _ in range(a.tekrar)]
sonuc = {}
for m in modeller:
    h = hazirla(m)
    t0, mt0 = skor(h, np.ones(NP))
    b = np.array([skor(h, w)[0] for w in W])
    lo, hi = np.percentile(b, [2.5, 97.5])
    sonuc[m] = {"tob": round(t0, 2), "tob_v3_json": round(tob[m]["tob"], 2), "ga": [round(lo, 1), round(hi, 1)]}
    print(f"{m}: TOB {t0:.2f} (tob_v3.json {tob[m]['tob']:.2f}, metin_tr {mt0:.2f}/{tob[m]['metin_tr']:.2f})  %95 GA {lo:.1f}–{hi:.1f}", flush=True)
json.dump(sonuc, open(D / "sonuclar/tob_v3_ga.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
