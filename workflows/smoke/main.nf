// Vérification technique locale sans données biologiques.
process CHECK_LOCAL {
    cpus 1
    memory '128 MB'

    output:
    stdout

    script:
    """
    printf 'OAKLEY_LOCAL_OK'
    """
}

workflow {
    CHECK_LOCAL().view()
}
