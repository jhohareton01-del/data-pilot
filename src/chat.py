# -*- coding: utf-8 -*-
"""
chat.py - Etapa 4: conversa com o modelo de IA pelo OpenRouter.

Usamos "requests" (e não um framework de agentes) para que cada passo fique
visível: montamos o JSON, enviamos por HTTP e lemos a resposta.

Para testar a conexão pelo terminal:
    python -m src.chat "Olá, você está funcionando?"
"""
import json
import os
import sys
import time

import requests
from dotenv import load_dotenv

from src.cleaning import PASTA_PROJETO
from src.metrics import listar_categorias
from src.tools import executar, montar_tools

# Lê o arquivo .env da raiz do projeto e coloca as variáveis em os.environ.
# A chave fica só no .env (que está no .gitignore), nunca no código.
load_dotenv(PASTA_PROJETO / ".env")

URL_API = "https://openrouter.ai/api/v1/chat/completions"
MODELO_PADRAO = "openrouter/free"
TIMEOUT_SEGUNDOS = 60      # modelos gratuitos podem demorar para responder
MAX_TENTATIVAS = 2         # o modelo gratuito falha às vezes; tentamos de novo uma vez
ESPERA_ENTRE_TENTATIVAS = 3  # segundos


class ErroChat(Exception):
    """Erro com mensagem amigável, em português, pronta para mostrar ao usuário."""


def obter_config():
    """Devolve (chave, modelo). Lê na hora para pegar mudanças no .env."""
    chave = os.getenv("OPENROUTER_API_KEY", "").strip()
    modelo = os.getenv("OPENROUTER_MODEL", "").strip() or MODELO_PADRAO
    if not chave or chave == "sua_chave_aqui":
        raise ErroChat("Chave do OpenRouter não configurada. Copie o arquivo "
                       ".env.example para .env e preencha OPENROUTER_API_KEY.")
    return chave, modelo


def chamar_api(mensagens, tools=None):
    """Envia a conversa ao OpenRouter e devolve a mensagem do modelo (um dict).

    - mensagens: lista no formato [{"role": "user", "content": "..."}]
    - tools: lista de ferramentas (usada na Etapa 5); None = sem ferramentas

    Faz até MAX_TENTATIVAS para falhas temporárias (limite de uso, timeout,
    servidor fora, resposta vazia). Erros definitivos (chave inválida) não
    são repetidos, porque tentar de novo não resolveria.
    """
    chave, modelo = obter_config()

    cabecalhos = {
        # A chave vai só no cabeçalho da requisição; nunca é impressa nem salva.
        "Authorization": f"Bearer {chave}",
        "Content-Type": "application/json",
        "X-Title": "Data Pilot",  # nome do app no painel do OpenRouter (opcional)
    }
    corpo = {"model": modelo, "messages": mensagens}
    if tools:
        corpo["tools"] = tools

    ultimo_erro = "Erro desconhecido."
    for tentativa in range(1, MAX_TENTATIVAS + 1):
        try:
            resposta = requests.post(URL_API, headers=cabecalhos, json=corpo,
                                     timeout=TIMEOUT_SEGUNDOS)
        except requests.Timeout:
            ultimo_erro = "O modelo demorou demais para responder (timeout)."
        except requests.ConnectionError:
            ultimo_erro = ("Não foi possível conectar ao OpenRouter. Verifique a "
                           "internet; redes corporativas podem bloquear o acesso.")
        else:
            status = resposta.status_code
            if status == 401:
                raise ErroChat("Chave do OpenRouter inválida ou expirada. "
                               "Gere outra e atualize o .env.")
            if status == 402:
                raise ErroChat("Sem créditos para este modelo. Use um modelo "
                               "gratuito (ex.: openrouter/free).")
            if status == 429:
                ultimo_erro = ("Limite de uso do modelo gratuito atingido. "
                               "Aguarde alguns minutos e tente de novo.")
            elif status >= 500:
                ultimo_erro = f"O OpenRouter está instável no momento (erro {status})."
            elif status != 200:
                raise ErroChat(f"O OpenRouter recusou a requisição (erro {status}): "
                               f"{_extrair_mensagem_erro(resposta)}")
            else:
                mensagem = _extrair_mensagem(resposta)
                if mensagem is not None:
                    return mensagem
                ultimo_erro = "O modelo devolveu uma resposta vazia."

        if tentativa < MAX_TENTATIVAS:
            time.sleep(ESPERA_ENTRE_TENTATIVAS)

    raise ErroChat(f"{ultimo_erro} (tentei {MAX_TENTATIVAS} vezes)")


def _extrair_mensagem(resposta):
    """Pega choices[0].message. Devolve None se a resposta vier vazia ou com erro."""
    try:
        dados = resposta.json()
    except ValueError:
        return None
    # O OpenRouter às vezes responde 200 com um campo "error" dentro.
    if "error" in dados or not dados.get("choices"):
        return None
    mensagem = dados["choices"][0].get("message") or {}
    # Resposta útil = tem texto OU pediu para usar ferramenta.
    if (mensagem.get("content") or "").strip() or mensagem.get("tool_calls"):
        return mensagem
    return None


def _extrair_mensagem_erro(resposta):
    try:
        return resposta.json().get("error", {}).get("message", resposta.text[:200])
    except ValueError:
        return resposta.text[:200]


# ---------------------------------------------------------------------------
# Versão simples (Etapa 4): só pergunta e resposta, para validar a conexão.
# ---------------------------------------------------------------------------
def perguntar_simples(pergunta: str, historico=None) -> str:
    mensagens = list(historico or []) + [{"role": "user", "content": pergunta}]
    mensagem = chamar_api(mensagens)
    return mensagem.get("content", "").strip()


# ---------------------------------------------------------------------------
# Versão com ferramentas (Etapa 5): o modelo escolhe, o Python calcula.
# ---------------------------------------------------------------------------
REGRA_NUMEROS = ("Responda apenas com números retornados pelas ferramentas. "
                 "Se não houver ferramenta adequada, diga que não sabe.")

# Limite de rodadas modelo -> ferramenta -> modelo, para nunca entrar em loop infinito.
MAX_RODADAS_FERRAMENTAS = 4


def montar_system_prompt(df) -> str:
    """Instruções fixas do assistente. Passamos o período e as categorias
    (informações descritivas, não métricas) para o modelo montar bons filtros."""
    inicio = df["data"].min().strftime("%Y-%m-%d")
    fim = df["data"].max().strftime("%Y-%m-%d")
    return (
        "Você é o Data Pilot, assistente de análise de vendas de uma loja. "
        "Responda sempre em português do Brasil, de forma curta e clara.\n"
        "Regras:\n"
        "1. Você NUNCA calcula nem estima números. Para qualquer número, chame "
        "uma ferramenta e use exatamente o resultado dela.\n"
        f"2. {REGRA_NUMEROS}\n"
        "3. Formate dinheiro como R$ 1.234,56 e percentuais como 12,3%.\n"
        "4. Diga quais filtros foram usados (categoria/período).\n"
        "5. Se uma ferramenta devolver 'erro', explique o problema ao usuário.\n"
        f"Os dados vão de {inicio} a {fim}. "
        f"Categorias: {', '.join(listar_categorias(df))}."
    )


def _tem_numero(texto: str) -> bool:
    return any(c.isdigit() for c in texto)


def responder_com_ferramentas(pergunta: str, df, historico=None):
    """Fluxo completo de tool calling. Devolve (resposta_texto, ferramentas_usadas).

    ferramentas_usadas = lista de {"nome", "argumentos", "resultado"}, usada no
    app para mostrar o expander "Ferramenta usada".
    """
    tools = montar_tools(listar_categorias(df))
    mensagens = [{"role": "system", "content": montar_system_prompt(df)}]
    mensagens += list(historico or [])
    mensagens.append({"role": "user", "content": pergunta})

    usadas = []
    reforcou = False

    for _ in range(MAX_RODADAS_FERRAMENTAS):
        mensagem = chamar_api(mensagens, tools=tools)
        chamadas = mensagem.get("tool_calls") or []

        if not chamadas:
            texto = (mensagem.get("content") or "").strip()
            # Respondeu com número sem consultar ferramenta? Provável invenção.
            # Reforçamos a regra e pedimos de novo (uma única vez).
            if not usadas and _tem_numero(texto) and not reforcou:
                reforcou = True
                mensagens.append({"role": "assistant", "content": texto})
                mensagens.append({"role": "system", "content":
                                  "Você respondeu com números sem usar ferramentas. "
                                  + REGRA_NUMEROS + " Refaça a resposta."})
                continue
            return texto, usadas

        # O modelo pediu ferramenta(s). Primeiro registramos o pedido dele
        # na conversa (a API exige isso antes das respostas "tool").
        mensagens.append({"role": "assistant",
                          "content": mensagem.get("content") or "",
                          "tool_calls": chamadas})

        for chamada in chamadas:
            nome = chamada.get("function", {}).get("name", "")
            argumentos = chamada.get("function", {}).get("arguments") or "{}"
            if isinstance(argumentos, dict):  # alguns modelos mandam dict em vez de texto
                argumentos = json.dumps(argumentos)

            resultado = executar(nome, argumentos, df)  # valida e roda o Python
            usadas.append({"nome": nome, "argumentos": argumentos, "resultado": resultado})

            mensagens.append({
                "role": "tool",
                "tool_call_id": chamada.get("id", ""),
                "content": json.dumps(resultado, ensure_ascii=False),
            })
        # Volta ao início do laço: o modelo agora lê os resultados e redige a resposta.

    raise ErroChat("O modelo não concluiu a resposta (muitas chamadas de ferramenta). "
                   "Tente reformular a pergunta.")


if __name__ == "__main__":
    texto = " ".join(sys.argv[1:]) or "Responda apenas: conexão funcionando."
    # Mostra só o modelo; a chave nunca é impressa.
    print(f"Modelo: {os.getenv('OPENROUTER_MODEL') or MODELO_PADRAO}")
    try:
        print("Resposta:", perguntar_simples(texto))
    except ErroChat as erro:
        print("Falha:", erro)
