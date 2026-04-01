import pytest
import requests
from verifier.schedule_check import get_nba_game_count, get_mlb_game_count

def test_get_nba_game_count_success(mocker):
    """Prueba el conteo de juegos NBA con respuesta exitosa."""
    mock_resp = mocker.Mock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"data": [{"id": 1}, {"id": 2}]}
    mocker.patch("requests.get", return_value=mock_resp)
    
    count = get_nba_game_count("2026-04-01")
    assert count == 2

def test_get_nba_game_count_error(mocker):
    """Prueba el manejo de errores en la API de NBA."""
    mocker.patch("requests.get", side_effect=Exception("Timeout"))
    count = get_nba_game_count("2026-04-01")
    assert count == 0

def test_get_mlb_game_count_success(mocker):
    """Prueba el conteo de juegos MLB con respuesta exitosa."""
    mock_resp = mocker.Mock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"totalGames": 5}
    mocker.patch("requests.get", return_value=mock_resp)
    
    count = get_mlb_game_count("2026-04-01")
    assert count == 5
