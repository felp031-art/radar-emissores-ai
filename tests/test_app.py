import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def _seed(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE instituicoes (
            cod_inst TEXT PRIMARY KEY, nome TEXT, tcb TEXT, td TEXT, td_descricao TEXT,
            tc TEXT, tc_descricao TEXT, uf TEXT, municipio TEXT, sr TEXT, codigo_auxiliar TEXT
        );
        CREATE TABLE observacoes (
            cod_inst TEXT, ano_mes INTEGER, sr TEXT, tcb TEXT,
            ativo_total REAL, disponibilidades REAL, aplicacoes_interfinanceiras REAL,
            depositos REAL, patrimonio_liquido REAL, lucro_liquido REAL, lucro_trimestre REAL,
            indice_basileia_pct REAL, indice_imobilizacao_pct REAL, liquidez_pct REAL,
            roe_pct REAL, crescimento_depositos_pct REAL, peso_depositos_pct REAL,
            p_basileia REAL, n_basileia INTEGER, p_imobilizacao REAL, n_imobilizacao INTEGER,
            p_liquidez REAL, n_liquidez INTEGER, p_lucro REAL, n_lucro INTEGER,
            p_roe REAL, n_roe INTEGER, p_crescimento_depositos REAL, n_crescimento_depositos INTEGER,
            p_ativo REAL, n_ativo INTEGER, p_peso_depositos REAL, n_peso_depositos INTEGER
        );
        CREATE TABLE datas_base (
            ano_mes INTEGER PRIMARY KEY, ge TEXT, entrega_ate TEXT,
            n_cadastro_recorte INTEGER, n_com_algum_valor INTEGER
        );
        CREATE TABLE campos (
            ano_mes INTEGER, campo TEXT, relatorio TEXT, relatorio_id INTEGER,
            nome_coluna TEXT, lid INTEGER, area INTEGER, ifd INTEGER, ge TEXT
        );
        CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);
        """
    )
    conn.execute(
        "INSERT INTO instituicoes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("100", "BANCO EXEMPLO", "b1", "C", "Conglomerado", "2", "Privado nacional", "SP", "SAO PAULO", "S2", "100"),
    )
    columns = [
        "cod_inst", "ano_mes", "sr", "tcb", "ativo_total", "disponibilidades",
        "aplicacoes_interfinanceiras", "depositos", "patrimonio_liquido", "lucro_liquido",
        "lucro_trimestre", "indice_basileia_pct", "indice_imobilizacao_pct", "liquidez_pct",
        "roe_pct", "crescimento_depositos_pct", "peso_depositos_pct",
        "p_basileia", "n_basileia", "p_imobilizacao", "n_imobilizacao", "p_liquidez", "n_liquidez",
        "p_lucro", "n_lucro", "p_roe", "n_roe", "p_crescimento_depositos", "n_crescimento_depositos",
        "p_ativo", "n_ativo", "p_peso_depositos", "n_peso_depositos",
    ]
    values = (
        "100", 202606, "S2", "b1", 2e11, 1e10, 2e10, 8e10, 2e10, 1e9, 4e8,
        15.2, 22.0, 37.5, 2.0, 4.0, 40.0,
        60, 10, 40, 10, 55, 10, 70, 10, 50, 10, 45, 9, 80, 10, 35, 10,
    )
    assert len(columns) == len(values)
    conn.execute(
        f"INSERT INTO observacoes ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
        values,
    )
    conn.execute(
        "INSERT INTO datas_base VALUES (?,?,?,?,?)",
        (202606, "20/08/2026", "18/08/2026", 1, 1),
    )
    conn.execute(
        "INSERT INTO campos VALUES (?,?,?,?,?,?,?,?,?)",
        (202606, "indice_basileia", "Informações de Capital", 115, "Índice de Basileia", 79664, 5, 79664, "20/08/2026"),
    )
    conn.execute(
        "INSERT INTO meta VALUES (?, ?)",
        ("odata", '{"ano_mes_testado": 202606, "valores_disponiveis": false, "checks": [{"nome": "ListaDeRelatorio", "http": 200}, {"nome": "IfDataCadastro", "http": 500}, {"nome": "IfDataValores", "http": 500}]}'),
    )
    conn.commit()
    conn.close()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db = tmp_path / "radar.sqlite"
    _seed(db)
    monkeypatch.setenv("RADAR_DB", str(db))
    from app.main import app

    return TestClient(app)


def test_pages_show_numbers_source_and_no_advice(client: TestClient):
    home = client.get("/")
    assert home.status_code == 200
    assert "não é classificação de risco" in home.text
    assert "Compre" not in home.text
    assert "Evite" not in home.text

    bancos = client.get("/bancos")
    assert bancos.status_code == 200
    assert "BANCO EXEMPLO" in bancos.text

    page = client.get("/instituicao/100")
    assert page.status_code == 200
    assert "15,20%" in page.text
    assert "jun/2026" in page.text
    assert "IF.data" in page.text
    assert "Percentil 60" in page.text
    assert "nota" not in page.text.lower() or "não há nota" in page.text.lower()

    compare = client.get("/comparar?c=100")
    assert compare.status_code == 200
    assert "BANCO EXEMPLO" in compare.text
    assert "Não há coluna de vencedor" in compare.text

    method = client.get("/metodologia")
    assert method.status_code == 200
    assert "Índice de Basileia" in method.text
    assert "lid" in method.text
