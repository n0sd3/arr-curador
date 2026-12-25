"""Ensaio da entrada e da saída com um Prowlarr descartável em fullSync, o Sonarr de teste e o simulador. ./rodar.sh scripts.entrada

Antes: sudo docker run -d --name curador-teste-prowlarr --network curador-teste_default --network-alias prowlarr \\
  -e PROWLARR__AUTH__APIKEY=00000000000000000000000000teste1 -e PROWLARR__AUTH__METHOD=External linuxserver/prowlarr:latest
Depois: sudo docker rm -f curador-teste-prowlarr, e ./zerar-teste.sh, porque os indexadores do Sonarr de teste são trocados.
"""
import asyncio, os

import httpx

from scripts.base_teste import arrs, indexador

P = httpx.AsyncClient(base_url="http://prowlarr:9696/api/v1/", headers={"X-Api-Key": "00000000000000000000000000teste1"}, timeout=90)
NOMES = {"nekoBT": ("nekobt", 1), "BJ-Share": ("bjshare", 2), "Nyaa.si": ("nyaa", 25)}


async def p(m, rota, corpo=None):
    r = await P.request(m, rota, json=corpo)
    if r.status_code >= 400: raise RuntimeError(f"{m} {rota}: {r.status_code} {r.text[:300]}")
    return r.json() if r.content else None


async def sincronizar():
    c = await p("POST", "command", {"name": "ApplicationIndexerSync", "forceSync": True})
    for _ in range(60):
        await asyncio.sleep(1)
        if (await p("GET", f"command/{c['id']}"))["status"] in ("completed", "failed"): return


async def ver(s, titulo):
    t = {x["id"]: x["label"] for x in await s.get("tag")}; l = {}
    for i in sorted(await s.get("indexer"), key=lambda i: i["name"]):
        l[i["name"]] = (i["enableRss"], i["enableAutomaticSearch"], i["enableInteractiveSearch"], i["priority"], [t[x] for x in i["tags"]])
    print(f"\n## {titulo}"); [print("  ", k, dict(zip(("rss", "auto", "manual", "prio", "etiquetas"), v))) for k, v in l.items()]
    return l


async def muda(s, filtro, **k):
    for i in await s.get("indexer"):
        if filtro(i["name"]): await s.req("PUT", f"indexer/{i['id']}", {**i, **k}, forceSave="true")


async def ensaio(s):
    nome = s.app.capitalize(); print(f"\n==================== {nome}"); direto = lambda n: "(Prowlarr)" in n
    nomes = {k: v for k, v in NOMES.items() if not (s.filme and k == "nekoBT")}  # o nekoBT do simulador não tem filmes
    for i in await s.get("indexer"): await s.req("DELETE", f"indexer/{i['id']}")
    for rota in ("applications", "indexer"):
        for x in await p("GET", rota): await p("DELETE", f"{rota}/{x['id']}")
    manual = next((x for x in await p("GET", "appprofile") if x["name"] == "Somente manual"), None) or await p("POST", "appprofile", {"name": "Somente manual", "enableRss": False, "enableAutomaticSearch": False, "enableInteractiveSearch": True, "minimumSeeders": 1})
    esq = next(x for x in await p("GET", "indexer/schema") if x["implementation"] == "Torznab" and x["name"] == "Generic Torznab")
    for n, (rota, _) in nomes.items():
        for f in esq["fields"]:
            if f["name"] == "baseUrl": f["value"] = f"http://sim:8701/{rota}"
            if f["name"] == "apiPath": f["value"] = "/api"
        await p("POST", "indexer?forceSave=true", {**esq, "name": n, "enable": True, "appProfileId": manual["id"] if n == "Nyaa.si" else 1, "priority": 25, "tags": []})
    app = next(x for x in await p("GET", "applications/schema") if x["implementation"] == nome)
    v = {"prowlarrUrl": "http://prowlarr:9696", "baseUrl": s.url, "apiKey": s.cab["X-Api-Key"], "syncCategories": [2000, 2020] if s.filme else [5000, 5010, 5020, 5030, 5040, 5045, 5050, 5090], "animeSyncCategories": [5070]}
    for f in app["fields"]: f["value"] = v.get(f["name"], f.get("value"))
    app = await p("POST", "applications?forceSave=true", {**app, "name": nome, "syncLevel": "fullSync"})
    await sincronizar(); ini = await ver(s, "fullSync criou"); assert len(ini) == len(nomes)
    tag = next((t["id"] for t in await s.get("tag") if t["label"] == "bj-share"), None) or (await s.req("POST", "tag", {"label": "bj-share"}))["id"]
    await muda(s, lambda n: n.startswith("BJ"), tags=[] if s.filme else [tag], priority=2); await muda(s, lambda n: n.startswith("neko"), priority=1)
    await sincronizar(); base = await ver(s, "etiqueta e prioridades à mão, depois do fullSync (a produção de hoje)")

    await muda(s, direto, enableRss=False, enableAutomaticSearch=False, enableInteractiveSearch=False)
    await sincronizar(); x = await ver(s, f"diretos desligados no {nome}, fullSync ligado"); print("   -> fullSync religa:", any(v[0] or v[1] or v[2] for v in x.values()))

    app = await p("PUT", f"applications/{app['id']}?forceSave=true", {**app, "syncLevel": "addOnly"})
    await muda(s, direto, enableRss=False, enableAutomaticSearch=False, enableInteractiveSearch=False)
    ch = os.environ["CURADOR_CHAVE_TORZNAB"]; g = f"http://curador:8700/torznab/{s.app}/"
    if not s.filme: await indexador(s, "Curador nekoBT", g + "nekobt", ch, prioridade=1)
    await indexador(s, "Curador BJ-Share", g + "bj-share", ch, prioridade=2, etiquetas=[] if s.filme else [tag])
    await indexador(s, "Curador Nyaa", g + "nyaa", ch, rss=False, auto=False, prioridade=25)
    um = next(i for i in await p("GET", "indexer") if i["name"] == "BJ-Share"); await p("PUT", f"indexer/{um['id']}?forceSave=true", {**um, "priority": 24})  # mexer num indexador também dispara sincronização
    await asyncio.sleep(3); await sincronizar(); lig = await ver(s, "ligado: app em addOnly, diretos desligados, três entradas do Curador, depois do sync")
    assert not any(any(v[:3]) for k, v in lig.items() if direto(k)) and sum(k.startswith("Curador") for k in lig) == len(nomes) and lig["Curador BJ-Share"][4] == ([] if s.filme else ["bj-share"]), "o sync desfez a ligação"

    for i in await s.get("indexer"):
        if i["name"].startswith("Curador"): await s.req("DELETE", f"indexer/{i['id']}")
    await p("PUT", f"indexer/{um['id']}?forceSave=true", um)  # desfaz a mexida do próprio ensaio
    await p("PUT", f"applications/{app['id']}?forceSave=true", {**app, "syncLevel": "fullSync"}); await sincronizar()
    fim = await ver(s, "desfeito só com o fullSync de volta"); assert fim == base, "a volta não ficou igual"; print("\nvolta idêntica ao começo: sim")
async def main():
    for a in arrs(): await ensaio(a)
asyncio.run(main())
