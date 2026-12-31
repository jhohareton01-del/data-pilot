# -*- coding: utf-8 -*-
"""
testar_ferramentas.py - Faz a MESMA pergunta de 3 formas e mostra qual
ferramenta o modelo escolheu em cada uma.

Serve para ver como a descrição das ferramentas (em src/tools.py) influencia
a escolha. Experimente: apague "quanto cada cliente gasta" da descrição de
receita_media_por_cliente e rode de novo.

Para rodar (a partir da raiz do projeto):
    python scripts/testar_ferramentas.py
"""
import sys
from pathlib import Path

# Coloca a raiz do projeto no caminho de importação, para achar o pacote "src"
# mesmo rodando o arquivo direto de dentro da pasta scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import metrics  # noqa: E402
from src.chat import ErroChat, responder_com_ferramentas  # noqa: E402
from src.cleaning import carregar_dados_limpos  # noqa: E402

FERRAMENTA_ESPERADA = "receita_media_por_cliente"

PERGUNTAS = [
    "Qual a receita média por cliente?",
    "Quanto cada cliente gasta, em média, na loja?",
    "Em média, quanto dinheiro um comprador deixa com a gente?",
]


def main():
    df = carregar_dados_limpos()
    esperado = metrics.receita_media_por_cliente(df)
    print(f"Ferramenta esperada: {FERRAMENTA_ESPERADA}")
    print(f"Valor calculado direto pelo Python: {esperado:.2f}\n")

    acertos = 0
    for i, pergunta in enumerate(PERGUNTAS, start=1):
        print(f"[{i}] {pergunta}")
        try:
            resposta, usadas = responder_com_ferramentas(pergunta, df)
        except ErroChat as erro:
            print(f"    Falha: {erro}\n")
            continue

        nomes = [u["nome"] for u in usadas] or ["(nenhuma)"]
        print(f"    Ferramenta escolhida: {', '.join(nomes)}")
        for u in usadas:
            print(f"    Argumentos: {u['argumentos']} -> resultado: {u['resultado'].get('resultado', u['resultado'])}")
        print(f"    Resposta: {resposta}\n")
        if FERRAMENTA_ESPERADA in nomes:
            acertos += 1

    print(f"Escolheu a ferramenta esperada em {acertos} de {len(PERGUNTAS)} perguntas.")


if __name__ == "__main__":
    main()
