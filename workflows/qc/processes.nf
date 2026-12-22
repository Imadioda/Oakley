process SAMPLE_QC {
    tag "$key"
    publishDir "${launchDir}/samples", mode: 'link'

    input:
    tuple val(key), path(reads, arity: '1..2')
    val preprocess
    val min_length

    output:
    path '*_fastqc.zip', emit: archives
    path '*_fastqc.html'
    path '*.fastp.json', optional: true, emit: metrics
    path '*.fastp.html', optional: true
    tuple val(key), path('*.clean.*.fastq.gz'), optional: true, emit: cleaned

    script:
    def raw = reads.join(' ')
    def clean = "${key}.clean.R1.fastq.gz"
    def paired = reads.size() == 2
    def mate = paired ? "--in2 ${reads[1]} --out2 ${key}.clean.R2.fastq.gz" : ''
    def filtering = preprocess ? """
        fastp --thread 1 --dont_eval_duplication --length_required ${min_length} \
            --in1 ${reads[0]} --out1 ${clean} ${mate} \
            --json ${key}.fastp.json --html ${key}.fastp.html
        count=\$(python3 -c 'import json,sys; print(json.load(sys.stdin)["summary"]["after_filtering"]["total_reads"])' < ${key}.fastp.json)
        if [ "\$count" -gt 0 ]; then
            fastqc --threads 1 --noextract ${key}.clean.*.fastq.gz
        fi
    """ : ''
    """
    python3 '${projectDir}/../qc/bin/validate_reads.py' ${raw}
    fastqc --threads 1 --noextract ${raw}
    ${filtering}
    """
}

process MULTIQC {
    publishDir "${launchDir}", mode: 'copy'

    input:
    path reports

    output:
    path 'multiqc_report.html'
    path 'multiqc_data'

    script:
    """
    multiqc --fullnames --module fastqc --module fastp --outdir . .
    """
}
