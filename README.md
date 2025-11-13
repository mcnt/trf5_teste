# Web Scraper TRF5

Este projeto consiste em um web scraper desenvolvido em Python utilizando o framework Scrapy para extrair informações de processos judiciais do Tribunal Regional Federal da 5ª Região (TRF5).

## Estrutura do Projeto

### Spiders

#### 1. `trf5_spider.py`
- Busca processos por número de processo ou CNPJ/CPF
- Extrai informações detalhadas como número do processo, data de autuação, envolvidos, relator e movimentações
- Suporta diferentes formatos de entrada (com/sem máscara)

#### 2. `trf5_cnpj_spider.py`
- Focado em buscas por CNPJ/CPF
- Lida com diferentes formatos de formulários e parâmetros
- Implementa lógica de paginação avançada

### Itens (`items.py`)

Define a estrutura `ProcessoItem` que armazena as informações extraídas, incluindo:
- Número do processo e número legado
- Data de autuação
- Envolvidos (papel e nome)
- Relator
- Movimentações (data e texto)
- Metadados adicionais

### Pipeline (`pipelines.py`)

#### `JsonLinesPipeline`
- Processa os itens extraídos
- Remove duplicatas baseadas no número do processo
- Salva os dados em formato JSON Lines

## Como Executar

### Pré-requisitos

- Python 3.6+
- pip (gerenciador de pacotes do Python)
- virtualenv (recomendado)

### Configuração do Ambiente

1. **Criar e ativar ambiente virtual**:
   ```bash
   python -m venv venv
   # No Windows:
   venv\Scripts\activate
   # No Linux/Mac:
   source venv/bin/activate
   ```

2. **Instalar dependências**:
   ```bash
   pip install scrapy dateparser
   ```

### Executando as Spiders

#### Busca por Número de Processo
```bash
scrapy crawl trf5 -a processes="0015648-78.1999.4.05.0000,0012656-90.2012.4.05.0000" -s OUTPUT_FILE=results.jl -L DEBUG -s LOG_FILE=trf5_processes_run.log
```

#### Busca por CNPJ/CPF
```bash
scrapy crawl trf5_cnpj -a cnpj="00.000.000/0001-91" -s OUTPUT_FILE=discovery.jl -L DEBUG -s LOG_FILE=trf5_cnpj_run.log
```

### Opções Adicionais

- `-s OUTPUT_FILE=arquivo.jl`: Especifica o arquivo de saída
- `-L DEBUG`: Define o nível de log para depuração (DEBUG, INFO, WARNING, ERROR, CRITICAL)
- `-s LOG_FILE=arquivo.log`: Salva o log em um arquivo específico
- `-a exata=on`: Força busca exata (quando suportado)
- `-a processes="num1,num2"`: Permite buscar múltiplos processos separados por vírgula

## Saída

A saída é um arquivo JSON Lines (`.jl`) onde cada linha é um objeto JSON representando um processo.
