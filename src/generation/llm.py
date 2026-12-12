"""LLM client + mode offline ekstraktif.

`OfflineExtractiveLLM` bukan LLM: ia menyusun jawaban dengan menyalin kalimat
dari chunk yang benar-benar terambil, lalu menempelkan penanda sumber. Tujuannya
agar sistem tetap bisa didemokan, diuji, dan dievaluasi tanpa API key sekaligus
membuktikan bahwa faithfulness 100% mungkin dicapai ketika model tidak boleh
menambah pengetahuan luar.
"""

from __future__ import annotations

import logging
import math
import re
from typing import Protocol, Sequence

from src.config import Settings
from src.generation.citations import marker_for
from src.generation.prompts import SYSTEM_PROMPT, build_context_block, build_user_prompt
from src.ingestion.parser_chunker import tokenize
from src.schemas import SearchHit

logger = logging.getLogger(__name__)
CITATION_STRIP = re.compile(r"\[[^\]]+\]")


class LLMClient(Protocol):
    name: str

    def answer(self, question: str, hits: Sequence[SearchHit]) -> str: ...


def _fields(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in text.split("\n"):
        line = line.strip()
        if ":" in line:
            key, value = line.split(":", 1)
            out[key.strip().lower()] = value.strip().rstrip(".")
    return out


def _score_sentence(sentence: str, q_tokens: set[str]) -> float:
    s_tokens = set(tokenize(sentence))
    if not s_tokens:
        return 0.0
    return len(q_tokens & s_tokens) / (len(q_tokens) or 1)


class OfflineExtractiveLLM:
    name = "offline-extractive"

    def answer(self, question: str, hits: Sequence[SearchHit]) -> str:
        if not hits:
            return "TIDAK_DITEMUKAN"
        top = hits[0]
        marker = marker_for(top)
        q_tokens = set(tokenize(question))

        if top.doc_type == "sku":
            f = _fields(top.text)
            parts = [
                f"{f.get('nama barang', top.title)} ({f.get('kode sku', top.doc_id)}) "
                f"berstatus {f.get('status aktif', 'tidak tercatat')} dan disimpan di rak "
                f"{f.get('lokasi rak', 'tidak tercatat')} {marker}."
            ]
            if "spesifikasi teknis" in f:
                parts.append(f"Spesifikasi teknis: {f['spesifikasi teknis']} {marker}.")
            if "satuan" in f:
                parts.append(f"Satuan pencatatan: {f['satuan']} {marker}.")
            return " ".join(parts)

        # SOP / regulasi / audit: pilih kalimat dengan skor IDF tertinggi dari
        # 4 chunk teratas. IDF membuat istilah pembeda ("posting", "24", "2%")
        # mengalahkan istilah generik ("GRN", "barang") yang muncul di semua
        # dokumen -- ini yang mencegah jawaban nyasar ke pasal yang salah.
        candidates: list[tuple[str, object]] = []
        for hit in hits[:4]:
            body = hit.text.split("\n", 1)[1] if "\n" in hit.text else hit.text
            body = CITATION_STRIP.sub(" ", body)
            for sentence in re.split(r"(?<=\.)\s+", body):
                sentence = sentence.strip(" -\n")
                if len(sentence) >= 25:
                    candidates.append((sentence, hit))

        if not candidates:
            body = top.text.split("\n", 1)[1] if "\n" in top.text else top.text
            first = re.split(r"(?<=\.)\s+", body.strip())[0]
            return f"{first.rstrip('.')} {marker}."

        df: dict[str, int] = {}
        sentence_tokens: list[set[str]] = []
        for sentence, _hit in candidates:
            toks = set(tokenize(sentence))
            sentence_tokens.append(toks)
            for tok in toks:
                df[tok] = df.get(tok, 0) + 1

        n_sent = len(candidates)
        idf = {tok: math.log((n_sent + 1) / (cnt + 1)) + 1.0 for tok, cnt in df.items()}
        q_weight = sum(idf.get(tok, 1.0) for tok in q_tokens) or 1.0

        rank_of = {id(h): i for i, h in enumerate(hits[:4], start=1)}
        scored: list[tuple[float, str, object]] = []
        for (sentence, hit), toks in zip(candidates, sentence_tokens):
            shared = q_tokens & toks
            if not shared:
                continue
            base = sum(idf.get(tok, 1.0) for tok in shared) / q_weight
            # prior peringkat: kalimat dari chunk peringkat 1 lebih dipercaya
            prior = 0.15 / rank_of.get(id(hit), 4)
            scored.append((round(base + prior, 4), sentence, hit))

        if not scored:
            body = top.text.split("\n", 1)[1] if "\n" in top.text else top.text
            first = re.split(r"(?<=\.)\s+", body.strip())[0]
            return f"{first.rstrip('.')} {marker}."

        scored.sort(key=lambda item: (-item[0], item[1]))
        best = scored[0][0]
        seen: set[str] = set()
        sentences: list[str] = []
        for score, sentence, hit in scored:
            if score < best * 0.55:
                break
            key = sentence.lower()[:60]
            if key in seen:
                continue
            seen.add(key)
            sentences.append(f"{sentence.rstrip('.')} {marker_for(hit)}.")
            if len(sentences) >= 3:
                break
        return " ".join(sentences)


class OpenAILLM:
    def __init__(self, settings: Settings) -> None:
        from openai import OpenAI

        if not settings.openai_api_key:
            raise RuntimeError("LLM_PROVIDER=openai tetapi OPENAI_API_KEY kosong")
        self._client = OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url)
        self._settings = settings
        self.name = f"openai:{settings.llm_model}"

    def answer(self, question: str, hits: Sequence[SearchHit]) -> str:
        context = build_context_block(hits, marker_for)
        resp = self._client.chat.completions.create(
            model=self._settings.llm_model,
            temperature=self._settings.llm_temperature,
            max_tokens=self._settings.llm_max_tokens,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(question, context)},
            ],
        )
        return (resp.choices[0].message.content or "").strip()


def get_llm(settings: Settings) -> LLMClient:
    if settings.openai_api_key:
        try:
            return OpenAILLM(settings)
        except Exception as exc:  # pragma: no cover
            logger.warning("OpenAI LLM gagal disiapkan (%s); fallback ekstraktif", exc)
    return OfflineExtractiveLLM()
