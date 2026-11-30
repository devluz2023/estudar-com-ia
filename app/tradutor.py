import time
from pathlib import Path
from deep_translator import GoogleTranslator, MyMemoryTranslator
from deep_translator.exceptions import TooManyRequests


def dividir_em_blocos(texto: str, tamanho_maximo: int = 2500) -> list[str]:
    """Divide o texto por parágrafos respeitando um limite seguro de caracteres."""
    paragrafos = [linha.strip() for linha in texto.splitlines() if linha.strip()]
    blocos: list[str] = []
    bloco_atual = ""

    for paragrafo in paragrafos:
        candidato = f"{bloco_atual}\n\n{paragrafo}" if bloco_atual else paragrafo
        if len(candidato) <= tamanho_maximo:
            bloco_atual = candidato
        else:
            if bloco_atual:
                blocos.append(bloco_atual)
            if len(paragrafo) > tamanho_maximo:
                for i in range(0, len(paragrafo), tamanho_maximo):
                    blocos.append(paragrafo[i : i + tamanho_maximo])
                bloco_atual = ""
            else:
                bloco_atual = paragrafo

    if bloco_atual:
        blocos.append(bloco_atual)

    return blocos


def traduzir_bloco_com_retry(
    bloco: str,
    max_tentativas: int = 4,
    pausa_base: float = 3000.0,
    usar_fallback: bool = True,
) -> str:
    """Tenta traduzir via GoogleTranslator com backoff; opcionalmente usa MyMemory."""
    google = GoogleTranslator(source="pt", target="en")

    for tentativa in range(1, max_tentativas + 1):
        try:
            resultado = google.translate(bloco)
            if resultado:
                return resultado
        except TooManyRequests:
            espera = pausa_base * (2 ** (tentativa - 1))
            print(
                f"Limite atingido no Google. Aguardando {espera:.1f}s "
                f"(tentativa {tentativa}/{max_tentativas})..."
            )
            time.sleep(espera)
        except Exception as exc:
            espera = pausa_base * tentativa
            print(f"Erro temporário ({exc}). Tentando novamente em {espera:.1f}s...")
            time.sleep(espera)

    if usar_fallback:
        print("Google ainda limitando. Tentando tradutor alternativo (MyMemory)...")
        partes = [bloco[i : i + 450] for i in range(0, len(bloco), 450)]
        mymemory = MyMemoryTranslator(source="pt-BR", target="en-US")
        traducoes_alt = []
        total_partes = len(partes)
        for idx_parte, parte in enumerate(partes, start=1):
            traducoes_alt.append(mymemory.translate(parte))
            pct_parte = (idx_parte / total_partes) * 100
            print(f"  Fallback MyMemory: {pct_parte:.1f}% ({idx_parte}/{total_partes})")
            time.sleep(1.0)
        return " ".join(traducoes_alt)

    raise TooManyRequests("Não foi possível traduzir o bloco após várias tentativas.")


def traduzir_arquivo_pt_para_en(
    caminho_entrada: str = "artigos.txt",
    caminho_saida: str = "artigos_en.txt",
    intervalo_entre_blocos: float = 1000,
) -> str:
    entrada = Path(caminho_entrada)
    if not entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {entrada.resolve()}")

    texto_pt = entrada.read_text(encoding="utf-8").strip()
    if not texto_pt:
        raise ValueError(f"O arquivo '{caminho_entrada}' está vazio.")

    blocos = dividir_em_blocos(texto_pt, tamanho_maximo=2500)
    total_blocos = len(blocos)
    traducoes: list[str] = []
    saida = Path(caminho_saida)

    print(f"Iniciando tradução de {total_blocos} bloco(s)...")

    for indice, bloco in enumerate(blocos, start=1):
        print(f"Traduzindo bloco {indice}/{total_blocos}...")
        traducao = traduzir_bloco_com_retry(bloco)
        traducoes.append(traducao)

        # Salva progresso a cada bloco para não perder o que já foi traduzido
        saida.write_text("\n\n".join(traducoes), encoding="utf-8")

        porcentagem = (indice / total_blocos) * 100
        print(f"Progresso: {porcentagem:.1f}% ({indice}/{total_blocos} blocos concluídos)")

        if indice < total_blocos:
            time.sleep(intervalo_entre_blocos)

    texto_en = "\n\n".join(traducoes)
    print(f"Tradução concluída (100.0%)! Salvo em: {saida.resolve()}")
    return texto_en


if __name__ == "__main__":
    traduzir_arquivo_pt_para_en("artigo.txt", "artigos_en.txt")