import numpy as np

n_lances = int(input('Digite o numero de lances: '))
resultados = np.random.randint(1, 7, size=n_lances)
frequencia = np.bincount(resultados)[1:]

print(f'frequencia de cada numero: {frequencia}')
porcent = (frequencia/n_lances)*100
print(f'porcentagem de cada numero: {porcent}')