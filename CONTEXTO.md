# Remendo: contexto do projeto

Site de transparência de emendas parlamentares (https://remendo.com.br). Os dados vêm do Portal da Transparência,
da API da Câmara e do Senado, passam por um ETL diário em Python/SQLite (`remendo_etl/`) e viram um site estático
(`site/`), publicado no GitHub Pages pelo workflow `.github/workflows/atualizar.yml` (todo dia às 07:00 UTC ou manual).
Segredo necessário: `PORTAL_API_KEY`.

## Decisões técnicas

- Valores em centavos. "Pago" = `valorPago + valorRestoPago`; o percentual pago é limitado a 100%.
- View `v_emendas`: `status` (sem_empenho, empenhada, parcial, paga, parada = mais de 180 dias), `categoria`
  (individual, bancada, comissão, relator, outra) e `parlamentar_nome`.
- `codigoEmenda` repetido com conteúdo diferente vira `codigo`, `codigo~2`… (diagnóstico em `emendas_duplicadas`).
- Vínculo autor → parlamentar: `_limpa` nos dois lados (pontos e títulos), nome exato e depois subconjunto de
  palavras (mínimo 2, candidato único), só o texto antes de "("; `COALESCE` preserva vínculos antigos.
- Cerca de 43–48% do valor é de bancada/comissão, sem autor individual. É esperado.
- `REMENDO_LEGISLATURAS` (padrão 57). `docs_carregados` permite retomar o download; `--max-minutos 300`.

## Estado em 10/12/2026

- Workflow diário rodando com sucesso (execuções 75–79, de 05/12 a 09/12/2026).
- No ar: página Apoie (só QR e botão de copiar), Instagram no topo e no rodapé, cruzamento cota × emendas.
- Execução 39 (04/11): lista de 2024 completa, favorecidos em 100% das emendas 2024–2026, 141 pares no cruzamento.
- 04/11/2026: a API da Câmara ficou fora do ar (HTTP 504) das ~13h às 15h UTC e a atualização inteira parou.
  Desde 12/12/2026, se a API da Câmara ou do Senado cair, `parlamentares.run()` segue com a lista da última
  execução (aviso no resumo do GitHub Actions). Só para se o banco não tiver lista anterior daquela casa.
- Desde 21/12/2026 a página da emenda baixa só `dados/favorecidos/{ano}/{lote}.json` (~50 KB), em vez do
  `favorecidos_{ano}.json` inteiro (~12 MB). São 256 lotes por ano; o lote vem de um hash do código-base, com a
  mesma conta em `export.py` (`lote`) e `app.js` (`loteFav`): mudar uma exige mudar a outra. O arquivo inteiro
  continua sendo publicado para a página Dados abertos.

## Pendências

- Aviso conhecido: 1 id da Câmara de 2024 sem cadastro.
- Vínculo das individuais: 98,5–98,9% do valor em 2024–2026. Seis autores (Fabio Garcia, Waldemar Oliveira,
  Rodolfo Nogueira, Eduardo Velloso, Bebeto, Reginete Bispo) ficavam ambíguos com homônimos `S-…` vindos dos
  suplentes da lista da legislatura do Senado; agora suplentes sem exercício são ignorados. Os quatro sem
  candidato (nome diferente na Câmara: Yury do Paredão, Dayany Bittencourt, Rafael Bento, Marcivania Flexa) estão
  em `APELIDOS`, em `remendo_etl/emendas.py`, com ids conferidos no site da Câmara.
- Conferir no navegador se o status "parada" está preenchido e se "Enforce HTTPS" está marcado no Pages.
- Favorecidos: são ~257 mil empenhos (~13 por emenda) a ~110 consultas/min, ~30 mil por execução. A fila consulta
  primeiro um empenho de cada emenda sem favorecido (~1 execução para cobrir quase todas) e depois o resto
  (~6 dias). Acompanhar no log `favorecidos: N/M empenhos` e em `meta.json` (`favorecidos_pendentes`,
  `cobertura_favorecidos`).
- Cota parlamentar: feita (Atualização 6 do README). Fontes conferidas em 30/10/2026: o CSV anual da Câmara traz
  `ideCadastro` (o JSON anual não traz); a API administrativa do Senado traz `codSenador`. Falta o limite mensal
  por UF (não está nas bases). Verba de gabinete, pessoal, imóvel funcional etc.: ainda sem fonte estruturada.
- Cruzamento cota × emendas: feito, na página do parlamentar. Regras combinadas com o autor do projeto:
  - casar só por CNPJ completo e idêntico, nunca por nome; CPF fica de fora (vem mascarado no Portal);
  - cada linha com link para a nota fiscal (Câmara/Senado) e para o empenho (Portal da Transparência);
  - aviso visível na seção, na página e na metodologia: os dados são extraídos automaticamente dos sites do
    governo, coincidência não indica irregularidade e toda informação precisa de verificação confirmada na fonte
    oficial antes de qualquer uso;
  - linguagem neutra ("aparece nas duas bases"), sem rankings de "suspeitos";
  - não esconder pares (prefeituras, governos e emendas anuladas continuam); para fornecedores comuns, mostrar
    quantos outros parlamentares também os pagam pela cota (decidido em 02/11/2026, após análise dos ~96 pares:
    ~52 prefeituras/governos, ~22 concessionárias, ~19 hotéis com CNPJ da prefeitura por erro da fonte, 4 empresas).
- Ideias: valor indicado (SIOP), página por município e por favorecido (CNPJ), imagens de compartilhamento por
  parlamentar, cruzar CNES com o cadastro de estabelecimentos de saúde.
