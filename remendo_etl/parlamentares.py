"""Carrega deputados (API da Câmara) e senadores em exercício (Dados Abertos do Senado)."""
import os
import requests
from .common import Execucao, agora, db, get_json, log, norm, pick

CAMARA = "https://dadosabertos.camara.leg.br/api/v2/deputados"
SENADO = "https://legis.senado.leg.br/dadosabertos/senador/lista/atual"
SENADO_LEG = "https://legis.senado.leg.br/dadosabertos/senador/lista/legislatura/{}"
# Legislaturas a carregar além dos "em exercício": inclui quem se licenciou ou saiu (suplentes, ministros etc.).
LEGISLATURAS = os.environ.get("REMENDO_LEGISLATURAS", "57").split()  # 57 = 2023-2027


def _upsert(con, id_, casa, nome, civil, partido, uf):
    if (partido or "").upper().replace(".", "").replace("/", "").replace(" ", "") in ("SPART", "SEMPARTIDO"):
        partido = "Sem partido"
    con.execute(
        """INSERT INTO parlamentares(id,casa,nome,nome_norm,nome_civil_norm,partido,uf,atualizado_em)
           VALUES(?,?,?,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET casa=excluded.casa,nome=excluded.nome,nome_norm=excluded.nome_norm,
             nome_civil_norm=excluded.nome_civil_norm,partido=excluded.partido,uf=excluded.uf,atualizado_em=excluded.atualizado_em""",
        (id_, casa, nome, norm(nome), norm(civil), partido, uf, agora()))


def camara(con):
    with Execucao(con, "camara") as ex:
        # primeiro as legislaturas (todos que exerceram), por último os atuais (partido/UF mais recentes)
        for leg in LEGISLATURAS + [None]:
            pagina = 1
            while True:
                params = {"itens": 100, "pagina": pagina, "ordem": "ASC", "ordenarPor": "nome"}
                if leg:
                    params["idLegislatura"] = leg
                try:
                    r = get_json(CAMARA, params)
                except (requests.RequestException, RuntimeError) as e:
                    if leg is None:
                        raise
                    log(f"AVISO: legislatura {leg} da Câmara indisponível ({e}); seguindo só com os atuais.")
                    break
                dados = r.get("dados", [])
                for d in dados:
                    _upsert(con, f"C-{d['id']}", "Câmara", d.get("nome"), d.get("nome"), d.get("siglaPartido"), d.get("siglaUf"))
                    ex.n += 1
                if len(dados) < 100:
                    break
                pagina += 1


def _lista_senadores(obj):
    """Acha a lista 'Parlamentar' em qualquer nível do JSON do Senado (o formato varia entre endpoints)."""
    if isinstance(obj, dict):
        if "Parlamentar" in obj:
            v = obj["Parlamentar"]
            return v if isinstance(v, list) else [v]
        for v in obj.values():
            r = _lista_senadores(v)
            if r:
                return r
    return []


def _mandatos(p):
    m = (p.get("Mandatos") or {}).get("Mandato") or []
    return m if isinstance(m, list) else [m]


def _so_suplente(p):
    """A lista da legislatura traz também os suplentes, inclusive os que nunca exerceram. Eles geram homônimos
    (ex.: um deputado que é suplente de senador) e deixam o vínculo das emendas ambíguo. Sem dados de mandato,
    o registro é mantido."""
    ms = _mandatos(p)
    if not ms:
        return False
    for m in ms:
        if "suplente" not in str(m.get("DescricaoParticipacao", "")).lower() or m.get("Exercicios"):
            return False
    return True


def senado(con):
    with Execucao(con, "senado") as ex:
        vistos = set()
        for url in [SENADO_LEG.format(l) for l in LEGISLATURAS] + [SENADO]:
            try:
                r = get_json(url, headers={"Accept": "application/json"})
                lista = _lista_senadores(r)
            except (requests.RequestException, RuntimeError, ValueError) as e:
                if url == SENADO:
                    raise
                log(f"AVISO: {url} indisponível ({e}); seguindo só com os atuais.")
                continue
            if url != SENADO:
                n_antes = len(lista)
                lista = [p for p in lista if not _so_suplente(p)]
                log(f"Senado: {n_antes - len(lista)} suplentes sem exercício ignorados em {url}")
            log(f"Senado: {len(lista)} senadores em {url}")
            if not lista:
                log(f"AVISO: {url} respondeu sem a lista 'Parlamentar'; o formato pode ter mudado.")
            for p in lista:
                i = p["IdentificacaoParlamentar"]
                uf = i.get("UfParlamentar") or next((m.get("UfParlamentar") for m in _mandatos(p) if m.get("UfParlamentar")), None)
                _upsert(con, f"S-{i['CodigoParlamentar']}", "Senado", i.get("NomeParlamentar"),
                        pick(i, "NomeCompletoParlamentar", "NomeParlamentar"),
                        i.get("SiglaPartidoParlamentar"), uf)
                vistos.add(f"S-{i['CodigoParlamentar']}")
                ex.n += 1
        # remove quem saiu das listas (ex.: suplentes carregados antes deste filtro), se não tiver emenda vinculada
        antigos = [r[0] for r in con.execute(
            "SELECT id FROM parlamentares WHERE casa='Senado' AND id NOT IN (SELECT parlamentar_id FROM emendas WHERE parlamentar_id IS NOT NULL)")]
        fora = [i for i in antigos if i not in vistos]
        con.executemany("DELETE FROM parlamentares WHERE id=?", [(i,) for i in fora])
        log(f"Senado: {len(fora)} registros fora das listas removidos")


def _casa(con, nome, carga):
    """Carrega uma casa. Se a API cair, segue com a lista da última execução (já no banco), para que emendas,
    cota e site continuem sendo atualizados. Sem lista anterior (banco novo), a falha interrompe a execução."""
    try:
        carga(con)
        con.commit()
        return True
    except (requests.RequestException, RuntimeError, ValueError, KeyError) as e:
        con.rollback()
        n = con.execute("SELECT COUNT(*) FROM parlamentares WHERE casa=?", (nome,)).fetchone()[0]
        if not n:
            raise
        # "::warning::" aparece como aviso no resumo da execução no GitHub Actions
        log(f"::warning::{nome} indisponível ({e}); seguindo com os {n} parlamentares da última execução.")
        return False


def run():
    con = db()
    ok = [_casa(con, "Câmara", camara), _casa(con, "Senado", senado)]
    print("Parlamentares atualizados." if all(ok) else "Parlamentares: usada a lista anterior de ao menos uma casa.")
