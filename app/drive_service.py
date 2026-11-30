from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/drive"]


def autenticar_drive():
  creds = None
  token_path = Path("token.json")
  creds_path = Path("credentials.json")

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


def upload_arquivo(service, caminho_local: str, folder_id: str | None = None) -> str:
  arquivo = Path(caminho_local)
  metadata = {"name": arquivo.name}
  if folder_id:
    metadata["parents"] = [folder_id]

  media = MediaFileUpload(str(arquivo), resumable=True)
  criado = (
      service.files()
      .create(body=metadata, media_body=media, fields="id")
      .execute()
  )
  return criado["id"]


if __name__ == "__main__":
  drive = autenticar_drive()
  listar_arquivos_drive(drive)