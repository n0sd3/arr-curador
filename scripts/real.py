"""Acesso SOMENTE LEITURA à produção, com gravação em dados-prod/v2 (não versionado). Qualquer coisa que não seja um GET da lista falha aqui, antes de sair."""
import hashlib, json, os, re

from app.arr import Arr

BASE = "dados-prod/v2"
LIVRES = ("series", "movie", "episode", "episodefile", "moviefile", "parse", "qualityprofile", "customformat", "queue", "history/series", "history/movie", "tag", "system/status")


class SoLeitura(Arr):
    """`gravar`: responde do disco quando já tem; senão consulta uma vez e guarda. `ao_vivo=False` nunca toca a rede."""
    def __init__(self, app, url, chave, ao_vivo=True):
        super().__init__(app, url, chave)
        self.http.timeout, self.ao_vivo, self.n = 60, ao_vivo, {"rede": 0, "disco": 0}

    async def req(self, metodo, rota, corpo=None, **p):
        if metodo != "GET" or rota not in LIVRES: raise PermissionError(f"bloqueado: {metodo} {rota}")
        arq = f"{BASE}/{self.app}/{re.sub(r'[^a-z]', '-', rota)}-{hashlib.sha1(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16]}.json"
        if os.path.exists(arq): self.n["disco"] += 1; return json.load(open(arq))
        if not self.ao_vivo: raise RuntimeError(f"sem gravação: {rota} {p}")
        self.n["rede"] += 1
        r = await super().req("GET", rota, **p)
        os.makedirs(os.path.dirname(arq), exist_ok=True); json.dump(r, open(arq, "w"), ensure_ascii=False)
        return r


def arrs(ao_vivo=True):
    return SoLeitura("sonarr", "http://127.0.0.1:8989", os.environ.get("PS", ""), ao_vivo), SoLeitura("radarr", "http://127.0.0.1:7878", os.environ.get("PR", ""), ao_vivo)
