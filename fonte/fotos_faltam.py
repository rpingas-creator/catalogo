#!/usr/bin/env python3
"""Fotografias que ainda faltam no catálogo.

1. Artigos da calculadora sem ficha na fonte (dados.json.gz): cria a ficha com a fotografia
   principal e as cores (com fotografia por cor) tiradas do site oficial do fornecedor.
2. Artigos com ficha mas sem fotografia grande: usa a fotografia de uma cor ou procura-a no site.
3. Cores sem fotografia da TopTex: usa a lista de fotografias da página oficial de cada artigo
   (fonte/toptex_pagina.json, recolhida no browser) para ligar cada cor à sua fotografia.
"""
import base64, collections, gzip, io, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
import urllib.request
from PIL import Image

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, AQUI)
import construir as C  # chave, nucleo, lista_calculadora

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
GF = "https://static.gorfactory.es/images/models/"


def pedir(url, metodo="GET", timeout=30):
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA, method=metodo), timeout=timeout) as r:
                if r.status == 200:
                    return r.read() if metodo == "GET" else b"1"
        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 410):
                return None
        except Exception:
            pass
    return None


def sem_ac(s):
    import unicodedata
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def pasta(m):
    return re.sub(r"[^a-z0-9]", "", str(m).lower())


def seguro(s):
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(s))


def abrir(b):
    im = Image.open(io.BytesIO(b)); im.load()
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA"); f = Image.new("RGB", im.size, (255, 255, 255)); f.paste(im, mask=im.split()[-1]); im = f
    return im.convert("RGB")


def gravar(im, destino, lado, q):
    im = im.copy(); im.thumbnail((lado, lado), Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.join(RAIZ, destino)), exist_ok=True)
    im.save(os.path.join(RAIZ, destino), "JPEG", quality=q, optimize=True, progressive=True)


def miniatura(im):
    im = im.copy(); im.thumbnail((110, 110), Image.LANCZOS)
    o = io.BytesIO(); im.save(o, "JPEG", quality=70)
    return base64.b64encode(o.getvalue()).decode()


def cor_media(im):
    """Cor dominante do artigo (ignora o fundo branco)."""
    p = [x for x in im.copy().resize((48, 48)).getdata() if min(x) < 235]
    if not p:
        return "#eeeeee"
    p.sort(key=lambda x: sum(x)); p = p[len(p) // 4: len(p) * 3 // 4] or p
    return "#%02x%02x%02x" % tuple(sum(c[i] for c in p) // len(p) for i in range(3))


PH = {}
def assin(im):
    return list(im.convert("L").resize((16, 24)).getdata())

def generica(im):
    if "tt" not in PH:
        b = pedir("https://cdn.toptex.com/packshots/PS_ZZZ999_ZZZZZ.png?w=500")
        PH["tt"] = assin(abrir(b)) if b else None
    if not PH["tt"]:
        return False
    a = assin(im)
    return sum(abs(x - y) for x, y in zip(a, PH["tt"])) / len(a) < 4


# ---------- dicionários de cores já conhecidos (código -> nome em PT, cor) ----------
def dicionarios(dados):
    d = collections.defaultdict(dict)
    for m in ("Roly", "Stamina", "TopTex", "TejoBrinde"):
        cont = collections.Counter()
        for x in dados:
            if x.get("mar") != m:
                continue
            for c in x.get("cols") or []:
                k = sem_ac(c.get("c")) if m in ("TopTex", "TejoBrinde") else str(c.get("c") or "")
                if k:
                    cont[(k, c.get("c"), c.get("n"), c.get("rgb"))] += 1
        for (k, cod, n, rgb), _ in cont.most_common():
            d[m].setdefault(k, (cod, n, rgb))
    return d


# ---------- fornecedores ----------
def gorfactory(mar, ref, codigos):
    """Procura no servidor de imagens da Gorfactory (Roly e Stamina) as cores que existem."""
    m = re.search(r"(\d+)", str(ref))
    if not m:
        return None
    for n in dict.fromkeys([m.group(1), m.group(1).lstrip("0") or "0"]):
        vistas = ["2_1", "1_1"] if mar == "Stamina" else ["1_1", "2_1"]
        achadas = []
        def tenta(c):
            for v in vistas:
                u = GF + "%s/model/large/%s_%s_%s.jpg" % (n, n, c, v)
                if pedir(u, "HEAD", 15):
                    return c, u
            if mar == "Roly":
                u = GF + "%s/views/large/p_%s_%s_1_1.jpg" % (n, n, c)
                if pedir(u, "HEAD", 15):
                    return c, u
            return None
        with ThreadPoolExecutor(24) as ex:
            for r in ex.map(tenta, codigos):
                if r:
                    achadas.append(r)
        if achadas:
            c0, u0 = achadas[0]
            hd = u0.replace("/large/", "/hd/")
            return {"big": [hd, u0], "cols": [(c, u) for c, u in achadas]}
    return None


def tejo_info(ref):
    import html as H, urllib.parse
    b = pedir("https://www.tejobrinde.pt/pt-pt/detalhe-produto/" + urllib.parse.quote(ref))
    cores = []
    if b:
        t = b.decode("utf-8", "ignore")
        i = t.find('id="color_table"')
        if i >= 0:
            t = t[i:t.find("</table>", i)]
            for tr in re.findall(r"<tr.*?</tr>", t, re.S):
                m = re.search(r"/%s_([A-Za-z0-9]+)_t\.JPG" % re.escape(ref), tr, re.I)
                if not m:
                    continue
                tds = [H.unescape(re.sub(r"<[^>]+>", " ", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
                nomes = [re.sub(r"\s+", " ", x) for x in tds if x and not re.fullmatch(r"[A-Za-z0-9]{1,4}", x.strip())]
                cores.append((nomes[0] if nomes else m.group(1), m.group(1)))
    return {"big": ["https://www.tejobrinde.pt/resources/IMAGENS_500X500/%s.JPG" % ref],
            "cols": [(n, "https://www.tejobrinde.pt/resources/Imagens_500x500/%s_%s.JPG" % (ref, k)) for n, k in cores]}


def toptex_info(ref, TT):
    t = TT.get(ref) or TT.get(ref.upper())
    if not t:
        return None
    ps, pi = (t[0] or []), (t[1] if len(t) > 1 else []) or []
    big = ["https://cdn.toptex.com/pictures/%s?w=1400" % f for f in pi] + ["https://cdn.toptex.com/packshots/%s?w=900" % f for f in ps[:1]]
    cols, vistos = [], set()
    for f in ps:
        m = re.match(r"PS_[^_]+_(.+)\.png$", f, re.I)
        if not m or m.group(1).upper() in vistos:
            continue
        vistos.add(m.group(1).upper())
        cols.append((m.group(1), "https://cdn.toptex.com/packshots/%s?w=500" % f))
    return {"big": big, "cols": cols}


def toptex_mapa(ref, TT):
    """{código sem espaços: url} de todas as fotografias por cor da página oficial."""
    t = TT.get(ref) or TT.get(ref.upper())
    out = {}
    for f in (t[0] if t else []) or []:
        m = re.match(r"PS_[^_]+_(.+)\.png$", f, re.I)
        if m:
            k = sem_ac(m.group(1))
            # preferir a vista de frente simples (sem sufixo) quando houver várias
            if k not in out or re.match(r"PS_[^-_]+_", f):
                out[k] = "https://cdn.toptex.com/packshots/%s?w=500" % f
    return out


# ---------- descarregar e montar ----------
def primeira(urls, tt=False):
    for u in urls:
        b = pedir(u)
        if not b or len(b) < 800:
            continue
        try:
            im = abrir(b)
        except Exception:
            continue
        if tt and generica(im):
            continue
        return im
    return None


def montar(mar, ref, info, dic):
    """Descarrega as fotografias e devolve (big_im, [cor dict])."""
    big = primeira(info["big"], tt=(mar == "TopTex"))
    cols = []
    for cod, url in info["cols"]:
        im = primeira([url], tt=(mar == "TopTex"))
        if mar in ("Roly", "Stamina"):
            k = str(cod)
        else:
            k = sem_ac(cod)
        base = dic.get(k)
        c = {"c": base[0] if base else (cod.replace("-", " / ").title() if mar == "TopTex" else cod),
             "n": base[1] if base else (cod.replace("-", " / ").title() if mar == "TopTex" else cod),
             "rgb": base[2] if base and base[2] else (cor_media(im) if im else "#cccccc")}
        if im:
            d = "img/cores/%s/%s__%s.jpg" % (pasta(mar), seguro(ref), seguro(sem_ac(c["c"]) or k))
            gravar(im, d, 500, 80); c["ph"] = d
            if big is None:
                big = im
        cols.append(c)
    return big, cols


def main():
    caminho = os.path.join(AQUI, "dados.json.gz")
    dados = json.load(gzip.open(caminho, "rt", encoding="utf-8"))
    tp = os.path.join(AQUI, "toptex_pagina.json")
    TT = json.load(open(tp, encoding="utf-8")) if os.path.exists(tp) else {}
    dic = dicionarios(dados)
    codigos = {m: [k for k in dic[m]] for m in ("Roly", "Stamina")}
    lista = C.lista_calculadora()
    por, nuc = {}, {}
    for x in dados:
        k = re.sub(r"\s+", "", str(x.get("mar"))).lower()
        por[C.chave(x.get("mar"), x.get("ref"))] = x
        nuc.setdefault(k + "|" + C.nucleo(x.get("mar"), x.get("ref")), x)
    mar_de = {re.sub(r"\s+", "", str(x.get("mar"))).lower(): x.get("mar") for x in dados}
    marcas = set((os.environ.get("MARCAS") or "TopTex,Roly,Stamina,TejoBrinde").split(","))
    novos, sem_big = [], []
    for p in lista:
        k = re.sub(r"\s+", "", str(p["sup"])).lower()
        mar = mar_de.get(k, p["sup"])
        if mar not in marcas:
            continue
        x = por.get(C.chave(p["sup"], p["ref"])) or nuc.get(k + "|" + C.nucleo(p["sup"], p["ref"])) or nuc.get(k + "|" + C.nucleo(p["sup"], p["ref"]).split("-")[0])
        if x is None:
            novos.append((mar, str(p["ref"]).strip(), p.get("name") or str(p["ref"])))
        elif not x.get("big") or str(x.get("big")).startswith("http") or not os.path.exists(os.path.join(RAIZ, str(x.get("big")))):
            sem_big.append(x)
    lim = int(os.environ.get("LIMITE") or 0)
    if lim:
        novos, sem_big = novos[:lim], sem_big[:lim]
    print("Sem ficha: %d · sem fotografia grande: %d · TopTex com página recolhida: %d" % (len(novos), len(sem_big), len(TT)), flush=True)
    est = collections.Counter()

    def obter(mar, ref):
        if mar in ("Roly", "Stamina"):
            return gorfactory(mar, ref, codigos[mar])
        if mar == "TejoBrinde":
            return tejo_info(ref)
        if mar == "TopTex":
            return toptex_info(ref.upper(), TT)
        return None

    # 1. fichas novas
    def novo(t):
        mar, ref, nome = t
        info = obter(mar, ref)
        if not info:
            return None
        big, cols = montar(mar, ref, info, dic[mar])
        if big is None:
            return None
        d = "img/%s/%s.jpg" % (pasta(mar), seguro(ref))
        gravar(big, d, 800, 82)
        return {"ref": ref, "nome": nome, "cat": "Sem categoria", "desc": "", "gsm": "", "comp": "", "pers": "", "sz": "",
                "cols": cols, "img": miniatura(big), "mar": mar, "big": d, "gbig": 1, "fonte": "site"}
    with ThreadPoolExecutor(6) as ex:
        for t, e in zip(novos, ex.map(novo, novos)):
            if e:
                dados.append(e); est["ficha nova " + t[0]] += 1
            else:
                est["ficha nova não encontrada " + t[0]] += 1
                print("  sem nada:", t[0], t[1], flush=True)

    # 2. artigos sem fotografia grande
    def foto(x):
        ph = [c["ph"] for c in x.get("cols") or [] if c.get("ph") and os.path.exists(os.path.join(RAIZ, c["ph"]))]
        if ph:
            return ph[0], None
        info = obter(x["mar"], str(x["ref"]))
        if not info:
            return None, None
        big, cols = montar(x["mar"], str(x["ref"]), info, dic[x["mar"]])
        if big is None:
            return None, None
        d = "img/%s/%s.jpg" % (pasta(x["mar"]), seguro(x["ref"]))
        gravar(big, d, 800, 82)
        return d, cols
    with ThreadPoolExecutor(6) as ex:
        for x, (d, cols) in zip(sem_big, ex.map(foto, sem_big)):
            if not d:
                est["sem foto grande, não encontrada " + x["mar"]] += 1; continue
            x["big"] = d; x["gbig"] = 1; est["foto grande " + x["mar"]] += 1
            if cols and not x.get("cols"):
                x["cols"] = cols
            elif cols:
                por_c = {sem_ac(c["c"]): c for c in cols if c.get("ph")}
                for c in x["cols"]:
                    if not c.get("ph") and sem_ac(c.get("c")) in por_c:
                        c["ph"] = por_c[sem_ac(c.get("c"))]["ph"]

    # 3. cores da TopTex sem fotografia
    for x in dados:
        if x.get("mar") != "TopTex" or not x.get("cols"):
            continue
        falta = [c for c in x["cols"] if not c.get("ph")]
        if not falta:
            continue
        mapa = toptex_mapa(str(x["ref"]).upper(), TT)
        if not mapa:
            continue
        for c in falta:
            alvo = [sem_ac(c.get("c")), sem_ac(c.get("n"))]
            u = next((mapa[a] for a in alvo if a in mapa), None)
            if not u:  # nomes parecidos: "Washed Black" ~ "BLACKWASHED", "Navy / White" ~ "NAVY-WHITE"
                s = alvo[0]
                cand = [k for k in mapa if s and (sorted(re.findall(r"[a-z]+", str(c.get("c")).lower())) == sorted(re.findall(r"[a-z]+", k)) or k.startswith(s) or s.startswith(k))]
                if not cand:
                    pal = set(re.findall(r"[a-z]{3,}", str(c.get("c") or "").lower()))
                    cand = [k for k in mapa if pal and all(w in k for w in pal)]
                if len(cand) == 1:
                    u = mapa[cand[0]]
                elif not cand and s:  # pequenas diferenças de escrita: "Desert sand" ~ "DESSERTSAND", "Dusky" ~ "Dusty"
                    import difflib
                    m = difflib.get_close_matches(s, list(mapa), n=2, cutoff=0.86)
                    if len(m) == 1 or (len(m) == 2 and difflib.SequenceMatcher(None, s, m[0]).ratio() - difflib.SequenceMatcher(None, s, m[1]).ratio() > 0.05):
                        u = mapa[m[0]]
            if not u:
                est["cor TopTex sem correspondência"] += 1; continue
            im = primeira([u], tt=True)
            if not im:
                est["cor TopTex sem correspondência"] += 1; continue
            d = "img/cores/toptex/%s__%s.jpg" % (seguro(x["ref"]), seguro(sem_ac(c.get("c") or c.get("n"))))
            gravar(im, d, 500, 80); c["ph"] = d; est["cor TopTex ligada"] += 1

    with gzip.open(caminho, "wt", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
    rel = ["Fotografias em falta — resultado"] + ["  %-45s %d" % (k, v) for k, v in sorted(est.items())]
    open(os.path.join(AQUI, "fotos_faltam_relatorio.txt"), "w", encoding="utf-8").write("\n".join(rel) + "\n")
    print("\n".join(rel))


if __name__ == "__main__":
    main()
