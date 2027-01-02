"""Rapport HTML autonome. Les coordonnées proviennent uniquement des sorties des outils."""
import csv
import json
import math
import re
from collections import Counter
from html import escape
from pathlib import Path

from . import functional, geneview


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


def volcano_data(path, alpha):
    """Keep every significant gene, even if they alone exceed the display budget."""
    hits, background = [], []
    with path.open(encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            x, p = geneview.number(row["log2FoldChange"]), geneview.number(row["padj"])
            if x is None or p is None or not 0 <= p <= 1:
                continue
            (hits if p < alpha else background).append((row["gene_id"], x, p))
    total = len(hits) + len(background)
    budget = max(0, 5000 - len(hits))
    if not budget:
        background = []
    elif len(background) > budget:
        background = [background[i * len(background) // budget] for i in range(budget)]
    points = []
    for gene, x, p in reversed(hits + background):
        color = ("#ce5349" if x > 0 else "#2855aa") if p < alpha else "#a5b5c4"
        points.append((x, -math.log10(max(p, 1e-300)), color,
                       f"{gene} · log2FC {x:.3g} · padj {p}", 2.8))
    svg = scatter(points, "log2 du rapport d’expression", "−log10(p ajustée)")
    label = f"{len(points)} points sur {total} gènes représentables, dont {len(hits)} significatifs"
    return svg.replace("<svg ", f'<svg data-total="{total}" data-hits="{len(hits)}" aria-label="{label}" ', 1), label


def share_fields(value):
    """Keep analytical settings, omit machine paths even in keys and free text."""
    if isinstance(value, dict):
        return {key: share_fields(item) for key, item in value.items()
                if share_fields(key) == key and key not in {"path", "csv", "samples_csv", "bam_dir"}}
    if isinstance(value, list):
        return [share_fields(item) for item in value]
    if isinstance(value, str) and re.search(r"(?:^|[\s=:('\"«])(?:~?/[\w.]|[a-zA-Z]:[\\/]|\\\\)|file://", value):
        return "[chemin local masqué]"
    return value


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
    if fields.get("salmon"):
        sections.append("<h2>Salmon et tximport</h2><p>Estimations par transcrit agrégées par gène. Les longueurs effectives sont prises en compte par DESeq2. La matrice arrondie seule ne permet pas de reproduire le modèle.</p>"+table(
            ["Échantillon","Fragments","Quantifiés","Taux (%)"],[[run["samples"][k],v["num_processed"],v["num_mapped"],v["percent_mapped"]] for k,v in fields["salmon"].items()]))
    if stats.get("network"):
        result_section_title="<h2>WGCNA · principales connexions intramodulaires</h2>"
        sections.append(result_section_title+table(["Gène A","Gène B","Module","Poids"],
            [[r["geneA"],r["geneB"],r["module"],r["weight"]] for r in stats["network"][:10]]))
    if stats.get("method"):
        sections.append("<h2>Modèle</h2><p>"+esc(stats["method"])+" · "+esc(stats.get("design"))+"</p>")
    if "annotated" in stats:
        sections.append(f"<p>{stats['annotated']} gènes associés à un symbole dans la table d’annotation.</p>")
    def result_section(data,title):
        if data:
            headers=list(data[0])
            sections.append("<h2>"+esc(title)+"</h2>"+table(headers,[[r.get(k) for k in headers] for r in data]))
    result_section(stats.get("modules"),"WGCNA · modules de coexpression, gris pour les gènes non classés")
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
               "ACP et carte thermique descriptives · log₂(comptages normalisés par DESeq2 + 1), sans ajustement des covariables. ACP sur 500 gènes variables au maximum.")
        figure("heatmap","Expression relative",heat(stats["heat"]),
               "Jusqu’à 20 gènes variables, centrés et réduits par ligne. Le bleu indique une valeur sous la moyenne, le rouge une valeur supérieure.")
    for i,item in enumerate(stats.get("contrasts",[]),1):
        alpha=opts["alpha"]
        svg, label = volcano_data(out/"analysis"/f"DEG-{i}.tsv", alpha)
        figure(f"volcano-{i}", item["label"], svg,
               f'{item["tested"]} gènes avec p ajustée. Au seuil {alpha}, {item["up"]} hausses (rouge) et {item["down"]} baisses (bleu). '
               f'{label}. Seuls les points hors seuil peuvent être échantillonnés.')
        sections.append(table(["Gène","log2FC","p ajustée"],[[r["gene_id"],f'{r["log2FoldChange"]:.3g}',str(r["padj"])] for r in item["top"][:12]]))
        if item.get("enrichment"):
            sections.append("<h2>Surreprésentation</h2><p>"+esc(study["collection"])+" · Test hypergéométrique unilatéral, correction BH sur les ensembles représentés. Univers des gènes avec p ajustée. Les deux directions sont réunies.</p>"+table(
                ["Ensemble","Taille","Gènes retenus","p ajustée"],[[r["term"],r["size"],r["hits"],f'{r["padj"]:.3g}'] for r in item["enrichment"]]))
        result_section(item.get("gsea"),"GSEA · fgsea sur le classement signé")
        result_section(item.get("splicing"),"Utilisation différentielle des exons · limma diffSplice")
        if item.get("enrichment") or item.get("gsea"):
            notices = set()
            for mode in ("dot", "bars", "curve", "heat"):
                if not item.get("gsea" if mode in ("bars", "curve") else "enrichment"):
                    continue
                try:
                    view = functional.View(contrast=i, mode=mode, threshold=alpha)
                    rendered = functional.render(out.resolve(), view)
                    notices.update(rendered["warnings"])
                    if rendered["svg"]:
                        (out/f"functional-{mode}-{i}.svg").write_text(rendered["svg"],encoding="utf-8")
                        sections.append(rendered["svg"])
                except (KeyError, OSError, ValueError, IndexError) as exc:
                    notices.add(f"Figure {mode} indisponible · {exc}")
            sections.extend("<p>"+esc(n)+"</p>" for n in sorted(notices))
    provenance=dict(options=opts,versions=run["versions"],design=stats.get("design"),experiment=study,
                    parameters=run["parameters"],inputs=manifest.get("files",manifest.get("inputs")))
    if "revision" in request:
        revision = request["revision"]
        provenance["revision"] = {k:v for k,v in revision.items() if k != "plan"}
        provenance["revision"]["source"] = revision["plan"]["source"]
        if "matrix_sha256" in revision["plan"]:
            provenance["revision"]["matrix_sha256"] = revision["plan"]["matrix_sha256"]
    if (out/"design.json").exists():
        provenance["analysis"]=json.loads((out/"design.json").read_text())
    if (out/"tximport-session.txt").exists():
        provenance["tximport"]=(out/"tximport-session.txt").read_text()
    if (out/"analysis/session.txt").exists():
        provenance["R"]=(out/"analysis/session.txt").read_text()
    (out/"provenance-local.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2), encoding="utf-8")
    shared = share_fields({k:v for k,v in provenance.items() if k not in ("tximport","R","analysis")})
    for key in ("R", "tximport"):
        if key in provenance:
            # Keep the R release and package versions, never system-library paths.
            session = provenance[key].splitlines()
            shared[key] = [share_fields(line) for line in session
                           if line.startswith("R version ") or re.search(r"\b[\w.]+_\d+\.\d+", line)]
    hashes = provenance.get("analysis", {}).get("hashes", {})
    if hashes:
        shared["resource_sha256"] = {role: hashes[path] for role, path in {
            "gmt": study.get("gmt"), **{k: study.get("analysis", {}).get(k)
                                      for k in ("gene_map", "exon_table", "transcriptome")}
        }.items() if path in hashes}
    warning="".join(f"<li>{esc(share_fields(w))}</li>" for w in run["warnings"])
    study = share_fields(study)
    doc=f"""<!doctype html><html lang="fr"><meta charset="utf-8"><title>Oakley · {esc(study['name'])}</title>
<style>body{{font:15px/1.55 -apple-system,sans-serif;max-width:820px;margin:42px auto;padding:0 24px;color:#213451}}h2{{margin:36px 0 12px}}h1{{line-height:1.15}}table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;border-bottom:1px solid #dfe7ea;padding:7px}}th,b{{color:#007667}}p,li{{color:#536379}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}}svg{{max-width:100%;height:auto}}svg,table{{break-inside:avoid}}h2{{break-after:avoid}}@media print{{body{{margin:0;font-size:11px}}table{{break-inside:auto}}tr{{break-inside:avoid}}td{{overflow-wrap:anywhere}}}}</style>
<b>OAKLEY &nbsp; / &nbsp; BULK RNA-SEQ</b><h1>{esc(study['name'])}</h1>
<p>{esc(study['project'])} · {esc(study['organism'])} · {esc(root.name)}</p>
<p>{esc(study.get('provenance',''))}</p>
{'<h2>Avertissements ('+str(len(run["warnings"]))+')</h2><ul>'+warning+'</ul>' if warning else ''}
{''.join(sections)}
<h2>Limites</h2>
<p>Les versions de référence et le caractère brut des matrices importées sont déclaratifs. Examiner le plan expérimental, les biais et les tailles d’effet avant interprétation. Les simulations servent aux tests logiciels.</p>
<h2>Provenance scientifique</h2><p>Les identifiants et les métadonnées restent visibles. Vérifiez-les avant diffusion. Le journal de provenance complet est conservé localement.</p>
<pre>{esc(json.dumps(shared,ensure_ascii=False,indent=2))}</pre></html>"""
    (out/"report.html").write_text(doc,encoding="utf-8")


def print_pdf(folder):
    """Render a generated local document with an isolated Chrome profile."""
    import os
    import shutil
    import subprocess
    import tempfile
    browser=shutil.which("chromium") or shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    out=Path(folder).resolve()/"results"
    with tempfile.TemporaryDirectory(dir=out,prefix=".print-") as profile:
        pdf=Path(profile)/"report.pdf"
        args=[browser,"--headless","--disable-gpu","--disable-background-networking","--no-first-run",
              "--disable-extensions","--no-pdf-header-footer",f"--user-data-dir={profile}",
              f"--print-to-pdf={pdf}",(out/"report.html").as_uri()]
        import time
        def ready():
            if not pdf.exists() or pdf.stat().st_size<256:return False
            with pdf.open("rb") as f:
                if f.read(5)!=b"%PDF-":return False
                f.seek(-128,2)
                return f.read().rstrip().endswith(b"%%EOF")
        proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            env={k:v for k,v in os.environ.items() if k!="OAKLEY_TOKEN"})
        try:
            deadline=time.monotonic()+120
            while proc.poll() is None and time.monotonic()<deadline and not ready():
                time.sleep(.25)
            if not ready():raise ValueError("Échec du rendu PDF par Chrome.")
            pdf.replace(out/"report.pdf")
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

def private_summary(folder,language="fr"):
    """Build from numerical aggregates only. Do not redact free text with regex."""
    en=language=="en"
    data=json.loads((folder/"job.json").read_text())
    run=json.loads((folder/"results/run.json").read_text())
    title="Pseudonymised summary" if en else "Synthèse pseudonymisée"
    alpha=float(data["options"]["alpha"])
    groups={}
    def alias(value):
        return groups.setdefault(value,f"G{len(groups)+1:02}")
    samples=data["revision"]["plan"]["samples"]
    rows=[(f"S{i:04}",alias(s["group"])) for i,s in enumerate(samples,1)]
    body=table(["Sample","Group"] if en else ["Échantillon","Groupe"],rows)
    contrasts=[]
    for i,c in enumerate(data["study"]["contrasts"],1):
        path=folder/"results/analysis"/f"DEG-{i}.tsv"
        if not path.is_file():
            continue
        up=down=0
        with path.open() as stream:
            for row in csv.DictReader(stream,delimiter="\t"):
                if geneview.significant(row,alpha):
                    fc=float(row["log2FoldChange"])
                    up+=fc>0
                    down+=fc<0
        contrasts.append([alias(c["case"])+" / "+alias(c["control"]),up,down])
    if contrasts:
        body+=f"<p>FDR &lt; {alpha}</p>"+table(
            ["Contrast","Up","Down"] if en else ["Contraste","En hausse","En baisse"],contrasts)
    if run.get("warnings"):
        body+="<p>"+("Check warnings in the original report." if en else "Consultez les avertissements du rapport complet.")+"</p>"
    body+="<p>"+("Review before sharing. Small groups may be identifiable." if en else
                 "Vérifiez avant partage. Les petits groupes peuvent rester identifiables.")+"</p>"
    return f"""<!doctype html><html lang="{language}"><meta charset="utf-8"><title>{title}</title>
    <style>body{{max-width:740px;margin:6% auto;font:16px/1.6 system-ui;color:#19243e}}
    table{{border-collapse:collapse;width:100%}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #dae1ed}}</style>
    <h1>Oakley · {title}</h1>{body}</html>"""
