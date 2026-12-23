process COUNT_BINS {
    tag "$key"
    input:
    tuple val(key), path(bam), val(paired)
    path saf
    val strand
    output:
    path "${key}.bins"
    script:
    def pair = paired ? '-p --countReadPairs -B' : ''
    """
    featureCounts -T 1 -F SAF -O -s ${strand} ${pair} -a ${saf} -o ${key}.bins ${bam}
    """
}

process EXON_TABLE {
    publishDir "${launchDir}", mode: 'link'
    input:
    path tables
    path bins
    path design
    path merger
    output:
    path 'exons.tsv'
    script:
    """
    python3 ${merger}
    """
}
