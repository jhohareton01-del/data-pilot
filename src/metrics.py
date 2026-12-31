# -*- coding: utf-8 -*-
"""
metrics.py - Etapa 2: uma função por pergunta de negócio.

Regra central do projeto: os números saem SEMPRE daqui. O painel e o chat
chamam estas mesmas funções, por isso os números de um batem com os do outro.

Regras gerais:
- Só pedidos com status "concluido" entram na conta (cancelado não é venda).
  Exceção: taxa_cancelamento, que precisa de todos os pedidos.
- Filtros opcionais em todas as funções:
    categoria   -> None ou "Todas" = sem filtro. Ignora maiúsculas e acentos
                   ("eletronicos" encontra "Eletrônicos"), porque o modelo de IA
                   pode escrever a categoria de jeitos diferentes.
    data_inicio -> "AAAA-MM-DD", inclusive. None = sem limite.
    data_fim    -> "AAAA-MM-DD", inclusive. None = sem limite.
- Quando o filtro não encontra nenhum pedido, as funções devolvem 0
  em vez de dar erro de divisão por zero.
"""
from typing import Optional

import pandas as pd

from src.cleaning import remover_acentos

STATUS_CONCLUIDO = "concluido"
STATUS_CANCELADO = "cancelado"


def normalizar_texto(texto: str) -> str:
    """'  Eletrônicos ' -> 'eletronicos'. Usado só para comparar textos."""
    return remover_acentos(str(texto).strip().lower())


def filtrar(
    df: pd.DataFrame,
    categoria: Optional[str] = None,
    data_inicio: Optional[str] = None,
    data_fim: Optional[str] = None,
    apenas_concluidos: bool = True,
) -> pd.DataFrame:
    """Aplica os filtros comuns. Centralizar aqui evita repetir (e errar) em cada métrica."""
    resultado = df

    if apenas_concluidos:
        resultado = resultado[resultado["status"] == STATUS_CONCLUIDO]

    if categoria and normalizar_texto(categoria) != "todas":
        alvo = normalizar_texto(categoria)
        resultado = resultado[resultado["categoria"].map(normalizar_texto) == alvo]

    # A coluna "data" não tem horário, então "<= data_fim" já inclui o dia final inteiro.
    if data_inicio:
        resultado = resultado[resultado["data"] >= pd.to_datetime(data_inicio)]
    if data_fim:
        resultado = resultado[resultado["data"] <= pd.to_datetime(data_fim)]

    return resultado


def receita_total(df, categoria=None, data_inicio=None, data_fim=None) -> float:
    """Soma da receita (faturamento) dos pedidos concluídos."""
    dados = filtrar(df, categoria, data_inicio, data_fim)
    return float(dados["receita"].sum())


def total_pedidos(df, categoria=None, data_inicio=None, data_fim=None) -> int:
    """Quantidade de pedidos concluídos (pedidos distintos, pelo pedido_id)."""
    dados = filtrar(df, categoria, data_inicio, data_fim)
    return int(dados["pedido_id"].nunique())


def ticket_medio(df, categoria=None, data_inicio=None, data_fim=None) -> float:
    """Valor médio por pedido = receita total ÷ total de pedidos."""
    pedidos = total_pedidos(df, categoria, data_inicio, data_fim)
    if pedidos == 0:
        return 0.0
    return receita_total(df, categoria, data_inicio, data_fim) / pedidos


def clientes_unicos(df, categoria=None, data_inicio=None, data_fim=None) -> int:
    """Quantidade de clientes diferentes que tiveram ao menos um pedido concluído."""
    dados = filtrar(df, categoria, data_inicio, data_fim)
    return int(dados["cliente_id"].nunique())


def taxa_cancelamento(df, categoria=None, data_inicio=None, data_fim=None) -> float:
    """Percentual (0 a 100) de pedidos cancelados sobre TODOS os pedidos.

    Aqui não filtramos por concluídos: a taxa precisa do total para comparar.
    """
    dados = filtrar(df, categoria, data_inicio, data_fim, apenas_concluidos=False)
    total = dados["pedido_id"].nunique()
    if total == 0:
        return 0.0
    cancelados = dados.loc[dados["status"] == STATUS_CANCELADO, "pedido_id"].nunique()
    return cancelados / total * 100


def receita_por_mes(df, categoria=None, data_inicio=None, data_fim=None) -> pd.DataFrame:
    """Receita dos pedidos concluídos agrupada por mês.

    Retorna um DataFrame com as colunas "mes" (texto "AAAA-MM") e "receita",
    em ordem cronológica. O mês vira texto para facilitar gráfico e JSON.
    """
    dados = filtrar(df, categoria, data_inicio, data_fim)
    resultado = (
        dados.assign(mes=dados["data"].dt.to_period("M").astype(str))
        .groupby("mes", as_index=False)["receita"]
        .sum()
        .sort_values("mes")
        .reset_index(drop=True)
    )
    return resultado[["mes", "receita"]]


def receita_media_por_cliente(df, categoria=None, data_inicio=None, data_fim=None) -> float:
    """MELHORIA ESCOLHIDA: quanto cada cliente gasta, em média.

    = receita total ÷ clientes únicos (só pedidos concluídos).
    Diferente do ticket médio (por pedido): um cliente pode ter vários pedidos.
    """
    clientes = clientes_unicos(df, categoria, data_inicio, data_fim)
    if clientes == 0:
        return 0.0
    return receita_total(df, categoria, data_inicio, data_fim) / clientes


def listar_categorias(df) -> list:
    """Categorias existentes no dado, em ordem alfabética (usado no filtro do painel)."""
    return sorted(df["categoria"].dropna().unique().tolist())
