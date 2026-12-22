"""Rapport HTML autonome. Les coordonnées proviennent uniquement des sorties des outils."""
import csv
import json
import math
from collections import Counter
from html import escape
from pathlib import Path


def esc(value):
    return escape(str(value))


def table(headers, rows):
    return '<table><thead><tr>'+''.join(f'<th>{esc(v)}</th>' for v in headers)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join(f'<td>{esc(v)}</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table>'


def graph(body, height=350):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="{height}" viewBox="0 0 760 {height}" '
            'style="max-width:100%;height:auto;background:white;font:12px sans-serif;fill:#253958">'
            +body+'</svg>')


def scatter(points, xlabel, ylabel):
    if not points:
        return graph('<text x="60" y="80">Aucune valeur disponible</text>')
    xs,ys=zip(*[(p[0],p[1]) for p in points])
    x0,x1=min(min(xs),0),max(max(xs),0)
    y0,y1=min(min(ys),0),max(max(ys),0)
    dx,dy=(x1-x0 or 1),(y1-y0 or 1)
    body=''
    for i in range(6):
        x,y=70+130*i,286-52*i
        body+=f'<path d="M{x} 26V286 M70 {y}H720" stroke="#e5eaef"/>'
        body+=f'<text text-anchor="middle" x="{x}" y="306">{x0+i*dx/5:.2g}</text>'
        body+=f'<text x="59" y="{y+4}" text-anchor="end">{y0+i*dy/5:.2g}</text>'
    for x,y,color,title,radius in points:
        px,py=70+650*(x-x0)/dx,286-260*(y-y0)/dy
        body+=f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{radius}" fill="{color}" opacity=".79"><title>{esc(title)}</title></circle>'
        if radius>4:
            anchor="end" if px>530 else "start"
            body+=f'<text text-anchor="{anchor}" x="{px+(-8 if px>530 else 8):.1f}" y="{py-8:.1f}">{esc(title.split(" · ")[0])}</text>'
    return graph(body+f'<text x="392" y="339" text-anchor="middle">{esc(xlabel)}</text>'
                 f'<text transform="translate(14 160) rotate(-90)" text-anchor="middle">{esc(ylabel)}</text>')


def heat(data):
    names=data["samples"]
    w=570/len(names)
    body=''
    for j,name in enumerate(names):
        body+=f'<text x="{160+(j+.5)*w}" y="22" text-anchor="middle">{esc(name[:10])}</text>'
    for i,(gene,values) in enumerate(zip(data["genes"],data["z"])):
        body+=f'<text x="145" y="{47+19*i}" text-anchor="end">{esc(gene[:20])}</text>'
        for j,value in enumerate(values):
            color="#ce5349" if value>0 else "#2855aa"
            body+=(f'<rect x="{160+j*w}" y="{33+i*19}" width="{w*.98}" height="18" '
                   f'fill="{color}" opacity="{min(abs(value)/2.5+.04,1)}"><title>'
                   f'{esc(gene)} · {esc(names[j])} · z = {value:.3g}</title></rect>')
    return graph(body,46+19*len(data["genes"]))


def generate(root):
    root=Path(root)
    out=root/"results"
    request=json.loads((root/"request.json").read_text())
    study,opts=request["study"],request["options"]
    run=json.loads((out/"run.json").read_text())
    manifest=json.loads((out/"manifest.oakley.json").read_text())
    summary=out/"analysis/summary.json"
    stats=json.loads(summary.read_text()) if summary.exists() else {}
    sections=[]
    def figure(name,title,content,caption):
        (out/(name+".svg")).write_text(content,encoding="utf-8")
        sections.append(f"<h2>{esc(title)}</h2>{content}<p>{esc(caption)}</p>")
    sections.append(table(["Clé","Échantillon","Groupe","Réplicat","Batch"],
         [[key,s["sample_id"],s["group"],s["replicate"],s.get("batch") or "—"]
          for key,s in zip(run["samples"],manifest["samples"])]))
    fields=run["metrics"]
    alignment=fields if run["workflow"]=="align" else fields.get("align",{})
    if alignment:
        sections.append("<h2>Alignement STAR</h2>"+table(["Clé","Unité","Entrées","Uniques","Multiples","Sans alignement"],
            [[k,row["unit"],row["input"],row["unique"],row["multiple"],row["unmapped"]] for k,row in alignment.items()]))
    qc=fields if run["workflow"]=="qc" else fields.get("qc",{})
    if qc:
        rows=[]
        for k,r in qc.items():
            f=r.get("fastp",{})
            flags=Counter(v for per in r["fastqc"].values() for v in per.values())
            rows.append([k,*[f.get(s,{}).get("total_reads","—") for s in ("before_filtering","after_filtering")],
                         flags["WARN"],flags["FAIL"]])
        sections.append("<h2>Contrôle qualité</h2>"+table(["Clé","Lectures avant fastp","Après fastp","WARN","FAIL"],rows)
                        +"<p>Les indicateurs FastQC incluent tous les fichiers contrôlés. Consulter MultiQC pour les détails.</p>")
    if "libraries" in stats:
        sections.append(f'<h2>{stats["genes"]} gènes dans la matrice</h2>'+table(["Échantillon","Somme des comptages"],
                         [[s["sample"],s["total"]] for s in stats["libraries"]]))
    if "pca" in stats:
        palette=["#067a74","#d45135","#6e5bb6","#2774bb","#ad8129"]
        groups=list(dict.fromkeys(r["group"] for r in stats["pca"]))
        points=[(r["pc1"],r["pc2"],palette[groups.index(r["group"])%len(palette)],r["sample"]+" · "+r["group"],6)
                for r in stats["pca"]]
        a,b=stats["variance"]
        figure("pca","Analyse en composantes principales",scatter(points,f"PC1 ({a} %)",f"PC2 ({b} %)"),
               "Log2 des comptages normalisés + 1, jusqu’à 500 gènes variables. Survoler un point pour lire son groupe.")
        figure("heatmap","Expression relative",heat(stats["heat"]),
               "Jusqu’à 20 gènes variables, centrés et réduits par ligne. Le bleu indique une valeur sous la moyenne, le rouge une valeur supérieure.")
    for i,item in enumerate(stats.get("contrasts",[]),1):
        alpha=opts["alpha"]
        with (out/"analysis"/f"DEG-{i}.tsv").open() as stream:
            data=[r for r in csv.DictReader(stream,delimiter="\t") if r["padj"]!="NA" and r["log2FoldChange"]!="NA"]
        # Représentation réduite et déterministe pour les très grandes tables.
        selected=data if len(data)<=5000 else data[:1000]+data[1000::math.ceil((len(data)-1000)/4000)]
        points=[]
        for row in reversed(selected):
            x,p=float(row["log2FoldChange"]),float(row["padj"])
            color=("#ce5349" if x>0 else "#2855aa") if p<alpha else "#a5b5c4"
            points.append((x,-math.log10(max(p,1e-300)),color,f'{row["gene_id"]} · log2FC {x:.3g} · padj {p:.3g}',2.8))
        figure(f"volcano-{i}",item["label"],scatter(points,"log2 du rapport d’expression","−log10(p ajustée)"),
               f'{item["tested"]} gènes avec p ajustée. Au seuil {alpha}, {item["up"]} hausses (rouge) et {item["down"]} baisses (bleu). {len(points)} points affichés. Un effet statistique demande une interprétation biologique.')
        sections.append(table(["Gène","log2FC","p ajustée"],[[r["gene_id"],f'{r["log2FoldChange"]:.3g}',f'{r["padj"]:.3g}'] for r in item["top"][:12]]))
        if item.get("enrichment"):
            sections.append("<h2>Surreprésentation</h2><p>"+esc(study["collection"])+" · Test hypergéométrique unilatéral, correction BH sur les ensembles représentés. Univers des gènes avec p ajustée. Les deux directions sont réunies.</p>"+table(
                ["Ensemble","Taille","Gènes retenus","p ajustée"],[[r["term"],r["size"],r["hits"],f'{r["padj"]:.3g}'] for r in item["enrichment"]]))
    warning="".join(f"<li>{esc(w)}</li>" for w in run["warnings"])
    provenance=dict(options=opts,versions=run["versions"],design=stats.get("design"),experiment=study,
                    parameters=run["parameters"],inputs=manifest.get("files",manifest.get("inputs")))
    if (out/"analysis/session.txt").exists():
        provenance["R"]=(out/"analysis/session.txt").read_text()
    doc=f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Oakley · {esc(study['name'])}</title>
<style>body{{font:15px/1.55 -apple-system,sans-serif;max-width:820px;margin:42px auto;padding:0 24px;color:#213451}}h2{{margin:36px 0 12px}}h1{{line-height:1.15}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;border-bottom:1px solid #dfe7ea;padding:7px}}th,b{{color:#007667}}p,li{{color:#536379}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}}svg,table{{break-inside:avoid}}h2{{break-after:avoid}}@media print{{body{{margin:0}}}}</style>
<b>OAKLEY &nbsp; / &nbsp; BULK RNA-SEQ</b><h1>{esc(study['name'])}</h1>
<p>{esc(study['project'])} · {esc(study['organism'])} · {esc(root.name)}</p>
<p>{esc(study.get('provenance',''))}</p>{''.join(sections)}
<h2>Avertissements et limites</h2><ul>{warning}</ul>
<p>Les versions de référence et le caractère brut des matrices importées sont déclaratifs. Examiner le plan expérimental, les biais et les tailles d’effet avant interprétation. Les simulations servent aux tests logiciels.</p>
<h2>Provenance locale</h2><p>Ce document contient des chemins et des métadonnées. Les vérifier avant tout partage.</p>
<pre>{esc(json.dumps(provenance,ensure_ascii=False,indent=2))}</pre></html>"""
    (out/"report.html").write_text(doc,encoding="utf-8")
