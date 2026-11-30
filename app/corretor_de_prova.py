import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import pdfplumber
import pymupdf as fitz


def normalizar_texto(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", texto).strip().upper()


CONFIG_PROVAS: Dict[str, Dict[str, Any]] = {
    "manha_inspetor_p1_t1": {
        "pdf_prova": "manha-inspetor-cvm-perfil-1-mercado-de-capitaisperfil-1-tipo-1.pdf",
        "pdf_gabarito": "cvm2024_gabarito_definitivo_manha_asdas5c.pdf",
        "pdf_saida": "saida/inspetor_cvm_p1_t1_cor_alterada.pdf",
        "cor_rgb": (0.0, 0.45, 0.15),
    },
    "manha_inspetor_p1_t1_gab2": {
        "pdf_prova": "manha-inspetor-cvm-perfil-1-mercado-de-capitaisperfil-1-tipo-1.pdf",
        "pdf_gabarito": "cvm2024_gabarito_definitivo_manha_asdas5c_2.pdf",
        "pdf_saida": "saida/inspetor_cvm_p1_t1_gab2_cor_alterada.pdf",
        "cor_rgb": (0.0, 0.35, 0.75),
    },
}


@dataclass
class AlternativaPDF:
    letra: str
    texto: str
    rect: fitz.Rect
    page_index: int
    fontsize: float


@dataclass
class QuestaoPDF:
    numero: int
    alternativas: Dict[str, AlternativaPDF] = field(default_factory=dict)
    gabarito: Optional[str] = None


class GabaritoPDFParser:
    """Extrai gabaritos por cargo/tipo lendo tanto tabelas quanto linhas de texto."""

    def extrair_todos(self, caminho_pdf: str) -> Dict[str, Dict[int, str]]:
        gabaritos: Dict[str, Dict[int, str]] = {}
        cargo_atual = "GERAL"
        nums_pendentes: List[int] = []

        with pdfplumber.open(caminho_pdf) as pdf:
            for page in pdf.pages:
                texto = page.extract_text() or ""
                linhas = [l.strip() for l in texto.splitlines() if l.strip()]

                for linha in linhas:
                    norm = normalizar_texto(linha)

                    if "PAGINA" in norm and "DE" in norm:
                        continue

                    if self._eh_cabecalho_cargo(norm):
                        cargo_atual = norm
                        gabaritos.setdefault(cargo_atual, {})
                        nums_pendentes = []
                        continue

                    tokens = re.findall(r"\b(?:\d{1,3}|[A-EX\*])\b", norm)
                    if not tokens:
                        continue

                    # Linha só com números de questão (ex: 1 2 3 ... 20 ou 21 ... 40)
                    if all(t.isdigit() for t in tokens):
                        nums_pendentes = [int(t) for t in tokens]
                        continue

                    # Linha só com letras de resposta logo após linha de números
                    if nums_pendentes and all(re.fullmatch(r"[A-EX\*]", t) for t in tokens):
                        if len(nums_pendentes) == len(tokens):
                            destino = gabaritos.setdefault(cargo_atual, {})
                            for q_num, letra in zip(nums_pendentes, tokens):
                                destino[q_num] = letra
                        nums_pendentes = []

        return {k: v for k, v in gabaritos.items() if v}

    def _eh_cabecalho_cargo(self, norm: str) -> bool:
        return (
            ("INSPETOR" in norm or "ANALISTA" in norm)
            and ("PERFIL" in norm or "TIPO" in norm)
            and len(norm) < 120
        )


class EditorCorRespostaPDF:
    def __init__(self) -> None:
        self.gab_parser = GabaritoPDFParser()

    def _identificar_capa(self, doc: fitz.Document) -> str:
        texto_capa = normalizar_texto(doc[0].get_text("text"))
        m = re.search(
            r"((?:INSPETOR|ANALISTA)\s+CVM\s*-\s*PERFIL\s*\d+.*?TIPO\s*\d+)",
            texto_capa,
        )
        if m:
            return re.sub(r"\s+", " ", m.group(1)).strip()
        return texto_capa[:120]

    def _vincular_gabarito(
        self, id_prova: str, mapa_gabaritos: Dict[str, Dict[int, str]]
    ) -> Tuple[Optional[str], Dict[int, str]]:
        if not mapa_gabaritos:
            return None, {}

        tokens_prova = set(re.findall(r"[A-Z0-9]+", id_prova))
        melhor_chave = None
        melhor_score = -1

        for chave in mapa_gabaritos:
            tokens_chave = set(re.findall(r"[A-Z0-9]+", chave))
            # Penaliza se a prova é INSPETOR e o gabarito é ANALISTA (ou vice-versa)
            if ("INSPETOR" in tokens_prova) != ("INSPETOR" in tokens_chave):
                continue
            score = len(tokens_prova.intersection(tokens_chave))
            if score > melhor_score:
                melhor_score = score
                melhor_chave = chave

        return melhor_chave, mapa_gabaritos.get(melhor_chave, {})

    def _extrair_spans_ordenados(self, page: fitz.Page) -> List[tuple]:
        largura = page.rect.width
        altura = page.rect.height
        meio_x = largura * 0.5
        topo_util = altura * 0.05
        base_util = altura * 0.95

        spans = []
        d = page.get_text("dict")
        for b in d.get("blocks", []):
            if b.get("type") != 0:
                continue
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    txt = s.get("text", "").strip()
                    if not txt:
                        continue
                    x0, y0, x1, y1 = s["bbox"]
                    if y0 < topo_util or y1 > base_util:
                        continue
                    col = 0 if x0 < meio_x else 1
                    spans.append(
                        (
                            col,
                            round(y0, 1),
                            round(x0, 1),
                            fitz.Rect(x0, y0, x1, y1),
                            txt,
                            float(s.get("size", 9.0)),
                        )
                    )

        spans.sort(key=lambda item: (item[0], item[1], item[2]))
        return spans

    def mapear_questoes(self, doc: fitz.Document, gabarito: Dict[int, str]) -> List[QuestaoPDF]:
        questoes_dict: Dict[int, QuestaoPDF] = {}
        questao_atual: Optional[int] = None
        alt_atual: Optional[str] = None

        for page_idx in range(2, len(doc)):
            page = doc[page_idx]
            texto_pag = normalizar_texto(page.get_text("text"))
            if "PROVA DISCURSIVA" in texto_pag or texto_pag.strip() == "RASCUNHO":
                break

            largura = page.rect.width
            meio_x = largura * 0.5
            spans = self._extrair_spans_ordenados(page)

            for col, _, _, rect, txt, size in spans:
                margem_esq = 0.0 if col == 0 else meio_x
                dist_margem = rect.x0 - margem_esq

                # Número da questão isolado próximo à margem da coluna
                if re.fullmatch(r"\d{1,3}", txt) and dist_margem < 120:
                    num = int(txt)
                    if num in gabarito and (questao_atual is None or 0 < num - questao_atual <= 5):
                        questao_atual = num
                        alt_atual = None
                        questoes_dict.setdefault(
                            num,
                            QuestaoPDF(numero=num, gabarito=gabarito.get(num)),
                        )
                        continue

                if questao_atual is None or questao_atual not in questoes_dict:
                    continue

                q_obj = questoes_dict[questao_atual]
                m_alt = re.match(r"^\(?([A-E])\)?$", txt)
                if m_alt and dist_margem < 140:
                    letra = m_alt.group(1)
                    alt_atual = letra
                    q_obj.alternativas[letra] = AlternativaPDF(
                        letra=letra,
                        texto=txt if txt.startswith("(") else f"({letra})",
                        rect=fitz.Rect(rect),
                        page_index=page_idx,
                        fontsize=size,
                    )
                elif alt_atual and alt_atual in q_obj.alternativas:
                    alt_obj = q_obj.alternativas[alt_atual]
                    if abs(rect.y0 - alt_obj.rect.y0) < 12 and rect.x0 < (meio_x if col == 0 else largura):
                        alt_obj.texto = f"{alt_obj.texto} {txt}".strip()
                        alt_obj.rect = alt_obj.rect | rect

        return [questoes_dict[k] for k in sorted(questoes_dict.keys())]

    def _alterar_cor_apenas_resposta(
        self,
        doc: fitz.Document,
        alt: AlternativaPDF,
        cor_rgb: Tuple[float, float, float],
    ) -> None:
        page = doc[alt.page_index]
        area = fitz.Rect(alt.rect.x0 - 1.0, alt.rect.y0 - 1.0, alt.rect.x1 + 1.5, alt.rect.y1 + 1.0)
        page.add_redact_annot(area, fill=(1, 1, 1))
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)

        baseline_y = alt.rect.y1 - max(1.5, alt.fontsize * 0.2)
        page.insert_text(
            fitz.Point(alt.rect.x0, baseline_y),
            alt.texto,
            fontsize=alt.fontsize,
            color=cor_rgb,
        )

    def executar_dicionario(self, config_provas: Dict[str, Dict[str, Any]]) -> None:
        for nome_prova, cfg in config_provas.items():
            pdf_prova = cfg["pdf_prova"]
            pdf_gabarito = cfg["pdf_gabarito"]

            if not Path(pdf_prova).exists() or not Path(pdf_gabarito).exists():
                print(f"[{nome_prova}] Ficheiro não encontrado.")
                continue

            mapa_gabaritos = self.gab_parser.extrair_todos(pdf_gabarito)
            doc = fitz.open(pdf_prova)
            id_prova = self._identificar_capa(doc)
            chave_gab, gabarito = self._vincular_gabarito(id_prova, mapa_gabaritos)

            print(f"\n=== [{nome_prova}] ===")
            print(f"Capa: {id_prova}")
            print(f"Gabaritos lidos: {len(mapa_gabaritos)} | Vinculado: {chave_gab} ({len(gabarito)} itens)")

            questoes = self.mapear_questoes(doc, gabarito)
            cor_rgb = tuple(cfg.get("cor_rgb", (0.0, 0.45, 0.15)))
            coloridas = 0

            for q in questoes:
                if q.gabarito and q.gabarito in q.alternativas:
                    self._alterar_cor_apenas_resposta(doc, q.alternativas[q.gabarito], cor_rgb=cor_rgb)
                    coloridas += 1

            pdf_saida = cfg["pdf_saida"]
            Path(pdf_saida).parent.mkdir(parents=True, exist_ok=True)
            doc.save(pdf_saida)
            doc.close()
            print(f"Questões mapeadas: {len(questoes)} | Alternativas coloridas: {coloridas} -> {pdf_saida}")


if __name__ == "__main__":
    editor = EditorCorRespostaPDF()
    editor.executar_dicionario(CONFIG_PROVAS)