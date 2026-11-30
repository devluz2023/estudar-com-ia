import asyncio
from pathlib import Path
import re
import shutil
import time
import unicodedata
from edge_tts import Communicate
from pydub import AudioSegment


def _configurar_ffmpeg() -> None:
  ffmpeg_path = shutil.which("ffmpeg")
  ffprobe_path = shutil.which("ffprobe")

  if not ffmpeg_path:
    for candidato in (
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
    ):
      if Path(candidato).exists():
        AudioSegment.converter = candidato
        break

  if not ffprobe_path:
    for candidato in (
        "/opt/homebrew/bin/ffprobe",
        "/usr/local/bin/ffprobe",
    ):
      if Path(candidato).exists():
        AudioSegment.ffprobe = candidato
        break


def preparar_texto_para_tts(texto: str) -> str:
  texto = unicodedata.normalize("NFKC", texto)
  texto = texto.replace("\u00a0", " ")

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

  linhas_limpas = []
  for linha in texto.splitlines():
    linha = linha.strip()
    if not linha:
      continue

    linha = re.sub(r"^([-*+•]|\d+[.)])\s+", "", linha)
    linha = "".join(
        ch
        for ch in linha
        if ch.isalnum() or ch.isspace() or ch in ".,!?;:()%-/="
    )
    linha = linha.strip()

    if not linha or not any(ch.isalpha() for ch in linha):
      continue

    if linha[-1] not in ".!?:;":
      linha += "."

    linhas_limpas.append(linha)

  texto_limpo = " ".join(linhas_limpas)
  texto_limpo = re.sub(r"[*#`~^|\\<>]+", " ", texto_limpo)
  texto_limpo = re.sub(r"\s*([.,!?;:])\s*", r"\1 ", texto_limpo)
  texto_limpo = re.sub(r"\.{2,}", ".", texto_limpo)
  texto_limpo = re.sub(r"\s{2,}", " ", texto_limpo).strip()

  return texto_limpo


def _fatiar_texto(texto: str, max_chars: int = 700) -> list[str]:
  if len(texto) <= max_chars:
    return [texto]

  partes: list[str] = []
  atual = ""

  for sentenca in re.split(r"(?<=[.!?:;])\s+", texto):
    if not sentenca:
      continue
    if len(sentenca) > max_chars:
      if atual:
        partes.append(atual.strip())
        atual = ""
      for i in range(0, len(sentenca), max_chars):
        pedaco = sentenca[i : i + max_chars].strip()
        if pedaco:
          partes.append(pedaco)
      continue

    if len(atual) + len(sentenca) + 1 <= max_chars:
      atual = f"{atual} {sentenca}".strip()
    else:
      if atual:
        partes.append(atual.strip())
      atual = sentenca

  if atual:
    partes.append(atual.strip())

  return partes


def extrair_blocos_qa(texto: str) -> list[tuple[str, str]]:
  blocos: list[tuple[str, str]] = []
  pergunta_atual: list[str] = []
  resposta_atual: list[str] = []
  modo = None

  def fechar_acumulados():
    nonlocal pergunta_atual, resposta_atual
    if pergunta_atual:
      p_limpo = preparar_texto_para_tts("\n".join(pergunta_atual))
      for fatia in _fatiar_texto(p_limpo):
        if fatia:
          blocos.append(("pergunta", fatia))
      pergunta_atual = []
    if resposta_atual:
      r_limpo = preparar_texto_para_tts("\n".join(resposta_atual))
      for fatia in _fatiar_texto(r_limpo):
        if fatia:
          blocos.append(("resposta", fatia))
      resposta_atual = []

  for linha in texto.splitlines():
    s = linha.strip()
    if not s:
      continue

    if re.match(r"^#{1,6}\s+", s):
      fechar_acumulados()
      modo = "pergunta"
      pergunta_atual.append(s)
    elif re.match(
        r"^[-*+]?\s*\*{0,2}Pergunta\*{0,2}\s*:", s, flags=re.IGNORECASE
    ):
      fechar_acumulados()
      modo = "pergunta"
      pergunta_atual.append(
          re.sub(
              r"^[-*+]?\s*\*{0,2}Pergunta\*{0,2}\s*:\s*",
              "",
              s,
              flags=re.IGNORECASE,
          )
      )
    elif re.match(
        r"^[-*+]?\s*\*{0,2}Resposta\*{0,2}\s*:", s, flags=re.IGNORECASE
    ):
      fechar_acumulados()
      modo = "resposta"
      resposta_atual.append(
          re.sub(
              r"^[-*+]?\s*\*{0,2}Resposta\*{0,2}\s*:\s*",
              "",
              s,
              flags=re.IGNORECASE,
          )
      )
    else:
      if modo == "resposta":
        resposta_atual.append(s)
      else:
        modo = "pergunta"
        pergunta_atual.append(s)

  fechar_acumulados()
  return blocos


async def _sintetizar_trecho(
    texto: str,
    voz: str,
    destino: Path,
    tentativas: int = 3,
) -> None:
  ultimo_erro: Exception | None = None
  for tentativa in range(1, tentativas + 1):
    try:
      comunicador = Communicate(text=texto, voice=voz)
      await comunicador.save(str(destino))
      if destino.exists() and destino.stat().st_size > 0:
        return
      raise RuntimeError("Arquivo de áudio temporário vazio.")
    except Exception as exc:
      ultimo_erro = exc
      destino.unlink(missing_ok=True)
      if tentativa < tentativas:
        await asyncio.sleep(1.0 * tentativa)

  raise RuntimeError(
      f"Falha ao sintetizar áudio após {tentativas} tentativas: {ultimo_erro}"
  )


def selecionar_arquivo_projeto(
    pasta_projetos: Path,
    pasta_audios: Path,
    apenas_txt: bool = True,
) -> dict[str, str] | None:
  if not pasta_projetos.exists() or not pasta_projetos.is_dir():
    print(f"Pasta não encontrada: {pasta_projetos.resolve()}")
    return None

  arquivos = sorted(
      p
      for p in pasta_projetos.iterdir()
      if p.is_file() and (not apenas_txt or p.suffix.lower() == ".txt")
  )

  if not arquivos:
    print(f"Nenhum arquivo encontrado em: {pasta_projetos.resolve()}")
    return None

  nomes_saida_customizados: dict[str, str] = {
      "mlops_with_dabricks.txt": "mlops_with_databtricks",
      "python_finance_ml.txt": "python_finances_ml",
  }

  print(f"\nArquivos disponíveis em {pasta_projetos}:")
  for idx, arq in enumerate(arquivos, start=1):
    print(f"{idx} - {arq.name}")

  while True:
    escolha = input(
        "Digite o número ou o nome do arquivo (ou 'c' para cancelar): "
    ).strip()
    if escolha.lower() == "c":
      return None

    selecionado: Path | None = None
    if escolha.isdigit():
      indice = int(escolha) - 1
      if 0 <= indice < len(arquivos):
        selecionado = arquivos[indice]
    else:
      candidato = pasta_projetos / escolha
      if candidato.is_file():
        selecionado = candidato

    if selecionado is not None:
      nome_saida = nomes_saida_customizados.get(
          selecionado.name, selecionado.stem
      )
      caminho_saida = pasta_audios / f"{nome_saida}.mp3"
      return {
          "arquivo": selecionado.name,
          "entrada": str(selecionado.resolve()),
          "nome_saida": nome_saida,
          "saida": str(caminho_saida.resolve()),
      }

    print("Seleção inválida. Tente novamente.")


def gerar_mp3_duas_vozes(
    caminho_txt: str,
    arquivo_saida: str = "saida_duas_vozes.mp3",
    voz_pergunta: str = "pt-BR-FranciscaNeural",
    voz_resposta: str = "pt-BR-AntonioNeural",
    pausa_ms: int = 450,
) -> None:
  _configurar_ffmpeg()

  caminho = Path(caminho_txt)
  if not caminho.exists():
    raise FileNotFoundError(f"Arquivo não encontrado: {caminho.resolve()}")

  texto_bruto = caminho.read_text(encoding="utf-8")
  blocos = extrair_blocos_qa(texto_bruto)
  if not blocos:
    raise ValueError("Nenhum conteúdo válido encontrado para gerar áudio.")

  pasta_temp = Path("_temp_vozes")
  pasta_temp.mkdir(exist_ok=True)

  audio_final = AudioSegment.empty()
  silencio = AudioSegment.silent(duration=pausa_ms)

  total = len(blocos)
  inicio = time.monotonic()

  async def processar_tudo():
    nonlocal audio_final
    for idx, (tipo, trecho) in enumerate(blocos, start=1):
      voz = voz_pergunta if tipo == "pergunta" else voz_resposta
      temp_file = pasta_temp / f"trecho_{idx:03d}.mp3"
      await _sintetizar_trecho(trecho, voz, temp_file)

      try:
        segmento = AudioSegment.from_mp3(temp_file)
        audio_final += segmento + silencio
      finally:
        temp_file.unlink(missing_ok=True)

      decorrido = time.monotonic() - inicio
      pct = (idx / total) * 100
      restante = (decorrido / idx) * (total - idx) if idx < total else 0.0

      print(
          f"\rGerando áudio: {pct:5.1f}% ({idx}/{total}) | "
          f"Decorrido: {decorrido:5.1f}s | Restante: {restante:5.1f}s",
          end="",
          flush=True,
      )

    print()

  try:
    asyncio.run(processar_tudo())

    saida = Path(arquivo_saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    audio_final.export(str(saida), format="mp3")
    print(f"Áudio gerado com sucesso! Arquivo salvo em: {saida.resolve()}")
  finally:
    for arq in pasta_temp.glob("*"):
      arq.unlink(missing_ok=True)
    try:
      pasta_temp.rmdir()
    except OSError:
      pass