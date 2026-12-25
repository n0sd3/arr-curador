"""Modo tradicional sobre respostas REAIS: o XML que sai do gateway tem de ser o que entrou. ./real.sh scripts.fidelidade

Biblioteca, perfis e /parse são os de produção (leitura); indexadores são a gravação; a IA é falsa, para exercitar normal, ocupada e fora do ar.
"""
import asyncio, json, os, time
import xml.etree.ElementTree as ET
from urllib.parse import urlencode

import httpx

CFG = '[acesso]\nsenha="x-x-x-x-x"\nchave_torznab="0123456789abcdef"\n'
open("/tmp/c.toml", "w").write(CFG); os.environ.update(CURADOR_CONFIG="/tmp/c.toml", CURADOR_DADOS="/tmp")
from app import leitor, main as M  # noqa: E402
from app.arr import PERFIL  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.motor import Motor  # noqa: E402
from scripts.avaliar import gateway, gravadas  # noqa: E402
from scripts.real import arrs  # noqa: E402

fmt = lambda el: ET.canonicalize(ET.tostring(el), strip_text=True)


def ia(modo):
    async def f(r):
        if modo == "fora": raise httpx.ConnectError("fora")
        if modo == "ocupada": await asyncio.sleep(70)
        c = json.loads(json.loads(r.content)["messages"][1]["content"]).get("candidatos")
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"ordem": [x["id"] for x in c], "motivo": "ok"} if c else {})}, "finish_reason": "stop"}]})
    return LLM([{"url": "http://ia/v1", "modelo": "falso"}], httpx.AsyncClient(transport=httpx.MockTransport(f)))


async def rodada(nome, modo="normal", parse=None, curador=False, auto=True):
    db = M.Banco(":memory:"); s, r = arrs(); a = {"sonarr": s, "radarr": r}
    for x in a.values():
        async def sim(): return auto
        x.busca_automatica_ativa = sim
        if curador:  # uma obra qualquer com o Curador obriga o motor a reconhecer os títulos antes de responder
            pf, ob = x.perfis, x.obras
            async def perfis(pf=pf): return await pf() + [{"id": 99, "name": PERFIL, "items": [], "formatItems": [], "minFormatScore": 1}]
            async def obras(ob=ob): l = await ob(); return [{**l[0], "qualityProfileId": 99}, *l[1:]]
            x.perfis, x.obras = perfis, obras
        if parse:
            async def p2(t, _=x): return await parse()
            x.parse = p2
    M.db, M.arrs, M.llm, M.gw = db, a, ia(modo), gateway(db); M.motor = Motor(db, M.llm, a)
    tempos, n, fora, dif = [], 0, [], []
    async with httpx.AsyncClient(transport=httpx.ASGITransport(M.app), base_url="http://g", timeout=200) as h:
        for g in gravadas():
            app = "radarr" if g["params"]["t"] == "movie" else "sonarr"; t0 = time.time()
            x = await h.get(f"/torznab/{app}/{g['indexador']}/api?" + urlencode({**g["params"], "apikey": "0123456789abcdef"}))
            tempos.append(time.time() - t0)
            if g["indexador"] == "nyaa" and auto: assert "<item" not in x.text; continue  # automática: Nyaa é só manual, fica fora
            ent, sai = [fmt(i) for i in ET.fromstring(g["xml"]).iter("item")], [fmt(i) for i in ET.fromstring(x.content).iter("item")]
            n += len(ent); falta = [e for e in ent if e not in sai]; fora += [ET.fromstring(e).findtext("title") for e in falta]
            if [e for e in ent if e in sai] != sai: dif.append(g["params"])
    print(f"{nome}: {len(tempos)} consultas, {n} itens, omitidos {len(fora)}, consultas com item alterado ou fora de ordem {len(dif)}, tempo máx {max(tempos):.2f}s média {sum(tempos)/len(tempos):.2f}s")
    for t in fora[:4]: print("   omitido:", t[:110])
    for t in M.motor.fundo: t.cancel()
    return dif


async def main():
    async def lento(): await asyncio.sleep(20); return {}
    async def falha(): raise RuntimeError("HTTP 500")
    await rodada("IA normal"); await rodada("IA ocupada (70 s)", "ocupada"); await rodada("IA fora do ar", "fora")
    await rodada("busca interativa, com Nyaa", auto=False)
    await rodada("Sonarr/Radarr falhando no /parse", parse=falha)
    await rodada("uma obra no Curador, IA ocupada", "ocupada", curador=True)
    await rodada("uma obra no Curador, /parse a 20 s cada", parse=lento, curador=True)
import logging; logging.disable(logging.ERROR)
asyncio.run(main())
