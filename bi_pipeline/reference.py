"""Dados de referência do gerador: municípios (IBGE), equipe, catálogo e parâmetros de negócio.

Os municípios e códigos IBGE são reais (API de localidades do IBGE). Empresa, vendedores, clientes,
marcas e produtos são inventados: qualquer semelhança com nomes reais é coincidência.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

COMPANY_NAME = "Distribuidora Sol Fluminense (empresa fictícia)"

# (código IBGE, município, região comercial, peso relativo na base de clientes)
MUNICIPALITIES: list[tuple[int, str, str, float]] = [
    (3304557, "Rio de Janeiro", "Capital", 0.360),
    (3301702, "Duque de Caxias", "Baixada Fluminense", 0.080),
    (3303500, "Nova Iguaçu", "Baixada Fluminense", 0.080),
    (3300456, "Belford Roxo", "Baixada Fluminense", 0.045),
    (3305109, "São João de Meriti", "Baixada Fluminense", 0.045),
    (3303203, "Nilópolis", "Baixada Fluminense", 0.020),
    (3302858, "Mesquita", "Baixada Fluminense", 0.020),
    (3304144, "Queimados", "Baixada Fluminense", 0.018),
    (3302270, "Japeri", "Baixada Fluminense", 0.012),
    (3302502, "Magé", "Baixada Fluminense", 0.020),
    (3305554, "Seropédica", "Baixada Fluminense", 0.010),
    (3302007, "Itaguaí", "Baixada Fluminense", 0.012),
    (3301850, "Guapimirim", "Baixada Fluminense", 0.007),
    (3303609, "Paracambi", "Baixada Fluminense", 0.006),
    (3303302, "Niterói", "Leste Fluminense", 0.050),
    (3304904, "São Gonçalo", "Leste Fluminense", 0.070),
    (3301900, "Itaboraí", "Leste Fluminense", 0.020),
    (3302700, "Maricá", "Leste Fluminense", 0.015),
    (3303906, "Petrópolis", "Região Serrana", 0.025),
    (3305802, "Teresópolis", "Região Serrana", 0.015),
]

# Região Serrana só passa a ser atendida a partir desta data (expansão comercial do cenário).
SERRANA_START = date(2025, 4, 1)


@dataclass(frozen=True)
class SalesRep:
    rep_id: int
    name: str
    team: str
    hired: date
    municipalities: tuple[int, ...]  # vazio = divide a região com os demais da mesma equipe


BAIXADA_A = (3301702, 3302502, 3301850)
BAIXADA_B = (3303500, 3302858, 3304144, 3302270, 3303609, 3305554, 3302007)
BAIXADA_C = (3300456, 3305109, 3303203)

SALES_REPS: list[SalesRep] = [
    SalesRep(1, "Ana Paula Ribeiro", "Capital", date(2019, 3, 11), ()),
    SalesRep(2, "Carlos Eduardo Lima", "Capital", date(2020, 8, 3), ()),
    SalesRep(3, "Juliana Martins", "Capital", date(2021, 5, 17), ()),
    SalesRep(4, "Rafael Souza", "Capital", date(2022, 9, 5), ()),
    SalesRep(5, "Fernanda Costa", "Baixada Fluminense", date(2018, 6, 4), BAIXADA_A),
    SalesRep(6, "Marcos Vinícius Alves", "Baixada Fluminense", date(2020, 2, 10), BAIXADA_B),
    SalesRep(7, "Patrícia Gomes", "Baixada Fluminense", date(2021, 11, 22), BAIXADA_C),
    SalesRep(8, "Thiago Ferreira", "Leste Fluminense", date(2019, 7, 1), (3303302, 3302700)),
    SalesRep(9, "Luciana Rocha", "Leste Fluminense", date(2022, 1, 24), (3304904, 3301900)),
    SalesRep(10, "Bruno Carvalho", "Região Serrana", date(2025, 3, 3), (3303906, 3305802)),
]

# segmento: (frequência base de pedidos/mês, afinidade por categoria Alimentos/Bebidas/Limpeza, churn mensal)
SEGMENTS: dict[str, tuple[float, tuple[float, float, float], float]] = {
    "Mercadinho": (2.3, (1.0, 0.9, 0.9), 0.013),
    "Padaria": (2.4, (1.2, 0.8, 0.4), 0.012),
    "Bar e Lanchonete": (2.2, (0.35, 1.6, 0.35), 0.020),
    "Depósito de Bebidas": (2.0, (0.05, 2.2, 0.05), 0.015),
    "Restaurante": (1.8, (1.3, 0.7, 0.8), 0.016),
}
SEGMENT_SHARE = {"Mercadinho": 0.34, "Padaria": 0.18, "Bar e Lanchonete": 0.24, "Depósito de Bebidas": 0.10,
                 "Restaurante": 0.14}

# porte: (participação, multiplicador de frequência, multiplicador de quantidade, desconto negociado, prazo em dias)
SIZES: dict[str, tuple[float, float, float, float, int]] = {
    "Pequeno": (0.50, 0.80, 0.75, 0.000, 14),
    "Médio": (0.35, 1.00, 1.00, 0.015, 21),
    "Grande": (0.15, 1.30, 1.60, 0.030, 28),
}

# perfil de pagamento: (participação, prob. de atraso, atraso mínimo, atraso máximo, prob. de não pagar)
PAYER_PROFILES: dict[str, tuple[float, float, int, int, float]] = {
    "Pontual": (0.70, 0.04, 1, 5, 0.000),
    "Ocasional": (0.22, 0.30, 1, 20, 0.004),
    "Problemático": (0.08, 0.65, 5, 60, 0.060),
}
# fator macro sobre a probabilidade de atraso: o cenário tem piora gradual da adimplência
DELAY_YEAR_FACTOR = {2023: 0.95, 2024: 1.00, 2025: 1.12, 2026: 1.28}

CATEGORIES = ("Alimentos", "Bebidas", "Limpeza")

# Sazonalidade mensal (jan..dez) da demanda por categoria
SEASONALITY: dict[str, tuple[float, ...]] = {
    "Alimentos": (0.95, 0.92, 1.00, 1.00, 1.00, 1.02, 1.00, 1.00, 0.98, 1.02, 1.08, 1.25),
    "Bebidas": (1.32, 1.30, 1.10, 0.92, 0.82, 0.80, 0.80, 0.85, 0.95, 1.05, 1.15, 1.48),
    "Limpeza": (1.06, 0.98, 1.00, 0.98, 0.98, 0.97, 0.98, 1.00, 1.00, 1.00, 1.02, 1.12),
}
# Sazonalidade da frequência de pedidos (todas as categorias)
ORDER_SEASONALITY = (1.04, 1.02, 1.00, 0.98, 0.97, 0.96, 0.95, 0.98, 0.99, 1.02, 1.06, 1.20)

# Reajuste anual de preço de tabela e de custo, aplicado em 1º de janeiro, por categoria.
PRICE_INCREASE = {
    2024: {"Alimentos": 0.055, "Bebidas": 0.060, "Limpeza": 0.045},
    2025: {"Alimentos": 0.070, "Bebidas": 0.060, "Limpeza": 0.050},
    2026: {"Alimentos": 0.045, "Bebidas": 0.055, "Limpeza": 0.040},
}
COST_INCREASE = {
    2024: {"Alimentos": 0.050, "Bebidas": 0.055, "Limpeza": 0.045},
    2025: {"Alimentos": 0.095, "Bebidas": 0.050, "Limpeza": 0.040},
    2026: {"Alimentos": 0.035, "Bebidas": 0.050, "Limpeza": 0.030},
}

# (categoria, subcategoria, descrição base, embalagem, preço 2023 R$, custo 2023 R$, demanda relativa,
#  quantidade média por pedido, taxa base de devolução)
PRODUCT_BASES: list[tuple[str, str, str, str, float, float, float, float, float]] = [
    ("Alimentos", "Grãos", "Arroz Tipo 1", "Fardo 6x5kg", 158.0, 136.0, 1.6, 2.2, 0.008),
    ("Alimentos", "Grãos", "Feijão Carioca", "Fardo 10x1kg", 72.0, 61.0, 1.4, 2.0, 0.008),
    ("Alimentos", "Mercearia", "Açúcar Cristal", "Fardo 10x1kg", 43.0, 36.5, 1.2, 2.0, 0.008),
    ("Alimentos", "Mercearia", "Óleo de Soja", "Caixa 20x900ml", 139.0, 120.0, 1.1, 1.4, 0.012),
    ("Alimentos", "Mercearia", "Café Torrado e Moído", "Caixa 10x500g", 152.0, 122.0, 1.3, 1.5, 0.008),
    ("Alimentos", "Massas", "Macarrão Espaguete", "Fardo 20x500g", 67.0, 52.0, 1.0, 1.6, 0.008),
    ("Alimentos", "Mercearia", "Farinha de Trigo", "Fardo 10x1kg", 49.0, 40.0, 0.8, 1.6, 0.008),
    ("Alimentos", "Biscoitos", "Biscoito Recheado", "Caixa 40un", 62.0, 44.0, 1.0, 1.8, 0.010),
    ("Alimentos", "Mercearia", "Molho de Tomate", "Caixa 24 sachês", 46.0, 33.0, 0.8, 1.5, 0.010),
    ("Alimentos", "Laticínios", "Leite UHT Integral", "Caixa 12x1L", 59.0, 50.5, 1.5, 2.6, 0.022),
    ("Bebidas", "Refrigerantes", "Refrigerante Cola 2L", "Fardo 6un", 46.0, 34.0, 1.9, 3.0, 0.010),
    ("Bebidas", "Refrigerantes", "Refrigerante Guaraná 2L", "Fardo 6un", 40.0, 29.5, 1.6, 3.0, 0.010),
    ("Bebidas", "Refrigerantes", "Refrigerante Lata 350ml", "Pack 12un", 36.0, 26.5, 1.2, 2.5, 0.010),
    ("Bebidas", "Águas", "Água Mineral 500ml", "Fardo 12un", 13.5, 8.6, 1.5, 5.0, 0.008),
    ("Bebidas", "Águas", "Água Mineral 1,5L", "Fardo 6un", 14.5, 9.4, 1.0, 3.5, 0.008),
    ("Bebidas", "Sucos", "Suco Néctar 1L", "Caixa 12un", 69.0, 50.0, 0.7, 1.5, 0.012),
    ("Bebidas", "Cervejas", "Cerveja Pilsen Lata 350ml", "Pack 12un", 40.0, 31.5, 1.8, 4.0, 0.012),
    ("Bebidas", "Cervejas", "Cerveja Long Neck 330ml", "Caixa 24un", 115.0, 88.0, 0.8, 1.8, 0.035),
    ("Bebidas", "Energéticos e Isotônicos", "Energético 250ml", "Pack 6un", 34.0, 22.5, 0.6, 2.0, 0.010),
    ("Bebidas", "Energéticos e Isotônicos", "Isotônico 500ml", "Pack 6un", 26.0, 17.0, 0.5, 2.0, 0.010),
    ("Limpeza", "Lava-louças", "Detergente Líquido 500ml", "Caixa 24un", 44.0, 30.5, 1.2, 1.6, 0.010),
    ("Limpeza", "Lavanderia", "Sabão em Pó 1kg", "Caixa 20un", 199.0, 152.0, 0.9, 1.1, 0.010),
    ("Limpeza", "Lavanderia", "Água Sanitária 2L", "Caixa 6un", 31.0, 20.5, 1.1, 1.8, 0.018),
    ("Limpeza", "Desinfecção", "Desinfetante 2L", "Caixa 6un", 43.0, 28.5, 1.0, 1.6, 0.015),
    ("Limpeza", "Lavanderia", "Amaciante 2L", "Caixa 6un", 57.0, 40.0, 0.8, 1.4, 0.012),
    ("Limpeza", "Utilidades", "Esponja Multiuso", "Pack 40un", 36.0, 22.5, 0.7, 1.3, 0.006),
    ("Limpeza", "Desinfecção", "Limpador Multiuso 500ml", "Caixa 12un", 49.0, 33.0, 0.7, 1.3, 0.012),
    ("Limpeza", "Lavanderia", "Sabão em Barra", "Fardo 40un", 66.0, 49.0, 0.6, 1.2, 0.008),
]

# Marcas inventadas por categoria: (nome, fator de preço, fator de demanda)
BRANDS: dict[str, list[tuple[str, float, float]]] = {
    "Alimentos": [("Grãobom", 1.12, 1.0), ("Serrazul", 1.00, 1.3), ("Pratamar", 0.88, 0.9),
                  ("Recantinho", 0.94, 0.5)],
    "Bebidas": [("Tropicalle", 1.10, 1.2), ("Fonte Serena", 1.00, 1.0), ("Maresia", 0.90, 0.8),
                ("Ipanemix", 1.04, 0.4)],
    "Limpeza": [("Brilharte", 1.12, 0.9), ("Limpamar", 1.00, 1.3), ("Lavanda Sul", 0.89, 0.8)],
}
# Quantas marcas cada produto base tem (o restante do catálogo não é trabalhado pela distribuidora)
BRANDS_PER_BASE = {"Alimentos": 4, "Bebidas": 4, "Limpeza": 3}

RETURN_REASONS = (
    ("Avaria no transporte", 0.42),
    ("Produto vencido ou próximo do vencimento", 0.23),
    ("Pedido divergente", 0.22),
    ("Desistência do cliente", 0.13),
)

CUSTOMER_NAME_PREFIX = {
    "Mercadinho": ("Mercadinho", "Minimercado", "Mercearia", "Supermercado"),
    "Padaria": ("Padaria", "Panificadora", "Padaria e Confeitaria"),
    "Bar e Lanchonete": ("Bar", "Lanchonete", "Bar e Petiscaria", "Quiosque"),
    "Depósito de Bebidas": ("Depósito de Bebidas", "Distribuidora de Bebidas", "Adega"),
    "Restaurante": ("Restaurante", "Cantina", "Self-Service", "Restaurante e Pizzaria"),
}
CUSTOMER_NAME_CORE = (
    "Bom Preço", "São Jorge", "Estrela", "do Bairro", "Primavera", "Boa Vista", "Central", "Nova Era",
    "Dois Irmãos", "da Família", "Sol Nascente", "Progresso", "Esperança", "Jardim", "Vitória", "Aliança",
    "Bela Vista", "Santa Luzia", "Bom Jesus", "Recanto", "Paraíso", "Ponto Certo", "Feliz", "União",
    "Real", "Nossa Senhora", "Avenida", "Praça", "Morro Alto", "Sabor", "Litoral", "Serra", "Estação",
    "Universal", "Popular", "Caminho", "Encontro", "Amigos", "Cantinho", "Tradição",
)
CUSTOMER_NAME_SUFFIX = (
    "", "", "", "do Zé", "da Dona Maria", "do Português", "Irmãos Silva", "Oliveira", "Santos", "Pereira",
    "& Filhos", "Express", "Point", "Center", "do Carlinhos", "da Tia Rosa",
)

# Feriados nacionais, estaduais (RJ) e do município do Rio usados para marcar o calendário.
HOLIDAYS: dict[date, str] = {}
for _y in range(2023, 2027):
    HOLIDAYS.update({
        date(_y, 1, 1): "Confraternização Universal",
        date(_y, 1, 20): "São Sebastião (Rio de Janeiro)",
        date(_y, 4, 21): "Tiradentes",
        date(_y, 4, 23): "São Jorge (RJ)",
        date(_y, 5, 1): "Dia do Trabalho",
        date(_y, 9, 7): "Independência",
        date(_y, 10, 12): "Nossa Senhora Aparecida",
        date(_y, 11, 2): "Finados",
        date(_y, 11, 15): "Proclamação da República",
        date(_y, 11, 20): "Consciência Negra",
        date(_y, 12, 25): "Natal",
    })
HOLIDAYS.update({
    date(2023, 2, 20): "Carnaval", date(2023, 2, 21): "Carnaval", date(2023, 4, 7): "Sexta-feira Santa",
    date(2024, 2, 12): "Carnaval", date(2024, 2, 13): "Carnaval", date(2024, 3, 29): "Sexta-feira Santa",
    date(2025, 3, 3): "Carnaval", date(2025, 3, 4): "Carnaval", date(2025, 4, 18): "Sexta-feira Santa",
    date(2026, 2, 16): "Carnaval", date(2026, 2, 17): "Carnaval", date(2026, 4, 3): "Sexta-feira Santa",
})
