"""Monta o ambiente de teste do zero (idempotente). Lê cópias gravadas dos perfis de produção; não acessa a produção."""
import asyncio, json, os, sys

import httpx

from testes.cenarios import itens
from scripts.base_teste import adicionar, arrs, base, indexador

SERIES = [(410378, "anime"), (440193, "anime"), (134181, "anime"), (343363, "anime"), (431162, "anime"), (463051, "anime"), (419502, "anime"), (473913, "anime"),
          (397424, "standard"), (401003, "standard"), (437722, "standard")]
FILMES = [1339713, 687163, 2454, 453395, 1311031, 792293, 293660, 372058, 672, 661595, 1487, 10588, 19995, 262543]


async def copiar_perfil(a):
    """Recria os Custom Formats e o perfil 6 da produção: a linha de base é o motor real do *arr com as regras reais."""
    if not os.path.exists(f"dados-prod/{a.app}-customformat.json"): return next(p["id"] for p in await a.get("qualityprofile") if "HD" in p["name"])
    prod_cf = json.load(open(f"dados-prod/{a.app}-customformat.json"))
    ja = {c["name"]: c["id"] for c in await a.get("customformat")}
    for c in prod_cf:
        if c["name"] in ja: continue
        for s in c["specifications"]: s["fields"] = [{"name": f["name"], "value": f.get("value")} for f in s["fields"]]
        ja[c["name"]] = (await a.req("POST", "customformat", {k: v for k, v in c.items() if k != "id"}))["id"]
    p = next(p for p in json.load(open(f"dados-prod/{a.app}-qualityprofile.json")) if p["id"] == 6)
    nome = "Tradicional (cópia da produção)"
    notas = {f["name"]: f["score"] for f in p["formatItems"]}
    atual = next((x for x in await a.get("qualityprofile") if x["name"] == nome), None)
    esq = await a.get("qualityprofile/schema")
    p["formatItems"] = [{**f, "score": notas.get(f["name"], 0)} for f in esq["formatItems"]]
    p["name"] = nome
    if atual: await a.req("PUT", f"qualityprofile/{atual['id']}", {**p, "id": atual["id"]}); r = atual["id"]
    else: r = (await a.req("POST", "qualityprofile", {k: v for k, v in p.items() if k != "id"}))["id"]
    defs = {d["quality"]["id"]: d for d in json.load(open(f"dados-prod/{a.app}-qualitydefinition.json"))}
    novas = [{**d, **{k: defs[d["quality"]["id"]].get(k) for k in ("minSize", "maxSize", "preferredSize")}} for d in await a.get("qualitydefinition") if d["quality"]["id"] in defs]
    await a.req("PUT", "qualitydefinition/update", novas)
    return r


async def main():
    s, r = arrs()
    sim = httpx.AsyncClient(base_url="http://sim:8701", timeout=60)
    cur = httpx.AsyncClient(base_url="http://curador:8700/api/", timeout=300, auth=("x", os.environ["CURADOR_SENHA"]))
    json.dump(itens(), open("sim/dados/inicial.json", "w"), ensure_ascii=False, indent=1)  # recarregado quando o simulador reinicia
    await sim.post("/controle/itens", json=itens())
    for a in (s, r):
        await base(a)
        ia = await a.instalar_perfil()
        trad = await copiar_perfil(a)
        (await cur.post("perfil-tradicional", json={"app": a.app, "perfil": trad})).raise_for_status()
        for i in await a.get("indexer"):
            if i["name"] == "spike": await a.req("DELETE", f"indexer/{i['id']}")
        await indexador(a, "Curador", f"http://curador:8700/torznab/{a.app}/todos", os.environ["CURADOR_CHAVE_TORZNAB"], rss="sem-rss" not in sys.argv)
        for x in SERIES if a.app == "sonarr" else FILMES:
            try:
                o = await adicionar(a, f"tvdb:{x[0]}" if a.app == "sonarr" else f"tmdb:{x}", ia, x[1] if a.app == "sonarr" else "")
                print(a.app, o["id"], o["title"])
            except Exception as e: print("falhou", x, str(e)[:160], file=sys.stderr)
        print(a.app, "perfis: IA", ia, "tradicional", trad)
    for e, t in json.load(open("scripts/prefs_usuario.json")).items():
        (await cur.post("preferencias", json={"escopo": e, "nome": {"global": "Tudo"}.get(e, "Animes"), "texto": t})).raise_for_status()
    for a, chave, alvo in ((s, "tvdbId", 397424), (r, "tmdbId", 10588)) if "sem-rss" not in sys.argv else ():  # fora do RSS, para a pessoa experimentar a busca
        rota = "movie" if a.filme else "series"
        o = next(o for o in await a.get(rota) if o[chave] == alvo)
        await a.req("PUT", f"{rota}/{o['id']}", {**o, "monitored": False})

asyncio.run(main())
