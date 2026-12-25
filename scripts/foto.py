"""Grava a biblioteca (episódios, arquivos) e resume os casos úteis para teste."""
import asyncio
from collections import Counter
from scripts.real import arrs


async def main():
    s, r = arrs(); n = Counter()
    for a in (s, r):
        for o in sorted(await a.obras(), key=lambda o: o["title"]):
            f = await a.arquivos(o["id"]); e = [] if a.filme else await a.episodios(o["id"])
            idi = Counter("DUB" if {"por", "pt"} & set((x.get("mediaInfo") or {}).get("audioLanguages", "").split("/")) else "LEG" if {"por", "pt"} & set((x.get("mediaInfo") or {}).get("subtitles", "").split("/")) else "sem" for x in f)
            falta = [f"S{x['seasonNumber']}E{x['episodeNumber']}" for x in e if x["monitored"] and not x["hasFile"] and x["seasonNumber"] and x.get("airDateUtc", "9") < "2026-12-24"]
            n.update(eps=len(e), arqs=len(f), falta=len(falta))
            print(a.app[0], o["id"], o.get("tvdbId") or o["tmdbId"], o["title"][:45], o.get("seriesType", ""), "p%d" % o["qualityProfileId"], o.get("tags"), dict(idi), "falta", len(falta), falta[:3])
    print(n, s.n, r.n)
asyncio.run(main())
