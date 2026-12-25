"""Decide sobre respostas REAIS gravadas e compara com o que o Sonarr/Radarr de produção escolheria pelas regras atuais. Não baixa nada.

Uso: ./real.sh scripts.avaliar [saida.json]   O lado "tradicional" refaz em código as regras do *arr a partir do /parse, do perfil da obra e dos arquivos.
"""
import asyncio, glob, json, logging, os, sys, time
from collections import Counter
from urllib.parse import parse_qsl, urlsplit

import httpx

from app import leitor, politica
from app.banco import Banco
from app.llm import LLM
from app.motor import Motor
from app.tarefas import Tarefas
from app.torznab import Gateway
from scripts.real import BASE, arrs

IDX = [{"nome": "nekoBT", "url": "http://nekobt/api"}, {"nome": "BJ-Share", "url": "http://bj-share/api", "sem_anime": True}, {"nome": "Nyaa", "url": "http://nyaa/api", "so_manual": True}]
MODO = os.environ.get("MODO") or "ia"
PRIO = {"nekoBT": 1, "BJ-Share": 2, "Nyaa": 25}


def gravadas(): return [json.load(open(f)) for f in sorted(glob.glob(f"{BASE}/idx/*.json"))]


def gateway(db):
    g = {(x["indexador"], tuple(sorted(x["params"].items()))): x["xml"] for x in gravadas()}
    f = lambda r: httpx.Response(200, content=g[r.url.host, tuple(sorted(parse_qsl(urlsplit(str(r.url)).query)))].encode())
    return Gateway(IDX, db, httpx.AsyncClient(transport=httpx.MockTransport(f)))


async def compilar(llm, txt):
    for n in range(4):  # a GPU é dividida: ocupada não é motivo para abortar a medição
        try: return await politica.compilar(llm, txt)
        except Exception as e: print("IA:", str(e)[:200], flush=True); llm.pausa_ate = 0; await asyncio.sleep(20)
    raise SystemExit("IA fora do ar")


async def preparar(caminho=f"{BASE}/avaliar.db", prefs="scripts/prefs_usuario.json"):
    db = Banco(caminho)
    for tipo, d in json.load(open('app/conhecimento.json')).items():
        for n, v in d.items(): db.x("insert or ignore into saber values(?,?,?,'inicial')", tipo, n, json.dumps(v))
    a = dict(zip(("sonarr", "radarr"), arrs()))
    cfg = {"llm": [{"url": "http://127.0.0.1:11440/v1", "modelo": "bonsai-2:27b", "raciocinio": "none", "cabecalhos_fundo": {"x-queue-lane": "background"}, "cabecalhos_chat": {"x-queue-lane": "chat"}}]}
    for p in cfg["llm"]: p["url"] = p["url"].replace("host.docker.internal", "127.0.0.1")
    llm = LLM(cfg["llm"]); m = Motor(db, llm, a)
    print("reputação medida em", await Tarefas(m).reputacao(), "grupos")
    c = f"{BASE}/politicas.json"; pol = json.load(open(c)) if os.path.exists(c) else {}
    textos = json.load(open(prefs))
    for e, t in textos.items():
        txt = t if e == "global" else f"[GERAL]\n{textos['global']}\n\n[ESPECÍFICO: em conflito com o geral, vale este, inclusive zerando pesos que ele dispensa]\n{t}"
        if txt not in pol: pol[txt] = await compilar(llm, txt); json.dump(pol, open(c, "w"), ensure_ascii=False)
        db.x("insert or replace into prefs values(?,?,?,?,0)", e, e, t, json.dumps(pol[txt]))
    return m, a, db


async def original(a, o, itens, automatico=True):
    """Escolha do *arr hoje: (item|None, {título: recusa}). Ordem do DownloadDecisionComparer: qualidade, nota, nº de episódios, prioridade do indexador, seeders, tamanho."""
    p = next(x for x in await a.perfis() if x["id"] == o["qualityProfileId"]); notas = {f["format"]: f["score"] for f in p["formatItems"]}
    pos = lambda q: next((n for n, i in enumerate(p["items"]) if i["allowed"] and q in [(z.get("quality") or {}).get("id") for z in (i.get("items") or [i])]), None)
    tags = {t["id"]: t["label"] for t in await a.get("tag")}; boas, ruins = [], {}
    for i in itens:
        t = i["titulo"]; r = await a.parse(t); inf = r.get("parsedMovieInfo" if a.filme else "parsedEpisodeInfo") or {}; alvo = r.get("movie" if a.filme else "series"); eps = r.get("episodes") or []
        nota = sum(notas.get(c["id"], 0) for c in r.get("customFormats") or []); q = ((inf.get("quality") or {}).get("quality") or {}).get("id", 0); motivo = None
        if not alvo or alvo["id"] != o["id"] or (not a.filme and not eps): motivo = "título não reconhecido"
        elif not a.filme and i["indexador"] == "BJ-Share" and "bj-share" not in [tags[x] for x in o["tags"]]: motivo = "série sem a etiqueta do BJ"
        elif automatico and i["indexador"] == "Nyaa": motivo = "Nyaa só manual"
        elif pos(q) is None: motivo = "qualidade fora do perfil"
        elif nota < p["minFormatScore"]: motivo = f"nota {nota} abaixo do mínimo {p['minFormatScore']}"
        elif (i["seeders"] or 0) < 1 and i["seeders"] is not None: motivo = "sem seeders"
        else:
            ids = {e["id"] for e in eps}; alvos = {e.get("episodeFileId") for e in await a.episodios(o["id"]) if e["id"] in ids} if not a.filme else None
            for f in await a.arquivos(o["id"]):
                if alvos is not None and f["id"] not in alvos: continue
                fq, fn = pos(f["quality"]["quality"]["id"]), f.get("customFormatScore", 0)
                fq = -1 if fq is None else fq
                if pos(q) < fq: motivo = "qualidade menor que a do arquivo"
                elif pos(q) == fq and nota < fn + max(1, p["minUpgradeFormatScore"]): motivo = f"nota {nota} não supera a do arquivo ({fn})"
                elif pos(q) == fq and fn >= p["cutoffFormatScore"]: motivo = "arquivo já atingiu o limite"
        if motivo: ruins[t] = motivo
        else: boas.append(((pos(q), nota, len(eps), -PRIO[i["indexador"]], round(__import__("math").log10(max(1, i["seeders"] or 1))), -(i["tamanho"] or 0)), i))
    return (max(boas, key=lambda x: x[0])[1] if boas else None), ruins


async def main():
    logging.disable(logging.WARNING)
    m, a, db = await preparar(); g = gateway(db); saida, tot = [], Counter()
    for x in gravadas():
        app = "radarr" if x["params"].get("t") == "movie" else "sonarr"; ar = a[app]
        rss = not ({"q", "tvdbid", "imdbid"} & set(x["params"])); auto = x["indexador"] != "nyaa"
        its = await g.buscar(app, x["indexador"], x["params"], automatico=auto); pista = await m.obra_buscada(app, x["params"])
        for i in its: i["pista"] = pista
        n0, t0 = m.llm.uso["chamadas"], time.time()
        r0 = ar.n["rede"]; m.db.gravar("prazo_s", 300)
        for tent in range(6):  # GPU ocupada: alvo decidido pela reserva não mede a IA; repete até ela responder
            ds = await m.processar(app, "rss" if rss else "busca", its, simular=True, forcar=MODO)
            if tent == 0: dt, frias = time.time() - t0, sum(d["fonte"].startswith("reserva") for d in ds)
            if not any(d["fonte"].startswith("reserva") for d in ds): break
            m.llm.pausa_ate = 0; await asyncio.sleep(20)
        nid = [i["titulo"] for i in its if not i.get("ident")]
        reg = {"indexador": x["indexador"], "params": x["params"], "rss": rss, "itens": len(its), "reserva_na_1a": frias, "omitidos": sum(bool(i.get("omitir")) for i in its), "seg": round(dt, 1), "ia": m.llm.uso["chamadas"] - n0, "arr": ar.n["rede"] - r0, "sem_obra": nid, "alvos": []}
        for d in ds:
            o = await ar.obra(d["obra"]); ts = {c["titulo"] for c in d["candidatos"]}
            v, ruins = await original(ar, o, [i for i in its if i["titulo"] in ts], auto)
            reg["alvos"].append({"alvo": d["nome"], "perfil": o["qualityProfileId"], "fonte": d["fonte"], "ia": d["vencedor"], "resumo": d["resumo"], "original": v and v["titulo"], "atual": d["atual"] and {"titulo": d["atual"]["titulo"], **{k: d["atual"]["fatos"].get(k) for k in ("audio_pt", "legenda_pt", "resolucao", "codec", "tamanho")}},
                "candidatos": [{"titulo": c["titulo"], "canonico": c["canonico"], "estado": c["estado"], "nota": c["nota"], "base": c["base"], "motivo": c["motivo"], "arr": ruins.get(c["titulo"], "aceita"), **{k: c["fatos"].get(k) for k in ("audio_pt", "legenda_pt", "prova_audio", "prova_legenda", "resolucao", "codec", "tamanho", "seeders", "grupo")}} for c in d["candidatos"]]})
            tot["alvos"] += 1; tot[f"fonte {d['fonte']}"] += 1; tot["iguais" if d["vencedor"] == (v and v["titulo"]) else "diferentes"] += 1
        saida.append(reg); json.dump(saida, open(sys.argv[1] if len(sys.argv) > 1 else f"{BASE}/avaliacao.json", "w"), ensure_ascii=False, indent=1)
        print(x["indexador"], {k: v for k, v in x["params"].items() if k != "cat"}, f"itens {len(its)} sem obra {len(nid)} alvos {len(ds)} | {dt:.1f}s reserva {frias} ia {reg['ia']} arr {reg['arr']}", flush=True)
        for d in reg["alvos"]:
            if d["ia"] != d["original"] or not rss: print("   ", "=" if d["ia"] == d["original"] else "≠", d["alvo"], "| IA:", (d["ia"] or "nada")[:95], "| ORIG:", (d["original"] or "nada")[:95], "|", d["resumo"][:130])
    print(dict(tot), m.llm.uso)
if __name__ == "__main__": asyncio.run(main())
