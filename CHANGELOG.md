# Oakley changelog

## [v4.0](https://github.com/Imadioda/Oakley/tree/v4.0) · [Local analysis and comparison](docs/v4.md)

- Compare two to four runs using interactive UpSet intersections, pairwise Spearman correlations, Jaccard overlap, effect scatter plots and gene or pathway heatmaps. Export the current figure as SVG or PNG and include comparisons in the standalone HTML report.
- Refresh the completed runs list in the workbench without losing existing contrast selections. Navigate gene profiles by keyboard and preserve empty selections in comparison reports.
- Validate raw counts before saving and verify the matrix fingerprint before execution. Create a new experiment version to rerun an older matrix without a fingerprint.
- Export all matching genes across pages or download the complete contrast. Review the selected identifiers before consenting to a STRING request.
- Keep technical paths in a separate local provenance file for new automated reports. Review sample identifiers and free text before sharing.
- Reconnect a moved macOS launcher to a trusted, prepared Oakley installation.
- Preview input files, edit a separate sample sheet, check batch balance and estimate disk requirements.
- Find runs with ⌘ K, move pipeline settings and experiment configurations via JSON, and inspect local cache use.
- Follow queued runs and recorded host resources.
- Explore expression and PCA, pin genes, compare up to four differential analyses and compose HTML reports.
- Explore complete ORA and GSEA tables with seven interactive views. Export SVG, PNG or PDF and trace pathway members back to individual expression plots.
- Compare pathways across compatible runs and include the selected figure in custom reports. New automated reports preserve fgsea precision warnings.
- Validate empty or duplicate GMT entries, preserve optional transcriptome paths and use native file pickers for both types of JSON.

## [v3.6](https://github.com/Imadioda/Oakley/tree/v3.6) · Run progress

- Follow local jobs from the top bar and receive an in-app notification on completion, failure or cancellation.
- See task and sample progress from Nextflow, including independent tasks and individual statistical modules when recorded. Keep the timeline available after completion.
- Check elapsed execution time separately from queue time, host-wide CPU and memory use, and free space on the run volume.
- Download available logs, locate failed steps and samples when recorded, and review suggestions for common errors. Confirm before stopping an analysis.
- Refresh Python dependencies to install `psutil` before starting the updated backend. Existing library databases receive a nullable start time on first launch.

## [v3.5](https://github.com/Imadioda/Oakley/tree/v3.5) · Local drafts

- Resume unfinished experiment forms from **Brouillons**. Oakley rechecks inputs before showing a saved experimental plan.
- Restore unsent pipeline edits per experiment version. Closing the desktop app waits for pending saves and warns if a save fails.
- Remember library and history filters, result tabs, gene searches and pages per contrast, file searches and plot preferences.
- Keep drafts separate from validated sample plans and runs. See the [local storage and recovery guide](docs/usage.md#local-drafts).

## v3.4 · Visual pipeline editor

- Edit built-in pipelines visually. Reorder independent statistical blocks by dragging or using the side panel, adjust methods and thresholds, and validate the plan before launch.
- Save templates locally and apply them to compatible experiments. Each run records the selected order and settings.
- Explore the [editor walkthrough](README.md#try-the-editor) with the 24-sample factorial example.

## v3.3 · Experiment library

- Group revisions by experiment, pin frequently used experiments and search by previous names or project.
- Track running jobs from the library and keep history filters when returning from results.

## v3.1–3.2 · Sample plans and workspace

- Save validated sample plans with each revision and reopen earlier experiments as read-only archives.
- Navigate the experiment through four tabs, inspect stage inputs and outputs, and collapse the sidebar on smaller screens.

## [v2](https://github.com/Imadioda/Oakley/releases/tag/v2) · 2026-12-23

Oakley v2 adds public data imports, more ways to quantify RNA and test group differences, and interactive figures. The app still runs locally on macOS and uses Nextflow for background execution.

### New in v2

- **Public resources.** Import compatible GEO count tables, retrieve public SRA and ENA reads through ENA, and download Ensembl references. Oakley records source URLs and file checksums.
- **Quantification and annotation.** Choose Salmon with tximport and DESeq2 as an alternative to STAR and featureCounts. Add gene symbols, biotypes and chromosomes from compatible annotations.
- **Experimental design.** Use edgeR or limma-voom with conventional gene counts, alongside the existing DESeq2 option. Add categorical and numeric covariates and compare groups at a selected level of an interaction.
- **Interpretation.** Use GO, KEGG and Reactome collections, run preranked GSEA, test differential exon usage with limma diffSplice or explore WGCNA modules. STRING queries require explicit consent.
- **Figures and reports.** Zoom and change palettes, open genes from volcano plots and generate optional PDF reports. HTML reports remain available if PDF rendering fails.
- **Examples.** Try the new 24-sample factorial simulation under **Exemples → Plan factoriel**.

### Upgrading

This is a source release for macOS. Follow the [upgrade instructions](https://github.com/Imadioda/Oakley/blob/v2/README.md#upgrading-from-v1) to install the additional R packages and rebuild the app. Salmon needs a separate environment. Automatic PDF export requires Chrome or Chromium.

### Known limitations

- Keep a versioned copy of your sample CSV. Oakley reads it again when the job starts, so edits after validation can change group assignments.
- Check the STRING taxon before submitting identifiers. It defaults to human even for non-human studies.
- Use the full differential expression tables for gene lists. Large volcano plots can omit significant genes. The legend can retain the original colors after a palette change.
- Review the warnings in **Synthèse** and the MultiQC report even when a run finishes successfully. Some input errors surface only after launch.

[Extended analysis guide](https://github.com/Imadioda/Oakley/blob/v2/docs/extended-analysis.md) · [Full comparison with v1](https://github.com/Imadioda/Oakley/compare/v1...v2)

## [v1](https://github.com/Imadioda/Oakley/tree/v1)

The initial macOS release introduced local experiment management, quality control, STAR alignment, featureCounts, exploratory analysis, DESeq2, gene set over-representation testing, SVG figures and HTML reports.
