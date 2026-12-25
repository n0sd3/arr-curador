import json, os, sqlite3, threading, time

DDL = """
create table if not exists config(k text primary key, v text);
create table if not exists prefs(escopo text primary key, nome text, texto text, politica text, ts real);
create table if not exists saber(tipo text, nome text, dados text, origem text, primary key(tipo, nome));
create table if not exists licoes(id integer primary key, ts real, escopo text, texto text, origem text, ativa integer default 1);
create table if not exists decisoes(id integer primary key, ts real, app text, alvo text, nome text, origem text, modo text, fonte text, simulada integer,
  vencedor text, resumo text, dados text, grab text, assinatura text);
create index if not exists i_dec on decisoes(app, alvo, ts);
create index if not exists i_dec_ts on decisoes(ts);
create table if not exists aprovacoes(id integer primary key, ts real, app text, alvo text, nome text, titulo text, motivo text, dados text, estado text, retorno text,
  unique(app, alvo, titulo));
create table if not exists reenvios(id integer primary key, ts real, app text, alvo text, nome text, dados text, motivo text, tentativas integer default 0, proxima real, estado text, retorno text);
create table if not exists cache(k text primary key, v text, expira real);
create table if not exists chat(id integer primary key, ts real, papel text, texto text, acoes text);
create table if not exists perfis_antigos(app text, obra integer, perfil integer, primary key(app, obra));
"""


class Banco:
    def __init__(self, caminho=None):
        self.c = sqlite3.connect(caminho or os.path.join(os.environ.get("CURADOR_DADOS", "."), "curador.db"), check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.t = threading.RLock()
        self.c.execute("pragma journal_mode=wal")
        self.c.execute("pragma synchronous=normal")
        self.c.executescript(DDL)

    def x(self, sql, *a):
        with self.t:
            r = self.c.execute(sql, a)
            linhas = r.fetchall()
            self.c.commit()
            return r.lastrowid if sql.lstrip()[:6].lower() == "insert" else [dict(z) for z in linhas]

    def um(self, sql, *a): return (self.x(sql, *a) or [None])[0]

    def cfg(self, k, padrao=None):
        r = self.um("select v from config where k=?", k)
        return json.loads(r["v"]) if r else padrao

    def gravar(self, k, v): self.x("insert or replace into config values(?,?)", k, json.dumps(v))

    def lembrar(self, k):
        r = self.um("select v from cache where k=? and expira>?", k, time.time())
        return json.loads(r["v"]) if r else None

    def guardar(self, k, v, seg): self.x("insert or replace into cache values(?,?,?)", k, json.dumps(v, ensure_ascii=False), time.time() + seg)

    def faxina(self, dias=90):
        self.x("delete from cache where expira<?", time.time())
        for t in ("decisoes", "aprovacoes", "chat"): self.x(f"delete from {t} where ts<?", time.time() - dias * 86400)
        self.x("delete from reenvios where estado<>'aberto' and ts<?", time.time() - dias * 86400)
