# -*- coding: utf-8 -*-
"""
Testes das métricas com um DataFrame pequeno, montado à mão.

Pedidos usados (receita = quantidade x preço):
  P1  2025-01-10  Acessórios  CLI-1  2 x 10  = 20   concluido
  P2  2025-01-20  Móveis      CLI-2  1 x 50  = 50   concluido
  P3  2025-02-05  Acessórios  CLI-1  3 x 10  = 30   concluido
  P4  2025-02-15  Acessórios  CLI-3  1 x 100 = 100  cancelado

Contas feitas à mão (só concluídos: P1, P2, P3):
  receita total = 20 + 50 + 30 = 100
  pedidos = 3 | clientes únicos = 2 (CLI-1, CLI-2)
  ticket médio = 100 / 3 = 33,33
  receita média por cliente = 100 / 2 = 50
  taxa de cancelamento = 1 cancelado / 4 pedidos = 25%

Para rodar: python -m pytest
"""
import pandas as pd
import pytest

from src import metrics


@pytest.fixture
def df():
    dados = pd.DataFrame({
        "pedido_id": ["P1", "P2", "P3", "P4"],
        "data": pd.to_datetime(["2025-01-10", "2025-01-20", "2025-02-05", "2025-02-15"]),
        "categoria": ["Acessórios", "Móveis", "Acessórios", "Acessórios"],
        "cliente_id": ["CLI-1", "CLI-2", "CLI-1", "CLI-3"],
        "quantidade": [2, 1, 3, 1],
        "preco_unitario": [10.0, 50.0, 10.0, 100.0],
        "status": ["concluido", "concluido", "concluido", "cancelado"],
    })
    dados["receita"] = dados["quantidade"] * dados["preco_unitario"]
    return dados


# ---------- sem filtro ----------
def test_receita_total_ignora_cancelados(df):
    assert metrics.receita_total(df) == 100  # o P4 (100, cancelado) não entra


def test_total_pedidos(df):
    assert metrics.total_pedidos(df) == 3


def test_ticket_medio(df):
    assert metrics.ticket_medio(df) == pytest.approx(100 / 3)


def test_clientes_unicos(df):
    assert metrics.clientes_unicos(df) == 2  # CLI-3 só tem pedido cancelado


def test_taxa_cancelamento_usa_todos_os_pedidos(df):
    assert metrics.taxa_cancelamento(df) == pytest.approx(25.0)


def test_receita_por_mes(df):
    resultado = metrics.receita_por_mes(df)
    assert resultado["mes"].tolist() == ["2025-01", "2025-02"]
    assert resultado["receita"].tolist() == [70, 30]  # jan: 20+50 | fev: 30


def test_receita_media_por_cliente(df):
    assert metrics.receita_media_por_cliente(df) == pytest.approx(50.0)


# ---------- com filtros ----------
def test_filtro_categoria(df):
    assert metrics.receita_total(df, categoria="Acessórios") == 50  # P1 + P3
    assert metrics.clientes_unicos(df, categoria="Acessórios") == 1
    assert metrics.taxa_cancelamento(df, categoria="Acessórios") == pytest.approx(100 / 3)


def test_filtro_categoria_ignora_acento_e_maiusculas(df):
    assert metrics.receita_total(df, categoria="acessorios") == 50
    assert metrics.receita_total(df, categoria="MÓVEIS") == 50


def test_categoria_todas_nao_filtra(df):
    assert metrics.receita_total(df, categoria="Todas") == 100


def test_receita_media_por_cliente_com_datas(df):
    # Só fevereiro: P3 (30, CLI-1) -> 30 / 1 cliente
    valor = metrics.receita_media_por_cliente(df, data_inicio="2025-02-01", data_fim="2025-02-28")
    assert valor == pytest.approx(30.0)


def test_data_fim_inclui_o_proprio_dia(df):
    assert metrics.receita_total(df, data_fim="2025-01-10") == 20  # só P1


def test_filtro_sem_resultado_devolve_zero(df):
    assert metrics.receita_total(df, categoria="Inexistente") == 0
    assert metrics.ticket_medio(df, categoria="Inexistente") == 0
    assert metrics.receita_media_por_cliente(df, categoria="Inexistente") == 0
    assert metrics.taxa_cancelamento(df, categoria="Inexistente") == 0
