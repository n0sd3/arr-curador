"""Cliente das APIs v3 do Sonarr e do Radarr (só endpoints públicos e estáveis)."""
import time

import httpx

MARCA = "CURADOR"  # sufixo que leva o veredito até o *arr: CURADOR87 = aceito com nota 87, CURADORXX = recusado
PERFIL = "Curador (IA)"


def _cf(nome, regex):
    return {"name": nome, "includeCustomFormatWhenRenaming": False, "specifications": [{
        "name": "marca", "implementation": "ReleaseTitleSpecification", "negate": False, "required": True,
        "fields": [{"name": "value", "value": regex}]}]}


# Nota 0-99 decomposta em dezena e unidade: 20 formatos fixos que ninguém precisa editar.
FORMATOS = {"Curador: aceito": (rf"\b{MARCA}\d\d\b", 1), "Curador: recusado": (rf"\b{MARCA}XX\b", -100000)}
for _d in range(1, 10):
    FORMATOS[f"Curador: dezena {_d}"] = (rf"\b{MARCA}{_d}\d\b", _d * 100)
    FORMATOS[f"Curador: unidade {_d}"] = (rf"\b{MARCA}\d{_d}\b", _d * 10)


class Arr:
    def __init__(self, app, url, chave, cliente=None):
        self.app, self.url = app, url.rstrip("/")
        self.http = cliente or httpx.AsyncClient(timeout=60)
        self.cab = {"X-Api-Key": chave}
        self._mem = {}

    @property
    def filme(self): return self.app == "radarr"

    async def req(self, metodo, rota, corpo=None, **params):
        r = await self.http.request(metodo, f"{self.url}/api/v3/{rota}", json=corpo, params=params or None, headers=self.cab)
        if r.status_code >= 400:
            raise RuntimeError(f"{self.app} {metodo} {rota}: HTTP {r.status_code} {r.text[:300]}")
        return r.json() if r.content else None

    async def get(self, rota, **p): return await self.req("GET", rota, **p)

    async def _cache(self, k, seg, f):
        v = self._mem.get(k)
        if v and v[0] > time.time(): return v[1]
        r = await f()
        self._mem = {a: b for a, b in self._mem.items() if b[0] > time.time()} | {k: (time.time() + seg, r)}
        return r

    def esquecer(self): self._mem.clear()

    async def obras(self):  # 5 s: obra nova ou perfil trocado precisa valer já na primeira busca
        return await self._cache("obras", 5, lambda: self.get("movie" if self.filme else "series"))

    async def obra(self, id):
        o = next((o for o in await self.obras() if o["id"] == id), None)
        if not o and self._mem["obras"][0] - time.time() < 3:  # recém-adicionada: a lista guardada ainda não a tem
            self._mem.pop("obras")
            o = next((o for o in await self.obras() if o["id"] == id), None)
        return o

    async def fila(self):
        return await self._cache("fila", 20, lambda: self.get("queue", pageSize=1000))

    async def formatos(self):
        return await self._cache("cfs", 60, lambda: self.get("customformat"))

    async def perfis(self):
        return await self._cache("perfis", 5, lambda: self.get("qualityprofile"))

    async def episodios(self, serie):
        return await self._cache(("ep", serie), 30, lambda: self.get("episode", seriesId=serie))

    async def arquivos(self, obra):
        if self.filme: return await self._cache(("arq", obra), 30, lambda: self.get("moviefile", movieId=obra))
        return await self._cache(("arq", obra), 30, lambda: self.get("episodefile", seriesId=obra))

    async def parse(self, titulo): return await self.get("parse", title=titulo)

    async def busca_automatica_ativa(self):
        """O *arr não avisa ao indexador se a busca é automática ou interativa; a fila de comandos revela."""
        nomes = {"EpisodeSearch", "SeasonSearch", "SeriesSearch", "MissingEpisodeSearch", "CutoffUnmetEpisodeSearch",
                 "MoviesSearch", "MissingMoviesSearch", "CutoffUnmetMoviesSearch"}
        return any(c.get("name") in nomes and c.get("status") == "started" for c in await self.get("command"))

    async def push(self, rel):
        return await self.req("POST", "release/push", rel)

    # ------------------------------------------------------------ instalação
    async def instalar_perfil(self):
        """Cria (ou corrige) os formatos e o perfil do Curador. Não toca em nenhum outro perfil nem formato."""
        existentes = {c["name"]: c for c in await self.get("customformat")}
        ids = {}
        for nome, (rx, _) in FORMATOS.items():
            corpo = _cf(nome, rx)
            if nome in existentes:
                ids[nome] = existentes[nome]["id"]
                if existentes[nome]["specifications"][0]["fields"][0]["value"] != rx:
                    await self.req("PUT", f"customformat/{ids[nome]}", {**corpo, "id": ids[nome]})
            else:
                ids[nome] = (await self.req("POST", "customformat", corpo))["id"]
        base = await self.get("qualityprofile/schema")
        quals = []
        for i in base["items"]:
            quals += i["items"] if i.get("items") else [{"quality": i["quality"], "items": [], "allowed": True}]
        for q in quals: q["allowed"] = True
        base.update(name=PERFIL, upgradeAllowed=True, cutoff=1000, minFormatScore=1, cutoffFormatScore=100000, minUpgradeFormatScore=1,
                    items=[{"id": 1000, "name": "Curador decide", "allowed": True, "items": quals}])
        notas = {ids[n]: s for n, (_, s) in FORMATOS.items()}
        for f in base["formatItems"]: f["score"] = notas.get(f["format"], 0)
        velho = next((p for p in await self.get("qualityprofile") if p["name"] == PERFIL), None)
        if self.filme:  # idioma "Any": quem julga idioma é o motor
            base["language"] = {"id": -1, "name": "Any"}
        if velho: r = await self.req("PUT", f"qualityprofile/{velho['id']}", {**base, "id": velho["id"]})
        else: r = await self.req("POST", "qualityprofile", {k: v for k, v in base.items() if k != "id"})
        self.esquecer()
        return r["id"]

    async def trocar_perfil(self, ids, perfil):
        if not ids: return
        campo = "movieIds" if self.filme else "seriesIds"
        await self.req("PUT", "movie/editor" if self.filme else "series/editor", {campo: ids, "qualityProfileId": perfil})
        self.esquecer()
