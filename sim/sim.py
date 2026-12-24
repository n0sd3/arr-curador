"""Simulador para o ambiente de teste: indexadores Torznab + API mínima do qBittorrent.

Nada aqui fala com trackers reais. O "download" é um vídeo gerado pelo ffmpeg com as
faixas de áudio/legenda que o release REALMENTE teria (campo `real`), para que o
mediaInfo lido pelo Sonarr/Radarr seja verdadeiro e o ciclo de upgrade seja testável.
"""
import hashlib, json, os, re, shutil, subprocess, threading, time, unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape, quoteattr

from fastapi import FastAPI, Request, Response

app = FastAPI()
DOWN = "/dados/downloads"
CACHE = "/dados/modelos"
DATA = "/sim-dados"
E = {"itens": {}, "indexadores": {}, "falha_429": set(), "torrents": {}, "baixados": [], "consultas": []}
trava = threading.Lock()


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).split()


def carregar(itens):
    E["itens"] = {}
    for n, i in enumerate(itens):
        i.setdefault("id", f"r{n}")
        i.setdefault("indexador", "nekobt")
        i.setdefault("seeders", 20)
        i.setdefault("idade_h", 48)
        i.setdefault("tamanho", 1_400_000_000)
        i["ts"] = time.time() - i["idade_h"] * 3600
        E["itens"][i["id"]] = i


for f in sorted(os.listdir(DATA)) if os.path.isdir(DATA) else []:
    if f == "inicial.json":
        carregar(json.load(open(f"{DATA}/{f}")))


# ---------------------------------------------------------------- Torznab
def benc(v):
    if isinstance(v, int): return b"i%de" % v
    if isinstance(v, bytes): return b"%d:%s" % (len(v), v)
    if isinstance(v, str): return benc(v.encode())
    if isinstance(v, list): return b"l" + b"".join(map(benc, v)) + b"e"
    return b"d" + b"".join(benc(k) + benc(v[k]) for k in sorted(v)) + b"e"


def info(i):
    return benc({"length": i["tamanho"], "name": i["titulo"].replace("/", "-"), "piece length": 16777216,
                 "pieces": hashlib.sha1(i["id"].encode()).digest() * -(-i["tamanho"] // 16777216), "private": 1})


def hash_de(i): return hashlib.sha1(info(i)).hexdigest()


CAPS = """<?xml version="1.0"?><caps><server title="sim"/><limits max="100" default="100"/><searching>
<search available="yes" supportedParams="q"/><tv-search available="yes" supportedParams="q,season,ep"/>
<movie-search available="yes" supportedParams="q"/></searching><categories><category id="2000" name="Movies"/>
<category id="5000" name="TV"><subcat id="5070" name="Anime"/></category></categories></caps>"""


@app.get("/{idx}/api")
def torznab(idx: str, req: Request, t: str = "caps", q: str = "", season: str = "", ep: str = "", cat: str = "", offset: int = 0):
    if t == "caps": return Response(CAPS, media_type="application/xml")
    E["consultas"].append({"indexador": idx, "t": t, "q": q, "season": season, "ep": ep})
    saida = []
    for i in E["itens"].values():
        if i.get("oculto") or i["indexador"] != idx or (t == "movie") != (i.get("tipo") == "filme") and t != "search": continue
        if t == "search" and cat and i.get("tipo") == "filme" and "20" not in cat: continue
        alvo = set(norm(i["titulo"] + " " + " ".join(i.get("aliases", []))))
        if not all(p in alvo or p.lstrip("0") in {a.lstrip("0") for a in alvo} for p in norm(q)): continue
        if season and i.get("s") not in (None, int(season)): continue
        if ep and i.get("e") and int(ep) not in i["e"]: continue
        saida.append(i)
    saida = sorted(saida, key=lambda i: -i["ts"])[offset:offset + 100]
    base = str(req.base_url)
    xml = ['<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:torznab="http://torznab.com/schemas/2015/feed"><channel><title>sim</title>']
    for i in saida:
        c = 2000 if i.get("tipo") == "filme" else 5070
        link = f"{base}torrent/{i['id']}.torrent"
        at = {"seeders": i["seeders"], "peers": i["seeders"] + 2, "size": i["tamanho"], "category": c, "infohash": hash_de(i),
              "downloadvolumefactor": 0 if i.get("freeleech") else 1, "uploadvolumefactor": 1}
        xml.append(f"<item><title>{escape(i['titulo'])}</title><guid>{base}d/{i['id']}</guid><link>{link}</link>"
                   f"<comments>{base}d/{i['id']}</comments><pubDate>{format_datetime(datetime.fromtimestamp(i['ts'], timezone.utc))}</pubDate>"
                   f"<size>{i['tamanho']}</size><description>{escape(i.get('descricao', ''))}</description>"
                   f"<enclosure url={quoteattr(link)} length=\"{i['tamanho']}\" type=\"application/x-bittorrent\"/>"
                   + "".join(f'<torznab:attr name="{k}" value="{v}"/>' for k, v in at.items()) + "</item>")
    return Response("".join(xml) + "</channel></rss>", media_type="application/xml")


@app.get("/torrent/{id}.torrent")
def torrent(id: str):
    if id in E["falha_429"]: return Response("too many", 429, headers={"Retry-After": "60"})
    i = E["itens"][id]
    return Response(b"d8:announce19:http://sim.invalid/4:info" + info(i) + b"e", media_type="application/x-bittorrent")


# ---------------------------------------------------------------- controle
@app.post("/controle/itens")
async def set_itens(req: Request):
    carregar(await req.json()); return {"n": len(E["itens"])}


@app.post("/controle/falha429")
async def set_falha(req: Request):
    E["falha_429"] = set(await req.json()); return {"ok": True}


@app.get("/controle/estado")
def estado():
    return {"torrents": [{k: v for k, v in t.items() if k != "item"} for t in E["torrents"].values()],
            "baixados": E["baixados"], "consultas": E["consultas"][-50:], "itens": len(E["itens"])}


@app.post("/controle/zerar")
def zerar():
    E["torrents"].clear(); E["baixados"].clear(); E["consultas"].clear(); E["falha_429"] = set()
    return {"ok": True}


# ---------------------------------------------------------------- vídeo
LINGUA = {"pt": "por", "en": "eng", "ja": "jpn", "es": "spa"}


def modelo(real):
    audio, subs = real.get("audio", ["ja"]), real.get("legendas", [])
    alt, codec, minutos = real.get("res", 1080), real.get("codec", "h264"), real.get("min", 24)
    nome = f"{CACHE}/{alt}-{codec}-{minutos}-{'_'.join(audio)}-{'_'.join(subs)}.mkv"
    if os.path.exists(nome): return nome
    os.makedirs(CACHE, exist_ok=True)
    srt = f"{CACHE}/x.srt"
    open(srt, "w").write("1\n00:00:01,000 --> 00:00:04,000\nteste\n")
    seg = minutos * 60
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-t", str(seg), "-i", f"color=c=navy:s={alt * 16 // 9}x{alt}:r=1"]
    for _ in audio: cmd += ["-f", "lavfi", "-t", str(seg), "-i", "anullsrc=r=8000:cl=mono"]
    for _ in subs: cmd += ["-i", srt]
    cmd += ["-map", "0:v"]
    for n, a in enumerate(audio): cmd += ["-map", f"{1 + n}:a", f"-metadata:s:a:{n}", f"language={LINGUA[a]}"]
    for n, s in enumerate(subs): cmd += ["-map", f"{1 + len(audio) + n}:s", f"-metadata:s:s:{n}", f"language={LINGUA[s]}"]
    cmd += ["-c:v", "libx265" if codec == "hevc" else "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "8k", "-c:s", "srt", nome + ".tmp.mkv"]
    subprocess.run(cmd, check=True)
    os.rename(nome + ".tmp.mkv", nome)
    return nome


def baixar(t):
    try:
        i = t["item"]
        with trava: m = modelo(i.get("real", {}))
        nomes = i.get("arquivos") or [i["titulo"].replace("/", "-") + ("" if i["titulo"].endswith(".mkv") else ".mkv")]
        raiz = f"{DOWN}/{i['titulo'].replace('/', '-')}"
        os.makedirs(raiz, exist_ok=True)
        for n in nomes:
            shutil.copyfile(m, f"{raiz}/{n}")
            os.truncate(f"{raiz}/{n}", max(os.path.getsize(m), i["tamanho"] // len(nomes)))  # esparso: ocupa pouco disco
        subprocess.run(["chmod", "-R", "a+rwX", raiz]); subprocess.run(["chown", "-R", "1000:1000", raiz])
        t.update(progress=1, state="stoppedUP", content_path=raiz, completion_on=int(time.time()), amount_left=0)
    except Exception as e:  # noqa: BLE001 - simulador: o erro aparece em /controle/estado
        t.update(state="error", erro=str(e))


# ---------------------------------------------------------------- qBittorrent
@app.post("/api/v2/auth/login")
def login():
    r = Response("Ok."); r.set_cookie("SID", "x"); return r


@app.get("/api/v2/app/webapiVersion")
def v1(): return Response("2.11.2")


@app.get("/api/v2/app/version")
def v2(): return Response("v5.0.2")


@app.get("/api/v2/app/preferences")
def prefs():
    return {"save_path": DOWN, "max_ratio_enabled": False, "max_ratio": -1, "max_seeding_time_enabled": False, "max_seeding_time": -1,
            "max_ratio_act": 0, "queueing_enabled": False, "dht": False}


@app.post("/api/v2/torrents/add")
async def add(req: Request):
    f = await req.form()
    corpo = await f["torrents"].read()
    h = hashlib.sha1(corpo[corpo.index(b"4:info") + 6:-1]).hexdigest()
    i = next(x for x in E["itens"].values() if hash_de(x) == h)
    t = {"hash": h, "name": i["titulo"], "size": i["tamanho"], "progress": 0, "eta": 60, "state": "downloading", "category": f.get("category", ""),
         "save_path": DOWN, "content_path": "", "ratio": 0, "ratio_limit": -2, "seeding_time": 0, "seeding_time_limit": -2, "amount_left": i["tamanho"],
         "added_on": int(time.time()), "item": i}
    E["torrents"][h] = t
    E["baixados"].append({"ts": time.time(), "id": i["id"], "titulo": i["titulo"], "categoria": t["category"]})
    threading.Thread(target=baixar, args=(t,), daemon=True).start()
    return Response("Ok.")


@app.get("/api/v2/torrents/info")
def infos(category: str = ""):
    return [{k: v for k, v in t.items() if k != "item"} for t in E["torrents"].values() if not category or t["category"] == category]


@app.get("/api/v2/torrents/properties")
def props(hash: str):
    t = E["torrents"].get(hash.lower())
    return {"save_path": DOWN, "seeding_time": 0, "hash": hash} if t else Response(status_code=404)


@app.get("/api/v2/torrents/files")
def files(hash: str):
    t = E["torrents"].get(hash.lower())
    if not t: return Response(status_code=404)
    return [{"name": f"{t['name']}/{n}"} for n in (t["item"].get("arquivos") or [t["name"] + ".mkv"])]


@app.get("/api/v2/torrents/categories")
def cats(): return {c: {"name": c, "savePath": ""} for c in ("curador-tv", "curador-filmes")}


@app.post("/api/v2/torrents/delete")
async def dele(req: Request):
    f = await req.form()
    for h in f["hashes"].split("|"):
        t = E["torrents"].pop(h.lower(), None)
        if t and f.get("deleteFiles") == "true" and t["content_path"]: shutil.rmtree(t["content_path"], ignore_errors=True)
    return Response("Ok.")


@app.post("/api/v2/torrents/{acao}")
def outros(acao: str): return Response("Ok.")
