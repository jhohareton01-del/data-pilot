# -*- coding: utf-8 -*-
"""
tools.py - Etapa 5: as métricas viram "ferramentas" que o modelo pode chamar.

Como funciona o tool calling:
1. Mandamos ao modelo a lista de ferramentas (nome, descrição, parâmetros).
2. O modelo NÃO calcula: ele só responde "quero chamar a ferramenta X com Y".
3. Nosso código valida o pedido e executa a função de src/metrics.py.
4. O resultado volta ao modelo, que apenas explica em português.

As descrições são a parte mais importante: é lendo elas que o modelo decide
qual ferramenta usar. Por isso usam as palavras que um usuário usaria.
"""
import json
from datetime import datetime

from src import metrics

# ---------------------------------------------------------------------------
# Dicionário nome -> função. É ele que liga o nome pedido pelo modelo ao código.
# ---------------------------------------------------------------------------
FUNCOES = {
    "receita_total": metrics.receita_total,
    "total_pedidos": metrics.total_pedidos,
    "ticket_medio": metrics.ticket_medio,
    "clientes_unicos": metrics.clientes_unicos,
    "taxa_cancelamento": metrics.taxa_cancelamento,
    "receita_por_mes": metrics.receita_por_mes,
    "receita_media_por_cliente": metrics.receita_media_por_cliente,
}

# Unidade de cada resultado, para o modelo formatar certo (R$, %, quantidade).
UNIDADES = {
    "receita_total": "reais",
    "total_pedidos": "pedidos",
    "ticket_medio": "reais",
    "clientes_unicos": "clientes",
    "taxa_cancelamento": "percentual (0 a 100)",
    "receita_por_mes": "reais por mês",
    "receita_media_por_cliente": "reais",
}

# Descrições em português, com sinônimos que aparecem em perguntas reais.
DESCRICOES = {
    "receita_total": (
        "Receita total, faturamento ou valor total vendido pela loja "
        "(soma de quantidade x preço dos pedidos concluídos). Use para "
        "'quanto vendemos', 'quanto faturamos', 'total de vendas em reais'."
    ),
    "total_pedidos": (
        "Quantidade de pedidos (vendas) concluídos. Use para 'quantos pedidos', "
        "'quantas vendas', 'número de compras'."
    ),
    "ticket_medio": (
        "Ticket médio: valor médio de cada PEDIDO (receita ÷ número de pedidos). "
        "Use para 'valor médio por pedido', 'quanto vale uma venda em média', "
        "'ticket médio'. Não é a média por cliente."
    ),
    "clientes_unicos": (
        "Quantidade de clientes diferentes que compraram (com pedido concluído). "
        "Use para 'quantos clientes', 'quantos compradores', 'base de clientes'."
    ),
    "taxa_cancelamento": (
        "Taxa de cancelamento: percentual de pedidos cancelados sobre todos os "
        "pedidos. Use para 'cancelamentos', 'quantos cancelam', "
        "'percentual de pedidos cancelados'."
    ),
    "receita_por_mes": (
        "Receita (faturamento) mês a mês dos pedidos concluídos. Use para "
        "'evolução das vendas', 'qual o melhor mês', 'faturamento mensal', "
        "'vendas por mês', 'em que mês vendemos mais/menos'."
    ),
    "receita_media_por_cliente": (
        "Receita média por cliente: quanto cada CLIENTE gasta em média no "
        "período (receita total ÷ clientes únicos, pedidos concluídos). Use para "
        "'média por cliente', 'quanto cada cliente gasta', 'gasto médio por "
        "cliente', 'valor médio por comprador'. Diferente do ticket médio, que é "
        "por pedido. Aceita filtro de período."
    ),
}

# Ferramentas que aceitam período (pedido do desafio: só a ferramenta nova).
FERRAMENTAS_COM_DATA = {"receita_media_por_cliente"}

FORMATO_DATA = "%Y-%m-%d"


def montar_tools(categorias):
    """Monta a lista de ferramentas no formato da API (JSON Schema).

    As categorias reais entram como "enum": o modelo vê exatamente quais
    valores existem e erra menos ao escrevê-las.
    """
    tools = []
    for nome, descricao in DESCRICOES.items():
        propriedades = {
            "categoria": {
                "type": "string",
                "enum": ["Todas"] + list(categorias),
                "description": "Categoria de produto. Omita ou use 'Todas' para a loja inteira.",
            }
        }
        if nome in FERRAMENTAS_COM_DATA:
            propriedades["data_inicio"] = {
                "type": "string",
                "description": "Data inicial do período, formato AAAA-MM-DD (inclusive).",
            }
            propriedades["data_fim"] = {
                "type": "string",
                "description": "Data final do período, formato AAAA-MM-DD (inclusive).",
            }
        tools.append({
            "type": "function",
            "function": {
                "name": nome,
                "description": descricao,
                "parameters": {
                    "type": "object",
                    "properties": propriedades,
                    "required": [],  # todos os filtros são opcionais
                },
            },
        })
    return tools


class ErroFerramenta(Exception):
    """Pedido inválido do modelo (ferramenta inexistente ou argumento errado)."""


def validar(nome, argumentos_texto, categorias):
    """Confere o pedido do modelo ANTES de executar. Devolve os argumentos limpos.

    Não confiamos cegamente no modelo: ele pode inventar uma ferramenta,
    mandar um JSON quebrado, uma categoria inexistente ou uma data inválida.
    """
    if nome not in FUNCOES:
        raise ErroFerramenta(f"Ferramenta '{nome}' não existe. "
                             f"Disponíveis: {', '.join(FUNCOES)}.")

    # Os argumentos chegam como texto JSON (ex.: '{"categoria": "Móveis"}').
    try:
        argumentos = json.loads(argumentos_texto) if argumentos_texto else {}
    except json.JSONDecodeError:
        raise ErroFerramenta("Argumentos não estão em JSON válido.")
    if not isinstance(argumentos, dict):
        raise ErroFerramenta("Argumentos devem ser um objeto JSON.")

    permitidos = {"categoria"}
    if nome in FERRAMENTAS_COM_DATA:
        permitidos |= {"data_inicio", "data_fim"}
    extras = set(argumentos) - permitidos
    if extras:
        raise ErroFerramenta(f"Parâmetros não aceitos por {nome}: {', '.join(sorted(extras))}.")

    limpos = {}

    categoria = argumentos.get("categoria")
    if categoria not in (None, "", "Todas"):
        # Comparação sem acento/maiúscula, a mesma usada em metrics.py.
        mapa = {metrics.normalizar_texto(c): c for c in categorias}
        chave = metrics.normalizar_texto(categoria)
        if chave not in mapa:
            raise ErroFerramenta(f"Categoria '{categoria}' não existe. "
                                 f"Opções: {', '.join(categorias)}.")
        limpos["categoria"] = mapa[chave]  # usa o nome oficial

    for campo in ("data_inicio", "data_fim"):
        valor = argumentos.get(campo)
        if valor in (None, ""):
            continue
        try:
            datetime.strptime(str(valor), FORMATO_DATA)
        except ValueError:
            raise ErroFerramenta(f"{campo} '{valor}' inválida. Use AAAA-MM-DD.")
        limpos[campo] = str(valor)

    if limpos.get("data_inicio") and limpos.get("data_fim") \
            and limpos["data_inicio"] > limpos["data_fim"]:
        raise ErroFerramenta("data_inicio é posterior a data_fim.")

    return limpos


def executar(nome, argumentos_texto, df):
    """Valida e executa a ferramenta. Sempre devolve um dict (vira JSON para o modelo).

    Em caso de erro, devolvemos {"erro": ...} em vez de quebrar: o modelo lê a
    mensagem e pode explicar ao usuário ou tentar de novo com outro argumento.
    """
    categorias = metrics.listar_categorias(df)
    try:
        argumentos = validar(nome, argumentos_texto, categorias)
    except ErroFerramenta as erro:
        return {"ferramenta": nome, "erro": str(erro)}

    valor = FUNCOES[nome](df, **argumentos)

    # DataFrame não vira JSON direto: convertemos para lista de dicionários.
    if nome == "receita_por_mes":
        valor = [{"mes": linha["mes"], "receita": round(float(linha["receita"]), 2)}
                 for _, linha in valor.iterrows()]
    else:
        valor = round(float(valor), 2) if isinstance(valor, float) else int(valor)

    return {
        "ferramenta": nome,
        "filtros": argumentos or "nenhum (loja inteira, todo o período)",
        "unidade": UNIDADES[nome],
        "resultado": valor,
    }
