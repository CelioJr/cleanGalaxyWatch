# cleanGalaxyWatch

Ferramentas para investigar bateria e desempenho do Galaxy Watch 4 durante exercícios. O CLI oferece inventário, prévia, snapshot de configuração, aplicação aprovada por grupos e rollback individual ou total. A validação no relógio real ainda está prevista no [ticket #7](https://github.com/CelioJr/cleanGalaxyWatch/issues/7).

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

O snapshot e o histórico ficam em `~/Library/Application Support/cleanGalaxyWatch`, fora do repositório. O snapshot não é sobrescrito. Depois de revisar o plano, aplique um grupo por etapa:

```sh
python3 scripts/watchctl.py apply --catalog .local/candidates.json --dispensable music --group media
```

O CLI mostra a prévia de cada candidato do grupo, com pacote, risco e motivo, e pede que você digite o nome exato do grupo para aprovar. Depois da aprovação, ele relê a identidade e o estado imediatamente antes de cada escrita. Se o estado mudou desde a prévia, interrompe o grupo e registra o conflito sem adicionar essa mudança externa ao rollback. O pacote do exemplo é fictício; substitua-o por candidatos reais da prévia. Para aprovar só um pacote, use `--package <pacote>` no lugar de `--group <grupo>`. As escritas usam apenas `pm disable-user --user 0`.

Se um pacote falhar, o grupo para imediatamente. O histórico mantém cada pacote concluído como `applied` e a tentativa com resultado incerto como `unconfirmed`; os pacotes seguintes não são tentados. Verifique o relógio e use o rollback para recuperar o que já mudou antes de tentar novamente.

Depois de cada grupo, confira rapidamente Samsung Health, frequência cardíaca, GPS, sincronização, notificações e chamadas no relógio. Se uma função essencial falhar, pare a otimização e faça rollback antes de prosseguir.

Para restaurar a mudança de um pacote:

```sh
python3 scripts/watchctl.py rollback --package com.example.music
```

Para restaurar todas as mudanças registradas, em ordem inversa:

```sh
python3 scripts/watchctl.py rollback --all
```

O rollback total mostra a lista de pacotes e pede `ALL`; cada pacote que precisa de escrita pede também sua confirmação exata. O CLI só toca em pacotes com operação registrada no histórico. Se o estado divergiu por uma ação externa, ele pede aprovação específica antes de desativar de novo; se o pacote já voltou ao estado anterior, registra que não precisou escrever. O histórico preserva tentativas de aplicação ou restauração não confirmadas.

Se a conexão ADB cair, reconecte o relógio antes do rollback: pareamento Wi-Fi (`adb pair`) se necessário, conexão (`adb connect`) e confirmação de um único relógio com `adb devices -l`. O endereço Wi-Fi pode mudar, mas a identidade estável do dispositivo continua vinculada ao snapshot.

Uma atualização do sistema ou mudança de variante invalida o snapshot da sessão para novas aplicações. O `apply` sempre refaz inventário e prévia e recusa uma variante, versão ou build diferente. Execute `inspect` e `plan` para revisar o estado atualizado, depois crie um snapshot em outro diretório privado para iniciar uma sessão nova; não sobrescreva o snapshot anterior. Exemplo: `python3 scripts/watchctl.py snapshot --state-dir "$HOME/Library/Application Support/cleanGalaxyWatch/R870XXU2"`, e passe o mesmo `--state-dir` aos comandos `apply` e `rollback` dessa nova sessão. O histórico antigo continua ligado ao relógio pela impressão digital estável e variante. Em um rollback antigo após atualização, confirme o nome exato do pacote para autorizar a restauração da operação registrada. O snapshot de configuração cobre apenas o estado dos pacotes e mudanças feitas pelo CLI; não é backup dos dados pessoais ou apps.

## Desenvolvimento

```sh
python3 -m unittest discover -s tests
```

Os testes exercitam o CLI com um ADB simulado; não precisam de relógio conectado.
