#!/usr/bin/env bash
# Local OCR and visual model. No changes to the existing text model.
set -euo pipefail
if ! command -v tesseract >/dev/null || ! command -v pdftoppm >/dev/null ||
   ! tesseract --list-langs 2>/dev/null | grep -qx por ||
   ! tesseract --list-langs 2>/dev/null | grep -qx eng; then
  . /etc/os-release
  if [[ "$ID" == debian && "$VERSION_CODENAME" == bookworm ]]; then
    fontes=$(mktemp --suffix=.list)
    trap 'rm -f "$fontes"' EXIT
    chmod 644 "$fontes"
    printf '%s\n' 'deb http://deb.debian.org/debian bookworm main' \
      'deb http://deb.debian.org/debian bookworm-updates main' \
      'deb http://deb.debian.org/debian-security bookworm-security main' > "$fontes"
    sudo apt-get -o Dir::Etc::sourcelist="$fontes" -o Dir::Etc::sourceparts=- update
    sudo apt-get -o Dir::Etc::sourcelist="$fontes" -o Dir::Etc::sourceparts=- install -y \
      tesseract-ocr tesseract-ocr-por tesseract-ocr-eng poppler-utils fonts-dejavu-core
  elif [[ "$ID" == ubuntu ]]; then
    sudo apt-get update
    sudo apt-get install -y tesseract-ocr tesseract-ocr-por tesseract-ocr-eng poppler-utils fonts-dejavu-core
  else
    echo 'Instale Tesseract (por+eng) e Poppler pelo gerenciador oficial do sistema.'
    exit 2
  fi
fi
tesseract --version | sed -n '1p'
echo 'OCR_LOCAL=OK'
if [[ "${1:-}" == --vision ]]; then
  command -v ollama >/dev/null
  export OLLAMA_HOST=http://127.0.0.1:11434
  export OLLAMA_NO_CLOUD=1
  ollama list >/dev/null
  if ! ollama list | awk 'NR>1 {print $1}' | grep -qx 'qwen2.5vl:3b'; then
    ollama pull qwen2.5vl:3b
  fi
  ollama show qwen2.5vl:3b
  echo 'MODELO_VISUAL_DISPONIVEL; inferência real ainda precisa ser validada.'
fi
