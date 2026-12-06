# Entrega 5 — Checklist de implantação demonstrativa

Este documento prepara a publicação futura do Educa+ Palmeira. Nenhum serviço foi criado no Render ou na Vercel, e nenhum deploy foi executado. A aprovação dos testes locais não torna o sistema pronto para produção.

Os dois repositórios permanecem na branch local `entrega-5`. Os valores entre `<` e `>` são espaços a preencher no momento da publicação. Não são endereços, senhas nem serviços existentes.

Atualização em 06/12/2026: o repositório do Frontend já contém a publicação da Vercel. A frase da seção 5 que diz que o Frontend não foi modificado descreve somente a etapa em que este checklist foi escrito. O health check continua em `GET /health` no domínio do Render. No domínio da Vercel esse caminho não é encaminhado e a página React responde no lugar.

## 1. O que já está validado

- Backend: 789 testes executados anteriormente, 782 aprovados, 7 ignorados e 0 falhas. Essa suíte não foi repetida nesta etapa porque o código não mudou.
- Frontend: 42 testes aprovados e build do Vite concluído em etapa anterior.
- Integração local, em etapa anterior, com Flask, Vite e SQLite temporário: login, sessão, CSRF, perfis, cadastros, notas, frequência, PDF e CSV.
- `vercel.json` revisado com a CLI e o compilador oficiais de rotas. Os prefixos `/api`, `/documentos` e `/relatorio` encaminham para `${RENDER_API_ORIGIN}` e carregam `Cache-Control: no-store` na própria rota.
- PostgreSQL descartável e isolado, criado nesta etapa fora do serviço já instalado. Detalhe na seção 3.
- Revisão dos arquivos de arranque: `scripts/iniciar_web.py`, `render.yaml`, `Procfile`, `requirements.txt` e `wsgi.py`.
- Proteção de rastreamento: nenhum `.db`, `.sqlite` ou `.env` está versionado. O `.gitignore` do Backend cobre `instance/`, `*.db`, `*.sqlite`, `*.sqlite3`, `.env`, `uploads/` e `var/backups/`. O do Frontend cobre `.env` e `dist/`.

## 2. O que ainda não foi validado

- Publicação real no Render e na Vercel.
- Cookie `Secure` no domínio HTTPS da Vercel.
- O proxy público com a origem real do Render, inclusive consulta, upload e tempo de resposta.
- Gunicorn em Linux. Ele não foi executado no Windows.
- A simulação local do comando publicado com Waitress. O pacote está no `requirements.txt`, mas não está instalado neste interpretador.
- Uma instalação limpa feita somente com `pip install -r requirements.txt`. O ensaio usou o Python já presente na máquina.
- Persistência de anexos depois de um redesploy.
- Os demais PDFs além do boletim já exercitado na integração local.

## 3. PostgreSQL descartável

O Windows já tem o serviço `postgresql-x64-18` em execução, escutando na porta 5432. As variáveis de teste já apontavam para `educamais_pg_test`, `educamais_migracao_test` e `educamais_restore_test` nesse serviço. Nenhuma conexão foi aberta com a porta 5432 e nenhum `CREATE` ou `DROP` foi executado nesses bancos.

Foi possível criar outro cluster, sem instalar serviço e sem usar o agrupamento existente:

- Binários já instalados em `C:\Program Files\PostgreSQL\18\bin`.
- Dados em `C:\Users\Alysson\AppData\Local\Temp\educamais-pg-e5-isolado\dados`.
- Escuta apenas em `127.0.0.1`, porta `55432`.
- Banco `educamais_e5_descartavel`, papel `educamais_e5`.
- O cluster não foi registrado como serviço do Windows. Ao final foi desligado. A porta 55432 fechou e a 5432 continuou com o serviço original. A senha em texto foi apagada. Os arquivos do cluster temporário permanecem fora dos repositórios.

Resultado, pelo procedimento real `inicializar_postgres_vazio`:

- Banco vazio: ação `schema_criado`, revisão `e5b91c2a7d10`.
- A cadeia aplicada foi `6c0839c174ab` → `c4e91f7a2b08` → `d8f31a6b4c20` → `e7a42c9d1b80` → `f8c20b3e4a91` → `b7e13c8a4d02` → `c3a91d7e5b04` → `d4e8f1a2b6c0` → `e5b91c2a7d10`.
- Foram gravados apenas a usuária fictícia `sec.ficticio.e5` e a escola `Escola Demonstracao Ficticia`, INEP `88000027`.
- O servidor foi desligado e iniciado de novo. A revisão e os dois registros continuavam lá.
- A segunda inicialização devolveu `inalterado` e `e5b91c2a7d10`. Nada foi apagado.
- Com a revisão alterada de propósito para `6c0839c174ab`, a inicialização e `exigir_schema_migrado` recusaram o arranque. A revisão antiga e a usuária permaneceram.
- A revisão foi então devolvida para `e5b91c2a7d10`. O startup completo aceitou o banco e a usuária continuou presente.

O primeiro processo de verificação parou depois que o cluster já tinha reiniciado. A comprovação foi concluída num segundo processo, em cerca de 4 segundos. Isso não alterou o resultado do banco.

Procedimento manual equivalente, se no futuro for preciso repetir em outro computador, sempre num cluster novo e nunca no serviço da porta 5432:

1. `initdb` num diretório temporário, com papel próprio e autenticação `scram-sha-256`.
2. Fixar `listen_addresses = '127.0.0.1'` e uma porta diferente de 5432.
3. Subir com `pg_ctl` e criar um banco de nome exclusivo.
4. Apontar só esse processo para `EDUCAMAIS_DATABASE_URI`, com `EDUCAMAIS_ENV=development` e `EDUCAMAIS_DEMO=0`.
5. Executar `flask educamais inicializar-banco-vazio` ou o trecho equivalente de `scripts/iniciar_web.py`.
6. Conferir `alembic_version = e5b91c2a7d10`.
7. Inserir somente registros fictícios, reiniciar o cluster e repetir a inicialização.
8. Para a recusa, observar um banco propositalmente numa revisão anterior: o processo deve encerrar sem aplicar `upgrade`.

## 4. Problemas técnicos identificados

- Python 3.14.10, pedido por `.python-version` e `render.yaml`, não está instalado nesta máquina. O ambiente limpo usou Python 3.14.7. A diferença de correção ainda não foi executada no 3.14.10.
- Uma instalação limpa dos pinos, fora do Python global, concluiu com Flask 3.0.3, Waitress 3.0.2, Gunicorn 23.0.0, psycopg 3.3.4, ReportLab 4.4.4 e Pillow 12.3.0. O `pip check` não achou conflito. As dependências transitivas resolveram Werkzeug 3.1.9 e SQLAlchemy 2.1.8. A suíte anterior de 789 testes tinha Flask 3.1.3 e SQLAlchemy 2.0.52. Os pinos não foram alterados: Flask 3.0.3 importou, migrou até `e5b91c2a7d10` e executou o procedimento do administrador.
- No Windows, `import gunicorn` funciona e `gunicorn.app.wsgiapp` falha com `No module named 'fcntl'`. O Gunicorn não foi executado. A validação do processo publicado continua pendente em Linux.
- `EDUCAMAIS_TRUSTED_PROXY_COUNT=1` confia somente no salto mais próximo, o balanceador do Render. A Vercel fica na frente desse salto. O cookie de sessão não depende desse número: em produção ele é `Secure`, `HttpOnly`, `SameSite=Lax` e sem `Domain`. Não aumente a contagem sem medir os cabeçalhos reais.
- O plano gratuito do Render não conserva o disco do serviço web, não oferece shell nem job avulso, e o PostgreSQL gratuito expira 30 dias após a criação. Há mais 14 dias para mudar de plano antes do Render apagar os dados. Não há backup gerenciado nesse banco. Anexos em `instance/uploads` somem quando o serviço reinicia, redesplanta ou adormece.

## 5. Arquivos alterados

- Criado: `src/administrador_inicial.py`.
- Criado: `tests/test_administrador_inicial.py`.
- Alterados: `src/migracoes.py`, `scripts/iniciar_web.py`, `render.yaml`, `.env.example` e este checklist.
- Nenhuma versão de dependência foi mudada.
- O Frontend não foi modificado.
- Não houve commit nem push.

## 6. Resultado dos testes desta etapa

No ambiente virtual limpo, com os pinos do `requirements.txt`: 13 testes executados, 12 aprovados, 1 ignorado e 0 falhas. O ignorado é o ensaio que usaria o PostgreSQL compartilhado da porta 5432; ele não foi conectado.

O teste novo, num cluster PostgreSQL criado só para isso na porta 55441, criou o dirigente fictício, recusou a segunda conta, registrou a autorização adicional na auditoria sem a senha, e recusou schema na revisão `6c0839c174ab`. A senha de ensaio não apareceu na mensagem de erro nem no ambiente do processo depois do provisionamento.

A suíte de 789 testes não foi repetida. Os pinos do `requirements.txt` não mudaram.

## 7. Sequência exata para a implantação futura

Execute esta sequência somente quando a publicação for autorizada. A ordem importa.

### 7.1 PostgreSQL no Render

1. Criar um PostgreSQL novo, exclusivo do demonstrativo. Não reutilizar banco local, acadêmico nem de teste.
2. Guardar a connection string interna fornecida pelo Render. O aplicativo aceita `postgres://` e `postgresql://` e normaliza para `postgresql+psycopg`.
3. Não importar `instance/educamais_entrega4.db` nem outro SQLite.
4. Não executar `flask db downgrade`. As funções `downgrade` removem tabelas; o arranque nunca as chama.

### 7.2 Web Service no Render

1. Serviço web Python, repositório do Backend, branch `entrega-5`.
2. Plano e região ficam para a decisão de publicação. O `render.yaml` descreve um serviço `free`, sem pre-deploy.
3. Build: `pip install -r requirements.txt`.
4. Start: `python scripts/iniciar_web.py`. O `Procfile` repete esse comando.
5. No Linux o script substitui o processo por `gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --timeout 120`. `$PORT` é a porta injetada pelo Render. Valor não numérico encerra o processo.
6. Health check path: `/health`.
7. O caminho responde sem autenticação. Com banco acessível, o corpo é `data.status = ok` e HTTP 200. Se o `SELECT 1` falhar, a resposta é HTTP 503 e a mensagem `Banco de dados indisponível`, sem segredo e sem stack trace.
8. Se a revisão Alembic não for `e5b91c2a7d10`, `wsgi.py` encerra antes de escutar. Isso é recusa segura, não falha a contornar.

### 7.3 Variáveis do Backend

Definir no painel, nunca no Git:

- `EDUCAMAIS_ENV=production`
- `EDUCAMAIS_DEMO=0`
- `EDUCAMAIS_DEBUG=0`
- `EDUCAMAIS_INICIALIZAR_BANCO_VAZIO=1`
- `EDUCAMAIS_PROXY_FIX=1`
- `EDUCAMAIS_TRUSTED_PROXY_COUNT=1`
- `EDUCAMAIS_SECRET_KEY`: valor aleatório com pelo menos 32 caracteres, diferente das chaves de desenvolvimento. O blueprint pede geração automática. Não colar chave de exemplo.
- `EDUCAMAIS_DATABASE_URI`: connection string interna do PostgreSQL novo. Se esta variável e `EDUCAMAIS_DATABASE_URL` ficarem vazias, o código usa `DATABASE_URL`. Se alguma das duas estiver preenchida, ela vence `DATABASE_URL`.
- `EDUCAMAIS_CORS_ORIGINS`: vazio. A arquitetura é same-origin; lista vazia não emite `Access-Control-Allow-Origin`.
- `PYTHON_VERSION=3.14.10`, como no `render.yaml`.

Produção recusa SQLite, demo, debug, cookie sem `Secure` e ausência de URI. O startup não cria administrador e não copia o SQLite local.

`EDUCAMAIS_INICIALIZAR_BANCO_VAZIO=1` só executa Alembic quando o PostgreSQL não tem tabelas. Se já houver tabelas e a revisão for o head, a ação é `inalterado`. Se a revisão for outra, ou se houver tabelas sem `alembic_version`, o processo termina sem `DROP` e sem `upgrade`.

No primeiro boot de um banco vazio, o startup também garante a configuração acadêmica padrão, se a linha não existir, e a matriz municipal de 2026, se ainda não estiver gravada. As duas rotinas são idempotentes e não reescrevem linha já persistida.

### 7.4 Primeira conta fictícia

O schema sobe sem usuário e `EDUCAMAIS_DEMO=0` não cria conta. O plano gratuito não tem shell nem job avulso, e o comando local não deve ser tratado como se alcançasse o banco remoto.

1. No painel do Web Service, sem colocar nada no Git, defina `EDUCAMAIS_PROVISIONAR_ADMIN_INICIAL=1`, `EDUCAMAIS_ADMIN_INICIAL_LOGIN` e `EDUCAMAIS_ADMIN_INICIAL_NOME`.
2. Defina `EDUCAMAIS_ADMIN_INICIAL_SENHA` no mesmo painel. Ela não entra no `startCommand`, no `render.yaml` nem em argumento.
3. Publique. O `scripts/iniciar_web.py` cria um dirigente somente se não houver conta municipal com senha. Em seguida retira a senha do ambiente do processo antes de o Gunicorn escutar.
4. Entre com essa conta fictícia e, no mesmo painel, apague `EDUCAMAIS_ADMIN_INICIAL_SENHA` e desligue a flag. O próximo arranque não cria outra conta.
5. Onde houver terminal, o comando manual é `flask educamais criar-administrador-inicial --login <login> --nome <nome>`. A senha é pedida sem eco. Se já existir administrador ativo, o comando recusa. Outra conta municipal exige `--autorizar-adicional` e `--motivo`, e o motivo fica na auditoria sem a senha.

Não reaproveite senha de teste, não a grave neste checklist e não a envie por argumento.

### 7.5 Frontend na Vercel

1. Projeto do Frontend, branch `entrega-5`, sem alterar o código nesta etapa.
2. Build já definido no `package.json`: `node scripts/validar-origem-render.mjs && vite build`.
3. `VITE_API_BASE_URL` vazia no ambiente e nos arquivos de ambiente. Valor preenchido faz o build falhar.
4. `RENDER_API_ORIGIN`: origem HTTPS real do Web Service, sem caminho, sem consulta e sem barra final. Só existe depois que o Render fornecer o endereço. O build da Vercel falha se essa variável estiver ausente ou inválida.
5. Não definir `EDUCAMAIS_CORS_ORIGINS` com o domínio da Vercel. O navegador deve falar apenas com o domínio da Vercel; o `vercel.json` encaminha a API.
6. Logos permanecem em `public/static/img`. `/static` não é encaminhado ao Render.

### 7.6 Validação depois da publicação

Usar somente dados fictícios.

1. `GET /health` no domínio do Render retorna 200 e `data.status = ok`. No domínio da Vercel, `/health` não é encaminhado e devolve a página React. A checagem de saúde usa a URL do Backend.
2. Abrir o domínio da Vercel. O navegador não deve chamar o host do Render.
3. `GET /api/csrf-token` grava `educamais_sessao` com `HttpOnly`, `Secure` e `SameSite=Lax`, sem `Domain`.
4. Login sem `X-CSRF-Token` retorna 400. Login com o token retorna 200.
5. `GET /api/me` autentica. Atualizar a página mantém a sessão.
6. Logout e, em seguida, `GET /api/me` retornam 401.
7. Uma alteração autenticada sem CSRF retorna 400.
8. Perfil sem permissão recebe 403. Identificador inexistente recebe 404.
9. Um boletim PDF começa com `%PDF` e contém o registro fictício. Um CSV traz o cabeçalho `Data,Escola,Professor,Turma,Disciplina,Dia da semana,Qtd. aulas,Motivo,Situação`.
10. A resposta da API traz `Cache-Control: no-store`.
11. Reiniciar o Web Service não apaga a escola fictícia nem muda a revisão Alembic.

### 7.7 Aceitar ou rejeitar

Aceitar o demonstrativo somente se todos os itens de 7.6 passarem e o navegador usar apenas caminhos relativos.

Rejeitar, e não “consertar” enfraquecendo autenticação, se ocorrer qualquer um destes casos:

- o processo não escuta ou `/health` responde 503;
- a revisão Alembic é diferente de `e5b91c2a7d10`;
- o segundo arranque altera ou apaga dados;
- o cookie perde `HttpOnly` ou `Secure`, ganha `Domain`, ou a origem cruzada passa a ser necessária;
- o JavaScript publicado contém a origem do Render ou uma base absoluta de API;
- aparece `Access-Control-Allow-Origin: *` ou origem cruzada liberada;
- PDF ou CSV não correspondem ao registro fictício;
- alguma credencial, `.env` ou SQLite entrou no artefato publicado;
- um upload é apresentado como permanente no disco do plano gratuito.

## 8. Riscos restantes e critérios de aprovação

- O primeiro acesso ao plano gratuito pode consumir boa parte dos 120 segundos do proxy e do Gunicorn. Health check lento nessa janela não deve ser contornado com timeout irrestrito.
- Upload próximo de 10 MB e PDF grande não foram medidos através da Vercel. O Flask recusa corpo acima de 10 MB.
- Dois proxies existem no caminho publicado. A contagem confiável continua em 1 até haver medição dos cabeçalhos.
- O Python local não reproduz o ambiente pinado do Render. A primeira build publicada precisa ser lida por completo.
- Anexos e backups locais não sobrevivem como arquivo no serviço web gratuito. A estratégia futura é copiar o pacote com `flask educamais backup` para uma máquina controlada pela operação, ou adotar depois um armazenamento de objetos. Nesta etapa não se cria conta, disco nem bucket. `/static/uploads` continua respondendo 404.
- O PostgreSQL do Render, quando for criado, persiste as linhas do demonstrativo. Ele não torna o disco do serviço web durável.
- Dados reais de alunos e servidores continuam fora do demonstrativo.

O Educa+ está preparado para iniciar a publicação demonstrativa quando houver autorização. Não está validado em produção e não deve ser declarado pronto para uso real da rede municipal.
