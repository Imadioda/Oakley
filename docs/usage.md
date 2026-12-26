# Running Oakley

Start with the [desktop build and walkthrough](../README.md#build-and-run). Run all commands from the repository root. The command-line examples below use new output paths. Choose a different path for each rerun.

## Experiment library

Open **Expériences** to see one row per experiment. The row shows the newest matching version and its own last run. Expand the version count on the right to open earlier versions. Independent experiments keep separate rows even if they have the same name.

- Pin a row with the pin on its left. Pins apply to the entire experiment, including future versions, and persist in the local library. Use the pin beside the sort menu to see pinned experiments only.
- Search by name, project, organism, input type, version or last analysis. Filtering happens before grouping, so searching for a previous name still finds the corresponding version.
- Choose recent activity, creation date or alphabetical order. Recent activity includes runs on earlier matching versions.
- Open an active run with **Suivre**. For a list of individual runs, open **Historique**. Search and filter there, then use the back arrow from a run to return to the same list.

## Desktop workspace

Use the sidebar button or Command + backslash to hide the project list. In a narrow window, press Escape to dismiss the sidebar. Open an experiment and use the arrow keys while focused on a tab to switch sections.

| Tab | What to check |
| --- | --- |
| Données | Review file paths, reference versions and provenance. Expand the FASTQ list for the saved paths per sample. |
| Plan expérimental | Check the contrasts, model and sample assignments. The sample table comes from the saved version. For V2 archives, Oakley labels the most recent completed run and reads its manifest when available. |
| Pipeline | Choose the final stage, then select steps on the canvas or use the arrows at the bottom. The side panel shows inputs, outputs and applicable run settings. The steps describe the configured analysis and may share inputs. |
| Résultats | Open an execution to review its summary, figures, genes, files or log. Available sections depend on the execution. |

Oakley restores your last pipeline edits when you reopen that experiment version. Only **Lancer l’analyse** submits a job. Use **Créer une version** to revise an experimental design or revalidate a V2 archive. Earlier results stay attached to their original version.

## Run progress

Open the activity button at the top of the window, **Historique**, or the run under **Résultats**. Select **Progression** to view the timeline. The heading links to an active stage. The list follows the configured route, and independent steps may overlap.

- **En attente** means the stage has no start signal. **Soumise** means Nextflow submitted a task and Oakley is waiting for further evidence. A local start marker or an explicit runner event can confirm that work is in progress. A bar counts completed samples or contrasts for that stage, including cached Nextflow results. There is no estimated time remaining.
- Elapsed execution time starts when the worker acquires the machine lock. Queue time displays separately while waiting. The start time persists in SQLite. Older runs may only have a combined R task and no recorded duration. Missing history is left unspecified.
- **Ressources du Mac** uses `psutil` to show host-wide CPU and memory while a job is active. The free-space reading is for the volume containing the run folder. Advisory warnings appear below 10% available RAM or 5 GiB free disk space. These thresholds do not guarantee sufficient capacity and do not stop a job.
- **Journal** shows the last 12,000 bytes of each available runner or workflow log. Use the download buttons for the complete files available at that moment. Logs can contain private paths and sample names. Failure suggestions are based on recognized messages and should be checked against the log.
- Confirm **Annuler le calcul** to request a stop. Closing the app leaves the worker running. In-app notifications are shown while the interface monitors a job. If it finishes while Oakley is closed, reopen **Historique** to see its final status.

The service reads `workflow.log`, `trace.tsv`, local Nextflow work markers, `run.json` and the runner log. New local bulk runs can also write `results/statistics.tsv` with stage, event, contrast index and Unix timestamp. The R script treats this file as optional. It is separate from the scientific tables.

## Local drafts

Start typing in a new experiment or revision. Once **Brouillon enregistré** appears, you can quit and resume from **Brouillons** in the sidebar or **Reprendre un brouillon** on the home screen.

- **Experiment forms** retain incomplete fields and file paths. Resuming the second screen rechecks the inputs. If the sample plan has changed, review the groups and comparisons again. Creating the experiment or revision clears its draft.
- **Pipeline edits** reopen automatically for the same version. The editor remembers stage order, selection and settings. A successful submission clears the submitted draft. Opening a draft never submits a job.
- **Supprimer** asks for confirmation. It discards only the selected draft. Source files, validated experiments, templates and previous results stay in place.
- **View preferences** are separate. Searches and filters are saved per library, project or history view. Each run keeps its last results tab, file search, plot controls and gene search page for each contrast.

Oakley saves about half a second after the last edit and flushes pending writes on navigation and normal desktop quit. A crash or forced quit can lose recent edits. If saving fails, keep the app open and use **Brouillons → Réessayer**. If another window changed the same draft, copy your edits before reopening.

Drafts and searches can contain sensitive names and local paths. They live in the `workspace_state` table in `.oakley/library/history.sqlite` by default. Keep the library private and back up the original data separately. Drafts do not copy input files.

## Visual pipeline editor

Open **Pipeline** on a versioned experiment. In **Exemples → Plan factoriel**, try moving the differential expression block above exploration. Select the step and use the arrows in its side panel, or drag the step onto a highlighted target. The arrows at the bottom of the window only change the selection.

1. Choose **Étape finale** or **Ajouter**. The editor includes required upstream stages. The input type, reference and downstream dependencies constrain the available tools.
2. Select a step to edit its settings. Use **Retirer** on optional steps, or shorten the pipeline to remove a required downstream stage. **Plan expérimental** keeps the original design. Per-run overrides are recorded with the job.
3. Choose **Vérifier le plan**. Oakley checks the route, saved sample assignments and required module inputs. File contents, model rank, available resources and tool execution can still lead to warnings or errors during the run.
4. Open **Modèles**, enter a unique name and save. To reuse a template, open a compatible experiment and select the saved model there. Templates store named operations and settings locally in SQLite. They take paths, contrasts and covariates from the destination experiment.
5. Choose **Lancer l’analyse** to submit. Oakley rechecks the plan and stores its effective settings in the job and report. Nextflow handles scheduling and may run independent preprocessing tasks in parallel. Within its R task the selected order controls exploration, coexpression and the differential expression block. Enrichment and exon tests stay inside that block and can swap order per contrast.

Only the built-in modules are available. For a different input, reference, collection, comparison or covariate, create a version and validate it first. Previous results remain accessible.

## Environment

The following versions describe the development machine. External bioinformatics tools and R packages are installed separately. The repository pins Nextflow, the Python service and the MultiQC environment.

| Component | Tested versions | Provisioning |
| --- | --- | --- |
| macOS Intel | Monterey 12.7.6, Python 3.13.7, Java 26, R 4.5.2 | Install the runtimes and Apple Command Line Tools first |
| Workflow engine | Nextflow 26.10.9 | `scripts/setup.sh` downloads the standalone distribution, checks its SHA-256 digest and runs `doctor` |
| Read processing | FastQC 0.12.1, fastp 0.23.4 | Supply the command-line tools |
| Aggregation | MultiQC 1.35 | `scripts/setup_qc.sh` installs under `.oakley/multiqc` and checks the QC toolchain |
| Alignment and counting | STAR 2.7.10b, Samtools 1.3, featureCounts 2.1.1 | Supply the command-line tools |
| Statistics | DESeq2 1.50.2, jsonlite, edgeR, limma, tximport, fgsea, WGCNA | `scripts/setup_stats.R` installs missing packages and prints their versions |

The default tool directory is `~/miniconda3/envs/rnaseq/bin`. For a custom directory, set both environment variables before setup and start the executable from the same terminal. Replace the sample path with the directory containing the tools.

```bash
export OAKLEY_QC_BIN="/path/to/rnaseq/bin"
export OAKLEY_ALIGN_BIN="$OAKLEY_QC_BIN"
```

After building, use `./Oakley.app/Contents/MacOS/Oakley` to inherit those variables. The macOS launcher sets a limited system PATH. Ensure `java` and `Rscript` are accessible there. A Finder launch does not inherit your shell profile.

The Nextflow launcher uses the project-local `.oakley/nxf/` directory and the version in [`.nextflow-version`](../.nextflow-version). An upgrade also requires updating the expected digest in [setup.sh](../scripts/setup.sh).

## Prepare the input files

### Samples

Supply a comma-separated UTF-8 file with one row per biological sample. The [example CSV](../examples/demo/samples.csv) illustrates the column names.

| Field | Meaning |
| --- | --- |
| `sample_id` | Unique sample identifier. For matrix imports it must match a column name exactly. |
| `group`, `replicate` | Unique pair within the experiment. Replicate numbers can repeat across groups. |
| `fastq_r1`, `fastq_r2` | Read files. R1 is required for raw reads. Supply R2 for paired-end data. Omit both columns for a count matrix. |
| `batch` | Optional batch identifier. Fill every row when fitting a batch effect. |
| `tissue`, `dose`, `duration`, `cov_*` | Optional metadata. Include units where applicable. These fields are retained for context. Add these columns explicitly in the [extended design](extended-analysis.md#analysis-decisions) to include them in the model. |

Read paths may be absolute or relative to the CSV. Reference and annotation paths in the CLI experiment JSON are relative to that JSON file unless absolute. Oakley accepts gzip-compressed reads, references and annotations. Supported suffixes include `.fastq`, `.fq`, `.fa`, `.fasta`, `.fna`, `.gtf` and `.gff3`.

### Counts and experimental design

The first column of the tab-separated count matrix must be `gene_id`. Each gene occupies one row with a unique ID. Each remaining column contains raw counts for one sample, with exactly the sample IDs declared in the CSV. Oakley aligns metadata to the matrix's column order and checks the values when preparing the run. Integer values alone cannot establish that the data are untransformed. Document their provenance.

For differential expression, specify a case and a control for each contrast. Use at least two independent biological replicates per group. Oakley checks for confounding, residual degrees of freedom and model rank. If group and batch cannot be separated, revisit the study design. For read-based differential analysis, keep single-end and paired-end preparations separate.

For optional enrichment, supply a GMT file and the collection name and version. Each tab-separated row contains a set name, description and gene identifiers matching the matrix. The one-sided hypergeometric test pools significant genes in both directions. Its universe consists of genes with a non-missing adjusted p-value. Benjamini–Hochberg correction is applied across represented sets for each contrast.

## Command-line recipes

### Validate an import

The [small fixture](../examples/demo/experiment.json) contains synthetic reads made entirely of N bases. It only exercises the importer. The full desktop simulation is generated separately by [demo_bulk.py](../scripts/demo_bulk.py).

```bash
.venv/bin/python -m oakley import examples/demo/experiment.json -o .oakley/import-check.oakley.json
.venv/bin/python -m oakley verify .oakley/import-check.oakley.json
```

Omit `-o` to print the manifest. The importer inspects file headers, sample IDs and metadata. Verification compares the manifest against current paths, file sizes and modification times. An edit that preserves size and timestamp can go undetected. The read-processing stages check complete four-line FASTQ records and paired identifiers.

### Run quality control

```bash
.venv/bin/python scripts/demo_qc.py
.venv/bin/python -m oakley import .oakley/qc-example/experiment.json -o .oakley/qc-example.oakley.json
.venv/bin/python -m oakley qc .oakley/qc-example.oakley.json -o results/qc-raw
.venv/bin/python -m oakley qc .oakley/qc-example.oakley.json -o results/qc-clean --preprocess --min-length 15
```

The example intentionally mixes paired and unpaired reads to exercise warnings. The current FASTQ manifest also requires a genome and annotation for QC-only runs. The first run uses raw reads. The second runs fastp, retains reads at least 15 bases long and checks the remaining reads again. Empty filtered files generate a warning. Oakley disables fastp duplication estimation to reduce memory use.

### Align raw or filtered reads

```bash
.venv/bin/python scripts/demo_align.py
.venv/bin/python -m oakley import .oakley/align-example/experiment.json -o .oakley/align-example.oakley.json
.venv/bin/python -m oakley align .oakley/align-example.oakley.json -o results/align-raw --sjdb-overhang 59
.venv/bin/python -m oakley qc .oakley/align-example.oakley.json -o results/align-qc --preprocess
.venv/bin/python -m oakley align .oakley/align-example.oakley.json -o results/align-clean --qc-dir results/align-qc --sjdb-overhang 59
```

The alignment fixture uses a miniature genome and 60-base reads. The STAR junction overhang is set to 59 bases here. With `--qc-dir`, Oakley verifies the matching QC manifest and expects filtered files for each sample. It stops if a required filtered file is missing. Without that option the standalone alignment command maps raw reads directly.

The local profile uses a single task slot. STAR index generation has a 4 GiB budget and Samtools sorting uses 256 MiB per thread. The preflight estimate uses eight bytes per reference base plus input file sizes. Compressed inputs, work files and process overhead can require more space or memory. Verify that FASTA and annotation releases match before launching a large run.

### Replay an existing desktop configuration

Find the run directory in the **Journal** tab. Replace `RUN_ID` with its directory name. Use an unused destination.

```bash
.venv/bin/python -m oakley.bulk .oakley/library/runs/RUN_ID/job.json results/replay
```

This invokes the analysis engine using the saved input paths and options. The desktop runner adds the HTML report and history entry when you launch from the app. A CLI replay writes its scientific outputs under `results/replay/results/`.

## Inspect the outputs

Desktop jobs live under `.oakley/library/runs/<run-id>/`. The top level holds the job request and runner log. The following paths are relative to the run's `results/` directory. Availability depends on the selected input and endpoint.

| Path | Contents |
| --- | --- |
| `report.html`, `report.pdf` | Standalone desktop report and optional PDF with figures, methods and warnings |
| `manifest.oakley.json`, `params.json`, `run.json` | Input snapshot, Nextflow parameters, sample key mapping, tool versions and execution metrics |
| `workflow.log`, `trace.tsv`, `work/` | Workflow messages, task records and work directories |
| `multiqc_report.html`, `multiqc_data/`, `samples/` | Aggregated QC, FastQC archives, optional fastp reports and cleaned reads |
| `reference/genome/`, `alignment.tsv`, `samples/S0001/` | STAR index, alignment summary, sorted BAM, BAI, junctions and Samtools metrics |
| `quantification/`, `counts.tsv` | Per-sample assignments and merged gene counts |
| `analysis/normalized.tsv`, `analysis/pca.tsv`, `analysis/heatmap.tsv` | Normalized expression and exploratory data |
| `analysis/DEG-1.tsv`, `analysis/enrichment-1.tsv` | First contrast and optional enrichment. Further contrasts use successive numbers. |
| `analysis/session.txt`, `analysis/summary.json` | R session information and summary data for the interface |

For paired reads, STAR reports pairs while fastp counts each end. featureCounts uses exon features grouped by `gene_id`, the chosen strand setting and `-p --countReadPairs -B` for paired fragments. Confirm strandedness with the library preparation protocol.

PCA uses up to 500 variable genes. The heatmap uses up to 20, standardized within each gene. Volcano plots retain every significant gene with finite coordinates. Only background points are sampled to target 5,000 marks. The figure can exceed that target if more genes are significant. Consult the complete differential expression table for all genes, including those with missing adjusted p-values.

## Validation

```bash
.venv/bin/python -m oakley doctor
.venv/bin/python -m unittest discover -s tests -v
OAKLEY_TEST_QC=1 OAKLEY_TEST_ALIGN=1 .venv/bin/python -m unittest discover -s tests -v
Oakley.app/Contents/MacOS/Oakley --smoke
```

The diagnostic checks core runtime versions and reports available disk space. The extended suite exercises real QC and alignment tools using temporary synthetic data, including indexed BAM queries. The desktop smoke test prints `OAKLEY_DESKTOP_OK` when WebKit loads the library and connects to the native bridge. Use the README walkthrough to exercise the full desktop analysis.
