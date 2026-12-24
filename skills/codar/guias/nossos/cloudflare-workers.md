# Cloudflare Workers

- **Configuração:** `wrangler.jsonc`, com `compatibility_date`. Depois de mudar bindings, gere os tipos com o script do projeto (`wrangler types`).
- **Segredos** nunca no `wrangler.jsonc` nem no código: `wrangler secret put NOME`. Em desenvolvimento, `.dev.vars` fora do git.
- **Estado global não é confiável:** a variável de módulo pode sumir ou ser dividida entre pedidos. Dado de um pedido não fica nela. Guarde em Durable Object, D1, KV ou R2.
- **Escolha do armazenamento:** Durable Object para coordenar e ter consistência; D1 para SQL; R2 para arquivos; KV para leitura frequente que pode demorar a atualizar.
- **Durable Object com SQLite:** a classe entra em `migrations` com `new_sqlite_classes`. Nunca mude uma migração já publicada: acrescente outra tag. SQL com `?`, sem juntar texto.
- **Trabalho depois da resposta:** `ctx.waitUntil(...)`. Uma promise solta pode ser cortada.
- **Corpo grande:** passe o stream adiante, sem `await request.arrayBuffer()`. A memória do Worker é limitada.
- **Autenticação:** confira o token antes de ler o corpo e compare em tempo constante. Responda igual para "não existe" e "não pode".
- **Entrada:** valide método, tamanho, tipo e campos. Não devolva a mensagem interna do erro.
- **Node:** nem todo módulo existe. Prefira as APIs da web; `nodejs_compat` só se uma dependência precisar.
- **Testes:** o plugin de vitest da Cloudflare roda no mesmo ambiente do Worker. Rode os testes e o `tsc --noEmit` antes de entregar.
- **`wrangler deploy` publica de verdade:** só com o pedido expresso da pessoa.
