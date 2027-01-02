// Oakley smoke test. Writes one file in the working directory.
process TEST {
    publishDir "${launchDir}", mode: "copy"
    output:
    path "result.txt"
    script:
    '''
    echo Oakley > result.txt
    '''
}
workflow { TEST() }
