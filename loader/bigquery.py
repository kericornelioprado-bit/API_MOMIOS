from google.cloud import bigquery
from typing import List, Dict, Any
import json
from adapters.base import RawRecord

class BigQueryLoader:
    def __init__(self, project_id: str, dataset_id: str):
        self.client = bigquery.Client(project=project_id)
        self.dataset_id = dataset_id
        self.raw_table = f"{project_id}.{dataset_id}.raw_snapshots"
        self.quarantine_table = f"{project_id}.{dataset_id}.quarantine"

    def load_valid(self, records: List[RawRecord]):
        """Carga registros válidos a odds.raw_snapshots."""
        if not records:
            return
        
        rows = [self._record_to_dict(r) for r in records]
        
        errors = self.client.insert_rows_json(self.raw_table, rows)
        if errors:
            raise Exception(f"Errores insertando en raw_snapshots: {errors}")

    def load_quarantine(self, quarantine_data: List[Dict[str, Any]]):
        """Carga registros fallidos a odds.quarantine."""
        if not quarantine_data:
            return
        
        rows = []
        for item in quarantine_data:
            record = item["record"]
            rows.append({
                "snapshot_id": record.snapshot_id,
                "scraped_at": record.scraped_at,
                "sportsbook": record.sportsbook,
                "raw_data_json": json.dumps(self._record_to_dict(record)),
                "rejection_reason": item["rejection_reason"]
            })

        errors = self.client.insert_rows_json(self.quarantine_table, rows)
        if errors:
            raise Exception(f"Errores insertando en quarantine: {errors}")

    def _record_to_dict(self, r: RawRecord) -> Dict[str, Any]:
        return {
            "snapshot_id": r.snapshot_id,
            "scraped_at": r.scraped_at,
            "sportsbook": r.sportsbook,
            "sport": r.sport,
            "event_name_raw": r.event_name_raw,
            "market_type": r.market_type,
            "selection_raw": r.selection_raw,
            "odds_american": r.odds_american,
            "odds_decimal": r.odds_decimal,
            "line": r.line,
            "player_name_raw": r.player_name_raw,
            "stat_type_raw": r.stat_type_raw,
            "metadata_json": r.metadata_json
        }
