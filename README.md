# Data Pilot

Painel de vendas em Python (Streamlit) com um chat em português, no qual um agente de IA responde perguntas sobre as vendas usando métricas calculadas pelo próprio código.

**Regra central: o Python calcula, a IA só explica.** O modelo nunca calcula nem inventa números. Ele escolhe uma ferramenta (uma função Python), o código executa, e o modelo explica o resultado. Não há framework de agentes: a comunicação com o modelo é feita com `requests` direto na API do OpenRouter.

## O que o projeto faz

- **Painel:** cards com receita total, pedidos, ticket médio e receita média por cliente, filtro por categoria e gráfico de receita mensal (Plotly).
- **Conversa com os dados:** chat em que você pergunta, por exemplo, "Quanto cada cliente de Móveis gasta em média?". O modelo chama a ferramenta certa, e o chat mostra qual ferramenta foi usada, com os argumentos e o resultado.
- **Mesmos números nos dois lugares:** o painel e o chat usam as mesmas funções de `src/metrics.py`, e há testes automatizados que conferem isso.

## De onde vêm os dados

O arquivo `data/sales.csv` é a planilha de vendas de uma loja fornecida no curso. Ela tem 500 pedidos de 2025 (01/01 a 31/12), com as colunas:

`pedido_id; data; produto; categoria; cliente_id; cidade; canal; quantidade; preco_unitario; status`

A limpeza (`src/cleaning.py`) faz o seguinte:

- converte a `data` (formato `dd/mm/aaaa`) para data;
- padroniza o `status`: `CONCLUIDO`, `Concluido` e `concluído` viram `concluido`;
- remove pedidos duplicados pelo `pedido_id`;
- cria a coluna `receita = quantidade × preco_unitario`.

O resultado é salvo em `data/sales_clean.csv` (separador `;` e decimal `,`). Depois da limpeza ficam 295 pedidos concluídos e 205 cancelados, sem duplicados.

Todas as métricas consideram **apenas pedidos concluídos**. A exceção é a taxa de cancelamento, que usa todos os pedidos.

## Como instalar e rodar

Pré-requisito: Python 3.10 ou mais novo.

```bash
# 1. Criar e ativar um ambiente virtual
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac

# 2. Instalar as dependências
pip install -r requirements.txt

# 3. Configurar a chave do OpenRouter
copy .env.example .env          # Windows  (Linux/Mac: cp .env.example .env)
# Abra o .env e troque "sua_chave_aqui" pela sua chave (https://openrouter.ai/keys)

# 4. Gerar o arquivo limpo
python -m src.cleaning

# 5. Abrir o app
streamlit run app.py
```

Outros comandos:

```bash
python -m pytest -v                    # testes automatizados (não precisam de internet)
python -m src.chat "Diga olá"          # testa só a conexão com o OpenRouter
python scripts/testar_ferramentas.py   # mesma pergunta de 3 formas: qual ferramenta o modelo escolhe?
```

O `.env` contém a sua chave e **nunca** deve ser enviado ao GitHub. Ele já está no `.gitignore`.

## Ferramentas que o modelo pode chamar

| Nome | O que faz | Parâmetros (todos opcionais) |
|---|---|---|
| `receita_total` | Receita (faturamento) total dos pedidos concluídos | `categoria` |
| `total_pedidos` | Quantidade de pedidos concluídos | `categoria` |
| `ticket_medio` | Valor médio por pedido (receita ÷ pedidos) | `categoria` |
| `clientes_unicos` | Quantidade de clientes diferentes que compraram | `categoria` |
| `taxa_cancelamento` | % de pedidos cancelados sobre todos os pedidos | `categoria` |
| `receita_por_mes` | Receita mês a mês | `categoria` |
| `receita_media_por_cliente` | Quanto cada cliente gasta em média (receita ÷ clientes únicos) | `categoria`, `data_inicio`, `data_fim` (AAAA-MM-DD) |

Em `categoria`, omitir o valor ou usar "Todas" significa a loja inteira. Antes de executar qualquer ferramenta, o código valida o nome, o JSON dos argumentos, se a categoria existe e o formato das datas. Se algo estiver errado, o modelo recebe uma mensagem de erro em vez de um número.

Fluxo de uma pergunta:

```
pergunta → modelo (com a lista de ferramentas) → pede "receita_total(categoria=Móveis)"
        → Python valida e executa metrics.receita_total → resultado volta como mensagem "tool"
        → modelo redige a resposta usando só esse número
```

## Melhoria escolhida: receita média por cliente

É a receita total dividida pelo número de clientes únicos, considerando só pedidos concluídos.

**Por quê:** o ticket médio diz quanto vale um *pedido*, mas não quanto vale um *cliente*. Como um mesmo cliente pode fazer vários pedidos, a receita média por cliente mostra o valor da base de clientes e ajuda em decisões como quanto investir para conquistar ou manter um cliente. Nos dados completos, o ticket médio é R$ 2.214,97 e a receita média por cliente é R$ 6.951,24: cada cliente fez, em média, cerca de 3 pedidos.

A melhoria aparece em quatro lugares:

- a função `receita_media_por_cliente` em `src/metrics.py`;
- um card no painel;
- uma ferramenta no chat, a única que também aceita período;
- testes em `tests/test_metrics.py` e `tests/test_tools.py`.

## Estrutura de pastas

```
data-pilot/
├── app.py                      # interface Streamlit (Painel + Conversa com os dados)
├── data/
│   ├── sales.csv               # dado cru do curso
│   └── sales_clean.csv         # gerado por python -m src.cleaning
├── docs/
│   ├── painel.png              # print do painel
│   └── chat.png                # print do chat
├── scripts/
│   └── testar_ferramentas.py   # testa como a descrição influencia a escolha da ferramenta
├── src/
│   ├── __init__.py
│   ├── cleaning.py             # limpeza e leitura do dado
│   ├── metrics.py              # uma função por métrica (o Python calcula)
│   ├── tools.py                # descrição, validação e execução das ferramentas
│   └── chat.py                 # comunicação com o OpenRouter e fluxo de tool calling
├── tests/
│   ├── test_metrics.py         # métricas com DataFrame montado à mão
│   └── test_tools.py           # ferramentas, validação e fluxo com modelo simulado
├── .env.example                # modelo do .env (sem a chave)
├── .gitignore
├── pytest.ini
├── requirements.txt
└── README.md
```

## Prints

### Painel
![Painel](docs/painel.png)

### Conversa com os dados
![Chat](docs/chat.png)

## Avisos

- **Limite do modelo gratuito:** o modelo `openrouter/free` tem limite de requisições e às vezes falha ou demora. O app tenta de novo uma vez e, se não conseguir, mostra uma mensagem amigável. Basta aguardar e perguntar outra vez.
- **Troca de modelo:** o modelo é configurado em `OPENROUTER_MODEL` no `.env`. Se você trocar, confira na página do modelo no OpenRouter se ele **suporta tool calling** ("tools"). Sem isso, o chat não consegue consultar os dados e vai responder que não sabe.
- **Rede corporativa:** algumas redes de empresa bloqueiam o `openrouter.ai`. O painel e os testes funcionam normalmente, mas o chat precisa de uma rede com acesso ao OpenRouter.
