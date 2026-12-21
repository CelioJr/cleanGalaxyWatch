---
name: galaxy-watch-optimization
description: Orientar o inventário seguro de um Galaxy Watch 4 antes de planejar otimizações de bateria e desempenho.
---

# Galaxy Watch Optimization

Leia `GLOSSARY.md` e a especificação do projeto antes de orientar mudanças no relógio. A primeira versão disponível do CLI oferece apenas inventário somente leitura.

1. Oriente o usuário a parear o Galaxy Watch 4 por ADB via Wi-Fi conforme a [documentação da Samsung](https://developer.samsung.com/health/sensor/guide/connect-watch.html). Confirme que `adb devices -l` mostra apenas o relógio conectado.
2. Execute `python3 scripts/watchctl.py inspect` para ver modelo, build e pacotes. Use `--json` somente quando for necessário processar a saída localmente.
3. Se o ADB estiver ausente, houver mais de um dispositivo, o estado estiver offline ou o modelo não for Galaxy Watch 4, pare e explique o erro. Não adivinhe uma lista de pacotes para desativar.
4. Depois de revisar o inventário com o usuário, ajude-o a preencher um catálogo local de candidatos com função, motivo, risco e grupo. Use `python3 scripts/watchctl.py plan --catalog <catálogo-local> --dispensable <função>` para mostrar uma prévia apenas das funções que ele declarou dispensáveis. Verifique se nenhum pacote das **funções essenciais** foi classificado incorretamente.
5. Trate a saída bruta e o catálogo local como dados do usuário. Não publique identificadores do dispositivo nem inventários completos no GitHub.
6. Até que snapshot de configuração, aplicação e rollback sejam implementados e validados, não altere pacotes do relógio.
