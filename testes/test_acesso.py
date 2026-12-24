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
