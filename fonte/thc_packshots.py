#!/usr/bin/env python3
"""Packshots oficiais da THClothes (zip de marketing 2026): guarda a fotografia de frente de
cada modelo e cor em img/cores/thclothes/ (máx. 500 px) e escreve fonte/thc_packshots.json
{modelo: {cor (inglês): [caminho, "#rrggbb"]}} para depois ligar às cores do catálogo."""
import io, json, os, re, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
ORDEM = {"front": 0, "front 2": 1, "": 2, "side": 3, "back": 4}

def slug(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def cor_media(im):
    p = [x for x in im.copy().resize((48, 48)).getdata() if min(x) < 235]
    if not p:
        return "#eeeeee"
    p.sort(key=sum); p = p[len(p) // 4: len(p) * 3 // 4] or p
    return "#%02x%02x%02x" % tuple(sum(c[i] for c in p) // len(p) for i in range(3))

def main(pasta):
    escolha = {}
    for raiz, _, fs in os.walk(pasta):
        for f in fs:
            if not f.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            modelo = os.path.basename(raiz)
            nome = os.path.splitext(f)[0]
            if nome.lower().startswith(modelo.lower() + "_"):
                resto = nome[len(modelo) + 1:]
            else:
                resto = nome.split("_", 1)[1] if "_" in nome else nome
            partes = resto.split("_")
            vista = ""
            if len(partes) > 1 and partes[-1].strip().lower() in ORDEM:
                vista = partes[-1].strip().lower(); partes = partes[:-1]
            cor = "_".join(partes).strip()
            k = (modelo.strip(), cor)
            if k not in escolha or ORDEM[vista] < escolha[k][0]:
                escolha[k] = (ORDEM[vista], os.path.join(raiz, f))
    print("Modelos:", len({m for m, _ in escolha}), "· cores:", len(escolha), flush=True)

    def guardar(item):
        (modelo, cor), (_, f) = item
        d = "img/cores/thclothes/%s__%s.jpg" % (slug(modelo), slug(cor))
        try:
            im = Image.open(f); im.load()
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA"); b = Image.new("RGB", im.size, (255, 255, 255)); b.paste(im, mask=im.split()[-1]); im = b
            im = im.convert("RGB"); im.thumbnail((500, 500), Image.LANCZOS)
            os.makedirs(os.path.dirname(os.path.join(RAIZ, d)), exist_ok=True)
            im.save(os.path.join(RAIZ, d), "JPEG", quality=80, optimize=True, progressive=True)
            return modelo, cor, d, cor_media(im)
        except Exception as e:
            print("falhou", f, e, flush=True)
            return None
    out = {}
    with ThreadPoolExecutor(8) as ex:
        for r in ex.map(guardar, sorted(escolha.items())):
            if r:
                out.setdefault(r[0], {})[r[1]] = [r[2], r[3]]
    json.dump(out, open(os.path.join(AQUI, "thc_packshots.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
    print("Guardadas:", sum(len(v) for v in out.values()))

main(sys.argv[1])
