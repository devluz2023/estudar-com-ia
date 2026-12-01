import logging
from pathlib import Path
import re
import shutil
import subprocess
import urllib.error
import urllib.request
import zipfile
import pymupdf
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    pipeline,
)

logger = logging.getLogger("automacao.repos_ebooks")

PADRAO_URL_REPO = re.compile(
    r"https?://(?:www\.)?(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org)/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/?",
    flags=re.IGNORECASE,
)

PONTUACAO_FINAL_URL = ".,;:)]}>\"'"


def _limpar_url_repo(url_repo: str) -> str:
  return url_repo.strip().rstrip("/").rstrip(PONTUACAO_FINAL_URL).rstrip("/")


def _extrair_nome_repo(url_repo: str) -> str:
  url_limpa = _limpar_url_repo(url_repo)
  partes = [p for p in url_limpa.split("/") if p]
  if not partes:
    return "repositorio_baixado"
  nome = partes[-1].rstrip(".")
  if nome.lower().endswith(".git"):
    nome = nome[:-4].rstrip(".")
  return nome or "repositorio_baixado"


def _resolver_pasta_pdf(base_dir: Path, pasta_pdf: Path | None = None) -> Path:
  if pasta_pdf is not None:
    return pasta_pdf
  candidatos = [
      base_dir / "pdf",
      base_dir / "ebooks" / "pdf",
      base_dir / "ebooks",
  ]
  for cand in candidatos:
    if cand.exists() and cand.is_dir():
      return cand
  return candidatos[0]


def _listar_pdfs(pasta_alvo: Path) -> list[Path]:
  return sorted(
      (
          p
          for p in pasta_alvo.rglob("*.pdf")
          if p.is_file() and not p.name.startswith(".")
      ),
      key=lambda p: p.name.lower(),
  )
def _parsear_selecao_pdfs(escolha: str, total: int) -> list[int]:
  """Converte '11, 12, 13, 14' ou '11-14' em índices base-0 validados."""
  indices: list[int] = []
  vistos: set[int] = set()
  partes = [p.strip() for p in re.split(r"[,\s]+", escolha.strip()) if p.strip()]
  if not partes:
    return []

  for parte in partes:
    if "-" in parte:
      pedacos = parte.split("-", 1)
      if pedacos[0].isdigit() and pedacos[1].isdigit():
        ini = int(pedacos[0])
        fim = int(pedacos[1])
        if ini < 1 or fim > total or ini > fim:
          return []
        for num in range(ini, fim + 1):
          idx = num - 1
          if idx not in vistos:
            vistos.add(idx)
            indices.append(idx)
      else:
        return []
    elif parte.isdigit():
      num = int(parte)
      if num < 1 or num > total:
        return []
      idx = num - 1
      if idx not in vistos:
        vistos.add(idx)
        indices.append(idx)
    else:
      return []

  return indices


def selecionar_pdf_ebooks(
    base_dir: Path,
    pasta_pdf: Path | None = None,
) -> list[Path]:
  """Lista os PDFs disponíveis e permite selecionar vários ('11, 12, 13, 14') ou 'todos'."""
  pasta_alvo = _resolver_pasta_pdf(base_dir, pasta_pdf)
  if not pasta_alvo.exists() or not pasta_alvo.is_dir():
    print(f"Pasta de PDFs não encontrada: {pasta_alvo.resolve()}")
    return []

  pdfs = _listar_pdfs(pasta_alvo)
  if not pdfs:
    print(f"Nenhum arquivo PDF encontrado em: {pasta_alvo.resolve()}")
    return []

  print(f"\nPDFs encontrados em {pasta_alvo}:")
  print("0 - Todos os PDFs")
  for idx, arq in enumerate(pdfs, start=1):
    print(f"{idx} - {arq.name}")

  while True:
    escolha = (
        input(
            "De qual(is) PDF(s) você quer extrair o link e o repositório?"
            " (ex.: 11, 12, 13, 14 | 11-14 | todos | 0 | nome ou 'c' para"
            " cancelar): "
        )
        .strip()
        .lower()
    )
    if escolha == "c":
      return []

    if escolha in {"0", "todos", "all"}:
      return pdfs

    indices = _parsear_selecao_pdfs(escolha, len(pdfs))
    if indices:
      return [pdfs[i] for i in indices]

    for arq in pdfs:
      if arq.name.lower() == escolha or arq.stem.lower() == escolha:
        return [arq]

    print("Seleção inválida. Tente novamente.")

def _resolver_fonte_modelo(
    modelo_id: str,
    pasta_modelos_locais: Path | None = None,
) -> tuple[str, bool]:
  if pasta_modelos_locais is not None:
    pasta_local = pasta_modelos_locais / modelo_id.replace("/", "--")
    if pasta_local.exists() and any(pasta_local.iterdir()):
      return str(pasta_local), True
  return modelo_id, False


def _salvar_modelo_local(
    modelo_id: str,
    tokenizer: AutoTokenizer,
    model: AutoModelForSequenceClassification,
    pasta_modelos_locais: Path | None = None,
) -> None:
  if pasta_modelos_locais is None:
    return
  pasta_local = pasta_modelos_locais / modelo_id.replace("/", "--")
  if not pasta_local.exists():
    pasta_local.mkdir(parents=True, exist_ok=True)
    tokenizer.save_pretrained(pasta_local)
    model.save_pretrained(pasta_local)
    logger.info("Modelo salvo localmente em: %s", pasta_local.resolve())


def extrair_candidatos_pdf(
    caminho_pdf: Path,
    janela_chars: int = 350,
) -> list[dict[str, str]]:
  """Extrai trechos ao redor de URLs de repositórios encontradas no PDF."""
  doc = pymupdf.open(str(caminho_pdf))
  candidatos: list[dict[str, str]] = []
  vistos: set[tuple[str, str]] = set()

  try:
    for pagina in doc:
      texto = pagina.get_text("text") or ""
      if not texto.strip():
        continue

      for match in PADRAO_URL_REPO.finditer(texto):
        url = _limpar_url_repo(match.group(0))
        if not url:
          continue

        inicio = max(0, match.start() - janela_chars)
        fim = min(len(texto), match.end() + janela_chars)
        contexto = re.sub(r"\s+", " ", texto[inicio:fim]).strip()

        chave = (url.lower(), contexto[:120])
        if chave not in vistos:
          vistos.add(chave)
          candidatos.append({"url": url, "contexto": contexto})
  finally:
    doc.close()

  return candidatos


def listar_repositorios_ebooks(
    pasta_ebooks: Path,
    modelo_nli: str = "MoritzLaurer/deberta-v3-xsmall-zeroshot-v1.1-all-33",
    limiar_confianca: float = 0.55,
    pasta_modelos_locais: Path | None = None,
    arquivo_pdf: Path | None = None,
) -> list[str]:
  """Retorna a lista limpa de repositórios encontrados no PDF selecionado ou na pasta."""
  if arquivo_pdf is not None:
    if not arquivo_pdf.exists() or not arquivo_pdf.is_file():
      raise FileNotFoundError(f"PDF não encontrado: {arquivo_pdf.resolve()}")
    pdfs = [arquivo_pdf]
  else:
    base_dir = pasta_ebooks.parent
    pasta_alvo = _resolver_pasta_pdf(
        base_dir, pasta_ebooks if pasta_ebooks.exists() else None
    )
    if not pasta_alvo.exists() or not pasta_alvo.is_dir():
      raise FileNotFoundError(f"Pasta não encontrada: {pasta_alvo.resolve()}")
    pdfs = _listar_pdfs(pasta_alvo)

  if not pdfs:
    return []

  fonte_modelo, local_only = _resolver_fonte_modelo(
      modelo_nli, pasta_modelos_locais
  )
  logger.info(
      "Carregando classificador NLI '%s' (local_only=%s)...",
      fonte_modelo,
      local_only,
  )

  tokenizer = AutoTokenizer.from_pretrained(
      fonte_modelo, local_files_only=local_only
  )
  model = AutoModelForSequenceClassification.from_pretrained(
      fonte_modelo,
      low_cpu_mem_usage=True,
      local_files_only=local_only,
  )
  if not local_only:
    _salvar_modelo_local(modelo_nli, tokenizer, model, pasta_modelos_locais)

  classificador = pipeline(
      "zero-shot-classification",
      model=model,
      tokenizer=tokenizer,
      device=-1,
  )

  rotulos = [
      "project code repository link",
      "unrelated or social media link",
  ]
  hipotese = (
      "This excerpt provides the code repository link for the project or"
      " book: {}."
  )

  repos_encontrados: list[str] = []
  vistos: set[str] = set()

  for pdf in pdfs:
    for cand in extrair_candidatos_pdf(pdf):
      pred = classificador(
          cand["contexto"],
          candidate_labels=rotulos,
          hypothesis_template=hipotese,
          multi_label=False,
      )
      top_label = pred["labels"][0]
      top_score = float(pred["scores"][0])
      url = _limpar_url_repo(cand["url"])

      if (
          url
          and top_label == "project code repository link"
          and top_score >= limiar_confianca
          and url not in vistos
      ):
        vistos.add(url)
        repos_encontrados.append(url)
        logger.info("Repositório encontrado em %s: %s", pdf.name, url)

  return repos_encontrados


def _baixar_zip_repo(url_repo: str, destino_repo: Path) -> bool:
  url_base = _limpar_url_repo(url_repo)
  if url_base.lower().endswith(".git"):
    url_base = url_base[:-4]

  for branch in ("main", "master"):
    url_zip = f"{url_base}/archive/refs/heads/{branch}.zip"
    arquivo_zip_temp = destino_repo.parent / f"_{destino_repo.name}_{branch}.zip"
    pasta_temp_extracao = destino_repo.parent / f"_extracao_{destino_repo.name}"

    try:
      logger.info("Tentando download via ZIP (%s): %s", branch, url_zip)
      urllib.request.urlretrieve(url_zip, arquivo_zip_temp)

      if pasta_temp_extracao.exists():
        shutil.rmtree(pasta_temp_extracao)
      pasta_temp_extracao.mkdir(parents=True, exist_ok=True)

      with zipfile.ZipFile(arquivo_zip_temp, "r") as zf:
        zf.extractall(pasta_temp_extracao)

      subpastas = [p for p in pasta_temp_extracao.iterdir() if p.is_dir()]
      origem_conteudo = (
          subpastas[0] if len(subpastas) == 1 else pasta_temp_extracao
      )

      if destino_repo.exists():
        shutil.rmtree(destino_repo)
      shutil.move(str(origem_conteudo), str(destino_repo))
      return True
    except (urllib.error.URLError, zipfile.BadZipFile, OSError) as exc:
      logger.debug("Falha ao baixar ZIP (%s): %s", branch, exc)
    finally:
      if arquivo_zip_temp.exists():
        arquivo_zip_temp.unlink(missing_ok=True)
      if pasta_temp_extracao.exists():
        shutil.rmtree(pasta_temp_extracao, ignore_errors=True)

  return False


def baixar_repositorios_para_pasta(
    repos: list[str],
    pasta_destino: Path,
    sobrescrever: bool = False,
) -> list[Path]:
  """Baixa cada URL de repositório para pasta_destino/<nome_do_repo>."""
  pasta_destino.mkdir(parents=True, exist_ok=True)
  baixados: list[Path] = []

  for url in repos:
    url_limpa = _limpar_url_repo(url)
    if not url_limpa:
      continue

    nome_repo = _extrair_nome_repo(url_limpa)
    destino_repo = pasta_destino / nome_repo

    if destino_repo.exists():
      if not sobrescrever:
        logger.info(
            "Repositório já existe em %s. Pulando download.",
            destino_repo.resolve(),
        )
        baixados.append(destino_repo)
        continue
      shutil.rmtree(destino_repo)

    clonado = False
    if shutil.which("git"):
      try:
        logger.info("Clonando %s para %s...", url_limpa, destino_repo.resolve())
        subprocess.run(
            ["git", "clone", "--depth", "1", url_limpa, str(destino_repo)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        clonado = True
      except subprocess.CalledProcessError as exc:
        logger.warning(
            "git clone falhou para %s (%s). Tentando via ZIP...",
            url_limpa,
            exc.stderr.strip(),
        )
        if destino_repo.exists():
          shutil.rmtree(destino_repo, ignore_errors=True)

    if not clonado:
      if not _baixar_zip_repo(url_limpa, destino_repo):
        logger.error("Não foi possível baixar o repositório: %s", url_limpa)
        continue

    logger.info("Repositório salvo em: %s", destino_repo.resolve())
    baixados.append(destino_repo)

  return baixados


if __name__ == "__main__":
  logging.basicConfig(
      level=logging.INFO,
      format="%(asctime)s | %(levelname)-8s | %(message)s",
  )
  base_dir = Path(__file__).resolve().parent.parent
  pdfs_escolhidos = selecionar_pdf_ebooks(base_dir)
  for pdf_escolhido in pdfs_escolhidos:
    repos = listar_repositorios_ebooks(
        pasta_ebooks=pdf_escolhido.parent,
        arquivo_pdf=pdf_escolhido,
        pasta_modelos_locais=base_dir / "modelos_locais",
    )
    baixados = baixar_repositorios_para_pasta(
        repos=repos,
        pasta_destino=base_dir / "codigo-fonte-projetos",
    )
    for caminho_repo in baixados:
      print(caminho_repo.resolve())