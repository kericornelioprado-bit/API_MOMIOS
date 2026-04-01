from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional
from playwright.async_api import BrowserContext

@dataclass
class RawRecord:
    """Contrato entre adapters y el resto del sistema.
    Todos los campos *_raw se almacenan tal cual vienen del sitio."""
    
    snapshot_id: str           # UUID del snapshot
    scraped_at: str            # ISO 8601 UTC
    sportsbook: str            # 'caliente', 'betway'
    sport: str                 # 'nba', 'mlb', 'nfl'
    event_name_raw: str        # "Lakers vs Warriors"
    market_type: str           # 'moneyline', 'spread', 'over_under', 'prop'
    selection_raw: str         # "Lakers ML", "LeBron James Over 25.5"
    odds_american: Optional[int] = None  # -110, +250
    odds_decimal: Optional[float] = None # 1.91, 3.50
    line: Optional[float] = None         # -3.5, 220.5, 25.5
    player_name_raw: Optional[str] = None  # "LeBron James" (NULL para mercados de equipo)
    stat_type_raw: Optional[str] = None    # "points", "rebounds" (NULL para mercados de equipo)
    metadata_json: Optional[str] = None    # JSON string con datos extra

class BaseAdapter(ABC):
    """Contrato que cada casa de apuestas implementa."""
    
    @abstractmethod
    async def scrape(self, context: BrowserContext) -> tuple[list[RawRecord], list[str]]:
        """
        Retorna:
          - list[RawRecord]: registros extraídos exitosamente.
          - list[str]: errores no fatales (eventos que fallaron individualmente).
        """
        pass
