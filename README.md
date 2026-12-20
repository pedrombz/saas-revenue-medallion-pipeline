# B2B SaaS Revenue Medallion Pipeline

![Python](https://img.shields.io/badge/Python-3.11%2B-161B22?style=flat-square&logo=python&logoColor=4B9CE2)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL_Engine-161B22?style=flat-square&logo=duckdb&logoColor=FFF000)
![Parquet](https://img.shields.io/badge/Apache_Parquet-Bronze_Snapshots-161B22?style=flat-square&logo=apacheparquet&logoColor=50ABF1)
![Pytest](https://img.shields.io/badge/Pytest-Testes_Automatizados-161B22?style=flat-square&logo=pytest&logoColor=0A9EDC)
![Ruff](https://img.shields.io/badge/Ruff-Lint_Clean-161B22?style=flat-square&logo=ruff&logoColor=D7FF64)
![License](https://img.shields.io/badge/Licença-MIT-161B22?style=flat-square)

Pipeline completo de **Engenharia de Dados e Analytics Engineering** para modelagem de receita recorrente **B2B SaaS**, implementado com **Arquitetura Medallion (Bronze, Silver e Gold)**, **DuckDB**, **SQL analítico**, **Parquet** e **gate automatizado de qualidade de dados com quarentena**.

<p align="center">
  <img src="./docs/architecture.png" alt="Arquitetura Medallion do Pipeline de Receita B2B SaaS" width="100%" />
</p>

---

## Problema de Negócio

Indicadores executivos de SaaS como **MRR**, **ARR**, **Net Revenue Retention (NRR)**, **Churn** e **LTV/CAC** quebram silenciosamente quando arquivos brutos de faturamento chegam com problemas comuns de produção:

- Faturas duplicadas por reprocessamento de integração;
- Registros com valor negativo ou nulo marcados incorretamente como pagos;
- Chaves órfãs (`customer_id` inexistente na base cadastral);
- Inconsistências de padronização (espaços extras e diferenças de caixa em segmento, plano, região e moeda).

Em vez de descartar silenciosamente registros problemáticos ou corrigir dados manualmente em planilhas, este projeto implementa um fluxo reproduzível em **DuckDB + SQL** que audita, isola anomalias em **quarentena** e entrega marts analíticos validados matematicamente.

---

## Arquitetura Medallion

### 1. Camada Bronze (`src/saas_pipeline/bronze.py`)
- Ingere os arquivos brutos `customers.csv`, `subscriptions.csv` e `invoices.csv` para o schema `bronze` no DuckDB.
- Adiciona metadados de linhagem (`_batch_id`, `_ingested_at`, `_source_file`) para rastreabilidade completa de cada lote.
- Persiste snapshots imutáveis em **Apache Parquet** (`data/bronze/*.parquet`).

### 2. Gate de Qualidade e Quarentena (`src/saas_pipeline/quality.py`)
Antes de promover dados para a camada Silver, todas as faturas passam por regras declarativas de validação. Registros reprovados são isolados em `quarantine.invalid_invoices` com a coluna `rejection_reason`:

| Regra de Qualidade | Condição Validada | Motivo Registrado (`rejection_reason`) |
| :--- | :--- | :--- |
| Chave primária obrigatória | `invoice_id IS NOT NULL` | `null_invoice_id` |
| Cliente obrigatório | `customer_id IS NOT NULL` | `null_customer_id` |
| Domínio financeiro positivo | `amount_usd > 0` | `non_positive_amount` |
| Competência obrigatória | `billing_month IS NOT NULL` | `null_billing_month` |
| Integridade referencial | `customer_id` presente em `bronze.customers` | `orphan_customer_id` |
| Unicidade de fatura | `ROW_NUMBER() OVER (PARTITION BY invoice_id) = 1` | `duplicate_invoice_id` |

### 3. Camada Silver (`sql/silver/`)
- **Deduplicação determinística** com *window functions* (`ROW_NUMBER`) em clientes, assinaturas e faturas.
- **Normalização de domínios**: padronização de segmentos (`SMB`, `Mid-Market`, `Enterprise`), planos (`Starter`, `Growth`, `Scale`), regiões (`NA`, `EMEA`, `LATAM`, `APAC`) e moedas (`USD`).
- **Tipagem forte**: conversão explícita de datas (`DATE`), valores financeiros (`DOUBLE`) e filtragem por integridade referencial.

### 4. Camada Gold (`sql/gold/`)
Marts prontos para BI, dashboards executivos e análise financeira:

- **`gold.mart_monthly_mrr`**: cascata completa de receita recorrente mensal usando `LAG` sobre grade cliente × mês:
  - `total_mrr_usd` e `arr_usd` (`MRR × 12`)
  - Decomposição: `new_mrr_usd`, `expansion_mrr_usd`, `contraction_mrr_usd`, `churned_mrr_usd` e `net_new_mrr_usd`
  - **Net Revenue Retention (NRR %)** e **Logo Churn %** mensal
- **`gold.mart_cohort_retention`**: matriz de retenção por safra de entrada (`cohort_month` × `months_since_signup`), calculando retenção de contas (*logo retention*) e retenção de receita (*MRR retention*).
- **`gold.mart_segment_economics`**: *unit economics* por segmento com `ARPA`, `CAC médio`, `LTV realizado`, razão `LTV/CAC`, churn acumulado e receita total.

### 5. Entrega Executiva (`src/saas_pipeline/report.py`)
Exporta automaticamente artefatos prontos para consumo por equipes de negócio ou integrações:
- `reports/executive_summary.md` — resumo executivo em Markdown;
- `reports/kpi_snapshot.json` — snapshot estruturado de KPIs e *unit economics*;
- `reports/quality_report.json` — relatório detalhado do gate de qualidade e contagem de quarentena.

---

## Resultados Verificados (`seed=42`, 480 contas B2B, 12 meses)

### Indicadores Principais (Fechamento `2025-12-01`)

| Métrica | Resultado |
| :--- | ---: |
| MRR Final | **$201,030.00** |
| ARR Final | **$2,412,360.00** |
| Contas Ativas | **420** |
| Net Revenue Retention (NRR) | **100.23%** |
| Logo Churn Mensal | **2.13%** |
| Taxa de Aprovação de Faturas | **99.71%** (`2.739 / 2.747` válidas) |
| Anomalias Isoladas em Quarentena | **8** (`5` duplicatas, `1` valor negativo, `1` cliente nulo, `1` chave órfã) |

### Unit Economics por Segmento

| Segmento | Contas | Ativas | Churn Acumulado | ARPA (USD) | LTV/CAC | Receita Total (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Mid-Market** | 159 | 141 | 11.32% | $491.10 | 2.12x | $476,888.00 |
| **SMB** | 250 | 210 | 16.00% | $263.95 | 2.32x | $408,061.00 |
| **Enterprise** | 71 | 69 | 2.82% | $961.37 | 1.41x | $337,712.00 |

**Principais leituras da base:**
- **Mid-Market** concentra a maior fatia de receita acumulada (`$476,888.00`), combinando volume relevante de contas e ticket intermediário;
- **Enterprise** apresenta o maior ARPA (`$961.37`) e a menor taxa de churn acumulado (`2.82%`), com retorno mais longo sobre o CAC inicial;
- **SMB** lidera o retorno de curto prazo (`LTV/CAC` de `2.32x`), porém exige acompanhamento próximo de retenção (`16.00%` de churn acumulado).

---

## Consultas SQL de Exemplo

Após executar o pipeline, você pode consultar o warehouse diretamente via DuckDB:

```sql
-- Evolução mensal de MRR, NRR e Logo Churn
SELECT
    billing_month,
    active_accounts,
    total_mrr_usd,
    net_new_mrr_usd,
    net_revenue_retention_pct,
    logo_churn_pct
FROM gold.mart_monthly_mrr
ORDER BY billing_month;

-- Auditoria de registros isolados na quarentena
SELECT
    rejection_reason,
    COUNT(*) AS total_registros
FROM quarantine.invalid_invoices
GROUP BY rejection_reason
ORDER BY total_registros DESC;
```

---

## Testes Automatizados e Garantias Matemáticas

A suíte `pytest` (`tests/test_pipeline.py`) executa validações de ponta a ponta em banco isolado temporário garantindo:

1. **Detecção exata de anomalias**: todas as duplicatas, nulos, valores negativos e chaves órfãs são isoladas em `quarantine.invalid_invoices`;
2. **Integridade da camada Silver**: zero duplicidades de chave primária, zero valores `<= 0` e 100% dos domínios normalizados;
3. **Identidade contábil da cascata de MRR**: em todos os 12 meses, `MRR_atual = MRR_anterior + New + Expansion - Contraction - Churn` e `ARR = MRR × 12`;
4. **Invariante de coorte**: o mês 0 de todas as safras sempre apresenta `100.0%` de retenção de contas e receita;
5. **Reprodutibilidade determinística**: duas execuções com a mesma `seed` produzem resultados bit a bit idênticos.

---

## Estrutura do Projeto

```text
saas-revenue-medallion-pipeline/
├── docs/
│   └── architecture.png              # Diagrama editorial da arquitetura Medallion
├── sql/
│   ├── silver/
│   │   ├── 01_customers.sql          # Deduplicação e normalização de clientes
│   │   ├── 02_subscriptions.sql      # Padronização de assinaturas e integridade FK
│   │   └── 03_invoices.sql           # Limpeza, tipagem e filtragem de faturas válidas
│   └── gold/
│       ├── 01_mart_monthly_mrr.sql   # Cascata de MRR, ARR, NRR e Logo Churn
│       ├── 02_mart_cohort_retention.sql # Retenção de contas e MRR por coorte mensal
│       └── 03_mart_segment_economics.sql # ARPA, CAC, LTV realizado e LTV/CAC por segmento
├── src/saas_pipeline/
│   ├── config.py                     # Configurações tipadas e caminhos do projeto
│   ├── generate_raw.py               # Gerador determinístico B2B SaaS com anomalias controladas
│   ├── bronze.py                     # Ingestão Bronze + snapshots Parquet + metadados de linhagem
│   ├── quality.py                    # Validação declarativa e roteamento de quarentena
│   ├── transforms.py                 # Executor determinístico das camadas SQL
│   ├── report.py                     # Exportação de relatórios executivos em JSON e Markdown
│   └── cli.py                        # Interface CLI (`saas-pipeline` / `python -m saas_pipeline`)
├── tests/
│   └── test_pipeline.py              # Testes de qualidade, matemática de MRR e determinismo
├── pyproject.toml                    # Empacotamento, dependências e configuração Ruff/Pytest
└── LICENSE                           # Licença MIT
```

---

## Como Executar Localmente

```bash
# 1. Clonar o repositório
git clone https://github.com/pedrombz/saas-revenue-medallion-pipeline.git
cd saas-revenue-medallion-pipeline

# 2. Criar ambiente virtual e instalar dependências
python -m venv .venv
source .venv/bin/activate  # No Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 3. Executar o pipeline completo (Bronze -> Qualidade -> Silver -> Gold -> Relatórios)
python -m saas_pipeline --customers 480 --seed 42

# 4. Rodar lint e suíte de testes automatizados
ruff check src tests
pytest -v
```

---

## Próximos Passos

- Orquestração agendada com **Apache Airflow** ou **Prefect** para ingestão incremental diária;
- Camada de visualização interativa em **Streamlit + Plotly** ou **Power BI** conectada diretamente ao `warehouse.duckdb`;
- Migração opcional das transformações SQL para modelos **dbt-duckdb** com documentação e testes de schema nativos.

---

## Licença

Distribuído sob a licença **MIT**. Consulte [LICENSE](./LICENSE) para mais informações.
