lib <- normalizePath(".oakley/R",mustWork=FALSE)
dir.create(lib,recursive=TRUE,showWarnings=FALSE)
.libPaths(c(lib,.libPaths()))
options(repos=c(CRAN="https://cloud.r-project.org"),timeout=240)
if(!requireNamespace("BiocManager",quietly=TRUE)) install.packages("BiocManager",lib=lib)
pkgs <- c("DESeq2","jsonlite","edgeR","limma","statmod","tximport","fgsea","WGCNA")
missing <- pkgs[!vapply(pkgs,requireNamespace,logical(1),quietly=TRUE)]
if(length(missing)) BiocManager::install(missing,lib=lib,update=FALSE,ask=FALSE,type=if(Sys.info()["sysname"]=="Darwin") "binary" else "source")
for(p in pkgs) print(packageVersion(p))
