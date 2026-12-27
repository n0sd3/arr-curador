"""Gateway Torznab: o *arr consulta aqui, o gateway consulta os indexadores reais e devolve os itens com o veredito."""
import asyncio, logging, time, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx
from defusedxml.ElementTree import fromstring

log = logging.getLogger("curador.torznab")
NS = {"torznab": "http://torznab.com/schemas/2015/feed", "newznab": "http://www.newznab.com/DTD/2010/feeds/attributes/", "atom": "http://www.w3.org/2005/Atom"}
for k, v in NS.items(): ET.register_namespace(k, v)
MAX_BYTES = 12_000_000


class ErroIndexador(Exception): pass


class Gateway:
    def __init__(self, indexadores, db, cliente=None):
        self.idx = {i["nome"].lower().replace(" ", "-"): i for i in indexadores}
        self.db, self.http = db, cliente or httpx.AsyncClient(timeout=40, follow_redirects=True)
        self.pausa, self.saude, self.mem = dict(db.cfg("pausa", {})) if db else {}, {}, {}  # a pausa sobrevive a reinício: o tracker continua contando

    def escolher(self, app, quais, anime, automatico=False):
        nomes = list(self.idx) if quais == "todos" else [q for q in quais.split(",") if q in self.idx]
        return {n: self.idx[n] for n in nomes if app in self.idx[n].get("apps", ["sonarr", "radarr"]) and not (anime and self.idx[n].get("sem_anime"))
                and not (automatico and self.idx[n].get("so_manual"))}

    async def _um(self, nome, params):
        i = self.idx[nome]
        k = (nome, tuple(sorted(params.items())))
        if (m := self.mem.get(k)) and m[0] > time.time(): return m[1]
        if (p := self.pausa.get(nome, 0)) > time.time(): raise ErroIndexador(f"{nome}: em pausa por mais {int(p - time.time())}s (limite do indexador)")
        try: r = await self.http.get(i["url"], params={**params, **({"apikey": i["chave"]} if i.get("chave") else {})})
        except httpx.HTTPError as e:
            self.saude[nome] = f"falha: {type(e).__name__}"
            raise ErroIndexador(f"{nome}: {type(e).__name__}") from None  # sem a URL: ela contém a chave
        if r.status_code == 429:
            seg = int(r.headers.get("retry-after") or 0) if (r.headers.get("retry-after") or "0").isdigit() else 0
            self.pausa[nome] = time.time() + min(21600, max(300, seg))
            if self.db: self.db.gravar("pausa", self.pausa)
        if r.status_code != 200:
            self.saude[nome] = f"HTTP {r.status_code}"
            raise ErroIndexador(f"{nome}: HTTP {r.status_code}")
        if len(r.content) > MAX_BYTES: raise ErroIndexador(f"{nome}: resposta grande demais")
        try: raiz = fromstring(r.content)
        except Exception: raise ErroIndexador(f"{nome}: XML inválido") from None
        if raiz.tag == "error": raise ErroIndexador(f"{nome}: {raiz.get('description', 'erro')[:120]}")
        self.saude[nome] = "ok"
        self.mem = {a: b for a, b in self.mem.items() if b[0] > time.time()}
        self.mem[k] = (time.time() + (3600 if params.get("t") == "caps" else 300 if params.get("q") else 45), r.content)
        return r.content

    async def caps(self, app, quais):
        """Interseção do que os indexadores aceitam: assim o *arr só envia parâmetros que todos entendem."""
        rs = await asyncio.gather(*(self._um(n, {"t": "caps"}) for n in self.escolher(app, quais, False)), return_exceptions=True)
        if not rs: raise ErroIndexador("nenhum indexador configurado para este app")
        if ruim := next((r for r in rs if not isinstance(r, bytes)), None): raise ErroIndexador(str(ruim))  # o *arr guarda a resposta por dias: parcial anunciaria o que nem todos aceitam
        raizes = [fromstring(r) for r in rs]
        base = raizes[0]
        for tag in ("search", "tv-search", "movie-search"):
            nos = [r.find(f"searching/{tag}") for r in raizes]
            b = base.find(f"searching/{tag}")
            if b is None: continue
            com = [set((n.get("supportedParams") or "q").split(",")) for n in nos if n is not None and n.get("available") == "yes"]
            b.set("available", "yes" if com else "no")
            if any(n is not None and n.get("searchEngine") != "raw" for n in nos): b.attrib.pop("searchEngine", None)
            b.set("supportedParams", ",".join(sorted(set.intersection(*com))) if com else "q")
        cats, vistos = base.find("categories"), set()
        if cats is not None:
            vistos = {c.get("id") for c in cats}
            for r in raizes[1:]:
                for c in r.findall("categories/category"):
                    if c.get("id") not in vistos: cats.append(c); vistos.add(c.get("id"))
        return ET.tostring(base, encoding="utf-8", xml_declaration=True)

    async def buscar(self, app, quais, params, automatico=False, obra_anime=False):
        cats = [c for c in params.get("cat", "").split(",") if c]
        nomes = self.escolher(app, quais, anime=obra_anime or app == "sonarr" and bool(cats) and all(c == "5070" for c in cats), automatico=automatico)
        sem = {**params, "cat": ",".join(c for c in cats if c != "5070")} if app == "sonarr" and cats else params  # a categoria de anime nem chega ao indexador sem anime
        rs = await asyncio.gather(*(self._um(n, sem if self.idx[n].get("sem_anime") else params) for n in nomes), return_exceptions=True)
        itens, erros = [], []
        for nome, r in zip(nomes, rs):
            if isinstance(r, ErroIndexador): erros.append(str(r)); log.warning("%s", r); continue
            if isinstance(r, BaseException): raise r
            for el in fromstring(r).iter("item"):
                if x := self._item(el, self.idx[nome]["nome"]): itens.append({**x, "id": f"i{len(itens)}", "sem_anime": bool(self.idx[nome].get("sem_anime"))})
        if nomes and len(erros) == len(nomes): raise ErroIndexador("; ".join(erros))
        return itens

    async def buscar_obra(self, app, params, codigos, obra_anime=False):
        """Busca manual como o *arr faz: pelo código da obra onde o site aceita; sem código ou sem resultado, pelo nome."""
        async def um(nome):
            no = fromstring(await self._um(nome, {"t": "caps"})).find("searching/" + ("movie-search" if params["t"] == "movie" else "tv-search"))
            aceita = (no.get("supportedParams") or "").split(",") if no is not None and no.get("available") == "yes" else []
            cod = {k: str(v) for k, v in codigos.items() if v and k in aceita}
            achados = await self.buscar(app, nome, {k: v for k, v in params.items() if k != "q"} | cod, obra_anime=obra_anime) if cod else []
            return [{**i, "por_codigo": True} for i in achados] or [{**i, "por_codigo": False} for i in await self.buscar(app, nome, params, obra_anime=obra_anime)]
        rs = await asyncio.gather(*(um(n) for n in self.escolher(app, "todos", anime=obra_anime)), return_exceptions=True)
        erros = [r for r in rs if isinstance(r, BaseException)]
        if outro := next((e for e in erros if not isinstance(e, ErroIndexador)), None): raise outro
        if rs and len(erros) == len(rs): raise ErroIndexador("; ".join(map(str, erros)))
        return [{**i, "id": f"i{n}"} for n, i in enumerate(i for r in rs if isinstance(r, list) for i in r)]

    @staticmethod
    def _item(el, nome):
        at = {a.get("name", "").lower(): a.get("value") for ns in ("torznab", "newznab") for a in el.findall(f"{{{NS[ns]}}}attr")}
        enc = el.find("enclosure")
        titulo = (el.findtext("title") or "").strip()
        link = (enc.get("url") if enc is not None else None) or el.findtext("link") or at.get("magneturl")
        if not titulo or not link: return None
        num = lambda v: int(v) if v and str(v).isdigit() else None
        try: pub = parsedate_to_datetime(el.findtext("pubDate") or "")
        except (ValueError, TypeError): pub = datetime.now(timezone.utc)
        if pub.tzinfo is None: pub = pub.replace(tzinfo=timezone.utc)
        return {"titulo": titulo, "link": link, "guid": el.findtext("guid"), "indexador": nome, "el": el, "seeders": num(at.get("seeders")),
                "tamanho": num(at.get("size")) or num(el.findtext("size")) or (num(enc.get("length")) if enc is not None else 0) or 0,
                "protocolo": "usenet" if enc is not None and "nzb" in (enc.get("type") or "") else "torrent",
                "pub": pub.isoformat(), "idade_h": max(0, (datetime.now(timezone.utc) - pub).total_seconds() / 3600)}


def montar(itens):
    rss = ET.Element("rss", version="2.0")
    canal = ET.SubElement(rss, "channel")
    ET.SubElement(canal, "title").text = "Curador"
    for i in itens:
        if i.get("omitir"): continue
        i["el"].find("title").text = i["saida"]
        canal.append(i["el"])
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def aviso_manual():
    """O botão Testar do *arr é uma consulta de RSS e exige um item. Indexador só manual responde este, que não é de obra nenhuma, e segue sem ser consultado."""
    ats = "".join(f'<torznab:attr name="category" value="{c}"/>' for c in (2000, 5000, 5070))
    return (f'<rss version="2.0" xmlns:torznab="{NS["torznab"]}"><channel><title>Curador</title><item><title>Curador - este indexador so responde a busca manual</title>'
            '<guid>curador-so-manual</guid><pubDate>Thu, 01 Jan 2026 00:00:00 +0000</pubDate><size>1</size><enclosure url="http://curador.invalid/nada" length="1" type="application/x-bittorrent"/>'
            f'<torznab:attr name="seeders" value="0"/>{ats}</item></channel></rss>').encode()


def erro(codigo, texto):
    return ET.tostring(ET.Element("error", code=str(codigo), description=texto), encoding="utf-8", xml_declaration=True)
