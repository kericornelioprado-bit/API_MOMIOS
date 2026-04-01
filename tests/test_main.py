import pytest
import asyncio
from main import run_scraper
from verifier.schedule_check import VolumeStatus
from quality.validator import ValidationResult

@pytest.mark.asyncio
async def test_run_scraper_full_flow(mocker):
    """Prueba el flujo completo de main.py mockeando Playwright y servicios externos."""
    # Mockear Playwright
    mocker.patch("main.async_playwright")
    mocker.patch("main.create_stealth_context")
    
    # Mockear el adapter de Caliente
    mock_adapter = mocker.patch("main.CalienteAdapter")
    mock_adapter.return_value.scrape = mocker.AsyncMock(return_value=([], []))
    
    # Mockear el validador
    mocker.patch("main.validate_records", return_value=ValidationResult(valid=[], quarantine=[], stats={"total": 0, "valid": 0, "quarantine": 0, "reasons": {}}))
    
    # Mockear el verificador de volumen
    mocker.patch("main.check_volume", return_value=VolumeStatus(status="OK", details={}))
    
    # Mockear BigQueryLoader
    mock_loader = mocker.patch("main.BigQueryLoader")
    
    # Mockear EmailService
    mock_email = mocker.patch("main.EmailService")
    
    # Ejecutar orquestador
    await run_scraper()
    
    # Verificar que se llamaron a los servicios clave
    assert mock_adapter.called
    assert mock_loader.called
    assert mock_email.called
    assert mock_email.return_value.send_report.called

@pytest.mark.asyncio
async def test_run_scraper_exception_handling(mocker):
    """Prueba que las excepciones críticas envíen email de error y salgan con sys.exit(1)."""
    mocker.patch("main.async_playwright", side_effect=RuntimeError("Fallo fatal"))
    mock_email = mocker.patch("main.EmailService")
    mock_exit = mocker.patch("sys.exit")
    
    await run_scraper()
    
    assert mock_email.return_value.send_critical_error.called
    mock_exit.assert_called_with(1)
