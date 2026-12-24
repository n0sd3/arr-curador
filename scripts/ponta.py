"""Teste ponta a ponta no ambiente ISOLADO: busca, grab, import, troca, repetição, RSS, aprovação, escolha manual, 429 e modos.

Uso: ./rodar.sh scripts.ponta     Troca os releases do simulador; rode ./zerar-teste.sh depois.
"""
import asyncio, os, sys, time

import httpx

from app.arr import PERFIL
from scripts.base_teste import arrs, cmd
from testes.cenarios import EN, JA_PT, PT_EN, PT_JA, REI, r

falhas = []


def ok(nome, cond, extra=""):
    print("OK   " if cond else "FALHA", nome, extra, flush=True)
    if not cond: falhas.append(nome)


async def main():
    s, f = arrs()
    sim = httpx.AsyncClient(base_url="http://sim:8701", timeout=60)
    cur = httpx.AsyncClient(base_url="http://curador:8700/api/", timeout=300, auth=("x", os.environ["CURADOR_SENHA"]))
    for a in (s, f):
        a.http.timeout = 900
        for i in await a.get("indexer"):
            if not i["enableRss"]: await a.req("PUT", f"indexer/{i['id']}", {**i, "enableRss": True}, forceSave="true")
    serie = next(o for o in await s.get("series") if o["tvdbId"] == REI)
    eps = {(e["seasonNumber"], e["episodeNumber"]): e for e in await s.get("episode", seriesId=serie["id"])}
    pid = {a.app: next(p["id"] for p in await a.get("qualityprofile") if p["name"] == PERFIL) for a in (s, f)}
    trad = {a.app: next(p["id"] for p in await a.get("qualityprofile") if p["name"].startswith("Tradicional")) for a in (s, f)}

    async def itens(*x): await sim.post("/controle/itens", json=list(x)); await cur.post("reler", json={})
    async def baixados(): return [b["id"] for b in (await sim.get("/controle/estado")).json()["baixados"]]
    async def importar(a):
        for _ in range(40):
            await asyncio.sleep(2); await cmd(a, "RefreshMonitoredDownloads")
            q = await a.get("queue")
            if not q["records"]: break
        else: print("  fila presa:", [(x["title"], x.get("statusMessages")) for x in q["records"]])
        await cur.post("reler", json={})
    async def audio(ep):
        fid = (await s.get(f"episode/{ep['id']}")).get("episodeFileId")
        return (await s.get(f"episodefile/{fid}"))["mediaInfo"]["audioLanguages"] if fid else None
    async def busca(ep): await cmd(s, "EpisodeSearch", episodeIds=[ep["id"]]); await importar(s)

    await sim.post("/controle/zerar")
    # 1. legendado -> repetição -> dublado pelo RSS -> repetição
    e = eps[1, 3]
    leg = r("leg", "[Erai-raws] Tensei Shitara Ken Deshita - 03 [1080p CR WEB-DL AVC AAC][MultiSub] {Tags:L0;V9;C1;A=ja;S=en,ptbr;}", 1.4, 50, real=JA_PT, s=1, e=[3], aliases=["Reincarnated as a Sword S01E03"])
    dub = r("dub", "Reincarnated as a Sword S01E03 1080p CR WEB-DL DUAL AAC2.0 H.265-BiOMA {Tags:L0;V9;C2;A=ja,ptbr;S=ptbr;}", 1.2, 50, real=PT_JA, s=1, e=[3])
    ing = r("ing", "[Sub] Reincarnated as a Sword S01E03 2160p WEB-DL H.265 {Tags:L0;V9;C2;A=en,ja;S=en;}", 3, 500, real=EN, s=1, e=[3])
    await itens(leg, ing); await busca(e)
    ok("busca automática baixa e importa o legendado", await baixados() == ["leg"] and (await audio(e)) == "jpn", f"{await baixados()} {await audio(e)}")
    await busca(e); ok("repetir a busca não baixa de novo", await baixados() == ["leg"], str(await baixados()))
    await itens(leg, ing, dub); await cmd(s, "RssSync"); await importar(s)
    ok("RSS troca pelo dublado", await baixados() == ["leg", "dub"] and "por" in (await audio(e) or ""), f"{await baixados()} {await audio(e)}")
    await cmd(s, "RssSync"); await importar(s); await busca(e)
    ok("depois da troca não há novo download", await baixados() == ["leg", "dub"], str(await baixados()))

    # 2. só inglês: pergunta; aprovado, baixa e importa
    e = eps[1, 4]
    await itens(r("soen", "[Sub] Reincarnated as a Sword S01E04 1080p WEB-DL H.265 {Tags:L0;V9;C2;A=ja;S=en;}", 1.1, 90, real=EN, s=1, e=[4])); await busca(e)
    ap = [x for x in (await cur.get("aprovacoes")).json() if x["estado"] == "pendente" and "S01E04" in x["titulo"]]
    ok("anime só em inglês não baixa e vira pergunta", "soen" not in await baixados() and len(ap) == 1, str(len(ap)))
    if ap:
        ret = (await cur.post(f"aprovacoes/{ap[0]['id']}", json={"aprovar": True})).json(); await importar(s)
        ok("aprovar baixa e importa", "soen" in await baixados() and bool(await audio(e)), str(ret))

    # 3. escolha manual vira lição
    e = eps[1, 5]
    a5 = r("m-hevc", "[Judas] Reincarnated as a Sword S01E05 1080p WEB-DL H.265 {Tags:L0;V9;C2;A=ja;S=en,ptbr;}", .6, 60, real=JA_PT, s=1, e=[5])
    b5 = r("m-avc", "[Erai-raws] Reincarnated as a Sword S01E05 720p WEB-DL H.264 {Tags:L0;V9;C1;A=ja;S=en,ptbr;}", .5, 60, real=JA_PT, s=1, e=[5])
    await itens(a5, b5)
    antes = len((await cur.get("licoes")).json())
    rel = await s.get("release", episodeId=e["id"])
    x = next(x for x in rel if x["guid"].endswith("/m-avc"))
    await s.req("POST", "release", {"guid": x["guid"], "indexerId": x["indexerId"]}); await importar(s)
    for _ in range(15):
        await asyncio.sleep(4); lic = (await cur.get("licoes")).json()
        if len(lic) > antes: break
    ok("escolha manual diferente da IA vira lição", len(lic) > antes, lic[0]["texto"] if lic else "")

    # 4. filme: híbrido, HTTP 429 e reenvio
    filme = next(o for o in await f.get("movie") if not o["hasFile"] and o["tmdbId"] == 293660)
    dp = r("dp", "Deadpool 2016 1080p BluRay DUAL x265-C76", 4, 40, real=PT_EN, tipo="filme")
    await cur.post("opcoes", json={"submodo": "hibrido", "vigia_s": 60})
    await itens(dp); await sim.post("/controle/falha429", json=["dp"])
    await cmd(f, "MoviesSearch", movieIds=[filme["id"]]); await asyncio.sleep(5)
    ok("429 no torrent: nada baixado, mas fica vigiado", "dp" not in await baixados() and any(x["app"] == "radarr" and x["estado"] == "aberto" for x in (await cur.get("reenvios")).json()))
    d = (await cur.get("decisoes", params={"q": "Deadpool"})).json()
    ok("decisão registrada em modo híbrido", bool(d) and d[0]["modo"] == "hibrido", str(d[0]["resumo"] if d else ""))
    await sim.post("/controle/falha429", json=[]); await cur.post("opcoes", json={"submodo": "ia"})
    print("  aguardando o reenvio (no teste a vigia tenta a cada minuto; o normal é 20)...", flush=True)
    if "--sem-espera" not in sys.argv:
        t0 = time.time()
        while time.time() - t0 < 2100 and "dp" not in await baixados(): await asyncio.sleep(15)
        await importar(f)
        await cur.post("opcoes", json={"vigia_s": 1200})
        ok("vigia reenvia e o filme é importado", "dp" in await baixados() and (await f.get(f"movie/{filme['id']}"))["hasFile"], f"{time.time() - t0:.0f}s {[(x['estado'], x['retorno']) for x in (await cur.get('reenvios')).json() if x['app'] == 'radarr'][:2]}")

    # 5. tradicional com simulação
    e = eps[1, 6]
    await cur.post("opcoes", json={"simular": True})
    await s.trocar_perfil([serie["id"]], trad["sonarr"])
    c6 = r("t-dub", "Reincarnated as a Sword S01E06 1080p CR WEB-DL DUAL AAC2.0 H.265-BiOMA {Tags:L0;V9;C2;A=ja,ptbr;S=ptbr;}", 1.2, 50, real=PT_JA, s=1, e=[6])
    d6 = r("t-leg", "[Erai-raws] Reincarnated as a Sword S01E06 1080p CR WEB-DL H.264 {Tags:L0;V9;C1;A=ja;S=en,ptbr;}", 1.4, 50, real=JA_PT, s=1, e=[6])
    await itens(c6, d6)
    vis = [x["title"] for x in await s.get("release", episodeId=e["id"])]
    ok("tradicional recebe títulos sem marca", bool(vis) and not any("CURADOR" in t for t in vis), str(len(vis)))
    await busca(e)
    for _ in range(20):
        await asyncio.sleep(4); d = [x for x in (await cur.get("decisoes", params={"q": "S01E06"})).json() if x["simulada"] and x["grab"]]
        if d: break
    ok("tradicional baixa sozinho e a IA só simula", len({"t-dub", "t-leg"} & set(await baixados())) == 1 and bool(d), str([(x["grab"][:40], (x["vencedor"] or "")[:40]) for x in d]))
    await s.trocar_perfil([serie["id"]], pid["sonarr"])
    print("\nRESULTADO:", "tudo passou" if not falhas else f"falhas: {falhas}")

asyncio.run(main())
