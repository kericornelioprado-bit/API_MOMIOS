import pytest
from notifier.email_service import EmailService
from verifier.schedule_check import VolumeStatus

@pytest.fixture
def email_service():
    return EmailService("smtp.test.com", 587, "user@test.com", "pass", "dest@test.com")

def test_send_report_success(mocker, email_service):
    """Prueba el envío de un reporte exitoso (mockeando el envío real)."""
    mock_send = mocker.patch.object(EmailService, "_send_email")
    
    vol_status = VolumeStatus(status="OK", details={"nba": {"scraped": 10, "expected": 10, "pct": 100, "status": "OK"}})
    
    email_service.send_report(valid_count=100, quarantine_count=0, errors=[], volume_status=vol_status, duration="1m")
    
    assert mock_send.called
    args, _ = mock_send.call_args
    assert "Snapshot OK" in args[0]
    assert "Registros Válidos: 100" in args[1]

def test_send_report_warning_degraded(mocker, email_service):
    """Prueba el envío de un reporte con warning por degradación."""
    mock_send = mocker.patch.object(EmailService, "_send_email")
    
    vol_status = VolumeStatus(status="DEGRADED", details={"nba": {"scraped": 2, "expected": 10, "pct": 20, "status": "DEGRADED"}})
    
    email_service.send_report(valid_count=20, quarantine_count=0, errors=[], volume_status=vol_status, duration="1m")
    
    assert mock_send.called
    assert "WARNING" in mock_send.call_args[0][0]

def test_send_critical_error(mocker, email_service):
    """Prueba el envío de una alerta crítica."""
    mock_send = mocker.patch.object(EmailService, "_send_email")
    
    email_service.send_critical_error("RuntimeError", "Stacktrace data")
    
    assert mock_send.called
    assert "CRITICAL" in mock_send.call_args[0][0]
