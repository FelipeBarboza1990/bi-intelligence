"""Especificação do modelo semântico: tabelas, colunas, relacionamentos e medidas DAX.

É a fonte única usada por ``build_model.py`` (gera o TMDL), por ``build_report.py`` (valida os campos
usados nos visuais) e pelo catálogo de medidas em ``docs/medidas.md``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MODEL_NAME = "BI Comercial"
MEASURE_TABLE = "Medidas"
DATA_FOLDER_PARAMETER = "PastaDados"
DEFAULT_DATA_FOLDER = "C:\\bi-intelligence\\data\\gold\\"

MONEY = "R$ #,0"
MONEY_2 = "R$ #,0.00"
PERCENT = "0.0%"
SIGNED_PERCENT = "+0.0%;-0.0%;0.0%"
INTEGER = "#,0"
DECIMAL_1 = "#,0.0"
DATE = "dd/mm/yyyy"


@dataclass(frozen=True)
class Column:
    name: str  # nome no modelo (o que aparece no Power BI)
    source: str  # coluna do CSV gold
    kind: str  # int | text | date | money | num
    hidden: bool = False
    fmt: str | None = None
    sort_by: str | None = None
    key: bool = False
    summarize: str = "none"
    description: str | None = None


@dataclass(frozen=True)
class Table:
    name: str
    csv: str
    columns: tuple[Column, ...]
    description: str
    date_table: bool = False
    nullable: tuple[str, ...] = ()  # colunas de data que podem vir vazias no CSV


@dataclass(frozen=True)
class Measure:
    name: str
    expression: str
    fmt: str
    folder: str
    description: str
    hidden: bool = False


@dataclass(frozen=True)
class Relationship:
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    active: bool = True


def c(name: str, source: str, kind: str, **kw) -> Column:
    return Column(name, source, kind, **kw)


def hid(name: str, source: str, kind: str, **kw) -> Column:
    return Column(name, source, kind, hidden=True, **kw)


TABLES: tuple[Table, ...] = (
    Table("Calendário", "dim_calendario.csv", (
        c("Data", "data", "date", key=True, fmt=DATE),
        c("Ano", "ano", "int", fmt="0"),
        c("Trimestre", "trimestre", "text"),
        hid("Mês Nº", "mes_num", "int", fmt="0"),
        c("Mês", "mes_nome", "text", sort_by="Mês Nº"),
        c("Mês Abrev", "mes_abrev", "text", sort_by="Mês Nº"),
        c("Ano-Mês", "ano_mes", "text"),
        c("Mês/Ano", "mes_ano", "text", sort_by="Ano Mês Nº"),
        hid("Ano Mês Nº", "ano_mes_num", "int", fmt="0"),
        c("Início do Mês", "inicio_mes", "date", fmt=DATE),
        c("Dia", "dia", "int", fmt="0"),
        hid("Dia da Semana Nº", "dia_semana_num", "int", fmt="0"),
        c("Dia da Semana", "dia_semana", "text", sort_by="Dia da Semana Nº"),
        c("Feriado", "feriado", "text"),
        c("Dia Útil", "dia_util", "text"),
    ), "Calendário diário de jan/2024 a dez/2026, marcado como tabela de datas.", date_table=True),
    Table("Município", "dim_municipio.csv", (
        c("Código IBGE", "id_municipio", "int", fmt="0", description="Código IBGE de 7 dígitos (real)."),
        c("Município", "municipio", "text"),
        c("UF", "uf", "text"),
        c("Região", "regiao", "text"),
    ), "Municípios atendidos (nomes e códigos IBGE reais) agrupados em regiões comerciais."),
    Table("Vendedor", "dim_vendedor.csv", (
        hid("id_vendedor", "id_vendedor", "int", fmt="0"),
        c("Vendedor", "vendedor", "text"),
        c("Equipe", "equipe", "text"),
        c("Data de Admissão", "data_admissao", "date", fmt=DATE),
    ), "Equipe comercial (nomes fictícios)."),
    Table("Produto", "dim_produto.csv", (
        hid("id_produto", "id_produto", "int", fmt="0"),
        c("SKU", "sku", "text"),
        c("Produto", "produto", "text"),
        c("Marca", "marca", "text"),
        c("Categoria", "categoria", "text"),
        c("Subcategoria", "subcategoria", "text"),
        c("Embalagem", "embalagem", "text"),
        c("Preço de Tabela Atual", "preco_tabela_atual", "money", fmt=MONEY_2),
        c("Custo Unitário Atual", "custo_unitario_atual", "money", fmt=MONEY_2),
        hid("Receita Líquida Total", "receita_liquida_total", "money", fmt=MONEY),
        hid("% Acumulado (período total)", "pct_acumulado", "num", fmt="0.00%"),
        c("Ranking de Receita", "ranking_receita", "int", fmt="0"),
        c("Classe ABC (período total)", "classe_abc", "text",
          description="Classe ABC calculada no pipeline sobre jan/2024 a dez/2026. Para a classe dinâmica, "
                      "que respeita os filtros, use a medida Classe ABC."),
    ), "Catálogo de produtos (marcas inventadas)."),
    Table("Cliente", "dim_cliente.csv", (
        hid("id_cliente", "id_cliente", "int", fmt="0"),
        c("Cliente", "cliente", "text"),
        c("Segmento", "segmento", "text"),
        c("Porte", "porte", "text"),
        hid("id_municipio", "id_municipio", "int", fmt="0"),
        hid("id_vendedor", "id_vendedor", "int", fmt="0"),
        c("Prazo de Pagamento (dias)", "prazo_pagamento_dias", "int", fmt="0"),
        c("Data de Cadastro", "data_cadastro", "date", fmt=DATE),
        c("Data da Primeira Compra", "data_primeira_compra", "date", fmt=DATE),
        c("Data da Última Compra", "data_ultima_compra", "date", fmt=DATE),
        c("Dias sem Comprar", "dias_sem_comprar", "int", fmt="0"),
        c("Data do Churn", "data_churn", "date", fmt=DATE,
          description="Última compra + 90 dias, quando essa data já passou (cliente perdido)."),
        c("Status do Cliente", "status_cliente", "text"),
        c("Safra", "safra", "text"),
    ), "Clientes varejistas (nomes fictícios). Status calculado na data de corte (31/12/2026).",
        nullable=("data_churn",)),
    Table("Vendas", "fato_vendas.csv", (
        hid("id_item", "id_item", "int", fmt="0"),
        hid("id_pedido", "id_pedido", "int", fmt="0"),
        hid("Data", "data", "date", fmt=DATE),
        hid("id_cliente", "id_cliente", "int", fmt="0"),
        hid("id_produto", "id_produto", "int", fmt="0"),
        hid("id_vendedor", "id_vendedor", "int", fmt="0"),
        hid("id_municipio", "id_municipio", "int", fmt="0"),
        hid("Quantidade", "quantidade", "int", fmt=INTEGER, summarize="sum"),
        hid("Preço de Tabela", "preco_tabela", "money", fmt=MONEY_2),
        hid("Desconto %", "desconto_pct", "num", fmt=PERCENT),
        hid("Preço Unitário", "preco_unitario", "money", fmt=MONEY_2),
        hid("Valor de Tabela", "valor_tabela", "money", fmt=MONEY_2, summarize="sum"),
        hid("Receita Bruta", "receita_bruta", "money", fmt=MONEY_2, summarize="sum"),
        hid("Custo Unitário", "custo_unitario", "money", fmt=MONEY_2),
        hid("Custo Total", "custo_total", "money", fmt=MONEY_2, summarize="sum"),
        c("Em Promoção", "em_promocao", "text"),
        hid("Valor do Desconto", "valor_desconto", "money", fmt=MONEY_2, summarize="sum"),
    ), "Fato de vendas no grão de item do pedido."),
    Table("Devoluções", "fato_devolucoes.csv", (
        hid("id_devolucao", "id_devolucao", "int", fmt="0"),
        hid("id_item", "id_item", "int", fmt="0"),
        hid("id_pedido", "id_pedido", "int", fmt="0"),
        hid("Data da Devolução", "data_devolucao", "date", fmt=DATE),
        hid("Data da Venda", "data_venda", "date", fmt=DATE),
        hid("id_cliente", "id_cliente", "int", fmt="0"),
        hid("id_produto", "id_produto", "int", fmt="0"),
        hid("id_vendedor", "id_vendedor", "int", fmt="0"),
        hid("id_municipio", "id_municipio", "int", fmt="0"),
        hid("Quantidade Devolvida", "quantidade", "int", fmt=INTEGER, summarize="sum"),
        hid("Valor Devolvido", "valor_devolvido", "money", fmt=MONEY_2, summarize="sum"),
        hid("Custo Devolvido", "custo_devolvido", "money", fmt=MONEY_2, summarize="sum"),
        c("Motivo", "motivo", "text"),
    ), "Devoluções de itens vendidos, pela data da devolução."),
    Table("Metas", "fato_metas.csv", (
        hid("id_vendedor", "id_vendedor", "int", fmt="0"),
        hid("Mês", "data_mes", "date", fmt=DATE),
        hid("Valor da Meta", "valor_meta", "money", fmt=MONEY, summarize="sum"),
    ), "Meta mensal de receita líquida por vendedor (primeiro dia do mês)."),
    Table("Recebimentos", "fato_recebimentos.csv", (
        hid("id_titulo", "id_titulo", "int", fmt="0"),
        hid("id_pedido", "id_pedido", "int", fmt="0"),
        hid("id_cliente", "id_cliente", "int", fmt="0"),
        hid("id_vendedor", "id_vendedor", "int", fmt="0"),
        hid("id_municipio", "id_municipio", "int", fmt="0"),
        hid("Data de Emissão", "data_emissao", "date", fmt=DATE),
        c("Data de Vencimento", "data_vencimento", "date", fmt=DATE),
        c("Data de Pagamento", "data_pagamento", "date", fmt=DATE),
        c("Prazo (dias)", "prazo_dias", "int", fmt="0"),
        hid("Valor", "valor", "money", fmt=MONEY_2, summarize="sum"),
        hid("Dias de Atraso", "dias_atraso", "int", fmt="0"),
        c("Situação", "situacao", "text"),
    ), "Títulos a receber (um por pedido), pela data de emissão.", nullable=("data_pagamento",)),
)

RELATIONSHIPS: tuple[Relationship, ...] = (
    Relationship("Vendas", "Data", "Calendário", "Data"),
    Relationship("Vendas", "id_produto", "Produto", "id_produto"),
    Relationship("Vendas", "id_cliente", "Cliente", "id_cliente"),
    Relationship("Vendas", "id_vendedor", "Vendedor", "id_vendedor"),
    Relationship("Vendas", "id_municipio", "Município", "Código IBGE"),
    Relationship("Devoluções", "Data da Devolução", "Calendário", "Data"),
    Relationship("Devoluções", "id_produto", "Produto", "id_produto"),
    Relationship("Devoluções", "id_cliente", "Cliente", "id_cliente"),
    Relationship("Devoluções", "id_vendedor", "Vendedor", "id_vendedor"),
    Relationship("Devoluções", "id_municipio", "Município", "Código IBGE"),
    Relationship("Metas", "Mês", "Calendário", "Data"),
    Relationship("Metas", "id_vendedor", "Vendedor", "id_vendedor"),
    Relationship("Recebimentos", "Data de Emissão", "Calendário", "Data"),
    Relationship("Recebimentos", "id_cliente", "Cliente", "id_cliente"),
    Relationship("Recebimentos", "id_vendedor", "Vendedor", "id_vendedor"),
    Relationship("Recebimentos", "id_municipio", "Município", "Código IBGE"),
)

# Filtros que levam a seleção de Município e Vendedor até a tabela Cliente (sem relacionamento direto,
# para não criar caminho ambíguo Vendas -> Cliente -> Município).
_CLIENT_FILTERS = """TREATAS ( VALUES ( 'Município'[Código IBGE] ), Cliente[id_municipio] ),
        TREATAS ( VALUES ( Vendedor[id_vendedor] ), Cliente[id_vendedor] )"""

F_SALES = "01 Vendas"
F_MARGIN = "02 Margem"
F_RETURNS = "03 Devoluções"
F_TIME = "04 Comparativos de Tempo"
F_CUSTOMERS = "05 Clientes"
F_TARGETS = "06 Metas"
F_ABC = "07 Produtos e Curva ABC"
F_RECEIVABLES = "08 Recebimentos"
F_FORMAT = "09 Formatação"

MEASURES: tuple[Measure, ...] = (
    # ------------------------------------------------------------ vendas
    Measure("Receita Bruta", "SUM ( Vendas[Receita Bruta] )", MONEY, F_SALES,
            "Valor faturado: quantidade x preço praticado (já com descontos), pela data do pedido."),
    Measure("Valor de Tabela", "SUM ( Vendas[Valor de Tabela] )", MONEY, F_SALES,
            "Quantidade x preço de tabela, antes dos descontos."),
    Measure("Descontos", "SUM ( Vendas[Valor do Desconto] )", MONEY, F_SALES,
            "Descontos concedidos (promoção + desconto negociado por porte)."),
    Measure("% Desconto Médio", "DIVIDE ( [Descontos], [Valor de Tabela] )", PERCENT, F_SALES,
            "Descontos sobre o valor de tabela."),
    Measure("Receita Líquida", "[Receita Bruta] - [Devoluções]", MONEY, F_SALES,
            "Receita bruta menos devoluções (cada uma na sua data)."),
    Measure("Pedidos", "DISTINCTCOUNT ( Vendas[id_pedido] )", INTEGER, F_SALES, "Quantidade de pedidos."),
    Measure("Itens Vendidos", "SUM ( Vendas[Quantidade] )", INTEGER, F_SALES, "Unidades de venda (caixas/fardos)."),
    Measure("Ticket Médio", "DIVIDE ( [Receita Bruta], [Pedidos] )", MONEY_2, F_SALES, "Valor médio por pedido."),
    Measure("% Receita em Promoção",
            'DIVIDE ( CALCULATE ( [Receita Bruta], Vendas[Em Promoção] = "Sim" ), [Receita Bruta] )',
            PERCENT, F_SALES, "Parte da receita bruta vendida com desconto promocional."),
    # ------------------------------------------------------------ margem
    Measure("CMV", "SUM ( Vendas[Custo Total] ) - SUM ( 'Devoluções'[Custo Devolvido] )", MONEY, F_MARGIN,
            "Custo da mercadoria vendida, líquido do custo das devoluções."),
    Measure("Margem Bruta", "[Receita Líquida] - [CMV]", MONEY, F_MARGIN, "Receita líquida menos CMV."),
    Measure("Margem %", "DIVIDE ( [Margem Bruta], [Receita Líquida] )", PERCENT, F_MARGIN,
            "Margem bruta sobre a receita líquida."),
    # ------------------------------------------------------------ devoluções
    Measure("Devoluções", "SUM ( 'Devoluções'[Valor Devolvido] )", MONEY, F_RETURNS,
            "Valor devolvido pelos clientes, pela data da devolução."),
    Measure("Itens Devolvidos", "COUNTROWS ( 'Devoluções' )", INTEGER, F_RETURNS, "Linhas de pedido devolvidas."),
    Measure("Taxa de Devolução", "DIVIDE ( [Devoluções], [Receita Bruta] )", "0.00%", F_RETURNS,
            "Devoluções sobre a receita bruta do mesmo período."),
    # ------------------------------------------------------------ tempo
    Measure("Receita Líquida Ano Anterior",
            "CALCULATE ( [Receita Líquida], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )", MONEY, F_TIME,
            "Receita líquida no mesmo período do ano anterior."),
    Measure("Receita Líquida YoY %", """
VAR _anoAnterior = [Receita Líquida Ano Anterior]
RETURN
    IF ( NOT ISBLANK ( _anoAnterior ), DIVIDE ( [Receita Líquida] - _anoAnterior, _anoAnterior ) )""",
            SIGNED_PERCENT, F_TIME, "Variação da receita líquida contra o mesmo período do ano anterior."),
    Measure("Receita Líquida YTD", "TOTALYTD ( [Receita Líquida], 'Calendário'[Data] )", MONEY, F_TIME,
            "Receita líquida acumulada no ano até a data do contexto."),
    Measure("Receita Líquida YTD Ano Anterior",
            "CALCULATE ( [Receita Líquida YTD], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )", MONEY, F_TIME,
            "Acumulado do ano anterior até a mesma data."),
    Measure("Margem % Ano Anterior", "CALCULATE ( [Margem %], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )",
            PERCENT, F_TIME, "Margem % no mesmo período do ano anterior."),
    Measure("Variação da Margem (p.p.)", """
VAR _anoAnterior = [Margem % Ano Anterior]
RETURN
    IF ( NOT ISBLANK ( _anoAnterior ), ( [Margem %] - _anoAnterior ) * 100 )""",
            '+0.0" p.p.";-0.0" p.p.";0.0" p.p."', F_TIME,
            "Diferença, em pontos percentuais, entre a margem % e a do ano anterior."),
    Measure("Pedidos Ano Anterior", "CALCULATE ( [Pedidos], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )",
            INTEGER, F_TIME, "Pedidos no mesmo período do ano anterior."),
    Measure("Pedidos YoY %", """
VAR _anoAnterior = [Pedidos Ano Anterior]
RETURN
    IF ( NOT ISBLANK ( _anoAnterior ), DIVIDE ( [Pedidos] - _anoAnterior, _anoAnterior ) )""",
            SIGNED_PERCENT, F_TIME, "Variação de pedidos contra o mesmo período do ano anterior."),
    # ------------------------------------------------------------ clientes
    Measure("Clientes Ativos", "DISTINCTCOUNT ( Vendas[id_cliente] )", INTEGER, F_CUSTOMERS,
            "Clientes com pelo menos um pedido no período."),
    Measure("Clientes Novos", f"""
VAR _inicio = MIN ( 'Calendário'[Data] )
VAR _fim = MAX ( 'Calendário'[Data] )
RETURN
    CALCULATE (
        COUNTROWS ( Cliente ),
        Cliente[Data da Primeira Compra] >= _inicio,
        Cliente[Data da Primeira Compra] <= _fim,
        {_CLIENT_FILTERS}
    ) + 0""", INTEGER, F_CUSTOMERS, "Clientes cuja primeira compra aconteceu no período."),
    Measure("Clientes Perdidos", f"""
VAR _inicio = MIN ( 'Calendário'[Data] )
VAR _fim = MAX ( 'Calendário'[Data] )
RETURN
    CALCULATE (
        COUNTROWS ( Cliente ),
        Cliente[Data do Churn] >= _inicio,
        Cliente[Data do Churn] <= _fim,
        {_CLIENT_FILTERS}
    ) + 0""", INTEGER, F_CUSTOMERS,
            "Clientes que completaram 90 dias sem comprar dentro do período (churn)."),
    Measure("Clientes Recorrentes", """
VAR _inicio = MIN ( 'Calendário'[Data] )
RETURN
    COUNTROWS (
        FILTER (
            SUMMARIZE ( Vendas, Cliente[id_cliente], Cliente[Data da Primeira Compra] ),
            Cliente[Data da Primeira Compra] < _inicio
        )
    ) + 0""", INTEGER, F_CUSTOMERS, "Clientes ativos no período que já compravam antes dele."),
    Measure("Saldo de Clientes", "[Clientes Novos] - [Clientes Perdidos]", "+#,0;-#,0;0", F_CUSTOMERS,
            "Novos menos perdidos."),
    Measure("Receita por Cliente", "DIVIDE ( [Receita Bruta], [Clientes Ativos] )", MONEY_2, F_CUSTOMERS,
            "Receita bruta média por cliente ativo no período."),
    Measure("Clientes em Risco", f"""
CALCULATE (
    COUNTROWS ( Cliente ),
    Cliente[Status do Cliente] = "Em risco",
    {_CLIENT_FILTERS.replace(chr(10) + "        ", chr(10) + "    ")}
) + 0""", INTEGER, F_CUSTOMERS, "Foto na data de corte: clientes entre 61 e 90 dias sem comprar."),
    # ------------------------------------------------------------ metas
    Measure("Meta", "SUM ( Metas[Valor da Meta] )", MONEY, F_TARGETS, "Meta de receita líquida."),
    Measure("% Atingimento", "DIVIDE ( [Receita Líquida], [Meta] )", PERCENT, F_TARGETS,
            "Receita líquida sobre a meta."),
    Measure("Gap para a Meta", "IF ( NOT ISBLANK ( [Meta] ), [Receita Líquida] - [Meta] )", "+R$ #,0;-R$ #,0;R$ 0",
            F_TARGETS, "Receita líquida menos meta (positivo = acima da meta)."),
    Measure("Vendedores na Meta", """
COUNTROWS (
    FILTER (
        VALUES ( Vendedor[id_vendedor] ),
        [Meta] > 0 && [Receita Líquida] >= [Meta]
    )
) + 0""", INTEGER, F_TARGETS, "Vendedores cujo realizado no período alcançou a meta do período."),
    Measure("Metas Avaliadas", "COUNTROWS ( SUMMARIZE ( Metas, Vendedor[id_vendedor], 'Calendário'[Ano Mês Nº] ) )",
            INTEGER, F_TARGETS, "Combinações vendedor x mês com meta definida."),
    Measure("Metas Batidas", """
COUNTROWS (
    FILTER (
        SUMMARIZE ( Metas, Vendedor[id_vendedor], 'Calendário'[Ano Mês Nº] ),
        [Receita Líquida] >= [Meta]
    )
) + 0""", INTEGER, F_TARGETS, "Combinações vendedor x mês em que a meta mensal foi batida."),
    Measure("% Metas Batidas", "DIVIDE ( [Metas Batidas], [Metas Avaliadas] )", PERCENT, F_TARGETS,
            "Metas mensais batidas sobre metas avaliadas."),
    # ------------------------------------------------------------ produtos e ABC
    Measure("Produtos Vendidos", "DISTINCTCOUNT ( Vendas[id_produto] )", INTEGER, F_ABC,
            "Produtos com venda no período."),
    Measure("Participação na Receita",
            "DIVIDE ( [Receita Líquida], CALCULATE ( [Receita Líquida], ALLSELECTED ( Produto ) ) )", "0.00%",
            F_ABC, "Participação do item na receita líquida da seleção atual."),
    Measure("% Acumulado ABC", """
VAR _receita = [Receita Líquida]
VAR _produtos =
    -- ALLSELECTED ( Produto ) tira os filtros da linha (ex.: Categoria na tabela) e mantém os da página
    CALCULATETABLE (
        ADDCOLUMNS ( VALUES ( Produto[Produto] ), "@receita", [Receita Líquida] ),
        ALLSELECTED ( Produto )
    )
VAR _acumulado = SUMX ( FILTER ( _produtos, [@receita] >= _receita ), [@receita] )
VAR _total = SUMX ( _produtos, [@receita] )
RETURN
    IF ( HASONEVALUE ( Produto[Produto] ) && NOT ISBLANK ( _receita ), DIVIDE ( _acumulado, _total ) )""",
            "0.0%", F_ABC, "Receita acumulada (do maior para o menor produto) até este produto, sobre o total."),
    Measure("Classe ABC", """
VAR _acumulado = [% Acumulado ABC]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( _acumulado ), BLANK (),
        _acumulado <= 0.80, "A",
        _acumulado <= 0.95, "B",
        "C"
    )""", "", F_ABC, "A: até 80% da receita acumulada; B: até 95%; C: o restante. Respeita os filtros."),
    Measure("Produtos Classe A", """
VAR _produtos =
    ADDCOLUMNS ( VALUES ( Produto[Produto] ), "@receita", [Receita Líquida] )
VAR _total = SUMX ( _produtos, [@receita] )
RETURN
    COUNTROWS (
        FILTER (
            _produtos,
            VAR _r = [@receita]
            RETURN
                DIVIDE ( SUMX ( FILTER ( _produtos, [@receita] >= _r ), [@receita] ), _total ) <= 0.80
        )
    ) + 0""", INTEGER, F_ABC, "Quantos produtos formam a classe A na seleção atual."),
    Measure("% Receita Classe A", """
VAR _produtos =
    ADDCOLUMNS ( VALUES ( Produto[Produto] ), "@receita", [Receita Líquida] )
VAR _total = SUMX ( _produtos, [@receita] )
VAR _classeA =
    FILTER (
        _produtos,
        VAR _r = [@receita]
        RETURN
            DIVIDE ( SUMX ( FILTER ( _produtos, [@receita] >= _r ), [@receita] ), _total ) <= 0.80
    )
RETURN
    DIVIDE ( SUMX ( _classeA, [@receita] ), _total )""", PERCENT, F_ABC,
            "Parte da receita líquida concentrada nos produtos classe A."),
    Measure("% Produtos Classe A", "DIVIDE ( [Produtos Classe A], [Produtos Vendidos] )", PERCENT, F_ABC,
            "Parte do mix vendido que forma a classe A."),
    # ------------------------------------------------------------ recebimentos
    Measure("Valor Faturado (Títulos)", "SUM ( Recebimentos[Valor] )", MONEY, F_RECEIVABLES,
            "Valor dos títulos emitidos no período."),
    Measure("Títulos", "COUNTROWS ( Recebimentos )", INTEGER, F_RECEIVABLES, "Títulos emitidos."),
    Measure("Atraso Médio (dias)", """
CALCULATE (
    AVERAGE ( Recebimentos[Dias de Atraso] ),
    Recebimentos[Situação] IN { "Pago em dia", "Pago com atraso" }
)""", DECIMAL_1, F_RECEIVABLES, "Média de dias de atraso dos títulos já pagos (pagos em dia contam zero)."),
    Measure("% Pagos com Atraso", """
DIVIDE (
    CALCULATE ( COUNTROWS ( Recebimentos ), Recebimentos[Situação] = "Pago com atraso" ),
    CALCULATE ( COUNTROWS ( Recebimentos ), Recebimentos[Situação] IN { "Pago em dia", "Pago com atraso" } )
)""", PERCENT, F_RECEIVABLES, "Títulos pagos depois do vencimento sobre os títulos pagos."),
    Measure("Valor Vencido em Aberto",
            'CALCULATE ( [Valor Faturado (Títulos)], Recebimentos[Situação] = "Vencido" ) + 0', MONEY,
            F_RECEIVABLES, "Títulos vencidos e não pagos na data de corte."),
    Measure("% Inadimplência", "DIVIDE ( [Valor Vencido em Aberto], [Valor Faturado (Títulos)] )", "0.00%",
            F_RECEIVABLES, "Valor vencido em aberto sobre o valor faturado."),
    # ------------------------------------------------------------ formatação condicional
    Measure("Cor do Atingimento", """
VAR _atingimento = [% Atingimento]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( _atingimento ), BLANK (),
        _atingimento >= 1, "#CFEBDD",
        _atingimento >= 0.9, "#FCE8C3",
        "#F6CDD2"
    )""", "", F_FORMAT, "Cor de fundo da matriz de atingimento: verde (meta batida), amarelo (90% a 99%), "
                        "vermelho (abaixo de 90%).", hidden=True),
)


@dataclass
class Index:
    """Índice de nomes do modelo, usado para validar referências do relatório."""

    columns: dict[str, set[str]] = field(default_factory=dict)
    measures: set[str] = field(default_factory=set)


def model_index() -> Index:
    idx = Index()
    for t in TABLES:
        idx.columns[t.name] = {col.name for col in t.columns}
    idx.columns[MEASURE_TABLE] = set()
    idx.measures = {m.name for m in MEASURES}
    return idx
