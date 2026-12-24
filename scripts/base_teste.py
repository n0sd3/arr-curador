"""Funções do ambiente de teste: raízes, cliente de download simulado, indexadores e obras."""
import asyncio, json, os

from app.arr import Arr


def arrs():
    return Arr("sonarr", os.environ.get("SONARR_URL", "http://sonarr:8989"), os.environ["TESTE_SONARR_KEY"]), \
        Arr("radarr", os.environ.get("RADARR_URL", "http://radarr:7878"), os.environ["TESTE_RADARR_KEY"])


async def cmd(a, nome, **k):
    c = await a.req("POST", "command", {"name": nome, **k})
    for _ in range(90):
        await asyncio.sleep(1)
        c = await a.get(f"command/{c['id']}")
        if c["status"] in ("completed", "failed"): return c


async def base(a):
    raiz = "/dados/filmes" if a.filme else "/dados/tv"
    if not await a.get("rootfolder"): await a.req("POST", "rootfolder", {"path": raiz})
    if not await a.get("downloadclient"):
        esq = next(s for s in await a.get("downloadclient/schema") if s["implementation"] == "QBittorrent")
        cat = "movieCategory" if a.filme else "tvCategory"
        v = {"host": "sim", "port": 8701, "username": "x", "password": "x", cat: "curador-filmes" if a.filme else "curador-tv"}
        for f in esq["fields"]: f["value"] = v.get(f["name"], f.get("value"))
        await a.req("POST", "downloadclient", {**esq, "name": "qBittorrent simulado", "enable": True})
    # permissões e nome original iguais aos padrões; só garante importação por hardlink desligada (volume único)
    return raiz


async def indexador(a, nome, url, chave="", rss=True, auto=True, inter=True, prioridade=25, etiquetas=()):
    atual = next((i for i in await a.get("indexer") if i["name"] == nome), None)
    esq = atual or next(s for s in await a.get("indexer/schema") if s["implementation"] == "Torznab" and not s.get("presets_only"))
    v = {"baseUrl": url, "apiPath": "/api", "apiKey": chave, "categories": [2000] if a.filme else [5000], "animeCategories": [5070], "minimumSeeders": 1, "animeStandardFormatSearch": True}
    for f in esq["fields"]: f["value"] = v.get(f["name"], f.get("value"))
    corpo = {**esq, "name": nome, "enableRss": rss, "enableAutomaticSearch": auto, "enableInteractiveSearch": inter, "priority": prioridade,
             "tags": list(etiquetas)}
    corpo.pop("presets", None)
    if atual: return await a.req("PUT", f"indexer/{atual['id']}", corpo, forceSave="true")
    return await a.req("POST", "indexer", corpo, forceSave="true")


async def adicionar(a, busca, perfil, tipo="standard", monitorar=True):
    """`busca` = 'tvdb:123' / 'tmdb:123'. Metadados vêm do serviço público do próprio *arr."""
    rota = "movie" if a.filme else "series"
    achado = (await a.get(f"{rota}/lookup", term=busca))[0]
    chave = "tmdbId" if a.filme else "tvdbId"
    for o in await a.get(rota):
        if o[chave] == achado[chave]: return o
    achado.update(qualityProfileId=perfil, rootFolderPath="/dados/filmes" if a.filme else "/dados/tv", monitored=monitorar)
    if a.filme: achado.update(minimumAvailability="announced", addOptions={"searchForMovie": False})
    else: achado.update(seriesType=tipo, seasonFolder=True, addOptions={"monitor": "all", "searchForMissingEpisodes": False})
    a.esquecer()
    return await a.req("POST", rota, achado)


def ler(nome): return json.load(open(nome))
