import logging
from pathlib import Path
import sys

PASTA_MODULOS = Path(__file__).resolve().parent
if str(PASTA_MODULOS) not in sys.path:
  sys.path.insert(0, str(PASTA_MODULOS))
from identificador_repos_ebooks import (
    baixar_repositorios_para_pasta,
    listar_repositorios_ebooks,
    selecionar_pdf_ebooks,
)
from gerador_de_podcast import gerar_mp3_duas_vozes, selecionar_arquivo_projeto
from gerador_questionario import (
    gerar_questionario_huggingface,
    selecionar_arquivo_unificado,
    gerar_questionario_de_pdf,
)
from prompt import prompt
from unificador import selecionar_origem_unificacao, unificar_arquivos
from upload_drive import enviar_audios_gerados_para_drive

def configurar_logs(base_dir: Path) -> None:
  logger = logging.getLogger("automacao")
  pasta_logs = base_dir / "logs"
  pasta_logs.mkdir(parents=True, exist_ok=True)
  arquivo_log = pasta_logs / "app.log"

  logging.basicConfig(
      level=logging.INFO,
      format="%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s",
      datefmt="%Y-%m-%d %H:%M:%S",
      handlers=[
          logging.StreamHandler(),
          logging.FileHandler(arquivo_log, encoding="utf-8"),
      ],
      force=True,
  )
  logger.info("Log inicializado em: %s", arquivo_log.resolve())


def main() -> None:
  base_dir = Path(__file__).resolve().parent.parent
  configurar_logs(base_dir)
  logger = logging.getLogger("automacao")

 
  pasta_audios = base_dir / "audios_gerados"
  pasta_codigo_fonte = base_dir / "codigo-fonte-projetos"
  pasta_unificados = base_dir / "aruivoprojetoumificado"
  pasta_ebooks = base_dir / "ebooks"
  pasta_projetos = base_dir / "questos-projetos"

  while True:
    opcao = prompt()

    if opcao in {"0", "sair"}:
      logger.info("Encerrando o programa.")
      print("Saindo do programa.")
      break

    elif opcao == "1":
      logger.info("Opção 1 selecionada: PT -> EN")
      print("Opção 1 selecionada: Converter arquivo de Português para Inglês")

    elif opcao == "2":
      logger.info("Opção 2 selecionada: EN -> PT")
      print("Opção 2 selecionada: Converter arquivo de Inglês para Português")

    elif opcao in {"3", "gerar_podcast"}:
      logger.info("Iniciando seleção para gerar podcast.")
      selecao = selecionar_arquivo_projeto(
          pasta_projetos, pasta_audios, apenas_txt=True
      )
      if selecao is None:
        logger.warning("Geração de podcast cancelada pelo usuário.")
        print("Geração de podcast cancelada.")
        continue

      logger.info(
          "Gerando podcast: entrada=%s | saida=%s",
          selecao["entrada"],
          selecao["saida"],
      )
      try:
        gerar_mp3_duas_vozes(selecao["entrada"], selecao["saida"])
      except Exception:
        logger.exception("Falha ao gerar podcast.")
        print("Erro ao gerar podcast. Veja os detalhes acima ou em logs/app.log.")

    elif opcao in {"4", "unificar"}:
      logger.info("Iniciando unificação de código-fonte.")
      selecao = selecionar_origem_unificacao(
          pasta_projetos, pasta_codigo_fonte, pasta_unificados
      )
      if selecao is None:
        logger.warning("Unificação cancelada pelo usuário.")
        print("Unificação cancelada.")
        continue

      try:
        unificar_arquivos(selecao["entrada"], selecao["saida"])
      except Exception:
        logger.exception("Falha ao unificar arquivos.")
        print(
            "Erro ao unificar arquivos. Veja os detalhes acima ou em logs/app.log."
        )

    elif opcao in {"5", "gerar_questionario"}:
      logger.info(
          "Iniciando seleção de arquivo unificado para gerar questionário."
      )
      selecao = selecionar_arquivo_unificado(
          base_dir=base_dir,
          pasta_unificados=pasta_unificados,
      )
      if selecao is None:
        logger.warning("Geração de questionário cancelada pelo usuário.")
        print("Geração de questionário cancelada.")
        continue

      logger.info(
          "Gerando questionário: entrada=%s | saida=%s",
          selecao["entrada"],
          selecao["saida"],
      )
      try:
        gerar_questionario_huggingface(
            caminho_txt=selecao["entrada"],
            arquivo_saida=selecao["saida"],
        )
      except Exception:
        logger.exception("Falha ao gerar questionário.")
        print(
            "Erro ao gerar questionário. Veja os detalhes acima ou em logs/app.log."
        )

    elif opcao in {"6", "listar_repositorios"}:
      logger.info(
          "Iniciando seleção de PDF na pasta: %s",
          pasta_ebooks.resolve(),
      )
      pdfs_escolhidos = selecionar_pdf_ebooks(
          base_dir=base_dir,
          pasta_pdf=pasta_ebooks,
      )
      if not pdfs_escolhidos:
        logger.warning("Nenhum PDF foi selecionado.")
        print("Operação cancelada.")
        continue

      for pdf_escolhido in pdfs_escolhidos:
        logger.info(
            "Extraindo repositório do PDF: %s",
            pdf_escolhido.resolve(),
        )
        try:
          repos = listar_repositorios_ebooks(
              pasta_ebooks=pdf_escolhido.parent,
              arquivo_pdf=pdf_escolhido,
              pasta_modelos_locais=base_dir / "modelos_locais",
          )
          print("\nRepositórios identificados:")
          if repos:
            for repo in repos:
              print(repo)

            baixados = baixar_repositorios_para_pasta(
                repos=repos,
                pasta_destino=pasta_codigo_fonte,
            )
            print("\nRepositórios salvos em codigo-fonte-projetos:")
            for caminho_repo in baixados:
              print(f"- {caminho_repo.resolve()}")
          else:
            print(
                f"\nNão foi encontrado nenhum repositório no PDF"
                f" '{pdf_escolhido.name}'."
            )
            resposta = (
                input(
                    "Deseja gerar o questionário em cima desse PDF? (s/n): "
                )
                .strip()
                .lower()
            )
            if resposta in {"s", "sim", "y", "yes"}:
              logger.info(
                  "Gerando questionário a partir do PDF sem repositório: %s",
                  pdf_escolhido.resolve(),
              )
              caminho_q = gerar_questionario_de_pdf(
                  caminho_pdf=pdf_escolhido,
                  pasta_questionarios=base_dir / "questos-projetos",
              )
              print(f"\nQuestionário salvo em: {caminho_q.resolve()}")
            else:
              print("Geração de questionário a partir do PDF ignorada.")
        except Exception:
          logger.exception(
              "Falha ao identificar ou baixar repositórios do PDF '%s'.",
              pdf_escolhido.name,
            )
          print(
              "Erro ao identificar ou baixar repositórios. Veja os detalhes acima"
              " ou em logs/app.log."
            )


    elif opcao in {"7", "enviar_drive"}:
      logger.info(
          "Iniciando envio de áudios de '%s' para a pasta 'perugntas_tecncias'"
          " no Google Drive.",
          pasta_audios.resolve(),
      )
      try:
        enviados = enviar_audios_gerados_para_drive(
            pasta_audios=pasta_audios,
            nome_pasta_drive="perugntas_tecncias",
            base_dir=base_dir,
        )
        if enviados:
          print(
              "\nÁudios enviados com sucesso para 'perugntas_tecncias' no"
              " Google Drive:"
          )
          for nome_audio in enviados:
            print(f"- {nome_audio}")
        else:
          print("\nNenhum áudio encontrado em audios_gerados para enviar.")
      except Exception:
        logger.exception("Falha ao enviar áudios para o Google Drive.")
        print(
            "Erro ao enviar áudios para o Google Drive. Veja os detalhes acima"
            " ou em logs/app.log."
        )
    else:
      logger.warning("Opção inválida recebida: %s", opcao)
      print("Opção inválida.")


if __name__ == "__main__":
  main()