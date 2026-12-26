# Extended bulk RNA-seq workflows

The application runs locally. Network access is used when you request public data or submit a STRING query. New analysis settings belong to an experiment. Use **Créer une version** to revise an experiment without changing previous runs.

### Versioned sample plans

The local V3.1 development branch stores the checked sample assignments, resolved CSV path and SHA-256 digest with each new experiment revision. It also checks the alignment manifest for BAM imports. Saving a revision requires the signature returned by the input check. Launching checks the CSV again before queueing and the worker checks the parsed plan before computation. Even a formatting-only CSV change requires revalidation. Inspect the changes in **Plan expérimental** before saving.

Older experiments are read-only archives. Open an archive and choose **Créer une version** to validate the current files before a new analysis. Oakley cannot reconstruct an unsaved historical CSV. Existing jobs and original reports stay intact. For historical volcano plots, the app uses the original DEG table and threshold when available. External inputs such as FASTQ and count matrices remain on disk. The plan digest does not cover their contents.

## Setup

Follow the [build instructions](../README.md#build-and-run). For an existing installation, run the following from the repository root. The optional Salmon environment is separate from the STAR environment.

```bash
./scripts/setup.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla scripts/setup_stats.R
conda create -y -p "$PWD/.oakley/salmon" --override-channels -c conda-forge -c bioconda --strict-channel-priority salmon=1.10.3
./scripts/build_mac.sh
open Oakley.app
```

For automatic PDF rendering, install Google Chrome in Applications or provide Chromium on the runner's PATH. A failed PDF export produces a warning and retains the HTML report.

**Exemples → Plan factoriel** generates no network requests. The setup script creates a deterministic dataset with 24 synthetic samples, two groups, two tissues, a numerical covariate, 360 genes and two exon bins per gene. The prefilled plan exercises limma-voom, interaction terms, symbol matching, over-representation, GSEA, exon usage and WGCNA. Use **Simulation FASTQ** to test the Salmon route by changing **Quantification**. The transcriptional sequences and gene sets in these examples are artificial.

## Public resources

Choose **Ressources** before creating the experiment. A detached worker downloads files into the local library, serializes transfers, preserves source URLs and SHA-256 digests, and checks for a 1 GiB disk reserve. Downloads can be cancelled. Review the experimental grouping and biological replication before using imported runs.

| Tab | Accepted input | Scope |
| --- | --- | --- |
| GEO | A GSE accession and an optional exact supplementary filename | One gene-by-sample integer CSV, TSV or tab-separated TXT, optionally gzipped. The first column holds gene IDs. A second column named Length, GeneLength or Gene_Length is dropped. Verify all remaining columns represent samples. Archives and normalized series matrices require separate preparation. |
| SRA / ENA | Up to 24 SRR, ERR or DRR run accessions | Public single or paired FASTQ files mirrored by [ENA](https://ena-docs.readthedocs.io/en/latest/retrieval/file-download.html). Metadata is queried over HTTPS. Public FASTQ files use the provider's HTTP service with size and MD5 checks. A run can be a technical replicate. Combine technical replicates before inference. |
| Ensembl | Species, release, optional cDNA | Matching GTF and top-level genomic FASTA from [Ensembl](https://www.ensembl.org/info/data/ftp/index.html), or annotation alone. The catalog covers human, mouse, fly, worm and budding yeast. An assembly name that changes across releases can make a particular combination unavailable. |
| GO et voies | A versioned gene set collection | GO biological process, cellular component, molecular function, KEGG and Reactome via [Enrichr](https://maayanlab.cloud/Enrichr/). Use compatible human gene symbols or bring your own species-specific GMT. |
| STRING | 2–100 protein or gene identifiers, NCBI taxon and confidence threshold | The form suggests a taxon only for recognized scientific names in the local reference catalog. Otherwise provide the NCBI taxon manually. The [STRING API](https://string-db.org/help/api/) receives identifiers and taxon only after confirmation. The mapping and edge table are kept locally. A circular view is available for up to 40 connected nodes. Scores describe functional associations and do not establish direct binding. |

For references and gene sets, select the downloaded entry in the experiment form. For reads and matrices, use **Définir les groupes** to generate a sample CSV. Keep the downloaded files in place. The application stores paths in the experiment.

## Quantification and gene annotation

- **STAR + featureCounts** retains the original genomic alignment route. Oakley extracts symbols, biotypes and chromosomes from GTF attributes when available. Matrix imports can supply a GTF or a TSV with `gene_id`, `symbol` and optional `biotype` and `chromosome` columns. Unmatched IDs remain in the output.
- **Salmon + tximport** uses a transcript FASTA and the matching GTF. The FASTQ form still requires the genomic reference. Select counting, exploration or differential expression to use Salmon. The standalone alignment endpoint uses STAR. The current Salmon profile uses automatic library detection and a transcript-only index. It does not construct genomic decoys.
- The [tximport workflow](https://bioconductor.org/packages/release/bioc/vignettes/tximport/inst/doc/tximport.html) retains the abundance estimates and effective lengths in `txi.rds`. DESeq2 consumes that object. The exported rounded estimates alone cannot reproduce the model. The edgeR and limma-voom routes require conventional gene counts.

## Analysis decisions

1. **Design.** Group is the target of each case-versus-control contrast. Add batch, categorical factors and centered, scaled numerical columns as needed. Supported column names include `tissue`, `dose`, `duration` and `cov_*`. One group-by-factor interaction can be added. Select the level at which to estimate the group effect. This is a conditional group contrast, not a test of the interaction coefficient. Inspect `analysis/model-matrix.tsv` for the actual design. The runner rejects rank-deficient or saturated models.
2. **Statistics.** DESeq2 uses a negative-binomial model. edgeR uses expression filtering, TMM normalization and a quasi-likelihood F-test. limma-voom uses the same filtering and library normalization followed by precision weights and empirical Bayes moderation. For the latter two, the mean column is the raw mean and filtered genes are omitted from the DEG table. The DESeq2 mean uses normalized counts. Exploratory plots use DESeq2 size-factor or transcript-length normalization independently of the selected differential test.
3. **Enrichment.** A GMT activates over-representation testing. Optionally add [preranked GSEA](https://www.bioconductor.org/packages/release/bioc/manuals/fgsea/man/fgsea.pdf) using the DESeq2 Wald statistic, signed square root of the edgeR F statistic, or moderated limma t statistic. The multilevel algorithm uses a fixed seed and sets of 10–500 matched genes. When using symbols, missing symbols fall back to gene IDs and ambiguous duplicates are excluded. Results are in `enrichment-N.tsv` and `gsea-N.tsv`, including the leading edge for GSEA.
4. **Splicing.** [limma diffSplice](https://bioconductor.org/packages/release/bioc/html/limma.html) tests differential exon usage. GTF exon boundaries define non-overlapping bins within each gene. featureCounts allows a fragment to overlap multiple bins. Review overlaps between neighboring genes. For a matrix or Salmon run, provide integer counts in a TSV with `gene_id`, globally unique `exon_id`, then sample IDs in the analysis order. Inspect `splice-genes-N.tsv` and `splice-exons-N.tsv`. Changes in exon usage do not uniquely identify full transcript isoforms.
5. **Coexpression.** WGCNA requires at least 15 samples in this profile. A signed network uses up to 2,000 variable genes with a configurable power. Inspect module membership, eigengenes and `coexpression.tsv`. The edge list retains the union of each gene's five strongest within-module neighbors, excluding grey genes. The power is user-selected. Batch and other technical effects can drive coexpression.
6. **Figures and reports.** Zoom and change the palette in **Figures**. Hide points outside the selected significance threshold or click a volcano point to open its gene. Display preferences do not change statistics or the original SVG/HTML/PDF exports. Network queries are separate from a statistical run. Review local paths and metadata before sharing any report.

## Checks

```bash
.venv/bin/python -m unittest discover -s tests -p test_extensions.py -v
OAKLEY_TEST_QC=1 OAKLEY_TEST_ALIGN=1 .venv/bin/python -m unittest discover -s tests -v
Oakley.app/Contents/MacOS/Oakley --smoke
```

The offline tests cover the import contract, metadata assignments, annotation matching, bin boundaries and model restrictions. Scientific validation on an independent dataset and protocol-specific parameter review remain the researcher's responsibility.
