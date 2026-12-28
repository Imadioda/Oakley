options(warn=1, stringsAsFactors=FALSE)
# Local telemetry is optional and must never affect analysis or its random seed.
progress_file <- Sys.getenv("OAKLEY_PROGRESS")
signal_stage <- function(stage, state, index=0L) {
    if (nzchar(progress_file)) {
        tryCatch(suppressWarnings(cat(stage, state, index, as.numeric(Sys.time()), "\n",
                                      sep="\t", file=progress_file, append=TRUE)),
                 error=function(e) NULL)
    }
}
signal_stage("prepare", "start")
library(jsonlite)
d <- fromJSON("design.json")
meta <- d$samples
source("methods.R")
a <- d$analysis
method <- a$method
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
    design <- if(d$mode=="de")build_design(meta,a,d$batch) else
        list(frame=data.frame(group=factor(meta$group),row.names=meta$sample_id),formula=~1)
    out$design <- paste(deparse(design$formula),collapse="")
    out$method <- if(d$mode=="de")method else "Exploration"
    out$quantifier <- if(file.exists("txi.rds"))"Salmon + tximport" else "Comptages"
    if(d$mode=="de")save_table(data.frame(sample=meta$sample_id,design$mm,check.names=FALSE),"model-matrix.tsv")
    obj <- if(file.exists("txi.rds")){
        DESeqDataSetFromTximport(readRDS("txi.rds"),design$frame,design$formula)
    }else DESeqDataSetFromMatrix(m,design$frame,design$formula)
    obj <- estimateSizeFactors(obj)
    norm <- counts(obj,normalized=TRUE)
    save_table(data.frame(gene_id=rownames(norm),norm,check.names=FALSE),"normalized.tsv")
    logm <- log2(norm+1)
    variance <- apply(logm,1,var)
    stages <- d$steps
    if(is.null(stages)) stages <- c(if(a$wgcna)"network", "explore",
        if(d$mode=="de")c("de", if(file.size("sets.gmt")>0)"sets", if(a$splicing)"splice"))
    children <- stages[stages %in% c("sets","splice")]
    out$steps <- as.list(stages)
    signal_stage("prepare", "done")
    for(stage in stages[!stages %in% children]){
        signal_stage(stage, "start")
        message("Oakley · ",stage)
        if(stage=="network"){
            net <- network(logm,variance,a$power)
            out$modules <- net$modules
            out$network <- net$edges
        }
        if(stage=="explore"){
            ids <- head(order(variance,decreasing=TRUE),500)
            ids <- ids[variance[ids]>0]
            if(length(ids)>=2){
                p <- prcomp(t(logm[ids,,drop=FALSE]),center=TRUE,scale.=FALSE)
                out$variance <- round(100*p$sdev[1:2]^2/sum(p$sdev^2),2)
                out$pca <- data.frame(sample=meta$sample_id,group=meta$group,pc1=p$x[,1],pc2=p$x[,2])
                if(ncol(p$x)>=3 && p$sdev[3] > p$sdev[1] * 1e-10){
                    out$pca$pc3 <- p$x[,3]
                    out$variance3 <- round(100*p$sdev[3]^2/sum(p$sdev^2),2)
                }
                save_table(out$pca,"pca.tsv")
                z <- t(scale(t(logm[head(ids,20),,drop=FALSE])))
                cols <- hclust(dist(t(z)))$order
                z <- z[hclust(dist(z))$order,cols,drop=FALSE]
                save_table(data.frame(gene_id=rownames(z),z,check.names=FALSE),"heatmap.tsv")
                out$heat <- list(genes=rownames(z),samples=colnames(z),z=unname(z))
            } else out$warnings <- c(out$warnings,"Variabilité insuffisante pour la PCA.")
        }
        if(stage=="de"){
            if(method=="DESeq2"){
                fit <- DESeq(obj,quiet=TRUE)
            }else{
                test <- fit_counts(m,design$mm,method)
            }
            if(a$splicing){
                signal_stage("splice_fit", "start")
                splice <- splice_fit(design$mm,meta$sample_id)
                signal_stage("splice_fit", "done")
            }
            ann <- read.delim("annotation.tsv",colClasses="character",quote="",na.strings=NULL)
            if(nzchar(a$interaction))out$design <- paste(out$design," / ",a$interaction,"=",a$level)
            set_ids <- function(ids){
                idx <- match(ids,ann$gene_id)
                idx[is.na(idx)] <- match(sub("[.][0-9]+$","",ids[is.na(idx)]),ann$gene_id)
                key <- ann$symbol[idx]
                ifelse(is.na(key)|key=="",ids,key)
            }
            sets <- strsplit(readLines("sets.gmt",warn=FALSE),"\t",fixed=TRUE)
            for(i in seq_len(nrow(d$contrasts))){
                signal_stage("contrast", "start", i)
                comparison <- d$contrasts[i,]
                v <- design$contrast(comparison$case,comparison$control)
                if(method=="DESeq2"){
                    r <- results(fit,contrast=v,alpha=d$alpha)
                    res <- data.frame(gene_id=rownames(r),as.data.frame(r))
                }else res <- test(v)
                res <- res[order(res$padj,res$pvalue),]
                save_table(res,paste0("DEG-",i,".tsv"))
                ok <- !is.na(res$padj)
                sig <- ok & res$padj<d$alpha
                item <- list(label=paste(comparison$case,"vs",comparison$control),tested=sum(ok),
                             up=sum(sig & res$log2FoldChange>0), down=sum(sig & res$log2FoldChange<0),
                             top=head(res[ok,c("gene_id","log2FoldChange","padj")],50))
                signal_stage("contrast", "done", i)
                for(child in children){
                    signal_stage(child, "start", i)
                    message("Oakley · ",child," · ",i)
                    if(child=="sets"){
                        keys <- if(a$symbols)set_ids(res$gene_id) else res$gene_id
                        if(anyDuplicated(keys)){
                            out$warnings <- c(out$warnings,"Symboles non uniques exclus des tests d’enrichissement.")
                            keys[duplicated(keys)|duplicated(keys,fromLast=TRUE)] <- NA_character_
                        }
                        usable <- !is.na(keys)
                        universe <- keys[ok & usable]
                        hits <- keys[sig & usable]
                        if(a$gsea){
                            res$key <- keys
                            item$gsea <- withCallingHandlers(ranked(res[usable,],sets,i),
                                warning=function(w) {
                                    out$warnings <<- unique(c(out$warnings, paste("GSEA", i, conditionMessage(w))))
                                })
                        }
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
                    if(child=="splice")item$splicing <- splice(v,i)
                    signal_stage(child, "done", i)
                }
                out$contrasts[[i]] <- item
            }
        }
        signal_stage(stage, "done")
    }
} else signal_stage("prepare", "done")
writeLines(capture.output(sessionInfo()),"analysis/session.txt")
write_json(out,"analysis/summary.json",auto_unbox=TRUE,na="null",digits=12)
