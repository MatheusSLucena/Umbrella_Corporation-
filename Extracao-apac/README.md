# Pipeline APAC: pluviometria mensal (Recife)

Pipeline de engenharia de dados que leva o histórico de chuva mensal das estações da APAC (Agência Pernambucana de Águas e Clima) até um banco MongoDB, com dados limpos, validados e prontos para consulta.

# Visão Geral

1. **Extração.**: http://dados.apac.pe.gov.br:41120/boletins/historico-pluviometrico/
2. **Normalização** normalizar_apac.py. Lê cada planilha (uma linha por estação e ano, com uma coluna por mês) e gera um documento por estação, ano e mês.
   - Converte números no formato brasileiro (`1.234,5` vira `1234.5`).
   - Valores como `s/d`, `-` ou vazio viram `null`, sem derrubar o arquivo.
   - Valida o ano (1900 a 2100), a chuva (não negativa) e as coordenadas (faixa válida e diferente de 0,0).
   - Só grava o campo GeoJSON `localizacao` quando a coordenada é válida.
   - Confere se as colunas obrigatórias existem, ignorando acento, espaços e maiúsculas.
   - Conta linhas lidas, linhas ignoradas, valores inválidos e coordenadas inválidas, e mostra avisos.
3. **Ingestão** (`ingestao_mongo.py`). Grava no MongoDB com `UpdateOne(..., upsert=True)` em lotes de 1000. Um índice único em `(codigo_gmmc, ano, mes)` garante **idempotência**: rodar de novo não duplica dados.

# Como executar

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
3. Coloque as planilhas `historico_pluvio_mensal_*.xlsx` na mesma pasta dos scripts.
4. Libere o seu IP em **Network Access** no MongoDB Atlas.
5. Execute:
   ```powershell
   python ingestao_mongo.py
   ```
   A saída mostra, por arquivo, quantos documentos foram inseridos e atualizados, quantas linhas foram ignoradas e o total na coleção.

Para testar só a normalização, sem banco: `python normalizar_apac.py`.
