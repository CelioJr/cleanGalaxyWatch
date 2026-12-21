# cleanGalaxyWatch

Ferramentas para investigar bateria e desempenho do Galaxy Watch 4 durante exercícios. O projeto está sendo construído por etapas. **Neste momento, apenas o inventário somente leitura está disponível.** O CLI ainda não desativa pacotes nem cria snapshots de configuração.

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

O comando exige exatamente um dispositivo ADB conectado e confirma que o modelo pertence à família Galaxy Watch 4 antes de ler a lista de pacotes. Ele mostra o modelo, a versão Android, a identificação da build e os pacotes habilitados ou desabilitados para o usuário principal. Nenhum pacote é alterado.

O inventário pode conter o identificador de conexão do relógio. Não envie a saída bruta ao repositório público. Se o modelo, a versão ou a conexão não forem reconhecidos, pare antes de planejar qualquer otimização.

## Desenvolvimento

```sh
python3 -m unittest discover -s tests
```

Os testes exercitam o CLI com um ADB simulado; não precisam de relógio conectado.
