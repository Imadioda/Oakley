process STAR_INDEX {
    publishDir "${launchDir}/reference", mode: 'link'

    input:
    path fasta
    path annotation
    val settings

    output:
    path 'genome'

    script:
    def unpackFA = fasta.name.endsWith('.gz') ? "gzip -cd ${fasta} > reference.fa" : ''
    def unpackAnn = annotation.name.endsWith('.gz') ? "gzip -cd ${annotation} > genes.txt" : ''
    def genes = unpackAnn ? 'genes.txt' : annotation
    def parent = annotation.name.contains('.gff3') ? '--sjdbGTFtagExonParentTranscript Parent' : ''
    """
    mkdir genome
    ${unpackFA}
    ${unpackAnn}
    STAR --runMode genomeGenerate --runThreadN 1 --genomeDir genome \
        --genomeFastaFiles reference.fa --sjdbGTFfile ${genes} ${parent} \
        --sjdbOverhang ${settings.overhang} --genomeSAindexNbases ${settings.sa_bases} \
        --genomeChrBinNbits ${settings.chr_bits} --limitGenomeGenerateRAM ${settings.index_ram}
    test -s genome/SAindex
    """
}

process MAP_READS {
    tag "$key"
    publishDir "${launchDir}/samples", mode: 'link'

    input:
    tuple val(key), path(reads, arity: '1..2')
    path genome
    path validator

    output:
    path "${key}"

    script:
    def names = reads.join(' ')
    def unzip = reads.any { it.name.endsWith('.gz') } ? '--readFilesCommand gzip -cdf' : ''
    """
    set -o pipefail
    python3 ${validator} ${names}
    mkdir ${key}
    STAR --genomeDir ${genome} --runThreadN 1 --readFilesIn ${names} ${unzip} \
        --outSAMtype BAM Unsorted --outStd BAM_Unsorted --outSAMunmapped Within \
        --outSAMattrRGline ID:${key} SM:${key} --outFileNamePrefix ${key}/ \
      | samtools sort -m 256M -T sort_tmp -o ${key}/aligned.bam -
    samtools quickcheck -v ${key}/aligned.bam
    samtools index ${key}/aligned.bam
    samtools flagstat ${key}/aligned.bam > ${key}/flagstat.txt
    samtools idxstats ${key}/aligned.bam > ${key}/idxstats.tsv
    """
}
