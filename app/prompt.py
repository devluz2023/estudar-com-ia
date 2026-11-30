def prompt() -> str:
  while True:
    print("\nO que você quer fazer?")
    print("1 - Converter arquivo de Português para Inglês")
    print("2 - Converter arquivo de Inglês para Português")
    print("3 - Gerar podcast / entrevista em MP3 (duas vozes)")
    print("4 - Unificar arquivos de código-fonte")
    print("5 - Gerar questionário (Q&A com Hugging Face)")
    print("6 - Listar repositórios dos ebooks (NLP / Hugging Face)")
    print("0 - Sair")

    opcao = input("Escolha uma opção: ").strip().lower()
    if opcao in {
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "0",
        "sair",
        "gerar_podcast",
        "unificar",
        "gerar_questionario",
        "listar_repositorios",
    }:
      return opcao

    print("Opção inválida. Escolha entre 1, 2, 3, 4, 5, 6 ou 0.")