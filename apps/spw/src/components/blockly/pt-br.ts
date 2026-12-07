import * as PtBr from "blockly/msg/pt-br";

// Mantemos a tradução oficial como base e ajustamos apenas os textos visíveis
// no início dos blocos usados no SPW. As chaves internas do Blockly permanecem.
const module = PtBr as Record<string, unknown>;
const base = (module.default ?? module) as Record<string, string>;

export const spwPtBr: Record<string, string> = {
  ...base,
  LOGIC_BOOLEAN_TRUE: "Verdadeiro",
  LOGIC_BOOLEAN_FALSE: "Falso",
  LOGIC_NEGATE_TITLE: "Não %1",
  MATH_CONSTRAIN_TITLE: "Limitar %1 entre %2 e %3",
  MATH_MODULO_TITLE: "Resto da divisão de %1 por %2",
  MATH_RANDOM_INT_TITLE: "Inteiro aleatório entre %1 e %2",
  MATH_RANDOM_FLOAT_TITLE_RANDOM: "Fração aleatória",
  MATH_ROUND_OPERATOR_ROUND: "Arredondar",
  MATH_ROUND_OPERATOR_ROUNDDOWN: "Arredondar para baixo",
  MATH_ROUND_OPERATOR_ROUNDUP: "Arredondar para cima",
  MATH_SINGLE_OP_ROOT: "Raiz quadrada",
  MATH_SINGLE_OP_ABSOLUTE: "Valor absoluto",
  TEXT_JOIN_TITLE_CREATEWITH: "Criar texto com",
  VARIABLES_SET: "Definir %1 como %2",
  MATH_CHANGE_TITLE: "Alterar %1 por %2",
  PROCEDURES_DEFNORETURN_TITLE: "Para",
  PROCEDURES_DEFRETURN_TITLE: "Para",
};
