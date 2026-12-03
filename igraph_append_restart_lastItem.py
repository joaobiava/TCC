import igraph as ig
import pandas as pd
import glob
import os
import sys
import time
import logging
from model_iGraph import (existing_file, users_items, users_sessions_items, 
                                    regions_users_sessions_items, devices_users_sessions_items_regions, 
                                    USER, USER_OFFSET, ITEM, ITEM_OFFSET, SESSION, SESSION_OFFSET, 
                                    DEVICE, DEVICE_OFFSET, REGION, REGION_OFFSET, TS_CUTOFF)
import math
import bisect
import random

# Configurações globais
TOP_KS = 20
MS_DAY = 1000 * 60 * 60 * 24  # 1 dia em timestamp
TIME_WINDOW = MS_DAY * 2 # 2 dias para fazer atualizacoes
ALFAS = [0.05]
NUM_PASSEIOS = 5000
tempoMaximo = 500

def build_subGraph(G: ig.Graph, edges_by_time, timestamps_only, start_time, end_time):
    left = bisect.bisect_left(timestamps_only, start_time)

    right = bisect.bisect(timestamps_only, end_time)

    selected_edges_index = [edge_index for _, edge_index in edges_by_time[left:right]]

    return G.subgraph_edges(selected_edges_index, delete_vertices=False)

def update_clicked(G, clicked, user_idx):
    # No iGraph, navegamos usando índices internos diretamente
    for neighbor in G.neighbors(user_idx):
        tipo = G.vs[neighbor]['tipo']

        if tipo == ITEM:
            clicked.add(neighbor)
        elif tipo == SESSION:
            for candidate in G.neighbors(neighbor):
                if G.vs[candidate]['tipo'] == ITEM:
                    clicked.add(candidate)

def get_restart_nodes_in_subgraph(G, user_idx):
    """
    Encontra os nós de recomeço para o Random Walk.
    Se o grafo possuir sessões, retorna TODOS os itens da última sessão acessada.
    Se for conexão direta (Usuário -> Item), retorna o último item acessado.
    """
    neighbors = G.neighbors(user_idx)
    
    # Caso Principal: Conexão via Sessão (Grafos 2, 3, 4: USER -> SESSION -> ITEM)
    sessions = [n for n in neighbors if G.vs[n]['tipo'] == SESSION]
    if sessions:
        maior_ts_session = -1
        last_session = None
        
        # Descobre qual foi a sessão mais recente
        for session in sessions:
            eid = G.get_eid(user_idx, session, directed=False)
            ts = G.es[eid]['timestamp']
            if ts and ts > maior_ts_session:
                maior_ts_session = ts
                last_session = session
        
        # Se achou uma sessão, coleta TODOS os itens ligados a ela
        if last_session is not None:
            session_items = [
                n for n in G.neighbors(last_session) 
                if G.vs[n]['tipo'] == ITEM
            ]
            # Retorna a lista completa para o RWR usar como base de recomeço
            if session_items:
                return session_items
                
    # Caso Secundário: Conexão direta (Grafo 1: USER -> ITEM)
    direct_items = [n for n in neighbors if G.vs[n]['tipo'] == ITEM]
    if direct_items:
        maior_ts = -1
        last_item = user_idx
        for item in direct_items:
            eid = G.get_eid(user_idx, item, directed=False)
            ts = G.es[eid]['timestamp']
            if ts and ts > maior_ts:
                maior_ts = ts
                last_item = item
        
        if last_item != user_idx:
            return [last_item]
            
    return [user_idx]  # Fallback: se não achar nada, recomeça do próprio usuário

def get_item_timestamp_in_subgraph(G, user_idx, item_idx):
    """Recupera o timestamp de interatividade de um item específico na janela futura."""
    if G.are_adjacent(user_idx, item_idx):
        eid = G.get_eid(user_idx, item_idx, directed=False)
        return G.es[eid]['timestamp'] or 0
        
    user_neighbors = G.neighbors(user_idx)
    sessions = [n for n in user_neighbors if G.vs[n]['tipo'] == SESSION]
    
    maior_ts = 0
    for session in sessions:
        if G.are_adjacent(session, item_idx):
            eid = G.get_eid(session, item_idx, directed=False)
            ts = G.es[eid]['timestamp']
            if ts and ts > maior_ts:
                maior_ts = ts
    return maior_ts

def recommend_with_rwr(current_sub, clicked, restart_nodes_list, user_index, alfa):
    # 1. GARANTE PROBABILIDADE IGUAL:
    # Transforma em set para remover duplicatas matemáticas e volta para list()
    valid_restart_nodes = list(set(
        node for node in restart_nodes_list if current_sub.degree(node) > 0
    ))
    
    # Se nenhum dos itens da sessão existir no subgrafo (ou a lista for vazia), recomeça do usuário
    if not valid_restart_nodes:
        if current_sub.degree(user_index) > 0:
            valid_restart_nodes = [user_index]
        else:
            return [] # Se nem o usuário tem conexões, não há o que recomendar
    
    contagem_visitas = {}
    inicio = time.perf_counter()

    passeios_realizados = 0
    while passeios_realizados < NUM_PASSEIOS:
        # A escolha aleatória agora tem um vetor de probabilidade perfeitamente igual
        no_atual = random.choice(valid_restart_nodes)

        while random.random() > alfa:
            # current_sub.neighbors já retorna uma lista, não precisa de cast para list()
            vizinhos = current_sub.neighbors(no_atual)

            if not vizinhos:
                no_atual = random.choice(valid_restart_nodes)
                continue
            
            no_atual = random.choice(vizinhos)

            if current_sub.vs[no_atual]['tipo'] == ITEM:
                contagem_visitas[no_atual] = contagem_visitas.get(no_atual, 0) + 1
        
        passeios_realizados += 1

        # 2. RESOLVENDO O GARGALO DE TEMPO:
        # O limite de tempo (tempoMaximo) é rigorosamente mantido. 
        # Porém, verificamos o relógio a cada 50 passeios apenas, aliviando o processador.
        if passeios_realizados % 50 == 0:
            tempoDecorrido = (time.perf_counter() - inicio) * 1000
            if tempoDecorrido > tempoMaximo:
                break

    recommendations = []
    for no_idx, visitas in contagem_visitas.items():
        if visitas > 0 and no_idx not in clicked:
            recommendations.append((no_idx, visitas))

    if not recommendations:
        return []

    recommendations.sort(key=lambda x: x[1], reverse=True)
    return recommendations[:TOP_KS]

"""
=============================================================================================
FUNCAO PRECISION + nDCG (Sem alterações na lógica matemática)
=============================================================================================
"""
def precision_topK(recommended, relevants):
    if not recommended or not relevants:
        return 0
    recommended_items = set(item for item, _ in recommended)
    return len(recommended_items & relevants) / len(relevants)

def ndcg_topK(recommended, relevants):
    if not recommended or not relevants:
        return 0
    
    dcg = 0.0
    for i, (item, _) in enumerate(recommended):
        if item in relevants:
            dcg += 1 / math.log2(i + 2)

    return dcg / len(relevants)

def execute_timeWindow(G, all_users, ts_begin, ts_end, edges_by_time, timestamps_only, alfa):
    all_precisions = []
    all_ndcgs = []

    current_time = ts_begin + TIME_WINDOW

    clicked_per_user = {
        user_index: set()
        for user_index in all_users
    }
    
    inicio = time.perf_counter()
    current_sub = build_subGraph(G, edges_by_time, timestamps_only, 0, current_time)
    fim = time.perf_counter()
    print(f"Demorou {fim - inicio}s para montar o subgrafo da janela atual")

    while current_time <= ts_end:
        future_time = min(current_time + TIME_WINDOW, ts_end)

        inicio = time.perf_counter()
        future_sub = build_subGraph(G, edges_by_time, timestamps_only, current_time, future_time)
        fim = time.perf_counter()
        print(f"Demorou {fim - inicio}s para montar o subgrafo da janela futura")

        timestamp_readable = pd.to_datetime(current_time, unit='ms')
        log.info("="*60)
        log.info(f"JANELA: {timestamp_readable}")
        log.info("="*60)

        current_users = [u for u in all_users if current_sub.degree(u) > 0]
        future_users = {u for u in all_users if future_sub.degree(u) > 0}
        valid_users = [u for u in current_users if u in future_users]

        for user in current_users:
            clicked = clicked_per_user[user]
            update_clicked(current_sub, clicked, user)

        window_precisions = []
        window_ndcgs = []

        for user_index in valid_users:
            clicked = clicked_per_user[user_index]
            future_clicked = set()

            update_clicked(future_sub, future_clicked, user_index)
            relevants = future_clicked - clicked

            if not relevants:
                continue

            user_name = G.vs[user_index]['name'] if 'name' in G.vs.attributes() else f"ID_{user_index}"
            
            # PRINT DE DEBUG INICIAL: Mostra a situação do usuário antes de rodar o algoritmo
            print(f"\n[AVALIAÇÃO] Usuário: {user_name} | Passado: {len(clicked)} itens | Alvos futuros: {len(relevants)} itens")

            # 1. Ponto de partida inicial baseado no passado (Janela Atual)
            # Agora resgata TODOS os itens da última sessão de uma vez
            session_restart_nodes = get_restart_nodes_in_subgraph(current_sub, user_index)
            
            inicio_rwr = time.perf_counter()
            # Gera as recomendações partindo do último item acessado no passado
            recommended = recommend_with_rwr(current_sub, clicked, session_restart_nodes, user_index, alfa)
            tempo_rwr = time.perf_counter() - inicio_rwr


            # Avalia de uma única vez contra TODOS os itens relevantes do futuro
            p = precision_topK(recommended, relevants)
            n = ndcg_topK(recommended, relevants)
            
            print(f"    -> Tempo do Algoritmo: {tempo_rwr:.4f}s")
            print(f"    -> Resultado em Lote: P@K: {p:.4f} | nDCG@K: {n:.4f}")

            window_precisions.append(p)
            window_ndcgs.append(n)
            all_precisions.append(p)
            all_ndcgs.append(n)

            # Print atualizado para você acompanhar no terminal de forma limpa
            # print(f"[AVALIAÇÃO] Usuário: {user_index} | Tempo RWR: {tempo_rwr:.4f}s")
            # print(f"\tAlvos buscados: {len(relevants)} | P@K: {p:.4f} | nDCG@K: {n:.4f}")

            # 3. Atualiza o histórico geral do usuário para a próxima janela de tempo
            clicked.update(relevants)

        log.info("-"*60)
        if window_precisions:
            window_mean_p = sum(window_precisions) / len(window_precisions)
            window_mean_n = sum(window_ndcgs) / len(window_ndcgs)
        else:
            window_mean_p, window_mean_n = 0.0, 0.0
            
        log.info(f"RESUMO DA JANELA: {timestamp_readable}")
        log.info(f"  P@K parcial: {window_mean_p:.4f} | nDCG@K parcial: {window_mean_n:.4f}")
        log.info("="*60)
    
        current_time = future_time
        current_sub = build_subGraph(G, edges_by_time, timestamps_only, 0, current_time)

    return all_precisions, all_ndcgs


"""
=============================================================================================
EXECUTA TUDO NA ORDEM CORRETA
=============================================================================================
"""
def create_time_index(G: ig.Graph):
    # Mapeamos o timestamp diretamente para o índice interno da aresta (.index)
    edges_by_time = []
    for edge in G.es:
        ts = edge['timestamp']
        if ts is not None:
            edges_by_time.append((ts, edge.index))
            
    edges_by_time.sort(key=lambda x: x[0])
    timestamps_only = [ts for ts, _ in edges_by_time]

    return edges_by_time, timestamps_only


def execute_hiperparams(G, ts_begin, ts_end, all_users):
    results = []
    
    # Gera o índice de tempo uma única vez (Perfeito!)
    edges_by_time, timestamps_only = create_time_index(G)
    
    for alfa in ALFAS:
        log.info(f"Iniciando simulação para alfa={alfa}")

        # Executa a janela de tempo. 
        precisions, ndcgs = execute_timeWindow(G, all_users, ts_begin, ts_end, edges_by_time, timestamps_only, alfa)

        # Calcula a média direto das listas retornadas (Sem redundância)
        mean_precision = sum(precisions) / len(precisions) if precisions else 0
        mean_ndcg = sum(ndcgs) / len(ndcgs) if ndcgs else 0

        results.append((alfa, TOP_KS, mean_precision, mean_ndcg))
        log.info(f"Resultado parcial: alfa={alfa} | P@K={mean_precision:.4f} | nDCG={mean_ndcg:.4f}")

    # Ordena o ranking final pelo nDCG (índice 3 do tuplo)
    results.sort(key=lambda x: x[3], reverse=True)
    
    # Print do Log e Ranking
    print("\n" + "="*60)
    log.info("RANKING DE HIPERPARÂMETROS (por nDCG):")
    print("="*60)
    log.info(f"{'alfa':<8} {'top_k':<8} {'P@K':<10} {'nDCG@K'}")
    print(f"{'-'*50}")
    for alfa, top_k, p, n in results:
        log.info(f"{alfa:<8} {top_k:<8} {p:<10.4f} {n:.4f}")
        
    best = results[0]
    print(f"\n" + "="*60)
    log.info(f"Melhor configuração: alfa={best[0]}, top_k={best[1]}")
    log.info(f"  Precision@K={best[2]:.4f} | nDCG@K={best[3]:.4f}")
    print("="*60)
    
    return best


"""
=============================================================================================
FUNCAO MAIN
=============================================================================================
"""
if __name__ == "__main__":
    path_simple_graph_timeWindow = './grafos/grafo_simples_timewindow'
    path_user_sessions_items_timeWindow = './grafos/grafo_users_sessions_items_timeWindow'
    path_regions_user_sessions_items_timeWindow = './grafos/grafo_regions_users_sessions_items_timeWindow'
    path_complete_graph_timeWindow = './grafos/grafo_completo_timeWindow'
    folder = './clicks'
    files = glob.glob(os.path.join(folder, "*.csv"))

    print("1 - grafo users + items")
    print("2 - grafo users + sessions + items")
    print("3 - grafo regions + users + sessions + items")
    print("4 - grafo regions + users + sessions + devices + items")
    choice = int(input("escolha qual grafo deseja funfar\n"))

    graph_name = {1: 'appen_users_items_allUsers', 2: 'append_users_sessions_items_allUsers', 3: 'append_regions_users_sessions_items_allUsers', 4: 'append_devices_users_sessions_regions_items_allUsers'}[choice]

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s — %(message)s',
        handlers=[
            logging.FileHandler(f'./resultados/log_{graph_name}.log', encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    log = logging.getLogger()

    match choice:
        case 1:
            G = existing_file(files, path_simple_graph_timeWindow, users_items)
        case 2:
            G = existing_file(files, path_user_sessions_items_timeWindow, users_sessions_items)
        case 3:
            G = existing_file(files, path_regions_user_sessions_items_timeWindow, regions_users_sessions_items)
        case 4:
            G = existing_file(files, path_complete_graph_timeWindow, devices_users_sessions_items_regions)
        case _:
            print("opcao invalida")

    # Coleta de timestamps a partir da sequência de arestas do iGraph (.es)
    timestamps = sorted([ts for ts in G.es['timestamp'] if ts is not None])
    ts_begin = min(timestamps)
    ts_end = max(timestamps)

    # Coletamos a lista de índices internos dos usuários
    all_users = [
        v.index for v in G.vs
        if v['tipo'] == USER
    ]
    
    execute_hiperparams(G, ts_begin, ts_end, all_users)