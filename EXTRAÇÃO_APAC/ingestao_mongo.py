import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from normalizar_apac import normalizar_planilha_apac
from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError

TAMANHO_LOTE = 1000


def gravar_lote(colecao, operacoes) -> tuple[int, int, int]:
  """Grava um lote. Retorna (inseridos, atualizados, erros)."""
  try:
    r = colecao.bulk_write(operacoes, ordered=False)
    return r.upserted_count, r.modified_count, 0
  except BulkWriteError as e:
    d = e.details
    erros = d.get("writeErrors", [])
    for erro in erros[:5]:
      print(f"  erro de escrita: {erro.get('errmsg')}")
    return d.get("nUpserted", 0), d.get("nModified", 0), len(erros)


def ingerir_planilha(caminho_xlsx: Path, colecao) -> int:
  """Ingere uma planilha. Retorna o número de erros de escrita."""
  docs, stats = normalizar_planilha_apac(caminho_xlsx)
  if not docs:
    print(f"[{caminho_xlsx.name}] Nenhum documento encontrado.")
    return 0

  inseridos = atualizados = erros = 0
  for i in range(0, len(docs), TAMANHO_LOTE):
    operacoes = [
        UpdateOne(
            {
                "codigo_gmmc": doc["codigo_gmmc"],
                "ano": doc["ano"],
                "mes": doc["mes"],
            },
            {"$set": doc},
            upsert=True,
        )
        for doc in docs[i : i + TAMANHO_LOTE]
    ]
    ins, atu, err = gravar_lote(colecao, operacoes)
    inseridos += ins
    atualizados += atu
    erros += err

  print(
      f"[{caminho_xlsx.name}] Processados: {len(docs)} | "
      f"Inseridos: {inseridos} | Atualizados: {atualizados} | "
      f"Erros de escrita: {erros}"
  )
  print(
      f"  Linhas lidas: {stats['linhas_lidas']} | "
      f"ignoradas: {stats['linhas_ignoradas']} | "
      f"valores inválidos: {stats['valores_invalidos']} | "
      f"coordenadas inválidas: {stats['coords_invalidas']}"
  )
  for aviso in stats["avisos"]:
    print(f"  aviso: {aviso}")
  return erros


def main():
  load_dotenv()
  mongo_uri = os.getenv("MONGO_URI")
  if not mongo_uri:
    raise ValueError("Variável MONGO_URI não encontrada no arquivo .env.")

  db_name = os.getenv("MONGO_DB", "apac_pluviometria")
  collection_name = os.getenv("MONGO_COLLECTION", "chuva_mensal")

  arquivos = sorted(Path(".").glob("historico_pluvio_mensal_*.xlsx"))
  if not arquivos:
    raise FileNotFoundError(
        "Nenhum arquivo 'historico_pluvio_mensal_*.xlsx' encontrado na pasta"
        " atual."
    )

  arquivos_com_falha = 0
  with MongoClient(mongo_uri, serverSelectionTimeoutMS=5000) as cliente:
    colecao = cliente[db_name][collection_name]

    # Índice único composto para garantir idempotência
    colecao.create_index(
        [("codigo_gmmc", 1), ("ano", 1), ("mes", 1)],
        unique=True,
        name="idx_gmmc_ano_mes_unico",
    )

    for arquivo in arquivos:
      try:
        if ingerir_planilha(arquivo, colecao) > 0:
          arquivos_com_falha += 1
      except ValueError as e:  # cabeçalho inválido: segue para o próximo
        print(f"[{arquivo.name}] ARQUIVO IGNORADO: {e}")
        arquivos_com_falha += 1

    total_no_banco = colecao.count_documents({})
    print(f"Total de documentos na coleção '{collection_name}': {total_no_banco}")

  if arquivos_com_falha:
    print(f"Atenção: {arquivos_com_falha} arquivo(s) com problemas.")
    sys.exit(1)


if __name__ == "__main__":
  main()