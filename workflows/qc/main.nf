include { SAMPLE_QC; MULTIQC } from './processes'

params.samples = []
params.preprocess = false
params.min_length = 15

workflow {
    samples = channel.fromList(params.samples).map { entry ->
        tuple(entry.key, entry.reads.collect { name -> file(name, checkIfExists: true) })
    }
    SAMPLE_QC(samples, params.preprocess, params.min_length)
    reports = SAMPLE_QC.out.archives.mix(SAMPLE_QC.out.metrics).flatten().collect()
    MULTIQC(reports)
}
