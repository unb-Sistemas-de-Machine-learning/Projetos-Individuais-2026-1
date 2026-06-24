"""
IDEMPOTÊNCIA VIA HASH SHA-256
===============================
Por que hashear o CONTEÚDO do PDF (bytes), não a URL ou o nome do
arquivo: incorporadoras reaproveitam a mesma URL de RI para
documentos diferentes ao longo do tempo (ex: "ultimo-resultado.pdf"
sempre aponta para o trimestre mais recente). Se a chave de dedup
fosse a URL, o pipeline ignoraria silenciosamente um documento novo
publicado no mesmo endereço do anterior. O hash do conteúdo detecta
essa troca; a URL sozinha não.
"""

from __future__ import annotations

import hashlib


def calcular_hash(conteudo: bytes) -> str:
    """Retorna o hash SHA-256 hexadecimal do conteúdo bruto do PDF.

    Usado pelo pipeline para decidir, ANTES de qualquer extração cara
    (chamada ao LLM), se um documento já foi processado — ver
    `Documento.hash_sha256` em `app/models/orm.py`.
    """
    return hashlib.sha256(conteudo).hexdigest()


def documento_ja_processado(hash_calculado: str, hashes_conhecidos: set[str]) -> bool:
    """Confere se o hash já está no conjunto de hashes já persistidos.

    Isolada do pipeline para permitir testar a lógica de decisão de
    idempotência sem precisar de banco de dados nem de um PDF real.
    """
    return hash_calculado in hashes_conhecidos
