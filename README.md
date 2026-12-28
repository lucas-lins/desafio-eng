# Gestão de demandas | Engeconsult

A aplicação importa demandas de uma planilha Excel, permite consultar e manter os registros pelo navegador e apresenta um painel de indicadores alimentado por quatro views SQL.

**React e TypeScript** compõem a interface. O **Nginx** serve a aplicação e encaminha as chamadas de `/api/` para o **FastAPI**. O **PostgreSQL 17** armazena os dados e as sessões. O importador e o Alembic rodam pelo terminal.

[Primeira execução](#primeira-execução) · [Contas de teste](#contas-de-teste) · [Importação](#importação) · [Dashboard](#dashboard-de-insights) · [Consultas SQL](#consultas-sql) · [Testes](#testes) · [Documentação de raciocínio](#documentação-de-raciocínio)

## Primeira execução

Use o PowerShell na raiz do repositório, com o Docker Desktop iniciado, Docker Compose e Python instalados. O ambiente local foi testado com Python 3.15. A imagem da API usa Python 3.14. O Node.js local só é necessário para executar os testes ou o build do frontend fora do Docker.

### 1. Preparar o ambiente Python

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
```

Se abrir outro terminal, defina novamente `$py` com o caminho acima. O [arquivo de dependências](requirements.txt) inclui a API, a leitura de Excel e os testes.

### 2. Criar a configuração local

Na primeira instalação, execute o bloco abaixo. Ele lê o [.env.example](.env.example), gera seis senhas independentes para os bancos, a carga e a API e grava o `.env` sem imprimir os valores. Se o arquivo já existir, mantenha-o e siga para a etapa 3.

```powershell
# O modo exclusivo impede a substituição de um .env existente.
@'
from pathlib import Path
from secrets import token_urlsafe

model = Path(".env.example").read_text(encoding="utf-8")
keys = {"POSTGRES_PASSWORD", "APP_PASSWORD", "API_PASSWORD",
        "POSTGRES_TEST_PASSWORD", "APP_TEST_PASSWORD", "API_TEST_PASSWORD"}
with Path(".env").open("x", encoding="utf-8") as output:
    for line in model.splitlines():
        if line.partition("=")[0] in keys:
            line += token_urlsafe(32)
        print(line, file=output)
'@ | & $py -
```

Mantenha o `.env` fora do Git. As credenciais da plataforma de download são opcionais. As senhas de acesso à interface são escolhidas na etapa seguinte.

### 3. Iniciar o banco e aplicar as migrations

```powershell
docker compose config --quiet
docker compose up -d --wait db
& $py -m alembic -x target=dev upgrade head

# Separar a carga, a API e a leitura das visões analíticas.
& $py -m backend.provision dev
& $py -m backend.provision_api dev
& $py -m backend.provision_bi dev
```

O PostgreSQL fica em `127.0.0.1:5432`. Se a porta estiver ocupada, ajuste `POSTGRES_PORT` no `.env` antes de iniciar o serviço. Dentro do Compose, a API usa `db:5432`.

### Contas de teste

```powershell
& $py -m backend.seed_users dev
```

O terminal solicita e confirma uma senha para cada conta. Escolha **duas senhas diferentes, com pelo menos 15 caracteres cada**. A entrada fica oculta. O comando preserva as contas já existentes e não redefine suas senhas.

| Usuário | Senha para entrar | Permissões |
| --- | --- | --- |
| `admin` | A escolhida para `admin` no comando acima | Consultar, cadastrar, editar, excluir e acessar o painel |
| `viewer` | A escolhida para `viewer` no comando acima | Consultar, filtrar, paginar e acessar o painel |

### 4. Iniciar a aplicação

```powershell
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:8080/api/health
```

Abra [a tela de login](http://127.0.0.1:8080/login). O comando de saúde deve retornar `status` igual a `ok`. Para conferir também a conexão com o banco, entre com uma das contas e abra a listagem. Em uma instalação nova, ela estará vazia até a primeira importação.

Se precisar mudar a porta da interface, ajuste `FRONTEND_PORT` no `.env` e use a nova porta nas URLs. A API atende na rede interna do Compose. O Nginx encaminha `/api/health` para `GET /health` e `/api/demandas` para `GET /demandas`.

## Importação

Escolha uma das duas fontes. Ambas usam a aba `Projetos` e passam pelas mesmas validações.

**Arquivo local.** Ajuste o caminho para a planilha fornecida no desafio.

```powershell
$arquivo = "$HOME\Downloads\download.xlsx"
& $py -m tratamento.importar $arquivo --target dev
```

**Download automático (bônus).** Preencha `ENGECONSULT_USER` e `ENGECONSULT_PASSWORD` no `.env` com o acesso fornecido pela plataforma. O importador autentica, baixa a planilha em memória e tenta encerrar a sessão ao final.

```powershell
& $py -m tratamento.importar --online --target dev
```

Para conferir a idempotência, execute novamente a carga do mesmo arquivo. Se nenhum registro foi excluído entre as execuções, a segunda deve informar `Inseridas: 0`. Na planilha usada durante o desenvolvimento, havia 30 itens únicos, 9 projetos e 5 áreas identificadas.

| Situação | Comportamento |
| --- | --- |
| Mesmo ITEM e dados equivalentes no arquivo | A carga considera uma única ocorrência. |
| Mesmo ITEM e dados divergentes no arquivo | A validação interrompe o lote antes da gravação. |
| ITEM já existente no banco | A carga preserva o registro e as edições feitas pela interface. |
| Cadastro manual | O banco gera um ID e o ITEM de origem fica vazio. |
| Registro importado excluído pela interface | Uma carga posterior pode recriá-lo se o ITEM continuar na planilha. |

A interface exibe e pesquisa pelo **ID interno**. Para demandas importadas, o formulário de edição também mostra o ITEM de origem. O filtro `source_item` continua disponível na API.

## Dashboard de insights

Após importar a planilha, entre como `admin` ou `viewer` e abra a aba [Insights](http://127.0.0.1:8080/insights). O painel mostra a carteira inteira, independentemente dos filtros e da página selecionados em Demandas. Sem registros, a tela informa que a carteira está vazia.

Os cartões mostram o total de demandas, quantas estão ativas, quantas das ativas são críticas e quantos cadastros merecem revisão. São consideradas ativas as demandas em planejamento ou em andamento.

| Indicador | Como interpretar | View de origem |
| --- | --- | --- |
| Demandas por área | Use o seletor para comparar o volume total, o esforço elevado ou a dedicação exclusiva. A seleção afeta apenas este gráfico. | `vw_carteira_area` |
| Concentração por projeto | As barras comparam o número de demandas ativas em até cinco projetos. O texto mostra as ativas em relação ao total de cada projeto. | `vw_concentracao_projeto` |
| Criticidade das ativas | O gráfico agrupa as demandas por impacto e urgência. Quando falta um desses dados, a demanda permanece no total de ativas como não classificada. | `vw_criticidade_demandas` |
| Qualidade dos cadastros | Uma demanda pode gerar vários alertas, mas conta uma única vez no cartão de revisão. A falta de data final, por si só, não indica atraso. | `vw_qualidade_cadastro` |

O navegador consulta `GET /api/insights`. O Nginx encaminha a requisição para a [rota autenticada da API](backend/insights.py), que retorna os indicadores agregados. Se o banco já existia antes da inclusão do painel, execute novamente `& $py -m backend.provision_api dev` para conceder à conta da API acesso de leitura às quatro views.

## Consultas SQL

A [migration das quatro views](backend/migrations/versions/a04c8b71f293_cria_views_analiticas.py) contém as consultas completas. Para explorá-las pelo PostgreSQL do Compose, abra o cliente e execute o bloco SQL abaixo.

```powershell
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

```sql
-- Consultar com o papel de leitura criado por provision_bi.
SET ROLE desafio_bi;
SELECT * FROM vw_carteira_area ORDER BY area, status;
SELECT * FROM vw_concentracao_projeto ORDER BY posicao_ativas, projeto;
SELECT * FROM vw_qualidade_cadastro ORDER BY status;
SELECT * FROM vw_criticidade_demandas ORDER BY pontos DESC NULLS LAST, demanda_id;
RESET ROLE;
```

Digite `\q` para sair. O papel `desafio_bi` não possui login próprio. Para conectar uma ferramenta de BI, conceda esse papel a uma conta de leitura apropriada.

## Testes

### Backend e tratamento

O perfil `test` usa uma instância separada na porta local `15432`. O armazenamento é temporário. Repita a preparação após parar ou recriar `db_test`.

```powershell
docker compose --profile test up -d --wait db_test
& $py -m alembic -x target=test upgrade head
& $py -m backend.provision test
& $py -m backend.provision_api test
& $py -m backend.provision_bi test
& $py -m pytest backend tratamento -q
```

A suíte verifica a carga repetida, o tratamento de conflitos, as migrations, as views, as sessões e as permissões de cada perfil. O [teste de reimportação](tratamento/test_ingestion.py) também verifica se a carga preserva alterações locais.

### Frontend

Com Node.js e npm instalados, execute a partir da raiz. O ambiente local foi testado com Node.js 26 e npm 11.

```powershell
npm --prefix frontend ci
npm --prefix frontend test
npm --prefix frontend run build
```

Os [testes de interface](frontend/tests/App.test.tsx) usam Vitest e respostas simuladas da API. Para conferir a integração real, entre como `admin`, cadastre uma demanda com projeto e status, filtre pelo ID e altere o progresso. Entre como `viewer` e confirme que consegue consultar o registro sem ações de escrita. Volte ao perfil `admin` para excluir o cadastro de teste.

Os [testes da API de insights](backend/tests/test_insights.py) verificam autenticação, acesso pelos dois perfis, carteira vazia e resultados das consultas. Os [testes do painel](frontend/tests/Insights.test.tsx) cobrem também a troca de indicador por área, alertas sobrepostos, falha de carregamento e expiração da sessão.

### Encerrar e retomar

```powershell
# Preservar o volume de desenvolvimento.
docker compose --profile test down
docker compose up -d --wait
```

O volume `pgdata` mantém o banco de desenvolvimento. A opção `down -v` remove esse volume e seus dados.

## Documentação de raciocínio

### 1. Saneamento, modelagem e idempotência

Encontrei variações como `TI`, `T.I` e `T.I.C`, percentuais com vírgula e o texto “SEM DATA FINAL CADASTRADA” em uma coluna de datas. Unifiquei as áreas, converti os percentuais em valores numéricos e representei a ausência de data com `NULL`. Separei projetos e áreas em tabelas próprias para evitar que grafias diferentes fragmentassem os indicadores. Cada demanda tem um ID interno e, quando vem da planilha, um `source_item` textual e único que preserva zeros à esquerda. Valido o lote antes de gravá-lo e consulto os itens existentes antes de criar referências. Assim, a segunda carga do mesmo arquivo insere zero demandas e preserva as edições locais. Essa regra pressupõe que a origem não reutilize o ITEM para outra demanda.

### 2. Insights das views SQL

Escolhi a `vw_carteira_area` para identificar onde se acumulam demandas por status e quantas exigem esforço elevado ou dedicação exclusiva, pois a contagem sozinha não representa a carga de trabalho. A `vw_concentracao_projeto` compara a participação de cada projeto no total com sua posição pelo número de demandas ativas, distinguindo volume histórico de trabalho em curso. A `vw_qualidade_cadastro` mostra quais registros merecem revisão por falta de data final, datas invertidas ou conclusão com progresso ausente ou inferior a 100%. Uma data ausente, por si só, não indica atraso. Para decidir o que analisar primeiro, a `vw_criticidade_demandas` soma impacto e urgência, de 1 a 4 cada, nas demandas em planejamento ou em andamento. Uma soma de 7 ou 8 indica criticidade máxima. Sem um dos critérios, a demanda fica sem classificação.

### 3. Segurança e visão de produção

A API verifica o perfil a cada operação, exige origem válida nas escritas e mantém sessões no PostgreSQL com expiração e revogação no logout. As senhas usam Argon2 e o navegador recebe um cookie `HttpOnly` com `SameSite=Strict`. Para reduzir a exposição de dados pessoais, retirei solicitante, responsável e textos livres das views e das respostas de consulta do perfil `viewer`. Para produção, adotaria HTTPS obrigatório, gestão de segredos, limites de tentativas de login e regras de retenção de dados. Com um milhão de linhas, processaria a carga em lotes, mediria os planos com `EXPLAIN ANALYZE` e avaliaria índices compostos e paginação por cursor. Para atender várias empresas, incluiria o identificador da empresa nas chaves, vínculos e consultas, aplicaria políticas de isolamento por linha no PostgreSQL e testaria tentativas de acesso entre empresas.

### 4. Uso de IA no desenvolvimento

Utilizei o ChatGPT (OpenAI), com apoio do Codex, para discutir decisões de modelagem, gerar e revisar trechos de código e elaborar testes automatizados. Uma das sugestões foi usar o ITEM da planilha como identificador na listagem. Ao testar o cadastro manual, percebi que a nova demanda aparecia sem número, pois apenas os registros importados recebem um ITEM de origem. Adotei o ID interno do banco na listagem e no filtro da API e mantive o ITEM como chave de origem para evitar duplicações na reimportação. Para validar a correção, incluí testes de consulta por ID para demandas cadastradas pela interface e importadas da planilha. Apesar do uso, todas as decisões técnicas foram tomadas por mim.
