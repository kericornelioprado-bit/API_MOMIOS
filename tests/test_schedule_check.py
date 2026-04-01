import pytest
from verifier.schedule_check import check_volume
from adapters.base import RawRecord

@pytest.fixture
def mock_thresholds():
    return {"volume": {"degraded_threshold_pct": 0.60}}

def test_check_volume_ok(mocker, mock_thresholds):
    """Prueba que el volumen sea OK si el scrap supera el umbral."""
    # Mockear las funciones de conteo de juegos
    mocker.patch("verifier.schedule_check.get_nba_game_count", return_value=10)
    mocker.patch("verifier.schedule_check.get_mlb_game_count", return_value=15)
    
    # Simular 7 eventos NBA scrapeados (70% de 10)
    records = [
        RawRecord(snapshot_id="1", scraped_at="1", sportsbook="c", sport="nba", 
                  event_name_raw=f"Event {i}", market_type="ml", selection_raw="s")
        for i in range(7)
    ]
    
    status = check_volume(["nba"], records, mock_thresholds)
    assert status.status == "OK"
    assert status.details["nba"]["scraped"] == 7
    assert status.details["nba"]["pct"] == 70.0

def test_check_volume_degraded(mocker, mock_thresholds):
    """Prueba que el volumen sea DEGRADED si está debajo del 60%."""
    mocker.patch("verifier.schedule_check.get_nba_game_count", return_value=10)
    
    # Solo 3 eventos NBA (30% de 10)
    records = [
        RawRecord(snapshot_id="1", scraped_at="1", sportsbook="c", sport="nba", 
                  event_name_raw=f"Event {i}", market_type="ml", selection_raw="s")
        for i in range(3)
    ]
    
    status = check_volume(["nba"], records, mock_thresholds)
    assert status.status == "DEGRADED"
    assert status.details["nba"]["status"] == "DEGRADED"

def test_check_volume_no_games(mocker, mock_thresholds):
    """Prueba el estado NO_GAMES cuando la API reporta 0 juegos programados."""
    mocker.patch("verifier.schedule_check.get_nba_game_count", return_value=0)
    
    status = check_volume(["nba"], [], mock_thresholds)
    assert status.status == "NO_GAMES"
    assert status.details["nba"]["status"] == "NO_GAMES"
