"""Biblioteca inteira: identifica todo release já baixado (gabarito = obra e episódio do histórico/arquivo) e simula um RSS de tudo. Sem IA. ./real.sh scripts.escala"""
import asyncio, json, logging, time
from collections import Counter

from app import leitor
from app.banco import Banco
from app.motor import Motor
from scripts.real import BASE, arrs


class SemIA:
    provs = [{"modelo": "nenhum"}]; n = 0
    async def json(self, *a, **k):
        from app.llm import IAIndisponivel
        self.n += 1; raise IAIndisponivel("desligada no teste")


async def main():
    logging.disable(logging.ERROR); s, r = arrs(); ia = SemIA(); db = Banco(":memory:"); m = Motor(db, ia, {"sonarr": s, "radarr": r}); ruins = []
    for a in (s, r):
        certo = {}
        for o in await a.obras():
            ep = {} if a.filme else {e["id"]: e for e in await a.episodios(o["id"])}
            for f in await a.arquivos(o["id"]):
                if n := f.get("sceneName"):
                    es = [e for e in ep.values() if e.get("episodeFileId") == f["id"]]
                    certo.setdefault(n, (o["id"], None if a.filme else es[0]["seasonNumber"] if es else None, {e["episodeNumber"] for e in es}))
            for h in await a.get("history/movie" if a.filme else "history/series", **{"movieId" if a.filme else "seriesId": o["id"], "eventType": "grabbed"}):
                e = ep.get(h.get("episodeId")); v = certo.setdefault(h["sourceTitle"], (o["id"], e and e["seasonNumber"], set()))
                if e and v[1] == e["seasonNumber"]: v[2].add(e["episodeNumber"])
        r0, t0 = a.n["rede"], time.time(); vaga = asyncio.Semaphore(8); c = Counter()

        async def um(t, v):
            async with vaga: i = await m.identificar(a.app, leitor.limpar(t))
            if not i: k = "não reconhecido"
            elif i["obra"] != v[0]: k = "OBRA ERRADA"
            elif i["duvida"]: k = "pergunta"
            elif a.filme or v[1] is None or i["temporada"] == v[1] and (not i["episodios"] or not v[2] or set(i["episodios"]) & v[2]): k = "certo"
            else: k = "EPISÓDIO ERRADO"
            c[k] += 1
            if i and i.get("trad_cego"): c["(só o Curador reconhece)"] += 1
            if k != "certo": ruins.append((a.app, k, t, i and (i["obra"], i["temporada"], i["episodios"], i["duvida"]), [v[0], v[1], sorted(v[2])]))
        await asyncio.gather(*(um(t, v) for t, v in certo.items()))
        dt = time.time() - t0; print(a.app, len(certo), "títulos", dict(c), f"{dt:.1f}s, /parse {a.n['rede'] - r0}, pediria IA {ia.n}")
        t0 = time.time(); await asyncio.gather(*(um(t, v) for t, v in certo.items())); print(f"   de novo, com cache: {time.time() - t0:.1f}s"); ia.n = 0
    json.dump(ruins[:len(ruins)], open(f"{BASE}/escala-ruins.json", "w"), ensure_ascii=False, indent=0)
    vistos = set()
    for x in ruins:
        if x[2] not in vistos: vistos.add(x[2]); print(x)
asyncio.run(main())
