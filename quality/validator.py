from dataclasses import dataclass
from typing import List, Tuple, Dict, Any
import json
from adapters.base import RawRecord

@dataclass
class ValidationResult:
    valid: List[RawRecord]
    quarantine: List[Dict[str, Any]]
    stats: Dict[str, Any]

def validate_records(records: List[RawRecord]) -> ValidationResult:
    """
    Aplica las reglas de sanidad definidas en el PRD (R1-R7).
    R1: Odds americanas abs >= 100
    R2: Odds decimales > 1.0
    R3: Evento tiene equipos
    R4: Props tienen jugador
    R5: Props tienen stat type
    R6: Línea numérica válida
    R7: De-duplicación
    """
    valid = []
    quarantine = []
    reasons_counts = {}

    def add_to_quarantine(record: RawRecord, reason: str):
        quarantine.append({
            "record": record,
            "rejection_reason": reason
        })
        reasons_counts[reason] = reasons_counts.get(reason, 0) + 1

    seen_signatures = set()

    for record in records:
        # R3: Evento tiene equipos (mínimo un separador 'vs' o '@' o nombres no vacíos)
        if not record.event_name_raw or len(record.event_name_raw.strip()) < 5:
            add_to_quarantine(record, "missing_teams")
            continue

        # R1: Odds americanas
        if record.odds_american is not None:
            if abs(record.odds_american) < 100 or record.odds_american == 0:
                add_to_quarantine(record, "odds_american_out_of_range")
                continue
        
        # R2: Odds decimales
        if record.odds_decimal is not None:
            if record.odds_decimal <= 1.0:
                add_to_quarantine(record, "odds_decimal_invalid")
                continue
        
        # R4 & R5: Props
        if record.market_type == "prop":
            if not record.player_name_raw:
                add_to_quarantine(record, "prop_missing_player")
                continue
            if not record.stat_type_raw:
                add_to_quarantine(record, "prop_missing_stat_type")
                continue
        
        # R6: Línea (para spread, over_under, prop)
        if record.market_type in ["spread", "over_under", "prop"]:
            if record.line is None:
                add_to_quarantine(record, "missing_line")
                continue

        # R7: De-duplicación
        # Firma única por registro
        signature = (
            record.sportsbook,
            record.sport,
            record.event_name_raw,
            record.market_type,
            record.selection_raw,
            record.odds_american,
            record.line
        )
        if signature in seen_signatures:
            add_to_quarantine(record, "duplicate_in_snapshot")
            continue
        
        seen_signatures.add(signature)
        valid.append(record)

    stats = {
        "total": len(records),
        "valid": len(valid),
        "quarantine": len(quarantine),
        "reasons": reasons_counts
    }

    return ValidationResult(valid=valid, quarantine=quarantine, stats=stats)
