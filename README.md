# RobotVASF

O SPW é o editor Blockly local em `apps/spw`. O SER tem seu próprio ciclo de build em `apps/ser`.

```sh
cd apps/spw
pnpm install --frozen-lockfile
pnpm dev
pnpm build
pnpm test
```

O build gera o site estático em `dist/`. Os testes de geração de código exigem Python 3 (`python3`) para conferir a sintaxe, sem executar o runtime do robô.

Em `apps/spw/src`, `app/` compõe a tela; `hooks/` coordena os documentos abertos; `lib/project.ts` define o modelo e `lib/storage.ts` acessa IndexedDB/localStorage. Componentes recebem dados e callbacks explícitos. A integração Blockly está reunida em `components/blockly/`; os estilos do produto são importados diretamente em `main.tsx`. Os testes ficam em `apps/spw/tests/`, organizados pelos módulos correspondentes. As specs ficam na pasta irmã do repositório.
