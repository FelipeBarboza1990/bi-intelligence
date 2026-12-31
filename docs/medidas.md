# Catálogo de medidas DAX

Gerado por `powerbi/build_model.py` a partir de `powerbi/model_spec.py` (mesma fonte do TMDL).
Todas as medidas ficam na tabela `Medidas`, agrupadas em pastas de exibição.

## 01 Vendas

### Receita Bruta

Valor faturado: quantidade x preço praticado (já com descontos), pela data do pedido.

Formato: `R$ #,0`

```dax
Receita Bruta =
SUM ( Vendas[Receita Bruta] )
```

### Valor de Tabela

Quantidade x preço de tabela, antes dos descontos.

Formato: `R$ #,0`

```dax
Valor de Tabela =
SUM ( Vendas[Valor de Tabela] )
```

### Descontos

Descontos concedidos (promoção + desconto negociado por porte).

Formato: `R$ #,0`

```dax
Descontos =
SUM ( Vendas[Valor do Desconto] )
```

### % Desconto Médio

Descontos sobre o valor de tabela.

Formato: `0.0%`

```dax
% Desconto Médio =
DIVIDE ( [Descontos], [Valor de Tabela] )
```

### Receita Líquida

Receita bruta menos devoluções (cada uma na sua data).

Formato: `R$ #,0`

```dax
Receita Líquida =
[Receita Bruta] - [Devoluções]
```

### Pedidos

Quantidade de pedidos.

Formato: `#,0`

```dax
Pedidos =
DISTINCTCOUNT ( Vendas[id_pedido] )
```

### Itens Vendidos

Unidades de venda (caixas/fardos).

Formato: `#,0`

```dax
Itens Vendidos =
SUM ( Vendas[Quantidade] )
```

### Ticket Médio

Valor médio por pedido.

Formato: `R$ #,0.00`

```dax
Ticket Médio =
DIVIDE ( [Receita Bruta], [Pedidos] )
```

### % Receita em Promoção

Parte da receita bruta vendida com desconto promocional.

Formato: `0.0%`

```dax
% Receita em Promoção =
DIVIDE ( CALCULATE ( [Receita Bruta], Vendas[Em Promoção] = "Sim" ), [Receita Bruta] )
```

## 02 Margem

### CMV

Custo da mercadoria vendida, líquido do custo das devoluções.

Formato: `R$ #,0`

```dax
CMV =
SUM ( Vendas[Custo Total] ) - SUM ( 'Devoluções'[Custo Devolvido] )
```

### Margem Bruta

Receita líquida menos CMV.

Formato: `R$ #,0`

```dax
Margem Bruta =
[Receita Líquida] - [CMV]
```

### Margem %

Margem bruta sobre a receita líquida.

Formato: `0.0%`

```dax
Margem % =
DIVIDE ( [Margem Bruta], [Receita Líquida] )
```

## 03 Devoluções

### Devoluções

Valor devolvido pelos clientes, pela data da devolução.

Formato: `R$ #,0`

```dax
Devoluções =
SUM ( 'Devoluções'[Valor Devolvido] )
```

### Itens Devolvidos

Linhas de pedido devolvidas.

Formato: `#,0`

```dax
Itens Devolvidos =
COUNTROWS ( 'Devoluções' )
```

### Taxa de Devolução

Devoluções sobre a receita bruta do mesmo período.

Formato: `0.00%`

```dax
Taxa de Devolução =
DIVIDE ( [Devoluções], [Receita Bruta] )
```

## 04 Comparativos de Tempo

### Receita Líquida Ano Anterior

Receita líquida no mesmo período do ano anterior.

Formato: `R$ #,0`

```dax
Receita Líquida Ano Anterior =
CALCULATE ( [Receita Líquida], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )
```

### Receita Líquida YoY %

Variação da receita líquida contra o mesmo período do ano anterior.

Formato: `+0.0%;-0.0%;0.0%`

```dax
Receita Líquida YoY % =
VAR _anoAnterior = [Receita Líquida Ano Anterior]
RETURN
    IF ( NOT ISBLANK ( _anoAnterior ), DIVIDE ( [Receita Líquida] - _anoAnterior, _anoAnterior ) )
```

### Receita Líquida YTD

Receita líquida acumulada no ano até a data do contexto.

Formato: `R$ #,0`

```dax
Receita Líquida YTD =
TOTALYTD ( [Receita Líquida], 'Calendário'[Data] )
```

### Receita Líquida YTD Ano Anterior

Acumulado do ano anterior até a mesma data.

Formato: `R$ #,0`

```dax
Receita Líquida YTD Ano Anterior =
CALCULATE ( [Receita Líquida YTD], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )
```

### Margem % Ano Anterior

Margem % no mesmo período do ano anterior.

Formato: `0.0%`

```dax
Margem % Ano Anterior =
CALCULATE ( [Margem %], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )
```

### Variação da Margem (p.p.)

Diferença, em pontos percentuais, entre a margem % e a do ano anterior.

Formato: `+0.0" p.p.";-0.0" p.p.";0.0" p.p."`

```dax
Variação da Margem (p.p.) =
VAR _anoAnterior = [Margem % Ano Anterior]
RETURN
    IF ( NOT ISBLANK ( _anoAnterior ), ( [Margem %] - _anoAnterior ) * 100 )
```

### Pedidos Ano Anterior

Pedidos no mesmo período do ano anterior.

Formato: `#,0`

```dax
Pedidos Ano Anterior =
CALCULATE ( [Pedidos], SAMEPERIODLASTYEAR ( 'Calendário'[Data] ) )
```

### Pedidos YoY %

Variação de pedidos contra o mesmo período do ano anterior.

Formato: `+0.0%;-0.0%;0.0%`

```dax
Pedidos YoY % =
VAR _anoAnterior = [Pedidos Ano Anterior]
RETURN
    IF ( NOT ISBLANK ( _anoAnterior ), DIVIDE ( [Pedidos] - _anoAnterior, _anoAnterior ) )
```

## 05 Clientes

### Clientes Ativos

Clientes com pelo menos um pedido no período.

Formato: `#,0`

```dax
Clientes Ativos =
DISTINCTCOUNT ( Vendas[id_cliente] )
```

### Clientes Novos

Clientes cuja primeira compra aconteceu no período.

Formato: `#,0`

```dax
Clientes Novos =
VAR _inicio = MIN ( 'Calendário'[Data] )
VAR _fim = MAX ( 'Calendário'[Data] )
RETURN
    CALCULATE (
        COUNTROWS ( Cliente ),
        Cliente[Data da Primeira Compra] >= _inicio,
        Cliente[Data da Primeira Compra] <= _fim,
        TREATAS ( VALUES ( 'Município'[Código IBGE] ), Cliente[id_municipio] ),
        TREATAS ( VALUES ( Vendedor[id_vendedor] ), Cliente[id_vendedor] )
    ) + 0
```

### Clientes Perdidos

Clientes que completaram 90 dias sem comprar dentro do período (churn).

Formato: `#,0`

```dax
Clientes Perdidos =
VAR _inicio = MIN ( 'Calendário'[Data] )
VAR _fim = MAX ( 'Calendário'[Data] )
RETURN
    CALCULATE (
        COUNTROWS ( Cliente ),
        Cliente[Data do Churn] >= _inicio,
        Cliente[Data do Churn] <= _fim,
        TREATAS ( VALUES ( 'Município'[Código IBGE] ), Cliente[id_municipio] ),
        TREATAS ( VALUES ( Vendedor[id_vendedor] ), Cliente[id_vendedor] )
    ) + 0
```

### Clientes Recorrentes

Clientes ativos no período que já compravam antes dele.

Formato: `#,0`

```dax
Clientes Recorrentes =
VAR _inicio = MIN ( 'Calendário'[Data] )
RETURN
    COUNTROWS (
        FILTER (
            SUMMARIZE ( Vendas, Cliente[id_cliente], Cliente[Data da Primeira Compra] ),
            Cliente[Data da Primeira Compra] < _inicio
        )
    ) + 0
```

### Saldo de Clientes

Novos menos perdidos.

Formato: `+#,0;-#,0;0`

```dax
Saldo de Clientes =
[Clientes Novos] - [Clientes Perdidos]
```

### Receita por Cliente

Receita bruta média por cliente ativo no período.

Formato: `R$ #,0.00`

```dax
Receita por Cliente =
DIVIDE ( [Receita Bruta], [Clientes Ativos] )
```

### Clientes em Risco

Foto na data de corte: clientes entre 61 e 90 dias sem comprar.

Formato: `#,0`

```dax
Clientes em Risco =
CALCULATE (
    COUNTROWS ( Cliente ),
    Cliente[Status do Cliente] = "Em risco",
    TREATAS ( VALUES ( 'Município'[Código IBGE] ), Cliente[id_municipio] ),
    TREATAS ( VALUES ( Vendedor[id_vendedor] ), Cliente[id_vendedor] )
) + 0
```

## 06 Metas

### Meta

Meta de receita líquida.

Formato: `R$ #,0`

```dax
Meta =
SUM ( Metas[Valor da Meta] )
```

### % Atingimento

Receita líquida sobre a meta.

Formato: `0.0%`

```dax
% Atingimento =
DIVIDE ( [Receita Líquida], [Meta] )
```

### Gap para a Meta

Receita líquida menos meta (positivo = acima da meta).

Formato: `+R$ #,0;-R$ #,0;R$ 0`

```dax
Gap para a Meta =
IF ( NOT ISBLANK ( [Meta] ), [Receita Líquida] - [Meta] )
```

### Vendedores na Meta

Vendedores cujo realizado no período alcançou a meta do período.

Formato: `#,0`

```dax
Vendedores na Meta =
COUNTROWS (
    FILTER (
        VALUES ( Vendedor[id_vendedor] ),
        [Meta] > 0 && [Receita Líquida] >= [Meta]
    )
) + 0
```

### Metas Avaliadas

Combinações vendedor x mês com meta definida.

Formato: `#,0`

```dax
Metas Avaliadas =
COUNTROWS ( SUMMARIZE ( Metas, Vendedor[id_vendedor], 'Calendário'[Ano Mês Nº] ) )
```

### Metas Batidas

Combinações vendedor x mês em que a meta mensal foi batida.

Formato: `#,0`

```dax
Metas Batidas =
COUNTROWS (
    FILTER (
        SUMMARIZE ( Metas, Vendedor[id_vendedor], 'Calendário'[Ano Mês Nº] ),
        [Receita Líquida] >= [Meta]
    )
) + 0
```

### % Metas Batidas

Metas mensais batidas sobre metas avaliadas.

Formato: `0.0%`

```dax
% Metas Batidas =
DIVIDE ( [Metas Batidas], [Metas Avaliadas] )
```

## 07 Produtos e Curva ABC

### Produtos Vendidos

Produtos com venda no período.

Formato: `#,0`

```dax
Produtos Vendidos =
DISTINCTCOUNT ( Vendas[id_produto] )
```

### Participação na Receita

Participação do item na receita líquida da seleção atual.

Formato: `0.00%`

```dax
Participação na Receita =
DIVIDE ( [Receita Líquida], CALCULATE ( [Receita Líquida], ALLSELECTED ( Produto ) ) )
```

### % Acumulado ABC

Receita acumulada (do maior para o menor produto) até este produto, sobre o total.

Formato: `0.0%`

```dax
% Acumulado ABC =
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
    IF ( HASONEVALUE ( Produto[Produto] ) && NOT ISBLANK ( _receita ), DIVIDE ( _acumulado, _total ) )
```

### Classe ABC

A: até 80% da receita acumulada; B: até 95%; C: o restante. Respeita os filtros.

```dax
Classe ABC =
VAR _acumulado = [% Acumulado ABC]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( _acumulado ), BLANK (),
        _acumulado <= 0.80, "A",
        _acumulado <= 0.95, "B",
        "C"
    )
```

### Produtos Classe A

Quantos produtos formam a classe A na seleção atual.

Formato: `#,0`

```dax
Produtos Classe A =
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
    ) + 0
```

### % Receita Classe A

Parte da receita líquida concentrada nos produtos classe A.

Formato: `0.0%`

```dax
% Receita Classe A =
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
    DIVIDE ( SUMX ( _classeA, [@receita] ), _total )
```

### % Produtos Classe A

Parte do mix vendido que forma a classe A.

Formato: `0.0%`

```dax
% Produtos Classe A =
DIVIDE ( [Produtos Classe A], [Produtos Vendidos] )
```

## 08 Recebimentos

### Valor Faturado (Títulos)

Valor dos títulos emitidos no período.

Formato: `R$ #,0`

```dax
Valor Faturado (Títulos) =
SUM ( Recebimentos[Valor] )
```

### Títulos

Títulos emitidos.

Formato: `#,0`

```dax
Títulos =
COUNTROWS ( Recebimentos )
```

### Atraso Médio (dias)

Média de dias de atraso dos títulos já pagos (pagos em dia contam zero).

Formato: `#,0.0`

```dax
Atraso Médio (dias) =
CALCULATE (
    AVERAGE ( Recebimentos[Dias de Atraso] ),
    Recebimentos[Situação] IN { "Pago em dia", "Pago com atraso" }
)
```

### % Pagos com Atraso

Títulos pagos depois do vencimento sobre os títulos pagos.

Formato: `0.0%`

```dax
% Pagos com Atraso =
DIVIDE (
    CALCULATE ( COUNTROWS ( Recebimentos ), Recebimentos[Situação] = "Pago com atraso" ),
    CALCULATE ( COUNTROWS ( Recebimentos ), Recebimentos[Situação] IN { "Pago em dia", "Pago com atraso" } )
)
```

### Valor Vencido em Aberto

Títulos vencidos e não pagos na data de corte.

Formato: `R$ #,0`

```dax
Valor Vencido em Aberto =
CALCULATE ( [Valor Faturado (Títulos)], Recebimentos[Situação] = "Vencido" ) + 0
```

### % Inadimplência

Valor vencido em aberto sobre o valor faturado.

Formato: `0.00%`

```dax
% Inadimplência =
DIVIDE ( [Valor Vencido em Aberto], [Valor Faturado (Títulos)] )
```

## 09 Formatação

### Cor do Atingimento

Cor de fundo da matriz de atingimento: verde (meta batida), amarelo (90% a 99%), vermelho (abaixo de 90%).

```dax
Cor do Atingimento =
VAR _atingimento = [% Atingimento]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( _atingimento ), BLANK (),
        _atingimento >= 1, "#CFEBDD",
        _atingimento >= 0.9, "#FCE8C3",
        "#F6CDD2"
    )
```
