#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p .ocr-runtime/debs
cd .ocr-runtime/debs
# Debian 12 amd64, 시스템 패키지를 변경하지 않고 프로젝트 내에 압축 해제.
apt-get download libarchive13 libgif7 liblept5 libtesseract5 tesseract-ocr-eng tesseract-ocr-osd tesseract-ocr tesseract-ocr-kor
for f in *.deb; do dpkg-deb -x "$f" ..; done
cd ..
export LD_LIBRARY_PATH="$PWD/usr/lib/x86_64-linux-gnu"
export TESSDATA_PREFIX="$PWD/usr/share/tesseract-ocr/5/tessdata"
usr/bin/tesseract --list-langs
