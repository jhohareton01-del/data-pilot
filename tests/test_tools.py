# -*- coding: utf-8 -*-
"""
Testes das ferramentas (src/tools.py) e do fluxo de tool calling (src/chat.py).

Não chamam a internet: a resposta do modelo é simulada com unittest.mock.
Assim dá para testar mesmo em rede corporativa, e sem gastar o limite gratuito.
"""
import json
from unittest import mock

import pytest

from src import chat, metrics, tools
from src.cleaning import carregar_dados_limpos


@pytest.fixture(scope="module")
def df():
    # Usa o dado real limpo: o objetivo é comparar chat x painel com os números de verdade.
    return carregar_dados_limpos()


# ---------- chat x painel: mesmos números para os mesmos filtros ----------
@pytest.mark.parametrize("nome", [n for n in tools.FUNCOES if n != "receita_por_mes"])
@pytest.mark.parametrize("categoria", [None, "Todas", "Eletrônicos", "Móveis"])
def test_ferramenta_bate_com_metrica(df, nome, categoria):
    argumentos = json.dumps({"categoria": categoria} if categoria else {})
    resultado = tools.executar(nome, argumentos, df)
    direto = tools.FUNCOES[nome](df, categoria=categoria)  # o que o painel mostra
    assert resultado["resultado"] == pytest.approx(round(direto, 2))


def test_receita_por_mes_bate_com_painel(df):
    resultado = tools.executar("receita_por_mes", '{"categoria": "Utilidades"}', df)
    direto = metrics.receita_por_mes(df, categoria="Utilidades")
    assert [m["mes"] for m in resultado["resultado"]] == direto["mes"].tolist()
    assert sum(m["receita"] for m in resultado["resultado"]) == pytest.approx(direto["receita"].sum(), abs=0.1)


def test_receita_media_por_cliente_com_periodo(df):
    args = '{"data_inicio": "2025-01-01", "data_fim": "2025-03-31"}'
    resultado = tools.executar("receita_media_por_cliente", args, df)
    direto = metrics.receita_media_por_cliente(df, data_inicio="2025-01-01", data_fim="2025-03-31")
    assert resultado["resultado"] == pytest.approx(round(direto, 2))


# ---------- validação: pedidos inválidos do modelo não executam ----------
@pytest.mark.parametrize("nome, argumentos, trecho", [
    ("lucro_liquido", "{}", "não existe"),
    ("receita_total", "{quebrado", "JSON"),
    ("receita_total", '{"categoria": "Brinquedos"}', "Categoria"),
    ("receita_total", '{"data_inicio": "2025-01-01"}', "não aceitos"),  # data só na ferramenta nova
    ("receita_media_por_cliente", '{"data_inicio": "01/02/2025"}', "AAAA-MM-DD"),
    ("receita_media_por_cliente", '{"data_inicio": "2025-05-01", "data_fim": "2025-01-01"}', "posterior"),
])
def test_validacao_rejeita(df, nome, argumentos, trecho):
    resultado = tools.executar(nome, argumentos, df)
    assert "erro" in resultado and trecho in resultado["erro"]


def test_categoria_sem_acento_vira_nome_oficial(df):
    resultado = tools.executar("receita_total", '{"categoria": "eletronicos"}', df)
    assert resultado["filtros"] == {"categoria": "Eletrônicos"}


def test_montar_tools_formato(df):
    lista = tools.montar_tools(metrics.listar_categorias(df))
    assert {t["function"]["name"] for t in lista} == set(tools.FUNCOES)
    nova = next(t for t in lista if t["function"]["name"] == "receita_media_por_cliente")
    assert {"categoria", "data_inicio", "data_fim"} <= set(nova["function"]["parameters"]["properties"])


# ---------- fluxo completo com o modelo simulado ----------
def test_fluxo_tool_calling(df, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "chave-falsa")
    pedido_ferramenta = {"content": "", "tool_calls": [{
        "id": "call_1", "type": "function",
        "function": {"name": "receita_total", "arguments": '{"categoria": "Móveis"}'},
    }]}
    resposta_final = {"content": "A receita de Móveis foi R$ X."}

    with mock.patch("src.chat.chamar_api", side_effect=[pedido_ferramenta, resposta_final]) as api:
        texto, usadas = chat.responder_com_ferramentas("Faturamento de móveis?", df)

    assert texto == "A receita de Móveis foi R$ X."
    assert usadas[0]["nome"] == "receita_total"
    assert usadas[0]["resultado"]["resultado"] == pytest.approx(round(metrics.receita_total(df, "Móveis"), 2))
    # Na 2ª chamada, o modelo recebeu o resultado como mensagem role "tool".
    mensagens_2a = api.call_args_list[1].args[0]
    assert mensagens_2a[-1]["role"] == "tool" and mensagens_2a[-1]["tool_call_id"] == "call_1"


def test_reforco_quando_responde_numero_sem_ferramenta(df):
    inventada = {"content": "A receita foi R$ 1.000,00."}
    honesta = {"content": "Não sei responder."}
    with mock.patch("src.chat.chamar_api", side_effect=[inventada, honesta]) as api:
        texto, usadas = chat.responder_com_ferramentas("Qual a receita?", df)
    assert texto == "Não sei responder." and usadas == []
    assert chat.REGRA_NUMEROS in api.call_args_list[1].args[0][-1]["content"]
