import pytest
from adapters.caliente import CalienteAdapter
from adapters.base import RawRecord

@pytest.mark.asyncio
async def test_caliente_get_event_links(mocker):
    """Prueba la extracción de links de eventos desde la página de deporte."""
    adapter = CalienteAdapter("s1", "t1")
    mock_page = mocker.AsyncMock()
    mock_page.evaluate.return_value = ["https://caliente.mx/es_MX/t/123", "https://caliente.mx/es_MX/t/456"]
    
    links = await adapter._get_event_links(mock_page)
    assert len(links) == 2
    assert "t/123" in links[0] or "t/123" in links[1]

@pytest.mark.asyncio
async def test_extract_record_from_button_moneyline(mocker):
    """Prueba la extracción de un registro desde un botón de Moneyline."""
    adapter = CalienteAdapter("s1", "t1")
    mock_btn = mocker.AsyncMock()
    
    # Simular atributos y contenido
    mock_btn.get_attribute.side_effect = lambda attr: {
        "class": "price price-123-LP seln-123 mkt-456 ev-789",
        "title": "Lakers"
    }.get(attr)
    
    mock_btn.inner_text.side_effect = lambda sel: {
        ".price.us": "-150",
        ".price.dec": "1.67",
        ".seln-hcap": ""
    }.get(sel)
    
    # No es prop (no tiene expander)
    mock_btn.evaluate_handle.return_value = None
    
    record = await adapter._extract_record_from_button(mock_btn, "Lakers vs Warriors", "nba")
    
    assert record is not None
    assert record.odds_american == -150
    assert record.market_type == "unknown" # Porque no detectó prop
    assert record.selection_raw == "Lakers"

@pytest.mark.asyncio
async def test_extract_record_from_button_prop(mocker):
    """Prueba la extracción de un registro desde un botón de Prop de jugador."""
    adapter = CalienteAdapter("s1", "t1")
    mock_btn = mocker.AsyncMock()
    
    mock_btn.get_attribute.side_effect = lambda attr: {
        "class": "price mkt-456 ev-789 seln-123",
        "title": "Over 25.5"
    }.get(attr)
    
    mock_btn.inner_text.side_effect = lambda sel: {
        ".price.us": "-110",
        ".price.dec": "1.91",
        ".seln-hcap": "25.5"
    }.get(sel)
    
    # Mockear que está dentro de una sección de props
    mock_section = mocker.AsyncMock()
    mock_header = mocker.AsyncMock()
    mock_header.inner_text = mocker.AsyncMock(return_value="Total de Puntos del Jugador")
    mock_section.query_selector.return_value = mock_header
    
    # evaluate_handle para .expander.efav-section y .player-props
    mock_btn.evaluate_handle.side_effect = [mock_section, mocker.AsyncMock()]
    
    # evaluate para el nombre del jugador
    mock_btn.evaluate.return_value = "LeBron James"
    
    record = await adapter._extract_record_from_button(mock_btn, "Lakers vs Warriors", "nba")
    
    assert record.market_type == "prop"
    assert record.player_name_raw == "LeBron James"
    assert record.line == 25.5
    assert record.stat_type_raw == "Total de Puntos del Jugador"
