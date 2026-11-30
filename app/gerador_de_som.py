from pathlib import Path
import re
import unicodedata
from gtts import gTTS


def preparar_texto_para_tts(texto: str) -> str:
  # 1. Normaliza caracteres Unicode (ex.: espaços não separáveis -> espaço normal)
  texto = unicodedata.normalize("NFKC", texto)
  texto = texto.replace("\u00a0", " ")

  # 2. Substitui símbolos com leitura natural em português
  substituicoes = {
      "—": ", ",
      "–": ", ",
      "•": ". ",
      "…": "...",
      "→": " para ",
      "⇒": " implica ",
      "≤": " menor ou igual a ",
      "≥": " maior ou igual a ",
      "≠": " diferente de ",
      "≈": " aproximadamente ",
      "±": " mais ou menos ",
      "×": " vezes ",
      "÷": " dividido por ",
      "%": " por cento",
      "&": " e ",
  }
  for antigo, novo in substituicoes.items():
    texto = texto.replace(antigo, novo)

  # 3. Trata linhas: remove bullets iniciais e garante pontuação no fim de cada linha
  linhas_limpas = []
  for linha in texto.splitlines():
    linha = linha.strip()
    if not linha:
      continue

    # Remove marcadores de lista no início da linha (- , * , + , 1. , etc.)
    linha = re.sub(r"^([-*+•]|\d+[.)])\s+", "", linha)

    # Remove caracteres não-ASCII problemáticos (como emojis), mantendo acentos latinos
    linha = "".join(
        ch
        for ch in linha
        if ch.isalnum() or ch.isspace() or ch in ".,!?;:()%-/="
    )

    if not linha:
      continue

    # Garante pausa natural se a linha não terminar com pontuação
    if linha[-1] not in ".!?:;":
      linha += "."

    linhas_limpas.append(linha)

  texto_limpo = " ".join(linhas_limpas)

  # 4. Limpa símbolos soltos e padroniza espaços/pontuação
  texto_limpo = re.sub(r"[*#`~^|\\<>]+", " ", texto_limpo)
  texto_limpo = re.sub(r"\s*([.,!?;:])\s*", r"\1 ", texto_limpo)
  texto_limpo = re.sub(r"\.{2,}", ".", texto_limpo)
  texto_limpo = re.sub(r"\s{2,}", " ", texto_limpo).strip()

  return texto_limpo


def gerar_mp3_de_arquivo(
    caminho_txt: str = "artigo.txt",
    arquivo_saida: str = "artigo.mp3",
    idioma: str = "pt",
) -> str:
  caminho = Path(caminho_txt)
  if not caminho.exists():
    raise FileNotFoundError(f"Arquivo não encontrado: {caminho.resolve()}")

  texto_bruto = caminho.read_text(encoding="utf-8")
  texto_pronto = preparar_texto_para_tts(texto_bruto)
  if not texto_pronto:
    raise ValueError("Após a limpeza, não sobrou texto válido para converter.")

  tts = gTTS(text=texto_pronto, lang=idioma, slow=False)
  tts.save(arquivo_saida)
  return texto_pronto


if __name__ == "__main__":
  file = "curriculo"
  limpo = gerar_mp3_de_arquivo(f"{file}.txt", f"{file}.mp3", idioma="pt")
  print(f"Áudio salvo em: {file}.mp3")
  print("Prévia do texto enviado ao gTTS:\n", limpo[:300], "...")