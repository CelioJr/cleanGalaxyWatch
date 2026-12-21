---
name: galaxy-watch-optimization
description: Orientar o inventário seguro de um Galaxy Watch 4 antes de planejar otimizações de bateria e desempenho.
---

# Galaxy Watch Optimization

Read `GLOSSARY.md` and the project specification before advising changes to the watch. The CLI supports inventory, previews, configuration snapshots, approved group or single-package application, and rollback. Validation on the real watch is still pending.

1. Oriente o usuário a parear o Galaxy Watch 4 por ADB via Wi-Fi conforme a [documentação da Samsung](https://developer.samsung.com/health/sensor/guide/connect-watch.html). Confirme que `adb devices -l` mostra apenas o relógio conectado.
2. Execute `python3 scripts/watchctl.py inspect` para ver modelo, build e pacotes. Use `--json` somente quando for necessário processar a saída localmente.
3. Se o ADB estiver ausente, houver mais de um dispositivo, o estado estiver offline ou o modelo não for Galaxy Watch 4, pare e explique o erro. Não adivinhe uma lista de pacotes para desativar.
4. Depois de revisar o inventário com o usuário, ajude-o a preencher um catálogo local de candidatos com função, motivo, risco e grupo. Use `python3 scripts/watchctl.py plan --catalog <catálogo-local> --dispensable <função>` para mostrar uma prévia apenas das funções que ele declarou dispensáveis. Verifique se nenhum pacote das **funções essenciais** foi classificado incorretamente. A prévia de `apply --group <grupo>` lista todos os candidatos elegíveis do grupo e pede aprovação explícita do grupo antes de qualquer escrita.
5. Trate a saída bruta e o catálogo local como dados do usuário. Não publique identificadores do dispositivo nem inventários completos no GitHub.
6. Antes da primeira aplicação, execute `python3 scripts/watchctl.py snapshot`. Confirme que a prévia corresponde ao mesmo relógio e que os pacotes estão associados a **funções dispensáveis**. A aplicação exige que o usuário digite o nome exato do grupo (ou do pacote com `--package`) para aprovar; não forneça essa confirmação por ele. Se uma build, versão ou variante mudou desde o snapshot, pare a aplicação. Faça novo inventário e plano e crie um snapshot em outro diretório privado antes de começar uma sessão nessa versão.
7. Após cada grupo, faça verificações rápidas das **funções essenciais**: Samsung Health, frequência cardíaca, GPS, sincronização, notificações e chamadas. Se algo falhar, pare e restaure as mudanças registradas antes de continuar. Um erro de ADB interrompe o grupo; o histórico marca cada pacote aplicado e a tentativa não confirmada para que o usuário saiba o estado parcial.
8. Para desfazer uma mudança específica, use `python3 scripts/watchctl.py rollback --package <pacote>`. Para restaurar todas as mudanças registradas, use `python3 scripts/watchctl.py rollback --all`. Se o ADB caiu, reconecte antes: pareie via Wi-Fi com `adb pair` se necessário, execute `adb connect` no endereço de conexão e confirme com `adb devices -l` que apenas o relógio está conectado. O rollback pede confirmação antes de reativar uma operação registrada; após atualização do sistema também pede confirmação exata do pacote. Não declare um **perfil validado** antes dos testes no relógio real.
