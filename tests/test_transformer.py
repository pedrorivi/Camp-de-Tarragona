"""
tests/test_transformer.py
=========================
Tests unitaris per validar la lògica de transformer.py.

Cobreix:
- filter_camp_tarragona: filtratge territorial correcte.
- filter_youth: filtratge per franja d'edat.
- merge_indicators: merge entre dos indicadors.
- normalize_json_response: normalització de JSON.
- save_processed: exportació a CSV (integració mínima).
"""

import pytest
import pandas as pd
from pathlib import Path


# ────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────

@pytest.fixture
def sample_df_territorial():
    """DataFrame amb codis de comarca, incloent-ne de fora del Camp de Tarragona."""
    return pd.DataFrame({
        "codi_comarca": ["01", "02", "03", "04", "05", "99", "10"],
        "nom": ["Alt Camp", "Baix Camp", "Conca de Barberà", "Priorat", "Tarragonès",
                 "Fora", "Fora 2"],
        "any": [2023] * 7,
        "valor": [100, 200, 150, 80, 300, 999, 888],
    })


@pytest.fixture
def sample_df_age():
    """DataFrame amb edats diverses per provar el filtre juvenil."""
    return pd.DataFrame({
        "edat": [15, 16, 25, 35, 36, None],
        "codi_comarca": ["01"] * 6,
        "valor": [1, 2, 3, 4, 5, 6],
    })


@pytest.fixture
def df_atur():
    return pd.DataFrame({
        "codi_comarca": ["01", "02", "03"],
        "any": [2023, 2023, 2023],
        "atur": [10.5, 12.0, 8.3],
    })


@pytest.fixture
def df_salari():
    return pd.DataFrame({
        "codi_comarca": ["01", "02", "04"],
        "any": [2023, 2023, 2023],
        "salari_mitja": [1200, 1350, 1100],
    })


# ────────────────────────────────────────────────────────────
# Tests: filter_camp_tarragona
# ────────────────────────────────────────────────────────────

class TestFilterCampTarragona:
    def test_only_camp_tarragona_rows(self, sample_df_territorial):
        from src.transformer import filter_camp_tarragona
        result = filter_camp_tarragona(sample_df_territorial)
        assert len(result) == 5, "Hauria de retornar 5 comarques del Camp de Tarragona"

    def test_adds_nom_comarca_column(self, sample_df_territorial):
        from src.transformer import filter_camp_tarragona
        result = filter_camp_tarragona(sample_df_territorial)
        assert "nom_comarca" in result.columns

    def test_nom_comarca_values(self, sample_df_territorial):
        from src.transformer import filter_camp_tarragona
        result = filter_camp_tarragona(sample_df_territorial)
        expected = {"Alt Camp", "Baix Camp", "Conca de Barberà", "Priorat", "Tarragonès"}
        assert set(result["nom_comarca"]) == expected

    def test_missing_column_returns_original(self, sample_df_territorial):
        from src.transformer import filter_camp_tarragona
        # Si la columna no existeix, retorna el DataFrame original
        result = filter_camp_tarragona(sample_df_territorial, comarca_col="columna_inexistent")
        assert len(result) == len(sample_df_territorial)


# ────────────────────────────────────────────────────────────
# Tests: filter_youth
# ────────────────────────────────────────────────────────────

class TestFilterYouth:
    def test_filters_by_age_range(self, sample_df_age):
        from src.transformer import filter_youth
        result = filter_youth(sample_df_age, age_min=16, age_max=35)
        # Edats vàlides: 16, 25, 35 → 3 registres (None és exclòs)
        assert len(result) == 3

    def test_excludes_below_min(self, sample_df_age):
        from src.transformer import filter_youth
        result = filter_youth(sample_df_age, age_min=16, age_max=35)
        assert 15 not in result["edat"].values

    def test_excludes_above_max(self, sample_df_age):
        from src.transformer import filter_youth
        result = filter_youth(sample_df_age, age_min=16, age_max=35)
        assert 36 not in result["edat"].values

    def test_missing_age_column_returns_original(self, sample_df_age):
        from src.transformer import filter_youth
        result = filter_youth(sample_df_age, age_col="col_inexistent")
        assert len(result) == len(sample_df_age)


# ────────────────────────────────────────────────────────────
# Tests: merge_indicators
# ────────────────────────────────────────────────────────────

class TestMergeIndicators:
    def test_inner_merge_correct_rows(self, df_atur, df_salari):
        from src.transformer import merge_indicators
        result = merge_indicators(df_atur, df_salari)
        # Inner join: '01' i '02' coincideixen
        assert len(result) == 2

    def test_left_merge_preserves_all_left(self, df_atur, df_salari):
        from src.transformer import merge_indicators
        result = merge_indicators(df_atur, df_salari, how="left")
        assert len(result) == 3

    def test_merged_columns_present(self, df_atur, df_salari):
        from src.transformer import merge_indicators
        result = merge_indicators(df_atur, df_salari)
        assert "atur" in result.columns
        assert "salari_mitja" in result.columns

    def test_missing_merge_key_returns_left(self, df_atur):
        from src.transformer import merge_indicators
        df_bad = pd.DataFrame({"altra_col": [1, 2]})
        result = merge_indicators(df_atur, df_bad, on=["codi_comarca", "any"])
        # Ha de retornar df_left sense modificar
        assert "atur" in result.columns


# ────────────────────────────────────────────────────────────
# Tests: normalize_json_response
# ────────────────────────────────────────────────────────────

class TestNormalizeJsonResponse:
    def test_returns_dataframe(self):
        from src.transformer import normalize_json_response
        raw = {"data": [{"codi": "01", "valor": 100, "any": 2023}]}
        result = normalize_json_response(raw, "atur")
        assert isinstance(result, pd.DataFrame)

    def test_renames_value_column(self):
        from src.transformer import normalize_json_response
        raw = {"data": [{"codi": "01", "valor": 100}]}
        result = normalize_json_response(raw, "atur")
        assert "atur" in result.columns

    def test_empty_data_returns_empty_df(self):
        from src.transformer import normalize_json_response
        result = normalize_json_response({"data": []}, "test")
        assert isinstance(result, pd.DataFrame)
        assert len(result) == 0


# ────────────────────────────────────────────────────────────
# Tests: save_processed (integració mínima)
# ────────────────────────────────────────────────────────────

class TestSaveProcessed:
    def test_saves_csv(self, tmp_path, monkeypatch):
        from src import transformer
        monkeypatch.setattr(transformer, "OUTPUT_DIR", tmp_path)
        df = pd.DataFrame({"codi_comarca": ["01"], "valor": [100]})
        paths = transformer.save_processed(df, "test_output", formats=["csv"])
        assert "csv" in paths
        assert paths["csv"].exists()

    def test_saves_xlsx(self, tmp_path, monkeypatch):
        from src import transformer
        monkeypatch.setattr(transformer, "OUTPUT_DIR", tmp_path)
        df = pd.DataFrame({"codi_comarca": ["01"], "valor": [100]})
        paths = transformer.save_processed(df, "test_output", formats=["xlsx"])
        assert "xlsx" in paths
        assert paths["xlsx"].exists()
