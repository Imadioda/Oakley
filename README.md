# Oakley

**Oakley is a local macOS desktop application for bulk RNA-seq.** Create an experiment, select your starting data and choose how far to run the analysis. Oakley validates the inputs, runs the required Nextflow workflows in the background and collects the outputs into a browsable experiment history.

V1 supports a full run from FASTQ reads to a differential expression report. You can also stop after quality control, alignment, counting or exploratory analysis. The desktop interface and generated reports are in French.

![Oakley desktop showing the latest pasilla contrast, a volcano plot and the experiment library](docs/oakley-desktop.png)

*The screenshot shows two example experiments after analysis. A fresh installation starts with an empty library.*

## Choose a starting point

| Starting data | What to provide | Available endpoints |
| --- | --- | --- |
| Raw reads | Single-end or paired-end FASTQ, sample CSV, reference FASTA, annotation and their versions | QC, alignment, counts, exploration or differential expression |
| Aligned reads | A completed Oakley alignment directory with its manifest, BAM files and accessible original inputs | Counts, exploration or differential expression |
| Raw gene counts | Integer TSV, sample CSV and a description of the counting method | Exploration or differential expression |

Use GTF for gene counting. GFF3 is supported through alignment. V1 accepts BAM files from an Oakley alignment run. Standalone BAM and CRAM imports are outside this version.

## What Oakley automates

| Stage | What runs | Main outputs |
| --- | --- | --- |
| Input checks | File and sample checks, replicate and batch checks, contrast validation | Input manifest, warnings and experimental design |
| Read quality | FastQC, optional fastp filtering, repeat FastQC on retained reads and MultiQC aggregation | Per-sample QC, optional cleaned FASTQ and a MultiQC report |
| Alignment | STAR builds a shared index and maps reads. Samtools sorts and indexes alignments and gathers metrics. | BAM, BAI and alignment statistics |
| Counting | featureCounts assigns reads or fragments to exons grouped by `gene_id`. Oakley checks and merges sample tables. | Assignment summaries and `counts.tsv` |
| Exploration | DESeq2 size-factor normalization, PCA and hierarchical clustering on transformed values | Normalized counts, PCA and heatmap |
| Differential expression | DESeq2 fits the selected design and evaluates each contrast. Optional over-representation analysis uses a supplied GMT collection. | Gene tables, log2 fold changes, adjusted p-values, volcano plots and optional enrichment tables |
| Reporting | The desktop runner assembles figures, parameters, tool versions, warnings and metrics. | Downloadable files and a self-contained HTML report |

You choose the reference, library strandedness, preprocessing options, model, contrasts and significance threshold. Oakley records these choices with each run. A completed run can still contain FastQC warnings or failures that need review.

### How execution works

```mermaid
flowchart LR
    UI["macOS app"] --> API["Local FastAPI service"]
    API <--> DB[("SQLite history")]
    API --> Worker["Background runner"]
    Worker --> NF["Nextflow DSL2"]
    NF --> Files["Local analysis files"]
    Worker --> Report["HTML report and SVG figures"]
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

The scripts prepare the Python environment, verify the pinned Nextflow download, generate the synthetic example, install MultiQC separately and set up DESeq2 and jsonlite. Keep the application in the project folder.

## Try a complete analysis

1. Open **Exemples** and choose **Simulation FASTQ**. The generated dataset contains six synthetic samples in two groups.
2. Click **Vérifier les données**. Review the sample table and the prefilled B versus A contrast, then choose **Créer l’expérience**.
3. Choose **Expression différentielle** as the final stage. Enable fastp to compare read quality before and after filtering. Keep the example's STAR overhang of 59 for its 60-base reads.
4. Click **Lancer l’analyse**. Follow the run in **Historique**. When it finishes, open **Figures**, search **Gènes** or download **Rapport HTML**.

For a second example, run the following command and reopen **Exemples**. **Matrice pasilla** starts at the count matrix from the [Bioconductor pasilla dataset](https://bioconductor.org/packages/3.22/data/experiment/html/pasilla.html). It compares treated and untreated samples with sequencing type as a batch factor. It skips read processing and alignment.

```bash
.venv/bin/python scripts/pasilla.py
```

## Scientific scope

- Differential expression requires raw, non-negative integer counts, at least two independent biological replicates per group and an estimable design. Supported formulas are `~ group` and `~ batch + group`.
- A positive log2 fold change means higher estimated expression in the case group relative to the control. The default adjusted p-value threshold is 0.05. Assess effect size and biological relevance separately.
- PCA and clustering use `log2(normalized counts + 1)`. Never supply log-transformed, TPM or rounded normalized values as raw counts.
- This local profile was tested with a small synthetic reference and public count data. Large genomes can exceed the STAR indexing budget. Remote clusters, cloud execution and multi-user hosting are outside V1.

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
