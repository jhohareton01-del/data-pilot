# -*- coding: utf-8 -*-
"""
cleaning.py - Etapa 1: prepara o dado de vendas.

Lê data/sales.csv (cru), limpa e salva data/sales_clean.csv.
Também oferece carregar_dados_limpos(), usada pelo painel e pelo chat.

Para rodar (a partir da raiz do projeto):
    python -m src.cleaning
"""
import unicodedata
from pathlib import Path

import pandas as pd

# Caminhos montados a partir da localização deste arquivo, e não da pasta
# de onde o comando foi executado. Assim funciona no terminal, no Spyder e no Streamlit.
PASTA_PROJETO = Path(__file__).resolve().parent.parent
ARQUIVO_CRU = PASTA_PROJETO / "data" / "sales.csv"
ARQUIVO_LIMPO = PASTA_PROJETO / "data" / "sales_clean.csv"


def remover_acentos(texto: str) -> str:
    """Remove acentos: 'Concluído' -> 'Concluido'.

    O NFKD separa a letra do acento ('í' vira 'i' + '´'); depois descartamos
    os acentos (caracteres "combining"). Usa só a biblioteca padrão.
    """
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normalizado if not unicodedata.combining(c))


def padronizar_status(serie: pd.Series) -> pd.Series:
    """strip + minúsculas + sem acento. 'CONCLUIDO', ' Concluído ' -> 'concluido'."""
    return serie.astype(str).str.strip().str.lower().map(remover_acentos)


def limpar(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica todas as regras de limpeza e devolve um DataFrame novo."""
    df = df.copy()  # não altera o DataFrame original de quem chamou

    # 1) Datas: no arquivo estão como texto "dd/mm/aaaa" (ex.: 05/07/2025).
    # Informar o formato evita que o pandas confunda dia com mês.
    # errors="coerce" transforma data inválida em NaT (nulo) em vez de quebrar.
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y", errors="coerce")

    # 2) Status: o arquivo mistura "concluido", "CONCLUIDO", "Concluido" etc.
    df["status"] = padronizar_status(df["status"])

    # 3) Duplicados: o critério é o pedido_id, porque cada pedido tem um ID único.
    # Uma mesma venda lançada duas vezes (mesmo se mudar um espaço ou a caixa
    # do texto) é pego aqui; drop_duplicates() simples só pegaria linhas 100% iguais.
    # keep="first" mantém a primeira ocorrência.
    df = df.drop_duplicates(subset="pedido_id", keep="first")

    # 4) Receita da linha = quantidade x preço unitário.
    df["receita"] = df["quantidade"] * df["preco_unitario"]

    return df


def salvar_limpo(df: pd.DataFrame, caminho: Path = ARQUIVO_LIMPO) -> None:
    """Salva no padrão brasileiro (sep=';' e decimal=','), que abre direto no Excel.

    date_format garante datas como AAAA-MM-DD, formato sem ambiguidade.
    utf-8-sig adiciona um marcador que faz o Excel exibir os acentos corretamente.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(caminho, sep=";", decimal=",", index=False,
              date_format="%Y-%m-%d", encoding="utf-8-sig")


def carregar_dados_limpos(caminho: Path = ARQUIVO_LIMPO) -> pd.DataFrame:
    """Lê o arquivo limpo com os mesmos sep/decimal usados para salvar."""
    return pd.read_csv(caminho, sep=";", decimal=",", parse_dates=["data"],
                       encoding="utf-8-sig")


def main() -> None:
    # O arquivo cru usa ';' como separador e '.' como decimal (ex.: 369.70).
    bruto = pd.read_csv(ARQUIVO_CRU, sep=";", encoding="utf-8")
    limpo = limpar(bruto)
    salvar_limpo(limpo)

    # Resumo para conferência manual.
    print(f"Linhas lidas:      {len(bruto)}")
    print(f"Linhas após limpeza: {len(limpo)} "
          f"({len(bruto) - len(limpo)} duplicadas removidas)")
    print(f"Datas inválidas (NaT): {limpo['data'].isna().sum()}")
    print("Status após padronização:")
    print(limpo["status"].value_counts().to_string())
    print(f"\n[Sucesso] Arquivo salvo em {ARQUIVO_LIMPO.relative_to(PASTA_PROJETO)}")


if __name__ == "__main__":
    main()
