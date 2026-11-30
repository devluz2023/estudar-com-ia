import json
from pathlib import Path
import re
import zipfile

EXTENSOES_PADRAO = (
    ".py",
    ".tf",
    ".sql",
    ".ipynb",
    ".sh",
    ".yml",
    ".yaml",
    ".md",
    ".toml",
    ".json",
    ".go",
    ".mod",
    ".java",
    ".xml",
    ".Dockerfile",
)


def _sanitizar_nome(nome: str) -> str:
  nome_limpo = re.sub(r'[\\/:*?"<>|]+', "_", nome.strip())
  return nome_limpo.strip(" .")


def _listar_zips(*pastas_busca: Path) -> list[Path]:
  encontrados: list[Path] = []
  vistos: set[Path] = set()

  for pasta in pastas_busca:
    if not pasta or not pasta.exists() or not pasta.is_dir():
      continue
    for arq in sorted(pasta.rglob("*.zip"), key=lambda p: p.name.lower()):
      if not arq.is_file():
        continue
      partes = arq.parts
      if any(parte.startswith(".") or parte == "__MACOSX" for parte in partes):
        continue
      resolvido = arq.resolve()
      if resolvido not in vistos:
        vistos.add(resolvido)
        encontrados.append(arq)

  return encontrados


def _listar_pastas_codigo(pasta_codigo_fonte: Path) -> list[Path]:
  if not pasta_codigo_fonte.exists() or not pasta_codigo_fonte.is_dir():
    return []
  return sorted(
      (
          p
          for p in pasta_codigo_fonte.iterdir()
          if p.is_dir() and not p.name.startswith(".")
      ),
      key=lambda p: p.name.lower(),
  )


def _formatar_conteudo_arquivo(
    nome_arquivo: str,
    conteudo_bytes: bytes,
) -> str:
  if nome_arquivo.endswith(".ipynb"):
    try:
      nb = json.loads(conteudo_bytes.decode("utf-8"))
      partes: list[str] = []
      for cell in nb.get("cells", []):
        cell_type = cell.get("cell_type")
        source = "".join(cell.get("source", []))
        if cell_type == "code":
          partes.append(f"# [Célula de Código]\n{source}\n")
        elif cell_type == "markdown":
          partes.append(f"# [Célula Markdown]\n{source}\n")
      return "\n".join(partes)
    except Exception as e:
      return f"# Erro ao ler o notebook: {e}\n"

  try:
    return conteudo_bytes.decode("utf-8")
  except UnicodeDecodeError:
    return conteudo_bytes.decode("latin-1", errors="replace")
  except Exception as e:
    return f"# Erro ao ler o arquivo: {e}\n"


def _selecionar_zip_para_unificar(
    zips: list[Path],
    pasta_saida: Path,
) -> dict[str, str] | None:
  if not zips:
    print("\nNenhum arquivo .zip encontrado.")
    return None

  print("\nArquivos .zip disponíveis:")
  for idx, arq in enumerate(zips, start=1):
    print(f"{idx} - {arq.name}")

  while True:
    escolha = input(
        "Digite o número ou o nome do .zip (ou 'c' para cancelar): "
    ).strip()
    if escolha.lower() == "c":
      return None

    zip_selecionado: Path | None = None
    if escolha.isdigit():
      indice = int(escolha) - 1
      if 0 <= indice < len(zips):
        zip_selecionado = zips[indice]
    else:
      escolha_lower = escolha.lower()
      for arq in zips:
        if arq.name.lower() == escolha_lower or arq.stem.lower() == escolha_lower:
          zip_selecionado = arq
          break

    if zip_selecionado is not None:
      break
    print("Seleção inválida. Tente novamente.")

  nome_padrao = zip_selecionado.stem
  while True:
    nome_digitado = input(
        f"Digite o nome do arquivo unificado [Enter para '{nome_padrao}']: "
    ).strip()
    nome_final = (
        _sanitizar_nome(nome_digitado) if nome_digitado else nome_padrao
    )
    if nome_final:
      break
    print("Nome inválido. Tente novamente.")

  arquivo_saida = pasta_saida / f"{nome_final}.txt"
  return {
      "tipo": "zip",
      "origem": zip_selecionado.name,
      "entrada": str(zip_selecionado.resolve()),
      "nome_saida": nome_final,
      "saida": str(arquivo_saida.resolve()),
  }


def _selecionar_pasta_para_unificar(
    pastas: list[Path],
    pasta_codigo_fonte: Path,
    pasta_saida: Path,
) -> dict[str, str] | None:
  if not pastas:
    print(f"\nNenhuma pasta encontrada em: {pasta_codigo_fonte.resolve()}")
    return None

  nomes_saida_customizados: dict[str, str] = {}

  print(f"\nPastas disponíveis em {pasta_codigo_fonte}:")
  for idx, pasta in enumerate(pastas, start=1):
    print(f"{idx} - {pasta.name}")

  while True:
    escolha = input(
        "Digite o número ou o nome da pasta (ou 'c' para cancelar): "
    ).strip()
    if escolha.lower() == "c":
      return None

    selecionada: Path | None = None
    if escolha.isdigit():
      indice = int(escolha) - 1
      if 0 <= indice < len(pastas):
        selecionada = pastas[indice]
    else:
      candidato = pasta_codigo_fonte / escolha
      if candidato.is_dir():
        selecionada = candidato

    if selecionada is not None:
      nome_saida = nomes_saida_customizados.get(
          selecionada.name, selecionada.name
      )
      arquivo_saida = pasta_saida / f"{nome_saida}.txt"
      return {
          "tipo": "pasta",
          "origem": selecionada.name,
          "entrada": str(selecionada.resolve()),
          "nome_saida": nome_saida,
          "saida": str(arquivo_saida.resolve()),
      }

    print("Seleção inválida. Tente novamente.")


def selecionar_origem_unificacao(
    pasta_projetos: Path,
    pasta_codigo_fonte: Path,
    pasta_saida: Path,
) -> dict[str, str] | None:
  zips = _listar_zips(pasta_projetos, pasta_codigo_fonte)
  pastas = _listar_pastas_codigo(pasta_codigo_fonte)

  if zips and pastas:
    print("\nComo deseja unificar?")
    print(f"1 - Arquivo .zip ({len(zips)} encontrado(s))")
    print(f"2 - Pasta em {pasta_codigo_fonte.name} ({len(pastas)} encontrada(s))")
    while True:
      modo = input("Escolha 1 ou 2 (ou 'c' para cancelar): ").strip().lower()
      if modo == "c":
        return None
      if modo == "1":
        return _selecionar_zip_para_unificar(zips, pasta_saida)
      if modo == "2":
        return _selecionar_pasta_para_unificar(
            pastas, pasta_codigo_fonte, pasta_saida
        )
      print("Opção inválida. Escolha 1, 2 ou 'c'.")

  if zips:
    return _selecionar_zip_para_unificar(zips, pasta_saida)

  if pastas:
    print(f"\n(Nenhum .zip encontrado em {pasta_projetos.resolve()})")
    return _selecionar_pasta_para_unificar(
        pastas, pasta_codigo_fonte, pasta_saida
    )

  print(
      f"\nNenhum arquivo .zip encontrado em {pasta_projetos.resolve()} "
      f"e nenhuma pasta encontrada em {pasta_codigo_fonte.resolve()}."
  )
  return None


def _unificar_de_zip(
    zip_path: Path,
    saida: Path,
    extensoes: tuple[str, ...],
) -> int:
  contador = 0
  with (
      zipfile.ZipFile(zip_path, "r") as zf,
      saida.open("w", encoding="utf-8") as outfile,
  ):
    for info in sorted(zf.infolist(), key=lambda x: x.filename):
      if info.is_dir():
        continue

      partes = Path(info.filename).parts
      if any(parte.startswith(".") or parte == "__MACOSX" for parte in partes):
        continue

      nome_arq = Path(info.filename).name
      if nome_arq in {"unificar.py", "unificador.py"}:
        continue

      if nome_arq.endswith(extensoes):
        print(f"Lendo do ZIP: {info.filename}")
        contador += 1

        outfile.write("=" * 80 + "\n")
        outfile.write(f"ARQUIVO: {info.filename}\n")
        outfile.write("=" * 80 + "\n\n")

        conteudo = _formatar_conteudo_arquivo(nome_arq, zf.read(info.filename))
        outfile.write(conteudo + "\n\n")

  return contador


def _unificar_de_pasta(
    diretorio_alvo: Path,
    saida: Path,
    extensoes: tuple[str, ...],
) -> int:
  contador = 0
  with saida.open("w", encoding="utf-8") as outfile:
    for filepath in sorted(diretorio_alvo.rglob("*")):
      if not filepath.is_file():
        continue

      partes_relativas = filepath.relative_to(diretorio_alvo).parts
      if any(parte.startswith(".") for parte in partes_relativas):
        continue

      if filepath.name in {"unificar.py", "unificador.py"}:
        continue

      if filepath.name.endswith(extensoes):
        rel_path = filepath.relative_to(diretorio_alvo)
        print(f"Lendo: {rel_path}")
        contador += 1

        outfile.write("=" * 80 + "\n")
        outfile.write(f"ARQUIVO: {rel_path}\n")
        outfile.write("=" * 80 + "\n\n")

        conteudo = _formatar_conteudo_arquivo(
            filepath.name, filepath.read_bytes()
        )
        outfile.write(conteudo + "\n\n")

  return contador


def unificar_arquivos(
    caminho_entrada: str,
    arquivo_saida: str,
    extensoes: tuple[str, ...] = EXTENSOES_PADRAO,
) -> None:
  entrada = Path(caminho_entrada)
  if not entrada.exists():
    raise FileNotFoundError(f"Caminho não encontrado: {entrada.resolve()}")

  saida = Path(arquivo_saida)
  saida.parent.mkdir(parents=True, exist_ok=True)

  print(f"\nBuscando arquivos em: {entrada.resolve()}")

  if entrada.is_file() and entrada.suffix.lower() == ".zip":
    contador = _unificar_de_zip(entrada, saida, extensoes)
  elif entrada.is_dir():
    contador = _unificar_de_pasta(entrada, saida, extensoes)
  else:
    raise ValueError(f"Tipo de entrada não suportado: {entrada.resolve()}")

  print(
      f"\nConcluído! {contador} arquivos de '{entrada.name}' foram unidos em:"
      f" {saida.resolve()}"
  )