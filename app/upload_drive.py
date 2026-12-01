import logging
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/drive"]
logger = logging.getLogger("automacao.drive")


def autenticar_drive(base_dir: Path | None = None):
  raiz = base_dir or Path(".")
  creds = None
  token_path = raiz / "token.json"
  creds_path = raiz / "credentials.json"

  if token_path.exists():
    creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

  if not creds or not creds.valid:
    if creds and creds.expired and creds.refresh_token:
      creds.refresh(Request())
    else:
      flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
      creds = flow.run_local_server(port=0)
    token_path.write_text(creds.to_json(), encoding="utf-8")

  return build("drive", "v3", credentials=creds)


def listar_arquivos_drive(service, limite: int = 10) -> None:
  resultados = (
      service.files()
      .list(pageSize=limite, fields="files(id, name, mimeType)")
      .execute()
  )
  for item in resultados.get("files", []):
    print(f"{item['name']} ({item['id']})")


def obter_ou_criar_pasta(
    service,
    nome_pasta: str,
    parent_id: str | None = None,
) -> str:
  """Busca uma pasta existente pelo nome no Drive; se não existir, cria."""
  nome_escapado = nome_pasta.replace("\\", "\\\\").replace("'", "\\'")
  query = (
      f"name = '{nome_escapado}' and "
      "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
  )
  if parent_id:
    query += f" and '{parent_id}' in parents"

  resposta = (
      service.files()
      .list(q=query, spaces="drive", fields="files(id, name)", pageSize=10)
      .execute()
  )
  pastas = resposta.get("files", [])
  if pastas:
    return pastas[0]["id"]

  metadata: dict[str, object] = {
      "name": nome_pasta,
      "mimeType": "application/vnd.google-apps.folder",
  }
  if parent_id:
    metadata["parents"] = [parent_id]

  pasta_criada = (
      service.files().create(body=metadata, fields="id, name").execute()
  )
  logger.info("Pasta criada no Drive: %s", pasta_criada["name"])
  return pasta_criada["id"]


def upload_arquivo(
    service, caminho_local: str | Path, folder_id: str | None = None
) -> str:
  arquivo = Path(caminho_local)
  metadata: dict[str, object] = {"name": arquivo.name}
  if folder_id:
    metadata["parents"] = [folder_id]

  media = MediaFileUpload(str(arquivo), resumable=True)
  criado = (
      service.files()
      .create(body=metadata, media_body=media, fields="id")
      .execute()
  )
  return criado["id"]


def enviar_audios_gerados_para_drive(
    pasta_audios: Path,
    nome_pasta_drive: str = "perugntas_tecncias",
    extensoes: tuple[str, ...] = (".mp3", ".wav", ".m4a", ".ogg"),
    base_dir: Path | None = None,
) -> list[str]:
  """Envia todos os áudios de pasta_audios para nome_pasta_drive no Google Drive."""
  if not pasta_audios.exists() or not pasta_audios.is_dir():
    raise FileNotFoundError(f"Pasta de áudios não encontrada: {pasta_audios.resolve()}")

  arquivos_audio = sorted(
      (
          p
          for p in pasta_audios.iterdir()
          if p.is_file()
          and not p.name.startswith(".")
          and p.suffix.lower() in extensoes
      ),
      key=lambda p: p.name.lower(),
  )

  if not arquivos_audio:
    logger.warning("Nenhum arquivo de áudio encontrado em: %s", pasta_audios.resolve())
    return []

  service = autenticar_drive(base_dir=base_dir)
  pasta_id = obter_ou_criar_pasta(service, nome_pasta=nome_pasta_drive)

  enviados: list[str] = []
  for audio in arquivos_audio:
    upload_arquivo(service, audio, folder_id=pasta_id)
    enviados.append(audio.name)
    logger.info("Enviado para '%s': %s", nome_pasta_drive, audio.name)

  return enviados


if __name__ == "__main__":
  logging.basicConfig(
      level=logging.INFO,
      format="%(asctime)s | %(levelname)-8s | %(message)s",
  )
  raiz_projeto = Path(__file__).resolve().parent.parent if Path(__file__).resolve().parent.name == "app" else Path(__file__).resolve().parent
  pasta_audios_padrao = raiz_projeto / "audios_gerados"

  nomes_enviados = enviar_audios_gerados_para_drive(
      pasta_audios=pasta_audios_padrao,
      nome_pasta_drive="perugntas_tecncias",
      base_dir=raiz_projeto,
  )
  print(f"\nTotal de áudios enviados: {len(nomes_enviados)}")
  for nome in nomes_enviados:
    print(f"- {nome}")