import pytest
import json
from loader.bigquery import BigQueryLoader
from adapters.base import RawRecord

@pytest.fixture
def mock_bq_client(mocker):
    client = mocker.patch("google.cloud.bigquery.Client")
    # Configurar para que devuelva lista vacía (sin errores) por defecto
    client.return_value.insert_rows_json.return_value = []
    return client

@pytest.fixture
def loader(mock_bq_client):
    return BigQueryLoader("test-project", "test-dataset")

def test_load_valid(mocker, loader, mock_bq_client):
    """Prueba la inserción de datos válidos."""
    record = RawRecord("s1", "t1", "cal", "nba", "L v W", "ml", "L", -110, 1.9, None, None, None, None)
    
    loader.load_valid([record])
    
    assert loader.client.insert_rows_json.called
    args, _ = loader.client.insert_rows_json.call_args
    assert args[0] == "test-project.test-dataset.raw_snapshots"
    assert args[1][0]["snapshot_id"] == "s1"

def test_load_quarantine(mocker, loader, mock_bq_client):
    """Prueba la inserción de datos en cuarentena."""
    record = RawRecord("s1", "t1", "cal", "nba", "L v W", "ml", "L", -110, 1.9, None, None, None, None)
    quarantine_data = [{"record": record, "rejection_reason": "test_reason"}]
    
    loader.load_quarantine(quarantine_data)
    
    assert loader.client.insert_rows_json.called
    args, _ = loader.client.insert_rows_json.call_args
    assert args[0] == "test-project.test-dataset.quarantine"
    assert args[1][0]["rejection_reason"] == "test_reason"
    assert "snapshot_id" in json.loads(args[1][0]["raw_data_json"])
