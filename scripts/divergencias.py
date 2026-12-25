import json, sys
from collections import Counter
f = lambda c: c and f"a={c['audio_pt'][:3]} l={c['legenda_pt'][:3]} {c['resolucao']} {c['codec']} {(c['tamanho'] or 0)/1e9:.1f}G" + (f" s{c['seeders']} {c['grupo']} b{c['base']}" if "seeders" in c else "")
k = Counter()
for r in json.load(open(sys.argv[1])):
    for d in r["alvos"]:
        c = {x["titulo"]: x for x in d["candidatos"]}; k[d["fonte"]] += 1
        t = "igual" if d["ia"] == d["original"] else "só IA" if not d["original"] else "só arr" if not d["ia"] else "outra escolha"
        k[t + (" (nada)" if t == "igual" and not d["ia"] else "")] += 1
        if t == "igual": continue
        print(f"\n[{t}] {r['indexador']}{' RSS' if r['rss'] else ''} {d['alvo']} p{d['perfil']} fonte={d['fonte']} | {d['resumo'][:230]}")
        print("   atual:", f(d["atual"]), (d["atual"] or {}).get("titulo", "")[:80])
        for n, x in (("IA", d["ia"]), ("arr", d["original"])):
            if x: print(f"   {n}: {x[:125]} | {f(c[x])} | curador: {c[x]['estado']} {c[x]['motivo'][:90]} | arr: {c[x]['arr'][:60]}")
print(dict(k))
