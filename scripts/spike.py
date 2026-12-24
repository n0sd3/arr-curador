"""Prova de integração: legendado no disco -> oferta dual -> grab -> import -> segundo ciclo sem novo grab."""
import asyncio, httpx
from scripts.base_teste import arrs, base, indexador, adicionar

T = "{Tags: A=ja; S=ptbr,en}"
LEG = {"id": "leg", "titulo": "Reincarnated as a Sword S01E01 1080p CR WEB-DL AAC2.0 H.264 CURADOR40-VARYG", "s": 1, "e": [1], "real": {"audio": ["ja"], "legendas": ["pt", "en"]}}
DUB = {"id": "dub", "titulo": "Reincarnated as a Sword S01E01 1080p CR WEB-DL DUAL AAC2.0 H.264 CURADOR85-BiOMA", "s": 1, "e": [1], "real": {"audio": ["pt", "ja"], "legendas": ["pt"]}}
RUIM = {"id": "ruim", "titulo": "Reincarnated as a Sword S01E01 2160p CR WEB-DL H.265 CURADORXX-LIXO", "s": 1, "e": [1]}

async def main():
    s, _ = arrs(); sim = httpx.AsyncClient(base_url="http://sim:8701", timeout=60)
    await base(s); perfil = await s.instalar_perfil(); print("perfil", perfil)
    await sim.post("/controle/itens", json=[LEG])
    await indexador(s, "spike", "http://sim:8701/nekobt")
    serie = await adicionar(s, "tvdb:410378", perfil, "standard"); print(serie["title"], serie["id"])
    await asyncio.sleep(8)
    ep = next(e for e in await s.get("episode", seriesId=serie["id"]) if e["seasonNumber"] == 1 and e["episodeNumber"] == 1)
    async def cmd(nome, **k):
        c = await s.req("POST", "command", {"name": nome, **k})
        for _ in range(60):
            await asyncio.sleep(1)
            c = await s.get(f"command/{c['id']}")
            if c["status"] in ("completed", "failed"): return c["status"], c.get("message")
    async def importar():
        for _ in range(40):
            await asyncio.sleep(3); await cmd("RefreshMonitoredDownloads")
            q = await s.get("queue", includeUnknownSeriesItems="true")
            if not q["records"]: break
        else: print("FILA PRESA", [(r["title"], r.get("trackedDownloadState"), r.get("statusMessages")) for r in q["records"]])
        a = await s.get("episodefile", seriesId=serie["id"])
        print("   arquivo:", [(f["relativePath"], f.get("sceneName"), f["customFormatScore"], f["mediaInfo"]["audioLanguages"], f["mediaInfo"]["subtitles"]) for f in a])
    async def ciclo(itens, rotulo):
        await sim.post("/controle/itens", json=itens)
        print(rotulo, await cmd("EpisodeSearch", episodeIds=[ep["id"]]))
        await importar()
        print("   baixados:", [b["id"] for b in (await sim.get("/controle/estado")).json()["baixados"]])
    await sim.post("/controle/zerar")
    await ciclo([LEG, RUIM], "1 legendado+recusado")
    await ciclo([LEG, DUB, RUIM], "2 surge dual")
    await ciclo([{**LEG, "titulo": LEG["titulo"].replace("40", "XX")}, {**DUB, "titulo": DUB["titulo"].replace("85", "XX")}, RUIM], "3 repetição (motor recusa por já ter)")
    for r in await s.get("release", episodeId=ep["id"]): print("  interativa:", r["title"], r["customFormatScore"], r["rejections"], r.get("releaseGroup"))
asyncio.run(main())
