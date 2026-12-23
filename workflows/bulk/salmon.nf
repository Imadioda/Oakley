process SALMON_INDEX {
    publishDir "${launchDir}/reference", mode: 'link'
    input:
    path cdna
    output:
    path 'salmon-index'
    script:
    """
    salmon index -t ${cdna} -i salmon-index -p 1
    """
}

process SALMON_QUANT {
    tag "$key"
    publishDir "${launchDir}/quantification", mode: 'link'
    input:
    tuple val(key), path(reads, arity: '1..2')
    path idx
    output:
    path "${key}"
    script:
    def args = reads.size()==2 ? "-1 ${reads[0]} -2 ${reads[1]}" : "-r ${reads[0]}"
    """
    salmon quant -i ${idx} -l A ${args} --validateMappings -p 1 -o ${key}
    """
}

process TXIMPORT {
    publishDir "${launchDir}", mode: 'link'
    input:
    path folders
    path mapping
    path design
    path scriptR
    output:
    path 'counts.tsv', emit: matrix
    path 'txi.rds', emit: txi
    path 'tximport-session.txt', emit: versions
    script:
    """
    Rscript --vanilla ${scriptR}
    """
}
