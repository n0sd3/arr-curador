"""Mede a identificação por IA com a pista da busca: nomes brasileiros reais do BJ (devem casar) e a mesma lista com a obra errada (não podem).

Uso: ./real.sh scripts.pistas"""
import asyncio, logging

from app import leitor
from scripts.avaliar import gateway, gravadas, preparar


async def main():
    logging.disable(logging.WARNING); m, a, db = await preparar(); g = gateway(db); reais = []
    for x in gravadas():
        app = "radarr" if x["params"].get("t") == "movie" else "sonarr"
        if not (certa := await m.obra_buscada(app, x["params"])): continue
        for i in await g.buscar(app, x["indexador"], x["params"], automatico=False):
            t = leitor.limpar(i["titulo"]); r = await m.identificar(app, t)
            if not r: reais.append((app, t, certa))
    async def pergunta(app, t, obra):
        for _ in range(8):
            n = m.llm.uso["falhas"]; m.llm.pausa_ate = 0; r = await m.identificar(app, t, limite=9e12, pista=obra)
            if r or m.llm.uso["falhas"] == n: return r
            await asyncio.sleep(20)
        raise SystemExit("IA fora do ar")
    ok = 0; por = {k: sorted({c for ap, _, c in reais if ap == k}) for k in a}
    print("sem identificação hoje:", len(reais))
    for app, t, certa in reais:
        r = await pergunta(app, t, certa); ok += bool(r); print("  ", "casou" if r else "NÃO  ", t[:90], "->", r and r["canonico"])
    erros = n = 0; nomes = {k: {o["id"]: o["title"] for o in await v.obras()} for k, v in a.items()}
    for app, t, certa in reais:
        for outra in [*[x for x in por[app] if x != certa], *list(nomes[app])[:40:8]]:
            if outra == certa: continue
            n += 1; r = await pergunta(app, t, outra)
            if r: erros += 1; print("   ERRO", t[:80], "->", nomes[app][outra])
    print(f"certas {ok}/{len(reais)}; aceitas com a obra errada {erros}/{n}", m.llm.uso)
if __name__ == "__main__": asyncio.run(main())
