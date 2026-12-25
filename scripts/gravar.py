"""Busca no Prowlarr de produção UMA vez e grava. Só t=search/tvsearch/movie; nunca segue link de download. Chave removida do que vai ao disco."""
import asyncio, hashlib, json, os, re, sys, time

import httpx

BASE = "dados-prod/v2/idx"
ID, PAUSA = {"nekobt": 1, "bj-share": 5, "nyaa": 7}, {"nekobt": 6, "bj-share": 25, "nyaa": 10}
S = {o["title"]: o for o in json.load(open("dados-prod/v2/s-series.json"))}
F = {o["title"]: o for o in json.load(open("dados-prod/v2/r-movie.json"))}


def tv(t, s, e=None, cat="5070"): return {"t": "tvsearch", "cat": cat, "tvdbid": str(S[t]["tvdbId"]), "season": str(s), **({"ep": str(e)} if e else {})}
def tvi(t, s, e=None): return {"t": "tvsearch", "cat": "5000,5050", "imdbid": S[t]["imdbId"].removeprefix("tt"), "season": str(s), **({"ep": str(e)} if e else {})}
def fi(t): return {"t": "movie", "cat": "2000", "imdbid": F[t]["imdbId"].removeprefix("tt")}
def fq(t): return {"t": "movie", "cat": "2000,2020", "q": f"{t} {F[t]['year']}"}


FILA = [("nekobt", {"t": "tvsearch", "cat": "5000,5070"}), ("nekobt", {"t": "movie", "cat": "2000,2020"})] + [("nekobt", tv(*x)) for x in (
    ("Reincarnated as a Sword", 2, 11), ("High School D×D", 1), ("Daemons of the Shadow Realm", 1, 1), ("Dorohedoro", 2, 1), ("The Apothecary Diaries", 2, 5), ("KAMUI: He's Behind You", 1, 8),
    ("HELL MODE: The Hardcore Gamer Dominates in Another World with Garbage Balancing", 1, 1), ("That Time I Got Reincarnated as a Slime", 4, 1), ("Welcome to Demon School! Iruma-kun", 4, 1),
    ("Petals of Reincarnation", 1, 1), ("Rosario + Vampire", 1), ("Wistoria: Wand and Sword", 1, 5), ("The Qwaser of Stigmata", 2), ("Clevatess", 1), ("The Apothecary Diaries", 1), ("Ranma ½ (2024)", 1)) if x[0] in S] + [("nekobt", fq(x)) for x in ("Your Name.", "Rascal Does Not Dream of a Dreaming Girl")] + [
    ("nyaa", {"t": "tvsearch", "cat": "5070", "q": "Reincarnated as a Sword", "season": "2", "ep": "11"}), ("nyaa", {"t": "search", "cat": "5070", "q": "WF PT-BR"}), ("nyaa", {"t": "search", "cat": "5070", "q": "PT-BR"}),
    ("bj-share", {"t": "tvsearch", "cat": "5000,5050"}), ("bj-share", {"t": "movie", "cat": "2000"}), ("bj-share", tvi("FROM", 2)), ("bj-share", tvi("Tulsa King", 1, 1)), ("bj-share", tvi("Landman", 1)),
    ("bj-share", fi("Harry Potter and the Chamber of Secrets")), ("bj-share", fi("The Hunger Games: Catching Fire")), ("bj-share", fi("Hellboy"))]


def arq(n, p): return f"{BASE}/{n}-{hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()[:12]}.json"


async def main():
    os.makedirs(BASE, exist_ok=True); k = os.environ["PP"]; parado = set()
    async with httpx.AsyncClient(timeout=100, follow_redirects=False) as h:
        for n, p in FILA:
            if os.path.exists(arq(n, p)) or n in parado: continue
            t0 = time.time()
            try: r = await h.get(f"http://127.0.0.1:9696/{ID[n]}/api", params=p, headers={"X-Api-Key": k})
            except httpx.HTTPError as e: print(n, p, type(e).__name__); parado.add(n); continue
            x = r.text.replace(k, "REDIGIDA"); seg = time.time() - t0
            print(n, r.status_code, f"{seg:.1f}s", len(re.findall("<item>", x)), "itens", {a: b for a, b in p.items() if a != "cat"}, "" if r.status_code == 200 else x[:200], flush=True)
            if r.status_code != 200 or "<error" in x[:300]: parado.add(n); print("PARADO", n, x[:200]); continue
            json.dump({"indexador": n, "params": p, "seg": seg, "xml": x}, open(arq(n, p), "w"), ensure_ascii=False)
            await asyncio.sleep(PAUSA[n])
    print("fim", parado or "sem erro")
if __name__ == "__main__": asyncio.run(main())
