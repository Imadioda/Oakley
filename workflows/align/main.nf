include { STAR_INDEX; MAP_READS } from './processes'

params.samples = []
params.fasta = null
params.annotation = null
params.sa_bases = 14
params.chr_bits = 18
params.overhang = 100
params.index_ram = 4294967296

workflow {
    samples = channel.fromList(params.samples).map { entry ->
        tuple(entry.key, entry.reads.collect { name -> file(name, checkIfExists: true) })
    }
    index = STAR_INDEX(file(params.fasta, checkIfExists: true), file(params.annotation, checkIfExists: true),
        [overhang:params.overhang, sa_bases:params.sa_bases, chr_bits:params.chr_bits, index_ram:params.index_ram])
    MAP_READS(samples, index, file("${projectDir}/../qc/bin/validate_reads.py", checkIfExists: true))
}
