"""Cliente único para Ollama (/v1), llama-server e qualquer API compatível com OpenAI, com provedores em cascata."""
import asyncio, json, logging, re, time

import httpx

log = logging.getLogger("curador.llm")


class IAIndisponivel(Exception): pass


class LLM:
    def __init__(self, provedores, cliente=None, ao_usar=None):
        self.provs = provedores
        self.http = cliente or httpx.AsyncClient(timeout=None)
        self.vaga = asyncio.Semaphore(1)  # a GPU atende um pedido por vez; enfileirar aqui evita empilhar no servidor
        self.uso = {"chamadas": 0, "falhas": 0, "segundos": 0.0, "tokens": 0}
        self.pausa_ate, self.ultimo_erro, self.ao_usar = 0, None, ao_usar

    async def json(self, sistema, usuario, esquema, fila="fundo", max_tokens=500, prazo=40, teto=None):
        if not self.provs: raise IAIndisponivel("nenhum provedor configurado")
        if time.time() < self.pausa_ate: raise IAIndisponivel(f"em pausa após falha: {self.ultimo_erro}")
        fim, grave = time.time() + prazo, False
        try:
            async with asyncio.timeout(prazo): await self.vaga.acquire()
        except TimeoutError: raise IAIndisponivel("a fila da IA não andou a tempo") from None  # não é falha do provedor: sem disjuntor
        try:
            for n, p in enumerate(self.provs):
                cota = (fim - time.time()) / (len(self.provs) - n)  # um provedor travado não consome o tempo dos seguintes
                if teto: cota = min(cota, teto)  # simulação não segura a vaga única por minutos
                if cota < 1: break
                try:
                    async with asyncio.timeout(cota):
                        try: return await self._um(p, sistema, usuario, esquema, fila, max_tokens)
                        except (httpx.RemoteProtocolError, httpx.ReadError, httpx.HTTPStatusError) as e:
                            # com a GPU ocupada, a fila derruba o pedido (502) antes de ele chegar ao modelo: repetir uma vez resolve
                            if isinstance(e, httpx.HTTPStatusError) and e.response.status_code not in (502, 503): raise
                            await asyncio.sleep(1)
                            return await self._um(p, sistema, usuario, esquema, fila, max_tokens)
                except (httpx.HTTPError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as e:
                    grave = grave or isinstance(e, httpx.HTTPError) or isinstance(e, TimeoutError) and cota >= 15  # prazo curto estourado ou resposta malformada não provam que a IA caiu
                    self.uso["falhas"] += 1
                    self.ultimo_erro = f"{p['modelo']}: {type(e).__name__} {str(e)[:150] or f'sem resposta em {cota:.0f}s'}"
                    log.warning("provedor falhou: %s", self.ultimo_erro)
        finally: self.vaga.release()
        if grave: self.pausa_ate = time.time() + 60  # disjuntor: não repete a falha a cada release
        raise IAIndisponivel(self.ultimo_erro or "prazo esgotado")

    async def _um(self, p, sistema, usuario, esquema, fila, max_tokens):
        t0 = time.time()
        corpo = {"model": p["modelo"], "temperature": 0, "max_tokens": max_tokens,
                 "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                 "response_format": {"type": "json_schema", "json_schema": {"name": "resposta", "strict": True, "schema": esquema}}}
        if p.get("raciocinio"): corpo["reasoning_effort"] = p["raciocinio"]
        cab = dict(p.get("cabecalhos_chat" if fila == "chat" else "cabecalhos_fundo") or {})
        if p.get("chave"): cab["Authorization"] = f"Bearer {p['chave']}"
        r = await self.http.post(p["url"].rstrip("/") + "/chat/completions", json=corpo, headers=cab)
        r.raise_for_status()
        d = r.json()
        esc = d["choices"][0]
        if esc.get("finish_reason") == "length": raise ValueError("resposta cortada")
        txt = re.sub(r"<think>.*?</think>", "", esc["message"]["content"] or "", flags=re.S).strip()
        txt = re.sub(r"^```(?:json)?|```$", "", txt).strip()
        saida = json.loads(txt)
        if not isinstance(saida, dict): raise ValueError("JSON não é objeto")
        dt, tk = time.time() - t0, (d.get("usage") or {}).get("total_tokens", 0)
        self.uso["chamadas"] += 1; self.uso["segundos"] += dt; self.uso["tokens"] += tk
        self.ultimo_erro = None
        if self.ao_usar: self.ao_usar(dt, tk)
        return saida
