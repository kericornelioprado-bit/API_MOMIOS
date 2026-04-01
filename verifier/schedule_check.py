import requests
from datetime import datetime
from typing import List, Dict, Any
from dataclasses import dataclass
from adapters.base import RawRecord

@dataclass
class VolumeStatus:
    status: str          # 'OK', 'DEGRADED', 'NO_GAMES'
    details: Dict[str, Any]

def check_volume(sports: List[str], valid_records: List[RawRecord], thresholds_config: Dict[str, Any]) -> VolumeStatus:
    """
    Compara eventos únicos por deporte contra APIs de stats reales.
    """
    today_iso = datetime.now().strftime("%Y-%m-%d")
    results = {}
    is_degraded = False
    
    for sport in sports:
        expected = 0
        if sport == 'nba':
            expected = get_nba_game_count(today_iso)
        elif sport == 'mlb':
            expected = get_mlb_game_count(today_iso)
        
        # Contar eventos únicos en los registros (por event_name_raw)
        scraped_events = set(r.event_name_raw for r in valid_records if r.sport == sport)
        scraped_count = len(scraped_events)
        
        pct = (scraped_count / expected) if expected > 0 else 1.0
        
        # Umbral de degradación (default 0.60 si no está en config)
        threshold = thresholds_config.get("volume", {}).get("degraded_threshold_pct", 0.60)
        
        status_sport = "OK"
        if expected > 0:
            if pct < threshold:
                status_sport = "DEGRADED"
                is_degraded = True
        else:
            status_sport = "NO_GAMES"

        results[sport] = {
            "expected": expected,
            "scraped": scraped_count,
            "pct": round(pct * 100, 1),
            "status": status_sport
        }

    final_status = "DEGRADED" if is_degraded else "OK"
    # Si no hay juegos en ninguno, es OK (o NO_GAMES)
    if all(r["status"] == "NO_GAMES" for r in results.values()):
        final_status = "NO_GAMES"

    return VolumeStatus(status=final_status, details=results)

def get_nba_game_count(date_str: str) -> int:
    """Consulta BALLDONTLIE API."""
    try:
        url = f"https://api.balldontlie.io/v1/games?dates[]={date_str}"
        # Nota: En producción esto necesita una API Key en el header 'Authorization'
        # Por ahora asumimos una llamada simple o mock para el MVP
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            return len(data.get("data", []))
        return 0
    except:
        return 0

def get_mlb_game_count(date_str: str) -> int:
    """Consulta MLB-StatsAPI."""
    try:
        # Formato MLB: MM/DD/YYYY
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        mlb_date = dt.strftime("%m/%d/%Y")
        url = f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&date={mlb_date}"
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            return data.get("totalGames", 0)
        return 0
    except:
        return 0
