"""One query for paging, interactive sorting and tabular export of immutable run rows."""
import csv
import io
from itertools import chain
import math
from pathlib import Path

FIELDS = ("gene_id","symbol","biotype","baseMean","log2FoldChange","pvalue","padj")


def number(value):
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (ValueError,TypeError):
        return None


def significant(row,alpha):
    p=number(row.get("padj"))
    return p is not None and 0<=p<alpha and number(row.get("log2FoldChange")) is not None


def matching(reader,search="",alpha=None,chosen=None,exact=False):
    term=search.strip().casefold()
    # Row numbers are one-based data records, independent of filtering and sort order.
    for index,row in enumerate(reader,1):
        if chosen is not None and index not in chosen:
            continue
        if alpha is not None and not significant(row,alpha):
            continue
        if term:
            if exact:
                if row["gene_id"]!=search:
                    continue
            elif term not in row["gene_id"].casefold() and term not in (row.get("symbol") or "").casefold():
                continue
        yield index,row


def ordered(reader,search="",alpha=None,sort="",descending=False,chosen=None,exact=False):
    rows=matching(reader,search,alpha,chosen,exact)
    if not sort:
        return rows
    if sort not in FIELDS:
        raise ValueError("Colonne de tri inconnue.")
    ranked,missing=[],[]
    for item in rows:
        value=item[1].get(sort)
        key=(value.casefold() if value and value!="NA" else None) if sort in FIELDS[:3] else number(value)
        if key is None:
            missing.append(item)
        else:
            ranked.append((key,item))
    ranked.sort(key=lambda pair:pair[0],reverse=descending)
    return chain((item for _,item in ranked),missing)


def page(path,offset,**options):
    rows,indices,identifiers=[],[],{}
    matched=0
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream,delimiter="\t")
        for index,row in ordered(reader,**options):
            if offset<=matched<offset+50:
                rows.append(row)
                indices.append(index)
            if len(identifiers)<=100:
                symbol=row.get("symbol")
                identifiers[symbol if symbol and symbol!="NA" else row["gene_id"]]=None
            matched+=1
        total=reader.line_num-1
    return {"rows":rows,"indices":indices,"total":matched,"all":total,
            "identifiers":list(identifiers) if len(identifiers)<=100 else None}


def tsv(path:Path,search="",**options):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        reader=csv.DictReader(stream,delimiter="\t")
        buffer=io.StringIO()
        writer=csv.DictWriter(buffer,fieldnames=reader.fieldnames,delimiter="\t",lineterminator="\n")
        writer.writeheader()
        for _,row in ordered(reader,search,**options):
            writer.writerow(row)
            if buffer.tell()>=65536:
                yield buffer.getvalue()
                buffer.seek(0)
                buffer.truncate()
        yield buffer.getvalue()
