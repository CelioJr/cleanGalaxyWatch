---
name: galaxy-watch-optimization
description: Orientar o inventário seguro de um Galaxy Watch 4 antes de planejar otimizações de bateria e desempenho.
---

# Galaxy Watch Optimization

Leia `GLOSSARY.md` e a especificação do projeto antes de orientar mudanças no relógio. O CLI oferece inventário, prévia, snapshot de configuração, aplicação de um pacote por vez e rollback. A validação no relógio real ainda está pendente.

1. Oriente o usuário a parear o Galaxy Watch 4 por ADB via Wi-Fi conforme a [documentação da Samsung](https://developer.samsung.com/health/sensor/guide/connect-watch.html). Confirme que `adb devices -l` mostra apenas o relógio conectado.
2. Execute `python3 scripts/watchctl.py inspect` para ver modelo, build e pacotes. Use `--json` somente quando for necessário processar a saída localmente.
3. Se o ADB estiver ausente, houver mais de um dispositivo, o estado estiver offline ou o modelo não for Galaxy Watch 4, pare e explique o erro. Não adivinhe uma lista de pacotes para desativar.
4. Depois de revisar o inventário com o usuário, ajude-o a preencher um catálogo local de candidatos com função, motivo, risco e grupo. Use `python3 scripts/watchctl.py plan --catalog <catálogo-local> --dispensable <função>` para mostrar uma prévia apenas das funções que ele declarou dispensáveis. Verifique se nenhum pacote das **funções essenciais** foi classificado incorretamente.
5. Trate a saída bruta e o catálogo local como dados do usuário. Não publique identificadores do dispositivo nem inventários completos no GitHub.
6. Antes de qualquer aplicação, execute `python3 scripts/watchctl.py snapshot`. Confirme que a prévia corresponde ao mesmo relógio e que o pacote está associado a uma **função dispensável**. A aplicação exige que o usuário digite o nome exato do pacote; não forneça essa confirmação por ele.
7. Após cada mudança, ajude o usuário a verificar as **funções essenciais**. Para desfazer a mudança registrada, use `python3 scripts/watchctl.py rollback --package <pacote>`. Se o ADB caiu, reconecte primeiro. O rollback pede confirmação antes de reativar um pacote desativado; deixe essa decisão com o usuário. Não aplique grupos nem declare um **perfil validado** antes dos testes no relógio real.
