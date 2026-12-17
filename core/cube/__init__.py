"""Cubo genérico por projeto: manifesto semântico + tabela fato + consultas.

Elo entre a Modelagem e o Editor Visual 8507: qualquer projeto (contabilidade
pública, folha, contratos...) publica um cubo aprovado e o editor passa a
oferecer as dimensões e medidas desse cubo.
"""
from .builder import aprovar, carregar, construir, listar, propor_cubo  # noqa: F401
from .query import consultar, linhas_editor, modelo_editor, perguntar  # noqa: F401
from . import packs  # noqa: F401
