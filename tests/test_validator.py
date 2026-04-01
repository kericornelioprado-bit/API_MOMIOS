import pytest
import uuid
from datetime import datetime
from adapters.base import RawRecord
from quality.validator import validate_records

@pytest.fixture
def base_record():
    snapshot_id = str(uuid.uuid4())
    scraped_at = datetime.utcnow().isoformat() + "Z"
    return RawRecord(
        snapshot_id=snapshot_id,
        scraped_at=scraped_at,
        sportsbook="caliente",
        sport="nba",
        event_name_raw="Lakers vs Warriors",
        market_type="moneyline",
        selection_raw="Lakers",
        odds_american=-110,
        odds_decimal=1.91
    )

def test_validate_valid_record(base_record):
    """Prueba que un registro válido sea aceptado."""
    result = validate_records([base_record])
    assert result.stats["valid"] == 1
    assert result.stats["quarantine"] == 0
    assert len(result.valid) == 1

def test_validate_r1_odds_american_out_of_range(base_record):
    """R1: Odds entre -99 y 99 deben ir a cuarentena."""
    base_record.odds_american = 50
    result = validate_records([base_record])
    assert result.stats["valid"] == 0
    assert result.stats["quarantine"] == 1
    assert result.quarantine[0]["rejection_reason"] == "odds_american_out_of_range"

def test_validate_r2_odds_decimal_invalid(base_record):
    """R2: Odds decimales <= 1.0 deben ir a cuarentena."""
    base_record.odds_decimal = 0.9
    result = validate_records([base_record])
    assert result.stats["quarantine"] == 1
    assert result.quarantine[0]["rejection_reason"] == "odds_decimal_invalid"

def test_validate_r3_missing_teams(base_record):
    """R3: Eventos con nombres vacíos o muy cortos van a cuarentena."""
    base_record.event_name_raw = "vs"
    result = validate_records([base_record])
    assert result.stats["quarantine"] == 1
    assert result.quarantine[0]["rejection_reason"] == "missing_teams"

def test_validate_r4_prop_missing_player(base_record):
    """R4: Props deben tener nombre de jugador."""
    base_record.market_type = "prop"
    base_record.player_name_raw = None
    base_record.stat_type_raw = "points"
    base_record.line = 25.5
    result = validate_records([base_record])
    assert result.stats["quarantine"] == 1
    assert result.quarantine[0]["rejection_reason"] == "prop_missing_player"

def test_validate_r6_missing_line(base_record):
    """R6: Spread/OU/Prop requieren línea numérica."""
    base_record.market_type = "spread"
    base_record.line = None
    result = validate_records([base_record])
    assert result.stats["quarantine"] == 1
    assert result.quarantine[0]["rejection_reason"] == "missing_line"

def test_validate_r7_deduplication(base_record):
    """R7: Registros idénticos en el mismo snapshot deben eliminarse."""
    result = validate_records([base_record, base_record])
    assert result.stats["valid"] == 1
    assert result.stats["quarantine"] == 1
    assert result.quarantine[0]["rejection_reason"] == "duplicate_in_snapshot"
