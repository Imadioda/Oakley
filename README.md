# Oakley

**Oakley is a macOS desktop app for bulk RNA-seq.** Start with raw reads, an existing Oakley alignment or a raw gene count matrix. Build a full analysis or stop at a selected stage. A local Nextflow runner executes the workflow in the background while you inspect results, review logs or prepare another experiment.

**[Oakley 5.1 local preview · pre-release checklist (French)](docs/v5.1.md)** · Check the installation in Settings, protect unsaved workflow edits, inspect backup exclusions and open a volcano plot selection in the gene table. Sort columns, filter by the recorded adjusted p-value threshold and export checked rows across pages. This build is undergoing local testing.

**[Oakley 5 preview · installation and test guide](docs/v5.md)** · Switch between English and French, follow the system appearance, run local Nextflow or Snakemake scripts and transfer your library.

**[Oakley 4.0 · local analysis guide](docs/v4.md)** · Edit sample sheets, reuse JSON workflows, explore genes and pathways, compare up to four analyses and export standalone reports.

**[Source release v4.0](https://github.com/Imadioda/Oakley/tree/v4.0)** · [Run progress](docs/usage.md#run-progress) · [Local drafts](docs/usage.md#local-drafts) · [Version history](CHANGELOG.md)

[Build and run](#build-and-run) · [Try the editor](#try-the-editor) · [Run a complete analysis](#try-a-complete-analysis) · [Limitations](#current-limitations) · [Changelog](CHANGELOG.md)

![Oakley visual editor showing a simulated factorial study with 24 samples, limma-voom settings and downstream analysis stages](docs/oakley-pipeline-v3.4.png)

*This screenshot shows the French interface. Choose English under Réglages. This example uses synthetic data. A fresh installation starts with an empty experiment library.*

## Comparing analyses in v4

Open **Atelier → Comparer les exécutions** in a completed differential analysis. Choose up to three other compatible results. Select an exclusive intersection, inspect the similarity of ranked effects and compare individual genes on the same log2 fold-change scale. Open the gene or GSEA heatmap to investigate differences across runs. The [comparison guide](docs/v4.md#compare-methods) explains how thresholds, missing values and ties affect these views.

## Version 3 history

| Version | Changes |
| --- | --- |
| [3.6](https://github.com/Imadioda/Oakley/tree/v3.6) | [Run progress](docs/usage.md#run-progress). Follow confirmed stages and sample counts, inspect host resources, and open the results or logs from in-app notifications. |
| [3.5](https://github.com/Imadioda/Oakley/tree/v3.5) | [Local drafts](docs/usage.md#local-drafts). Resume unfinished forms and pipelines, and keep library filters, gene searches and plot settings across restarts. |
| 3.4 | [Visual pipeline editor](docs/usage.md#visual-pipeline-editor). Add or remove optional stages, reorder independent analyses, check compatibility and save reusable templates. |
| 3.3 | [Experiment library](docs/usage.md#experiment-library). Group revisions, pin experiments, search previous names, filter runs and follow active jobs from the home screen. |
| 3.2 | [Desktop workspace](docs/usage.md#desktop-workspace). Navigate between data, experimental design, pipeline settings and results in four tabs. |
| 3.1 | [Versioned sample plans](docs/extended-analysis.md#versioned-sample-plans). Review sample assignments, detect changes to the metadata CSV and keep previous results attached to their original versions. |

## Try the editor

1. Open **Exemples → Plan factoriel**, select **Vérifier les données**, review the 24 synthetic samples and click **Créer l’expérience**.
2. In **Pipeline**, select **Expression différentielle**. Use the up arrow in the settings panel or drag the step onto **Exploration**. Enrichment and exon tests move with the differential expression block.
3. Select **Coexpression** and click **Retirer** to leave WGCNA out of this run. Use **Ajouter** to bring it back.
4. Choose **Vérifier le plan**. Under **Modèles**, enter a name and click **Enregistrer**. A template stores the steps and settings locally. File paths, groups, contrasts and covariates come from the destination experiment.
5. Click **Lancer l’analyse** when ready. Open **Résultats** to review the tables, figures, warnings and HTML report.

The editor controls the order of supported statistical blocks inside the R task. Nextflow resolves upstream dependencies and can run independent preparation tasks in parallel. Each job records its effective settings separately from the original experiment.

## Supported analyses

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
    API <--> DB[("SQLite history and templates")]
    API --> Worker["Background runner"]
    Worker --> NF["Nextflow DSL2"]
    Worker --> Native["Standalone Nextflow or Snakemake script"]
    NF --> Files["Local analysis files"]
    Worker --> Report["HTML, SVG and optional PDF"]
    Report --> Files
    Files --> API
```

The interface submits a job and immediately receives its ID. A separate worker runs the analysis. The local queue processes one job at a time, so you can inspect previous results while another analysis runs. Closing the window leaves a submitted job running. Reopen **Historique** to check progress, read logs or request cancellation. **Progression** distinguishes submitted work from confirmed starts and completions. CPU and memory readings cover the whole Mac.

## Build and run

For the preview installer and experimental Linux or Windows via WSL2 launchers, see the [setup guide](docs/v5.md#installation). The manual macOS procedure follows.

The tested environment is an Intel Mac running macOS Monterey 12.7.6 with 8 GiB of RAM. This is a source distribution. The build creates a locally signed `Oakley.app` that uses an external, prepared project directory.

1. Install Apple's Command Line Tools, Git, Python 3.13, Java compatible with Nextflow, and R 4.5 with `Rscript`. The tested Java version is 26.
2. Install FastQC, fastp, STAR, Samtools and featureCounts from Subread. Oakley looks in `~/miniconda3/envs/rnaseq/bin` by default. See the [installation notes](docs/usage.md#environment) for other locations and tested versions.
3. Clone the repository and run the setup scripts from its root. Initial setup requires an internet connection.

```bash
git clone --branch main https://github.com/Imadioda/Oakley.git
cd Oakley
./scripts/setup.sh
./scripts/setup_qc.sh
./scripts/setup_snakemake.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla scripts/setup_stats.R
./scripts/build_mac.sh
open Oakley.app
```

For the optional transcript quantification route, follow the [Salmon setup instructions](docs/extended-analysis.md#setup). Automatic PDF rendering uses Chrome or Chromium.

The scripts prepare the Python environment, verify the pinned Nextflow download, generate both synthetic examples, install MultiQC separately and set up the R analysis packages. Open the app once next to the prepared project before moving the launcher. Oakley remembers the engine folder on this Mac. If it is unavailable, choose your trusted prepared checkout when prompted. Hold Option at launch to select another engine. Keep the checkout and its local library in place. The preview launcher offers a separate first-run installation when no prepared engine is found.

New matrix revisions validate all rows and bind the raw TSV to the saved plan with SHA-256. To rerun an older matrix without a fingerprint, use **Créer une version**. Historical results stay readable. New automatic HTML and PDF reports omit technical file paths. Review sample IDs and free text before sharing. Keep `provenance-local.json`, older reports and the working directory private.

### Upgrading an existing checkout

Finish active jobs, close Oakley and back up `.oakley/library/` and your input files. Keep the existing project directory so that local file references remain valid. From a clean checkout, switch to the main branch and refresh the setup.

```bash
git fetch origin
git switch main
git pull --ff-only origin main
./scripts/setup.sh
./scripts/setup_qc.sh
./scripts/setup_snakemake.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla scripts/setup_stats.R
./scripts/build_mac.sh
open Oakley.app
```

Earlier experiments without a saved sample plan open as read-only archives. Use **Créer une version** to verify the current inputs before rerunning. Existing reports stay attached to their original runs.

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

## Current limitations

- **Visual editing.** The visual editor accepts Oakley plans and their generated adapters. Open independent scripts in Workflows. Only run code you trust. Required steps stay in dependency order. Drafts belong to one experiment version. Save a template to reuse settings across experiments.
- **Validation has limits.** New plans bind metadata and input bytes to checksums. Existing versions retain their original checks. Fingerprints cannot validate biological assumptions. Some issues, including model rank and resource limits, can surface during execution.
- **Review the outputs.** Inspect FastQC warnings and the MultiQC report even when a run completes. Large volcano plots may sample points outside the significance threshold. Use the numbered `analysis/DEG-*.tsv` tables for full gene lists.
- **External services.** Resource downloads, optional GitHub update checks and STRING queries require a network connection. Imported code can independently access the network. Check the organism and gene identifiers before consenting to a STRING query.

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
