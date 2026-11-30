import gc
import logging
from pathlib import Path
import re
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline
import pymupdf
logger = logging.getLogger("automacao.questionario")


def gerar_questionario_de_pdf(
    caminho_pdf: str | Path,
    pasta_questionarios: Path,
    modelo_id: str = "Qwen/Qwen2.5-1.5B-Instruct",
    modo: str = "entrevista_tecnica",
    qtd_por_chunk: int = 2,
    max_chunks: int | None = None,
    max_new_tokens: int = 280,
    max_chars: int = 1200,
) -> Path:
  """Extrai o texto de um PDF e gera o questionário em questos-projetos/."""
  pdf_path = Path(caminho_pdf)
  if not pdf_path.exists() or not pdf_path.is_file():
    raise FileNotFoundError(f"PDF não encontrado: {pdf_path.resolve()}")

  doc = pymupdf.open(str(pdf_path))
  partes_texto: list[str] = []
  try:
    for num_pag, pagina in enumerate(doc, start=1):
      texto_pag = (pagina.get_text("text") or "").strip()
      if texto_pag:
        partes_texto.append(f"--- Página {num_pag} ---\n{texto_pag}")
  finally:
    doc.close()

  conteudo_pdf = "\n\n".join(partes_texto).strip()
  if not conteudo_pdf:
    raise ValueError(f"Nenhum texto extraído do PDF: {pdf_path.resolve()}")

  pasta_questionarios.mkdir(parents=True, exist_ok=True)
  txt_temp = pasta_questionarios / f"._temp_{pdf_path.stem}.txt"
  saida_final = pasta_questionarios / f"{pdf_path.stem}_questionario.txt"

  try:
    txt_temp.write_text(conteudo_pdf, encoding="utf-8")
    gerar_questionario_huggingface(
        caminho_txt=str(txt_temp),
        arquivo_saida=str(saida_final),
        modelo_id=modelo_id,
        modo=modo,
        qtd_por_chunk=qtd_por_chunk,
        max_chunks=max_chunks,
        max_new_tokens=max_new_tokens,
        max_chars=max_chars,
    )
  finally:
    if txt_temp.exists():
      txt_temp.unlink(missing_ok=True)

  return saida_final


def _escolher_dispositivo() -> tuple[str, torch.dtype]:
  if torch.backends.mps.is_available():
    return "mps", torch.float16
  if torch.cuda.is_available():
    return "cuda", torch.bfloat16
  return "cpu", torch.float32


def _limpar_cache_acelerador(device: str) -> None:
  gc.collect()
  if device == "mps" and hasattr(torch, "mps"):
    torch.mps.empty_cache()
  elif device == "cuda" and torch.cuda.is_available():
    torch.cuda.empty_cache()


def _resolver_pasta_unificados(base_dir: Path) -> Path:
  candidato_principal = base_dir / "aruivoprojetoumificado"
  if candidato_principal.exists():
    return candidato_principal
  candidato_alt = base_dir / "arquivoprojetounificado"
  if candidato_alt.exists():
    return candidato_alt
  return candidato_principal


def selecionar_arquivo_unificado(
    base_dir: Path,
    pasta_unificados: Path | None = None,
    pasta_questionarios: Path | None = None,
) -> dict[str, str] | None:
  origem_dir = pasta_unificados or _resolver_pasta_unificados(base_dir)
  destino_dir = pasta_questionarios or (base_dir / "questos-projetos")

  if not origem_dir.exists() or not origem_dir.is_dir():
    print(f"Pasta de arquivos unificados não encontrada: {origem_dir.resolve()}")
    return None

  arquivos = sorted(
      (
          p
          for p in origem_dir.iterdir()
          if p.is_file() and not p.name.startswith(".")
      ),
      key=lambda p: p.name.lower(),
  )

  if not arquivos:
    print(f"Nenhum arquivo encontrado em: {origem_dir.resolve()}")
    return None

  print(f"\nArquivos unificados disponíveis em {origem_dir}:")
  for idx, arq in enumerate(arquivos, start=1):
    print(f"{idx} - {arq.name}")

  while True:
    escolha = input(
        "Digite o número ou o nome do arquivo unificado (ou 'c' para cancelar): "
    ).strip()
    if escolha.lower() == "c":
      return None

    selecionado: Path | None = None
    if escolha.isdigit():
      indice = int(escolha) - 1
      if 0 <= indice < len(arquivos):
        selecionado = arquivos[indice]
        
def selecionar_arquivo_unificado(
    base_dir: Path,
    pasta_unificados: Path | None = None,
    pasta_questionarios: Path | None = None,
) -> list[dict[str, str]] | None:
  origem_dir = pasta_unificados or _resolver_pasta_unificados(base_dir)
  destino_dir = pasta_questionarios or (base_dir / "questos-projetos")

  if not origem_dir.exists() or not origem_dir.is_dir():
    print(f"Pasta de arquivos unificados não encontrada: {origem_dir.resolve()}")
    return None

  arquivos = sorted(
      (
          p
          for p in origem_dir.iterdir()
          if p.is_file() and not p.name.startswith(".")
      ),
      key=lambda p: p.name.lower(),
  )

  if not arquivos:
    print(f"Nenhum arquivo encontrado em: {origem_dir.resolve()}")
    return None

  print(f"\nArquivos unificados disponíveis em {origem_dir}:")
  print("0 - Todos os arquivos")
  for idx, arq in enumerate(arquivos, start=1):
    print(f"{idx} - {arq.name}")

  while True:
    escolha = (
        input(
            "Digite 0 para todos, o número/nome do arquivo (ou 'c' para"
            " cancelar): "
        )
        .strip()
        .lower()
    )
    if escolha == "c":
      return None

    selecionados: list[Path] = []
    if escolha in {"0", "todos", "all"}:
      selecionados = arquivos
    elif escolha.isdigit():
      indice = int(escolha) - 1
      if 0 <= indice < len(arquivos):
        selecionados = [arquivos[indice]]
    else:
      for arq in arquivos:
        if arq.name.lower() == escolha or arq.stem.lower() == escolha:
          selecionados = [arq]
          break

    if selecionados:
      itens: list[dict[str, str]] = []
      for arq in selecionados:
        caminho_saida = destino_dir / f"{arq.stem}_questionario.txt"
        itens.append({
            "arquivo": arq.name,
            "entrada": str(arq.resolve()),
            "nome_saida": caminho_saida.name,
            "saida": str(caminho_saida.resolve()),
        })
      return itens

    print("Seleção inválida. Tente novamente.")

def fatiar_arquivo_unificado(
    conteudo: str,
    max_chars: int = 1200,
    overlap_chars: int = 180,
) -> list[dict[str, str]]:
  padrao_arquivo = re.compile(
      r"={80}\nARQUIVO:\s*(.+?)\n={80}\n",
      flags=re.MULTILINE,
  )
  matches = list(padrao_arquivo.finditer(conteudo))
  if not matches:
    secoes = [("documento_geral", conteudo)]
  else:
    secoes = []
    for idx, match in enumerate(matches):
      nome_arq = match.group(1).strip()
      inicio = match.end()
      fim = (
          matches[idx + 1].start() if idx + 1 < len(matches) else len(conteudo)
      )
      corpo = conteudo[inicio:fim].strip()
      if corpo:
        secoes.append((nome_arq, corpo))

  chunks: list[dict[str, str]] = []
  passo = max(1, max_chars - overlap_chars)

  for nome_arq, corpo in secoes:
    for pos in range(0, len(corpo), passo):
      trecho = corpo[pos : pos + max_chars].strip()
      if trecho:
        chunks.append({"arquivo": nome_arq, "texto": trecho})
      if pos + max_chars >= len(corpo):
        break

  return chunks


def montar_prompts(
    trecho: str,
    arquivo_origem: str,
    modo: str = "entrevista_tecnica",
    qtd_itens: int = 2,
) -> tuple[str, str]:
  diretrizes_modo = {
      "entrevista_tecnica": (
          "Formule perguntas de entrevista técnica aprofundando decisões de"
          " implementação, arquitetura e trade-offs."
      ),
      "revisao_codigo": (
          "Formule perguntas focadas em estrutura de código, funções/classes,"
          " dependências, tratamento de erros e fluxos de dados."
      ),
      "estudo_concurso": (
          "Formule perguntas objetivas e conceituais focadas em definições,"
          " regras, critérios, exceções e comparações."
      ),
      "resumo_executivo": (
          "Formule perguntas diretas focadas no objetivo prático, impacto e"
          " aplicação do conteúdo."
      ),
  }
  foco = diretrizes_modo.get(modo, diretrizes_modo["entrevista_tecnica"])

  system_prompt = (
      "Você é um assistente técnico em NLP que gera pares de Pergunta e"
      " Resposta em português a partir de trechos de código, notebooks,"
      " SQL ou documentação.\n"
      f"{foco}\n"
      "Regras obrigatórias:\n"
      "1. Responda APENAS com base no trecho fornecido.\n"
      "2. Use exatamente este formato para cada item:\n"
      "### <Título curto e claro>\n"
      "- **Pergunta:** <pergunta objetiva>\n"
      "- **Resposta:** <resposta direta e completa em prosa>\n"
      "3. Não invente informações fora do texto."
  )

  user_prompt = (
      f"Arquivo de origem: {arquivo_origem}\n"
      f"Gere até {qtd_itens} bloco(s) de Pergunta e Resposta com base no"
      " trecho abaixo:\n\n"
      f"{trecho}"
  )
  return system_prompt, user_prompt


def _criar_pipeline(
    modelo_fonte: str,
    tokenizer: AutoTokenizer,
    device: str,
    dtype: torch.dtype,
    max_new_tokens: int,
    local_only: bool,
):
  model = AutoModelForCausalLM.from_pretrained(
      modelo_fonte,
      dtype=dtype,
      low_cpu_mem_usage=True,
      local_files_only=local_only,
  )
  model.to(device)
  model.eval()

  gerador = pipeline(
      "text-generation",
      model=model,
      tokenizer=tokenizer,
      device=device,
      max_new_tokens=max_new_tokens,
      do_sample=False,
      return_full_text=False,
  )
  return model, gerador


def gerar_questionario_huggingface(
    caminho_txt: str,
    arquivo_saida: str,
    modelo_id: str = "Qwen/Qwen2.5-1.5B-Instruct",
    modo: str = "entrevista_tecnica",
    qtd_por_chunk: int = 2,
    max_chunks: int | None = None,
    max_new_tokens: int = 280,
    max_chars: int = 1200,
) -> None:
  entrada_path = Path(caminho_txt)
  if not entrada_path.exists():
    raise FileNotFoundError(f"Arquivo não encontrado: {entrada_path.resolve()}")

  device, dtype = _escolher_dispositivo()
  logger.info(
      "Carregando modelo Hugging Face '%s' em %s (%s)...",
      modelo_id,
      device,
      dtype,
  )

  tokenizer = AutoTokenizer.from_pretrained(modelo_id)
  model, gerador = _criar_pipeline(
      modelo_fonte=modelo_id,
      tokenizer=tokenizer,
      device=device,
      dtype=dtype,
      max_new_tokens=max_new_tokens,
      local_only=False,
  )

  conteudo = entrada_path.read_text(encoding="utf-8")
  chunks = fatiar_arquivo_unificado(conteudo, max_chars=max_chars)
  if max_chunks is not None:
    chunks = chunks[:max_chunks]

  logger.info("Total de chunks a processar: %d", len(chunks))

  saida_path = Path(arquivo_saida)
  saida_path.parent.mkdir(parents=True, exist_ok=True)

  blocos_gerados: list[str] = []
  contador_secao = 1

  try:
    for idx, chunk in enumerate(chunks, start=1):
      sys_p, usr_p = montar_prompts(
          trecho=chunk["texto"],
          arquivo_origem=chunk["arquivo"],
          modo=modo,
          qtd_itens=qtd_por_chunk,
      )

      if getattr(tokenizer, "chat_template", None):
        entrada_texto = tokenizer.apply_chat_template(
            [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": usr_p},
            ],
            tokenize=False,
            add_generation_prompt=True,
        )
      else:
        entrada_texto = f"{sys_p}\n\n{usr_p}\n\n"

      try:
        with torch.inference_mode():
          saida = gerador(entrada_texto)[0]["generated_text"].strip()
      except (torch.OutOfMemoryError, RuntimeError) as exc:
        if "out of memory" not in str(exc).lower() and not isinstance(
            exc, torch.OutOfMemoryError
        ):
          raise
        logger.warning(
            "Sem memória em %s no chunk %d/%d. Liberando cache e recarregando na CPU...",
            device,
            idx,
            len(chunks),
        )
        del gerador
        del model
        _limpar_cache_acelerador(device)
        device = "cpu"
        dtype = torch.float32
        model, gerador = _criar_pipeline(
            modelo_fonte=modelo_id,
            tokenizer=tokenizer,
            device=device,
            dtype=dtype,
            max_new_tokens=max_new_tokens,
            local_only=True,
        )
        with torch.inference_mode():
          saida = gerador(entrada_texto)[0]["generated_text"].strip()
      finally:
        if device != "cpu":
          _limpar_cache_acelerador(device)

      if not saida:
        continue

      for linha in saida.splitlines():
        m = re.match(r"^#{1,6}\s+(?:\d+\.\s*)?(.+)$", linha.strip())
        if m:
          titulo = m.group(1).strip()
          saida = saida.replace(
              linha.strip(),
              f"### {contador_secao}. {titulo}",
              1,
          )
          contador_secao += 1

      blocos_gerados.append(saida)
      saida_path.write_text("\n\n---\n\n".join(blocos_gerados), encoding="utf-8")
      logger.info(
          "Chunk %d/%d processado (%s).", idx, len(chunks), chunk["arquivo"]
      )
  finally:
    del gerador
    del model
    _limpar_cache_acelerador("mps")

  print(f"\nQuestionário gerado com sucesso em: {saida_path.resolve()}")