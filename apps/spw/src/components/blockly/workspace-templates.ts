import hello_worldProject from "./examples/hello-world.json";
import objectsProject from "./examples/objects.json";
import classificationProject from "./examples/classification.json";
import segmentationProject from "./examples/segmentation.json";
import posesProject from "./examples/poses.json";
import conventionalProject from "./examples/conventional.json";
import modulesProject from "./examples/modules.json";
import audioProject from "./examples/audio.json";

/** Starter activities saved from the browser editor. */
export const DEFAULT_WORKSPACE_JSON: Record<string, unknown> = {};
export const HELLO_WORLD_WORKSPACE_JSON: Record<string, unknown> = hello_worldProject.workspace;
export const CAMERA_WORKSPACE_JSON: Record<string, unknown> = objectsProject.workspace;
export const CLASSIFICATION_WORKSPACE_JSON: Record<string, unknown> = classificationProject.workspace;
export const SEGMENTATION_WORKSPACE_JSON: Record<string, unknown> = segmentationProject.workspace;
export const POSE_WORKSPACE_JSON: Record<string, unknown> = posesProject.workspace;
export const CONVENTIONAL_WORKSPACE_JSON: Record<string, unknown> = conventionalProject.workspace;
export const MODULES_WORKSPACE_JSON: Record<string, unknown> = modulesProject.workspace;
export const AUDIO_WORKSPACE_JSON: Record<string, unknown> = audioProject.workspace;

// Only the original, bundled project IDs are retired; user-created IDs are untouched.
export const RETIRED_EXAMPLE_IDS = [
  "ca000009-0000-4000-8000-000000000009",
  "ca000010-0000-4000-8000-000000000010",
  "ca000008-0000-4000-8000-000000000008",
  "ca000007-0000-4000-8000-000000000007", "ca000007-0000-4000-8000-000000000017", "ca000007-0000-4000-8000-000000000027", "ca000007-0000-4000-8000-000000000037", "ca000007-0000-4000-8000-000000000047", "ca000007-0000-4000-8000-000000000057", "ca000007-0000-4000-8000-000000000067", "ca000007-0000-4000-8000-000000000077", "ca000007-0000-4000-8000-000000000087", "ca000007-0000-4000-8000-000000000097",
  "4b169f32-c741-4cee-b69d-afc288f89a9f", "7f2c9a41-6b3d-4e58-9a1c-2d4e6f8a0b13", "bf74e337-88a1-48cf-83a3-bca5bea58c86",
  "5e778fc4-2477-41de-b568-8d4541e70c93", "9462b01b-e7bc-4652-b24e-8849275c756b", "d95055c0-4164-45a2-a069-6d4fe93ff629",
  "29a5089a-97c2-4eec-9490-f64ed2e7d383", "1274615f-0a16-4eb8-b55f-ae189ea2bbb9", "d043e97f-1564-4f88-81a4-c52425a14782",
  "0f4b936d-92c6-4ce1-82ca-957eb27739ab", "22522aa0-20fb-4d73-b0c5-c96a9f607969", "86a56c36-9d1b-41e9-9a5c-b8e9df686695",
  "605a32c8-d374-4f08-a52d-9120200fcd1c", "70b83742-9c50-4c2b-b077-d552693615f0", "e72ad995-461a-4e4e-9f13-1f961e77716d",
  "7d4a5631-26f8-4b2f-8496-d42218cefaa1", "3aec534d-bc9c-4358-bcd9-4fab787ed09f", "fd18ff9e-89e6-4631-bb9d-fde694b39502",
] as const;
export const EXAMPLE_PROJECTS = [
  { id: "ca000001-0000-4000-8000-000000000001", name: "Primeiros passos: texto e tempo", workspace: HELLO_WORLD_WORKSPACE_JSON, visionMode: "conventional", requiresFiles: false,
    notes: "Mostra uma mensagem, espera cinco segundos e limpa a tela. Sem câmera, motores ou som." },
  { id: "ca000002-0000-4000-8000-000000000002", name: "IA: objetos e rastreamento", workspace: CAMERA_WORKSPACE_JSON, visionMode: "objects", requiresFiles: false,
    notes: "Caixas/lista com pontuação mínima de 50%, evento de presença e ID/velocidade de pessoa (% da imagem/s). ID é temporário; ausência usa -1. Atualiza métricas a cada 0,5 s. Pare pelo SPW." },
  { id: "ca000003-0000-4000-8000-000000000003", name: "IA: classificação de imagens", workspace: CLASSIFICATION_WORKSPACE_JSON, visionMode: "classification", requiresFiles: false,
    notes: "Classe, pontuação e top 3 na ROI central X25 Y20 L50 A60 (%). O evento observa gato egípcio (ImageNet 285) entre as cinco classes; não localiza objetos nem comprova identidade. Atualiza a cada 1 s." },
  { id: "ca000004-0000-4000-8000-000000000004", name: "IA: máscaras e áreas", workspace: SEGMENTATION_WORKSPACE_JSON, visionMode: "segmentation", requiresFiles: false,
    notes: "Máscara VOC, cobertura e centro de pessoa, classe dominante e evento de cobertura >20% com histerese de 2 pontos percentuais. Centro ausente é -1. Atualiza a cada 1 s. Pare pelo SPW." },
  { id: "ca000005-0000-4000-8000-000000000005", name: "IA: corpo e gestos", workspace: POSE_WORKSPACE_JSON, visionMode: "poses", requiresFiles: false,
    notes: "Esqueleto, quantidade de pessoas, ângulo do braço esquerdo e contagem de mãos levantadas. Ângulo -1 indica pontos ausentes/sem confiança. Levante e abaixe a mão esquerda; Pare pelo SPW." },
  { id: "ca000006-0000-4000-8000-000000000006", name: "Visão: cores, linhas e códigos", workspace: CONVENTIONAL_WORKSPACE_JSON, visionMode: "conventional", requiresFiles: false,
    notes: "Sem modelo neural: vermelho, linha escura na faixa inferior, círculo, movimento, QR/barras/ArUco. Métricas a cada 1 s; códigos a cada 2 s. Câmera 400×240 central. Continua executando até pressionar Parar no SPW." },
  { id: "ca000007-0000-4000-8000-000000000107", name: "Robô: presença e ambiente", workspace: MODULES_WORKSPACE_JSON, visionMode: "conventional", requiresFiles: false,
    notes: "Usa logo.png e fase-tigrun-qubodup.wav, incluídos por padrão no SER. EMITE SOM. A imagem fica ao fundo do painel; a música repete até parar pelo SPW. IR8=esquerda, IR9=direita, ambiental3, passo16 e servo32; confirme a montagem. Painel por eventos: temperatura varia ≥0,5 °C, umidade ≥1 ponto percentual, luz ≥2 pontos, roll/giro ≥2 e aceleração ≥0,2 m/s². Primeira leitura automática; aquisição ambiental a cada 0,5–1 s e IMU a cada 0,1 s. Aplicar direção envia comandos apenas quando o sentido/ângulo mudam. IR esquerdo inicia giro contínuo anti-horário; direito, horário; 250 meios-passos/s e aceleração de 500 meios-passos/s². Inverter o lado primeiro para e depois inicia o novo sentido. Ambos/nenhum param imediatamente após o evento estabilizar e centralizam o servo em 90°; laterais esquerda 150° e direita 30° (abertura de 60° em relação ao centro). O evento estado mudou consulta a telemetria do motor e atualiza a tela por uma função compartilhada. Não há laço de trechos, espera entre passos ou renovação manual em blocos: o executor mantém a autorização enquanto executa. Contagem/comando aceito não comprovam movimento físico sem encoder. Presença: aquisição solicitada a cada 0,05 s e estabilidade de 0,05 s; a cadência real depende do barramento. Pare no SPW." },
  { id: "ca000009-0000-4000-8000-000000000109", name: "Áudio: gravar e ouvir com infravermelhos", workspace: AUDIO_WORKSPACE_JSON, visionMode: "conventional", requiresFiles: false,
    notes: "EMITE SOM. Mantenha presença no IR8 (esquerdo) para gravar; ao afastar, a gravação termina. Uma nova presença no IR9 (direito) toca a última gravação uma vez. Novas presenças durante a reprodução são ignoradas: depois que terminar, afaste e aproxime novamente para ouvir. Durante a gravação, o comando de reprodução é ignorado. Uma nova gravação substitui a anterior. O áudio temporário é apagado ao encerrar ou parar o programa. Não exige importar arquivos. Pare pelo SPW." },
] as const;
