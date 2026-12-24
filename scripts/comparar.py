"""Compara a IA com o motor original usando o Sonarr/Radarr DE VERDADE nos dois braços (mesmos releases, perfis diferentes).

Uso: ./rodar.sh scripts.comparar [arquivo-de-saida]   Retoma de onde parou se o arquivo existir.
"""
import asyncio, json, os, sys, time

import httpx

from app.arr import PERFIL
from app.motor import marcar
from scripts.base_teste import arrs
from testes.cenarios import C, itens

SAIDA = sys.argv[1] if len(sys.argv) > 1 else "docs/resultados.json"
TRAD = "Tradicional (cópia da produção)"


async def cmd(a, nome, **k):
    c = await a.req("POST", "command", {"name": nome, **k})
    for _ in range(90):
        await asyncio.sleep(1)
        c = await a.get(f"command/{c['id']}")
        if c["status"] in ("completed", "failed"): return c


async def preparar_previo(a, o, c, ep):
    if ep["hasFile"]: return
    i = next(x for x in itens() if x["id"] == c["previo"]["id"])
    r = await a.push({"title": marcar(i["titulo"].removesuffix(".mkv"), 50), "downloadUrl": f"http://sim:8701/torrent/{i['id']}.torrent", "protocol": "torrent",
                      "publishDate": "2026-12-20T00:00:00Z", "size": i["tamanho"], "seeders": 20})
    if r[0].get("rejections"): raise RuntimeError(f"previo recusado: {r[0]['rejections']}")
    for _ in range(40):
        await asyncio.sleep(3); await cmd(a, "RefreshMonitoredDownloads")
        if (await a.get(f"episode/{ep['id']}"))["hasFile"]: return
    q = await a.get("queue"); raise RuntimeError(f"previo não importou: {[(x['title'], x.get('statusMessages')) for x in q['records']]}")


async def main():
    s, r = arrs()
    cur = httpx.AsyncClient(base_url="http://curador:8700/api/", timeout=300, auth=("x", os.environ["CURADOR_SENHA"]))
    for a in (s, r):
        a.http.timeout = 900  # busca de temporada de anime no Sonarr é episódio a episódio
        for i in await a.get("indexer"):  # RSS ligado baixaria os cenários antes da medição
            if i["enableRss"]: await a.req("PUT", f"indexer/{i['id']}", {**i, "enableRss": False}, forceSave="true")
    await cur.post("opcoes", json={"simular": False})
    feito = json.load(open(SAIDA)) if os.path.exists(SAIDA) else {}
    real = {i["id"]: i["titulo"] for i in itens()}
    for c in C:
        if c["id"] in feito: continue
        a = s if c["app"] == "sonarr" else r
        pf = {p["name"]: p["id"] for p in await a.get("qualityprofile")}
        o = next(o for o in await a.get("movie" if a.filme else "series") if o["tmdbId" if a.filme else "tvdbId"] == c["obra"])
        await a.trocar_perfil([o["id"]], pf[PERFIL])
        if a.filme: q = {"movieId": o["id"]}; ep = None
        elif c["e"]:
            ep = next(e for e in await a.get("episode", seriesId=o["id"]) if (e["seasonNumber"], e["episodeNumber"]) == (c["s"], c["e"]))
            q = {"episodeId": ep["id"]}
        else: q = {"seriesId": o["id"], "seasonNumber": c["s"]}
        if c.get("previo"): await preparar_previo(a, o, c, ep)
        escopo = f"obra:{c['app']}:{c['obra']}"
        if c.get("pref"): (await cur.post("preferencias", json={"escopo": escopo, "nome": o["title"], "texto": c["pref"]})).raise_for_status()
        if c.get("licao"): (await cur.post("licoes", json={"escopo": escopo, "texto": c["licao"]})).raise_for_status()
        res = {}
        ids = {i["id"] for i in c["itens"]} | ({c["previo"]["id"]} if c.get("repete") else set())
        for braco, perfil in (("tradicional", TRAD), ("ia", PERFIL)):
            await a.trocar_perfil([o["id"]], pf[perfil])
            await cur.post("reler", json={})
            antes, t0 = (await cur.get("estado")).json()["ia"], time.time()
            rel = [x for x in await a.get("release", **q) if x["guid"].split("/")[-1] in ids]
            rel.sort(key=lambda x: x["releaseWeight"])
            ok = [x for x in rel if x["approved"]]
            depois = (await cur.get("estado")).json()["ia"]
            res[braco] = {"escolha": ok[0]["guid"].split("/")[-1] if ok else None, "segundos": round(time.time() - t0, 1), "chamadas_ia": depois["chamadas"] - antes["chamadas"],
                          "recusas": {x["guid"].split("/")[-1]: x["rejections"][:2] for x in rel if not x["approved"]}, "vistos": len(rel)}
        d = [x for x in (await cur.get("decisoes", params={"q": o["title"]})).json() if not x["simulada"]]
        cands, fontes, resumo = {}, [], ""
        for x in d[:6]:
            y = (await cur.get(f"decisoes/{x['id']}")).json()
            meus = [k for k in y["candidatos"] if any(real[i] == k["titulo"] for i in ids)]
            if meus: fontes.append(y["fonte"]); resumo = resumo or y["resumo"]
            for k in meus: cands.setdefault(next(i for i in ids if real[i] == k["titulo"]), {"estado": k["estado"], "nota": k["nota"], "base": k["base"], "motivo": k["motivo"]})
        viv = {i: k for i, k in cands.items() if k["estado"] == "aceito" or "preferiu manter" in k["motivo"]}
        res["regras"] = {"escolha": max(viv, key=lambda i: viv[i]["base"]) if viv else None}
        perg = sorted(i for i, k in cands.items() if k["estado"] == "perguntar")
        def nota(e):
            if e is None: return "certo" if c["melhor"] is None else "perguntou" if set(perg) & set(c["melhor"]) else "nada"
            return "certo" if c["melhor"] and e in c["melhor"] else "aceitavel" if e in (c.get("aceitavel") or []) else "errado"
        for b in ("tradicional", "ia", "regras"): res[b]["resultado"] = nota(res[b]["escolha"]) if b != "tradicional" or res[b]["escolha"] else ("certo" if c["melhor"] is None else "nada")
        if c.get("perguntar") and not set(perg) >= set(c["perguntar"]): res["ia"]["resultado"] = "errado"
        feito[c["id"]] = {"grupo": c.get("grupo", "avaliacao"), "porque": c["porque"], "melhor": c["melhor"], "fontes": fontes, "resumo": resumo, "perguntou": perg, "candidatos": cands, **res}
        json.dump(feito, open(SAIDA, "w"), ensure_ascii=False, indent=1)
        print(f"{c['id']:24} trad={res['tradicional']['resultado']:10}({res['tradicional']['escolha']}) ia={res['ia']['resultado']:10}({res['ia']['escolha']}) regras={res['regras']['resultado']}  {res['ia']['segundos']}s {res['ia']['chamadas_ia']}ch {fontes} | {resumo[:110]}", flush=True)
    for g in ("ajuste", "avaliacao", "avaliacao2"):
        f = [x for x in feito.values() if x["grupo"] == g]
        print(g, len(f), {b: {k: sum(x[b]["resultado"] == k for x in f) for k in ("certo", "aceitavel", "perguntou", "nada", "errado")} for b in ("tradicional", "ia", "regras")})

asyncio.run(main())
