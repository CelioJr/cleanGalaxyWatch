# cleanGalaxyWatch

Ferramentas para investigar bateria e desempenho do Galaxy Watch 4 durante exercícios. O CLI já oferece inventário, prévia, snapshot de configuração, aplicação de **um pacote por vez** e rollback. A validação no relógio real ainda está prevista no [ticket #7](https://github.com/CelioJr/cleanGalaxyWatch/issues/7).

## Requisitos

- macOS com Python 3.9 ou mais recente.
- Android SDK Platform Tools (`adb`) no `PATH`.
- Galaxy Watch 4 com ADB por Wi-Fi habilitado.

A [Samsung documenta o pareamento por Wi-Fi](https://developer.samsung.com/health/sensor/guide/connect-watch.html). Conecte o Mac e o relógio à mesma rede, habilite as opções de desenvolvedor e a depuração sem fio no relógio, execute `adb pair` com o endereço e código exibidos, depois `adb connect` com o endereço de conexão. Confirme a conexão com `adb devices -l`.

## Inventário

```sh
python3 scripts/watchctl.py inspect
```

Para obter o resultado em JSON local:

```sh
python3 scripts/watchctl.py inspect --json
```

O comando exige exatamente um dispositivo ADB conectado e confirma que o modelo pertence à família Galaxy Watch 4 antes de ler a lista de pacotes. Ele mostra o modelo, a versão Android, a identificação da build, uma impressão digital do Android ID e os pacotes habilitados ou desabilitados para o usuário principal. Nenhum pacote é alterado.

O inventário pode conter o identificador de conexão do relógio. Não envie a saída bruta ao repositório público. Se o modelo, a versão ou a conexão não forem reconhecidos, pare antes de planejar qualquer otimização.

## Prévia de candidatos

Depois de revisar o inventário, copie o [catálogo de exemplo](examples/candidates.example.json) para `.local/candidates.json` e substitua o pacote fictício por pacotes reais que você tenha associado a uma função dispensável. O catálogo local deve conter, para cada candidato, `package`, `function`, `reason`, `risk` (`low`, `medium` ou `high`) e `group`. Ele não é uma lista validada para o Galaxy Watch 4.

```sh
mkdir -p .local
cp examples/candidates.example.json .local/candidates.json
python3 scripts/watchctl.py plan --catalog .local/candidates.json --dispensable music
```

Repita `--dispensable` para cada função que você não usa. O plano mostra apenas pacotes habilitados, presentes no catálogo e associados às funções selecionadas. Funções essenciais como saúde, frequência cardíaca, GPS, sincronização, notificações, chamadas e atualizações não podem ser marcadas como dispensáveis pelos seus nomes reservados. Pacotes dos namespaces Android, Google, Samsung e Sec ficam fora do plano até termos uma classificação validada no relógio real. Revise cada associação do catálogo: um nome de função incorreto ainda pode classificar mal outros pacotes. Mantenha o catálogo local e a saída bruta fora do Git.

## Snapshot, aplicação e rollback

Crie um snapshot de configuração antes de qualquer alteração:

```sh
python3 scripts/watchctl.py snapshot
```

O snapshot e o histórico ficam em `~/Library/Application Support/cleanGalaxyWatch`, fora do repositório. O snapshot não é sobrescrito. Depois de revisar o plano, aplique **um** candidato por vez:

```sh
python3 scripts/watchctl.py apply --catalog .local/candidates.json --dispensable music --package com.example.music
```

O CLI mostra a prévia e pede que você digite o nome exato do pacote para aprovar. O pacote do exemplo é fictício; substitua-o por um candidato real da prévia. Esta versão usa apenas `pm disable-user --user 0` e exige rollback antes de aplicar outro pacote.

Para restaurar a mudança registrada:

```sh
python3 scripts/watchctl.py rollback --package com.example.music
```

Se o pacote ainda estiver desativado, o CLI pede que você digite o nome exato novamente antes de reativá-lo. Isso permite revisar uma mudança feita manualmente desde a aplicação. Se a conexão ADB cair, reconecte o relógio antes do rollback; o endereço Wi-Fi pode mudar, mas a identidade estável do dispositivo continua vinculada ao snapshot. O histórico preserva tentativas de aplicação ou restauração não confirmadas. O snapshot de configuração cobre apenas o estado dos pacotes e mudanças feitas pelo CLI; não é backup dos dados pessoais ou apps.

## Desenvolvimento

```sh
python3 -m unittest discover -s tests
```

Os testes exercitam o CLI com um ADB simulado; não precisam de relógio conectado.
