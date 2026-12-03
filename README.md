# Recomendação de Notícias com Grafos Heterogêneos e Random Walk with Restart

Trabalho de Conclusão de Curso em Ciência da Computação (UNICENTRO, 2026).

Investiga a recomendação de notícias a partir de **feedback implícito** (cliques), modelando
as interações como **grafos heterogêneos** e aplicando o **Random Walk with Restart (RWR)**
por simulações de Monte Carlo.

📄 **Artigo:** [[link para o PDF](https://drive.google.com/file/d/19T_O7VDPH_57P80_nMm_08UG9JfoV7dp/view)]

## Sobre o projeto

Em portais de notícias os itens perdem relevância rápido, novos artigos surgem o tempo todo e
quase não há avaliações explícitas. O trabalho avalia como a estrutura do grafo e a escolha do
vértice de reinício afetam a qualidade das recomendações.

| Modelo | Vértices |
|--------|----------|
| UI     | usuário, item |
| UIS    | usuário, item, sessão |
| LUIS   | usuário, item, sessão, localização |
| DLUIS  | usuário, item, sessão, localização, dispositivo |

## Dataset

[GLOBO.COM – News Portal User Interactions](https://www.kaggle.com/datasets/gspmoreira/news-portal-user-interactions-by-globocom)
(Kaggle): ~3 milhões de cliques, 314 mil usuários e 46 mil artigos (1 a 16/10/2017).

> O dataset **não está neste repositório**. Baixe-o no Kaggle e coloque os arquivos
> `clicks_hour_000.csv` ... `clicks_hour_384.csv` na pasta `clicks/`, na raiz do projeto.

## Estrutura do repositório

| Arquivo | Descrição |
|---------|-----------|
| `grafos.py` | Construção dos grafos a partir dos cliques [confirmar] |
| `model_iGraph.py` | Modelagem dos grafos com igraph [confirmar] |
| `models_and_save_graphs.py` | Criação e salvamento dos grafos por janela de tempo [confirmar] |
| `fluxo_rwr.py` | Fluxo base de execução do RWR [confirmar] |
| `fluxo_rwr_appendWindows.py` | Fluxo com treino cumulativo (janelas anteriores acumuladas) [confirmar] |
| `fluxo_rwr_forgetWindows.py` | Fluxo descartando janelas anteriores [confirmar] |
| `fluxo_rwr_forgetWindows_allUsers.py` | Fluxo considerando todos os usuários do teste [confirmar] |
| `igraph_restart_user.py` | RWR com reinício no vértice de usuário |
| `igraph_append_restart_user.py` | Idem, com janelas acumuladas |
| `igraph_append_restart_lastSession.py` | Reinício na última sessão do usuário |
| `igraph_append_restart_lastItem.py` | Reinício no último item clicado (experimento adicional) [confirmar] |

## Metodologia

- 7 janelas de 2 dias; treino nas janelas anteriores e teste na seguinte, preservando a ordem cronológica.
- Métricas: **Precision** e **nDCG** sobre as top-K recomendações.
- Avaliação rigorosa: todos os usuários do teste são considerados, mesmo quando o item clicado
  ainda não existia no treino.

## Principais resultados (α = 0,95)

| Reinício | Grafo | Precision | nDCG |
|----------|-------|-----------|------|
| Usuário | UI | 0,0188 | 0,0069 |
| Usuário | UIS | 0,0162 | 0,0059 |
| Usuário | LUIS | 0,0163 | 0,0059 |
| Usuário | DLUIS | 0,0092 | 0,0038 |
| Última sessão | UIS | 0,0425 | 0,0088 |
| Última sessão | LUIS | 0,0228 | 0,0089 |
| Última sessão | DLUIS | 0,0108 | 0,0046 |

- Mais tipos de vértices nem sempre melhoram a recomendação.
- Reiniciar na sessão mais recente supera o reinício no usuário, mostrando o peso do contexto temporal.

## Como executar

```bash
git clone https://github.com/joaobiava/TCC.git
cd TCC
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

1. Coloque o dataset em `clicks/`.
2. Gere os grafos: `python models_and_save_graphs.py` [confirmar]
3. Execute um experimento, por exemplo: `python fluxo_rwr_appendWindows.py` [confirmar]

Requer Python 3.12 (versão usada no desenvolvimento).

## Tecnologias

Python · python-igraph · Pandas

## Limitações e trabalhos futuros

Um único dataset e sem comparação com outros algoritmos. Próximos passos: outros datasets,
comparação com deep learning e grafos neurais, e uso de categorias e texto das notícias.

## Autor

**João Antonio Biava** · [LinkedIn](https://linkedin.com/in/joaobiava/) · joaobiava48@gmail.com