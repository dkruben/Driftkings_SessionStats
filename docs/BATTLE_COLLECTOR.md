# Fase 3 — Battle Collector

## Evidência local

| Realm | Cliente ou fontes analisadas | Observação |
|---|---|---|
| NA | Cliente instalado e fontes `2.4.2.0 #1010`, build `2671446`, overrides `2671918` | Correspondência dos metadados. Primeiro alvo runtime. |
| EU | Fontes `2.4.2.0 #1007`, build `2671446` | Serviço, controlador random, descritores e lifecycle têm o mesmo hash das fontes NA. |
| ASIA | Fontes `2.4.2.0 #1006`, build `2671446` | Os mesmos quatro ficheiros coincidem com NA. |
| CT | Fontes `2.4.2.0 Common Test #996` em `.version_name`. Cliente instalado build `2660091`. | Os quatro ficheiros diferem. O descritor CT também contém `damageReceived` e `duration`. |

Caminhos base NA em `E:\Wot_Mods_\Drift_Kings_ModPack\Driftkings_WoT_Sources\wot-src-NA\sources\res\scripts`. A inspeção em leitura de `D:\Games\World_of_Tanks_NA\res\packages\scripts.pkg` confirmou os símbolos de emissão, leitura do controlador, lifecycle e os descritores `damageReceived`, `damageAssistedRadio`, `arenaCreateTime` e `duration`. As evidências são estáticas. O launcher do coletor está limitado a NA para a primeira validação. O núcleo aceita partições por realm.

## Evento de resultados e lifecycle

| Mecanismo | Contrato estático e implicação |
|---|---|
| `client/skeletons/gui/battle_results.py:9` e `client/gui/battle_results/service.py:143` | **VERIFIED / IMPLEMENTED**. `onResultPosted(reusableInfo, statsCtrl, resultsWindow)` é o único evento de resultados subscrito. `postResult(result, needToShowUI=True)` emite após criar os modelos e chamar `setResults`. O evento pode existir com `resultsWindow=None`. O controlador random pode abrir a interface nativa no seu próprio fluxo. A janela não é usada como condição de recolha. |
| `client/gui/battle_results/random_stats_ctrl.py:32` e `stats_ctrl.py:8` no mesmo diretório | **VERIFIED / IMPLEMENTED**. `getResults()` devolve `BattleResults(results, reusable)`. Usam-se apenas as secções `common` e `personal` e a identidade da arena. |
| `client/Avatar.py:2326` e `client/PlayerEvents.py` | **VERIFIED**. `receiveBattleResults(isSuccess, data)` guarda o resultado na cache e emite `onBattleResultsReceived(True, fullForm)` pelo percurso do avatar. A cobertura após o avatar deixar a batalha ainda é **UNVERIFIED**. Este evento não foi escolhido. |
| `client/gui/battle_results/service.py:107,295,373`, `context.py:9` e `client/notification/actions_handlers.py:470` | **VERIFIED**. `requestResults(ctx, callback=None)` usa o controlador em memória ou chama o getter e posta um novo resultado. Reabertura em memória pode passar pela notificação interna sem emitir `onResultPosted` novamente. O lobby pede a última arena e uma notificação permite pedir uma arena específica. `waitForBattleResults(arenaUniqueID, callback=None)` repete tentativas no percurso analisado para Maps Training e Epic Battle, ficando a entrega automática de todos os resultados random tardios **UNVERIFIED**. |
| `client/gui/shared/gui_items/processors/common.py:150` e `client_common/shared_utils/account_helpers/BattleResultsCache.py` | **VERIFIED**. `BattleResultsGetter(arenaUniqueID).request()` usa a cache da conta. `BattleResultsCache.get(arenaUniqueID, callback)` consulta a cache, respeita estado non-player/cooldown e pode pedir o resultado ao servidor. `convertToFullForm(compactForm)` separa o avatar e as chaves compactas dos veículos pessoais. O coletor recebe o resultado já processado pelo cliente. |
| `client/gui/shared/personality.py:129,143,163,264,312,476`, `client/gui/mods/__init__.py`, `common/Event.py` | **VERIFIED / IMPLEMENTED**. O loader usa os callbacks `gui.mods` de conta, avatar e desconexão. A entrada em avatar e a desconexão limpam o serviço nativo. A subscrição é reconstituída de forma idempotente após essa limpeza. A transição Account → Avatar preserva a conta lógica. |
| `client/Avatar.py:2437`, `client/BattleReplay.py:1347`, `client/PlayerEvents.py:77` | **VERIFIED / IMPLEMENTED** quanto aos contratos. `onAvatarReady()` regista uma arena observada ao vivo. O estado de replay local, sinais de replay no servidor e observação da arena excluem a proveniência de replay. Requerer uma arena observada evita confiar apenas no estado no instante em que chega um callback tardio. |

O contexto exige realm e conta autenticada, correspondência entre o ID da conta no avatar pessoal bruto e no reutilizável, e arena observada durante a sessão. O veículo vem do resultado pessoal, independentemente de qual batalha ou veículo está ativo no instante da emissão. O registo mantém a hora original e as janelas aplicam a regra de reset já testada na Fase 2.

Uma reconexão da mesma conta no mesmo processo conserva a proveniência observada e pode retomar os registos normalizados pendentes com um novo agendamento. O logout invalida os callbacks antigos, cancela o agendamento e liberta o índice e o lock. A mudança de conta ou realm e o encerramento descartam pendências com diagnóstico. Uma arena que só aparece após reinício do processo, sem observação ao vivo nesse processo, é ignorada por falta de proveniência. Nenhum payload bruto fica na fila.

## Matriz de campos

| Campo | Origem cliente NA | Estado | Observação |
|---|---|---|---|
| Arena, conta, realm, veículo, modo | `arenaUniqueID`, `personal.avatar.accountDBID`, `constants.CURRENT_REALM`, chave compacta de `personal`, `common.bonusType` | VERIFIED / IMPLEMENTED / TESTED | `REGULAR=1` confirmado em `common/constants.py:278`. Usa-se a constante nativa. IDs serializados como strings. |
| Mapa | `common.arenaTypeID`, `ArenaType.g_cache[id].name` com `i18n.makeString` | VERIFIED / IMPLEMENTED / TESTED | Igual ao percurso de nome do mapa usado pelo formatter de mensagens. |
| Início, receção, duração, vida | `common.arenaCreateTime`, relógio UTC da receção, `common.duration`, `personal[vehicle].lifeTime` | VERIFIED / IMPLEMENTED / TESTED | O packer nativo lê os dois campos comuns como início e duração. Presença, unidades e relógios ainda serão comparados no cliente. |
| Fim | Campo explícito sem origem confirmada no contrato normal | UNVERIFIED | `null`. A duração e a criação da arena não são usadas para inferir o fim. |
| Vitória, empate, derrota | `reusable.getPersonalTeamResult()`, `PLAYER_TEAM_RESULT` | VERIFIED / IMPLEMENTED / TESTED | Exclui tipos de resultado sem correspondência. |
| Sobrevivência e mortes | `deathReason` comparado com `DEATH_REASON_ALIVE`, `deathCount` | VERIFIED / IMPLEMENTED / TESTED | Cada campo preserva a sua própria ausência. |
| Dano efetuado e recebido | `personal[vehicle].damageDealt`, `damageReceived` | VERIFIED / IMPLEMENTED / TESTED | `damageReceived` é um descritor distinto em `common/battle_results/battle_results_common.py:67`. `common/battle_results/__init__.py:32` inclui `VEHICLE_ALL` em `VEHICLE_SELF`. Se faltar, o adaptador devolve `null`. |
| Assistência de rádio, lagartas e stun | `damageAssistedRadio`, `damageAssistedTrack`, `damageAssistedStun` | VERIFIED / IMPLEMENTED / TESTED | O total nativo exibido soma rádio e lagartas. Stun é apresentado à parte. O total DSS requer ambas as parcelas, seguindo `components/personal.py:401` e `reusable/shared.py:517`. |
| Assistência WNX | A calculadora Tomato.gg usa uma entrada de assistência agregada | BLOCKED para resultados nativos | A correspondência e possível sobreposição das categorias do cliente carecem de confirmação primária. O código candidato do SettingsLab soma as três categorias. DSS mantém `wnx_assistance=null`. |
| Destruições, deteções, defesa e captura | `kills`, `spotted`, `droppedCapturePoints`, `capturePoints` | VERIFIED / IMPLEMENTED / TESTED | Apenas o registo pessoal. |
| Disparos, impactos e penetrações | `shots`, `directHits`, `piercings` | VERIFIED / IMPLEMENTED / TESTED | Contadores de saída. |
| XP base, XP total e XP livre | Veículo `originalXP`, avatar pessoal `xp`, `freeXP` | VERIFIED / IMPLEMENTED / TESTED | XP de veículo usa o campo que o modelo reutilizável escolhe como base. XP total e livre são os valores brutos do avatar entregues nesse resultado. |
| Reparação, munições e consumíveis | `autoRepairCost`, `autoLoadCost[0]`, `autoEquipCost[0]` | VERIFIED / IMPLEMENTED / TESTED | Custos em créditos, seguindo `reusable/economics_records.py:51`. As restantes moedas ficam fora do campo agregado. |
| Créditos brutos/líquidos | Cadeias de créditos no packer nativo de economia | UNVERIFIED | `null` até validar a representação final com prémio, reservas e custos. |

Dano recebido é o contador pessoal `damageReceived`. Impactos, penetrações recebidas, dano bloqueado, HP máximo e HP perdido têm semânticas separadas. O adaptador não calcula um substituto a partir desses valores. A fórmula WNX da Fase 2 permanece funcional para entradas explicitamente normalizadas. [Metodologia Tomato.gg](https://tomato.gg/wnx) · [Descrição do autor](https://tomato.gg/blog/posts/wnx)

## Persistência e desempenho

A normalização extrai apenas campos escalares no evento. A persistência é agendada através de `BigWorld.callback(0, ...)`. Um escritor abre o histórico na primeira entrega por contexto de conta e mantém o índice validado em memória. A política de merge da Fase 2 serve as duas entradas. O coletor aceita enriquecimento; o sinal nativo não fornece autorização para corrigir um valor conhecido. Conflitos isolam o resultado em causa e as outras entradas do lote continuam. Uma correção explícita pode usar `History.upsert(..., correction=True)` fora da sessão de escrita ativa.

| Runtime | Abrir índice, 50 000 batalhas | Duplicado com índice | Inserir + substituir ficheiro |
|---|---:|---:|---:|
| Python 2.7.18 | 3 837,28 ms | 0,06 ms | 3 678,25 ms |
| Python 3.12.5 | 865,37 ms | 0,05 ms | 367,14 ms |

Uma passagem por runtime, Windows 11 Pro N e Ryzen 7 5700G. Dados sintéticos e diretórios temporários. Ficheiro final de 36 189 650 bytes. A comparação confirma a eliminação da leitura integral por duplicado. O callback agendado continua a executar na thread principal, pelo que a primeira leitura e a gravação integral podem causar pausas. A validação NA deve medir esses tempos com volumes realistas. Se o custo o justificar, avaliar separadamente um escritor de I/O único fora da thread principal, limitado a registos normalizados, com conclusão entregue via callback. Uma mudança do backend de armazenamento fica fora deste trabalho.

## Validação NA proposta

1. Confirmar a versão e observar a ligação e remoção do listener com login, entrada em batalha, regresso ao lobby e desconexão.
2. Comparar um resultado aleatório regular real com o registo pessoal normalizado, incluindo dano recebido, hora, veículo, XP e custos.
3. Sair antes do fim, iniciar outra batalha, deixar concluir a anterior, reconectar e reabrir resultados. Determinar quais os percursos que emitem `onResultPosted` sem intervenção. Qualquer lacuna de entrega deve ser demonstrada antes de propor outro evento.
4. Reproduzir um replay de arena conhecida e outro de arena desconhecida. Confirmar exclusão nos dois casos e após fim da reprodução. Verificar também observadores, modos especiais e callbacks antigos.
5. Medir o custo do commit em vários volumes antes de expor dados ao DGI. A interface futura pode consumir o contrato da Fase 2 independentemente do ciclo de vida do coletor.

Os testes desta fase usam doubles e fixtures sintéticas. A validação runtime e a integração Gameface requerem aprovação separada.
