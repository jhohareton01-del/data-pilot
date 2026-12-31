# -*- coding: utf-8 -*-
"""
app.py - Interface do Data Pilot (Streamlit).

Para rodar (a partir da raiz do projeto):
    streamlit run app.py

Esta camada só MOSTRA. Todo número vem de src/metrics.py, as mesmas funções
que o chat usa. Assim painel e chat sempre concordam.
"""
import plotly.express as px
import streamlit as st

from src import metrics
from src.chat import ErroChat, responder_com_ferramentas
from src.cleaning import ARQUIVO_LIMPO, carregar_dados_limpos

st.set_page_config(page_title="Data Pilot", page_icon="📊", layout="wide")


# ---------------------------------------------------------------------------
# Carregamento do dado
# ---------------------------------------------------------------------------
# st.cache_data guarda o resultado na memória: o Streamlit reexecuta o script
# inteiro a cada clique, e sem o cache o CSV seria lido do disco toda vez.
@st.cache_data
def carregar():
    return carregar_dados_limpos()


# ---------------------------------------------------------------------------
# Formatação no padrão brasileiro (R$ 1.234,56)
# ---------------------------------------------------------------------------
def formatar_reais(valor: float) -> str:
    # Formata no padrão americano (1,234.56) e troca os separadores.
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def formatar_inteiro(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


# ---------------------------------------------------------------------------
# Página: Painel
# ---------------------------------------------------------------------------
def pagina_painel(df):
    st.title("📊 Painel de vendas")
    st.caption("Considera apenas pedidos concluídos.")

    opcoes = ["Todas"] + metrics.listar_categorias(df)
    categoria = st.selectbox("Categoria", opcoes)

    # Cards: cada um chama a função de métrica correspondente.
    # Grade 2x2 (em vez de 4 lado a lado) para o valor não ser cortado em telas menores.
    linha1 = st.columns(2)
    linha2 = st.columns(2)
    linha1[0].metric("Receita total", formatar_reais(metrics.receita_total(df, categoria)))
    linha1[1].metric("Pedidos", formatar_inteiro(metrics.total_pedidos(df, categoria)))
    linha2[0].metric("Ticket médio", formatar_reais(metrics.ticket_medio(df, categoria)))
    linha2[1].metric("Receita média por cliente",
                     formatar_reais(metrics.receita_media_por_cliente(df, categoria)))

    # Gráfico de receita mensal.
    por_mes = metrics.receita_por_mes(df, categoria)
    if por_mes.empty:
        st.info("Nenhum pedido concluído para este filtro.")
        return

    fig = px.bar(
        por_mes, x="mes", y="receita",
        title=f"Receita mensal — {categoria}",
        labels={"mes": "Mês", "receita": "Receita (R$)"},
        text_auto=".3s",
    )
    fig.update_layout(separators=",.")  # vírgula decimal e ponto de milhar no gráfico
    st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Página: Conversa com os dados (Etapas 4 e 5)
# ---------------------------------------------------------------------------
def escrever(texto: str):
    # No markdown do Streamlit, "$...$" vira fórmula matemática.
    # Escapamos o "$" para "R$ 1.000 e R$ 2.000" aparecer como texto normal.
    st.markdown(texto.replace("$", r"\$"))


def mostrar_ferramentas(usadas):
    """Expander de depuração: mostra o que o modelo pediu e o que o Python devolveu."""
    for item in usadas:
        with st.expander(f"Ferramenta usada: {item['nome']}"):
            st.write("Argumentos enviados pelo modelo:")
            st.code(item["argumentos"], language="json")
            st.write("Resultado calculado pelo Python:")
            st.json(item["resultado"])


def pagina_chat(df):
    st.title("💬 Conversa com os dados")
    st.caption("O modelo escolhe uma ferramenta, o Python calcula e o modelo explica. "
               "Exemplos: \"Qual o faturamento de Móveis?\", "
               "\"Quanto cada cliente gasta em média?\", \"Qual a taxa de cancelamento?\"")

    # st.session_state guarda o histórico entre os cliques
    # (o Streamlit reexecuta o script inteiro a cada interação).
    if "historico" not in st.session_state:
        st.session_state.historico = []

    if st.sidebar.button("Limpar conversa"):
        st.session_state.historico = []

    for msg in st.session_state.historico:
        with st.chat_message(msg["role"]):
            escrever(msg["content"])
            mostrar_ferramentas(msg.get("ferramentas", []))

    pergunta = st.chat_input("Pergunte sobre as vendas...")
    if not pergunta:
        return

    with st.chat_message("user"):
        escrever(pergunta)

    with st.chat_message("assistant"):
        with st.spinner("Consultando os dados..."):
            try:
                # Para o modelo vai só o texto do histórico (sem a lista de ferramentas).
                historico_api = [{"role": m["role"], "content": m["content"]}
                                 for m in st.session_state.historico]
                resposta, usadas = responder_com_ferramentas(pergunta, df, historico_api)
            except ErroChat as erro:
                # Erro não entra no histórico, para não confundir o modelo depois.
                st.warning(str(erro))
                return
        escrever(resposta)
        mostrar_ferramentas(usadas)

    st.session_state.historico.append({"role": "user", "content": pergunta})
    st.session_state.historico.append({"role": "assistant", "content": resposta,
                                       "ferramentas": usadas})


# ---------------------------------------------------------------------------
# Programa principal
# ---------------------------------------------------------------------------
def main():
    if not ARQUIVO_LIMPO.exists():
        st.error("Arquivo data/sales_clean.csv não encontrado. "
                 "Rode antes no terminal: python -m src.cleaning")
        st.stop()

    df = carregar()

    st.sidebar.title("Data Pilot")
    pagina = st.sidebar.radio("Menu", ["Painel", "Conversa com os dados"])

    if pagina == "Painel":
        pagina_painel(df)
    else:
        pagina_chat(df)


main()
