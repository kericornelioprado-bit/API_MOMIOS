import pytest
from stealth.context_factory import create_stealth_context, init_page

@pytest.mark.asyncio
async def test_create_stealth_context_no_proxy(mocker):
    """Prueba la creación del contexto sin proxy."""
    mock_browser = mocker.AsyncMock()
    mock_browser.new_context = mocker.AsyncMock()
    
    config = {"proxy": None}
    context = await create_stealth_context(mock_browser, config)
    
    # Verificar que se llamó con el UA aleatorio y sin proxy
    mock_browser.new_context.assert_called_once()
    args, kwargs = mock_browser.new_context.call_args
    assert "user_agent" in kwargs
    assert kwargs["proxy"] is None

@pytest.mark.asyncio
async def test_create_stealth_context_with_proxy(mocker):
    """Prueba la creación del contexto con proxy configurado."""
    mock_browser = mocker.AsyncMock()
    mock_browser.new_context = mocker.AsyncMock()
    
    proxy_cfg = {"server": "http://proxy.com", "username": "user", "password": "pass"}
    config = {"proxy": proxy_cfg}
    
    await create_stealth_context(mock_browser, config)
    
    args, kwargs = mock_browser.new_context.call_args
    assert kwargs["proxy"] == proxy_cfg

@pytest.mark.asyncio
async def test_init_page_stealth(mocker):
    """Prueba la inicialización de página con aplicación de stealth."""
    mock_context = mocker.AsyncMock()
    mock_page = mocker.AsyncMock()
    mock_context.new_page.return_value = mock_page
    
    # Mockear stealth_async si está presente
    mocker.patch("stealth.context_factory.stealth_async", mocker.AsyncMock())
    
    page = await init_page(mock_context)
    
    assert mock_context.new_page.called
    assert page == mock_page
