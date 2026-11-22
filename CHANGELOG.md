# Changelog — OrçaTech

Registro consolidado de todas as correções, melhorias arquiteturais e validações (Desktop + Mobile) realizadas no projeto.

---

## [v2.1.0] — 2026-11-22

### Fase 1 — Bugs Críticos, Banco de Dados, Rotas e Segurança
- **Isolamento do banco de dados no `pytest`** (`orcatech/app.py`, `tests/conftest.py`):
  - Corrigido bug crítico onde `conftest.py` alterava `SQLALCHEMY_DATABASE_URI` após `db.init_app(app)` já ter criado a engine vinculada a `instance/orcatech.db`, fazendo `db.drop_all()` apagar todas as tabelas do banco local ao rodar `pytest`.
  - Agora `TESTING=1` força `sqlite://` (em memória) antes da inicialização do SQLAlchemy e `instance/orcatech.db` permanece 100% intacto com as 5 migrations do Alembic aplicadas.
- **Segurança e limpeza**:
  - Removido arquivo `.zip` com código-fonte exposto publicamente em `orcatech/static/vendor/`.
  - Removidos scripts legados de patch por regex da raiz e do pacote.
- **Correções de rotas e concorrência**:
  - `orcatech/monitoramento_routes.py`: corrigido typo na rota `/monitoramentos/alertas/<int:alerta_id>/ler` (antes `<int>alerta_id>`, que impedia marcar alertas como lidos).
  - `orcatech/app.py`:
    - Rota `/rever/<int:indice>` agora injeta `lojas_status` e `solicitante` (corrigindo erro 500 `UndefinedError`) e lê instantaneamente o último cache salvo (`ler_cache_historico`) sem travar a requisição HTTP com scraping síncrono quando o cache tem mais de 6h.
    - Adicionado `_historico_lock` com escrita atômica via arquivo temporário (`os.replace`) em `salvar_historico()`.
    - Adicionado `_jobs_lock` com limpeza automática por TTL (`_limpar_jobs_antigos`) e cópia profunda de `lojas` no streaming SSE (`/stream/<job_id>`).
  - `orcatech/orcamento_routes.py`: context processor `injetar_carrinho_count()` agora injeta também `carrinho_qtds` para exibir badges de quantidade nos cards de resultados.
  - `orcatech/email_service.py`: limite horário de alertas escopado por `usuario_id` quando `orcamento_id is None`; `notificar_aprovadores()` passa a respeitar departamento e alçada (`aprovadores_do_orcamento`) quando `FEATURE_EMPRESARIAL_ENABLED=true`.
  - `orcatech/models.py`: substituído `datetime.utcnow` depreciado por `_utcnow`.

### Fase 2 — Padronização do Frontend, Animação Única e Responsividade (Desktop & Mobile)
- **Sistema de layout unificado**:
  - Criados `orcatech/templates/base.html`, `orcatech/static/css/app.css`, `orcatech/static/css/motion.css` e `orcatech/static/js/motion.js`.
  - Removidos os arquivos conflitantes `animacoes.css`, `nav-motion.css`, `animacoes.js` e `nav-motion.js` (que causavam lag de 230 ms nos cliques e disputavam transições).
  - Sidebar fixa (`height: 100dvh; overflow: hidden`) com rolagem isolada em `.sidebar-nav` (preservando posição via `sessionStorage`) e `.sidebar-footer` fixo na base — o botão **Sair** e a versão nunca somem ao navegar entre páginas.
  - Detecção server-side da página ativa em `_sidebar_nav.html` (sem flash visual no carregamento).
- **Migração completa dos templates**:
  - 13 telas internas migradas para `{% extends 'base.html' %}`: `index.html`, `orcamentos.html`, `relatorios.html`, `carrinho.html`, `fornecedores.html`, `monitoramentos.html` (restaurada integralmente com alertas e gráficos Chart.js de 90 dias), `aprovacoes.html`, `orcamento_detalhe.html`, `usuarios.html`, `empresarial_estrutura.html`, `empresarial_relatorios.html`, `pedidos_compra.html` e `pedido_compra_detalhe.html` (corrigido erro 500).
  - 4 telas standalone alinhadas ao `motion.css` + `motion.js`: `resultados.html`, `aguardando.html`, `orcamento_publico.html` e `login.html`.
- **Polimento Mobile (`390×844`) e Desktop (`1440×900`)**:
  - Ajustado menu drawer mobile em `app.css` para não sofrer sobreposição da `.topbar-mobile`.
  - Ajustada grade responsiva de botões no cabeçalho de `resultados.html` para 2 colunas no mobile sem corte de texto.
  - Corrigida especificidade de `padding-left` nos inputs com ícone em `usuarios.html` e `orcamentos.html`.

### Fase 3 — PDF Executivo em 1 Folha A4 com Curadoria
- **`orcatech/gerar_pdf.py`**:
  - Nova função `selecionar_ofertas_pdf(produtos, limite=6)` que remove outliers extremos (via IQR/mediana) e seleciona uma shortlist executiva equilibrada (**1× Mais Barato**, **1× Opção Premium** realista e **4× Custo-Benefício** próximos à mediana priorizando **diversidade de lojas**), cabendo integralmente em **1 folha A4**.
  - Na tela de resultados (`resultados.html`), o usuário pode escolher `PDF: Top 6 (1 folha)`, `Top 8`, `Top 10` ou marcar manualmente os cards desejados (`chk-pdf`), respeitando também o filtro de lojas ativas.
  - Resumo recalculado com **Mediana de Mercado** e **Economia vs. Mediana** (em vez de `max - min`).
  - Escape XML (`xml.sax.saxutils.escape`) aplicado em todos os campos e sanitização de nome de arquivo (`_slug_arquivo`) para Windows.
- **`orcatech/gerar_pdf_pedido_compra.py`**:
  - Alinhado à mesma paleta visual, tipografia e largura útil (`W`) do orçamento.

### Fase 4 — Filtros de Relevância, Timeouts, Proteção de Cache e Scrapers
- **`orcatech/comparador.py`**:
  - `nvme` adicionado como sinônimo de `ssd` e removido de `_PECAS_ESTRITO`; `"HD SSD"` classificado como `ssd` a partir do primeiro token.
  - `"compativel"` removido de `_ACESSORIOS` e `"pro"` removido de `_STOP` e `_MARCADORES_PARA` (preservando buscas como *iPhone 15 Pro*).
  - Verificação de `_INCOMPAT` restrita ao segmento principal do título (antes de *"para / compatível com"*).
  - Especificações embutidas (*teclado ABNT2*, *webcam HD*, *cabo USB-C*, *fonte*) após a categoria principal não reprovam mais notebooks/periféricos legítimos.
  - Timeout global por busca (`STORE_TIMEOUT_SEGUNDOS = 75`), sanitização de `_cache_path` contra caracteres inválidos/path traversal e proteção para não gravar cache de 6h quando a busca retorna vazia ou com maioria das lojas bloqueadas.
- **Scrapers e Driver Manager**:
  - `driver_manager.py`: limpeza automática (`limpar_perfil_temporario`) dos diretórios `orcatech_chrome_*` em `%TEMP%`.
  - `americanas.py`: `_extrair_preco_card` ignora parcelas (`10x de R$ 79,90`) e cashback para extrair o preço à vista real; `BloqueioLoja` propagado corretamente.
  - `ibyte.py`: corrigido `_fmt_preco` (não divide mais inteiros > 1000 por 100), removido `br` de `Accept-Encoding` e GraphQL migrado para `variables`.
  - `kabum.py`, `terabyte.py`, `amazon.py`, `mercadolivre.py`: URL encoding seguro, remoção de `br` sem Brotli, `set_page_load_timeout(35)` e limpeza de perfil temporário no `finally`.

### Fase 5 — Camada de APIs Oficiais, Feeds de Afiliados e Circuit Breaker
- **Pacote `orcatech/providers/`**:
  - `mercadolivre_api.py`: cliente oficial OAuth2 do Mercado Livre Developers (`ML_CLIENT_ID` + `ML_CLIENT_SECRET` ou `ML_ACCESS_TOKEN`).
  - `amazon_paapi.py`: cliente oficial Amazon PA-API 5.0 com assinatura AWS Signature Version 4 nativa (`AMAZON_ACCESS_KEY`, `AMAZON_SECRET_KEY`, `AMAZON_PARTNER_TAG`).
  - `affiliate_feed.py`: importador de catálogos/feeds CSV e JSON (`AFFILIATE_FEED_PATH`, `AFFILIATE_FEED_URL`) com cache em memória por TTL.
  - `registry.py`: orquestrador de prioridade (**API Oficial → Feed Afiliado → Scraper Fallback**), **Circuit Breaker** por loja (`CIRCUIT_BREAKER_COOLDOWN_SEGUNDOS`) e endpoint/status `status_fontes()` (`/api/fontes` e badges no Dashboard).
