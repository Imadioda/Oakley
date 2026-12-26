# Oakley

**Development branch · V3.2.** The [desktop workspace](docs/usage.md#desktop-workspace) brings data, experimental design, pipeline settings and results together in four tabs. See [versioned sample plans](docs/extended-analysis.md#versioned-sample-plans) for the new checks and archive behavior. The [published v2 source](https://github.com/Imadioda/Oakley/tree/v2) and its historical limitations are documented below.

**Oakley is a macOS desktop app for bulk RNA-seq.** Start with raw reads, an existing Oakley alignment or a gene count matrix. Choose a final step and Oakley runs the required Nextflow workflows locally, tracks progress and collects the results in your experiment history.

The desktop interface and generated reports are in French. This repository distributes the source code. [Build the app](#build-and-run) or [upgrade from v1](#upgrading-from-v1).

[What's new](#whats-new-in-v2) · [Example analysis](#try-a-complete-analysis) · [Known limitations](#known-limitations-in-v2) · [Changelog](CHANGELOG.md)

![Oakley desktop showing the latest pasilla contrast, a volcano plot and the experiment library](docs/oakley-desktop.png)

*The screenshot shows two example experiments after analysis. A fresh installation starts with an empty library.*

## What's new in v2

| Area | What you can do |
| --- | --- |
| Public data | Use **Ressources** to import compatible GEO count tables, fetch SRA or ENA reads through ENA and download matching Ensembl references. |
| Quantification and annotation | Choose Salmon with tximport as an alternative to STAR and featureCounts. Match gene IDs to symbols, biotypes and chromosomes when available. |
| Statistical analysis | Compare groups with DESeq2, edgeR or limma-voom. Include covariates and estimate group effects at a selected level of an interaction. |
| Biological interpretation | Explore GO, KEGG and Reactome gene sets, preranked GSEA, differential exon usage and WGCNA modules. Prepare a separate STRING query with explicit consent. |
| Results | Zoom into figures, switch palettes, open genes from a volcano plot and export an optional PDF alongside the HTML report. |

See the [extended analysis guide](docs/extended-analysis.md) for supported inputs, method combinations and output files. The [v1 source](https://github.com/Imadioda/Oakley/tree/v1) remains available.

## Choose a starting point

| Starting data | What to provide | Available endpoints |
| --- | --- | --- |
| Raw reads | Single-end or paired-end FASTQ, sample CSV, reference FASTA, annotation and their versions | QC, alignment, counts, exploration or differential expression |
| Aligned reads | A completed Oakley alignment directory with its manifest, BAM files and accessible original inputs | Counts, exploration or differential expression |
| Raw gene counts | Integer TSV, sample CSV and a description of the counting method | Exploration or differential expression |

Use GTF for gene counting. GFF3 is supported through alignment. Oakley accepts BAM files from an Oakley alignment run. Standalone BAM and CRAM imports are outside this version.

**Choosing a route.** Use STAR and featureCounts if you need genomic alignments or want to compare count-based methods. Salmon requires a transcript FASTA and matching GTF in addition to the genome FASTA requested by the form. Oakley passes its estimates and effective lengths to DESeq2 through tximport. The exported rounded estimates alone cannot reproduce that model.

## What Oakley automates

| Stage | What runs | Main outputs |
| --- | --- | --- |
| Input checks | File and sample checks, replicate and batch checks, contrast validation | Input manifest, warnings and experimental design |
| Read quality | FastQC, optional fastp filtering, repeat FastQC on retained reads and MultiQC aggregation | Per-sample QC, optional cleaned FASTQ and a MultiQC report |
| Alignment | STAR builds a shared index and maps reads. Samtools sorts and indexes alignments and gathers metrics. | BAM, BAI and alignment statistics |
| Counting | featureCounts assigns reads or fragments to exons grouped by `gene_id`. Oakley checks and merges sample tables. | Assignment summaries and `counts.tsv` |
| Alternative quantification | Salmon estimates transcript abundance from reads. tximport aggregates estimates with effective lengths for DESeq2. | `quant.sf`, gene estimates and `txi.rds` |
| Exploration | DESeq2 size-factor normalization, PCA and hierarchical clustering on transformed values | Normalized counts, PCA and heatmap |
| Differential expression | DESeq2, edgeR or limma-voom fits the selected design and evaluates each contrast. Optional over-representation analysis uses a supplied GMT collection. | Gene tables, log2 fold changes, adjusted p-values, volcano plots and optional enrichment tables |
| Optional analyses | fgsea tests ranked gene sets, limma diffSplice tests exon usage and WGCNA groups coexpressed genes. | Enrichment tables, exon statistics, module membership and network edges |
| Reporting | The desktop runner assembles figures, parameters, tool versions, warnings and metrics. | Downloadable files, self-contained HTML and optional PDF |

You choose the reference, library strandedness, preprocessing options, model, contrasts and significance threshold. Oakley records these choices with each run. A completed run can still contain FastQC warnings or failures that need review.

### How execution works

```mermaid
flowchart LR
    UI["macOS app"] --> API["Local FastAPI service"]
    API <--> DB[("SQLite history")]
    API --> Worker["Background runner"]
    Worker --> NF["Nextflow DSL2"]
    NF --> Files["Local analysis files"]
    Worker --> Report["HTML, SVG and optional PDF"]
    Report --> Files
    Files --> API
```

The interface submits a job and immediately receives its ID. A separate worker runs the analysis. The local queue processes one job at a time, so you can inspect previous results while another analysis runs. Closing the window leaves a submitted job running. Reopen **Historique** to check progress, read logs or request cancellation.

## Build and run

The tested environment is an Intel Mac running macOS Monterey 12.7.6 with 8 GiB of RAM. This is a source distribution. The build creates a locally signed `Oakley.app` that depends on the surrounding project directory.

1. Install Apple's Command Line Tools, Git, Python 3.13, Java compatible with Nextflow, and R 4.5 with `Rscript`. The tested Java version is 26.
2. Install FastQC, fastp, STAR, Samtools and featureCounts from Subread. Oakley looks in `~/miniconda3/envs/rnaseq/bin` by default. See the [installation notes](docs/usage.md#environment) for other locations and tested versions.
3. Clone the repository and run the setup scripts from its root. Initial setup requires an internet connection.

```bash
git clone https://github.com/Imadioda/Oakley.git
cd Oakley
./scripts/setup.sh
./scripts/setup_qc.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla scripts/setup_stats.R
./scripts/build_mac.sh
open Oakley.app
```

For the optional transcript quantification route, follow the [Salmon setup instructions](docs/extended-analysis.md#setup). Automatic PDF rendering uses Chrome or Chromium.

The scripts prepare the Python environment, verify the pinned Nextflow download, generate both synthetic examples, install MultiQC separately and set up the R analysis packages. Keep the application in the project folder.

### Upgrading from v1

Finish any active jobs and back up your local library before upgrading. In a clean checkout of `main`, pull the release and rerun setup to install the new R dependencies, generate the factorial example and rebuild the macOS app.

```bash
git pull --ff-only origin main
./scripts/setup.sh
./scripts/setup_qc.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla scripts/setup_stats.R
./scripts/build_mac.sh
```

## Try a complete analysis

1. Open **Exemples** and choose **Simulation FASTQ**. The generated dataset contains six synthetic samples in two groups.
2. Click **Vérifier les données**. Review the sample table and the prefilled B versus A contrast, then choose **Créer l’expérience**.
3. In **Pipeline**, choose **Expression différentielle** as the final stage. Select **Contrôle qualité** to enable fastp and compare read quality before and after filtering. In **Alignement**, keep the example's STAR overhang of 59 for its 60-base reads.
4. Click **Lancer l’analyse**. Follow the run in **Historique**. When it finishes, open **Figures**, search **Gènes** or download **Rapport HTML**.

For a factorial example with 24 synthetic samples and preconfigured analysis modules, open **Exemples → Plan factoriel**.

For a public dataset, run the following command and reopen **Exemples**. **Matrice pasilla** starts at the count matrix from the [Bioconductor pasilla dataset](https://bioconductor.org/packages/3.22/data/experiment/html/pasilla.html). It compares treated and untreated samples with sequencing type as a batch factor. It skips read processing and alignment.

```bash
.venv/bin/python scripts/pasilla.py
```

## Scientific scope

- For matrix imports, supply raw, non-negative integer counts. Differential expression requires at least two independent biological replicates per group and an estimable design. The design can include batch, categorical and numeric covariates, and one group-by-factor interaction.
- A positive log2 fold change means higher estimated expression in the case group relative to the control. The default adjusted p-value threshold is 0.05. Assess effect size and biological relevance separately.
- PCA and clustering use `log2(normalized counts + 1)`. Never supply log-transformed, TPM or rounded normalized values as raw counts.
- This local profile was tested with a small synthetic reference and public count data. Large genomes can exceed the STAR indexing budget. Remote clusters, cloud execution and multi-user hosting are outside this desktop profile.

## Known limitations in v2

- **Recheck sample assignments before launching.** Oakley rereads the sample CSV at run time. A file edited after validation can change the groups used for the analysis without a new confirmation. Keep a versioned copy of each input sheet.
- **Confirm the organism before any STRING query.** The form defaults to human (taxon `9606`), including when opened from a different species. Check the taxon and identifiers before consenting.
- **Use the full results table for gene lists.** Volcano plots display at most 5,000 points. Sampling can omit significant genes even with the significance filter enabled. Check `analysis/DEG-1.tsv` for the first contrast and the corresponding numbered table for each additional contrast.
- **Review quality warnings.** A completed job can still have FastQC alerts. Expand the warnings in **Synthèse** and review the MultiQC report. Some invalid inputs are detected only after submission.

## Data and reproducibility

Oakley keeps its database and run directories under `.oakley/library/`. Raw files stay in place. Keep them accessible for verification and reruns. Each run has its own configuration, logs and outputs. Reports and manifests can contain local paths and sample metadata. Review them before sharing.

See the [usage guide](docs/usage.md) for CSV and TSV formats, command-line workflows, output files, resource limits and tests.

```bash
.venv/bin/python -m oakley doctor
.venv/bin/python -m unittest discover -s tests -v
Oakley.app/Contents/MacOS/Oakley --smoke
```

## Source map

| Location | Role |
| --- | --- |
| [desktop](desktop/) | Swift and WebKit shell, HTML, CSS and JavaScript |
| [oakley](oakley/) | Input validation, local API, job management, workflow launchers and reports |
| [workflows](workflows/) | Nextflow DSL2 modules, featureCounts table merging and R analysis |
| [scripts](scripts/) | Environment setup, macOS build and example generation |
| [tests](tests/) | Unit tests and optional tool integration tests |
