include { SAMPLE_QC; MULTIQC } from '../qc/processes'
include { STAR_INDEX; MAP_READS } from '../align/processes'

params.samples = []
params.source_kind = 'fastq'
params.design_file = 'design.json'
params.annotation = null
params.fasta = null
params.preprocess = false
params.min_length = 15
params.reference = [:]
params.strand = 0

process QUANTIFY {
    tag "$key"
    publishDir "${launchDir}/quantification", mode: 'link'
    input:
    tuple val(key), path(bam), val(paired)
    path annotation
    val strand

    output:
    path "${key}.counts", emit: counts
    path "${key}.counts.summary"

    script:
    def pair = paired ? '-p --countReadPairs -B' : ''
    def unpack = annotation.name.endsWith('.gz') ? "gzip -cd ${annotation} > genes.gtf" : ''
    def genes = unpack ? 'genes.gtf' : annotation
    """
    ${unpack}
    featureCounts -T 1 -t exon -g gene_id -s ${strand} ${pair} -a ${genes} -o ${key}.counts ${bam}
    """
}

process MATRIX {
    publishDir "${launchDir}", mode: 'link'
    input:
    path tables
    path design
    path merger
    output:
    path 'counts.tsv'
    script:
    """
    python3 ${merger}
    """
}

process STATISTICS {
    publishDir "${launchDir}", mode: 'link'
    input:
    path matrix
    path design
    path analysis
    path sets
    output:
    path 'analysis'
    script:
    """
    Rscript --vanilla ${analysis}
    """
}

workflow {
    design = file(params.design_file, checkIfExists:true)
    if (params.source_kind == 'matrix') {
        matrix = file('counts.tsv', checkIfExists:true)
    } else {
        genes = file(params.annotation, checkIfExists:true)
        if (params.source_kind == 'fastq') {
            samples = channel.fromList(params.samples).map { e ->
                tuple(e.key, e.reads.collect { name -> file(name, checkIfExists:true) })
            }
            SAMPLE_QC(samples, params.preprocess, params.min_length)
            MULTIQC(SAMPLE_QC.out.archives.mix(SAMPLE_QC.out.metrics).flatten().collect())
            index = STAR_INDEX(file(params.fasta, checkIfExists:true), genes, params.reference)
            ready = params.preprocess ? SAMPLE_QC.out.cleaned : samples
            MAP_READS(ready, index, file("${projectDir}/../qc/bin/validate_reads.py", checkIfExists:true))
            bams = MAP_READS.out.map { d ->
                tuple(d.name, d.resolve("aligned.bam"), params.samples.find { it.key == d.name }.reads.size() == 2)
            }
        } else {
            bams = channel.fromList(params.samples).map { e ->
                tuple(e.key, file(e.bam, checkIfExists:true), e.paired)
            }
        }
        QUANTIFY(bams, genes, params.strand)
        matrix = MATRIX(QUANTIFY.out.counts.collect(), design, file("${projectDir}/merge.py"))
    }
    STATISTICS(matrix, design, file("${projectDir}/analysis.R"), file('sets.gmt', checkIfExists:true))
}
