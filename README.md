# MintBoost

Aplicativo nativo em **GTK 3** e **Português do Brasil** criado especialmente para manter notebooks com **Linux Mint** sempre limpos, otimizados e fluidos — com **zero dependências pip** e foco total em segurança.

## Funcionalidades

- **Visão Geral (Dashboard)**
  - Pontuação de saúde (0–100) calculada a partir de métricas reais do sistema
  - Medidores circulares em tempo real (CPU, RAM, Disco `/`, Swap)
  - Temperatura da CPU, bateria (nível, status e saúde), perfil de energia, tipo de disco (SSD/HDD), uptime e carga média
  - Botão de **Otimização Completa** com 1 clique e modo **Simular (Dry-Run)**
  - Recomendações inteligentes adaptadas ao seu notebook
- **Limpeza Inteligente**
  - **Usuário (sem senha)**: miniaturas, Lixeira, caches temporários de apps, runtimes Flatpak não usados e cache de navegadores (Chrome, Chromium, Brave, Firefox, Edge — **nunca** apaga senhas, histórico ou cookies; ignora navegadores abertos)
  - **Sistema (apenas 1 solicitação de senha via `pkexec`)**: cache do APT, pacotes órfãos (`autoremove --purge`), resíduos de configuração (`dpkg` status `rc`), logs do `systemd-journald`, `/var/crash` e arquivos antigos em `/tmp` (+7 dias)
  - Opção avançada opcional de TRIM de SSD (`fstrim -av`) e liberação de cache da RAM (desmarcada por padrão)
- **Desempenho & Notebook**
  - Alternância de perfil de energia (`powerprofilesctl`: Economia de energia / Equilibrado / Desempenho)
  - Ajuste persistente de `vm.swappiness` e `vm.vfs_cache_pressure` em `/etc/sysctl.d/99-mintboost.conf`
  - Status de ZRAM e ativação do timer semanal `fstrim.timer` para SSD/NVMe
  - Verificação e atualização de pacotes APT
- **Inicialização**
  - Análise do tempo de boot (`systemd-analyze` e `systemd-analyze blame`)
  - Ativar/desativar aplicativos na inicialização da sessão (`~/.config/autostart`) sem apagar arquivos
- **Automação & Histórico**
  - Agendamento de limpeza automática segura do usuário via `systemd --user` timer (diário, semanal ou quinzenal), com notificação nativa e baixa prioridade (`Nice=19`)
  - Política configurável de retenção de logs do `journald`
  - Histórico persistente com espaço acumulado liberado

## Segurança

- Nenhuma ação destrutiva ou "milagrosa" — o cache de RAM só é limpo se você marcar manualmente.
- Privilegios de administrador são executados por um helper restrito (`/usr/lib/mintboost/mintboost-helper`) com allowlist estrita de comandos e validação de parâmetros.
- Todas as limpezas de sistema são agrupadas em **um único** `pkexec` (você digita a senha apenas uma vez).
- Possui modo **Simular (Dry-Run)** em todas as limpezas.

## Como executar (sem instalar)

```bash
./run.sh
```

## Como instalar no sistema

### Opção 1 — Pacote `.deb` (recomendado no Linux Mint)

```bash
./build_deb.sh
sudo apt install ./dist/mintboost_1.0.0_all.deb
```
*(Ou dê duplo clique em `dist/mintboost_1.0.0_all.deb` para abrir com o GDebi.)*

### Opção 2 — Script direto

```bash
sudo ./install.sh
```

Para remover:

```bash
sudo ./uninstall.sh
```

## Uso pelo terminal (CLI)

```bash
mintboost --status                # Pontuação de saúde e métricas atuais
mintboost --scan                  # Varredura somente-leitura
mintboost --auto-clean --dry-run  # Simula a limpeza automática
mintboost --auto-clean            # Executa a limpeza automática segura de usuário
```
