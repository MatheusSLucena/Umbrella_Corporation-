import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from openpyxl import load_workbook

MESES = {
    "Janeiro": 1,
    "Fevereiro": 2,
    "Março": 3,
    "Abril": 4,
    "Maio": 5,
    "Junho": 6,
    "Julho": 7,
    "Agosto": 8,
    "Setembro": 9,
    "Outubro": 10,
    "Novembro": 11,
    "Dezembro": 12,
}

COLUNAS_OBRIGATORIAS = ["Código GMMC", "Ano", *MESES.keys()]
ANO_MIN, ANO_MAX = 1900, 2100
MAX_AVISOS = 30  # limite de exemplos guardados para não poluir o log


def normalizar_nome(nome) -> str:
  """Remove acentos, espaços extras e caixa, para comparar cabeçalhos."""
  texto = unicodedata.normalize("NFKD", str(nome))
  texto = "".join(c for c in texto if not unicodedata.combining(c))
  return " ".join(texto.lower().split())


def is_vazio(valor) -> bool:
  return valor is None or (isinstance(valor, str) and valor.strip() == "")


def parse_texto_limpo(valor) -> str | None:
  if is_vazio(valor):
    return None
  texto = str(valor).strip().strip("'")
  if texto == "" or texto.lower() in ("nan", "none", "-"):
    return None
  return texto


def parse_float_br(valor) -> float | None:
  """Converte número em formato BR. Lança ValueError se o texto for inválido."""
  if is_vazio(valor):
    return None
  if isinstance(valor, (int, float)):
    return float(valor)

  texto = str(valor).strip().strip("'")
  if texto in ("", "-", "None", "nan", "NaN"):
    return None

  if "," in texto:
    texto = texto.replace(".", "").replace(",", ".")
  return float(texto)


def parse_coord(valor) -> float | None:
  """Converte coordenada. Lança ValueError se o texto for inválido."""
  if is_vazio(valor):
    return None
  if isinstance(valor, (int, float)):
    return float(valor)

  texto = str(valor).strip().strip("'").replace(",", ".")
  if not texto or texto.lower() in ("nan", "none", "-"):
    return None
  return float(texto)


def parse_ano(valor) -> int | None:
  """Converte o ano para inteiro e valida a faixa. Lança ValueError se inválido."""
  if is_vazio(valor):
    return None
  if isinstance(valor, (int, float)):
    numero = float(valor)
  else:
    numero = float(str(valor).strip().strip("'").replace(",", "."))

  if numero != int(numero):
    raise ValueError(f"ano não inteiro: {valor!r}")
  ano = int(numero)
  if not ANO_MIN <= ano <= ANO_MAX:
    raise ValueError(f"ano fora da faixa {ANO_MIN}-{ANO_MAX}: {ano}")
  return ano


def coord_valida(lat, lon) -> bool:
  return (
      lat is not None
      and lon is not None
      and -90 <= lat <= 90
      and -180 <= lon <= 180
      and not (lat == 0 and lon == 0)
  )


def _avisar(stats: dict, mensagem: str) -> None:
  if len(stats["avisos"]) < MAX_AVISOS:
    stats["avisos"].append(mensagem)


def _ler_coord(valor, stats, n_linha, nome):
  try:
    return parse_coord(valor)
  except ValueError:
    stats["coords_invalidas"] += 1
    _avisar(stats, f"linha {n_linha}: {nome} inválida ({valor!r})")
    return None


def _ler_chuva(valor, stats, n_linha, mes_nome):
  try:
    chuva = parse_float_br(valor)
  except ValueError:
    stats["valores_invalidos"] += 1
    _avisar(stats, f"linha {n_linha}: chuva de {mes_nome} inválida ({valor!r})")
    return None

  if chuva is not None and chuva < 0:
    stats["valores_invalidos"] += 1
    _avisar(stats, f"linha {n_linha}: chuva negativa em {mes_nome} ({chuva})")
    return None
  return chuva


def normalizar_planilha_apac(caminho_xlsx: Path) -> tuple[list[dict], dict]:
  """Lê a planilha e devolve (documentos, estatisticas).

  Lança ValueError se faltar alguma coluna obrigatória no cabeçalho.
  """
  stats = {
      "linhas_lidas": 0,
      "linhas_ignoradas": 0,
      "valores_invalidos": 0,
      "coords_invalidas": 0,
      "avisos": [],
  }

  wb = load_workbook(filename=caminho_xlsx, read_only=True, data_only=True)
  try:
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    cabecalho_raw = next(rows_iter, None)
    if not cabecalho_raw:
      return [], stats

    idx_col = {
        normalizar_nome(c): i
        for i, c in enumerate(cabecalho_raw)
        if not is_vazio(c)
    }
    faltando = [
        c for c in COLUNAS_OBRIGATORIAS if normalizar_nome(c) not in idx_col
    ]
    if faltando:
      raise ValueError(
          f"{caminho_xlsx.name} (aba '{ws.title}'): colunas obrigatórias"
          f" ausentes: {faltando}"
      )

    def get_val(linha, nome_coluna):
      pos = idx_col.get(normalizar_nome(nome_coluna))
      if pos is None or pos >= len(linha):
        return None
      return linha[pos]

    agora = datetime.now(timezone.utc)
    documentos = []

    for n_linha, linha in enumerate(rows_iter, start=2):
      if all(is_vazio(c) for c in linha):
        continue  # linha totalmente em branco não conta como descartada

      stats["linhas_lidas"] += 1
      codigo_gmmc = parse_texto_limpo(get_val(linha, "Código GMMC"))
      try:
        ano = parse_ano(get_val(linha, "Ano"))
      except ValueError as e:
        ano = None
        _avisar(stats, f"linha {n_linha}: {e}")

      if not codigo_gmmc or ano is None:
        stats["linhas_ignoradas"] += 1
        _avisar(stats, f"linha {n_linha}: sem código GMMC ou ano válido")
        continue

      lat = _ler_coord(get_val(linha, "Latitude"), stats, n_linha, "Latitude")
      lon = _ler_coord(get_val(linha, "Longitude"), stats, n_linha, "Longitude")
      if not coord_valida(lat, lon):
        if lat is not None or lon is not None:
          stats["coords_invalidas"] += 1
          _avisar(stats, f"linha {n_linha}: coordenada inválida ({lat}, {lon})")
        lat = lon = None

      base_estacao = {
          "codigo_gmmc": codigo_gmmc,
          "identificador": parse_texto_limpo(get_val(linha, "Identificador")),
          "municipio": parse_texto_limpo(get_val(linha, "Município")),
          "estacao": parse_texto_limpo(get_val(linha, "Estação")),
          "microrregiao": parse_texto_limpo(get_val(linha, "Microrregião")),
          "mesorregiao": parse_texto_limpo(get_val(linha, "Mesorregião")),
          "bacia": parse_texto_limpo(get_val(linha, "Bacia")),
          "latitude": lat,
          "longitude": lon,
          "origem_arquivo": caminho_xlsx.name,
      }
      # Só grava GeoJSON quando a coordenada é válida (compatível com 2dsphere)
      if lat is not None and lon is not None:
        base_estacao["localizacao"] = {
            "type": "Point",
            "coordinates": [lon, lat],
        }

      for mes_nome, mes_num in MESES.items():
        documentos.append({
            **base_estacao,
            "ano": ano,
            "mes": mes_num,
            "mes_nome": mes_nome,
            "competencia": f"{ano}-{mes_num:02d}",
            "chuva_mm": _ler_chuva(
                get_val(linha, mes_nome), stats, n_linha, mes_nome
            ),
            "synced_at": agora,
        })

    return documentos, stats
  finally:
    wb.close()


if __name__ == "__main__":
  arquivos = sorted(Path(".").glob("historico_pluvio_mensal_*.xlsx"))
  if not arquivos:
    raise FileNotFoundError(
        "Nenhum arquivo 'historico_pluvio_mensal_*.xlsx' encontrado na pasta"
        " atual."
    )

  docs, stats = normalizar_planilha_apac(arquivos[0])
  print(f"Arquivo processado: {arquivos[0].name}")
  print(f"Total de documentos gerados: {len(docs)}")
  print(
      f"Linhas lidas: {stats['linhas_lidas']} |"
      f" ignoradas: {stats['linhas_ignoradas']} |"
      f" valores inválidos: {stats['valores_invalidos']} |"
      f" coordenadas inválidas: {stats['coords_invalidas']}"
  )
  for aviso in stats["avisos"]:
    print(f"  aviso: {aviso}")
  if docs:
    print("Exemplo do primeiro documento:")
    for chave, valor in docs[0].items():
      print(f"  {chave}: {valor}")