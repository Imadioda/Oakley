#!/usr/bin/env python3
"""Vérification en flux des FASTQ à quatre lignes, sans conserver les lectures."""

import gzip
import sys
import zlib
from itertools import zip_longest


def records(path, mate):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as stream:
        index = 0
        while header := stream.readline():
            index += 1
            sequence = stream.readline().rstrip(b"\r\n")
            plus = stream.readline()
            quality = stream.readline().rstrip(b"\r\n")
            if not (header.startswith(b"@") and header[1:].strip() and sequence
                    and plus.startswith(b"+") and len(quality) == len(sequence)):
                raise ValueError(f"{path} : enregistrement FASTQ invalide à la lecture {index}")
            name, *details = header[1:].split()
            if mate:
                if name.endswith((b"/1", b"/2")):
                    if name[-1:] != mate:
                        raise ValueError(f"{path} : numéro de paire incorrect à la lecture {index}")
                    name = name[:-2]
                if details and details[0].startswith((b"1:", b"2:")) and details[0][:1] != mate:
                    raise ValueError(f"{path} : ordre R1/R2 incorrect à la lecture {index}")
            yield name
        if not index:
            raise ValueError(f"{path} : fichier FASTQ vide")


def validate(paths):
    if len(paths) == 1:
        for _ in records(paths[0], None):
            pass
    else:
        pairs = zip_longest(records(paths[0], b"1"), records(paths[1], b"2"))
        for index, (left, right) in enumerate(pairs, 1):
            if left != right:
                raise ValueError(f"Lectures R1/R2 discordantes à la paire {index}")


if __name__ == "__main__":
    try:
        validate(sys.argv[1:])
    except (ValueError, EOFError, OSError, zlib.error) as error:
        sys.exit(str(error))
