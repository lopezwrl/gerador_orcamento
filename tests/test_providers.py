from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest

from orcatech import comparador
from orcatech.providers import (
    CircuitBreaker,
    affiliate_feed,
    amazon_paapi,
    circuit_breaker,
    mercadolivre_api,
    status_fontes,
)
from orcatech.scrapers.errors import BloqueioLoja


class _FakeResp:
    def __init__(self, status_code, payload=None, text="", headers=None):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text else (json.dumps(payload) if payload is not None else "")
        self.headers = headers or {"Content-Type": "application/json"}

    def json(self):
        return self._payload


@pytest.fixture(autouse=True)
def _limpar_estado_providers(monkeypatch):
    for var in (
        "ML_ACCESS_TOKEN",
        "ML_CLIENT_ID",
        "ML_CLIENT_SECRET",
        "AMAZON_ACCESS_KEY",
        "AMAZON_SECRET_KEY",
        "AMAZON_PARTNER_TAG",
        "AFFILIATE_FEED_PATH",
        "AFFILIATE_FEED_URL",
    ):
        monkeypatch.delenv(var, raising=False)
    mercadolivre_api._limpar_cache_token()
    affiliate_feed._limpar_cache()
    circuit_breaker.resetar()
    yield
    mercadolivre_api._limpar_cache_token()
    affiliate_feed._limpar_cache()
    circuit_breaker.resetar()


def test_mercadolivre_api_oauth_e_busca(monkeypatch):
    monkeypatch.setenv("ML_CLIENT_ID", "app-123")
    monkeypatch.setenv("ML_CLIENT_SECRET", "sec-456")
    assert mercadolivre_api.configurado() is True

    chamadas = []

    class _FakeSession:
        def post(self, url, data=None, timeout=12):
            chamadas.append(("POST", url, data))
            return _FakeResp(200, {"access_token": "tok-abc", "expires_in": 3600})

        def get(self, url, params=None, headers=None, timeout=12):
            chamadas.append(("GET", url, params, headers))
            return _FakeResp(
                200,
                {
                    "results": [
                        {
                            "title": "SSD Kingston NV3 1TB M.2 NVMe",
                            "price": 389.9,
                            "permalink": "https://produto.mercadolivre.com.br/MLB-1",
                            "thumbnail": "http://http2.mlstatic.com/D_123-I.jpg",
                        }
                    ]
                },
            )

    itens = mercadolivre_api.buscar_mercadolivre_api("SSD 1TB", session=_FakeSession())
    assert len(itens) == 1
    assert itens[0]["site"] == "Mercado Livre"
    assert itens[0]["preco"] == 389.9
    assert itens[0]["preco_texto"] == "R$ 389,90"
    assert itens[0]["imagem"] == "https://http2.mlstatic.com/D_123-O.jpg"
    assert itens[0]["fonte"] == "api_oficial"
    assert chamadas[0][0] == "POST"
    assert chamadas[1][3]["Authorization"] == "Bearer tok-abc"


def test_mercadolivre_api_429_levanta_bloqueio(monkeypatch):
    monkeypatch.setenv("ML_ACCESS_TOKEN", "tok-direto")

    class _FakeSession:
        def get(self, *_args, **_kwargs):
            return _FakeResp(429, {})

    with pytest.raises(BloqueioLoja):
        mercadolivre_api.buscar_mercadolivre_api("Mouse Gamer", session=_FakeSession())


def test_amazon_paapi_sigv4_e_parse(monkeypatch):
    monkeypatch.setenv("AMAZON_ACCESS_KEY", "AKIA_TESTE")
    monkeypatch.setenv("AMAZON_SECRET_KEY", "SECRET_TESTE")
    monkeypatch.setenv("AMAZON_PARTNER_TAG", "orcatech-20")
    assert amazon_paapi.configurado() is True

    headers = amazon_paapi.assinar_requisicao_aws4(
        access_key="AKIA_TESTE",
        secret_key="SECRET_TESTE",
        host="webservices.amazon.com.br",
        region="us-east-1",
        payload_str='{"Keywords":"SSD"}',
        agora=datetime(2026, 11, 22, 12, 0, 0, tzinfo=timezone.utc),
    )
    assert headers["X-Amz-Date"] == "20261122T120000Z"
    assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKIA_TESTE/20261122/us-east-1/ProductAdvertisingAPI/aws4_request")
    assert "Signature=" in headers["Authorization"]

    class _FakeSession:
        def post(self, url, data=None, headers=None, timeout=15):
            assert url == "https://webservices.amazon.com.br/paapi5/searchitems"
            assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 ")
            return _FakeResp(
                200,
                {
                    "SearchResult": {
                        "Items": [
                            {
                                "ItemInfo": {"Title": {"DisplayValue": "Monitor LG UltraGear 27 IPS"}},
                                "DetailPageURL": "https://www.amazon.com.br/dp/B0999",
                                "Images": {"Primary": {"Large": {"URL": "https://m.media-amazon.com/img.jpg"}}},
                                "Offers": {"Listings": [{"Price": {"Amount": 1199.9}}]},
                            }
                        ]
                    }
                },
            )

    itens = amazon_paapi.buscar_amazon_paapi("Monitor 27 IPS", session=_FakeSession())
    assert len(itens) == 1
    assert itens[0]["site"] == "Amazon"
    assert itens[0]["preco"] == 1199.9
    assert itens[0]["preco_texto"] == "R$ 1.199,90"
    assert itens[0]["fonte"] == "api_oficial"


def test_affiliate_feed_csv_e_busca(monkeypatch, tmp_path):
    csv_file = tmp_path / "feed.csv"
    csv_file.write_text(
        "loja;nome;preco;link;imagem\n"
        "KaBuM;Teclado Mecânico Redragon Kumara RGB;219,90;https://kabum.com.br/p/1;https://img/1.jpg\n"
        "Magalu;Mouse Sem Fio Logitech M170;69,90;https://magalu.com.br/p/2;https://img/2.jpg\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("AFFILIATE_FEED_PATH", str(csv_file))
    assert affiliate_feed.configurado() is True

    achados = affiliate_feed.buscar_feed_afiliados("Teclado Mecânico Redragon")
    assert len(achados) == 1
    assert achados[0]["site"] == "KaBuM"
    assert achados[0]["preco"] == 219.9
    assert achados[0]["fonte"] == "feed_afiliado"


def test_circuit_breaker_abre_e_protege_comparador(monkeypatch, tmp_path):
    monkeypatch.setattr(comparador, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(comparador, "_cache_valido", lambda _t: False)
    monkeypatch.setattr(comparador, "_salvar_cache", lambda *_: None)

    cb = CircuitBreaker(falhas_para_abrir=2, cooldown_segundos=120)
    assert cb.esta_aberto("amazon") is False
    cb.registrar_bloqueio("amazon")
    assert cb.esta_aberto("amazon") is False
    cb.registrar_bloqueio("amazon")
    assert cb.esta_aberto("amazon") is True
    assert cb.tempo_restante("amazon") > 0
    cb.registrar_sucesso("amazon")
    assert cb.esta_aberto("amazon") is False

    # Integração com comparador: quando o circuito está aberto, nem chama o scraper
    chamadas = []
    monkeypatch.setattr(
        comparador,
        "buscar_amazon",
        lambda _p: chamadas.append(True) or [],
    )
    circuit_breaker.registrar_bloqueio("amazon")
    circuit_breaker.registrar_bloqueio("amazon")

    res = comparador.comparar("SSD 1TB", lojas_incluir={"amazon"}, salvar_cache=False)
    assert chamadas == []
    assert res["lojas_status"]["amazon"] == "blocked"


def test_comparador_prioriza_api_oficial_e_expoe_api_fontes(
    application, client, make_user, login_as, monkeypatch, tmp_path
):
    monkeypatch.setenv("ML_ACCESS_TOKEN", "tok-live")
    monkeypatch.setattr(comparador, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(comparador, "_cache_valido", lambda _t: False)
    monkeypatch.setattr(comparador, "_salvar_cache", lambda *_: None)
    monkeypatch.setattr(
        comparador,
        "buscar_mercadolivre",
        lambda _p: pytest.fail("Não deveria usar Selenium quando ML API está configurada"),
    )
    monkeypatch.setattr(
        mercadolivre_api,
        "buscar_mercadolivre_api",
        lambda _p: [
            {
                "site": "Mercado Livre",
                "nome": "Mouse Gamer Logitech G203",
                "preco": 139.9,
                "preco_texto": "R$ 139,90",
                "imagem": "",
                "link": "https://ml/1",
                "specs": [],
                "fonte": "api_oficial",
            }
        ],
    )

    resultado = comparador.comparar(
        "Mouse Gamer", lojas_incluir={"mercadolivre"}, salvar_cache=False
    )
    assert resultado["lojas_status"]["mercadolivre"] == "success"
    assert len(resultado["produtos"]) == 1
    assert resultado["produtos"][0]["fonte"] == "api_oficial"

    user = make_user("Dev", "dev@empresa.com")
    assert login_as(client, user.email).status_code == 302
    resp_api = client.get("/api/fontes")
    assert resp_api.status_code == 200
    dados = resp_api.get_json()
    ml_info = next(f for f in dados["fontes"] if f["id"] == "mercadolivre")
    assert ml_info["modo"] == "API Oficial"
    assert ml_info["oficial"] is True

    resp_home = client.get("/")
    assert resp_home.status_code == 200
    assert b"API Oficial" in resp_home.data
