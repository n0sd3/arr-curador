"""Tarefas de fundo: aprender com o histórico, reputação de grupos, reenvio de grab que falhou."""
import json, logging, time
from datetime import datetime, timedelta, timezone

from . import leitor

log = logging.getLogger("curador.tarefas")


def _quando(s): return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def _limpo(t): return leitor.normal(leitor.limpar(t))


def diferenca(f, g):
    """Descreve por que alguém escolheria f em vez de g, só com fatos."""
    d = []
    idi = lambda x: "dublado PT" if x["audio_pt"] == "sim" else "legenda PT" if x["legenda_pt"] == "sim" else "PT provável" if "provavel" in (x["audio_pt"], x["legenda_pt"]) else "sem PT confirmado"
    for r, a, b in (("idioma", idi(f), idi(g)), ("resolução", f["resolucao"], g["resolucao"]), ("codec", f["codec"], g["codec"]), ("fonte", f["fonte"], g["fonte"]),
                    ("grupo", f["grupo"], g["grupo"]), ("sem censura", f["sem_censura"], g["sem_censura"]), ("HDR", f["hdr"], g["hdr"])):
        if a != b: d.append(f"{r} {a} em vez de {b}")
    if f["tamanho"] and g["tamanho"] and not .8 < f["tamanho"] / g["tamanho"] < 1.25: d.append(f"{f['tamanho'] / 1e9:.1f} GB em vez de {g['tamanho'] / 1e9:.1f} GB")
    return "; ".join(d) or "fatos equivalentes"


class Tarefas:
    def __init__(self, motor): self.m, self.db = motor, motor.db

    def escopo_obra(self, a, o): return self.m.escopos(a.app, o)[2]

    def registrar_escolha(self, dec, escolhido_ref, origem, nota=""):
        """Escolha manual -> lição. Vale para a obra e, como exemplo mais fraco, para o tipo."""
        d = json.loads(dec["dados"])
        cs = {c["ref"]: c for c in d["candidatos"]}
        esc = cs.get(escolhido_ref)
        venc = next((c for c in d["candidatos"] if c["titulo"] == dec["vencedor"]), None)
        if not esc or (venc and venc["ref"] == escolhido_ref): return None
        txt = f"Em {dec['nome']}, a pessoa escolheu {diferenca(esc['fatos'], venc['fatos'])}" if venc else \
            f"Em {dec['nome']}, a pessoa baixou um release que o motor recusou ({esc['motivo']})"
        if nota: txt += f'. Motivo dado por ela: "{nota[:200]}"'
        chave = dec["alvo"].split(":")[0]
        tipo = "tipo:filme" if dec["app"] == "radarr" else self._tipo(dec)
        for escopo in dict.fromkeys((f"obra:{dec['app']}:{chave}", tipo)):
            self.db.x("insert into licoes(ts,escopo,texto,origem) values(?,?,?,?)", time.time(), escopo, txt, origem)
        return txt

    def _tipo(self, dec):
        mem = self.m.arrs["sonarr"]._mem.get("obras")
        o = next((o for o in (mem[1] if mem else []) if str(o["tvdbId"]) == dec["alvo"].split(":")[0]), None)
        return "tipo:anime" if o and leitor.anime(o) else "tipo:serie"

    async def historico(self):
        """Lê os grabs novos do *arr: fecha a comparação com a decisão e aprende com escolhas interativas."""
        for app, a in self.m.arrs.items():
            k = f"hist_desde_{app}"
            desde = self.db.cfg(k) or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            # relê a última hora: a simulação pode terminar depois do grab que ela precisa comparar
            volta = (datetime.fromisoformat(desde.replace("Z", "+00:00")) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            try: evs = await a.get("history/since", date=volta, eventType="grabbed")
            except Exception as e: log.warning("histórico %s: %s", app, e); continue  # noqa: BLE001
            vistos = set()
            for e in sorted(evs, key=lambda e: e["date"]):
                dono = e.get("movieId") or e.get("seriesId")
                if (e.get("downloadId"), dono) in vistos: continue
                vistos.add((e.get("downloadId"), dono))
                feito = f"grab:{app}:{e.get('downloadId')}:{dono}"
                if self.db.lembrar(feito): continue
                o = await a.obra(dono)
                if not o: continue
                cid = o["tmdbId"] if a.filme else o["tvdbId"]
                t = _limpo(e["sourceTitle"])
                for dec in self.db.x("select * from decisoes where app=? and (alvo=? or alvo like ?) and grab is null and ts<? order by ts desc limit 40", app, str(cid), f"{cid}:%", _quando(e["date"]) + 5):
                    c = next((c for c in json.loads(dec["dados"])["candidatos"] if t in (_limpo(c["emitido"]), _limpo(c["titulo"]))), None)
                    if not c: continue
                    self.db.x("update decisoes set grab=? where id=?", c["titulo"], dec["id"])
                    self.db.guardar(feito, 1, 7200)
                    if (e["data"].get("releaseSource") or "") == "InteractiveSearch": self.registrar_escolha(dec, c["ref"], "escolha manual")
                    break
            self.db.gravar(k, agora)

    async def reputacao(self):
        """Mede, na biblioteca, quanto cada grupo entrega de português (mediaInfo real). Só leitura."""
        cont = {}
        for a in self.m.arrs.values():
            for o in await a.obras():
                if not ((o.get("statistics") or {}).get("episodeFileCount") or o.get("hasFile")): continue
                for f in await a.arquivos(o["id"]):
                    g, mi = f.get("releaseGroup"), f.get("mediaInfo") or {}
                    au = set((mi.get("audioLanguages") or "").lower().split("/")) - {""}
                    if not g or not au: continue
                    c = cont.setdefault(g.lower(), [g, 0, 0, 0, 0, 0])
                    c[1] += 1; c[2] += bool(au & leitor.PT); c[3] += bool(set((mi.get("subtitles") or "").lower().split("/")) & leitor.PT)
                    if len(au) > 1: c[4] += 1; c[5] += bool(au & leitor.PT)
        for g, n, ap, lp, nd, dp in cont.values():
            ant = self.db.um("select * from saber where tipo='grupo' and lower(nome)=lower(?)", g)
            if n < 4 or (ant and ant["origem"] == "manual"): continue
            novo = {"audio_pt": round(ap / n, 2), "legenda_pt": round(lp / n, 2), "n": n}
            if nd >= 3: novo["dual_pt"] = round(dp / nd, 2)
            if ant and ant["origem"] == "inicial" and all(novo.get(k, 1) >= .9 for k, v in json.loads(ant["dados"]).items() if k in ("audio_pt", "legenda_pt", "dual_pt") and v >= .9): continue  # a biblioteca confirma o que já se sabia
            if ant: novo = {**json.loads(ant["dados"]), **novo} if json.loads(ant["dados"]).get("hardsub") else novo
            self.db.x("delete from saber where tipo='grupo' and lower(nome)=lower(?)", g)
            self.db.x("insert into saber values('grupo',?,?,'biblioteca')", g, json.dumps(novo))
        self.m.esquecer_saber()
        return len(cont)

    async def _resolvido(self, a, r):
        """O alvo já foi atendido (grab novo, na fila, ou com arquivo quando a decisão não era troca)?"""
        p = r["alvo"].split(":")
        o = next((o for o in await a.obras() if str(o["tmdbId" if a.filme else "tvdbId"]) == p[0]), None)
        if not o: return True
        if a.filme:
            h = await a.get("history/movie", movieId=o["id"], eventType="grabbed"); ids, tem = None, o.get("hasFile")
            fila = [q for q in (await a.get("queue", pageSize=500))["records"] if q.get("movieId") == o["id"]]
        else:
            tmp, *eps = p[1][1:].split("E")
            alvo = [e for e in await a.get("episode", seriesId=o["id"]) if e["seasonNumber"] == int(tmp) and (not eps or e["episodeNumber"] in map(int, eps))]
            ids, tem = {e["id"] for e in alvo}, all(e["hasFile"] for e in alvo)
            h = await a.get("history/series", seriesId=o["id"], eventType="grabbed")
            fila = [q for q in (await a.get("queue", pageSize=500))["records"] if q.get("episodeId") in ids]
        novo = any(_quando(e["date"]) > r["ts"] - 5 and (ids is None or e["episodeId"] in ids) for e in h)
        return novo or bool(fila) or (tem and not json.loads(r["dados"]).get("troca"))

    async def reenviar(self):
        for r in self.db.x("select * from reenvios where estado='aberto' and proxima<?", time.time()):
            a = self.m.arrs[r["app"]]
            try:
                if await self._resolvido(a, r): self.db.x("update reenvios set estado='resolvido' where id=?", r["id"]); continue
                if r["ts"] < time.time() - 7 * 86400: self.db.x("update reenvios set estado='desistiu' where id=?", r["id"]); continue
                # reavalia com preferências, modo e arquivo de agora: a decisão guardada pode ter envelhecido
                itens = [{**i, "id": f"i{n}"} for n, i in enumerate(json.loads(r["dados"])["itens"])]
                a.esquecer()
                decs = await self.m.processar(r["app"], "reavaliacao", itens)
                venc = next((c for x in decs for c in x["candidatos"] if c["estado"] == "aceito"), None)
                if not venc:
                    fim = all(i.get("ident") for i in itens) and not any(c["estado"] == "esperando" for x in decs for c in x["candidatos"])
                    self.db.x("update reenvios set proxima=?, estado=?, retorno=? where id=?", time.time() + 600, "cancelado" if fim else "aberto", "não vale mais" if fim else "aguardando a IA", r["id"]); continue
                i = next(i for i in itens if i["titulo"] == venc["titulo"])
                rel = {"title": i["saida"], "downloadUrl": i["link"], "protocol": i.get("protocolo") or "torrent", "publishDate": i["pub"], "size": i["tamanho"], "seeders": i["seeders"], "item": i}
                ret = await self.empurrar(a, rel)
            except Exception as e: ret = f"erro: {str(e)[:200]}"  # noqa: BLE001
            if ret.startswith("adiado"):
                self.db.x("update reenvios set proxima=?, retorno=? where id=?", time.time() + self.m.opcao("vigia_s"), ret, r["id"]); continue
            n = r["tentativas"] + 1
            estado = "recusado" if ret.startswith("recusado") else "desistiu" if n >= 4 else "aberto"
            self.db.x("update reenvios set tentativas=?, proxima=?, estado=?, retorno=? where id=?", n, time.time() + 1800 * 4 ** (n - 1), estado, ret, r["id"])

    async def empurrar(self, a, rel):
        """release/push passa por todas as verificações do *arr (fila, blocklist, espaço, delay)."""
        corpo = {k: v for k, v in rel.items() if k in ("title", "downloadUrl", "protocol", "publishDate", "size", "seeders")}
        site, todas = ((rel.get("item") or {}).get("indexador") or "").lower().replace(" ", "-"), []
        for i in await a.get("indexer"):
            url = next((str(f.get("value")) for f in i["fields"] if f["name"] == "baseUrl"), "")
            if "/torznab/" in url: todas.append((i, url.rstrip("/").rsplit("/", 1)[1].split(",")))
        # com uma entrada por site, etiqueta, seed e bloqueio são os do site de onde o release veio
        idx = next((i for i, q in todas if site in q), None) or next((i for i, q in todas if "todos" in q), None)
        if idx: corpo["indexerId"] = idx["id"]
        r = (await a.push(corpo) or [{}])[0]
        if r.get("rejections") and r.get("temporarilyRejected"): return "adiado: " + "; ".join(r["rejections"])[:300]  # ex.: indexador bloqueado após 429
        if r.get("rejections"): return f"recusado pelo {a.app.capitalize()}: " + "; ".join(r["rejections"])[:300]
        return "enviado"

    async def aprovar(self, id):
        r = self.db.um("select * from aprovacoes where id=?", id)
        if not r or r["estado"] != "pendente": return None
        self.db.x("update aprovacoes set estado='aprovado', ts=? where id=?", time.time(), id)
        self.db.x("update aprovacoes set estado='substituido' where app=? and alvo=? and estado='pendente'", r["app"], r["alvo"])
        d = json.loads(r["dados"])
        try:
            a = self.m.arrs[r["app"]]; a.esquecer()
            decs = await self.m.processar(r["app"], "reavaliacao", [{**d["item"], "id": "i0"}])  # o pedido pode ter dias: confere com o arquivo e as regras de agora
            c = next((c for x in decs for c in x["candidatos"]), None)
            ret = await self.empurrar(a, d) if c and c["estado"] == "aceito" else "não enviado: " + (c["motivo"] if c else "a obra não está mais com o Curador")
        except Exception as e: ret = f"erro: {str(e)[:200]}"  # noqa: BLE001
        self.db.x("update aprovacoes set retorno=? where id=?", ret, id)
        if (ret == "enviado" or ret.startswith(("erro", "adiado"))) and not self.db.um("select 1 from reenvios where app=? and alvo=? and estado='aberto'", r["app"], r["alvo"]):
            self.db.x("insert into reenvios(ts,app,alvo,nome,dados,motivo,proxima,estado) values(?,?,?,?,?,'vigia',?,'aberto')", time.time(), r["app"], r["alvo"], r["nome"], json.dumps({"itens": [d["item"]], "troca": True}, ensure_ascii=False), time.time() + self.m.opcao("vigia_s"))
        return ret
