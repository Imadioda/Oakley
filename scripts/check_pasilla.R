# Refit the public pasilla example from the original counts and metadata.
args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args) %in% 2:3)
method <- if(length(args)==3)args[3] else "DESeq2"
stopifnot(method %in% c("DESeq2","edgeR","limma-voom"))
m <- read.delim(file.path(args[1],"pasilla_gene_counts.tsv"),row.names=1,check.names=FALSE)
meta <- read.csv(file.path(args[1],"pasilla_sample_annotation.csv"),row.names=1)
rownames(meta) <- sub("fb$","",rownames(meta))
meta <- meta[colnames(m),,drop=FALSE]
stopifnot(identical(rownames(meta),colnames(m)),ncol(m)==7)
meta$condition <- factor(meta$condition, levels=c("treated","untreated"))
meta$type <- factor(meta$type)
if(method=="DESeq2"){
    suppressPackageStartupMessages(library(DESeq2))
    fit <- DESeq(DESeqDataSetFromMatrix(as.matrix(m), meta, ~ type + condition),quiet=TRUE)
    reference <- results(fit,contrast=c("condition","treated","untreated"),alpha=.05)
} else {
    suppressPackageStartupMessages(library(edgeR))
    design <- model.matrix(~type+condition,meta)
    y <- DGEList(counts=m)
    y <- calcNormFactors(y[filterByExpr(y,design=design),,keep.lib.sizes=FALSE])
    # The untreated coefficient is the reverse of the requested comparison.
    if(method=="edgeR"){
        fit <- glmQLFit(estimateDisp(y,design),design)
        ref <- topTags(glmQLFTest(fit,coef="conditionuntreated"),n=Inf,sort.by="none")$table
        reference <- data.frame(log2FoldChange=-ref$logFC,pvalue=ref$PValue,padj=ref$FDR,row.names=rownames(ref))
    } else {
        fit <- eBayes(lmFit(voom(y,design,plot=FALSE),design))
        ref <- topTable(fit,coef="conditionuntreated",number=Inf,sort.by="none")
        reference <- data.frame(log2FoldChange=-ref$logFC,pvalue=ref$P.Value,padj=ref$adj.P.Val,row.names=rownames(ref))
    }
}
actual <- read.delim(args[2],row.names=1,check.names=FALSE)
stopifnot(setequal(rownames(actual),rownames(reference)))
for(field in c("log2FoldChange","pvalue","padj")){
 a <- actual[rownames(reference),field]
 b <- reference[[field]]
 delta <- max(abs(a-b),na.rm=TRUE)
 cat(field, "max absolute difference",delta,"\n")
 stopifnot(identical(is.na(a),is.na(b)),is.finite(delta),delta<1e-6)
}
cat("PASS",method,nrow(actual),"genes,",sum(actual$padj<.05,na.rm=TRUE),"at FDR < 0.05\n")
