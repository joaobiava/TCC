import pandas as pd
import glob
import os

"""
conclusões:
nao tem sessions_clicks de tamanho 1 apenas >= 2;
nao tem nenhum valor nulo
"""

#df = pd.read_csv("./clicks/clicks_hour_000.csv")
path = '/home/jaba/Documentos/TCC/clicks'
files = glob.glob(os.path.join(path, "*.csv"))

list_df = [pd.read_csv(file) for file in files]
df_final = pd.concat(list_df , ignore_index=True)

set_A = set(df_final['user_id'])
set_B = set(df_final['click_article_id'])

# Encontra a interseção (valores presentes em ambos)
valores_comuns = set_A.intersection(set_B)

if valores_comuns:
    print(f"Foram encontrados {len(valores_comuns)} valores em comum.")
else:
    print("As colunas são disjuntas (não possuem valores em comum).")

# Quantidade de usuários únicos
num_usuarios = df_final['user_id'].nunique()
print(f"Quantidade de usuários: {num_usuarios}")

num_devices = df_final['click_deviceGroup'].nunique()
print(f"Quantidade de devices: {num_devices}")

num_regions = df_final['click_region'].nunique()
print(f"Quantidade de regioes: {num_regions}")

# Quantidade de itens (artigos) diferentes
num_itens = df_final['click_article_id'].nunique()
print(f"Quantidade de itens: {num_itens}")

#quantidade de sessões
qntd_sessoes = df_final['session_id'].nunique()
print(f"quantidade de sessões: {qntd_sessoes}")

# Média de sessões por usuário
media_sessoes = df_final.groupby('user_id')['session_id'].nunique().mean()
print(f"Média de sessões por usuário: {media_sessoes}")

#mediana de sessões
mediana_sessoes = df_final.groupby('user_id')['session_id'].nunique().median()
print(f"mediana de sessões: {mediana_sessoes}")

# maximo de sessoes de um unico usuário
media_sessoes = df_final.groupby('user_id')['session_id'].nunique().max()
print(f"máximo de sessões de um usuário: {media_sessoes}")

media_iteracoes_sessoes = df_final.groupby('session_id')['session_size'].first().mean()
print(f"media de iterações por sessao: {media_iteracoes_sessoes}")

mediana_iteracoes_sessoes = df_final.groupby('session_id')['session_size'].first().median()
print(f"mediana de iterações por sessao: {mediana_iteracoes_sessoes}")

max_iteracoes_sessoes = df_final.groupby('session_id')['session_size'].first().max()
print(f"maximo de iterações por sessao: {max_iteracoes_sessoes}")

# so pra ordenar o dataset pelo timestamp das sessões (incrédulo com a quantidade de iterações em tão pouco tempo)
df_final['session_start'] = pd.to_datetime(df_final['session_start'], unit='ms')
df_final = df_final.sort_values(by='session_start')
# 2017-10-01 02:37:03 (primeira sessão do dataset)
# 2017-10-17 03:36:19 (ultima sessão do dataset) talvez seja oned o utlimo user foi criado

df_final['click_timestamp'] = pd.to_datetime(df_final['click_timestamp'], unit='ms')
df_final = df_final.sort_values(by='click_timestamp')
#  2017-10-01 03:00:00.026 (primeiro click no sistema)
# 2017-11-13 20:04:14.886 (ultimo click do sistema)

print(df_final['click_timestamp'])

MS_DAY = 1000 * 60 * 60 * 24

df_final['data'] = pd.to_datetime(df_final['click_timestamp']).dt.date
cliques_por_dia = df_final.groupby('data').size().sort_index()

print(f"Total de cliques: {len(df_final)}")
print(f"Período: {cliques_por_dia.index[0]} → {cliques_por_dia.index[-1]}")
print(f"\nCliques por dia:")
for data, count in cliques_por_dia.items():
    print(f"  {data} → {count} cliques")


# --- CORREÇÃO E ANÁLISE DE USUÁRIOS POR DIA ---

# 1. Extrai a data corretamente (sem re-converter o timestamp)
df_final['data'] = df_final['click_timestamp'].dt.date

# 2. Conta quantos cliques e quantos usuários ÚNICOS interagiram em cada dia específico
Contagem_diaria = df_final.groupby('data').agg(
    Cliques=('user_id', 'count'),
    Usuarios_Unicos_Do_Dia=('user_id', 'nunique')
).sort_index()

# 3. Calcula o Acumulado de Usuários Únicos (Efeito Bola de Neve do Subgrafo)
# Descobrimos o primeiro dia de vida de cada usuário no dataset
primeiro_click_usuario = df_final.groupby('user_id')['data'].min().reset_index()
# Contamos quantos "novos" usuários nascem a cada dia e fazemos a soma acumulada (.cumsum)
novos_usuarios_por_dia = primeiro_click_usuario.groupby('data').size().cumsum()

# 4. Junta tudo em um DataFrame para exibir um relatório limpo
relatorio_temporal = Contagem_diaria.copy()
relatorio_temporal['Usuarios_Acumulados_Grafo'] = novos_usuarios_por_dia

# Print dos Resultados
print("\n" + "="*80)
print("RELATÓRIO DE EVOLUÇÃO TEMPORAL DO DATASET")
print("="*80)
print(f"{'Data':<12} | {'Total Cliques':<15} | {'Usuários Únicos/Dia':<22} | {'Usuários Acumulados':<20}")
print("-"*80)

for data, row in relatorio_temporal.iterrows():
    print(f"{str(data):<12} | {row['Cliques']:<15,} | {row['Usuarios_Unicos_Do_Dia']:<22,} | {row['Usuarios_Acumulados_Grafo']:<20,}")

print("="*80)