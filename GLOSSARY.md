# Galaxy Watch Optimization

Vocabulário compartilhado para decidir quais mudanças melhoram o uso do relógio durante exercícios sem perder as capacidades que precisam continuar funcionando.

## Linguagem

**Otimização**:
Mudança avaliada pela autonomia da bateria e pela fluidez durante um **treino**, preservando as **funções essenciais**.

**Treino**:
Sessão de exercício registrada no relógio com dados de atividade e, quando aplicável, frequência cardíaca e GPS.

**Funções essenciais**:
Capacidades que devem continuar disponíveis após a **otimização**: registro de treinos no Samsung Health, frequência cardíaca, GPS, sincronização com o celular, notificações, chamadas e atualizações do relógio.

**Treino de referência**:
Sessão de 30 minutos registrada no Samsung Health com frequência cardíaca e GPS, usada para comparar o relógio antes e depois de uma **otimização**.

**Snapshot de configuração**:
Registro do estado dos pacotes e das configurações que o projeto poderá alterar no **relógio-alvo**, feito antes da primeira mudança.
_Evitar_: backup completo

**Rollback**:
Restauração das mudanças registradas pelo projeto a partir de um **snapshot de configuração**, respeitando alterações posteriores feitas fora dele.

**Relógio-alvo**:
Galaxy Watch 4 usado para validar a primeira versão da **otimização** e do **rollback**.

**Candidato à desativação**:
Pacote do **relógio-alvo** associado a uma função marcada como dispensável pelo usuário e proposto para uma **otimização**; só passa a ser uma mudança após aprovação explícita.

**Grupo de aplicação**:
Conjunto de **candidatos à desativação** que o usuário revisa e aprova como uma etapa; uma falha interrompe a etapa e mantém no histórico o resultado de cada pacote.

**Função dispensável**:
Capacidade do **relógio-alvo** que o usuário declarou não precisar manter, distinta das **funções essenciais**.

**Perfil validado**:
Conjunto de **candidatos à desativação** aprovados e testados para uma variante e versão específicas do **relógio-alvo**, sem perda das **funções essenciais**.
