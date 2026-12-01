# Pipeline APAC: pluviometria mensal (Recife)

Pipeline de engenharia de dados que leva o histórico de chuva mensal das estações da APAC (Agência Pernambucana de Águas e Clima) até um banco MongoDB, com dados limpos, validados e prontos para consulta.

## Visão geral

```mermaid
flowchart LR
  A["Portal de dados da APAC<br/>histórico pluviométrico"] --> B["historico_pluvio_mensal_01_01_2024_a_15_07_2026.xlsx"]
  B --> C["normalizar_apac.py<br/>limpeza + validação"]
  C --> D["ingestao_mongo.py<br/>upsert em lotes"]
  D --> E[("MongoDB Atlas<br/>apac_pluviometria.chuva_mensal")]
E --> F["Dashboard GEVACZ"]
```

## Etapas da pipeline

1. **Extração.** Os dados vêm do portal de dados abertos da APAC, na página de histórico pluviométrico: <http://dados.apac.pe.gov.br:41120/boletins/historico-pluviometrico/>. A planilha é baixada em `.xlsx`, com o período no nome do arquivo (por exemplo, `historico_pluvio_mensal_01_01_2024_a_15_07_2026.xlsx`).
2. **Normalização** (`normalizar_apac.py`). Lê cada planilha (uma linha por estação e ano, com uma coluna por mês) e gera **um documento por estação, ano e mês**.
   - Converte números no formato brasileiro (`1.234,5` vira `1234.5`).
   - Valores como `s/d`, `-` ou vazio viram `null`, sem derrubar o arquivo.
   - Valida o ano (1900 a 2100), a chuva (não negativa) e as coordenadas (faixa válida e diferente de 0,0).
   - Só grava o campo GeoJSON `localizacao` quando a coordenada é válida.
   - Confere se as colunas obrigatórias existem, ignorando acento, espaços e maiúsculas.
   - Conta linhas lidas, linhas ignoradas, valores inválidos e coordenadas inválidas, e mostra avisos.
3. **Ingestão** (`ingestao_mongo.py`). Grava no MongoDB com `UpdateOne(..., upsert=True)` em lotes de 1000. Um índice único em `(codigo_gmmc, ano, mes)` garante **idempotência**: rodar de novo não duplica dados.

## Tecnologias

| Camada | Ferramenta |
|---|---|
| Fonte de dados | Portal de dados da APAC (planilhas `.xlsx`) |
| Linguagem | Python 3 |
| Leitura de planilhas | openpyxl |
| Banco de dados | MongoDB Atlas (NoSQL, orientado a documentos) |
| Driver | pymongo |
| Configuração | python-dotenv (arquivo `.env`) |

## Modelo de dados

Banco `apac_pluviometria`, coleção `chuva_mensal`. Cada documento representa uma estação em um mês:

```json
{
  "codigo_gmmc": "261160620A",
  "estacao": "[CEMADEN] Porto",
  "municipio": "Recife",
  "bacia": "Capibaribe",
  "latitude": -8.054,
  "longitude": -34.873,
  "localizacao": { "type": "Point", "coordinates": [-34.873, -8.054] },
  "ano": 2024,
  "mes": 1,
  "competencia": "2024-01",
  "chuva_mm": 0.6,
  "origem_arquivo": "historico_pluvio_mensal_01_01_2024_a_15_07_2026.xlsx",
  "synced_at": "2026-12-01T21:51:55Z"
}
```

Meses sem medição ficam com `chuva_mm: null`, o que diferencia "sem dado" de "não choveu" (`0.0`).

## Como executar

1. Crie e ative o ambiente virtual e instale as dependências:
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Crie um arquivo `.env` na pasta (veja `.env.example`):
   ```
   MONGO_URI=mongodb+srv://USUARIO:SENHA@SEU-CLUSTER.mongodb.net/?retryWrites=true&w=majority
   MONGO_DB=apac_pluviometria
   MONGO_COLLECTION=chuva_mensal
   ```
   `MONGO_DB` e `MONGO_COLLECTION` são opcionais.
3. Baixe a planilha no portal da APAC (link na etapa 1) e coloque os arquivos `historico_pluvio_mensal_*.xlsx` na mesma pasta dos scripts.
4. Libere o seu IP em **Network Access** no MongoDB Atlas.
5. Execute:
   ```powershell
   python ingestao_mongo.py
   ```
   A saída mostra, por arquivo, quantos documentos foram inseridos e atualizados, quantas linhas foram ignoradas e o total na coleção.

Para testar só a normalização, sem banco: `python normalizar_apac.py`.

## Segurança

O arquivo `.env` (senha do banco) **não vai para o GitHub**: ele está no `.gitignore`. Use o `.env.example` como modelo.

## Produtos gerados a partir dos dados

**Dashboard GEVACZ.** Consome a coleção `chuva_mensal` do MongoDB Atlas para cruzar com a contagem de ovos de mosquitos coletados em ovitrampas, feita por agentes de laboratório. Os campos mais usados são `competencia`, `chuva_mm`, `municipio` e `localizacao`.
