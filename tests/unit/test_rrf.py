"""Unit test Reciprocal Rank Fusion: matematika, bobot, dan tie-break."""

from __future__ import annotations

import pytest

from src.retrieval.hybrid_retriever import reciprocal_rank_fusion


def test_satu_sumber_mengikuti_urutan_rank() -> None:
    fused = reciprocal_rank_fusion({"dense": ["a", "b", "c"]}, {"dense": 1.0}, k=60)
    assert [chunk_id for chunk_id, _ in fused] == ["a", "b", "c"]


def test_rumus_sesuai_definisi() -> None:
    fused = dict(reciprocal_rank_fusion({"dense": ["a", "b"]}, {"dense": 1.0}, k=60))
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["b"] == pytest.approx(1 / 62)


def test_dokumen_di_dua_sumber_mengalahkan_satu_sumber() -> None:
    fused = reciprocal_rank_fusion(
        {"dense": ["x", "y"], "sparse": ["y", "z"]},
        {"dense": 1.0, "sparse": 1.0},
        k=60,
    )
    assert fused[0][0] == "y"


def test_bobot_menggeser_peringkat() -> None:
    rankings = {"dense": ["a", "b", "c"], "sparse": ["c", "b", "a"]}
    balanced = [cid for cid, _ in reciprocal_rank_fusion(rankings, {"dense": 1.0, "sparse": 1.0}, k=60)]
    dense_heavy = [cid for cid, _ in reciprocal_rank_fusion(rankings, {"dense": 3.0, "sparse": 1.0}, k=60)]
    assert balanced[0] == "a"
    assert dense_heavy[0] == "a"
    assert balanced[-1] == "b"  # b selalu di posisi tengah


def test_bobot_nol_mengabaikan_sumber() -> None:
    fused = reciprocal_rank_fusion({"dense": ["a"], "sparse": ["b"]}, {"dense": 1.0, "sparse": 0.0}, k=60)
    assert [cid for cid, _ in fused] == ["a"]


def test_k_tidak_valid_ditolak() -> None:
    with pytest.raises(ValueError):
        reciprocal_rank_fusion({"dense": ["a"]}, {"dense": 1.0}, k=0)


def test_daftar_kosong() -> None:
    assert reciprocal_rank_fusion({}, {"dense": 1.0}, k=60) == []


def test_tie_break_deterministik() -> None:
    # "a" dan "b" bertukar posisi 1 dan 2 sehingga skornya identik.
    fused = reciprocal_rank_fusion(
        {"dense": ["a", "b"], "sparse": ["b", "a"]}, {"dense": 1.0, "sparse": 1.0}, k=60
    )
    assert [cid for cid, _ in fused] == ["a", "b"]
