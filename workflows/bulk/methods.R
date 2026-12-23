# Names are validated upstream. Build formulas from terms, never from R code.
build_design <- function(meta,a,batch) {
    frame <- data.frame(group=factor(meta$group),row.names=meta$sample_id)
    if(batch)frame$batch <- factor(meta$batch)
    for(k in a$factors) frame[[k]] <- factor(meta[[k]])
    for(k in a$numeric) frame[[k]] <- as.numeric(scale(as.numeric(meta[[k]])))
    terms <- c(setdiff(names(frame),"group"),"group")
    if(nzchar(a$interaction)){
        f <- a$interaction
        frame[[f]] <- relevel(frame[[f]],ref=a$level)
        terms <- c(terms,paste("group",f,sep=":"))
    }
    form <- reformulate(terms)
    mm <- model.matrix(form,frame)
    if(any(!is.finite(mm)) || nrow(mm)!=nrow(frame) || qr(mm)$rank!=ncol(mm) || nrow(mm)<=ncol(mm))
        stop("Plan expérimental non estimable, vérifier les facteurs et la réplication.")
    # Difference in predictions at the selected level, with other covariates held fixed.
    prediction <- function(group){
        z <- frame[1,,drop=FALSE]
        z$group <- factor(group,levels=levels(frame$group))
        if(nzchar(a$interaction)) z[[a$interaction]] <- factor(a$level,levels=levels(frame[[a$interaction]]))
        model.matrix(form,z)[1,]
    }
    list(frame=frame,formula=form,mm=mm,
         contrast=function(case,control) unname(prediction(case)-prediction(control)))
}

fit_counts <- function(m,mm,method){
    suppressPackageStartupMessages(library(edgeR))
    y <- DGEList(m)
    keep <- filterByExpr(y,design=mm)
    if(sum(keep)<2)stop("Trop peu de gènes après filtrage de l’expression.")
    y <- calcNormFactors(y[keep,,keep.lib.sizes=FALSE])
    if(method=="edgeR"){
        fit <- glmQLFit(estimateDisp(y,mm),mm)
    }else{
        fit <- lmFit(voom(y,mm,plot=FALSE),mm)
    }
    function(v){
        if(method=="edgeR"){
            r <- glmQLFTest(fit,contrast=v)$table
            stat <- sign(r$logFC)*sqrt(r$F)
        }else{
            res <- eBayes(contrasts.fit(fit,matrix(v,ncol=1)))
            r <- data.frame(logFC=res$coefficients[,1],PValue=res$p.value[,1],row.names=rownames(y))
            stat <- res$t[,1]
        }
        data.frame(gene_id=rownames(r),baseMean=rowMeans(m[rownames(r),,drop=FALSE]),
                   log2FoldChange=r$logFC,stat=stat,pvalue=r$PValue,padj=p.adjust(r$PValue,"BH"))
    }
}

splice_fit <- function(mm,ids){
    suppressPackageStartupMessages(library(edgeR))
    x <- read.delim("exons.tsv",colClasses="character",check.names=FALSE,quote="",na.strings=NULL)
    if(!identical(names(x),c("gene_id","exon_id",ids)) || anyDuplicated(x$exon_id) ||
        any(!nzchar(x$gene_id)) || any(!nzchar(x$exon_id)))stop("Identifiants ou ordre des exons incompatibles.")
    mat <- as.matrix(x[-c(1,2)])
    if(!all(grepl("^[0-9]+$",mat)))stop("Comptages par exon invalides")
    storage.mode(mat) <- "integer"
    if(anyNA(mat)||any(colSums(mat)==0))stop("Librairie exonique vide ou dépassement entier")
    rownames(mat) <- x$exon_id
    y <- DGEList(mat)
    keep <- filterByExpr(y,design=mm)
    keep <- keep & x$gene_id %in% names(which(table(x$gene_id[keep])>=2))
    if(length(unique(x$gene_id[keep]))<2)stop("Épissage non testable, trop peu de gènes multi-exons exprimés.")
    v <- voom(calcNormFactors(y[keep,,keep.lib.sizes=FALSE]),mm,plot=FALSE)
    fit <- lmFit(v,mm)
    function(contrast,i){
        ds <- diffSplice(contrasts.fit(fit,matrix(contrast,ncol=1)),geneid=x$gene_id[keep],
                         exonid=x$exon_id[keep],verbose=FALSE)
        genes <- topSplice(ds,test="simes",number=Inf)
        exons <- topSplice(ds,test="t",number=Inf)
        save_table(genes,paste0("splice-genes-",i,".tsv"))
        save_table(exons,paste0("splice-exons-",i,".tsv"))
        head(genes,10)
    }
}

network <- function(logm,variance,power){
    suppressPackageStartupMessages(library(WGCNA))
    on.exit(detach("package:WGCNA",unload=FALSE))
    if(ncol(logm)<15)stop("WGCNA requiert 15 échantillons ou plus.")
    ids <- head(which(variance>0)[order(variance[variance>0],decreasing=TRUE)],2000)
    if(length(ids)<60)stop("WGCNA requiert au moins 60 gènes variables.")
    dat <- t(logm[ids,,drop=FALSE])
    set.seed(42)
    w <- WGCNA::blockwiseModules(dat,networkType="signed",TOMType="signed",
            power=power,maxBlockSize=2000,minModuleSize=30,mergeCutHeight=0.25,
            numericLabels=FALSE,nThreads=1,verbose=0)
    save_table(data.frame(gene_id=colnames(dat),module=as.character(w$colors)),"modules.tsv")
    save_table(data.frame(sample=rownames(dat),w$MEs),"eigengenes.tsv")
    # Keep the five strongest within-module neighbours per gene (undirected union).
    edges <- list()
    for(col in setdiff(unique(w$colors),"grey")){
        sub <- dat[,w$colors==col,drop=FALSE]
        if(ncol(sub)<2)next
        adj <- WGCNA::adjacency(sub,type="signed",power=power)
        diag(adj) <- -Inf
        pairs <- do.call(rbind,lapply(seq_len(ncol(sub)),function(i){
            j <- head(order(adj[i,],decreasing=TRUE),min(5,ncol(sub)-1))
            cbind(pmin(i,j),pmax(i,j))
        }))
        pairs <- unique(pairs)
        edges[[col]] <- data.frame(geneA=colnames(sub)[pairs[,1]],geneB=colnames(sub)[pairs[,2]],
                                   module=col,weight=adj[pairs])
    }
    links <- if(length(edges))do.call(rbind,edges) else
        data.frame(geneA=character(),geneB=character(),module=character(),weight=numeric())
    links <- links[order(links$weight,decreasing=TRUE),]
    save_table(links,"coexpression.tsv")
    sizes <- table(w$colors)
    list(modules=data.frame(module=names(sizes),genes=as.integer(sizes)),edges=head(links,20))
}

ranked <- function(res,sets,i){
    scores <- setNames(res$stat,res$key)
    scores <- scores[is.finite(scores)]
    paths <- lapply(sets,function(s) unique(s[-c(1,2)]))
    names(paths) <- vapply(sets,function(x)x[1],character(1))
    if(anyDuplicated(names(paths)))stop("Noms de voies dupliqués")
    set.seed(42)
    r <- fgsea::fgseaMultilevel(paths,scores,minSize=10,maxSize=500,nproc=1)
    if(!nrow(r))stop("GSEA sans ensemble éligible (10 à 500 gènes). Vérifier les identifiants.")
    r <- as.data.frame(r[order(r$padj),])
    r$leadingEdge <- vapply(r$leadingEdge,paste,collapse=",",FUN.VALUE=character(1))
    save_table(r,paste0("gsea-",i,".tsv"))
    head(r[c("pathway","NES","padj")],10)
}
