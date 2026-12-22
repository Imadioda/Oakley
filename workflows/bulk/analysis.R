options(warn=1, stringsAsFactors=FALSE)
library(jsonlite)
d <- fromJSON("design.json")
meta <- d$samples
x <- read.delim("counts.tsv",check.names=FALSE,quote="",comment.char="",colClasses="character",na.strings=NULL)
if (!identical(names(x),c("gene_id",meta$sample_id)) || !nrow(x) ||
    anyDuplicated(x[[1]]) || any(!nzchar(x[[1]]))) stop("Identifiants ou colonnes de la matrice incompatibles")
m <- as.matrix(x[-1])
if(anyNA(m) || !all(grepl("^[0-9]+$",m))) stop("Comptages bruts entiers requis")
storage.mode(m) <- "integer"
if(anyNA(m)) stop("Dépassement de la capacité entière")
rownames(m) <- x[[1]]
dir.create("analysis")
save_table <- function(x,filename) write.table(x,file.path("analysis",filename),quote=FALSE,
                                                row.names=FALSE,sep="\t",na="NA")
libs <- colSums(m)
out <- list(genes=nrow(m), libraries=data.frame(sample=names(libs),total=unname(libs)),
            warnings=character(), contrasts=list())
if(d$mode!="counts"){
    suppressPackageStartupMessages(library(DESeq2))
    if(any(libs==0) || ncol(m)<2 || nrow(m)<2) stop("Analyse impossible : matrice vide ou trop petite")
    coldata <- data.frame(group=factor(meta$group),row.names=meta$sample_id)
    formula <- ~1
    if(d$mode=="de"){
        formula <- ~group
        if(d$batch){
            coldata$batch <- factor(meta$batch)
            formula <- ~batch+group
        }
        mm <- model.matrix(formula,coldata)
        if(qr(mm)$rank!=ncol(mm) || nrow(mm)<=ncol(mm)) stop("Modèle non estimable")
    }
    out$design <- paste(deparse(formula),collapse="")
    obj <- DESeqDataSetFromMatrix(m,coldata,formula)
    obj <- estimateSizeFactors(obj)
    norm <- counts(obj,normalized=TRUE)
    save_table(data.frame(gene_id=rownames(norm),norm,check.names=FALSE),"normalized.tsv")
    logm <- log2(norm+1)
    variance <- apply(logm,1,var)
    ids <- head(order(variance,decreasing=TRUE),500)
    ids <- ids[variance[ids]>0]
    if(length(ids)>=2){
        p <- prcomp(t(logm[ids,,drop=FALSE]),center=TRUE,scale.=FALSE)
        out$variance <- round(100*p$sdev[1:2]^2/sum(p$sdev^2),2)
        out$pca <- data.frame(sample=meta$sample_id,group=meta$group,pc1=p$x[,1],pc2=p$x[,2])
        save_table(out$pca,"pca.tsv")
        z <- t(scale(t(logm[head(ids,20),,drop=FALSE])))
        cols <- hclust(dist(t(z)))$order
        z <- z[hclust(dist(z))$order,cols,drop=FALSE]
        save_table(data.frame(gene_id=rownames(z),z,check.names=FALSE),"heatmap.tsv")
        out$heat <- list(genes=rownames(z),samples=colnames(z),z=unname(z))
    } else out$warnings <- c(out$warnings,"Variabilité insuffisante pour la PCA.")
    if(d$mode=="de"){
        fit <- DESeq(obj,quiet=TRUE)
        sets <- strsplit(readLines("sets.gmt",warn=FALSE),"\t",fixed=TRUE)
        for(i in seq_len(nrow(d$contrasts))){
            comparison <- d$contrasts[i,]
            r <- results(fit,contrast=c("group",comparison$case,comparison$control),alpha=d$alpha)
            res <- data.frame(gene_id=rownames(r),as.data.frame(r))
            res <- res[order(res$padj,res$pvalue),]
            save_table(res,paste0("DEG-",i,".tsv"))
            ok <- !is.na(res$padj)
            sig <- ok & res$padj<d$alpha
            item <- list(label=paste(comparison$case,"vs",comparison$control),tested=sum(ok),
                         up=sum(sig & res$log2FoldChange>0), down=sum(sig & res$log2FoldChange<0),
                         top=head(res[ok,c("gene_id","log2FoldChange","padj")],50))
            if(length(sets)){
                universe <- res$gene_id[ok]
                hits <- res$gene_id[sig]
                if(!length(universe)) stop("Aucun gène avec p ajustée pour l'enrichissement")
                ora <- do.call(rbind,lapply(sets,function(s){
                    members <- intersect(s[-c(1,2)],universe)
                    k <- length(intersect(hits,members))
                    data.frame(term=s[1],size=length(members),hits=k,
                      pvalue=phyper(k-1,length(members),length(universe)-length(members),
                                   length(hits),lower.tail=FALSE))
                }))
                ora <- ora[ora$size>0,,drop=FALSE]
                ora$padj <- p.adjust(ora$pvalue,method="BH")
                ora <- ora[order(ora$padj),,drop=FALSE]
                if(!nrow(ora)) out$warnings <- c(out$warnings,"Aucun identifiant en commun avec les ensembles GMT.")
                save_table(ora,paste0("enrichment-",i,".tsv"))
                item$enrichment <- head(ora,10)
            }
            out$contrasts[[i]] <- item
        }
    }
}
writeLines(capture.output(sessionInfo()),"analysis/session.txt")
write_json(out,"analysis/summary.json",auto_unbox=TRUE,na="null",digits=12)
