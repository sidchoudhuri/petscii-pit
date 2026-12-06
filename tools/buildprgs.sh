#!/bin/sh
# usage: tools/buildprgs.sh   (run from the repo folder)
# Crunches each listing in src/ into its program in prg/ (tools/crunch.py
# checks that the crunched program means exactly the same as the listing),
# joining lines in STORY and ENDLESS (--join), then attaches the game text bank (src/texts.txt) and Bartering's patterns
# (prg/musicshop.bin) to the loader.
set -e
T="$(dirname "$0")"
for f in petsciipitloader petsciipitstory petsciipitendless petsciipitarena petsciipitdemo glyphshowcase petsciipitending; do
  J=""; case $f in petsciipitstory|petsciipitendless|petsciipitdemo) J=--join;; esac
  python3 "$T/crunch.py" src/$f.bas prg/$f.prg $J
done
python3 "$T/textbank.py" attach src/texts.txt prg/petsciipitloader.prg prg/musicshop.bin
