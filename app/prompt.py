def prompt() -> str:
  while True:
    print("\nO que você quer fazer?")
    print("1 - Converter arquivo de Português para Inglês")
    print("2 - Converter arquivo de Inglês para Português")
    print("3 - Gerar podcast / entrevista em MP3 (duas vozes)")
    print("4 - Unificar arquivos de código-fonte")
    print("5 - Gerar questionário (Q&A com Hugging Face)")
    print("6 - Listar/baixar repositórios dos PDFs (ou gerar Q&A do PDF)")
    print(
        "7 - Enviar áudios gerados para o Google Drive"
        " (perugntas_tecncias)"
    )
    print("0 - Sair")

    opcao = input("Escolha uma opção: ").strip().lower()
    if opcao in {
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "0",
        "sair",
        "gerar_podcast",
        "unificar",
        "gerar_questionario",
        "listar_repositorios",
        "enviar_drive",
    }:
      return opcao

    print("Opção inválida. Escolha entre 1, 2, 3, 4, 5, 6, 7 ou 0.")