"""Porta de entrada: senha, CSRF e cabeçalho Host forjado."""
import base64, importlib, os

from fastapi.testclient import TestClient


def cliente(tmp_path):
    (tmp_path / "c.toml").write_text('[acesso]\nsenha="senha-de-teste"\nchave_torznab="0123456789abcdef"\n')
    os.environ.update(CURADOR_CONFIG=str(tmp_path / "c.toml"), CURADOR_DADOS=str(tmp_path))
    import app.main
    return TestClient(importlib.reload(app.main).app, raise_server_exceptions=False)


def test_porta(tmp_path):
    c = cliente(tmp_path); ok = {"authorization": "Basic " + base64.b64encode(b"x:senha-de-teste").decode()}
    assert c.get("/api/estado").status_code == 401 and c.get("/api/estado", headers=ok).status_code == 200
    for h in ("x/torznab/?", "x/saude?", "x/saude#"):
        assert c.get("/api/estado", headers={"host": h}).status_code == 401, h
        assert c.post("/api/opcoes", headers={"host": h}, content="{}").status_code == 401, h
    assert c.post("/api/opcoes", headers={**ok, "content-type": "text/plain"}, content="{}").status_code == 415
    assert c.post("/api/opcoes", headers=ok, json={"prazo_s": 30}).status_code == 200
    assert "Incorrect" in c.get("/torznab/sonarr/todos/api?t=caps&apikey=errada").text


def test_indexador_so_manual_passa_no_teste_do_arr_sem_ser_consultado(tmp_path):
    c = cliente(tmp_path); import app.main as m
    from app.leitor import numeros
    async def f(*a, **k): raise AssertionError("consultou")
    m.gw.idx = {"nyaa": {"nome": "Nyaa", "url": "http://n", "so_manual": True}}; m.gw._um = f; m.arrs["sonarr"] = None
    x = c.get("/torznab/sonarr/nyaa/api?t=tvsearch&cat=5000,5070&apikey=0123456789abcdef").text
    assert x.count("<item>") == 1 and "so responde a busca manual" in x and numeros("Curador - este indexador so responde a busca manual") == (None, [], None)


def test_preferencia_de_um_filme_de_anime_herda_a_dos_animes(tmp_path):
    cliente(tmp_path); import asyncio, app.main as m
    class R:
        _mem = {}
        async def obras(self): self._mem["obras"] = (0, [{"tmdbId": 7, "title": "A", "keywords": ["anime"]}, {"tmdbId": 8, "title": "B"}])
    m.arrs["radarr"] = R()
    for e in ("tipo:anime", "tipo:filme"): m.db.x("insert into prefs values(?,?,?,'{}',0)", e, e, e)
    asyncio.run(m.carregar("obra:radarr:7"))
    assert [[r["escopo"] for r in m.acima_de(f"obra:radarr:{n}")] for n in (7, 8)] == [["tipo:anime"], ["tipo:filme"]]
