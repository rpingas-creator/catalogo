#!/usr/bin/env python3
"""Liga os packshots da THClothes (fonte/thc_packshots.json) às cores dos artigos em dados.json.gz."""
import gzip, json, os, re, unicodedata, difflib

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)

def sa(s):
    s = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)

# vistas no fim do nome do ficheiro -> prioridade (menor é melhor)
VISTAS = {"f": 0, "front": 0, "p": 1, "fc": 2, "": 3, "front 2": 4, "l": 5, "side 2": 6, "c": 7, "back 2": 8, "back2": 8, "detail": 9, "size": 9}

PT_EN = {
    "alperce": "apricot", "amarelo": "yellow", "amarelo digital": "digital yellow", "amarelo fluo": "yellow fluo",
    "amarelo pastel": "pastel yellow", "antracite matizado": "anthracite melange", "aqua": "aqua", "areia": "sand",
    "azul atol": "atoll blue", "azul candy": "candy blue", "azul ciano": "cyan blue", "azul claro": "light blue",
    "azul ceu": "sky blue", "azul eclipse": "eclipse blue", "eclipse azul": "eclipse blue", "azul marinho": "navy blue",
    "azul marinho matizado": "navy blue melange", "azul pastel": "pastel blue", "azul petroleo": "petrol blue",
    "azul real": "royal blue", "bordo": "burgundy", "branco": "white", "branco matizado": "white", "castanho": "brown",
    "cherry laquer": "cherry lacquer", "cinza claro": "light grey", "cinza escuro": "dark grey", "cinza frio": "cold grey",
    "cinza matizado": "grey melange", "cinzento matizado": "grey melange", "cinza metalico": "metallic grey",
    "cinza medio": "medium grey", "cinza puro": "pure grey", "cinzento": "grey", "cinzento escuro": "dark grey",
    "cool matcha": "cool matcha", "coral fluo": "coral fluo", "creme": "creme brulee", "cristal blue": "crystal blue",
    "cru": "raw", "fushia": "fuchsia", "laranja": "orange", "laranja fluo": "orange fluo", "laranja por do sol": "sunset orange",
    "lavanda": "lavender", "limao": "lemon", "magenta": "magenta", "mentol": "mint", "mostarda": "mustard",
    "mousse": "mocha mousse", "preto": "black", "rosa candy": "candy pink", "rosa orquidea": "orchid pink",
    "rosa pastel": "pastel pink", "rosa velho": "dusty rose", "rosa viejo": "dusty rose", "roxo": "purple",
    "salmao pastel": "pastel salmon", "terracota": "terracotta", "tropa": "army", "tilia pastel": "pastel lime",
    "verde abadia": "abbey stone", "verde candy": "candy green", "verde caribe": "caribbean green",
    "verde floresta": "forest green", "verde jade": "jade green", "verde lima": "lime green", "verde maca": "apple green",
    "verde pantano": "everglade", "verde pastel": "pastel green", "verde pastos": "kelly green", "vermelho": "red",
    "vermelho matizado": "red melange", "vermelho puro": "pure red", "pesponto branco": "with white topstitching",
}
# nomes em português usados nalguns ficheiros
PT_FICH = {"azul marinho": "navy blue", "azul real": "royal blue", "branco": "white", "preto": "black",
           "vermelho": "red", "areia": "sand", "alperce": "apricot", "verde jade": "jade green"}

def norm_en(s):
    s = re.sub(r"[^a-z ]", " ", unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower())
    s = re.sub(r"\s+", " ", s).strip().replace("gey", "grey")
    return PT_FICH.get(s, s)

def pacotes(P):
    """{modelo normalizado: {cor inglês normalizada: (prioridade, caminho, rgb)}}"""
    out = {}
    for modelo, cores in P.items():
        m = {}
        for chave, (cam, rgb) in cores.items():
            partes = [p.strip() for p in chave.split("_")]
            vista = ""
            if len(partes) > 1 and partes[-1].lower() in VISTAS:
                vista = partes[-1].lower(); partes = partes[:-1]
            if len(partes) > 1 and partes[-1].lower() == modelo.lower().split()[0].lower():
                partes = partes[:-1]
            cor = " / ".join(norm_en(p) for p in partes if p)
            cor = {"verde / jade": "jade green"}.get(cor, cor)
            pr = VISTAS.get(vista, 9)
            if cor not in m or pr < m[cor][0]:
                m[cor] = (pr, cam, rgb)
        out[sa(modelo)] = m
    return out

def alvo(c):
    """Nome inglês a procurar para uma cor do catálogo (ex.: 'Azul eclipse /branco' -> 'eclipse blue / white')."""
    n = unicodedata.normalize("NFD", str(c.get("n") or "")).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"[-]", " ", n)
    partes = [re.sub(r"\s+", " ", p).strip() for p in n.split("/")]
    en = []
    for p in partes:
        p2 = re.sub(r"\s*\d+\s*$", "", re.sub(r"\s*\b1\b", "", p)).strip()
        en.append(PT_EN.get(p2, p2))
    return en

def main():
    P = json.load(open(os.path.join(AQUI, "thc_packshots.json"), encoding="utf-8"))
    PK = pacotes(P)
    caminho = os.path.join(AQUI, "dados.json.gz")
    dados = json.load(gzip.open(caminho, "rt", encoding="utf-8"))
    ok = tot = 0; falta = []
    for x in dados:
        if x.get("mar") != "THClothes":
            continue
        m = PK.get(sa(re.sub(r"^THC-", "", x["ref"]).replace("-", " ")))
        for c in x.get("cols") or []:
            if not c.get("n"):
                continue
            tot += 1
            if not m:
                falta.append((x["ref"], c["n"], "modelo não encontrado")); continue
            en = alvo(c)
            cands = []
            if len(en) == 1:
                cands = [en[0]]
            else:
                cands = [" / ".join(en), en[0] + " " + en[1]]  # "eclipse blue / white" ou "eclipse blue with white topstitching"
                if en[1] == "with white topstitching":
                    cands = [en[0] + " with white topstitching"]
            achou = next((k for k in cands if k in m), None)
            if not achou:
                g = difflib.get_close_matches(cands[0], list(m), n=1, cutoff=0.85)
                achou = g[0] if g else None
            if not achou and len(en) > 1 and en[0] in m and not any(k.startswith(en[0] + " /") for k in m):
                achou = en[0]  # só existe a cor principal
            if not achou and len(en) == 1:  # artigos de duas cores: "Preto" -> "black / grey"
                for teste in (lambda k: k.startswith(en[0] + " /"), lambda k: (" / " in k) and en[0] in k.split(" / ")):
                    g = [k for k in m if teste(k)]
                    if len(g) == 1:
                        achou = g[0]; break
            if achou:
                c["ph"] = m[achou][1]; ok += 1
            else:
                falta.append((x["ref"], c["n"], ", ".join(sorted(m))))
        # fotografia principal: a de frente da primeira cor, se o artigo só tinha a do site
        ph = [c["ph"] for c in x.get("cols") or [] if c.get("ph")]
        if ph and not x.get("gbig"):
            x["big"] = ph[0]; x["gbig"] = 1
    with gzip.open(caminho, "wt", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
    print("THClothes: %d de %d cores com fotografia" % (ok, tot))
    for r in falta:
        print("  falta:", *r)

main()
