"""Read-only views of archived ORA and fgsea results. No model is fitted here."""
import csv
import json
import math
import re
from collections import Counter
from html import escape
from pathlib import Path
from statistics import mean, stdev
from typing import Literal

from pydantic import Field

from .models import Model


class View(Model):
    contrast: int = Field(default=1, ge=1, le=10000)
    mode: Literal["dot", "bars", "curve", "heat", "network", "map", "chord"] = "dot"
    source: Literal["ora", "gsea"] = "ora"
    limit: Literal[10, 20, 50] = 10
    threshold: float = Field(default=.05, gt=0, le=1, allow_inf_nan=False)
    min_size: int = Field(default=1, ge=1, le=10000000)
    min_nes: float = Field(default=0, ge=0, allow_inf_nan=False)
    search: str = Field(default="", max_length=200)
    term: str = Field(default="", max_length=2048)
    positive: str = Field(default="#b74452", pattern=r"^#[0-9a-fA-F]{6}$")
    negative: str = Field(default="#2855aa", pattern=r"^#[0-9a-fA-F]{6}$")
    legend: bool = True


def safe(root, name):
    path = root / name
    if path.resolve() != path or not path.is_file():
        raise ValueError(f"Fichier absent ou redirigé · {name}")
    return path


def rows(root, name):
    with safe(root, name).open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE)


def finite(v):
    if v in ("NA", "", None, "NaN"):
        return None
    n = float(v)
    return n if math.isfinite(n) else None


def read_sets(path, wanted=None):
    seen = set()
    with path.open(encoding="utf-8-sig") as src:
        for i, line in enumerate(src, 1):
            values = line.rstrip("\r\n").split("\t")
            term = values[0]
            if len(values) < 3 or not term.strip() or not any(values[2:]):
                raise ValueError(f"Collection GMT invalide à la ligne {i}.")
            if term in seen:
                raise ValueError(f"Nom de voie dupliqué dans le GMT · {term}")
            seen.add(term)
            if wanted is None or term in wanted:
                yield term, set(filter(None, values[2:]))
    if not seen:
        raise ValueError("Collection GMT vide.")


def validate_sets(path):
    for _ in read_sets(path):
        pass


def data_table(root, i, source):
    gsea = source == "gsea"
    filename = ("gsea" if gsea else "enrichment") + f"-{i}.tsv"
    result = []
    for row in rows(root, "analysis/" + filename):
        p = finite(row["padj"])
        if p is None:
            continue
        if not 0 <= p <= 1:
            raise ValueError("p ajustée hors limites.")
        entry = dict(term=row["pathway" if gsea else "term"], p=p, size=int(row["size"]))
        if gsea:
            score = finite(row["NES"])
            if score is None:
                continue
            entry.update(score=score, es=finite(row["ES"]), uncertain=row.get("log2err") == "NA",
                         leading=row.get("leadingEdge", "").split(","))
        else:
            entry.update(hits=int(row["hits"]))
            if not 0 <= entry["hits"] <= entry["size"]:
                raise ValueError("Effectifs de la voie incohérents.")
        result.append(entry)
    return sorted(result, key=lambda x: x["p"])


def gene_data(root, i, symbols):
    # Mirror analysis.R, including the version suffix fallback and exclusion of
    # every occurrence of ambiguous symbols, before filtering missing statistics.
    annotations = {}
    if symbols and (root/"annotation.tsv").exists():
        annotations = {r["gene_id"]: r["symbol"] for r in rows(root, "annotation.tsv")}
    genes = []
    for row in rows(root, f"analysis/DEG-{i}.tsv"):
        gene = row["gene_id"]
        symbol = annotations.get(gene, annotations.get(re.sub(r"\.\d+$", "", gene), row.get("symbol")))
        key = symbol if symbols and symbol else gene
        genes.append(dict(id=gene, key=key, fc=finite(row["log2FoldChange"]), p=finite(row["padj"]),
                          stat=finite(row.get("stat"))))
    counts = Counter(g["key"] for g in genes)
    return {g["key"]: g for g in genes if counts[g["key"]] == 1}


def running_score(ranked, members):
    """Weighted walk for display only. NES and adjusted p always come from fgsea."""
    hits = [i for i, g in enumerate(ranked) if g["key"] in members]
    weight = sum(abs(ranked[i]["stat"]) for i in hits)
    if not hits or not weight or len(hits) == len(ranked):
        raise ValueError("Classement insuffisant pour tracer cette courbe.")
    trace = [(0, 0.)]
    previous, score = 0, 0.
    misses = len(ranked) - len(hits)
    for i in hits:
        score -= (i - previous) / misses
        trace.append((i, score))
        score += abs(ranked[i]["stat"]) / weight
        trace.append((i+1, score))
        previous = i+1
    trace.append((len(ranked), 0.))
    return trace, hits


def label(text, length=48):
    return text if len(text) <= length else text[:length-1].rstrip() + "…"


def txt(x, y, text, size=13, anchor="start", color="#25334b", weight=400):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(text))}</text>')


def line(x, y, u, v, color="#dce4ec", width=1):
    return f'<path d="M{x:.2f} {y:.2f}L{u:.2f} {v:.2f}" stroke="{color}" stroke-width="{width:.2f}" fill="none"/>'


def group(term, title, content):
    return f'<g data-term="{escape(term, quote=True)}"><title>{escape(title)}</title>{content}</g>'


def dot(x, y, r, color):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:.2f}" fill="{color}"/>'


def shade(color, intensity):
    return "#" + "".join(f"{round(255+(int(color[n:n+2],16)-255)*min(1,intensity)):02x}" for n in (1,3,5))


def wrap(content, title, caption, height, legend=""):
    h = height + (34 if legend else 4)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{h}" viewBox="0 0 960 {h}" '
            f'font-family="Helvetica,Arial,sans-serif" role="img" aria-label="{escape(title, quote=True)}">'
            '<rect width="100%" height="100%" fill="white"/>'
            +txt(22,31,label(title,82),19,weight=700)+txt(22,54,label(caption,128),13,color="#566783")
            +content+(txt(22,height+17,legend,12,color="#506380") if legend else "")+"</svg>")


def overview(items, cfg, caption, comparison):
    bars = cfg.mode == "bars"
    body = ""
    if bars:
        span = max(.01, max(abs(t["score"]) for t in items))
        scale = lambda t: 638+203*t["score"]/span
        axis = f'← {comparison["control"]}     NES     {comparison["case"]} →'
    else:
        span = max(.1, max(-math.log10(max(t["p"], 1e-300)) for t in items))
        scale = lambda t: 436+404*(-math.log10(max(t["p"], 1e-300)))/span
        maximum = max(1, max(t["hits"] for t in items))
        axis = "−log₁₀ (p ajustée)"
    body += txt(638,81,label(axis,56),13,"middle",weight=600)
    body += txt(935,81,"NES" if bars else "Retenus",12,"end",weight=600)
    for i in range(5):
        x = 436+101*i
        v = (i-2)*span/2 if bars else i*span/4
        body += txt(x,102,f"{v:.2g}",11,"middle")
        body += line(x,110,x,110+len(items)*31,"#8493aa" if bars and i==2 else "#e4e9ef")
    for n,r in enumerate(items):
        y = 125+n*31
        x = scale(r)
        name = r["term"]
        element = f'<rect x="14" y="{y-15}" width="930" height="30" fill="transparent"/>'
        element += txt(22,y+5,label(name,52),13)
        if bars:
            val = f'{r["score"]:+.2f}'
            color = cfg.positive if r["score"] >= 0 else cfg.negative
            element += f'<rect x="{min(638,x):.2f}" y="{y-8}" width="{abs(638-x):.2f}" height="16" rx="3" fill="{color}"/>'
        else:
            val = f'{r["hits"]} / {r["size"]}'
            element += dot(x,y,max(2,11*math.sqrt(r["hits"]/maximum)),cfg.positive)
        element += txt(935,y+4,val,13,"end",weight=600)
        body += group(name, f'{name} · {val} · p ajustée {r["p"]:.3g}',element)
    legend = ("Longueur et sens des barres = score normalisé de fgsea." if bars else
              "Surface du point ∝ gènes retenus (minimum visible). Ratio = retenus / membres testés. Les deux sens sont réunis.")
    return wrap(body,"Enrichissement par rang · GSEA" if bars else "Surreprésentation · ORA",
                caption,122+len(items)*31,legend if cfg.legend else "")


def curve(term, cfg, caption, universe, members):
    ranked = sorted(universe.values(), key=lambda g: -g["stat"])
    trace, hits = running_score(ranked,members)
    # Archived rounded statistics may contain ties. Never substitute a different ES.
    peak = max(trace, key=lambda p: abs(p[1]))[1]
    if term["es"] is None or abs(peak-term["es"]) > .002:
        raise ValueError("Le profil reconstruit ne concorde pas avec le score archivé. Vérifiez le classement et les ex æquo.")
    x = lambda rank: 65+856*rank/len(ranked)
    lo = min(0,min(s for _,s in trace))
    hi = max(0,max(s for _,s in trace))
    y = lambda score: 319-210*(score-lo)/(hi-lo)
    body = ""
    for i in range(5):
        v = lo+(hi-lo)*i/4
        body += line(65,y(v),921,y(v))+txt(55,y(v)+4,f"{v:.2f}",12,"end")
        body += txt(x(i*len(ranked)/4),386,round(i*len(ranked)/4),12,"middle")
    body += line(65,y(0),921,y(0),"#7688a1",1.3)
    color = cfg.positive if term["score"]>=0 else cfg.negative
    points = " ".join(f"{x(i):.2f},{y(s):.2f}" for i,s in trace)
    body += f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.6"/>'
    for i in hits:
        body += "<g><title>"+escape(ranked[i]["key"])+"</title>"+line(x(i+1),336,x(i+1),365,color,1.3)+"</g>"
    body += txt(65,86,f'ES {term["es"]:+.3f}     NES {term["score"]:+.3f}     p ajustée {term["p"]:.3g}',14,weight=600)
    body += txt(490,411,"Rang par statistique décroissante",13,"middle")
    return wrap(body,term["term"],caption,430,"Courbe pondérée du score cumulé. Chaque trait correspond à un membre de la voie." if cfg.legend else "")


def heatmap(root, chosen, weights, cfg, caption, name, samples):
    header = [s["sample_id"] for s in samples]
    if len(header)>120:
        raise ValueError("La carte interactive accepte jusqu’à 120 échantillons.")
    values = {}
    for row in rows(root,"analysis/normalized.tsv"):
        if row["gene_id"] not in chosen:
            continue
        raw = [finite(row[s]) for s in header]
        if any(v is None or v<0 for v in raw):
            raise ValueError("Comptages normalisés manquants ou invalides.")
        logged = [math.log2(v+1) for v in raw]
        m, sd = mean(logged), stdev(logged)
        values[row["gene_id"]] = [(v-m)/sd if sd else 0 for v in logged]
    if not values:
        raise ValueError("Aucune expression normalisée pour cette voie.")
    w = 736/len(header)
    body = ""
    for i,s in enumerate(samples):
        x=197+i*w+w/2
        tag=label(s["sample_id"]+" · "+s["group"],18)
        body += f'<g transform="translate({x:.2f},172) rotate(-64)">'+txt(0,0,tag,11)+"</g>"
    for j,key in enumerate(chosen):
        if key not in values:
            raise ValueError("Échantillons ou gènes absents de la matrice normalisée.")
        y=181+23*j
        body+=txt(182,y+15,label(weights[key],20),12,"end")
        for i,z in enumerate(values[key]):
            color=shade(cfg.positive if z>0 else cfg.negative,abs(z)/2)
            title=escape(f"{weights[key]} · {header[i]} · z = {z:.2f}")
            body+=f'<rect x="{197+i*w:.2f}" y="{y}" width="{max(.5,w-1):.2f}" height="22" fill="{color}"><title>{title}</title></rect>'
    legend="log₂(DESeq2 normalisé + 1), sans ajustement. Z par gène, saturation à ±2. Ligne constante en blanc."
    return wrap(body,name,caption,190+len(chosen)*23,legend if cfg.legend else "")


def links(items, members, genes, cfg, caption):
    # Bound the labelled graph. The selected term always remains in the view.
    items=items[:10]
    shared=Counter(k for item in items for k in members[item["term"]])
    top=sorted(shared,key=lambda k:(-shared[k],-abs(genes[k]["fc"] or 0),k))[:24]
    body=""
    if cfg.mode=="network":
        height=max(368,26*len(top))
        left=[(i+.5)*height/len(items)+75 for i in range(len(items))]
        right=[(i+.5)*height/len(top)+75 for i in range(len(top))]
        for i,r in enumerate(items):
            for j,k in enumerate(top):
                if k in members[r["term"]]:
                    body+=f'<path d="M398 {left[i]} C565 {left[i]} 535 {right[j]} 708 {right[j]}" stroke="#8397b3" opacity=".48" fill="none"/>'
        for i,r in enumerate(items):
            name=r["term"]
            body+=group(name,name,txt(385,left[i]+4,label(name,48),13,"end")+dot(398,left[i],6,"#5366a3"))
        for j,k in enumerate(top):
            fc=genes[k]["fc"]
            color="#8896aa" if not fc else cfg.positive if fc>0 else cfg.negative
            body+=dot(708,right[j],5,color)+txt(721,right[j]+4,label(k,26),12)
        legend="Jusqu’à 10 voies et 24 gènes, classés par nombre de voies puis |log₂FC|. Couleur du gène = signe du log₂FC."
        return wrap(body,"Réseau gènes et fonctions",caption,87+height,legend if cfg.legend else "")
    coords=[]
    for i,r in enumerate(items):
        a=math.tau*i/len(items)-math.pi/2
        coords.append((248+175*math.cos(a),277+175*math.sin(a),a))
    edges=0
    for i,r in enumerate(items):
        a=members[r["term"]]
        for j in range(i):
            b=members[items[j]["term"]]
            overlap=len(a & b)
            if not overlap:
                continue
            edges+=1
            jaccard=overlap/len(a | b)
            x,y,_=coords[i]
            u,v,_=coords[j]
            title=escape(f'{i+1} ↔ {j+1} · {overlap} gènes communs · Jaccard {jaccard:.3g}')
            if cfg.mode=="chord":
                body+=f'<path d="M{x} {y} Q248 277 {u} {v}" stroke="#5466af" fill="none" stroke-opacity=".5" stroke-width="{1+18*jaccard}"><title>{title}</title></path>'
            else:
                body+=f'<g><title>{title}</title>'+line(x,y,u,v,"#b5c6db",1+10*jaccard)+"</g>"
    for i,r in enumerate(items):
        x,y,a=coords[i]
        name=r["term"]
        color=cfg.negative if r.get("score",0)<0 else cfg.positive
        node=dot(x,y,16,color)+txt(x,y+5,i+1,13,"middle","white",600)
        if cfg.mode=="chord":
            radius=198
            part=min(.23,math.pi*.88/len(items))
            p,q=[(248+radius*math.cos(t),277+radius*math.sin(t)) for t in (a-part,a+part)]
            node+=f'<path d="M{p[0]} {p[1]} A198 198 0 0 1 {q[0]} {q[1]}" stroke="{color}" stroke-width="8" fill="none"/>'
        node+=txt(485,108+i*36,f"{i+1:02d}",12,color=color,weight=700)+txt(515,108+i*36,label(name,54),13)
        body+=group(name,name,node)
    legend=("Épaisseur = proportion de gènes partagés (Jaccard). Un lien décrit un recouvrement, sans causalité."
            if edges else "Aucun membre commun entre ces ensembles dans les données analysées.")
    return wrap(body,"Diagramme en cordes" if cfg.mode=="chord" else "Carte des recouvrements",
                caption,495,legend if cfg.legend else "")


def render(root: Path, cfg: View):
    i=cfg.contrast
    design=json.loads(safe(root,"design.json").read_text())
    if not 1<=i<=len(design["contrasts"]):
        raise ValueError("Contraste absent de cette exécution.")
    comparison=design["contrasts"][i-1]
    source="gsea" if cfg.mode in ("curve","bars") else "ora" if cfg.mode=="dot" else cfg.source
    table=data_table(root,i,source)
    filtered = [r for r in table if r["p"] <= cfg.threshold and r["size"] >= cfg.min_size
                and (source != "gsea" or abs(r["score"]) >= cfg.min_nes)
                and cfg.search.casefold() in r["term"].casefold()]
    items=filtered[:cfg.limit]
    response=dict(total=len(table), matched=len(filtered), source=source, items=[
        {k:v for k,v in r.items() if k!="leading"} for r in items], genes=[], term="", svg="", warnings=[])
    if not items:
        return response
    item=next((x for x in items if x["term"]==cfg.term),items[0])
    name=item["term"]
    response["term"]=name
    if any(r.get("uncertain") for r in items):
        response["warnings"].append("fgsea ne fournit pas d’erreur estimée pour certains termes. Les très petites p-values peuvent être plafonnées en précision.")
    caption=(f'{comparison["case"]} vs {comparison["control"]}   ·   {source.upper()}   ·   '
             f'p ajustée ≤ {cfg.threshold:g}   ·   {len(items)} sur {len(filtered)} termes filtrés')
    if cfg.min_size > 1:
        caption += f" · taille ≥ {cfg.min_size}"
    if source == "gsea" and cfg.min_nes:
        caption += f" · |NES| ≥ {cfg.min_nes:g}"
    if cfg.mode in ("network", "map", "chord") and len(items) > 10:
        response["warnings"].append("Figure limitée à dix voies, dont celle sélectionnée.")
    svg=overview(items,cfg,caption,comparison) if cfg.mode in ("dot","bars") else ""
    response["svg"]=svg
    try:
        genes=gene_data(root,i,design.get("analysis",{}).get("symbols",False))
        key="stat" if source=="gsea" else "p"
        universe={k:v for k,v in genes.items() if v[key] is not None}
        shown=[item]+[r for r in items if r is not item]
        subset=shown[:10] if cfg.mode in ("network","map","chord") else [item]
        names={r["term"] for r in subset}
        members={term:group & universe.keys() for term,group in read_sets(safe(root,"sets.gmt"),names)}
        if any(len(members.get(r["term"],()))!=r["size"] for r in subset):
            raise ValueError("Les membres du GMT archivé ne concordent pas avec les effectifs du tableau.")
        keys=members[name]
        leading=set(item.get("leading",[]))
        selected=sorted((universe[k] for k in keys),
                        key=lambda r:(r["key"] not in leading,-abs(r["stat"] or 0),r["id"]))
        response["genes"]=[dict(g,leading=g["key"] in leading) for g in selected]
        if cfg.mode=="curve":
            svg=curve(item,cfg,caption,universe,keys)
        elif cfg.mode=="heat":
            chosen={g["id"]:g["key"] for g in selected[:cfg.limit]}
            svg=heatmap(root,list(chosen),chosen,cfg,caption,name,design["samples"])
        elif cfg.mode in ("network","map","chord"):
            svg=links(subset,members,genes,cfg,caption)
        response["svg"]=svg
    except (OSError,ValueError,KeyError) as exc:
        response["warnings"].append("Détail indisponible · "+str(exc))
    return response
